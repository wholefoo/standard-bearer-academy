# Backlog

Unfinished work carried over from Replit, checked against the code on
December 26, 2026. Original Replit numbers are preserved. Phase 1 starts at #126.

**Coverage** says how much the current code already does:

- **Covered**: behavior and any requested test are both in place.
- **Partly**: the behavior or a related test exists, but something is missing.
- **Not covered**: still to do.

Of 102 items, 63 are covered, 15 are partly covered and 24 are not covered. Coverage was judged by reading the code and tests; the checks noted as
"confirmed" were also run.

## Phase 3A — Sprint 3 · Scope and sequence

See the [curriculum roadmap](SCOPE_SEQUENCE.md) and the Grade 1 teaching plan
at `/plan/grade1`. Coverage here concerns planning and the math pilot. Additional
lesson writing, classroom trials and academic approval (#164) remain open.

### #173 Establish a 36-week calendar (Covered)
- Four nine-week terms with room to repeat skills and adapt dates.

### #174 Sequence all seven Grade 1 subjects (Covered)
- Map the 42 lessons and nine quizzes to weeks. Validate coverage and
  distinguish linked resources from activities supplied by adults.

### #175 Define prerequisites and annual objectives (Covered)
- State an entry skill and observable end-of-year demonstration per subject.

### #176 Identify missing units and topics (Covered)
- Record gaps, the first teaching materials needed and priorities by subject.

### #177 Set daily and weekly expectations (Covered)
- Publish suggested session lengths, subject frequency and a practice routine.

### #178 Plan assessments and cumulative review (Covered)
- Combine linked tasks, short quizzes, four midterm checks, quarterly projects
  and repeated demonstrations. Keep static work samples offline.

### #179 Guide parents and teachers (Covered)
- Include preparation, group adaptations, alternatives and a three-level rubric.

### #180 Support multiple units and quizzes per course (Covered)
- Pilot two Grade 1 math units with separate checks, feedback and score IDs.
  Retain the course quiz. Test Flask, database retries and the static ZIP.

### #181 Plan expansion from Pre-K through Grade 12 (Covered)
- Define grade progression, development order and evidence for advancing.

## Phase 3A — Sprint 2 · Academic review and assessment alignment

See the [review record](ASSESSMENT_REVIEW.md) for the baseline, changes,
remaining gaps and Grade 1 course decisions.

### #167 Review the 41 similar prompt pairs (Covered)
- Record each original pair and the revised question IDs. Recheck all prompts
  at the same 80% threshold and retain purposeful practice across grades.

### #168 Review 105 flagged lessons (Covered)
- Identify related practice and give each flagged lesson a teacher check.
  Keep lexical matches separate from the evidence a learner can demonstrate.

### #169 Define measurable outcomes across the catalog (Covered)
- Add an observable task to all 675 lessons. Map every quiz question to a
  primary lesson and open that lesson from feedback without losing results.
  Test missing, duplicate and invalid links and both rendered lesson layouts.

### #170 Identify gaps and prerequisite needs (Covered)
- Document next teaching steps, including Grade 1 readiness checks and
  gaps in mathematics, writing, source interpretation and scientific reasoning.
  A full-year sequence is future curriculum development.

### #171 Strengthen assessment questions and distractors (Covered)
- Revise 84 prompts with examples, comparisons, error checks and worked
  applications. Preserve the distribution of correct answer positions.
  Confirm the review destinations and feedback after shuffling.

### #172 Review Grade 1 as the pilot (Covered)
- Review seven courses and 42 lessons. Include a readiness prompt per course,
  performance evidence for every lesson, specific content corrections and
  next teaching steps. Retain the distinction between desk review and approval.

## Phase 3A — Sprint 1 · Curriculum integrity

### #156 Update project documentation and hosting status (Covered)
- Identify AI OS Web Studio as the static host, record the end of the Replit
  deployment and separate public features from local Flask account workflows.

### #157 Generate a curriculum inventory and coverage report (Covered)
- [Inventory](CURRICULUM_INVENTORY.md) compares the course manifests against
  grade and subject expectations. A test detects stale output.

### #158 Write missing quiz explanations (Covered)
- Added 78 explanations across nine History, Civics and Bible quizzes.
  Each of the 954 practice questions now includes feedback.

### #159 Require instructional explanations (Covered)
- Require a reason, example or worked step in editorial review. Reject missing,
  blank, very short, placeholder and simple answer-only feedback during checks.
  Firefox checks that the correct text and feedback appear after shuffling.

### #160 Rebalance correct answer positions (Covered)
- Redistribute correct choices across the authored quizzes. Let students
  optionally shuffle labels before answering. Retain source values when grading.

### #161 Detect excessive answer-position patterns (Covered)
- Check position coverage, concentration and runs within quizzes. Report the
  overall distribution for review with every inventory update.

### #162 Identify repetitive quiz prompts (Covered)
- List exact and near matches for editorial review using word overlap.
  A repeated topic across grades can be intentional.

### #163 Define and check lesson requirements (Covered)
- Validate teaching fields in both lesson layouts during inventory and export.
  Document standards for examples, practice, accessibility and accuracy.

### #164 Validate lesson outcomes against quiz coverage (Partly)
- Sprint 2 mapped all questions, reviewed flagged outcomes and added a Grade 1
  pilot. Continue academic review of the other grades, including demonstration
  and writing tasks. Resolve substantive gaps before claiming full coverage.

### #165 Describe the scope of public materials accurately (Covered)
- Describe short supplemental units and selected-topic practice quizzes in
  public pages, FAQ structured data and shared descriptions.

### #166 Establish an academic and editorial review guide (Covered)
- Follow the [review guide](CURRICULUM_REVIEW.md) for academic evidence,
  Scripture context, learning tasks, assessment quality and review decisions.

## Phase 2D — Static curriculum releases

### #150 Generate the public curriculum offline (Covered)
- Render the public pages from shared Flask templates and lesson JSON without
  PostgreSQL, credentials, a running app or a crawl of the live site.

### #151 Offer browser-only practice quizzes (Covered)
- Grade locally with explanations and missed-question navigation. Leave out
  score writes, retry requests and account controls. Answer keys are public.

### #152 Separate static privacy and account behavior (Covered)
- Include the static notice. Exclude analytics, enrollment, profile navigation,
  saved completion and API calls. Owner review under #148 and #149 stays open.

### #153 Validate the entire catalog (Covered)
- Check curriculum references, quiz keys, links, reachability, structured data,
  canonicals, sitemap coverage and allowed resources. Fail on invalid input.

### #154 Package and verify releases (Covered)
- Build a versioned ZIP and separate SHA-256 manifest. Verify against a fresh
  render and reject missing, duplicate, unexpected or changed files.

### #155 Test and document the handoff (Covered)
- Run negative validation tests and Firefox practice against a local ZIP.
  Document the static file layout, verification and rollback in STATIC_RELEASE.md.
  Server administration remains with the owner and Claude Code.

## Phase 2C — Privacy safeguards and production readiness

### #141 Default to closed enrollment (Covered)
- Gate registration, student creation, selection and progress writes. Preserve
  guest practice, parent withdrawal, review, export and deletion. Isolate local testing.

### #142 Stop saving guest quizzes (Covered)
- Grade without storing guest attempts. Offer cleanup of legacy default guest
  scores without touching a different student at the reserved ID.

### #143 Parent notice and choice (Covered)
- Send a versioned notice and independent code, require password confirmation,
  send a receipt and log decisions. Test refusal, withdrawal, stale tabs and
  notice changes. The internal-use email method still needs approval under #149.

### #144 Retention and erasure tools (Covered)
- Preview and apply expiry rules for pending registrations, inactive families,
  withdrawn profiles, authentication records, decisions and removal markers.
  Pause public collection if daily maintenance falls behind.

### #145 Safeguard restored backups (Covered)
- Journal random removal identifiers, reconcile an isolated restored database,
  disable old credentials and require fresh permission. Test restored rows.

### #146 Production checks and browser safeguards (Covered)
- Require secure account traffic, restrict browser resources, redact database
  errors and check deployment configuration, TLS, privileges and review dates.

### #147 Write security and parent-rights procedures (Covered)
- Document responsibility, risk reviews, incident handling, account recovery,
  requests and service-provider escalation in [the release plan](PRIVACY_OPERATIONS.md).

### #148 Verify vendors and the deployed environment (Partly)
- Inventory providers and record evidence. Obtain agreements, confirm log,
  email and backup limits, test scheduled jobs and restore, check real browser
  traffic and mail delivery, and review legacy analytics.

### #149 Approve public release (Partly)
- Keep release closed until owner and legal review confirm coverage, notice,
  consent method, retention schedule and security program. Record actual
  operator contacts, assigned roles, approvals and evidence before activation.

## Phase 2A — Parent account security and family privacy

### #134 Verify parent email (Covered)
- Require proof of mailbox access for new and existing parents. Sign in again
  to replace a lost or expired code. Check expiry, reuse and delivery failures.

### #135 Recover a forgotten password (Covered)
- Send a separate single-use reset code, limit requests, enforce the password
  policy, invalidate all sessions and require a fresh sign-in.

### #136 Protect parent controls on shared devices (Covered)
- Lock reports, scores, profile changes and student switching in student mode
  and after 15 minutes of parent access. Keep selected-student learning available.
  Test direct requests, password unlock and stale browser tabs.

## Phase 2B — Parent controls and children’s privacy

### #137 Change a known password (Covered)
- Let a signed-in parent confirm the current password and choose a replacement.
  Revoke previous sessions and outstanding codes.

### #138 Delete a family account (Covered)
- Require fresh authentication and explicit confirmation. Explain and test
  what happens to profiles, progress, credentials and sessions.

### #139 Export and delete student data (Covered)
- Let a parent download one student's records and permanently remove that
  student's data separately from reversible archiving. Test family isolation.

### #140 Review children's privacy before public registration (Covered)
- Review consent, data minimization, retention, third-party services and parent
  rights. Document the release decision and required changes before rollout.

- **Review result** — [Hold public registration](PRIVACY_REVIEW.md) pending
  operator, consent, service provider, retention and security work. The review
  is complete. Production approval remains outstanding.

## Phase 1 — Family accounts and student progress

### #126 Parent authentication and family accounts (Covered)
- **Sprint 1:** a parent can register a family, sign out, and return to a
  private family page. Public lessons and guest quiz history remain separate.
  Test registration, sign-in, isolation, session expiry and logout.

### #127 Student profiles (Covered)
- **Sprint 2:** let a parent add and manage several students within their
  family without collecting student email addresses. Test family boundaries.

### #128 Student selection and sessions (Covered)
- **Sprint 2:** select and switch the active student. Check membership on
  the server and clear the selection on logout or a change of family.

### #129 Individual quiz scores (Covered)
- **Sprint 2:** attribute attempts and retries to the selected student.
  Keep anonymous history separate and test switching profiles mid-quiz.

### #130 Lesson completion (Covered)
- **Sprint 3:** let a student mark a lesson complete on both lesson layouts.
  Show the saved state on return and prevent duplicate credit.

### #131 Student dashboard (Covered)
- **Sprint 3:** show completed lessons, progress by course and quiz attempts
  for the active student, including an empty state for new learners.

### #132 Parent reports (Covered)
- **Sprint 4:** give parents a family overview and per-student reports with
  lesson and quiz history. Check authorization for every report.
- **Verified:** family totals, date ranges, retakes, archived and empty profiles,
  subject averages and ownership checks in the PostgreSQL tests.

### #133 End-to-end progress checks (Covered)
- **Sprint 4:** test two families in a browser. Complete a lesson, take and
  retake a quiz, sign in again, and verify history and family isolation.
- **Verified:** the opt-in Firefox test exercises two households, four students,
  narrow and desktop windows, and compares both families with PostgreSQL.

## Completed priorities

- **#74**: quiz results offer a retry until the server confirms the save.
- **#102 and #103**: every quiz has an introduction and uses a consistent
  display title on the page and in shared links.

## Quiz content

### #21 Prevent missing explanations from blocking quiz scores (Covered)
- **Now:** `submit_quiz` in `app.py` returns empty text for a missing explanation,
  and a test submits every course quiz.
- The missing content was completed under #158.

### #22 Catch blank quiz prompts and indistinguishable answers (Covered)
- **Purpose:** students never face an empty question or two identical choices.
- **Outcome:** `tests/test_quiz_content.py` reports the course and question for
  blank prompts and for choices that match after trimming spaces.
- Tests and static export reject empty prompts and normalized duplicate choices.

### #102 Catch quizzes with missing titles or introductions (Covered)
- **Purpose:** no empty quiz introduction screens.
- **Outcome:** the content test requires a nonblank title and description and
  reports grade, subject and file.
- **Now:** all 17 missing introductions are written. The content suite checks
  both fields for each course quiz.

### #103 Avoid repeating "Quiz" in page titles and shared links (Covered)
- **Purpose:** titles read cleanly on the page, in the browser tab and when shared.
- **Outcome:** `templates/quiz.html` uses one display title that adds "Quiz" only
  when missing, for the heading, tab title, social tags and structured data.
  Tests cover titles with and without the suffix.
- **Now:** the template checks the final word before adding the suffix.

## Saving and submitting quizzes

Most of these touch `templates/quiz.html` and `tests/quiz_retry.test.js`.

### #67 Warn students before leaving an unsaved quiz score (Not covered)
- **Purpose:** an unsaved score is not lost by accident.
- **Outcome:** Try Again and Back to Course warn first; the student can stay and
  retry or leave on purpose. A confirmed save removes the warning, with a test.
- **Now:** a static "not saved" message only; the links leave immediately.

### #68 Explain when a changed quiz prevents a matching save (Not covered)
- **Purpose:** students do not retry forever when the quiz changed under them.
- **Outcome:** a retry that returns a different score explains how to check the
  recorded result, keeps the original feedback, and is tested.
- **Now:** a mismatch shows the same "please try again" text as a lost connection.
- **Overlaps:** #69 and #74 change the same retry flow.

### #69 Catch save retries that stay stuck on "Saving..." (Partly)
- **Purpose:** a stalled retry ends and can be tried again.
- **Outcome:** a test advances the timeout on a stalled retry, checks the warning
  and feedback remain, then retries successfully.
- **Now:** the 15-second limit applies to retries, but only first submissions have
  stall tests.
- **Overlaps:** #73 tests the same timer.

### #73 Catch quizzes stuck while downloading grading results (Partly)
- **Purpose:** a slow reply body cannot freeze the quiz.
- **Outcome:** a test delivers headers just before 15 seconds with a stalled body,
  then checks the original deadline, restored controls and retry.
- **Now:** the code covers both, and a stalled body is tested only when headers
  arrive at once.

### #74 Keep unconfirmed quiz saves from appearing successful (Covered)
- **Purpose:** only a confirmed save looks like a save.
- **Outcome:** first grading treats only `saved === true` as saved; missing or
  malformed values show the warning and retry button, with tests.
- **Now:** only boolean `true` hides the warning. Regression tests verify that
  missing or malformed values allow a retry with the original attempt ID.

### #70 Catch incorrect feedback when grading returns questions out of order (Partly)
- **Purpose:** feedback lands on the right question.
- **Outcome:** reversed results with one wrong answer show the explanation and the
  correct choice on the matching question.
- **Now:** the review test checks explanations from reversed results, but not the
  highlighted correct choice.

### #75 Catch grading errors when questions have different option counts (Partly)
- **Purpose:** each answer is validated against its own question's choices.
- **Outcome:** the test page supports mixed counts; a third choice is accepted on
  one question and rejected, with retry, on a two-choice question.
- **Now:** the code checks per question; the test page always has two choices.

### #77 Catch quiz requests sent to the wrong address (Not covered)
- **Purpose:** submissions reach the server as expected.
- **Outcome:** tests check first submit and Retry Save both use
  `POST /api/quiz/submit` with `application/json`.
- **Now:** the code does this; the test stub ignores address, method and headers.

### #72 Catch grading changes that break percentage rounding (Partly)
- **Purpose:** server and page keep the same rounding, or results are rejected.
- **Outcome:** in `tests/test_quiz_persistence.py`, 1/8 and 3/8 give exactly 12%
  and 38% in the reply and the saved record.
- **Now:** only the page's rounding is tested.

## Quiz answering and review

### #78 Show students how many questions they've answered (Partly)
- **Purpose:** progress is visible while answering.
- **Outcome:** a live count from the first choice; changing a choice does not count
  twice, with a test.
- **Now:** a "questions left" reminder appears only after an early submit attempt.

### #79 Let students flag uncertain answers for review (Not covered)
- **Purpose:** students can revisit doubts before submitting.
- **Outcome:** mark, unmark and jump to flagged questions, kept separate from
  missing answers, with selections preserved and tested.

### #83 Show students their place while reviewing missed questions (Not covered)
- **Purpose:** students know how much review remains.
- **Outcome:** "Missed question 2 of 3" beside the controls, included in the
  focused card's description and tested.

## Keyboard, phone and motion

#80 to #82 extend `tests/browser/test_quiz_keyboard.py`.

### #80 Catch arrow keys changing the wrong quiz answer (Not covered)
- **Purpose:** keyboard users change only the question they are on.
- **Outcome:** with gap navigation active, arrows change only that group, and
  Shift+Tab from the navigation button returns to the chosen option.

### #81 Catch hidden quiz focus on narrow screens (Not covered)
- **Purpose:** phone users can see what is selected.
- **Outcome:** at phone width with wrapping text, sticky elements never cover the
  focused answer or button and nothing scrolls sideways.
- **Now:** the browser test uses a 1000x640 window only.

### #82 Catch keyboard shortcuts that skip missed explanations (Not covered)
- **Purpose:** review works with a real keyboard.
- **Outcome:** in Firefox with mocked grading, Tab, Enter and Space reach the right
  controls for one and several misses and return focus to results.
- **Now:** only the simulated test covers review.

### #84 Respect reduced motion when opening FAQ answers (Not covered)
- **Purpose:** comfort for motion-sensitive readers.
- **Outcome:** `static/css/style.css` disables answer expansion and icon rotation
  under `prefers-reduced-motion: reduce`; answers still open fully.

### #85 Keep navigation cards still for motion-sensitive students (Not covered)
- **Purpose:** no hover movement when reduced motion is requested.
- **Outcome:** role, grade and subject cards and primary buttons stay put, while
  other hover and focus cues remain. Check both settings.
- **Overlaps:** do with #84.

## Lesson progress and quiz history

These are in `db.py` and `tests/test_quiz_persistence.py`. My family shows individual quiz history.
The student dashboard shows completed lessons, course progress and recent quiz attempts.

### #65 Catch lost scores when separate retakes arrive together (Partly)
- **Purpose:** two different attempts are both kept.
- **Outcome:** two synchronized requests with different IDs and scores both save,
  and each retry returns its own feedback.
- **Now:** simultaneous requests are tested with one shared ID; separate retakes
  are tested one after another.

### #66 Catch lost quiz saves when the first submission rolls back (Not covered)
- **Purpose:** a waiting retry still saves if the first write fails.
- **Outcome:** hold an uncommitted insert, start a matching request, roll back the
  first; the second saves exactly once. Use bounded waits.
- **Overlaps:** share concurrency setup with #65 and #86.

### #86 Catch duplicate lesson credit from simultaneous saves (Covered)
- **Purpose:** one lesson counts once.
- **Outcome:** two synchronized connections both succeed and leave one record.
- **Now:** the Sprint 3 account tests synchronize two lesson completion requests and verify one record.

### #87 Catch lesson retries that overwrite the original unit (Partly)
- **Purpose:** a retry cannot erase details.
- **Outcome:** save with a unit, retry without it, and the unit remains.
- **Now:** the retry test checks row ID and time, not unit.

### #88 Keep completed lessons in a consistent order when times match (Not covered)
- **Purpose:** stable ordering.
- **Outcome:** `get_student_progress` breaks ties by descending ID, tested with and
  without course filters.

### #89 Keep undated lessons below recent completions (Not covered)
- **Purpose:** undated records never look newest.
- **Outcome:** `get_student_progress` puts missing dates last, tested across and
  within courses.
- **Overlaps:** one `ORDER BY` change does #88 and #89. `get_quiz_history` already
  orders this way.

### #90 Let students look up retakes for one quiz (Not covered)
- **Purpose:** see one quiz's history.
- **Outcome:** optional `quiz_id` filter on `get_quiz_history`, combined with
  grade and subject, newest first.

### #91 Load long quiz histories in smaller batches (Not covered)
- **Purpose:** long histories stay quick.
- **Outcome:** optional bounded pages using a time and row ID cursor; existing
  callers unchanged; no skips or repeats across ties and filters.
- **Note:** the cursor must also handle undated rows.

### #92 Catch retries that move older scores above newer retakes (Partly)
- **Purpose:** replaying an old attempt does not make it look new.
- **Outcome:** with two dated attempts, replaying the older keeps its time and
  position.
- **Now:** replay tests check history is unchanged, but not with an older attempt
  behind a newer one.

### #93 Catch new quiz scores saved without a completion date (Not covered)
- **Purpose:** new scores always sort correctly.
- **Outcome:** a normal submission gets a completion time within database time
  bounds.

## Student records and upgrades

### #116 Catch student ID changes that disconnect saved progress (Not covered)
- **Purpose:** progress stays attached to its student.
- **Outcome:** changing the ID of a lesson-only or quiz-only student is rejected,
  and progress is still readable under the original ID.

### #117 Catch deletions blocked by another student's progress (Not covered)
- **Purpose:** a student with no progress can be removed.
- **Outcome:** the deletion commits while another student's history is unchanged,
  confirmed on a new connection.
- **Now:** only blocked deletions are tested.
- **Overlaps:** share setup with #116.

### #120 Catch lost retakes when two workers upgrade together (Partly)
- **Purpose:** startup upgrades keep old scores.
- **Outcome:** two workers upgrade a populated old table; history and keyed retry
  still work.
- **Now:** concurrent startup (empty database) and old-table upgrade (one worker)
  are tested separately.

### #121 Catch duplicate scores when upgrading before feedback was stored (Not covered)
- **Purpose:** retries stay safe on a half-upgraded table.
- **Outcome:** starting with `attempt_id` but no `results` column, a retry after
  upgrade keeps the score and answers, leaves feedback empty and adds no row.

## Working without the database

### #64 Keep lessons available when startup cannot reach the database (Covered)
- **Now:** `tests/test_quiz_persistence.py` imports the app during a database
  outage and checks the homepage and a lesson.

### #124 Catch broken paths from grade selection to lessons during outages (Not covered)
- **Purpose:** navigation works, not just direct links.
- **Outcome:** follow rendered links from the homepage through grade 1 and math to
  a lesson during an outage.

### #125 Catch missing quiz feedback after an offline startup (Not covered)
- **Purpose:** quizzes still grade when the database was never reachable.
- **Outcome:** the quiz page loads and submission returns feedback marked unsaved.
- **Overlaps:** #124 and #125 can reuse the setup from the #64 test.

## Catalog pages and search descriptions

See `tests/test_lesson_links.py` for navigation and `tests/test_static_site.py` for catalog counts.

### #94 Catch outdated grade counts when the catalog changes (Covered)
- **Purpose:** the homepage FAQ matches the real grade list.
- **Outcome:** render `/` with the normal and a shortened `GRADE_LEVELS` and check
  both the structured and visible FAQ.
- **Now:** The FAQ test exercises both grade lists.

### #95 Keep course totals accurate in shared homepage previews (Covered)
- **Purpose:** shared links show the right course count.
- **Outcome:** `templates/index.html` descriptions use
  `curriculum_stats.course_count`, checked with a changed count.
- **Now:** Preview and FAQ tests use a smaller catalog.

### #101 Keep dashboard previews accurate as the catalog changes (Covered)
- **Purpose:** dashboard search and social text stays true.
- **Outcome:** course, subject and grade counts come from the data, checked for
  each role.
- **Now:** Every dashboard role is checked against a smaller catalog.
- **Overlaps:** do with #95.

### #96 Catch dashboards showing the wrong role's instructions (Not covered)
- **Purpose:** each role sees its own heading and description.
- **Outcome:** test every role plus the parent fallback for missing and unknown
  roles.

### #97 Catch dashboard course cards showing the wrong grade (Not covered)
- **Purpose:** course cards are labelled correctly.
- **Outcome:** each card's grade matches the course it links to.

### #98 Catch lessons listed under the wrong unit (Partly)
- **Purpose:** unit headings group the right lessons.
- **Outcome:** headings and their lesson links match `load_course` units.
- **Now:** overall lesson order is tested, not headings.

### #99 Catch wrong titles after students open a lesson (Partly)
- **Purpose:** the opened page shows the chosen lesson.
- **Outcome:** the title heading on both lesson templates matches the lesson data.
  `lesson.html` also has a "Lesson N" heading before the title.
- **Now:** course-page link titles and template choice are tested, not the title on
  the lesson page.

### #100 Catch incorrect grade abbreviations on homepage cards (Not covered)
- **Purpose:** the large grade label matches the destination.
- **Outcome:** each card's `grade-num` matches `GRADE_LEVELS[...]["short"]`.
- **Now:** only full names and links are tested.
