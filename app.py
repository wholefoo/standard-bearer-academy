from flask import Flask, g, session, render_template, request, jsonify, redirect, url_for, Response, make_response, abort
import os
import privacy as safeguards
import retention
import grade1_plan
import secrets
from accounts import accounts, token_hash, transaction
import logging
from datetime import datetime
from uuid import UUID
from content_loader import (
    load_course, load_lesson, load_quiz, unit_quizzes,
    get_all_lessons_for_course, get_lesson_navigation,
    get_available_courses
)
from db import record_completed_lesson, record_quiz_score, init_db, selected_student, SelectionChanged
from flask_wtf import FlaskForm
from learning import read_progress, course_progress, dashboard_courses
import psycopg2

app = Flask(__name__)
# A fallback key is unique per process. Deployments must share a stable secret.
app.secret_key = os.getenv("SECRET_KEY") or os.getenv("SESSION_SECRET") or secrets.token_hex(32)
app.config.update(
    SESSION_COOKIE_NAME="academy_parent",
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=True,
    SESSION_REFRESH_EACH_REQUEST=False,
    PERMANENT_SESSION_LIFETIME=8 * 60 * 60,
)
app.register_blueprint(accounts)
retention.install(app)


@app.context_processor
def privacy_context():
    return dict(privacy_policy=safeguards.policy(), registration_open=request.blueprint == "accounts" and bool(safeguards.mode()))


@app.before_request
def protect_account_traffic():
    if request.endpoint == "submit_quiz":
        request.max_content_length = 65536
    if request.blueprint == "accounts" and not (request.is_secure or safeguards.loopback()):
        abort(403)


