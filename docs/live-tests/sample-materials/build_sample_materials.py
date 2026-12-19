#!/usr/bin/env python3
"""Build the sample tests, rubrics, model answers and student answer sheets as PDFs.

Standard library only, except the SCI8-PLANTS-01 and HIS8-CIVIL-WAR-01 answer sheets, whose
simulated handwriting (`handwriting.py`) needs Pillow and Windows' Ink Free font. Run it from anywhere:

    python docs/live-tests/sample-materials/build_sample_materials.py

It writes into `docs/live-tests/sample-materials/pdf/` (next to this file) and is byte-for-byte
reproducible: the same script always produces the same files, so a changed PDF in a review means
a changed script.

Everything the PDFs say is declared once, in the data below. `verify_sample_materials.py` imports
that same data, so the PDFs and the checks that exercise them cannot drift apart.

What these files are, honestly: the physics and English sheets are TYPED pages. A page that was typed has a clean text layer and
rasterises sharply, which is the easy case for the page-reading model. They are a rehearsal of the
whole paper trail (headers, names, answer marks, a wrong-test paper, a missing name, a doubled
mark), not a test of handwriting. For the handwriting question, have two or three real people write
a sheet by hand and scan it, then add those files beside these. The SCI8-PLANTS-01 sheets go one
step further: a printed booklet with the name and answers in SIMULATED handwriting, as images
with no text layer under them (`handwriting.py` says what that does and does not exercise). The
HIS8-CIVIL-WAR-01 sheets are the long case: one essay over three ruled pages in the same hand
(the essays themselves are in `essays/`).
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "pdf"

# --------------------------------------------------------------------------------------------
# The two tests
# --------------------------------------------------------------------------------------------

PHYSICS_ID = "PS9-FORCES-01"
ENGLISH_ID = "ENG7-READ-01"

PHYSICS_TITLE = "Grade 9 Physical Science - Forces and Motion - Short Test"
ENGLISH_TITLE = "Grade 7 English - Reading Response - The Lighthouse Keeper"

# Multiple-choice questions: (question id, prompt, options, correct letter).
PHYSICS_MCQ = [
    ("Q1", "An object is moving at a steady speed in a straight line. The net force on it is zero. "
           "What will the object do next?",
     {"A": "Stop immediately", "B": "Slow down gradually",
      "C": "Keep moving at the same steady speed", "D": "Speed up"}, "C"),
    ("Q2", "Which unit is used to measure force?",
     {"A": "joule", "B": "newton", "C": "watt", "D": "pascal"}, "B"),
    ("Q3", "A 2 kg trolley accelerates at 3 m/s squared. What is the net force on it?",
     {"A": "1.5 N", "B": "5 N", "C": "6 N", "D": "9 N"}, "C"),
]

PHYSICS_Q4 = ("Q4", "A book rests on a table. Using forces, explain why the book is not accelerating.")

PHYSICS_Q5 = ("Q5", "A cyclist rides at a steady speed along a flat, straight road.",
              "(a) The forward force from the pedals is ... the total resistive force. "
              "Mark one letter.",
              {"A": "greater than", "B": "equal to", "C": "less than"}, "B",
              "(b) Explain your choice in (a).")

# Rubric lines for the physics test. Open lines use four statement bands, best first.
PHYSICS_RUBRIC = [
    ("C1", "Q1", "Multiple choice, answer key C", "1 mark, right or wrong. Marked by key lookup."),
    ("C2", "Q2", "Multiple choice, answer key B", "1 mark, right or wrong. Marked by key lookup."),
    ("C3", "Q3", "Multiple choice, answer key C", "1 mark, right or wrong. Marked by key lookup."),
    ("C4", "Q4", "Why the book is not accelerating", [
        ("Full (3)", "Names the weight (gravity) pulling down AND the normal (support) force pushing "
                     "up, AND says they are equal so the net force is zero."),
        ("Adequate (2)", "Names both forces, but does not say they are equal or that the net force "
                         "is zero."),
        ("Limited (1)", "Names only one force, or says the table or ground 'stops' the book without "
                        "naming forces."),
        ("None (0)", "No relevant force named, or a claim that contradicts the answer."),
    ]),
    ("C5", "Q5a", "Cyclist: forward force compared with resistive force, answer key B",
     "1 mark, right or wrong. Marked by key lookup."),
    ("C6", "Q5b", "Why the forces are equal", [
        ("Full (3)", "States that the net force is zero AND links this to the steady (constant) "
                     "speed, for example by Newton's first law."),
        ("Adequate (2)", "Says the forces balance or cancel, but does not link this to steady speed."),
        ("Limited (1)", "Mentions friction or the pedals, but gives no reason about balance or "
                        "steady speed."),
        ("None (0)", "No relevant reason, or a reason that contradicts the answer."),
    ]),
]

PHYSICS_MODEL_ANSWER = [
    "Q1: C. With zero net force an object keeps its velocity (Newton's first law).",
    "Q2: B. The newton (N) is the unit of force.",
    "Q3: C. F = m x a = 2 kg x 3 m/s squared = 6 N.",
    "Q4: Two forces act on the book: its weight (gravity), downward, and the normal force from the "
    "table, upward. They are equal in size and opposite in direction, so the net force on the book "
    "is zero. With zero net force there is no acceleration.",
    "Q5a: B. At a steady speed the forward force equals the total resistive force.",
    "Q5b: The cyclist's speed is not changing, so the acceleration is zero and the net force is zero. "
    "The forward force from the pedals therefore balances the resistive forces (air resistance and "
    "friction).",
]

PHYSICS_GRADE_POLICY = (
    "Each question's mark is the sum of its rubric lines. The test total is out of 10 points "
    "(four 1-point multiple-choice lines and two 3-point written lines). "
    "8 or more is an A, 6 or more is a B, 4 or more is a C, 2 or more is a D, below 2 is an F."
)

# English test.
ENGLISH_PASSAGE = [
    "Tomas kept the lighthouse on the rocky point at Grey Harbour. Every evening, as the sun",
    "slipped into the sea, he climbed the one hundred and twelve steps, wiped the great glass lens",
    "and lit the lamp. The big ships that once passed the point had stopped coming years ago,",
    "because a new road and a new port had been built far down the coast. Still, each night Tomas",
    "kept the lamp burning until dawn.",
    "",
    "One stormy night a small fishing boat appeared out of the dark, tossed by the waves. The",
    "fisherman saw the steady light, turned his boat toward it, and found the safe channel into the",
    "harbour. In the morning he walked up to the lighthouse and shook Tomas's hand without a word.",
    "From that day on, Tomas no longer wondered whether the lamp was worth lighting. He climbed the",
    "steps each evening a little taller than before.",
]

#: ENG7 Q1's points up to a maximum (FR-AUTHOR-07's capped list): any two different points from the list,
#: one mark each. The wording says what the answer does, never "correct" (an evaluative word
#: the review screen flags, `aeh.author.descriptors`). The package spec's two aspects are this condition expanded by
#: `aeh.author.rubric.capped_check_text` ("at least one", "at least two different").
ENGLISH_Q1_ACCEPT = ("names Tomas", "says he is the lighthouse keeper",
                     "he climbs the steps", "he wipes or cleans the lens",
                     "he lights the lamp", "he keeps the lamp burning until dawn")
ENGLISH_Q1_CONDITION = ("names who the main character is or something he does every "
                        "evening (accept: " + "; ".join(ENGLISH_Q1_ACCEPT) + ")")

ENGLISH_QUESTIONS = [
    ("Q1", "Who is the main character, and what does he do every evening?"),
    ("Q2", "Why does Tomas keep the lamp burning even though the big ships no longer come? "
           "Use evidence from the passage."),
    ("Q3", "Write two or three sentences about how Tomas changes by the end of the passage."),
]

# The English test uses one rubric line of each scoring method the system supports (FR-PKG-24):
# C1 is points up to a maximum (`evidence_sum`), written the way exam boards write it
# ("1 mark for each different point from the list, up to 2"), C2 a band line (`bands`), C3 a line the
# teacher described in their own words (`general`). A dict detail names its method; the package spec
# The shipped `config/eng7-read-01.package.toml` carries the same lines in the system's vocabulary
# under the drafted package's own ids (C_Q1, C_Q1_aspect1, C_Q1_aspect2, C_Q2, C_Q3).
ENGLISH_RUBRIC = [
    ("C1", "Q1", "Who and what each evening", dict(
        method="capped",
        rule="1 mark for each different point from the list below, up to 2 marks.",
        condition=ENGLISH_Q1_CONDITION,
        accept=ENGLISH_Q1_ACCEPT,
        reject="\"He lives in a lighthouse\" on its own (it names neither Tomas nor a task).",
        max_count=2)),
    ("C2", "Q2", "Why the lamp is kept burning", [
        ("Full (3)", "Gives a reason (someone might still need the light, such as a small boat) AND "
                     "supports it with evidence from the passage."),
        ("Adequate (2)", "Gives a sensible reason but with no evidence from the passage."),
        ("Limited (1)", "Repeats the passage ('he lights it every night') without a reason."),
        ("None (0)", "No relevant answer."),
    ]),
    ("C3", "Q3", "How Tomas changes", dict(
        method="general",
        description=(
            "I give full marks when the student explains that Tomas goes from doubting that the "
            "lamp is worth lighting to being sure that it is, and backs this up with a detail "
            "from the ending, such as climbing the steps a little taller or no longer wondering. "
            "If they describe that change but give no detail, that is most of the marks. If they "
            "only retell what happens, such as the boat arriving, without saying how Tomas "
            "himself changes, they get a little credit. An answer with nothing relevant gets "
            "nothing."),
        bands=[
            ("Evidenced (3)", "Says Tomas starts unsure whether the work matters and ends sure "
                              "that it does, AND gives a detail that shows it (the taller climb, "
                              "or no longer wondering)."),
            ("Change (2)", "Describes how Tomas changes (unsure to confident, or doubting to "
                           "proud) but gives no detail from the passage."),
            ("Retell (1)", "Retells what happens in the story (the boat arrives) without "
                           "describing a change in Tomas."),
            ("None (0)", "No relevant answer."),
        ])),
]

ENGLISH_MODEL_ANSWER = [
    "Q1: The main character is Tomas. Every evening he climbs the steps, cleans the lens and lights "
    "the lamp.",
    "Q2: Someone might still need the light. Even though big ships stopped coming, a small fishing "
    "boat used the lamp on a stormy night to find the safe channel.",
    "Q3: At the start Tomas wonders whether lighting the lamp is worth it. After he saves the "
    "fisherman he is sure it is, and he climbs the steps 'a little taller than before'.",
]

# --------------------------------------------------------------------------------------------
# Student answer sheets
# --------------------------------------------------------------------------------------------
# Each sheet: file stem, header assessment id, the roster's full name and internal student ref,
# whether the sheet carries the two identity lines at all (`writes_identity`; S9-006 forgot to
# write a name), a one-line note on what the sheet is there to test, and the answers. Students
# are identified by the name on the paper; the ref is the internal handle the tools use.
# MCQ answers: a list of circled letters (two letters = a doubled mark).
# Written answers: text, or "" for an empty answer space.

PHYSICS_SHEETS = [
    dict(stem="S9-001-strong", test=PHYSICS_ID, student="S9-001", name="Aisha Bello",
         note="Strong paper. Everything right, full written answers.",
         mcq={"Q1": ["C"], "Q2": ["B"], "Q3": ["C"], "Q5a": ["B"]},
         written={
             "Q4": "The book's weight pulls it down and the table pushes up on it with the normal "
                   "force. These two forces are equal and opposite so they cancel and the net force "
                   "is zero, so the book does not accelerate.",
             "Q5b": "The cyclist is going at a steady speed so the acceleration is zero. That means "
                    "the net force is zero, so the pedalling force is the same as the air resistance "
                    "and friction. This is Newton's first law."},
         reference_points=10),
    dict(stem="S9-002-middle", test=PHYSICS_ID, student="S9-002", name="Daniel Kim",
         note="Middle paper. One multiple-choice slip, two partial written answers.",
         mcq={"Q1": ["C"], "Q2": ["B"], "Q3": ["B"], "Q5a": ["B"]},
         written={
             "Q4": "Gravity is pulling the book down and the table is pushing it up with a force so "
                   "it stays where it is.",
             "Q5b": "The forces are balanced so they cancel each other out."},
         reference_points=7),
    dict(stem="S9-003-weak", test=PHYSICS_ID, student="S9-003", name="Mateo Rossi",
         note="Weak paper. Common misconception that a moving object needs a constant forward push.",
         mcq={"Q1": ["D"], "Q2": ["A"], "Q3": ["C"], "Q5a": ["A"]},
         written={
             "Q4": "Gravity pulls the book down but the table is strong so it holds it up.",
             "Q5b": "You have to keep pedalling hard to keep going because of friction."},
         reference_points=3),
    dict(stem="S9-004-doubled-mark-and-blank", test=PHYSICS_ID, student="S9-004",
         name="Dalia Haddad",
         note="Two marks circled on Q1 (a mark the reader cannot resolve) and Q4 left empty. "
              "Expect an operator quarantine item for Q1, never a guess.",
         mcq={"Q1": ["A", "C"], "Q2": ["B"], "Q3": ["C"], "Q5a": ["B"]},
         written={"Q4": "",
                  "Q5b": "The net force is zero because the speed is steady."},
         reference_points=None),
    dict(stem="S9-005-wrong-test", test=ENGLISH_ID, student="S9-005", name="Elif Demir",
         note="A student handed in the English paper's answers against the physics test. "
              "The page names a different assessment: expect the match check to park it.",
         mcq={},
         written={
             "Q1": "The main character is Tomas and he lights the lamp every evening.",
             "Q2": "Because a boat might need it.",
             "Q3": "He feels better about his job at the end."},
         reference_points=None),
    dict(stem="S9-006-no-name", test=PHYSICS_ID, student="S9-006", name="Farah Nasser",
         writes_identity=False,
         note="A good paper where the student forgot to write a name. The identity check cannot "
              "match it, so expect it to be parked for the operator to match by hand.",
         mcq={"Q1": ["C"], "Q2": ["B"], "Q3": ["C"], "Q5a": ["B"]},
         written={
             "Q4": "Gravity pulls it down and the table pushes up with the same force, so the "
                   "forces are balanced and the net force is zero. No net force means no "
                   "acceleration.",
             "Q5b": "Steady speed means no acceleration so the net force is zero and the forward "
                    "force equals the resistance."},
         reference_points=10),
]

ENGLISH_SHEETS = [
    dict(stem="E7-001-strong", test=ENGLISH_ID, student="E7-001", name="Ines Moreau",
         note="Strong paper. Names, reason with evidence, clear change.",
         mcq={},
         written={
             "Q1": "The main character is Tomas, the lighthouse keeper. Every evening he climbs the "
                   "steps and lights the lamp.",
             "Q2": "Someone might still need the light. A small fishing boat came out of the dark on "
                   "a stormy night and used the light to find the safe channel, even though the big "
                   "ships had stopped coming.",
             "Q3": "At first Tomas is not sure the lamp matters because no big ships come. After he "
                   "helps the fisherman he is sure it does, and he climbs the steps a little taller "
                   "than before."},
         reference_points=8),
    dict(stem="E7-002-middle", test=ENGLISH_ID, student="E7-002", name="Jonas Berg",
         note="Middle paper. Right idea, little evidence.",
         mcq={},
         written={
             "Q1": "Tomas lights the lamp every evening.",
             "Q2": "Because somebody might need it to be safe at night.",
             "Q3": "He was sad at the start and happy at the end."},
         reference_points=6),
    dict(stem="E7-003-weak", test=ENGLISH_ID, student="E7-003", name="Keiko Tanaka",
         note="Weak paper. Retells the passage, no reason, no change.",
         mcq={},
         written={
             "Q1": "A man in a lighthouse.",
             "Q2": "He lights it every night.",
             "Q3": "A boat came and the man shook his hand."},
         reference_points=2),
    dict(stem="E7-004-mostly-blank", test=ENGLISH_ID, student="E7-004", name="Luis Ortega",
         note="Mostly blank. A genuine non-answer must be scored as an answer that is not there, "
              "never as a scanning problem.",
         mcq={},
         written={"Q1": "Tomas.", "Q2": "", "Q3": ""},
         reference_points=1),
]

# These papers are only for Mark examples, never the English class or its blind sample.
ENGLISH_REHEARSAL = [
    dict(stem="practice-example-one", test=ENGLISH_ID, student="EX-01", name="Practice Example One",
         mcq={}, written={
             "Q1": "Tomas looks after the light. Each night he lights the lamp.",
             "Q2": "Smaller boats might need the light even if the big ships have stopped coming.",
             "Q3": "He starts out wondering whether it makes a difference. By the end he is proud "
                   "that it does.",
         }, marks=(
             ("Present", "Gives a point from the list: names Tomas."),
             ("Present", "Gives a second, different point: he lights the lamp."),
             ("Adequate", "Gives a reason, but does not point to what happened in the story."),
             ("Change", "Describes a change, but gives no detail from the story to show it."),
         )),
    dict(stem="practice-example-two", test=ENGLISH_ID, student="EX-02", name="Practice Example Two",
         mcq={}, written={
             "Q1": "He lights the lamp when it gets dark.",
             "Q2": "A fishing boat could hit the rocks; in the storm a boat followed the light to "
                   "the safe channel.",
             "Q3": "A boat appears in the storm and follows the light.",
         }, marks=(
             ("Present", "Gives a point from the list: he lights the lamp."),
             ("Absent", "Gives only one point; it never names Tomas or a second task."),
             ("Full", "Gives a reason and points to the boat finding the safe channel."),
             ("Retell", "Retells an event without saying how Tomas changed."),
         )),
    dict(stem="practice-example-three", test=ENGLISH_ID, student="EX-03", name="Practice Example Three",
         mcq={}, written={
             "Q1": "He climbs the lighthouse steps.",
             "Q2": "He keeps lighting it every evening.",
             "Q3": "At first he doubts that the lamp matters. Afterwards he knows it helped, and "
                   "he walks up the steps a little taller.",
         }, marks=(
             ("Present", "Gives a point from the list: he climbs the steps."),
             ("Absent", "Gives only one point, not two different ones."),
             ("Limited", "Tells what Tomas does, but not why he does it."),
             ("Evidenced", "Shows his change and supports it with the detail about walking taller."),
         )),
]
REHEARSAL_PARTS = (
    "Q1 (rubric line 1): At least one point from the list",
    "Q1 (rubric line 2): At least two different points from the list",
    "Q2: Gives a reason", "Q3: Explains how Tomas changes",
)

# --------------------------------------------------------------------------------------------
# The third test: SCI8-PLANTS-01, the three evidence rubric types and separate skills
# --------------------------------------------------------------------------------------------
# Q1 is an answer key; Q2 points up to a maximum ("1 mark for each different adaptation, up
# to 3", the exam-board form); Q3 separate skills, Variables and Fair test, each 0-3 and added
# up; Q4 an evidence checklist (two named ideas, a mark each); Q5 simple evidence (one fact,
# all the marks or none). With ENG7-READ-01's levels and teacher's own words, the sample tests
# carry every rubric type an open question can have (TC-AUTHOR-66 checks it).
# Its answer sheets are written in SIMULATED handwriting (`handwriting.py`): printed booklet,
# handwritten name and answers, as images with no text layer under them.

SCIENCE_ID = "SCI8-PLANTS-01"
SCIENCE_TITLE = "Grade 8 Science - Plants and Water - Short Test"

#: (question id, prompt, marks, options or None, key or None)
SCIENCE_QUESTIONS = [
    ("Q1", "Which part of a plant takes in most of the water the plant needs?", 1,
     {"A": "the leaves", "B": "the roots", "C": "the flowers", "D": "the seeds"}, "B"),
    ("Q2", "A cactus lives in a hot, dry desert. Give three ways a cactus is adapted to save "
           "or store water.", 3, None, None),
    ("Q3", "Plan a fair test to find out whether the amount of light a bean plant gets changes "
           "how tall it grows in two weeks. Say what you would change, what you would "
           "measure, and what you would keep the same.", 6, None, None),
    ("Q4", "A plant is left in a dark cupboard for three weeks and dies. Explain why.", 2,
     None, None),
    ("Q5", "Which gas does a plant take in from the air to make its food?", 1, None, None),
]

SCIENCE_Q2_ACCEPT = ("spines instead of leaves, so less water is lost",
                     "a thick, waxy skin",
                     "a thick stem that stores water",
                     "long or widespread shallow roots that take in rain quickly",
                     "stomata (pores) that open only at night",
                     "few or no leaves")
SCIENCE_Q2_CONDITION = ("names a different way a cactus saves or stores water (accept: "
                        + "; ".join(SCIENCE_Q2_ACCEPT) + ")")

#: Q3's two criteria, each a four-level ladder 0-3, best first as the rubric prints them.
SCIENCE_Q3_CRITERIA = [
    ("Variables", [
        ("Full (3)", "Says the amount of light is what changes AND plant height is what is "
                     "measured AND how it is measured (a ruler, in centimetres, at set times)."),
        ("Clear (2)", "Says the amount of light is what changes and plant height is what is "
                      "measured, but not how it is measured."),
        ("Partial (1)", "Names only one of them: what changes, or what is measured."),
        ("None (0)", "Names neither what changes nor what is measured."),
    ]),
    ("Fair test", [
        ("Full (3)", "Keeps two or more other things the same (water, soil, pot, kind of "
                     "plant, temperature) AND uses several plants for each amount of light."),
        ("Clear (2)", "Keeps two or more other things the same, with one plant each."),
        ("Partial (1)", "Keeps one other thing the same."),
        ("None (0)", "Keeps nothing the same, or changes more than the light."),
    ]),
]

SCIENCE_RUBRIC = [
    ("C1", "Q1", "Multiple choice, answer key B", "1 mark, right or wrong. Marked by key lookup."),
    ("C2", "Q2", "Cactus adaptations", dict(
        method="capped",
        rule="1 mark for each different adaptation, up to 3 marks.",
        accept=SCIENCE_Q2_ACCEPT,
        reject="\"it is green\", or spines \"so animals do not eat it\" (that protects the "
               "plant; it does not save water).",
        max_count=3)),
    ("C3", "Q3", "Planning a fair test", dict(
        method="analytic",
        rule="Mark Variables and Fair test separately, 0 to 3 each, and add them: out of 6.",
        criteria=SCIENCE_Q3_CRITERIA)),
    ("C4", "Q4", "Why the plant dies in the dark", dict(
        method="evidence_sum",
        rule="Add up the marks, out of 2.",
        aspects=[
            (1, "Says that without light the plant cannot photosynthesise."),
            (1, "Says that so the plant cannot make its food (sugar or glucose)."),
        ])),
    ("C5", "Q5", "The gas a plant takes in", dict(
        method="simple_evidence",
        rule="1 mark if the answer names carbon dioxide. No mark for any other gas.")),
]

SCIENCE_MODEL_ANSWER = [
    "Q1: B. Water is taken in by the roots.",
    "Q2: Any three of: spines instead of leaves, so less water is lost; a thick waxy skin; a "
    "thick stem that stores water; long shallow roots that soak up rain quickly; stomata that "
    "open only at night.",
    "Q3: I would change only the amount of light: three bean plants on a sunny windowsill, "
    "three in half shade and three in a dark cupboard. I would measure each plant's height "
    "with a ruler in centimetres every two days for two weeks. I would keep the same soil, "
    "the same pot size, the same amount of water each day and the same kind of bean, and "
    "keep them in the same room.",
    "Q4: Without light the plant cannot photosynthesise, so it cannot make the sugar "
    "(glucose) it uses for food, and it dies.",
    "Q5: Carbon dioxide.",
]

SCIENCE_GRADE_POLICY = (
    "The test total is out of 13 points. 8 or more is a pass; below 8 is a fail.")

#: The four handwritten sheets. `marks` is what the teacher's scheme gives each question
#: (Q3 as Variables + Fair test), so the reference total is their sum.
SCIENCE_SHEETS = [
    dict(stem="S8-001-strong", test=SCIENCE_ID, student="S8-001", name="Noa Peretz",
         note="Strong paper. Three different adaptations, a full fair-test plan, both points "
              "on Q4.",
         mcq={"Q1": ["B"]},
         written={
             "Q2": "1. It has spines not leaves so it loses less water.\n"
                   "2. Its stem is fat and stores water.\n3. It has a waxy skin.",
             "Q3": "I would put 3 bean plants on a sunny window, 3 in half shade and 3 in a "
                   "dark cupboard so only the light changes. I measure the height of each "
                   "plant with a ruler in cm every 2 days. I keep the same soil, the same "
                   "water every day, the same size pot and the same kind of bean.",
             "Q4": "With no light it cant do photosynthesis so it cant make its own food "
                   "(glucose) and it starves.",
             "Q5": "carbon dioxide"},
         marks={"Q1": 1, "Q2": 3, "Q3": (3, 3), "Q4": 2, "Q5": 1}, reference_points=13),
    dict(stem="S8-002-middle", test=SCIENCE_ID, student="S8-002", name="Ravi Menon",
         note="Middle paper. Two adaptations; a plan that names what changes and what is "
              "measured, keeps one thing the same and uses one plant each. Q5 names the gas a "
              "plant gives out.",
         mcq={"Q1": ["B"]},
         written={
             "Q2": "spines and a thick stem",
             "Q3": "Put one plant in the light and one in the dark and see which one grows "
                   "taller. Give them the same water.",
             "Q4": "It needs light to live.",
             "Q5": "oxygen"},
         marks={"Q1": 1, "Q2": 2, "Q3": (2, 1), "Q4": 0, "Q5": 0}, reference_points=6),
    dict(stem="S8-003-long-list", test=SCIENCE_ID, student="S8-003", name="Lena Brandt",
         note="Lists six things for Q2. Three are one point said three ways (spines, spikes, "
              "prickles) and one is wrong (it is green): the cap and the different-points rule "
              "both matter. Q3 names the variables but keeps nothing the same.",
         mcq={"Q1": ["B"]},
         written={
             "Q2": "spines, spikes, prickles, a waxy coat, long roots, it is green",
             "Q3": "Change the light. Measure how tall it grows.",
             "Q4": "no photosynthesis",
             "Q5": "It takes in carbon dioxide."},
         marks={"Q1": 1, "Q2": 3, "Q3": (2, 0), "Q4": 1, "Q5": 1}, reference_points=8),
    dict(stem="S8-004-weak", test=SCIENCE_ID, student="S8-004", name="Jonah Ellis",
         note="Weak paper. A wrong letter, a reason that protects rather than saves water, a "
              "plan with no variable, and Q4 left empty.",
         mcq={"Q1": ["A"]},
         written={
             "Q2": "It has spikes so animals dont eat it.",
             "Q3": "I would water it and see if it grows.",
             "Q4": "",
             "Q5": "air"},
         marks={"Q1": 0, "Q2": 0, "Q3": (0, 0), "Q4": 0, "Q5": 0}, reference_points=0),
]

# --------------------------------------------------------------------------------------------
# The fourth test: HIS8-CIVIL-WAR-01, a three-page essay marked on three criteria
# --------------------------------------------------------------------------------------------
# One question, the prompt. The essay is marked the way essays are marked in school: what it
# knows (facts, and how different people saw the war), how it is built (introduction, body
# paragraphs, conclusion) and how it is written (the language), each on its own levels and
# added up. The four essays earn the three marks in different mixes on purpose: a marker who
# lets one quality colour the others gives the wrong total.

HISTORY_ID = "HIS8-CIVIL-WAR-01"
HISTORY_TITLE = "Grade 8 American History - The Civil War - Essay Test"
HISTORY_POINTS = 24
HISTORY_QUESTION = (
    "Q1", "Write an essay of about three pages on the American Civil War. Explain what caused "
          "the war, how different groups of people saw it, and how it changed the United "
          "States. Your essay needs an introduction, several body paragraphs and a conclusion.")

#: The three criteria, each a four-level ladder, best first as the rubric prints them.
HISTORY_CRITERIA = [
    ("Historical facts and perspectives", [
        ("Full (12)", "Explains slavery and its spread as the main cause, and the results of "
                      "the war, with correct and specific facts (people, dates, laws or "
                      "battles), AND shows how at least two groups saw the war differently, "
                      "for example white Northerners, white Southerners and enslaved people."),
        ("Explained (8)", "Explains slavery as a cause and at least one result of the war with "
                          "correct facts, but tells the story from one side only."),
        ("Some facts (4)", "States correct facts about the war, but gets important facts "
                           "wrong, or names a cause without explaining it."),
        ("None (0)", "States no correct fact about the Civil War."),
    ]),
    ("Essay structure", [
        ("Full (6)", "Has an introduction that states the essay's main idea, at least two body "
                     "paragraphs that each develop one idea and are joined by linking words, "
                     "AND a conclusion that sums up the argument."),
        ("Clear (4)", "Has an introduction, separate body paragraphs and a conclusion, but a "
                      "paragraph mixes several ideas, or the conclusion only repeats the "
                      "introduction."),
        ("Started (2)", "Opens by naming the topic, but the ideas that follow are not grouped "
                        "one to a paragraph, or the writing stops without a conclusion."),
        ("None (0)", "Ideas come in no order: no introduction, no body paragraphs and no "
                     "conclusion."),
    ]),
    ("Language", [
        ("Full (6)", "Sentences are correct and varied, and the words are precise and formal, "
                     "with at most a few slips."),
        ("Clear (4)", "Most sentences are correct and clear; the errors, or long sentences "
                      "run together, do not get in the way of the meaning."),
        ("Basic (2)", "The meaning can be followed, but many sentences have errors in "
                      "grammar, spelling or punctuation, or the wording repeats itself."),
        ("None (0)", "Most sentences cannot be followed because of errors."),
    ]),
]

HISTORY_RUBRIC = [
    ("C1", "Q1", "The essay (marked on three criteria, added up)", dict(
        method="analytic",
        rule="Mark Historical facts and perspectives (0 to 12), Essay structure (0 to 6) and "
             "Language (0 to 6) separately, and add them: out of 24. Do not let one colour "
             "another: a beautifully written essay with wrong facts still loses the marks for "
             "facts, and spelling counts only under Language.",
        criteria=HISTORY_CRITERIA)),
]

HISTORY_GRADE_POLICY = (
    "The essay is marked out of 24 points: Historical facts and perspectives (out of 12), "
    "Essay structure (out of 6) and Language (out of 6), added up. 14 or more is a pass; "
    "below 14 is a fail.")


def essay_text(stem: str) -> str:
    """One essay's words, a paragraph to a line, from `essays/`."""
    return (HERE / "essays" / f"{stem}.txt").read_text(encoding="utf-8").strip()


