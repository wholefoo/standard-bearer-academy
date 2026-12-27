"""Run with python -m unittest discover -s tests -v (requires initdb and pg_ctl)."""
import multiprocessing
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier, Event
from unittest.mock import Mock, patch
from uuid import uuid4

import psycopg2
from psycopg2.extras import RealDictCursor

import db
from content_loader import get_available_courses, load_course, load_quiz


class IsolatedPostgresTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # A private socket and fresh cluster keep even app.py's import-time
        # initialization and hardcoded student 1 away from the project database.
        root = cls.enterClassContext(tempfile.TemporaryDirectory(dir='/tmp'))
        data = f'{root}/data'
        subprocess.run(['initdb', '-D', data, '-U', 'quiz_test', '-A', 'trust',
                        '--no-locale', '-E', 'UTF8'], check=True, stdout=subprocess.DEVNULL)
        ctl = ['pg_ctl', '-D', data, '-w']
        subprocess.run(ctl + ['-l', f'{root}/postgres.log', '-o',
                              f"-k {root} -c listen_addresses='' -p 5432", 'start'], check=True)
        cls.addClassCleanup(subprocess.run, ctl + ['stop', '-m', 'fast'], check=True)
        cls.connection = dict(host=root, port=5432, user='quiz_test', dbname='postgres')
        cls.enterClassContext(patch.object(db, 'get_db', side_effect=lambda: psycopg2.connect(
            **cls.connection, cursor_factory=RealDictCursor)))


def initialize_worker(connection, barrier):
    # Release both workers immediately before the first SQL statement.
    with closing(psycopg2.connect(**connection)) as conn, \
            patch.object(db, 'get_db', return_value=conn):
        barrier.wait(timeout=10)
        # init_db catches setup exceptions, so a normal return isn't enough.
        with unittest.TestCase().assertLogs(db.logger, level='INFO') as logs:
            db.init_db()
        if logs.output != ['INFO:db:Database initialized successfully']:
            raise AssertionError(logs.output)


class ConcurrentStartupTest(IsolatedPostgresTest):
    def test_two_workers_initialize_empty_database(self):
        ctx = multiprocessing.get_context('spawn')
        barrier = ctx.Barrier(2)
        workers = [ctx.Process(target=initialize_worker, args=(self.connection, barrier))
                   for _ in range(2)]
        try:
            for worker in workers:
                worker.start()
            for worker in workers:
                worker.join(timeout=20)
            self.assertEqual([worker.exitcode for worker in workers], [0, 0])
        finally:
            for worker in workers:
                if worker.is_alive():
                    worker.kill()
                    worker.join()

        with closing(psycopg2.connect(**self.connection)) as conn, conn.cursor() as cur:
            cur.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            self.assertTrue({'students', 'completed_lessons', 'quiz_scores'} <=
                            {row[0] for row in cur.fetchall()})
            cur.execute("SELECT id, username, display_name, role FROM students")
            self.assertEqual(cur.fetchall(), [(1, 'default', 'Default Student', 'student')])


class StartupRollbackTest(IsolatedPostgresTest):
    def test_sql_failure_rolls_back_schema_before_retry(self):
        class FailingCursor(RealDictCursor):
            def execute(self, query, vars=None):
                result = super().execute(query, vars)
                if 'CREATE TABLE IF NOT EXISTS quiz_scores' in query:
                    # Fail inside the transaction, after the real DDL succeeded.
                    super().execute('SELECT 1 / 0')
                return result

        with closing(psycopg2.connect(**self.connection, cursor_factory=FailingCursor)) as failed:
            with patch.object(db, 'get_db', return_value=failed), \
                    self.assertLogs(db.logger, level='WARNING') as logs:
                db.init_db()
            self.assertIn('Database initialization skipped: DivisionByZero', logs.output[0])
            self.assertTrue(failed.closed)

        with closing(psycopg2.connect(**self.connection)) as observer, observer.cursor() as cur:
            cur.execute("SELECT relname FROM pg_class WHERE relnamespace = 'public'::regnamespace")
            self.assertEqual(cur.fetchall(), [])

            with self.assertNoLogs(db.logger, level='WARNING'):
                db.init_db()
            cur.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            self.assertEqual({row[0] for row in cur.fetchall()},
                             {'students', 'completed_lessons', 'quiz_scores', 'parents',
                              'families', 'parent_sessions', 'auth_limits', 'consent_events', 'privacy_removals', 'privacy_maintenance'})
            cur.execute("SELECT id, username, display_name, role FROM students")
            self.assertEqual(cur.fetchall(), [(1, 'default', 'Default Student', 'student')])


def check_pages_during_outage():
    case = unittest.TestCase()
    with patch.object(db, 'get_db', side_effect=psycopg2.OperationalError('offline')):
        with case.assertLogs(db.logger, level='WARNING') as logs:
            from app import app
        case.assertIn('WARNING:db:Database initialization skipped: OperationalError', logs.output)

        client = app.test_client()
        home = client.get('/')
        case.assertEqual(home.status_code, 200)
        case.assertIn(b'href="/grade/grade1"', home.data)

        lesson = client.get('/lesson/grade1/math/counting_review')
        case.assertEqual(lesson.status_code, 200)
        case.assertIn(b'God made a world full of things we can count!', lesson.data)


