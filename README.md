# Standard Bearer Academy

A comprehensive K-12 Homeschool Learning Management System (LMS) built with Python/Flask, featuring **115 courses**, **675 lessons** and **117 practice quizzes** across **10 subjects**, all rooted in a conservative, Judeo-Evangelical Christian, Creation-based (Young Earth/Biblical) worldview.

The [Grade 1 scope and sequence](SCOPE_SEQUENCE.md) pairs a suggested
36-week plan at `/plan/grade1` with 42 existing lessons. Grade 1 math pilots two unit quizzes
alongside the original course quiz.

For the static curriculum ZIP, see [Build and verify a static release](STATIC_RELEASE.md). The instructions below also cover the separate Flask application.

> *"Train up a child in the way he should go; even when he is old he will not depart from it."* — Proverbs 22:6

The free static site is hosted on **AI OS Web Studio**. The owner uses
**Update from ZIP** and **Re-publish**. The Replit deployment has ended.
Public practice runs in the browser without accounts or saved progress.
The optional family features below belong to the separate Flask application.
Public enrollment remains closed pending #148 and #149.

---

## Table of Contents

- [Features](#features)
- [Curriculum](#curriculum)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [Database Schema](#database-schema)
- [Content System](#content-system)
- [SEO & Discoverability](#seo--discoverability)
- [Roadmap](#roadmap)
- [Contact](#contact)

---

## Features

- **115 courses** spanning PreK through 12th Grade across 10 subjects
- **907 JSON files for courses, lessons and quizzes** with automatic course discovery
- **Interactive quizzes** with instant scoring, detailed explanations, and unlimited retakes
- **Local Flask application only** — student profiles and PostgreSQL quiz histories
- **Responsive design** that works on desktop, laptop, tablet, and mobile
- **25-question FAQ** organized into 6 categories with accordion behavior
- **Full SEO/AEO/GEO/SMO optimization** — structured data, sitemap, social cards, and AI crawler support
- **Legal pages** — About Us, Privacy Policy, and Terms of Use
- **Public beta mode** — open access for content review with no account required

---

## Curriculum

See the [assessment review](ASSESSMENT_REVIEW.md), [inventory](CURRICULUM_INVENTORY.md) and
[editorial guide](CURRICULUM_REVIEW.md). To refresh the report after a content
change, run `uv run --locked python curriculum_audit.py --write` and review the diff.
The source and report stay outside the release ZIP.

### Grade Levels (14 total)
PreK, Kindergarten, and 1st through 12th Grade.

### Subjects (10 total)

| Subject | Grade Range | Worldview Focus |
|---|---|---|
| Science | PreK–12 | Young Earth Creationism, Intelligent Design, literal Genesis |
| Mathematics | PreK–12 | Standard curriculum with Biblical stewardship applications |
| Reading & Language Arts | PreK–12 | Phonics-based, Christian literary tradition |
| History & Social Studies | PreK–12 | Providential history, Western Civilization |
| Bible & Scripture | PreK–12 | Old and New Testament, age-appropriate depth |
| Civics & Government | PreK–12 | Constitutional originalism, Biblical basis for law |
| Art & Science Projects | PreK–8 | Hands-on STEAM creativity |
| Technology | 6–12 | Digital citizenship, programming, AI ethics |
| Creative Writing | 6–12 | Writing as worship and craft |
| Life Skills | 6–12 | Financial literacy, home economics, career prep |

### Lesson Formats

- **Elementary (PreK–5):** memory verse, learning objective, lesson content, hands-on activity, discussion questions
- **Middle/High School (6–12):** scripture connection sidebar, structured content with headings, key concepts, reflection questions, primary source references (high school)

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.11 + Flask |
| Database | PostgreSQL |
| Templating | Jinja2 |
| Frontend | Vanilla CSS + JavaScript |
| Content Storage | JSON files (file-based curriculum) |
| Analytics | No embedded Google Analytics tag |
| Server | Flask (dev) / Gunicorn (production), port 5000 |

---

## Project Structure

```
app.py                      # Flask application and public routes
accounts.py                 # Parent authentication and private family routes
reports.py                  # Family and student report queries and totals
content_loader.py           # JSON file-based curriculum content loader
db.py                       # Database utilities for progress/quiz tracking
lessons/                    # All curriculum content as JSON files
  <grade>/<subject>/        # course.json + lesson files + quiz files
templates/
  base.html                 # Base template with header, nav, footer, meta tags
  index.html                # Homepage with mission, subjects, FAQ
  dashboard.html            # Parent/Teacher course dashboard
  grade.html                # Grade level course listing
  course.html               # Course page listing lessons
  lesson.html               # Lesson detail (elementary format)
  lesson_civics.html        # Lesson detail (middle/high school format)
  quiz.html                 # Interactive quiz with optional shuffling
  static_quiz.html          # Browser-only grading
  about.html                # About Us page
  privacy.html              # Privacy Policy page
  terms.html                # Terms of Use page
static/
  css/style.css             # All styles
  js/                       # JavaScript
  images/                   # Social share image and assets
```

---

## Getting Started

### Prerequisites
- Python 3.11
- PostgreSQL database (connection provided via `DATABASE_URL` environment variable)

### Running the App

```bash
python app.py
```

The application runs on **port 5000**. The database tables are initialized automatically on startup via `init_db()`.

### Optional parent accounts

For local family testing only, set `ACADEMY_ACCESS=local` and a private
`ACADEMY_MAIL_OUTBOX` path, then bind Flask to 127.0.0.1. Use fictional data.
Use **Parent sign in** in the header, then **Create a family account**.
After verification open **Student privacy**, request the notice, enter its
separate code and the parent password, then choose **Allow student saving**.
Declining leaves practice available. Withdrawal stops future saves across
devices. Local permission cannot authorize public saving.
One parent email owns one family. Sign out on the private **My family** page.
Use **Add student** to register a nickname and grade, then **Select** before
opening a lesson or quiz. **Scores** lists each student's saved attempts. **Edit** updates
the nickname or grade. **Archive** retains history but clears active selections
on every device. **Restore** makes a student available for selection again.

Selection applies to one parent sign-in, shared by its browser tabs. Switching,
deselecting or signing out prevents an already open quiz from saving against a
different student. A signed-in family without a selection can practice without
saving. Signed-out attempts are graded without saving. A dashboard role never grants access to another student’s records.

### Parent verification and shared devices

New parents and existing parents without a verified address must enter their
email, password and the newest 16-character email code. Signing in again sends
a replacement. **Forgot your password?** sends a separate code. A successful
reset also confirms the address, signs out all devices and requires a new login.
Codes expire in 15 minutes. The database stores keyed digests. Use a stable,
shared `SESSION_SECRET` or `SECRET_KEY` across workers and restarts.

Use **Start student mode** before handing over a device. This locks parent pages
and changes immediately. Close any other tabs showing private information.
**Select** is for supervised use with parent controls open. Parent access locks
15 minutes after sign-in or unlock, even during activity. Learning continues.
Go to **My family** and enter the parent password to unlock and clear the active
selection. Sign out when finished. Keep saved passwords and email inaccessible
to students on shared devices.

### Account email

Set `ACADEMY_SMTP_HOST` and `ACADEMY_MAIL_FROM` in the server environment.
Use a STARTTLS relay on `ACADEMY_SMTP_PORT` (default 587). For authenticated
relays also set `ACADEMY_SMTP_USER` and `ACADEMY_SMTP_PASSWORD` as secrets.
Recovery mail is dispatched in a background thread. A worker restart may
interrupt delivery. Request a new code if needed. Verify actual delivery
with a controlled inbox and resolve the release conditions from review #140.

With `ACADEMY_ACCESS=local`, set `ACADEMY_MAIL_OUTBOX` to a private directory
outside the site and repository before starting Flask on 127.0.0.1. Loopback
requests then write messages to text files instead of sending email. Anyone
who can read them can reset accounts. Delete them after use. Leave this setting
unset on deployed servers. Without either delivery option registration and
recovery are unavailable. The automated tests capture messages locally.

### Managing family data

In **My family**, **Change password** takes the current password and a new
passphrase. This signs out every device and invalidates recovery codes.
Use **Export data** beside an active or archived student for a private JSON
download. It contains the profile, completed lessons and quiz attempts with
saved answers and feedback. Keep downloaded files secure.

**Delete student** clears all selections for that profile and permanently
removes its lesson and quiz history. **Delete family account** removes all
profiles, including archived students, and the parent account and sessions.
Each deletion requires the parent password and typing DELETE. Export first.
Archiving remains reversible. Guest history, logs, backups, delivered mail
and downloaded copies are separate from the live family records.

**Registration and student saving are closed by default.** Read the
[review](PRIVACY_REVIEW.md) and [operations plan](PRIVACY_OPERATIONS.md).
Use PostgreSQL 13 or newer for the built-in random UUID function. Public
workers require a migrated database. Never expose the development outbox.

### Student progress

With a student selected, open **Dashboard** or use **Student dashboard** in
My family. **Mark lesson complete** saves one completion per student and lesson.
The button does not save reflection text. Course checkmarks and percentages
use the current lesson list. Continue learning opens the first unfinished
lesson in the most recently studied unfinished course. Courses from other
grades with saved activity remain visible. Recent quizzes shows five attempts,
with a link to the full history. Switching students invalidates old lesson
and quiz forms. Reopen the lesson for the new student before saving.

### Parent reports

From **My family**, open **Family reports** or choose **Report** beside a
student. Reports use the signed-in parent’s family, independent of the
selected learner. Archived profiles are labeled and included. Sign out
before sharing a device if others should not see family records.

**From** and **Through** are inclusive calendar dates using the stored
completion timestamps. Leave either bound blank for an open range. Undated
entries appear only with no filters. The average gives each saved attempt
equal weight, including retakes, using the stored percentage. The family
average uses all attempts, not an average of student averages. Course bars
compare lessons completed within the period with the current course size.
Retired content stays in the history by ID. Use **Print report** to print or
save a copy through the browser.

### Deployment and test setup

Use HTTPS outside local development and a stable, random `SESSION_SECRET`
shared across workers. Without a configured key, each process generates a
temporary one and sessions cannot reliably survive restarts or worker changes.
Sessions expire after eight hours. Registration and login share ten-minute
attempt limits per email and source address. The application uses the direct
peer address, so check proxy behavior before deploying behind a shared proxy.

The Python suite exercises registration and isolation in a temporary cluster.
For an additional two-family Firefox test covering lessons, quiz retakes, dashboards, reports, access boundaries, password changes, JSON downloads and deletion, run the following **separately**
with Firefox and geckodriver on PATH. Set `ACADEMY_TEST_ADMIN_DSN` to a local
PostgreSQL connection string with host `127.0.0.1` and a role with CREATEDB.
Use a test server. The test creates and drops a uniquely named database.

```bash
uv run python -m unittest discover -s tests/browser -p parent_flow.py -v
```

### Quiz keyboard tests

Run the simulated DOM suite and the separate Firefox integration test from the project root.
Firefox and geckodriver must be on PATH (configured in `.replit`). Install the development
dependencies once in the active Python environment:

```bash
uv export --locked --only-group dev --no-emit-project | uv pip install -r -
node --test tests/quiz_retry.test.js
python -m unittest discover -s tests/browser -v
```

The browser test starts its own temporary Flask server and blocks score submissions.

### Local Gunicorn smoke test using the historical Replit command

Run the Gunicorn smoke test separately from the syntax-only `npm run build`:

```bash
python -m unittest discover -s tests -p test_gunicorn.py -v
```

It checks the `.replit` deployment command, starts both workers on a temporary Unix socket without project database access, and requests the homepage, a course, a lesson, and the sitemap. It can run alongside the development server.

### Environment Variables
- `DATABASE_URL` — PostgreSQL connection string (or individual `PG*` variables)
- `SESSION_SECRET` — stable random signing key shared by all workers. `SECRET_KEY` takes precedence if set.
- `FLASK_DEBUG` — set to `true` to enable debug mode (optional)

---

## Database Schema (PostgreSQL)

- **parents** — normalized email, password hash and creation time
- **families** — family name and unique parent owner
- **parent_sessions** — hashed session tokens, expiry times and per-session student selection
- **consent_events** — parent decisions, scope, notice version, environment and time
- **privacy_removals** — expiring random deletion markers for restore reconciliation
- **privacy_maintenance** — latest successful cleanup time
- **auth_limits** — temporary counters keyed by email and address digests
- **students** — `id`, `username`, `display_name`, family, grade level, archive status, `role`, `created_at`
- **completed_lessons** — `student_id`, `grade`, `subject`, `unit`, `lesson_id`, `completed_at`
- **quiz_scores** — `student_id`, `grade`, `subject`, `unit`, `quiz_id`, `score`, `total`, `percentage`, `answers` (JSONB)

---

## Content System

Lessons are stored as JSON files in `lessons/<grade>/<subject>/`. Each course includes:

- `course.json` — metadata, unit structure, quiz references and per-lesson assessment tasks
- Individual lesson JSON files
- Quiz JSON files with questions and explanations

**Template routing:** lessons containing a `scripture_connection` field render with `lesson_civics.html` (middle/high school); all others use `lesson.html` (elementary).

**Adding new courses:** create a directory under `lessons/`, add a `course.json` and lesson files. Map each question to one lesson as described in CURRICULUM_REVIEW.md and update the planned subject ranges if needed. The app discovers the courses and includes them in the sitemap and AI catalog files.

---

## SEO & Discoverability

- **Meta tags** — unique title, description, keywords, canonical URL on every page
- **Structured data (JSON-LD)** — EducationalOrganization, WebSite (with SearchAction), FAQPage, Course, LearningResource, Quiz, CollectionPage, BreadcrumbList
- **Open Graph & Twitter cards** — including a custom 1200×630 branded social share image
- **Dynamic XML sitemap** — `/sitemap.xml` generated from the catalog and public pages
- **AI crawler support** — `/robots.txt` permits 14 AI bots; `/llms.txt` and `/llms-full.txt` provide structured summaries and the full course catalog for AI systems

---

## Roadmap

The current public beta focuses on open content review. The foundation is in place to add full LMS functionality:

- Teacher accounts
- Parent/Teacher admin dashboard with assignment and grading tools
- Per-student transcripts and credit-hour tracking
- Diploma certificate generation
- Email notifications and course assignment workflows

---

## Contact

**Mike Mallek** — Founder
Email: [boundlessvolumes@gmail.com](mailto:boundlessvolumes@gmail.com)

---

*© 2026 Standard Bearer Academy — A Christ-Centered K-12 Homeschool Platform*
