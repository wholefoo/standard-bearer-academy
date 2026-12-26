import os
import privacy
import logging
from contextlib import closing
import psycopg2
from psycopg2.extras import RealDictCursor, Json

logger = logging.getLogger(__name__)


def get_db():
    if os.getenv("ACADEMY_STATIC_BUILD") == "1":
        raise RuntimeError("Database access is forbidden during static generation")
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        pghost = os.environ.get("PGHOST")
        pgport = os.environ.get("PGPORT", "5432")
        pguser = os.environ.get("PGUSER")
        pgpassword = os.environ.get("PGPASSWORD")
        pgdatabase = os.environ.get("PGDATABASE")
        if pghost and pguser and pgdatabase:
            database_url = f"postgresql://{pguser}:{pgpassword}@{pghost}:{pgport}/{pgdatabase}"
        else:
            raise ConnectionError("No database connection info available")
    return psycopg2.connect(database_url, cursor_factory=RealDictCursor)


def init_db():
    try:
        with closing(get_db()) as conn, conn, conn.cursor() as cur:
            # IF NOT EXISTS alone can race when workers create the same sequence.
            cur.execute("SELECT pg_advisory_xact_lock(hashtext('academy.init_db'))")
            cur.execute("""
                CREATE TABLE IF NOT EXISTS parents (
                    id BIGSERIAL PRIMARY KEY,
                    email VARCHAR(254) UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
                );
                ALTER TABLE parents
                    ADD COLUMN IF NOT EXISTS recovery_id UUID NOT NULL DEFAULT gen_random_uuid(),
                    ADD COLUMN IF NOT EXISTS pending_signup BOOLEAN NOT NULL DEFAULT FALSE,
                    ADD COLUMN IF NOT EXISTS last_login TIMESTAMPTZ NOT NULL DEFAULT now(),
                    ADD COLUMN IF NOT EXISTS consent_version TEXT,
                    ADD COLUMN IF NOT EXISTS consent_mode TEXT,
                    ADD COLUMN IF NOT EXISTS withdrawn_at TIMESTAMPTZ,
                    ADD COLUMN IF NOT EXISTS consent_hash TEXT,
                    ADD COLUMN IF NOT EXISTS consent_expires TIMESTAMPTZ,
                    ADD COLUMN IF NOT EXISTS email_verified_at TIMESTAMPTZ,
                    ADD COLUMN IF NOT EXISTS verification_hash TEXT,
                    ADD COLUMN IF NOT EXISTS verification_expires TIMESTAMPTZ,
                    ADD COLUMN IF NOT EXISTS reset_hash TEXT,
                    ADD COLUMN IF NOT EXISTS reset_expires TIMESTAMPTZ;
                CREATE TABLE IF NOT EXISTS privacy_maintenance (
                    singleton BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (singleton),
                    completed_at TIMESTAMPTZ NOT NULL DEFAULT now()
                );
                CREATE TABLE IF NOT EXISTS privacy_removals (
                    recovery_id UUID PRIMARY KEY,
                    removed_at TIMESTAMPTZ NOT NULL DEFAULT now()
                );
                CREATE TABLE IF NOT EXISTS consent_events (
                    id BIGSERIAL PRIMARY KEY,
                    parent_id BIGINT NOT NULL REFERENCES parents(id) ON DELETE CASCADE,
                    notice_version TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    decision TEXT NOT NULL CHECK (decision IN ('grant', 'decline', 'withdraw')),
                    environment TEXT NOT NULL,
                    decided_at TIMESTAMPTZ NOT NULL DEFAULT now()
                );
                CREATE INDEX IF NOT EXISTS consent_parent ON consent_events(parent_id, id);
                CREATE TABLE IF NOT EXISTS families (
                    id BIGSERIAL PRIMARY KEY,
                    owner_id BIGINT UNIQUE NOT NULL REFERENCES parents(id),
                    name VARCHAR(80) NOT NULL CHECK (btrim(name) <> '')
                );
                CREATE TABLE IF NOT EXISTS parent_sessions (
                    token_hash TEXT PRIMARY KEY,
                    parent_id BIGINT NOT NULL REFERENCES parents(id) ON DELETE CASCADE,
                    expires_at TIMESTAMPTZ NOT NULL
                );
                CREATE INDEX IF NOT EXISTS parent_session_expiry ON parent_sessions(expires_at);
                CREATE TABLE IF NOT EXISTS auth_limits (
                    bucket TEXT PRIMARY KEY,
                    attempts INTEGER NOT NULL,
                    expires_at TIMESTAMPTZ NOT NULL
                );
                CREATE INDEX IF NOT EXISTS auth_limit_expiry ON auth_limits(expires_at);
                CREATE TABLE IF NOT EXISTS students (
                    id SERIAL PRIMARY KEY,
                    username VARCHAR(100) UNIQUE NOT NULL,
                    display_name VARCHAR(200),
                    role VARCHAR(50) DEFAULT 'student',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                -- Existing students (including guest 1) remain unassigned.
                ALTER TABLE students
                    ADD COLUMN IF NOT EXISTS recovery_id UUID NOT NULL DEFAULT gen_random_uuid(),
                    ADD COLUMN IF NOT EXISTS family_id BIGINT REFERENCES families(id),
                    ADD COLUMN IF NOT EXISTS grade_level VARCHAR(32),
                    ADD COLUMN IF NOT EXISTS archived BOOLEAN NOT NULL DEFAULT FALSE;
                CREATE UNIQUE INDEX IF NOT EXISTS family_student_name
                    ON students (family_id, lower(display_name)) WHERE family_id IS NOT NULL;
                ALTER TABLE parent_sessions
                    ADD COLUMN IF NOT EXISTS student_id INTEGER REFERENCES students(id) ON DELETE SET NULL,
                    ADD COLUMN IF NOT EXISTS parent_until TIMESTAMPTZ,
                    ADD COLUMN IF NOT EXISTS selection_key VARCHAR(64);
                CREATE TABLE IF NOT EXISTS completed_lessons (
                    id SERIAL PRIMARY KEY,
                    student_id INTEGER NOT NULL REFERENCES students(id),
                    grade VARCHAR(50) NOT NULL,
                    subject VARCHAR(50) NOT NULL,
                    unit VARCHAR(50),
                    lesson_id VARCHAR(100) NOT NULL,
                    completed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(student_id, grade, subject, lesson_id)
                );
                CREATE TABLE IF NOT EXISTS quiz_scores (
                    id SERIAL PRIMARY KEY,
                    student_id INTEGER NOT NULL REFERENCES students(id),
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
                -- Upgrade nullable columns without deleting or guessing ownership
                -- of legacy rows. NOT VALID still enforces the check on new writes.
                DO $upgrade$
                DECLARE
                    progress_table regclass;
                BEGIN
                    FOR progress_table IN
                        SELECT attrelid::regclass FROM pg_attribute
                        WHERE attrelid IN ('completed_lessons'::regclass, 'quiz_scores'::regclass)
                          AND attname = 'student_id' AND NOT attnotnull
                    LOOP
                        IF NOT EXISTS (
                            SELECT 1 FROM pg_constraint
                            WHERE conrelid = progress_table AND conname = 'student_id_required'
                        ) THEN
                            BEGIN
                                EXECUTE format('ALTER TABLE %s ALTER COLUMN student_id SET NOT NULL',
                                               progress_table);
                            EXCEPTION WHEN not_null_violation THEN
                                EXECUTE format('ALTER TABLE %s ADD CONSTRAINT student_id_required
                                                CHECK (student_id IS NOT NULL) NOT VALID',
                                               progress_table);
                            END;
                        END IF;
                    END LOOP;
                END $upgrade$;
                -- Older scores have no attempt key and remain distinct.
                ALTER TABLE quiz_scores ADD COLUMN IF NOT EXISTS attempt_id UUID,
                                        ADD COLUMN IF NOT EXISTS results JSONB;
                CREATE UNIQUE INDEX IF NOT EXISTS quiz_scores_attempt
                    ON quiz_scores (student_id, grade, subject, quiz_id, attempt_id);
                -- Keep inserts from advancing the sequence during the check.
                LOCK TABLE students IN SHARE ROW EXCLUSIVE MODE;
                INSERT INTO students (id, username, display_name, role)
                VALUES (1, 'default', 'Default Student', 'student')
                ON CONFLICT (id) DO NOTHING;

                -- An uncalled SERIAL sequence returns last_value on its first use.
                SELECT setval('students_id_seq', max_id)
                FROM students_id_seq, (SELECT MAX(id) AS max_id FROM students) AS existing
                WHERE last_value < max_id OR (last_value = max_id AND NOT is_called);

                SELECT 1 FROM students WHERE id = 1 AND username <> 'default';
            """)
            guest_mismatch = cur.fetchone() is not None
        if guest_mismatch:
            logger.warning("Guest account mismatch: student ID 1 is not the default account")
        else:
            logger.info("Database initialized successfully")
    except Exception as e:
        logger.warning("Database initialization skipped: %s", type(e).__name__)