class StartupOutageTest(unittest.TestCase):
    def test_homepage_and_lesson_survive_database_outage(self):
        # Spawn so earlier tests cannot mask initialization with a cached app.
        worker = multiprocessing.get_context('spawn').Process(target=check_pages_during_outage)
        worker.start()
        try:
            worker.join(timeout=20)
            self.assertEqual(worker.exitcode, 0)
        finally:
            if worker.is_alive():
                worker.kill()
                worker.join()


class StartupRecoveryTest(IsolatedPostgresTest):
    def test_retry_after_connection_failure(self):
        outage = psycopg2.OperationalError('temporary outage')
        with patch.object(db, 'get_db', side_effect=outage), \
                self.assertLogs(db.logger, level='WARNING') as logs:
            db.init_db()
        self.assertEqual(logs.output, [
            'WARNING:db:Database initialization skipped: OperationalError'
        ])

        with self.assertNoLogs(db.logger, level='WARNING'):
            db.init_db()
        with closing(psycopg2.connect(**self.connection)) as conn, conn.cursor() as cur:
            cur.execute("SELECT id, username, display_name, role FROM students")
            self.assertEqual(cur.fetchall(), [(1, 'default', 'Default Student', 'student')])

        answers = {'1': 0, '2': 1}
        db.record_quiz_score(1, 'grade1', 'math', 'quiz1', 1, 2, 50, answers=answers)
        history = db.get_quiz_history(1)
        self.assertEqual(len(history), 1)
        fields = ('student_id', 'grade', 'subject', 'quiz_id', 'score', 'total',
                  'percentage', 'answers')
        self.assertEqual(tuple(history[0][key] for key in fields),
                         (1, 'grade1', 'math', 'quiz1', 1, 2, 50, answers))


class StudentIdTest(IsolatedPostgresTest):
    def test_generated_ids_survive_reinitialization(self):
        db.init_db()
        with closing(db.get_db()) as conn, conn.cursor() as cur:
            with conn:
                cur.execute("INSERT INTO students (username) VALUES ('first') RETURNING id")
                first = cur.fetchone()['id']
                self.assertEqual(first, 2)
                # Reserve an ID without inserting a row, as a rollback would.
                cur.execute("SELECT nextval('students_id_seq') AS reserved")
                reserved = cur.fetchone()['reserved']

            with self.assertNoLogs(db.logger, level='WARNING'):
                db.init_db()
                db.init_db()

            with conn:
                cur.execute("INSERT INTO students (username) VALUES ('second') RETURNING id")
                self.assertEqual(cur.fetchone()['id'], reserved + 1)
                cur.execute("SELECT username FROM students ORDER BY id")
                self.assertEqual([row['username'] for row in cur.fetchall()],
                                 ['default', 'first', 'second'])


class StudentForeignKeyTest(IsolatedPostgresTest):
    def test_missing_student_rejected_before_connecting(self):
        with patch.object(db, 'get_db') as connect:
            with self.assertRaisesRegex(ValueError, 'student_id'):
                db.record_completed_lesson(None, 'grade1', 'math', 'lesson1')
            with self.assertRaisesRegex(ValueError, 'student_id'):
                db.record_quiz_score(None, 'grade1', 'math', 'quiz1', 1, 2, 50)
            connect.assert_not_called()

    def test_unknown_student_rejected_before_valid_writes(self):
        db.init_db()
        unknown = 999
        lesson = ('grade1', 'math', 'lesson1')
        quiz = ('grade1', 'math', 'quiz1', 1, 2, 50)

        with self.assertRaises(psycopg2.errors.ForeignKeyViolation):
            db.record_completed_lesson(unknown, *lesson)
        with self.assertRaises(psycopg2.errors.ForeignKeyViolation):
            db.record_quiz_score(unknown, *quiz)

        with closing(psycopg2.connect(**self.connection)) as conn, conn.cursor() as cur:
            cur.execute("SELECT student_id FROM completed_lessons")
            self.assertEqual(cur.fetchall(), [])
            cur.execute("SELECT student_id FROM quiz_scores")
            self.assertEqual(cur.fetchall(), [])

        db.record_completed_lesson(1, *lesson)
        db.record_quiz_score(1, *quiz)
        with closing(psycopg2.connect(**self.connection)) as conn, conn.cursor() as cur:
            cur.execute("SELECT student_id, grade, subject, lesson_id FROM completed_lessons")
            self.assertEqual(cur.fetchall(), [(1, *lesson)])
            cur.execute("""
                SELECT student_id, grade, subject, quiz_id, score, total, percentage
                FROM quiz_scores
            """)
            self.assertEqual(cur.fetchall(), [(1, *quiz)])


class StudentDeletionTest(IsolatedPostgresTest):
    def setUp(self):
        db.init_db()
        self.conn = self.enterContext(closing(db.get_db()))
        with self.conn.cursor() as cur:
            cur.execute("INSERT INTO students (username) VALUES (%s) RETURNING *",
                        (self._testMethodName,))
            self.student = cur.fetchone()
        self.conn.commit()

    def assert_deletion_blocked(self, lesson_count, quiz_count):
        student_id = self.student['id']
        lessons = db.get_student_progress(student_id)
        scores = db.get_quiz_history(student_id)
        self.assertEqual(len(lessons), lesson_count)
        self.assertEqual(len(scores), quiz_count)

        with self.conn.cursor() as cur:
            with self.assertRaises(psycopg2.errors.ForeignKeyViolation):
                cur.execute("DELETE FROM students WHERE id = %s", (student_id,))
            self.conn.rollback()
            cur.execute("SELECT * FROM students WHERE id = %s", (student_id,))
            self.assertEqual(cur.fetchone(), self.student)
        self.assertEqual(db.get_student_progress(student_id), lessons)
        self.assertEqual(db.get_quiz_history(student_id), scores)

    def test_completed_lesson_alone_blocks_deletion(self):
        db.record_completed_lesson(self.student['id'], 'grade1', 'math', 'lesson1')
        self.assert_deletion_blocked(lesson_count=1, quiz_count=0)

    def test_quiz_score_alone_blocks_deletion(self):
        db.record_quiz_score(self.student['id'], 'grade1', 'math', 'quiz1', 1, 2, 50)
        self.assert_deletion_blocked(lesson_count=0, quiz_count=1)


