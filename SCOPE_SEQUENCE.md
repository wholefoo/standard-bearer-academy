# Curriculum scope and sequence

Sprint 3 planning draft · December 26, 2026 · #173–#181

Open Grade 1 → 36-week teaching plan in the application or static site.
[Weekly source](grade1_plan.py) lists seven prompts per week, entry skills,
annual demonstrations, links and term projects. The calendar is a teaching
aid for adults. It requires additional instruction. Academic approval (#164)
and trials with families and classrooms are outstanding.

## How to use the year

Schedule four nine-week terms. Place holidays and breaks between teaching
weeks. Begin with the readiness checks and use the suggested times as a
starting point. Combine a read-aloud with history or science where useful.
A child who needs more practice can repeat a week. Keep the order of related
skills and move seasonal projects to fit local conditions.

| Weeks | Main progression | Independent evidence |
|---|---|---|
| 1–9 | Sounds to captions, counting to joining, observation and community | Nature book with groups, captions and a record of change |
| 10–18 | Blends and vowel patterns, taking away and choosing operations, habitats and historical evidence | Habitat model, oral story and two equations |
| 19–27 | Longer words and retelling, place value, maps, weather and design tests | Weather record, revised design and explanation |
| 28–36 | Fluent reading and writing, measurement, time, shapes, service and sources | Seven-subject portfolio with a new demonstration per goal |

Use weeks 4, 13, 22 and 31 to check readiness for the second half of each
term. At weeks 9, 18, 27 and 36 compare work with earlier attempts. Record
the date, skill, example, help needed and next step on paper. For example,
after a child counts all 8 + 7 counters, ask them to move two to make ten.
Try 9 + 6 independently later. A correct quiz response alone cannot show
whether the child can explain the regrouping.

## Grade 1 authoring queue

The 42 linked lessons remain supplements. Each row proposes the next unit
to write and a way to evaluate it. Work down the table, beginning with the
two daily foundational subjects. Recheck placement against the weekly plan.

| Subject | Lessons | First additional unit | Later needs and evidence |
|---|---:|---|---|
| Reading | 6 | Hear, segment and blend sounds with short decodable texts and dictation | Cumulative spelling, handwriting, fluency and writing. Read an unseen text and retell with details. |
| Math | 6 | Build tens and ones with bundles and compare two-digit numbers | Measurement, clocks, shapes and graphs. Explain a model without a prompt. |
| Bible | 6 | Guided Gospel readings with references, context and retelling cards | Prayer and application. Separate what a passage says from a personal example. |
| Science | 7 | Observe a plant repeatedly and compare growth drawings | Habitats, weather and materials. Support a claim with recorded observations. |
| History | 6 | Family or local timelines with dated images and map keys | Indigenous perspectives and primary sources. Identify one detail that supports a claim. |
| Civics | 5 | Compare a home rule, classroom agreement and local law | Local participation and international adaptations. Role-play a fair resolution. |
| Art and science projects | 6 | Sketch, test and revise a paper structure | Color, texture and design. Show two versions and justify one change. |

## Expansion order and transitions

These are proposals for new work. Consult the [inventory](CURRICULUM_INVENTORY.md)
before reusing existing lessons. Carry forward Bible study, history, civics,
science and applied projects alongside reading and mathematics.

| Stage | Grade | Proposed learning transition and sample evidence |
|---|---|---|
| Pilot | 1 | Move from oral explanation to captions, number models and the portfolio above. |
| Build entry skills | Pre-K | Match, sort, count small sets and retell a picture story through play. |
| Build entry skills | Kindergarten | Connect sounds to print, compare sets to ten and follow a two-step investigation. |
| Extend foundations | 2 | Read longer patterns, compose a paragraph and model regrouping with bundles. |
| Extend foundations | 3 | Summarize a source, model multiplication with arrays and record a fair comparison. |
| Broaden inquiry | 4 | Cite details from two accounts and measure a project with fractions. |
| Broaden inquiry | 5 | Write a short investigation report and interpret decimal measurements. |
| Build independence | 6 | Use ratios and a spreadsheet to explain a household budget. Introduce technology, life skills and creative writing portfolios. |
| Build independence | 7 | Compare historical viewpoints and defend a proportional model with evidence. |
| Build independence | 8 | Present a sourced argument, graph a linear relationship and document a design revision. |
| Secondary pathways | 9 | Pair algebra and laboratory records with close reading and documented claims. |
| Secondary pathways | 10 | Apply geometric reasoning and source criticism in a mapped historical study. |
| Secondary pathways | 11 | Analyze data and competing civic claims in a researched paper and oral defense. |
| Secondary pathways | 12 | Integrate worldview, quantitative reasoning and practical planning in a reviewed capstone. |

Before extending each stage, compare exit tasks with the next entry skills,
supply missing instruction, check sources and Scripture in context, and trial
the pacing and accessibility with adults. Record reviewer, revision, evidence
and unresolved concerns using the [review guide](CURRICULUM_REVIEW.md).
Require editorial approval before describing any sequence as a full year.

## Multi-unit publishing contract

Keep the existing course `quiz_id`, lesson IDs and primary `assessment` map.
Each ordered unit may add a distinct `quiz_id` naming a sibling JSON file.
Use consecutive question IDs from 1 and a `lesson_id` from that unit on
every question. Cover every lesson in the unit. See [Grade 1 math](lessons/grade1/math/course.json).
The two new checks add eight questions. The original eight remain unchanged.
The automated word-match list fell from 99 to 98 because a new question
matches subtraction basics. That change alone does not establish mastery.

Course quizzes retain `/quiz/<grade>/<subject>`. Unit checks use
`/quiz/unit/<grade>/<subject>/<quiz_id>` to avoid static directory collisions.
In Flask, attempts are distinguished by quiz ID. Preserve historical records
and retain prior manifests for interpreting older unit names. The static ZIP
stores no scores. Update the plan when adding Grade 1 lessons, regenerate
the inventory and run all suites plus [release verification](STATIC_RELEASE.md).
