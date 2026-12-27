"""Suggested teaching prompts in subject order. Only manifest links are Academy lessons."""
from collections import Counter

import content_loader as content

# Subject, label, prerequisite, year-end demonstration, additional teaching needed.
SUBJECTS = (
    ("reading", "Reading", "Hear a beginning sound and name letters.",
     "Read a short unfamiliar passage aloud and retell three events with two details.",
     "Daily decodable texts, spelling, handwriting and connected writing"),
    ("math", "Math", "Match one object to each count to ten.",
     "Model addition and subtraction within twenty and explain tens and ones in a two-digit number.",
     "Place value, measurement, time, geometry and data practice"),
    ("bible", "Bible", "Listen to a short account and recall a person.",
     "Order three events in Jesus’ life and connect a teaching to an everyday choice.",
     "Guided passage reading, prayer and repeated retelling"),
    ("science", "Science", "Describe an object using two features.",
     "Predict a change, record three observations and use a result to explain what changed.",
     "Repeated observations, materials tests, habitats and local weather"),
    ("history", "History", "Use before and after in a familiar routine.",
     "Order three events and use a picture or document to support one statement.",
     "Local history, geography, Indigenous perspectives and source comparison"),
    ("civics", "Civics", "Listen and take turns.",
     "Explain a rule, identify a helper and demonstrate a fair solution to a disagreement.",
     "Local institutions, participation and repeated problem-solving scenarios"),
    ("art_science_projects", "Art & science projects", "Follow two steps with adult help.",
     "Plan, make and improve a model, explaining one change from observation.",
     "Drawing techniques, design cycles and a portfolio of revisions"),
)

TERMS = (
    ("Observe and describe", "Make a nature book with a caption, two counted groups and a growth drawing. Ask what changed and what stayed the same."),
    ("Tell a story", "Use a habitat model to tell a story about birds arriving and leaving. Write both equations and revisit a drawing from the nature book."),
    ("Test an idea", "Show a weather chart and a tested design. Explain one result, retell a related story and solve a new subtraction problem."),
    ("Share the evidence", "Exhibit work from all seven subjects. Compare an early and late sample, explain one revision and try a new example of each annual goal."),
)

# Explicit first-use weeks. Keep stable lesson IDs even if manifest order changes.
LESSONS = {
    "reading": {2: "short_vowels", 10: "consonant_blends", 14: "long_vowels",
                17: "sight_words", 26: "comprehension", 31: "reading_aloud"},
    "math": {2: "counting_review", 5: "addition_basics", 8: "addition_practice",
             10: "subtraction_basics", 12: "subtraction_practice", 14: "word_problems"},
    "bible": {1: "birth", 3: "childhood", 5: "calling_disciples", 8: "miracles",
              12: "teachings", 16: "resurrection"},
    "science": {1: "day1", 2: "day2", 3: "day3", 5: "day4", 7: "day5", 8: "day6", 10: "day7"},
    "history": {7: "pilgrim_fathers", 10: "george_washington", 13: "betsy_ross",
                14: "our_flag", 16: "abraham_lincoln", 19: "harriet_tubman"},
    "civics": {1: "rules_and_laws", 3: "community_helpers", 6: "our_leaders",
               10: "being_a_good_neighbor", 13: "our_country"},
    "art_science_projects": {1: "plant_growing", 5: "sun_prints", 7: "paper_mache_earth",
                             10: "magnet_exploration", 14: "bird_feeder", 19: "rain_gauge"},
}