def record_completed_lesson(student_id, grade, subject, lesson_id, unit=None, *,
                            session_hash=None, selection_key=None):
    if student_id is None and session_hash is None:
        raise ValueError("student_id is required")
    conn = get_db()
    try:
        with conn.cursor() as cur:
            if session_hash is not None:
                student_id = verify_selection(cur, session_hash, selection_key)
            cur.execute("""
                INSERT INTO completed_lessons (student_id, grade, subject, unit, lesson_id)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (student_id, grade, subject, lesson_id) DO NOTHING
            """, (student_id, grade, subject, unit, lesson_id))
        conn.commit()
    finally:
        conn.close()


class SelectionChanged(Exception):
    """The quiz was opened for a different session or student."""


def selected_student(cur, session_hash):
    # The shared locks keep selection, membership and expiry checks in the
    # same transaction as an insert or replay. Switches wait for that write.
    cur.execute("""
        SELECT st.id, st.display_name, st.grade_level, ps.selection_key
        FROM parent_sessions ps
        JOIN parents p ON p.id = ps.parent_id AND p.email_verified_at IS NOT NULL
        JOIN families f ON f.owner_id = ps.parent_id
        JOIN students st ON st.family_id = f.id AND st.id = ps.student_id
        WHERE ps.token_hash = %s AND ps.expires_at > now()
          AND p.consent_version=%s AND p.consent_mode=%s
          AND NOT st.archived AND st.role = 'student' AND st.id <> 1
          AND ps.selection_key IS NOT NULL
        FOR SHARE OF ps, f, st
    """, (session_hash, privacy.VERSION, privacy.mode()))
    return cur.fetchone()