class StudentIdUpgradeTest(IsolatedPostgresTest):
    def test_new_and_upgraded_tables_require_ids_without_rewriting_history(self):
        inserts = [
            """INSERT INTO completed_lessons (student_id, grade, subject, lesson_id)
               VALUES (%s, 'grade1', 'math', 'lesson1')""",
            """INSERT INTO quiz_scores (student_id, grade, subject, quiz_id, score, total, percentage)
               VALUES (%s, 'grade1', 'math', 'quiz1', 1, 2, 50)""",
        ]
        with closing(psycopg2.connect(**self.connection)) as conn, conn.cursor() as cur:
            def history():
                with conn:
                    cur.execute("SELECT * FROM completed_lessons ORDER BY id")
                    lessons = cur.fetchall()
                    cur.execute("SELECT * FROM quiz_scores ORDER BY id")
                    return lessons, cur.fetchall()

            db.init_db()
            with conn:
                for insert in inserts:
                    cur.execute(insert, (1,))
            for stage in ('fresh', 'nullable', 'legacy nulls'):
                with self.subTest(stage=stage):
                    if stage != 'fresh':
                        with conn:
                            cur.execute("ALTER TABLE completed_lessons ALTER COLUMN student_id DROP NOT NULL")
                            cur.execute("ALTER TABLE quiz_scores ALTER COLUMN student_id DROP NOT NULL")
                            if stage == 'legacy nulls':
                                for insert in inserts:
                                    cur.execute(insert, (None,))
                    before = history()
                    with self.assertNoLogs(db.logger, level='WARNING'):
                        db.init_db()
                        db.init_db()
                    violation = (psycopg2.errors.CheckViolation if stage == 'legacy nulls'
                                 else psycopg2.errors.NotNullViolation)
                    for insert in inserts:
                        with self.assertRaises(violation), conn:
                            cur.execute(insert, (None,))
                    self.assertEqual(history(), before)