PROMPTS = """Hear first sounds|Count ten counters|Retell Jesus’ birth|Sort light and dark pictures|Order three morning events|Choose a fair rule|Draw a seed before planting
Blend sounds in cat|Count to twenty|Draw the journey to Bethlehem|Find air moving a ribbon|Compare old and new tools|Explain why rules help|Sketch a sprout or seed photo
Read short i words|Match numerals to groups|Describe Jesus as a child|Sort land and water pictures|Build a personal timeline|Name two helpers|Trace a leaf outline
Read short o words|Compare two sets|Retell the temple visit|Label root and stem|Sequence a helper’s day|Interview a helper in role|Make a growth chart
Read short e words|Join sets within five|Name two disciples|Compare day and night|Compare travel then and now|Take turns leading|Arrange paper shapes in sunlight
Read short u words|Add within ten|Act out the call to follow|Track a shadow with an adult|Order a voyage in pictures|Choose a group leader|Compare a sun print with its shapes
Sort short vowel words|Make pairs totaling ten|Tell how a disciple responded|Sort birds and fish|Locate Plymouth on a map|List a leader’s duties|Model land and water on a globe
Write a short caption|Make ten to add within twenty|Retell one miracle|Compare two land animals|Compare settler and Wampanoag perspectives|Practice listening to disagreement|Label a model ocean
Read a new short vowel caption|Model two sums|Sequence three Gospel scenes|Match animals to habitats|Explain a then-and-now picture|Explain one class rule|Present a labeled nature drawing
Blend initial consonants|Remove from sets of five|Describe a need in a miracle story|Observe a resting animal in a picture|Find Washington on a timeline|Notice a neighbor’s need|Predict what a magnet attracts
Read words ending in st|Subtract within ten|Identify who helped whom|Sort living and nonliving things|Describe a president’s work|Offer help respectfully|Test predictions with an adult
Compare ship and chip|Subtract across ten|Retell a parable|List what plants need|Examine a flag illustration|Share limited materials|Chart magnetic and other objects
Read th words aloud|Check subtraction by adding|Draw a scene of kindness|Compare two leaves|Distinguish the Ross tradition from evidence|Name a U.S. symbol|Design a paper emblem
Contrast cap and cape|Choose plus or minus|Practice the Golden Rule|Record a bird’s features|Describe a flag’s details|Compare two national symbols|Plan a feeder with an adult
Read long i with final e|Solve two joining stories|Explain forgiveness in a story|Compare beaks in pictures|Order two U.S. flag designs by date|Show respect for different traditions|Sketch a feeding bird
Read long o with final e|Solve two separating stories|Sequence the resurrection account|Identify a habitat need|Place Lincoln on a timeline|Explain a fair choice|Compare two bird drawings
Read common words in phrases|Write a story for an equation|Describe the empty tomb|Trace a simple food chain|Discuss freedom in Lincoln’s time|Explain a right in your own words|Build a paper habitat
Read mixed vowel words|Justify an operation with counters|Retell two connected events|Compare a plant and an animal|Place three events in time|Resolve a sharing problem|Present a habitat model
Read ai and ay words|Bundle ten sticks|Find a speaker in Luke 2|Describe today’s weather|Tell how Tubman helped others escape slavery|Distinguish courage from risk|Draw a rain gauge scale
Read ee and ea words|Build teen numbers|Ask a question about Luke 2|Compare two days of weather|Map a route using symbols|Practice asking a trusted adult for help|Record rainfall or use sample data
Read oa words|Build numbers to fifty|Describe a disciple’s choice|Sort weather symbols|Compare Lincoln and Tubman|Describe a community decision|Graph three weather observations
Read ar words|Compare tens and ones|Compare two responses to Jesus|Label a season locally|Read a simple map key|Make a classroom proposal|Make a seasonal collage
Read or words|Count by tens to one hundred|Retell the storm in Mark 4|Compare wind observations|Trace a river on a map|Vote on a class activity|Design a paper windsock
Read two-part compound words|Count by fives to fifty|Describe how the disciples felt|Predict which objects float|Compare river and road travel|Explain a vote result kindly|Fold and test a paper boat
Read words ending in ing|Count by twos to twenty|Connect a teaching to a choice|Compare absorbent materials|Sequence changes in transport|Identify a shared resource|Compare two paper designs
Retell beginning middle and end|Add ten to a two-digit number|Illustrate a teaching from Matthew 7|Explain a test result|Order four people or events|Plan how to care for shared books|Revise a model using results
Read a new story and retell it|Show 34 in tens and ones and remove four|Connect a story to an action|Explain a weather chart|Use a map and a timeline|Give reasons for a fair decision|Present a tested design
Name the main character|Measure with equal blocks|Identify the traveler in Luke 10|Compare two lengths of shadow|Find a detail in an old picture|Welcome a newcomer|Draw a scene from two views
Describe the setting|Order three lengths|Sequence the helpers in Luke 10|Compare shade and sunlight|Ask who made a picture|Make a plan for inclusion|Make a paper shade
Predict from a picture clue|Tell time to the hour|Explain mercy with an example|Track changes during a day|Compare clocks then and now|Agree on a shared schedule|Build a paper clock
Read dialogue with expression|Tell time to the half hour|Compare two acts of service|Sort materials by texture|Compare handmade and factory goods|Describe a worker’s contribution|Make a texture rubbing
Pause at punctuation|Sort shapes by sides|Recall the two builders in Matthew 7|Compare stable and shaky towers|Find shapes in historic buildings|Design an accessible gathering place|Build a block tower
Read a short information text|Divide a shape into equal halves|Explain the builders’ different outcomes|Compare building materials|Compare homes across places|Share a space fairly|Fold a symmetrical roof
Identify two supporting details|Make equal fourths|Choose a verse and explain its context|Observe a local change|Select a source for a class exhibit|Credit a person who helped|Design an exhibit label
Draft and revise three sentences|Graph a class or toy survey|Prepare a Gospel retelling|Review a prediction against evidence|Arrange an exhibit in time order|Present a community improvement|Assemble a portfolio
Read aloud and answer why|Solve a two-step story with drawings|Retell and apply a teaching|Explain a change from first observations|Explain a timeline using a source|Demonstrate a fair solution|Show a revision and explain why""".splitlines()


def build_plan():
    weeks = [row.split("|") for row in PROMPTS]
    labels = {s[0]: s[1] for s in SUBJECTS}
    if (len(weeks) != 36 or set(labels) != set(LESSONS)
            or any(len(row) != len(labels) or not all(p.strip() for p in row) for row in weeks)):
        raise ValueError("Expected 36 weeks of Grade 1 prompts across all subjects")
    resources = {n: [] for n in range(1, 37)}
    for key, label, *_ in SUBJECTS:
        lessons, course = content.get_all_lessons_for_course("grade1", key)
        schedule = LESSONS[key]
        if (not schedule.keys() <= resources.keys()
                or Counter(schedule.values()) != Counter(item["id"] for item in lessons)):
            raise ValueError(f"Grade 1 plan must schedule every {key} lesson exactly once")
        titles = {item["id"]: item["title"] for item in lessons}
        for week, name in schedule.items():
            resources[week].append((f"/lesson/grade1/{key}/{name}", titles[name]))
        for qid, unit in content.unit_quizzes(course).items():
            end = max(n for n, name in schedule.items() if name in unit["lessons"])
            resources[end].append((f"/quiz/unit/grade1/{key}/{qid}", unit["title"] + " quiz"))
        resources[min(max(schedule) + 1, 36)].append(
            (f"/quiz/grade1/{key}", label + " course quiz"))
    return [(n, list(zip(labels.values(), row)), resources[n]) for n, row in enumerate(weeks, 1)]
