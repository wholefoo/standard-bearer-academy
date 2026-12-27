# Curriculum review guide

Use the [inventory](CURRICULUM_INVENTORY.md) to choose a course. Work from its
manifest, read the lessons in order and take the practice quiz. Review the
rendered lesson and quiz on a phone-sized screen before signing off.

## How to review a course

1. **Identify the learner and purpose.** Name the grade, prerequisites and one
   observable outcome per lesson. Replace a vague goal like “understand fractions”
   with a task such as “draw two different models of one half.” For older students
   translate each key concept into a task before assessing coverage.
2. **Check the teaching.** Supply a worked example, guided practice and an
   independent task. Check vocabulary, reading demands, time, materials,
   supervision and alternatives for families without special equipment. Give
   teachers a sample response or criteria for discussion and written work.
3. **Review evidence.** Work each problem independently. Verify dates, names,
   quotations and attributions against primary documents or reputable scholarship.
   Record edition, passage or page, link and review date. Explain uncertainty
   and distinguish an illustration, a traditional account and a documented event.
4. **Review the Christian perspective.** Read Scripture in context. Check references,
   identify translations for quotations and distinguish biblical text from the
   course's interpretation. Explain how the lesson draws its application. Identify
   U.S. institutions explicitly for families elsewhere.
5. **Map each question to an outcome.** Record lesson ID, task, question IDs,
   expected reasoning, review decision and needed changes. A recall question
   cannot demonstrate a skill like composing an argument. Use independent work,
   a demonstration or a rubric for outcomes unsuitable for multiple choice.
6. **Take the quiz twice.** Try both the authored order and shuffled choices.
   Each prompt needs one defensible answer and plausible, parallel distractors.
   Avoid position references, obvious length clues and “all of the above.”
   Explain the reasoning in language the learner can use, including a worked
   step or concrete example where appropriate. Test an incorrect answer and
   inspect both the highlighted answer and the explanation.
7. **Record the decision.** Note reviewer, date, source revision, evidence,
   unresolved issues and the next action. Use draft, needs revision or reviewed.
   Identify short units as supplements. Reserve full-year descriptions for a
   documented sequence with pacing, practice, assessment and editorial approval.

## Assessment links

Each course.json contains an assessment object keyed by lesson ID. Write a
specific observable task, list related integer question IDs in questions and
add evidence for work that needs a teacher check. Assign each question to one
primary lesson. Add a readiness prompt for Grade 1 and evidence for each of
its lessons. Recheck links when editing questions, even if their numbers stay
the same. Use the [Sprint 2 decisions](ASSESSMENT_REVIEW.md) for review history.

## Worked example · Grade 1 mathematics

Desk review of [the unit](lessons/grade1/math/course.json) and its eight questions.
The following is an initial assessment of coverage for a teacher to review.

| Lesson | Evidence in practice quiz | Decision |
|---|---|---|
| counting_review | Q3 counts on from ten | Check counting from 1 through 20 orally and with objects. Verify one-to-one correspondence by moving each counter. |
| addition_basics | Q1 adds within 10 and Q6 checks the plus sign | Ask the student to combine two small groups and describe the result. |
| addition_practice | Q4 adds across 10 | Ask the student to show how making ten helps solve 8 + 7. |
| subtraction_basics | Q2 subtracts within 10 | Demonstrate taking three counters from nine. |
| subtraction_practice | Q5 subtracts within 20 | Add a sharing example and ask the learner to explain what remains. |
| word_problems | Q7 and Q8 use story contexts | Ask which operation fits each story and why. Compare joining a group with taking some away. |

## Automated checks and limits

Run `uv run --locked python curriculum_audit.py` to preview the report.
After inspecting changes, add `--write` to refresh the tracked inventory.
Run the suites in AGENTS.md and README.md and follow STATIC_RELEASE.md.
The report uses only local curriculum files. Keep it outside the public ZIP.

- The inventory compares grade and subject combinations to the planned ranges.
  Update those ranges deliberately when introducing subjects. A course listing
  alone says nothing about instructional hours.
- Structural checks require the teaching fields for each layout. Quiz checks
  reject blank prompts, choices repeated after whitespace and case normalization,
  invalid keys, very short explanations, simple answer echoes and common placeholders.
  Passing these checks cannot establish factual accuracy or teaching quality.
- For each choice count with at least as many questions as positions, use every
  position. Avoid three identical consecutive keys and counts exceeding the rounded-up
  equal share by more than one. Check the inventory for bias across quizzes.
- Similarity is the intersection of unique prompt words divided by their union.
  Pairs scoring at least 80% warrant inspection. Keep purposeful repetition
  when it supports progression. Numbers, negations and word order matter.
- Outcome screening looks for words of four or more letters unique to a lesson's
  objective or key concepts within its course, excluding common terms. A match
  in a question or correct choice is only a starting point. Inspect flagged and
  unflagged lessons. Manual review of the full curriculum remains open under #164.

## Sources consulted for Sprint 1

- [Historic Philadelphia on the Ross family tradition](https://historicphiladelphia.org/stories/did-she-or-didnt-she/)
- [Library of Congress on Gutenberg and earlier printing](https://loc.gov/exhibits/bibles/interactives/gutenberg/index.html)
- [National Archives transcript of the Bill of Rights](https://www.archives.gov/founding-docs/bill-of-rights-transcript)
- [National Park Service on Cherokee removal](https://www.nps.gov/places/crtrailtears.htm)
- [National Park Service on Promontory Summit](https://www.nps.gov/gosp/learn/historyculture/the-tent-city-at-promontory.htm)
- [Library of Congress on Lincoln's Second Inaugural](https://www.loc.gov/exhibitions/treasures-from-the-library-of-congress/access-text/memorialization-and-commemoration/)