@app.after_request
def privacy_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers.setdefault("Content-Security-Policy",
        "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
    if request.is_secure:
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    if session.get("parent_token") or request.endpoint == "submit_quiz":
        response.headers["Cache-Control"] = "private, no-store"
    return response


# Release workers use a runtime role. Migrate with the deployment role first.
if os.getenv("ACADEMY_ACCESS") != "public" and os.getenv("ACADEMY_STATIC_BUILD") != "1":
    init_db()

GRADE_LEVELS = {
    "prek": {"name": "Pre-Kindergarten", "short": "PreK", "order": 0},
    "kindergarten": {"name": "Kindergarten", "short": "K", "order": 0.5},
    "grade1": {"name": "1st Grade", "short": "1st", "order": 1},
    "grade2": {"name": "2nd Grade", "short": "2nd", "order": 2},
    "grade3": {"name": "3rd Grade", "short": "3rd", "order": 3},
    "grade4": {"name": "4th Grade", "short": "4th", "order": 4},
    "grade5": {"name": "5th Grade", "short": "5th", "order": 5},
    "grade6": {"name": "6th Grade", "short": "6th", "order": 6},
    "grade7": {"name": "7th Grade", "short": "7th", "order": 7},
    "grade8": {"name": "8th Grade", "short": "8th", "order": 8},
    "grade9": {"name": "9th Grade", "short": "9th", "order": 9},
    "grade10": {"name": "10th Grade", "short": "10th", "order": 10},
    "grade11": {"name": "11th Grade", "short": "11th", "order": 11},
    "grade12": {"name": "12th Grade", "short": "12th", "order": 12},
}

SUBJECTS = {
    "science": {"name": "Science", "icon": "🔬"},
    "math": {"name": "Mathematics", "icon": "📐"},
    "reading": {"name": "Reading & Language Arts", "icon": "📖"},
    "history": {"name": "History & Social Studies", "icon": "🏛️"},
    "bible": {"name": "Bible & Scripture", "icon": "✝️"},
    "civics": {"name": "Civics & Government", "icon": "⚖️"},
    "technology": {"name": "Technology", "icon": "💻"},
    "creative_writing": {"name": "Creative Writing", "icon": "✍️"},
    "life_skills": {"name": "Life Skills", "icon": "🛠️"},
    "art_science_projects": {"name": "Art & Science Projects", "icon": "🎨"},
}

USER_ROLES = {
    "parent": {"name": "Parent / Teacher", "description": "Browse the curriculum and preview lessons for your family."},
    "teacher": {"name": "Teacher", "description": "Explore courses and prepare for class."},
    "student": {"name": "Student", "description": "Explore lessons and practice with quizzes."},
}


app.config["ACADEMY_GRADES"] = GRADE_LEVELS
app.config["ACADEMY_SUBJECTS"] = SUBJECTS


def get_subject_info(subject):
    return SUBJECTS.get(subject, {"name": subject.title(), "icon": "📚"})


@app.context_processor
def inject_seo_helpers():
    base_url = request.url_root.rstrip("/")
    return {
        "static_export": g.get("static_export", False),
        "canonical_url": request.base_url,
        "site_url": base_url,
        "social_image_url": f"{base_url}{url_for('static', filename='images/social-share.png')}",
    }


def get_curriculum_stats(available_courses=None):
    courses = available_courses if available_courses is not None else get_available_courses()
    lesson_count = 0
    quiz_count = 0
    for course_info in courses:
        lessons, course_data = get_all_lessons_for_course(course_info["grade"], course_info["subject"])
        lesson_count += len(lessons)
        if course_data and course_data.get("quiz_id"):
            quiz_count += 1 + len(unit_quizzes(course_data))
    return {
        "course_count": len(courses),
        "lesson_count": lesson_count,
        "quiz_count": quiz_count,
    }


@app.get("/plan/grade1")
def grade1_planner():
    return render_template("grade1_plan.html", subjects=grade1_plan.SUBJECTS,
                           terms=grade1_plan.TERMS, weeks=grade1_plan.build_plan())


@app.route("/health")
def health():
    return "ok", 200


@app.route("/")
def homepage():
    try:
        available_courses = get_available_courses()
    except Exception as e:
        logging.error(f"Error loading courses: {e}")
        available_courses = []
    return render_template("index.html", roles=USER_ROLES, grades=GRADE_LEVELS,
                           subjects=SUBJECTS, available_courses=available_courses,
                           curriculum_stats=get_curriculum_stats(available_courses))


@app.after_request
def private_learning_pages(response):
    if request.endpoint in {"lesson", "course", "dashboard", "complete_lesson"} and (
            session.get("parent_token") or request.method == "POST"):
        response.headers["Cache-Control"] = "private, no-store"
    return response


@app.route("/dashboard")
def dashboard():
    role = request.args.get("role")
    progress = read_progress() if role in (None, "student") else None
    if role is None and progress.student:
        role = "student"
    if role not in USER_ROLES:
        role = "parent"
    try:
        available_courses = get_available_courses()
    except Exception as e:
        logging.error(f"Error loading courses: {e}")
        available_courses = []
    cards = dashboard_courses(progress, available_courses) if progress and progress.student else []
    resume = next((c for c in cards if c["remaining"] and (c["done"] or c["attempts"])), None)
    return render_template("dashboard.html", role=role, roles=USER_ROLES,
                           progress=progress, cards=cards, resume=resume,
                           grades=GRADE_LEVELS, subjects=SUBJECTS,
                           available_courses=available_courses)


@app.route("/grade/<grade>")
def grade_page(grade):
    grade_info = GRADE_LEVELS.get(grade)
    if not grade_info:
        return redirect(url_for("homepage"))
    available_courses = get_available_courses()
    grade_courses = [c for c in available_courses if c["grade"] == grade]
    return render_template("grade.html", grade=grade, grade_info=grade_info,
                           grades=GRADE_LEVELS, subjects=SUBJECTS,
                           grade_courses=grade_courses)


@app.route("/course/<grade>/<subject>")
def course(grade, subject):
    grade_info = GRADE_LEVELS.get(grade)
    if not grade_info or subject not in SUBJECTS:
        abort(404)
    subject_info = get_subject_info(subject)

    lessons, course_data = get_all_lessons_for_course(grade, subject)
    if not course_data:
        abort(404)
    progress = read_progress((grade, subject))
    completed = progress.completed.get((grade, subject), set())
    return render_template("course.html", grade=grade, grade_info=grade_info,
                           progress=progress, completed=completed,
                           summary=course_progress(lessons, completed),
                           subject=subject, subject_info=subject_info,
                           lessons=lessons, course_data=course_data)


@app.route("/lesson/<grade>/<subject>/<lesson_id>")
def lesson(grade, subject, lesson_id):
    grade_info = GRADE_LEVELS.get(grade)
    if not grade_info or subject not in SUBJECTS:
        abort(404)
    subject_info = get_subject_info(subject)

    prev_lesson, lesson_data, next_lesson = get_lesson_navigation(grade, subject, lesson_id)
    if not lesson_data:
        return redirect(url_for("course", grade=grade, subject=subject))

    has_scripture_sidebar = "scripture_connection" in lesson_data
    progress = read_progress((grade, subject))
    completed = lesson_id in progress.completed.get((grade, subject), set())

    template = "lesson_civics.html" if has_scripture_sidebar else "lesson.html"

    return render_template(template, lesson=lesson_data, progress=progress,
                           completed=completed, completion_form=FlaskForm() if progress.student else None,
                           grade=grade, subject=subject,
                           grade_info=grade_info, subject_info=subject_info,
                           prev_lesson=prev_lesson, next_lesson=next_lesson,
                           course_data=load_course(grade, subject))


@app.post("/lesson/<grade>/<subject>/<lesson_id>/complete")
def complete_lesson(grade, subject, lesson_id):
    token = session.get("parent_token")
    if not token:
        return jsonify(error="Sign in and select a student, then reopen this lesson."), 401
    if not FlaskForm().validate_on_submit():
        return jsonify(error="Your sign-in changed or this form expired. Reopen the lesson before saving."), 400
    if grade not in GRADE_LEVELS or subject not in SUBJECTS:
        abort(404)
    _, item, _ = get_lesson_navigation(grade, subject, lesson_id)
    if not item:
        abort(404)
    try:
        record_completed_lesson(None, grade, subject, lesson_id, item.get("unit_id"),
                                session_hash=token_hash(token),
                                selection_key=request.form.get("selection"))
    except SelectionChanged:
        return jsonify(error="Student or sign-in changed. Check My family and reopen this lesson."), 409
    except (ConnectionError, psycopg2.Error):
        return jsonify(error="Couldn’t confirm completion. Please try again."), 503
    if request.accept_mimetypes.best == "application/json":
        return jsonify(completed=True)
    return redirect(url_for("lesson", grade=grade, subject=subject,
                            lesson_id=lesson_id, _anchor="lesson-progress"), code=303)


@app.route("/quiz/<grade>/<subject>")
@app.route("/quiz/unit/<grade>/<subject>/<unit_quiz>")
def quiz(grade, subject, unit_quiz=None):
    grade_info = GRADE_LEVELS.get(grade)
    if not grade_info or subject not in SUBJECTS:
        abort(404)
    subject_info = get_subject_info(subject)

    course_data = load_course(grade, subject)
    if not course_data:
        return redirect(url_for("course", grade=grade, subject=subject))

    if unit_quiz and unit_quiz not in unit_quizzes(course_data):
        abort(404)
    quiz_id = unit_quiz or course_data.get("quiz_id")
    quiz_data = load_quiz(grade, subject, quiz_id) if quiz_id else None
    if not quiz_data:
        return redirect(url_for("course", grade=grade, subject=subject))

    token = session.get("parent_token")
    learner = None
    if token:
        try:
            with transaction() as cur:
                learner = selected_student(cur, token_hash(token))
        except (ConnectionError, psycopg2.Error):
            app.logger.warning("Student selection unavailable. Serving a practice quiz.")
    assessment = course_data.get("assessment", {})
    if unit_quiz:
        review = {q["id"]: (q["lesson_id"], assessment[q["lesson_id"]]["task"])
                  for q in quiz_data["questions"]}
    else:
        review = {qid: (name, item["task"]) for name, item in assessment.items()
                  for qid in item["questions"]}
    response = make_response(render_template(
        "static_quiz.html" if g.get("static_export") else "quiz.html", questions=quiz_data["questions"], quiz_data=quiz_data,
        grade=grade, subject=subject, grade_info=grade_info, subject_info=subject_info,
        review_lessons=review,
        learner=learner, selection=learner["selection_key"] if learner else
        ("practice" if token else "guest")))
    response.headers["Cache-Control"] = "private, no-store"
    return response


@app.route("/api/quiz/submit", methods=["POST"])
def submit_quiz():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Submit the quiz as a JSON object."}), 400
    if "student_id" in data or "family_id" in data:
        return jsonify(error="Select a student on the family page."), 400
    answers = data.get("answers")
    grade = data.get("grade", "")
    subject = data.get("subject", "")
    attempt_id = None
    if "attempt_id" in data:
        try:
            attempt_id = str(UUID(str(data["attempt_id"])))
        except ValueError:
            return jsonify({"error": "Invalid quiz attempt identifier."}), 400

    course_data = load_course(grade, subject)
    if not course_data:
        return jsonify({"error": "Course not found"}), 404

    primary = course_data.get("quiz_id")
    quiz_id = data.get("quiz_id", primary)
    units = unit_quizzes(course_data)
    if not primary or not isinstance(quiz_id, str) or (quiz_id != primary and quiz_id not in units):
        return jsonify({"error": "Quiz not found"}), 404

    quiz_data = load_quiz(grade, subject, quiz_id)
    if not quiz_data:
        return jsonify({"error": "Quiz not found"}), 404

    questions = quiz_data["questions"]
    if not isinstance(answers, dict) or answers.keys() != {str(q["id"]) for q in questions}:
        return jsonify({"error": "Provide one answer for every question and no extra answers."}), 400

    for q in questions:
        index = answers[str(q["id"])]
        if type(index) is not int or not 0 <= index < len(q["options"]):
            return jsonify({"error": f"Select a valid option for question {q['id']}."}), 400

    results = []
    score = 0
    total = len(questions)

    for q in questions:
        user_answer = answers[str(q["id"])]
        is_correct = user_answer == q["correct"]
        if is_correct:
            score += 1
        results.append({
            "id": q["id"],
            "correct": is_correct,
            "correct_answer": q["correct"],
            "user_answer": user_answer,
            "explanation": q.get("explanation") or ""
        })

    percentage = round((score / total) * 100) if total > 0 else 0

    token = session.get("parent_token")
    selection = data.get("selection", "guest")
    feedback = dict(score=score, total=total, percentage=percentage, results=results)
    if selection == "practice" or (not token and selection == "guest"):
        return jsonify(saved=False, save_reason="practice", **feedback)
    if token and isinstance(selection, str) and len(selection) == 64 and attempt_id:
        recipient = dict(student_id=None, session_hash=token_hash(token), selection_key=selection)
    else:
        # Never fall back to a guest write after a login, logout or expired cookie.
        return jsonify(saved=False, save_reason="selection_changed", **feedback)

    try:
        previous = record_quiz_score(
            **recipient,
            grade=grade,
            subject=subject,
            quiz_id=quiz_id,
            unit=units[quiz_id]["id"] if quiz_id in units else None,
            score=score,
            total=total,
            percentage=percentage,
            answers=answers,
            attempt_id=attempt_id,
            results=results if attempt_id else None,
        )
        if previous is not None:
            if previous.pop("answers") != answers:
                return jsonify({"error": "Attempt already saved with different answers."}), 409
            return jsonify(saved=True, **previous)
        return jsonify(saved=True, **feedback)
    except SelectionChanged:
        return jsonify(saved=False, save_reason="selection_changed", **feedback)
    except Exception as e:
        app.logger.error("Failed to save quiz score (%s)", type(e).__name__)
        return jsonify(saved=False, **feedback)


@app.route("/about")
def about():
    return render_template("about.html", grades=GRADE_LEVELS, subjects=SUBJECTS,
                           available_courses=get_available_courses())


@app.route("/privacy")
def privacy():
    return render_template("static_privacy.html" if g.get("static_export") else "privacy.html")


@app.route("/terms")
def terms():
    return render_template("terms.html")


@app.route("/robots.txt")
def robots_txt():
    base_url = request.url_root.rstrip("/")
    content = f"""User-agent: *
Allow: /
{"" if g.get("static_export") else "Disallow: /api/"}

User-agent: GPTBot
Allow: /

User-agent: ChatGPT-User
Allow: /

User-agent: Google-Extended
Allow: /

User-agent: Anthropic-AI
Allow: /

User-agent: ClaudeBot
Allow: /

User-agent: Bytespider
Allow: /

User-agent: CCBot
Allow: /

User-agent: PerplexityBot
Allow: /

User-agent: cohere-ai
Allow: /

User-agent: Meta-ExternalAgent
Allow: /

User-agent: FacebookBot
Allow: /

User-agent: Diffbot
Allow: /

User-agent: OAI-SearchBot
Allow: /

Sitemap: {base_url}/sitemap.xml
"""
    return Response(content, mimetype="text/plain")


@app.route("/sitemap.xml")
def sitemap_xml():
    base_url = request.url_root.rstrip("/")
    today = g.get("release_date") or datetime.now().strftime("%Y-%m-%d")
    available_courses = get_available_courses()

    pages = [dict(loc=base_url + "/plan/grade1", priority="0.7", changefreq="monthly")]
    pages.append({"loc": f"{base_url}/", "priority": "1.0", "changefreq": "weekly"})
    pages.append({"loc": f"{base_url}/dashboard", "priority": "0.9", "changefreq": "weekly"})
    pages.append({"loc": f"{base_url}/about", "priority": "0.6", "changefreq": "monthly"})
    pages.append({"loc": f"{base_url}/privacy", "priority": "0.4", "changefreq": "yearly"})
    pages.append({"loc": f"{base_url}/terms", "priority": "0.4", "changefreq": "yearly"})
    pages.append({"loc": f"{base_url}/llms.txt", "priority": "0.3", "changefreq": "monthly"})
    pages.append({"loc": f"{base_url}/llms-full.txt", "priority": "0.3", "changefreq": "monthly"})

    for grade_key in GRADE_LEVELS:
        pages.append({"loc": f"{base_url}/grade/{grade_key}", "priority": "0.8", "changefreq": "monthly"})

    for c in available_courses:
        pages.append({"loc": f"{base_url}/course/{c['grade']}/{c['subject']}", "priority": "0.7", "changefreq": "monthly"})
        course_data = load_course(c["grade"], c["subject"])
        if course_data:
            lessons, _ = get_all_lessons_for_course(c["grade"], c["subject"])
            for lesson in lessons:
                pages.append({"loc": f"{base_url}/lesson/{c['grade']}/{c['subject']}/{lesson['id']}", "priority": "0.6", "changefreq": "monthly"})
            if course_data.get("quiz_id"):
                pages.append({"loc": f"{base_url}/quiz/{c['grade']}/{c['subject']}", "priority": "0.5", "changefreq": "monthly"})

                for qid in unit_quizzes(course_data):
                    pages.append(dict(loc=f"{base_url}/quiz/unit/{c['grade']}/{c['subject']}/{qid}",
                                      priority="0.5", changefreq="monthly"))

    xml = '<?xml version="1.0" encoding="UTF-8"?>\n'
    xml += '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    for page in pages:
        xml += "  <url>\n"
        xml += f"    <loc>{page['loc']}</loc>\n"
        xml += f"    <lastmod>{today}</lastmod>\n"
        xml += f"    <changefreq>{page['changefreq']}</changefreq>\n"
        xml += f"    <priority>{page['priority']}</priority>\n"
        xml += "  </url>\n"
    xml += "</urlset>"

    response = make_response(xml)
    response.headers["Content-Type"] = "application/xml"
    return response


@app.route("/llms.txt")
def llms_txt():
    technology = ("- Static pages, no account needed\n- Quizzes are graded in the browser without saving scores"
                  if g.get("static_export") else """- Built with Python/Flask
- PostgreSQL database for progress tracking
- JSON-based curriculum content""")
    available_courses = get_available_courses()
    stats = get_curriculum_stats(available_courses)
    content = f"""# Standard Bearer Academy

## About
Standard Bearer Academy is a comprehensive K-12 homeschool learning management system (LMS) offering {stats['course_count']} courses across {len(SUBJECTS)} subjects, all from a conservative, Judeo-Evangelical Christian, Creation-based (Young Earth/Biblical) worldview.

## Contact
- Email: boundlessvolumes@gmail.com
- Founded by: Mike Mallek

## Subjects ({len(SUBJECTS)} total)
- Science (PreK-12): Creation-based, Young Earth Creationist, Intelligent Design perspective
- Mathematics (PreK-12): Standard curriculum with Biblical stewardship applications
- Reading & Language Arts (PreK-12): Phonics-based, Biblical values, Christian literary analysis
- History & Social Studies (PreK-12): Providential history, Western Civilization, American Exceptionalism
- Bible & Scripture (PreK-12): Direct Scripture study, Old and New Testament, age-appropriate
- Civics & Government (PreK-12): Constitutional originalism, Biblical basis for government, limited government
- Art & Science Projects (PreK-8): Hands-on STEAM projects, experiments, crafts exploring God's creation
- Technology (6-12): Digital citizenship, programming, cybersecurity, AI, Biblical stewardship of tools
- Creative Writing (6-12): Fiction, poetry, nonfiction — writing as worship, storytelling to glorify God
- Life Skills (6-12): Financial literacy, home economics, career prep, independent living, Biblical stewardship

## Grade Levels
PreK, Kindergarten, 1st Grade through 12th Grade ({len(GRADE_LEVELS)} levels total)

## Curriculum Stats
- {stats['course_count']} courses
- {stats['lesson_count']} lessons
- {stats['quiz_count']} practice quizzes
- Free and open during beta

## Lesson Formats
- Elementary (PreK-5): Memory verse, objective, content, hands-on activity, discussion questions
- Middle/High School (6-12): Scripture connection sidebar, detailed content sections, key concepts, reflection questions, primary sources (high school)

## Worldview
All content strictly adheres to:
- Politically conservative perspective
- Judeo-Evangelical Christian theology
- Young Earth Creationism (literal Genesis, 6-day creation, ~6,000-10,000 year old earth)
- Providential history (God's hand in human events)
- Constitutional originalism
- Biblical basis for ethics, government, and education

## Technology
{technology}
- Responsive web design

## Key Pages
- Homepage: /
- Dashboard: /dashboard
- About Us: /about
- Privacy Policy: /privacy
- Terms of Use: /terms
- Sitemap: /sitemap.xml
- Full Course Catalog: /llms-full.txt
"""
    return Response(content, mimetype="text/plain")


@app.route("/llms-full.txt")
def llms_full_txt():
    base_url = request.url_root.rstrip("/")
    available_courses = get_available_courses()
    stats = get_curriculum_stats(available_courses)
    content = f"""# Standard Bearer Academy — Full Course Catalog

> url: {base_url}
> contact: boundlessvolumes@gmail.com
> founder: Mike Mallek

## Overview
{stats['course_count']} courses, {stats['lesson_count']} lessons, and {stats['quiz_count']} quizzes across {len(SUBJECTS)} subjects, PreK through 12th Grade.
All content from a conservative, Judeo-Evangelical Christian, Creation-based worldview.
Free to use during beta.

## Pages
- Homepage: {base_url}/
- Dashboard: {base_url}/dashboard
- About Us: {base_url}/about
- Privacy Policy: {base_url}/privacy
- Terms of Use: {base_url}/terms
- Robots.txt: {base_url}/robots.txt
- Sitemap: {base_url}/sitemap.xml

## Grade Level Pages
"""
    for grade_key, grade_info in GRADE_LEVELS.items():
        content += f"- {grade_info['name']}: {base_url}/grade/{grade_key}\n"

    content += "\n## Complete Course Listing\n"
    current_grade = ""
    for c in sorted(available_courses, key=lambda x: (GRADE_LEVELS.get(x["grade"], {}).get("order", 99), x["subject"])):
        grade_name = GRADE_LEVELS.get(c["grade"], {}).get("name", c["grade"])
        if grade_name != current_grade:
            current_grade = grade_name
            content += f"\n### {current_grade}\n"
        subject_name = SUBJECTS.get(c["subject"], {}).get("name", c["subject"])
        content += f"- {subject_name}: {c['title']} ({base_url}/course/{c['grade']}/{c['subject']})\n"
        lessons, course_data = get_all_lessons_for_course(c["grade"], c["subject"])
        for lesson_info in lessons:
            content += f"  - Lesson: {lesson_info['title']} ({base_url}/lesson/{c['grade']}/{c['subject']}/{lesson_info['id']})\n"
        if course_data and course_data.get("quiz_id"):
            content += f"  - Quiz: {base_url}/quiz/{c['grade']}/{c['subject']}\n"

            for qid in unit_quizzes(course_data):
                content += f"  - Unit quiz: {base_url}/quiz/unit/{c['grade']}/{c['subject']}/{qid}\n"

    return Response(content, mimetype="text/plain")


if __name__ == "__main__":
    debug_mode = os.environ.get("FLASK_DEBUG", "false").lower() == "true"
    app.run(host="0.0.0.0", port=5000, debug=debug_mode)