#: The model answer is an outline a teacher marks against, not a fifth essay.
HISTORY_MODEL_ANSWER = [
    "Introduction: names the war and its years (1861 to 1865) and states the main idea, for "
    "example that slavery, and whether it would spread, was the main cause.",
    "Body, causes: the Southern economy depended on enslaved people (almost four million by "
    "1860); the argument over slavery in the new Western states (Missouri Compromise 1820, "
    "Kansas-Nebraska Act 1854, Dred Scott decision 1857); Lincoln's election in 1860 and the "
    "Southern states leaving the Union; Fort Sumter, April 1861.",
    "Body, perspectives: most white Northerners first fought to save the Union; many white "
    "Southerners said they fought for their homes and states' rights; enslaved people saw a "
    "chance to be free, and about 180,000 Black soldiers joined the Union army.",
    "Body, results: the Union victory (Gettysburg 1863, Appomattox 1865); more than 600,000 "
    "dead; slavery ended by the Thirteenth Amendment; citizenship and voting rights promised by "
    "the Fourteenth and Fifteenth; unfair laws and sharecropping that kept freed people poor.",
    "Conclusion: returns to the main idea and sums up what the war settled and what it left "
    "undone.",
]

#: The four essays. `marks` is facts, structure and language, as the teacher's scheme gives them.
HISTORY_SHEETS = [
    dict(stem="H8-001-strong", test=HISTORY_ID, student="H8-001", name="Maya Lindqvist",
         note="Strong essay. Correct facts, three points of view, a clear build and careful "
              "language.",
         mcq={}, marks={"Q1": (12, 6, 6)}, reference_points=24),
    dict(stem="H8-002-facts-without-structure", test=HISTORY_ID, student="H8-002",
         name="Owen Castellano",
         note="Knows the history well and shows several points of view, but writes one long "
              "block with no paragraphs, out of order, and stops without a conclusion.",
         mcq={}, marks={"Q1": (12, 2, 4)}, reference_points=18),
    dict(stem="H8-003-well-written-wrong-facts", test=HISTORY_ID, student="H8-003",
         name="Priya Raman",
         note="Beautifully written and well built, but the facts are wrong (the cause, the "
              "dates, the generals, who won at Gettysburg). Structure and language earn full "
              "marks; the history does not.",
         mcq={}, marks={"Q1": (4, 6, 6)}, reference_points=16),
    dict(stem="H8-004-weak", test=HISTORY_ID, student="H8-004", name="Caleb Whitfield",
         note="Three full pages that say little: simple facts repeated, a cause named but not "
              "explained, and errors in almost every sentence. Length earns nothing by itself.",
         mcq={}, marks={"Q1": (4, 2, 2)}, reference_points=8),
]
for _sheet in HISTORY_SHEETS:
    _sheet["written"] = {"Q1": essay_text(_sheet["stem"])}