class QuizScoreUpgradeTest(IsolatedPostgresTest):
    def test_legacy_retakes_survive_upgrade_and_keyed_attempt(self):
        with closing(db.get_db()) as conn, conn, conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE quiz_scores (
                    id SERIAL PRIMARY KEY,
                    student_id INTEGER NOT NULL,
                    grade VARCHAR(50) NOT NULL,
                    subject VARCHAR(50) NOT NULL,
                    unit VARCHAR(50),
                    quiz_id VARCHAR(100) NOT NULL,
                    score INTEGER NOT NULL,
                    total INTEGER NOT NULL,
                    percentage INTEGER NOT NULL,
                    answers JSONB,
                    completed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                INSERT INTO quiz_scores
                    (student_id, grade, subject, unit, quiz_id, score, total,
                     percentage, answers, completed_at)
                VALUES
                    (1, 'grade1', 'math', 'unit1', 'quiz1', 0, 2, 0,
                     '{"1": 1, "2": 1}', '2020-01-01'),
                    (1, 'grade1', 'math', 'unit1', 'quiz1', 1, 2, 50,
                     '{"1": 0, "2": 1}', '2020-01-02');
                SELECT * FROM quiz_scores ORDER BY completed_at DESC
            """)
            legacy = [dict(row, attempt_id=None, results=None) for row in cur.fetchall()]

        with self.assertNoLogs(db.logger, level='WARNING'):
            db.init_db()
        self.assertEqual(db.get_quiz_history(1), legacy)

        attempt = dict(student_id=1, grade='grade1', subject='math', unit='unit1',
                       quiz_id='quiz1', score=2, total=2, percentage=100,
                       answers={'1': 0, '2': 0}, attempt_id=str(uuid4()),
                       results=[{'id': 1, 'correct': True}, {'id': 2, 'correct': True}])
        db.record_quiz_score(**attempt)
        newest, *older = db.get_quiz_history(1)
        self.assertEqual(older, legacy)
        self.assertEqual({key: newest[key] for key in attempt}, attempt)


class QuizRetryTest(IsolatedPostgresTest):
    def test_shared_attempt_id_replays_each_students_own_result(self):
        db.init_db()
        with closing(db.get_db()) as conn, conn, conn.cursor() as cur:
            cur.execute("INSERT INTO students (username) VALUES ('peer') RETURNING id")
            peer = cur.fetchone()['id']

        attempt = dict(grade='grade1', subject='math', quiz_id='quiz1', attempt_id=str(uuid4()))
        originals = {
            1: dict(score=1, total=1, percentage=100, answers={'1': 0},
                    results=[{'id': 1, 'correct': True, 'explanation': 'Correct sum'}]),
            peer: dict(score=0, total=1, percentage=0, answers={'1': 1},
                       results=[{'id': 1, 'correct': False, 'explanation': 'Count again'}]),
        }
        for student, original in originals.items():
            self.assertIsNone(db.record_quiz_score(student, **attempt, **original))

        saved = {student: db.get_quiz_history(student) for student in originals}
        for student, original in originals.items():
            with self.subTest(student=student):
                self.assertEqual(len(saved[student]), 1)
                expected = dict(student_id=student, **attempt, **original)
                self.assertEqual({key: saved[student][0][key] for key in expected}, expected)

                # Regrading the same answers must not replace the original feedback.
                revised = dict(original, results=[{'id': 1, 'explanation': 'Updated feedback'}])
                replay = db.record_quiz_score(student, **attempt, **revised)
                self.assertEqual(replay, original)

        for student in originals:
            self.assertEqual(db.get_quiz_history(student), saved[student])


class LessonRetryTest(IsolatedPostgresTest):
    def test_retry_preserves_original_completion(self):
        db.init_db()
        lesson = (1, 'grade1', 'math', 'lesson1')

        def read_completions():
            with closing(db.get_db()) as conn, conn.cursor() as cur:
                cur.execute("""
                    SELECT id, completed_at FROM completed_lessons
                    WHERE student_id = %s AND grade = %s AND subject = %s AND lesson_id = %s
                """, lesson)
                return cur.fetchall()

        db.record_completed_lesson(*lesson)
        original = read_completions()
        self.assertEqual(len(original), 1)
        self.assertIsNotNone(original[0]['completed_at'])

        # Each call opens a fresh connection through the isolated database fixture.
        db.record_completed_lesson(*lesson)
        self.assertEqual(read_completions(), original)


class StudentProgressTest(IsolatedPostgresTest):
    def test_completed_lessons_newest_first_with_and_without_course_filters(self):
        db.init_db()
        with closing(db.get_db()) as conn, conn, conn.cursor() as cur:
            cur.execute("INSERT INTO students (username) VALUES ('progress_order') RETURNING id")
            student = cur.fetchone()['id']
            # Grade 1 math alone also differs from insertion order and its reverse.
            cur.executemany("""
                INSERT INTO completed_lessons
                    (student_id, grade, subject, lesson_id, completed_at)
                VALUES (%s, %s, %s, %s, %s)
            """, [
                (student, 'grade1', 'math', 'lesson1', '2025-01-01 09:00'),
                (student, 'grade1', 'science', 'lesson2', '2025-01-01 12:00'),
                (student, 'grade1', 'math', 'lesson3', '2025-01-01 13:00'),
                (student, 'grade2', 'math', 'lesson4', '2025-01-01 10:00'),
                (student, 'grade1', 'math', 'lesson5', '2025-01-01 11:00'),
            ])

        for filters, expected in [
            ({}, ['lesson3', 'lesson2', 'lesson5', 'lesson4', 'lesson1']),
            ({'grade': 'grade1', 'subject': 'math'}, ['lesson3', 'lesson5', 'lesson1']),
        ]:
            with self.subTest(filters=filters):
                progress = db.get_student_progress(student, **filters)
                self.assertEqual([row['lesson_id'] for row in progress], expected)

    def test_completed_lessons_by_student_grade_and_subject(self):
        db.init_db()
        with closing(db.get_db()) as conn, conn, conn.cursor() as cur:
            cur.execute("INSERT INTO students (username) VALUES ('peer') RETURNING id")
            peer = cur.fetchone()['id']

        math1 = (1, 'grade1', 'math', 'lesson1')
        math1_next = (1, 'grade1', 'math', 'lesson2')
        science1 = (1, 'grade1', 'science', 'lesson1')
        math2 = (1, 'grade2', 'math', 'lesson1')
        peer_math = (peer, 'grade1', 'math', 'lesson1')
        peer_science = (peer, 'grade2', 'science', 'lesson1')
        for completion in (math1, math1_next, science1, math2, peer_math, peer_science):
            db.record_completed_lesson(*completion)

        for student, filters, expected in [
            (1, {}, [math1, math1_next, science1, math2]),
            (1, {'grade': 'grade1'}, [math1, math1_next, science1]),
            (1, {'subject': 'math'}, [math1, math1_next, math2]),
            (1, {'grade': 'grade1', 'subject': 'math'}, [math1, math1_next]),
            (1, {'grade': 'grade2', 'subject': 'science'}, []),
            (peer, {}, [peer_math, peer_science]),
            (peer, {'grade': 'grade2'}, [peer_science]),
            (peer, {'subject': 'math'}, [peer_math]),
            (peer, {'grade': 'grade1', 'subject': 'math'}, [peer_math]),
            (peer, {'grade': 'grade1', 'subject': 'science'}, []),
        ]:
            with self.subTest(student=student, **filters):
                progress = db.get_student_progress(student, **filters)
                self.assertCountEqual(
                    [(row['student_id'], row['grade'], row['subject'], row['lesson_id'])
                     for row in progress],
                    expected,
                )


class RestartPersistenceTest(IsolatedPostgresTest):
    def read_records(self):
        with closing(db.get_db()) as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM completed_lessons ORDER BY id")
            lessons = cur.fetchall()
            cur.execute("SELECT * FROM quiz_scores ORDER BY id")
            return lessons, cur.fetchall()

    def test_reinitialization_preserves_lessons_and_quiz_retakes(self):
        db.init_db()
        for lesson in ('lesson1', 'lesson2'):
            db.record_completed_lesson(1, 'grade1', 'math', lesson, unit='unit1')
        for score, answers in [(1, {'1': 0, '2': 0}), (2, {'1': 0, '2': 1})]:
            db.record_quiz_score(1, 'grade1', 'math', 'quiz1', score, 2, score * 50,
                                 answers=answers, unit='unit1')

        lessons, attempts = self.read_records()
        self.assertEqual([row['lesson_id'] for row in lessons], ['lesson1', 'lesson2'])
        self.assertEqual([row['score'] for row in attempts], [1, 2])

        # init_db logs setup errors instead of propagating them.
        with self.assertNoLogs(db.logger, level='WARNING'):
            db.init_db()
        self.assertEqual(self.read_records(), (lessons, attempts))

        db.record_completed_lesson(1, 'grade1', 'math', 'lesson3', unit='unit1')
        answers = {'1': 1, '2': 0}
        db.record_quiz_score(1, 'grade1', 'math', 'quiz1', 0, 2, 0,
                             answers=answers, unit='unit1')

        progress = sorted(db.get_student_progress(1), key=lambda row: row['id'])
        history = sorted(db.get_quiz_history(1), key=lambda row: row['id'])
        self.assertEqual(progress[:-1], lessons)
        self.assertEqual(history[:-1], attempts)
        self.assertGreater(progress[-1]['id'], lessons[-1]['id'])
        self.assertGreater(history[-1]['id'], attempts[-1]['id'])
        self.assertEqual(progress[-1]['lesson_id'], 'lesson3')
        self.assertEqual(history[-1]['quiz_id'], 'quiz1')
        self.assertEqual(history[-1]['score'], 0)
        self.assertEqual(history[-1]['answers'], answers)


class GuestIdentityTest(IsolatedPostgresTest):
    def test_named_student_at_guest_id_keeps_original_history(self):
        from app import app
        with self.assertLogs(db.logger, level='INFO') as logs:
            db.init_db()
        self.assertEqual(logs.output, ['INFO:db:Database initialized successfully'])
        with closing(db.get_db()) as conn, conn, conn.cursor() as cur:
            cur.execute("""
                UPDATE students SET username = 'named', display_name = 'Private Student'
                WHERE id = 1 RETURNING *
            """)
            account = cur.fetchone()
        with self.assertLogs(db.logger, level='INFO') as logs:
            db.init_db()
        self.assertEqual(logs.output, [
            'WARNING:db:Guest account mismatch: student ID 1 is not the default account'
        ])
        with closing(db.get_db()) as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM students WHERE id = 1")
            self.assertEqual(cur.fetchone(), account)
        quiz_id = load_course('grade1', 'math')['quiz_id']
        questions = load_quiz('grade1', 'math', quiz_id)['questions']
        answers = {str(q['id']): q['correct'] for q in questions}
        existing = str(uuid4())
        db.record_quiz_score(1, 'grade1', 'math', quiz_id, 0, len(questions), 0,
                             answers={}, attempt_id=existing)
        before = db.get_quiz_history(1)
        self.assertEqual(len(before), 1)
        for extra in ({}, {'attempt_id': str(uuid4())}, {'attempt_id': existing}):
            with self.subTest(extra=extra):
                response = app.test_client().post('/api/quiz/submit', json={
                    'grade': 'grade1', 'subject': 'math', 'quiz_id': quiz_id,
                    'answers': answers, **extra
                })
                self.assertEqual(response.status_code, 200)
                result = response.get_json()
                self.assertIs(result['saved'], False)
                self.assertEqual(result['score'], len(questions))
                self.assertEqual(result['total'], len(questions))
                self.assertEqual(result['percentage'], 100)
                self.assertEqual([r['explanation'] for r in result['results']],
                                 [q['explanation'] for q in questions])
                self.assertEqual(db.get_quiz_history(1), before)


class QuizPersistenceTest(IsolatedPostgresTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from app import app
        db.init_db()  # Also exercise initialization on an existing schema.
        cls.app = app

        # Persistence exercises a real consented selection. Public quizzes are practice.
        import os
        import privacy
        from accounts import token_hash
        cls.enterClassContext(patch.dict(os.environ, ACADEMY_ACCESS="local", REPLIT_DEPLOYMENT=""))
        cls.selection = uuid4().hex + uuid4().hex
        cls.token = uuid4().hex
        with closing(db.get_db()) as conn, conn, conn.cursor() as cur:
            cur.execute("""INSERT INTO parents(email,password_hash,email_verified_at,consent_version,consent_mode)
                           VALUES ('test@example.com','unused',now(),%s,'local') RETURNING id""", (privacy.VERSION,))
            parent = cur.fetchone()["id"]
            cur.execute("INSERT INTO families(owner_id,name) VALUES (%s,'Test') RETURNING id", (parent,))
            family = cur.fetchone()["id"]
            cur.execute("INSERT INTO students(id,username,family_id) VALUES (10,'learner',%s)", (family,))
            cur.execute("""INSERT INTO parent_sessions(token_hash,parent_id,expires_at,student_id,selection_key)
                           VALUES (%s,%s,now()+interval '1 hour',10,%s)""",
                        (token_hash(cls.token), parent, cls.selection))

    def learner(self):
        client = self.app.test_client()
        with client.session_transaction() as session:
            session["parent_token"] = self.token
        return client

    def submit_and_read(self, *, omit_quiz_id=False):
        quiz_id = load_course('grade1', 'math')['quiz_id']
        questions = load_quiz('grade1', 'math', quiz_id)['questions']
        self.assertGreater(len(questions), 1)
        answers = {str(q['id']): q['correct'] for q in questions}
        first = questions[0]
        answers[str(first['id'])] = (first['correct'] + 1) % len(first['options'])
        total = len(questions)
        expected = dict(score=total - 1, total=total, percentage=round(100 * (total - 1) / total))
        course = dict(grade='grade1', subject='math', quiz_id=quiz_id)
        prior_ids = {row['id'] for row in db.get_quiz_history(10)}
        payload = {**course, 'answers': answers, 'attempt_id': str(uuid4())}
        if omit_quiz_id:
            del payload['quiz_id']
        response = self.learner().post('/api/quiz/submit', json=dict(payload, selection=self.selection))
        self.assertEqual(response.status_code, 200)
        result = response.get_json()
        self.assertIs(result['saved'], True)
        for key, value in expected.items():
            self.assertEqual(result[key], value)
        self.assertEqual([r['correct'] for r in result['results']], [False] + [True] * (total - 1))
        self.assertEqual({str(r['id']): r['user_answer'] for r in result['results']}, answers)

        history = db.get_quiz_history(10, grade='grade1', subject='math')
        history = [row for row in history if row['id'] not in prior_ids]
        self.assertEqual(len(history), 1)
        for key, value in dict(**course, **expected, answers=answers, student_id=10).items():
            self.assertEqual(history[0][key], value, key)

    def test_unit_scores_are_distinct_even_with_same_attempt_key(self):
        client = self.learner()
        attempt = str(uuid4())
        for quiz_id in ("joining", "stories"):
            questions = load_quiz("grade1", "math", quiz_id)["questions"]
            payload = dict(grade="grade1", subject="math", quiz_id=quiz_id, selection=self.selection,
                           answers={str(q["id"]): q["correct"] for q in questions}, attempt_id=attempt)
            for _ in range(2):
                result = client.post("/api/quiz/submit", json=payload).get_json()
                self.assertTrue(result["saved"])
                self.assertEqual(result["percentage"], 100)
        rows = db.get_quiz_history(10, grade="grade1", subject="math")
        self.assertCountEqual([r["quiz_id"] for r in rows if r["quiz_id"] in ("joining", "stories")],
                              ["joining", "stories"])

    def test_submission_rolled_back(self):
        before = db.get_quiz_history(10)
        conn = db.get_db()
        try:
            # Keep the real SQL on one transaction until the test rolls it back.
            borrowed = Mock(cursor=conn.cursor)
            with patch.object(db, 'get_db', return_value=borrowed):
                self.submit_and_read()
                borrowed.commit.assert_called_once_with()
        finally:
            conn.rollback()
            conn.close()
        self.assertEqual(db.get_quiz_history(10), before)

    def test_committed_submission_visible_on_new_connection(self):
        self.submit_and_read()

    def test_omitted_quiz_id_saves_configured_quiz(self):
        self.submit_and_read(omit_quiz_id=True)

    def test_unlisted_quiz_rejected_before_grading(self):
        course = load_course('grade1', 'math')
        draft = {**load_quiz('grade1', 'math', course['quiz_id']), 'id': 'draft'}
        answers = {str(q['id']): q['correct'] for q in draft['questions']}
        payload = dict(grade='grade1', subject='math', answers=answers)
        unconfigured = course.copy()
        del unconfigured['quiz_id']
        before = db.get_quiz_history(10)
        client = self.learner()
        for config, supplied in [
            (course, {'quiz_id': 'draft'}),
            (course, {'quiz_id': ''}),
            (course, {'quiz_id': None}),
            (unconfigured, {'quiz_id': 'draft'}),
            (unconfigured, {}),
        ]:
            with self.subTest(configured=config.get('quiz_id'), supplied=supplied), \
                    patch('app.load_course', return_value=config), \
                    patch('app.load_quiz', return_value=draft) as loader:
                response = client.post('/api/quiz/submit', json={**payload, **supplied})
                self.assertEqual(response.status_code, 404)
                self.assertEqual(response.get_json(), {'error': 'Quiz not found'})
                loader.assert_not_called()
                self.assertEqual(db.get_quiz_history(10), before)

    def test_simultaneous_submissions_share_one_saved_attempt(self):
        quiz_id = load_course('grade1', 'math')['quiz_id']
        quiz = load_quiz('grade1', 'math', quiz_id)
        first, *rest = quiz['questions']
        answers = {str(q['id']): q['correct'] for q in quiz['questions']}
        payload = dict(grade='grade1', subject='math', quiz_id=quiz_id,
                       answers=answers, attempt_id=str(uuid4()))
        before = {row['id'] for row in db.get_quiz_history(10)}
        overlapped = Event()
        barrier = Barrier(2, action=overlapped.set, timeout=10)

        class SynchronizedCursor(RealDictCursor):
            def execute(self, query, vars=None):
                if query.lstrip().startswith('INSERT INTO quiz_scores'):
                    barrier.wait()
                return super().execute(query, vars)

        def connect():
            return psycopg2.connect(**self.connection, cursor_factory=SynchronizedCursor,
                                    options='-c statement_timeout=15000')

        def submit():
            return self.learner().post('/api/quiz/submit', json=dict(payload, selection=self.selection))

        # Distinguish replaying the winner's feedback from returning local grading.
        revised = dict(quiz, questions=[dict(first, explanation='Revised feedback'), *rest])
        with patch.object(db, 'get_db', side_effect=connect), \
                patch('app.load_quiz', side_effect=[quiz, revised]), \
                ThreadPoolExecutor(max_workers=2) as pool:
            requests = [pool.submit(submit) for _ in range(2)]
            responses = [request.result(timeout=30) for request in requests]

        self.assertTrue(overlapped.is_set())
        self.assertEqual([r.status_code for r in responses], [200, 200])
        result = responses[0].get_json()
        self.assertEqual(responses[1].get_json(), result)
        self.assertIs(result['saved'], True)
        self.assertEqual(result['score'], len(answers))
        self.assertEqual(len(result['results']), len(answers))

        with closing(db.get_db()) as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM quiz_scores WHERE student_id = 10")
            added = [row for row in cur.fetchall() if row['id'] not in before]
        self.assertEqual(len(added), 1)
        for key, value in payload.items():
            self.assertEqual(added[0][key], value, key)
        for key in ('score', 'total', 'percentage', 'results'):
            self.assertEqual(added[0][key], result[key], key)

    def test_retry_after_reinitialization_replays_original_feedback(self):
        url = '/api/quiz/submit'
        quiz_id = load_course('grade1', 'math')['quiz_id']
        quiz = load_quiz('grade1', 'math', quiz_id)
        first, *rest = quiz['questions']
        answers = {str(q['id']): q['correct'] for q in quiz['questions']}
        answers[str(first['id'])] = (first['correct'] + 1) % len(first['options'])
        payload = dict(grade='grade1', subject='math', quiz_id=quiz_id,
                       answers=answers, attempt_id=str(uuid4()))

        before = len(db.get_quiz_history(10))
        response = self.learner().post(url, json=dict(payload, selection=self.selection))
        self.assertEqual(response.status_code, 200)
        original = response.get_json()
        self.assertIs(original['saved'], True)
        self.assertEqual(original['results'][0]['explanation'], first['explanation'])
        committed = db.get_quiz_history(10)
        self.assertEqual(len(committed), before + 1)

        with self.assertNoLogs(db.logger, level='WARNING'):
            db.init_db()
        revised = dict(first, explanation=first['explanation'] + ' Updated after restart.')
        with patch('app.load_quiz', return_value=dict(quiz, questions=[revised, *rest])):
            retry = self.learner().post(url, json=dict(payload, selection=self.selection))
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(retry.get_json(), original)
        self.assertEqual(db.get_quiz_history(10), committed)

    def test_lost_response_replays_original_feedback_but_retake_saves_again(self):
        client = self.learner()
        url = '/api/quiz/submit'
        quiz_id = load_course('grade1', 'math')['quiz_id']
        quiz = load_quiz('grade1', 'math', quiz_id)
        answers = {str(q['id']): q['correct'] for q in quiz['questions']}
        payload = dict(grade='grade1', subject='math', quiz_id=quiz_id,
                       answers=answers, attempt_id=str(uuid4()))
        before = len(db.get_quiz_history(10))
        # The caller never receives this response, but its transaction committed.
        original = client.post(url, json=dict(payload, selection=self.selection)).get_json()
        self.assertTrue(original['saved'])
        committed = db.get_quiz_history(10)
        self.assertEqual(len(committed), before + 1)
        first = quiz['questions'][0]
        revised = dict(first, explanation='Updated after submission')
        with patch('app.load_quiz', return_value=dict(quiz, questions=[revised, *quiz['questions'][1:]])):
            retry = client.post(url, json=dict(payload, selection=self.selection))
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(retry.get_json(), original)
        changed = answers.copy()
        changed[str(first['id'])] = (first['correct'] + 1) % len(first['options'])
        self.assertEqual(client.post(url, json=dict(payload, answers=changed, selection=self.selection)).status_code, 409)
        self.assertEqual(db.get_quiz_history(10), committed)

        retake = client.post(url, json=dict(payload, attempt_id=str(uuid4()), selection=self.selection))
        self.assertEqual(retake.get_json(), original)
        self.assertEqual(len(db.get_quiz_history(10)), before + 2)

    def test_quiz_history_filters_by_student_grade_and_subject(self):
        with closing(db.get_db()) as conn, conn, conn.cursor() as cur:
            cur.execute("""
                INSERT INTO students (id, username)
                VALUES (2, 'history_a'), (3, 'history_b')
            """)
        # Distinct scores identify attempts, including retakes of the same quiz.
        for student, grade, subject, score in [
            (2, 'grade1', 'math', 1),
            (2, 'grade1', 'math', 2),
            (2, 'grade1', 'science', 3),
            (2, 'grade2', 'math', 4),
            (3, 'grade1', 'math', 5),
            (3, 'grade2', 'science', 6),
        ]:
            db.record_quiz_score(student, grade, subject, 'quiz1', score, 10, score * 10)

        for student, filters, scores in [
            (2, {}, [1, 2, 3, 4]),
            (2, {'grade': 'grade1'}, [1, 2, 3]),
            (2, {'subject': 'math'}, [1, 2, 4]),
            (2, {'grade': 'grade1', 'subject': 'math'}, [1, 2]),
            (2, {'grade': 'grade2', 'subject': 'science'}, []),
            (3, {}, [5, 6]),
            (3, {'grade': 'grade1', 'subject': 'math'}, [5]),
        ]:
            with self.subTest(student=student, **filters):
                history = db.get_quiz_history(student, **filters)
                self.assertCountEqual(
                    [(row['student_id'], row['score']) for row in history],
                    [(student, score) for score in scores],
                )

    def test_quiz_history_newest_first_with_and_without_course_filters(self):
        with closing(db.get_db()) as conn, conn, conn.cursor() as cur:
            cur.execute("INSERT INTO students (id, username) VALUES (4, 'history_order')")
            # Even within grade 1 math, neither insertion order nor its reverse is correct.
            cur.executemany("""
                INSERT INTO quiz_scores
                    (student_id, grade, subject, quiz_id, score, total, percentage, completed_at)
                VALUES (4, %s, %s, 'quiz1', %s, 10, %s, %s)
            """, [
                ('grade1', 'math', 1, 10, '2025-01-01 09:00'),
                ('grade1', 'science', 2, 20, '2025-01-01 12:00'),
                ('grade1', 'math', 3, 30, '2025-01-01 13:00'),
                ('grade2', 'math', 4, 40, '2025-01-01 10:00'),
                ('grade1', 'math', 5, 50, '2025-01-01 11:00'),
                # Tied retakes should appear in descending ID order, not score order.
                ('grade1', 'math', 8, 80, '2025-01-01 11:00'),
                ('grade1', 'math', 6, 60, '2025-01-01 11:00'),
                # Undated retakes come last, still in descending ID order.
                ('grade1', 'math', 9, 90, None),
                ('grade1', 'math', 7, 70, None),
            ])

        for filters, expected in [
            ({}, [3, 2, 6, 8, 5, 4, 1, 7, 9]),
            ({'grade': 'grade1'}, [3, 2, 6, 8, 5, 1, 7, 9]),
            ({'subject': 'math'}, [3, 6, 8, 5, 4, 1, 7, 9]),
            ({'grade': 'grade1', 'subject': 'math'}, [3, 6, 8, 5, 1, 7, 9]),
        ]:
            with self.subTest(filters=filters):
                history = db.get_quiz_history(4, **filters)
                self.assertEqual([row['score'] for row in history], expected)

    def test_invalid_answers_leave_history_unchanged(self):
        quiz_id = load_course('grade1', 'math')['quiz_id']
        course = dict(grade='grade1', subject='math', quiz_id=quiz_id)
        questions = load_quiz(**course)['questions']
        answers = {str(q['id']): q['correct'] for q in questions}
        last = str(questions[-1]['id'])
        partial = answers.copy()
        del partial[last]
        cases = [
            None, [], course,
            *[dict(course, answers=value) for value in (
                None, [], {}, partial, {**answers, 'extra': 0}, {**partial, 'extra': 0}
            )],
            *[dict(course, answers={**answers, last: value}) for value in (
                -1, len(questions[-1]['options']), True, 1.0, '0', None, [], {}
            )],
        ]
        client = self.app.test_client()
        before = db.get_quiz_history(1)
        for payload in cases:
            with self.subTest(payload=payload):
                response = client.post('/api/quiz/submit', json=payload)
                self.assertEqual(response.status_code, 400)
                self.assertTrue(response.get_json()['error'])
                self.assertEqual(db.get_quiz_history(1), before)

    def test_every_course_quiz_can_be_scored(self):
        # Some quizzes have no explanations; that must not block the score.
        client = self.app.test_client()
        for course in get_available_courses():
            grade, subject = course['grade'], course['subject']
            with self.subTest(course=f'{grade}/{subject}'):
                quiz_id = load_course(grade, subject)['quiz_id']
                questions = load_quiz(grade, subject, quiz_id)['questions']
                response = client.post('/api/quiz/submit', json={
                    'grade': grade, 'subject': subject,
                    'answers': {str(q['id']): q['correct'] for q in questions},
                })
                self.assertEqual(response.status_code, 200)
                result = response.get_json()
                self.assertEqual(result['score'], len(questions))
                self.assertIs(result['saved'], False)
                self.assertEqual(result["save_reason"], "practice")
                self.assertEqual([r['explanation'] for r in result['results']],
                                 [q.get('explanation') or '' for q in questions])

    def test_database_failure_returns_unsaved_score_and_feedback(self):
        quiz_id = load_course('grade1', 'math')['quiz_id']
        questions = load_quiz('grade1', 'math', quiz_id)['questions']
        answers = {str(q['id']): q['correct'] for q in questions}
        before = db.get_quiz_history(10)
        with patch.object(db, 'get_db', side_effect=psycopg2.OperationalError('offline')), \
                self.assertLogs(self.app.logger, level='ERROR'):
            response = self.learner().post('/api/quiz/submit', json={
                'grade': 'grade1', 'subject': 'math', 'quiz_id': quiz_id, 'answers': answers,
                'selection': self.selection, 'attempt_id': str(uuid4())
            })
        self.assertEqual(response.status_code, 200)
        result = response.get_json()
        self.assertIs(result['saved'], False)
        self.assertEqual(result['score'], len(questions))
        self.assertEqual(result['total'], len(questions))
        self.assertEqual(result['percentage'], 100)
        self.assertEqual([r['explanation'] for r in result['results']],
                         [q['explanation'] for q in questions])
        self.assertEqual(db.get_quiz_history(10), before)