def verify_selection(cur, session_hash, selection_key):
    student = selected_student(cur, session_hash)
    if not student or student["selection_key"] != selection_key:
        raise SelectionChanged()
    return student["id"]


def record_quiz_score(student_id, grade, subject, quiz_id, score, total, percentage,
                      answers=None, unit=None, *, attempt_id=None, results=None,
                      expected_username=None, session_hash=None, selection_key=None):
    if student_id is None and session_hash is None:
        raise ValueError("student_id is required")
    conn = get_db()
    try:
        with conn.cursor() as cur:
            if session_hash is not None:
                student_id = verify_selection(cur, session_hash, selection_key)
            elif expected_username is not None:
                # Prevent a rename between the identity check and insert or replay.
                cur.execute("""
                    SELECT 1 FROM students WHERE id = %s AND username = %s AND family_id IS NULL FOR SHARE
                """, (student_id, expected_username))
                if cur.fetchone() is None:
                    raise ValueError("Quiz score recipient does not match the expected account")
            cur.execute("""
                INSERT INTO quiz_scores (student_id, grade, subject, unit, quiz_id, score,
                                         total, percentage, answers, attempt_id, results)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (student_id, grade, subject, quiz_id, attempt_id) DO NOTHING
            """, (student_id, grade, subject, unit, quiz_id, score, total, percentage,
                  Json(answers) if answers else None, attempt_id,
                  Json(results) if results is not None else None))
            if cur.rowcount == 0:
                # A separate statement sees the winner even if the insert waited on it.
                cur.execute("""
                    SELECT score, total, percentage, results, answers FROM quiz_scores
                    WHERE student_id = %s AND grade = %s AND subject = %s
                      AND quiz_id = %s AND attempt_id = %s
                """, (student_id, grade, subject, quiz_id, attempt_id))
                return cur.fetchone()
        conn.commit()
    finally:
        conn.close()


def get_student_progress(student_id, grade=None, subject=None):
    conn = get_db()
    try:
        with conn.cursor() as cur:
            query = "SELECT * FROM completed_lessons WHERE student_id = %s"
            params = [student_id]
            if grade:
                query += " AND grade = %s"
                params.append(grade)
            if subject:
                query += " AND subject = %s"
                params.append(subject)
            query += " ORDER BY completed_at DESC"
            cur.execute(query, params)
            return cur.fetchall()
    finally:
        conn.close()


def get_quiz_history(student_id, grade=None, subject=None):
    conn = get_db()
    try:
        with conn.cursor() as cur:
            query = "SELECT * FROM quiz_scores WHERE student_id = %s"
            params = [student_id]
            if grade:
                query += " AND grade = %s"
                params.append(grade)
            if subject:
                query += " AND subject = %s"
                params.append(subject)
            query += " ORDER BY completed_at DESC NULLS LAST, id DESC"
            cur.execute(query, params)
            return cur.fetchall()
    finally:
        conn.close()