# --------------------------------------------------------------------------------------------
# A very small PDF writer (standard library only)
# --------------------------------------------------------------------------------------------

PAGE_W, PAGE_H = 612, 792
LEFT, TOP, BOTTOM = 54, 738, 60
WRAP = 92  # characters per line at 10.5 pt Helvetica / Courier


def _esc(text: str) -> bytes:
    text = text.encode("ascii", "replace").decode("ascii")
    return text.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)").encode("ascii")


def _wrap(text: str, width: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for word in words:
        if cur and len(cur) + 1 + len(word) > width:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    if cur:
        lines.append(cur)
    return lines or [""]


class Doc:
    """Collects styled lines, paginates them, and renders a PDF."""

    FONTS = {"n": ("F1", 10.5, 14), "b": ("F2", 10.5, 14), "h": ("F2", 14, 20),
             "m": ("F3", 10.5, 14), "s": ("F1", 8.5, 12)}

    def __init__(self) -> None:
        self.items: list[tuple[str, str]] = []

    def line(self, text: str = "", style: str = "n") -> None:
        self.items.append((style, text))

    def para(self, text: str, style: str = "n", indent: int = 0) -> None:
        for chunk in _wrap(text, WRAP - indent):
            self.items.append((style, " " * indent + chunk))

    def blank(self, n: int = 1) -> None:
        self.items.extend([("n", "")] * n)

    def new_page(self) -> None:
        self.items.append(("page", ""))

    def render(self) -> bytes:
        pages: list[list[tuple[str, str]]] = [[]]
        y = TOP
        for style, text in self.items:
            if style == "page":
                if pages[-1]:
                    pages.append([])
                    y = TOP
                continue
            lead = self.FONTS[style][2]
            if y - lead < BOTTOM:
                pages.append([])
                y = TOP
            pages[-1].append((style, text))
            y -= lead
        objs: dict[int, bytes] = {}
        objs[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
        kids = []
        first = 6
        for i, page in enumerate(pages):
            content_no, page_no = first + 2 * i, first + 2 * i + 1
            body = bytearray()
            y = TOP
            for style, text in page:
                font, size, lead = self.FONTS[style]
                y -= lead
                if text:
                    body += (f"BT /{font} {size} Tf {LEFT} {y} Td (".encode("ascii")
                             + _esc(text) + b") Tj ET\n")
            footer = f"Page {i + 1} of {len(pages)}"
            body += f"BT /F1 8.5 Tf {PAGE_W // 2 - 24} 30 Td ({footer}) Tj ET\n".encode("ascii")
            data = bytes(body)
            objs[content_no] = (b"<< /Length " + str(len(data)).encode("ascii") + b" >>\nstream\n"
                                + data + b"\nendstream")
            objs[page_no] = (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] "
                f"/Contents {content_no} 0 R /Resources << /Font << /F1 3 0 R /F2 4 0 R /F3 5 0 R >> "
                f">> >>").encode("ascii")
            kids.append(f"{page_no} 0 R")
        objs[2] = (f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(pages)} >>").encode("ascii")
        objs[3] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
        objs[4] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>"
        objs[5] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>"
        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets: dict[int, int] = {}
        for number in sorted(objs):
            offsets[number] = len(out)
            out += f"{number} 0 obj\n".encode("ascii") + objs[number] + b"\nendobj\n"
        size = max(objs) + 1
        xref = len(out)
        out += f"xref\n0 {size}\n".encode("ascii") + b"0000000000 65535 f \n"
        for number in range(1, size):
            if number in offsets:
                out += f"{offsets[number]:010d} 00000 n \n".encode("ascii")
            else:
                out += b"0000000000 65535 f \n"
        out += (f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n").encode("ascii")
        return bytes(out)


# --------------------------------------------------------------------------------------------
# The documents
# --------------------------------------------------------------------------------------------

def _header(doc: Doc, test_id: str, title: str, student: str | None = None,
            student_id: str | None = None, sheet: bool = False) -> None:
    """The printed identity head: the assessment line always, then — on a student sheet that
    carries identity — the student's full name and their optional internal ID. V3 matches by
    the name; the ID is a secondary signal and never resolves a paper on its own."""
    doc.line(f"Assessment: {test_id}", "b")
    if sheet:
        if student:
            doc.line(f"Student: {student}", "b")
        if student_id:
            doc.line(f"Student ID: {student_id}", "b")
    doc.line(title, "h")
    doc.blank()


def physics_test() -> Doc:
    d = Doc()
    _header(d, PHYSICS_ID, PHYSICS_TITLE)
    d.para("Time: 25 minutes. Total: 10 marks. Mark one letter for each multiple-choice question. "
           "Write your written answers in the spaces on the answer sheet.")
    d.blank()
    for qid, prompt, options, _key in PHYSICS_MCQ:
        d.para(f"{qid}. {prompt}", "b")
        for letter, text in options.items():
            d.line(f"    {letter}.  {text}")
        d.blank()
    d.para(f"{PHYSICS_Q4[0]}. {PHYSICS_Q4[1]}  [3 marks]", "b")
    d.blank(2)
    qid, stem, a_part, opts, _key, b_part = PHYSICS_Q5
    d.para(f"{qid}. {stem}", "b")
    d.para(a_part)
    for letter, text in opts.items():
        d.line(f"    {letter}.  {text}")
    d.para(b_part + "  [3 marks]")
    return d


def physics_rubric() -> Doc:
    d = Doc()
    _header(d, PHYSICS_ID, "Marking Rubric - " + PHYSICS_TITLE)
    _rubric_body(d, PHYSICS_RUBRIC)
    d.blank()
    d.line("Grade policy (plain language)", "b")
    d.para(PHYSICS_GRADE_POLICY)
    return d


def _rubric_body(d: Doc, rubric: list) -> None:
    for line in rubric:
        cid, qid, name, detail = line
        d.para(f"{cid}  ({qid})  {name}", "b")
        if isinstance(detail, str):
            d.para(detail, indent=4)
        elif isinstance(detail, dict) and detail["method"] == "evidence_sum":
            d.para("Rubric type: Evidence checklist. " + detail["rule"], indent=4)
            for points, present in detail["aspects"]:
                d.para(f"- {points} mark{'s' if points > 1 else ''} if the answer "
                       f"{present[0].lower()}{present[1:]}", indent=4)
        elif isinstance(detail, dict) and detail["method"] == "simple_evidence":
            d.para("Rubric type: Simple evidence. " + detail["rule"], indent=4)
        elif isinstance(detail, dict) and detail["method"] == "capped":
            d.para("Rubric type: Points up to a maximum. " + detail["rule"], indent=4)
            d.para("Accept any of:", indent=4)
            for point in detail["accept"]:
                d.para(f"- {point}", indent=6)
            d.para("Do not accept: " + detail["reject"], indent=4)
            d.para("Each different point counts once; a point repeated in other words "
                   "counts once.", indent=4)
        elif isinstance(detail, dict) and detail["method"] == "analytic":
            d.para("Rubric type: Separate skills (each skill has its own levels). "
                   + detail["rule"], indent=4)
            for criterion, levels in detail["criteria"]:
                d.para(f"Skill: {criterion}", "b", indent=4)
                for band, text in levels:
                    d.para(f"{band}: {text}", indent=6)
        elif isinstance(detail, dict) and detail["method"] == "general":
            d.para("Rubric type: Teacher's own words. The teacher wrote:", indent=4)
            d.para(f'"{detail["description"]}"', indent=6)
            d.para("The system derived these bands from that description, and the teacher "
                   "confirmed them:", indent=4)
            for band, text in detail["bands"]:
                d.para(f"{band}: {text}", indent=6)
        else:
            d.para("Rubric type: Levels.", indent=4)
            for band, text in detail:
                d.para(f"{band}: {text}", indent=4)
        d.blank()


def physics_model_answer() -> Doc:
    d = Doc()
    _header(d, PHYSICS_ID, "Model Answer - " + PHYSICS_TITLE)
    for line in PHYSICS_MODEL_ANSWER:
        d.para(line)
        d.blank()
    return d


def english_test() -> Doc:
    d = Doc()
    _header(d, ENGLISH_ID, ENGLISH_TITLE)
    d.para("Time: 20 minutes. Read the passage, then answer all three questions in full sentences.")
    d.blank()
    d.line("The Lighthouse Keeper", "b")
    for line in ENGLISH_PASSAGE:
        d.line(line)
    d.blank()
    for qid, prompt in ENGLISH_QUESTIONS:
        d.para(f"{qid}. {prompt}", "b")
        d.blank()
    return d


ENGLISH_TOTAL_SENTENCE = (
    "The test total is out of 8 points: Q1's points up to a maximum (one mark for each different correct "
    "point, out of 2), Q2's band line (out of 3) and Q3's line described in the teacher's own words "
    "(out of 3).")

#: The shipped rubric's grade table, in words: both grades with their boundary.
ENGLISH_GRADE_POLICY = ENGLISH_TOTAL_SENTENCE + " 6 or more is a pass; below 6 is a fail."

#: The console-clarity authoring variants (test plan `console_clarity_test_plan.md` §2.4), built
#: from the same rubric with only the grade policy changed. AF-22 omits the grade policy
#: entirely (no grade table: the "What is the passing score for this test?" path). AF-23 names
#: both grades, *pass* and *not yet*, but states no boundary for *pass* (the "What is the lowest
#: total score that earns 'pass'?" path); *not yet* is the lowest grade, whose floor is 0 and is
#: never asked. `fixtures/F-AUTHOR/build_authoring_fixtures.py` imports these and writes them as
#: AF-22 and AF-23, where TC-AUTHOR-28's census pins their bytes.
ENGLISH_GRADE_POLICY_PASS_NO_BOUNDARY = (
    ENGLISH_TOTAL_SENTENCE + " Two grades are given: pass, or fail. A paper that has "
    "not reached a pass is marked not yet.")


def english_rubric(grade_policy: str | None = ENGLISH_GRADE_POLICY) -> Doc:
    """The ENG7 rubric. `grade_policy=None` leaves the grade policy section out (AF-22)."""
    d = Doc()
    _header(d, ENGLISH_ID, "Marking Rubric - " + ENGLISH_TITLE)
    _rubric_body(d, ENGLISH_RUBRIC)
    if grade_policy is not None:
        d.line("Grade policy (plain language)", "b")
        d.para(grade_policy)
    return d


def english_authoring_variants() -> dict[str, dict[str, bytes]]:
    """AF-22 and AF-23: the four ENG7 PDFs with the rubric's grade policy changed, by file name.

    The test paper, model answer and blank answer sheet are byte-identical to the shipped
    ENG7-READ-01 files, so the variants differ from the real test in the rubric alone."""
    shared = {
        "01-test-paper.pdf": english_test().render(),
        "02-model-answer.pdf": english_model_answer().render(),
        "04-blank-answer-sheet.pdf": answer_sheet(
            dict(test=ENGLISH_ID, student=None, mcq={}, written={}), blank=True).render(),
    }
    return {
        "AF-22": {**shared, "03-rubric-no-grade-table.pdf": english_rubric(None).render()},
        "AF-23": {**shared, "03-rubric-pass-no-boundary.pdf": english_rubric(
            ENGLISH_GRADE_POLICY_PASS_NO_BOUNDARY).render()},
    }


def english_model_answer() -> Doc:
    d = Doc()
    _header(d, ENGLISH_ID, "Model Answer - " + ENGLISH_TITLE)
    for line in ENGLISH_MODEL_ANSWER:
        d.para(line)
        d.blank()
    return d


def mcq_row(letters: list[str], choices: str) -> str:
    return "   ".join(f"[{'X' if letter in letters else ' '}] {letter}" for letter in choices)


def answer_sheet(sheet: dict, *, blank: bool = False) -> Doc:
    """One student's answer sheet, booklet style: each question is reprinted, and the student's
    answer sits below it. The answers are typed in monospace, the way a handwritten answer would
    sit in an answer space. With `blank=True` the sheet is the empty form to print and fill in by
    hand: the test line is printed, the student line is left to write on, and each answer space is
    ruled."""
    d = Doc()
    test_id = sheet["test"]
    title = PHYSICS_TITLE if test_id == PHYSICS_ID else ENGLISH_TITLE
    if blank:
        d.line(f"Assessment: {test_id}", "b")
        d.line("Student: ____________________", "b")
        d.line("Student ID: ________________", "b")
        d.line("Answer Sheet - " + title, "h")
        d.para("Write your full name (first and last) on the Student line, and your student ID "
               "if your school uses one, then answer in the spaces below.")
        d.blank()
    else:
        writes_identity = sheet.get("writes_identity", True)
        _header(d, test_id, "Answer Sheet - " + title,
                sheet["name"] if writes_identity else None,
                sheet["student"] if writes_identity else None, True)

    def written(qid: str, prompt: str, label: str | None = None) -> None:
        d.para(f"{label or qid}. {prompt}", "b")
        answer = sheet["written"].get(qid, "")
        if blank:
            for _ in range(4):
                d.line("  " + "_" * 84, "m")
        elif answer:
            d.para(answer, "m", indent=2)
        else:
            d.line("  (no answer written)", "m")
        d.blank()

    if test_id == PHYSICS_ID or sheet["mcq"]:
        for qid, prompt, options, _key in PHYSICS_MCQ:
            d.para(f"{qid}. {prompt}", "b")
            d.line("     " + mcq_row(sheet["mcq"].get(qid, []), "".join(options)), "m")
            d.blank()
        written(PHYSICS_Q4[0], PHYSICS_Q4[1])
        qid, stem, a_part, _opts, _key, b_part = PHYSICS_Q5
        d.para(f"{qid}. {stem} {a_part}", "b")
        d.line("     " + mcq_row(sheet["mcq"].get("Q5a", []), "ABC"), "m")
        d.blank()
        written("Q5b", b_part, label="Q5")
    else:
        for qid, prompt in ENGLISH_QUESTIONS:
            written(qid, prompt)
    return d


def rehearsal_teacher_reference() -> Doc:
    """A quick entry card and the three marked examples, never an upload input."""
    d = Doc()
    d.line("REFERENCE ONLY - DO NOT UPLOAD", "h")
    d.line("Simulated teacher marks - The Lighthouse Keeper", "h")
    d.line(f"Test: {ENGLISH_ID}", "b")
    d.para("These are made-up papers and marks for practice. Upload the clean answer sheets, "
           "not this booklet. Read each row below and choose those levels on the screen.")
    d.blank()
    d.line("Example                  Q1 line 1  Q1 line 2  Q2         Q3", "m")
    for sheet in ENGLISH_REHEARSAL:
        levels = " ".join(f"{level:<10}" for level, _ in sheet["marks"])
        d.line(f"{sheet['name']:<25}{levels.rstrip()}", "m")
    d.blank()
    d.para("Q1 is points up to a maximum, 1 mark for each different point from the list, up to 2: "
           "line 1 asks for at least one point from the list, line 2 for at least two different ones. "
           "The next three pages explain why the simulated teacher chose each level.")
    for sheet in ENGLISH_REHEARSAL:
        d.new_page()
        d.line("REFERENCE ONLY - DO NOT UPLOAD", "h")
        d.line(sheet["name"], "h")
        d.blank()
        marks = iter(zip(REHEARSAL_PARTS, sheet["marks"], strict=True))
        for question, prompt in ENGLISH_QUESTIONS:
            d.para(f"{question}. {prompt}", "b")
            d.para(sheet["written"][question], "m", indent=2)
            for _ in range(2 if question == "Q1" else 1):
                label, (level, reason) = next(marks)
                d.para(f"{label} - {level}", "b")
                d.para(reason)
            d.blank()
    return d


def science_test() -> Doc:
    d = Doc()
    _header(d, SCIENCE_ID, SCIENCE_TITLE)
    d.para("Time: 25 minutes. Total: 13 marks. Put an X in one box for Question 1. Write your "
           "other answers in the spaces on the answer sheet.")
    d.blank()
    for qid, prompt, marks, options, _key in SCIENCE_QUESTIONS:
        d.para(f"{qid}. {prompt}  [{marks} mark{'s' if marks > 1 else ''}]", "b")
        for letter, text in (options or {}).items():
            d.line(f"    {letter}.  {text}")
        d.blank()
    return d


def science_rubric() -> Doc:
    d = Doc()
    _header(d, SCIENCE_ID, "Marking Rubric - " + SCIENCE_TITLE)
    _rubric_body(d, SCIENCE_RUBRIC)
    d.line("Grade policy (plain language)", "b")
    d.para(SCIENCE_GRADE_POLICY)
    return d


def science_model_answer() -> Doc:
    d = Doc()
    _header(d, SCIENCE_ID, "Model Answer - " + SCIENCE_TITLE)
    for line in SCIENCE_MODEL_ANSWER:
        d.para(line)
        d.blank()
    return d


def science_blank_sheet() -> Doc:
    d = Doc()
    d.line(f"Assessment: {SCIENCE_ID}", "b")
    d.line("Student: ____________________", "b")
    d.line("Student ID: ________________", "b")
    d.line("Answer Sheet - " + SCIENCE_TITLE, "h")
    d.para("Write your full name (first and last) on the Student line, and your student ID "
           "if your school uses one, then answer in the spaces below.")
    d.blank()
    for qid, prompt, _marks, options, _key in SCIENCE_QUESTIONS:
        d.para(f"{qid}. {prompt}", "b")
        if options:
            d.line("     " + mcq_row([], "".join(options)), "m")
        else:
            for _ in range({"Q3": 5, "Q5": 1}.get(qid, 3)):
                d.line("  " + "_" * 84, "m")
        d.blank()
    return d


def science_sheet(sheet: dict) -> bytes:
    """One SCI8 sheet: the printed booklet with the student's name and answers in simulated
    handwriting (`handwriting.py`)."""
    from handwriting import HandwrittenSheet

    page = HandwrittenSheet(seed=sheet["stem"])
    page.line(f"Assessment: {SCIENCE_ID}", "b")
    page.label_and_hand("Student:", sheet["name"])
    page.label_and_hand("Student ID:", sheet["student"])
    page.line("Answer Sheet - " + SCIENCE_TITLE, "h")
    page.blank()
    for qid, prompt, _marks, options, _key in SCIENCE_QUESTIONS:
        page.para(f"{qid}. {prompt}", "b")
        if options:
            page.mark_boxes("".join(options), sheet["mcq"].get(qid, []))
        elif sheet["written"].get(qid):
            page.hand_block(sheet["written"][qid])
        else:
            page.blank(2)
        page.blank()
    return page.render()


def history_test() -> Doc:
    d = Doc()
    _header(d, HISTORY_ID, HISTORY_TITLE)
    d.para("Time: 60 minutes. Total: 24 marks. There is one question. Write your essay by hand "
           "in the answer booklet, about three pages.")
    d.blank()
    qid, prompt = HISTORY_QUESTION
    d.para(f"{qid}. {prompt}  [{HISTORY_POINTS} marks]", "b")
    d.blank()
    d.para("Your teacher will mark three things:")
    for (name, levels) in HISTORY_CRITERIA:
        top = levels[0][0].split("(")[1].rstrip(")")
        d.para(f"- {name} (up to {top} marks)", indent=2)
    return d


def history_rubric() -> Doc:
    d = Doc()
    _header(d, HISTORY_ID, "Marking Rubric - " + HISTORY_TITLE)
    _rubric_body(d, HISTORY_RUBRIC)
    d.line("Grade policy (plain language)", "b")
    d.para(HISTORY_GRADE_POLICY)
    return d


def history_model_answer() -> Doc:
    d = Doc()
    _header(d, HISTORY_ID, "Model Answer - " + HISTORY_TITLE)
    d.para("Q1: A full-mark essay covers the points below in its own words. Other correct facts "
           "earn the same credit.")
    d.blank()
    for line in HISTORY_MODEL_ANSWER:
        d.para(line)
        d.blank()
    return d


#: What the answer booklet prints at the top of its second and third pages.
HISTORY_NEXT_PAGE = [f"Assessment: {HISTORY_ID}", "Q1, continued"]


def history_blank_sheet() -> Doc:
    d = Doc()
    d.line(f"Assessment: {HISTORY_ID}", "b")
    d.line("Student: ____________________", "b")
    d.line("Student ID: ________________", "b")
    d.line("Answer Booklet - " + HISTORY_TITLE, "h")
    d.para("Write your full name (first and last) on the Student line, and your student ID "
           "if your school uses one, then write your essay on the lines below.")
    d.blank()
    d.para(f"{HISTORY_QUESTION[0]}. {HISTORY_QUESTION[1]}", "b")
    for page in range(3):
        if page:
            d.new_page()
            for line in HISTORY_NEXT_PAGE:
                d.line(line, "b")
        for _ in range(18 if page == 0 else 22):
            d.blank()
            d.line("_" * 80, "m")
    return d


def history_sheet(sheet: dict) -> bytes:
    """One essay: the printed booklet with the student's name and the whole essay in simulated
    handwriting, over three ruled pages."""
    from handwriting import HandwrittenSheet

    page = HandwrittenSheet(seed=sheet["stem"])
    page.line(f"Assessment: {HISTORY_ID}", "b")
    page.label_and_hand("Student:", sheet["name"])
    page.label_and_hand("Student ID:", sheet["student"])
    page.line("Answer Booklet - " + HISTORY_TITLE, "h")
    page.blank()
    page.para(f"{HISTORY_QUESTION[0]}. {HISTORY_QUESTION[1]}", "b")
    page.blank()
    size = sheet.get("hand", 17)
    page.hand_essay(sheet["written"]["Q1"], HISTORY_NEXT_PAGE, size=size)
    if len(page.pages) != 3:
        raise SystemExit(f"{sheet['stem']}: the essay takes {len(page.pages)} pages, not three")
    return page.render()


def build_all() -> dict[str, bytes]:
    files: dict[str, bytes] = {
        f"{PHYSICS_ID}/01-test-paper.pdf": physics_test().render(),
        f"{PHYSICS_ID}/02-model-answer.pdf": physics_model_answer().render(),
        f"{PHYSICS_ID}/03-rubric.pdf": physics_rubric().render(),
        f"{ENGLISH_ID}/01-test-paper.pdf": english_test().render(),
        f"{ENGLISH_ID}/02-model-answer.pdf": english_model_answer().render(),
        f"{ENGLISH_ID}/03-rubric.pdf": english_rubric().render(),
    }
    files[f"{PHYSICS_ID}/04-blank-answer-sheet.pdf"] = answer_sheet(
        dict(test=PHYSICS_ID, student=None, mcq={}, written={}), blank=True).render()
    files[f"{ENGLISH_ID}/04-blank-answer-sheet.pdf"] = answer_sheet(
        dict(test=ENGLISH_ID, student=None, mcq={}, written={}), blank=True).render()
    for sheet in PHYSICS_SHEETS:
        files[f"{PHYSICS_ID}/answer-sheets/{sheet['stem']}.pdf"] = answer_sheet(sheet).render()
    for sheet in ENGLISH_SHEETS:
        files[f"{ENGLISH_ID}/answer-sheets/{sheet['stem']}.pdf"] = answer_sheet(sheet).render()
    files[f"{SCIENCE_ID}/01-test-paper.pdf"] = science_test().render()
    files[f"{SCIENCE_ID}/02-model-answer.pdf"] = science_model_answer().render()
    files[f"{SCIENCE_ID}/03-rubric.pdf"] = science_rubric().render()
    files[f"{SCIENCE_ID}/04-blank-answer-sheet.pdf"] = science_blank_sheet().render()
    for sheet in SCIENCE_SHEETS:
        files[f"{SCIENCE_ID}/answer-sheets/{sheet['stem']}.pdf"] = science_sheet(sheet)
    files[f"{HISTORY_ID}/01-test-paper.pdf"] = history_test().render()
    files[f"{HISTORY_ID}/02-model-answer.pdf"] = history_model_answer().render()
    files[f"{HISTORY_ID}/03-rubric.pdf"] = history_rubric().render()
    files[f"{HISTORY_ID}/04-blank-answer-sheet.pdf"] = history_blank_sheet().render()
    for sheet in HISTORY_SHEETS:
        files[f"{HISTORY_ID}/answer-sheets/{sheet['stem']}.pdf"] = history_sheet(sheet)
    rehearsal = f"{ENGLISH_ID}/rubric-clarity-examples"
    for sheet in ENGLISH_REHEARSAL:
        files[f"{rehearsal}/upload/{sheet['stem']}.pdf"] = answer_sheet(sheet).render()
    files[f"{rehearsal}/teacher-marked-reference-do-not-upload.pdf"] = rehearsal_teacher_reference().render()
    return files


def main() -> int:
    files = build_all()
    for relative, data in sorted(files.items()):
        target = OUT / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        print(f"wrote {target.relative_to(HERE.parent.parent.parent)}  ({len(data)} bytes)")
    print(f"{len(files)} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
