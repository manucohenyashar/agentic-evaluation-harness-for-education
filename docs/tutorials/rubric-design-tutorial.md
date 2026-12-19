# Designing tests and rubrics the system can grade

This guide is for teachers. It explains what a rubric is, which rubrics the system
can grade, how to design a test that can be graded fairly, and how to describe your
rubric in plain words so the system can build a package you can review.

You do not need to write code or a formal scoring table. Clear, observable wording is
the most important thing. The system reads your test paper and rubric, proposes the
questions, criteria, levels and marks, and shows the result for your approval.

All examples in this guide are examples. They show a pattern; they are not required
templates.

---

## 1. What is a rubric?

A rubric describes what a good answer looks like and how to tell the levels apart. It
turns "this is a good answer" into statements another person can check.

Rubrics help in three ways:

- They tell students what success looks like before they write.
- They help two markers reach the same decision on the same work.
- They show a student which part of the work was strong or missing.

Research shows that rubrics work best when the criteria are clear, observable, and
shared with students in advance.

### Two common kinds

- **One overall score (holistic).** The whole answer gets one set of levels. This is
  quick to write and to mark, and it is the usual choice for a short open question.
- **One score per skill (analytic).** Two or three skills are scored separately on the
  same answer. For example, "gives a reason" and "uses evidence from the source" each
  get their own levels, and the question's marks are the sum. This gives more useful
  feedback on longer answers. The system supports both kinds.

Exam boards describe the same ground in three families of mark scheme: **objective**
(multiple choice), **points-based** (a mark for each correct point, often "up to" a
maximum), and **levels of response** (levels of quality for open answers). The system
supports all three.

Rubrics can also be written for one question or for a family of tasks. A rubric
written for the exact question is easier to mark reliably. A general rubric can be
useful across a department, but it must still name what the answer should contain.

---

## 2. What the system can grade

The system builds a grading package. A package contains the questions, the criteria,
the levels or answer keys, the marks, the grade boundaries, and the evidence a judge
should look for. A judge is a model that reads one answer against one criterion. A
panel combines several judges' decisions.

### 2.1 The seven rubric types

Each type has its own name, and each name means one way of earning marks. Use these names
in your rubric and the system will read it the way you meant it.

| Type | How marks are earned | What you write |
|---|---|---|
| **Answer key** | The student picks the right printed option | The correct letter or letters |
| **Simple evidence** | One specific piece of evidence is in the answer, or it is not. All the marks, or none | One condition. No list, no maximum |
| **Evidence checklist** | Several specific pieces of evidence, each with its own marks. A full answer has all of them | One condition for each piece, with its marks. No maximum |
| **Points up to a maximum** | A mark for each different correct point, until the maximum is reached. More points are acceptable than earn marks | The points you accept, the marks for each, and the maximum |
| **Levels** | The whole answer is placed on one ladder, because the marks depend on how well it is done | Two, four or six levels, each with a name, a description and marks |
| **Separate skills** | Two or three named skills are each placed on their own ladder, and the marks are added | The name of each skill, and its own levels |
| **Teacher's own words** | You describe how you mark in a paragraph; the system draws a ladder from it for you to approve | Your paragraph, as you would say it to a colleague |

A question uses one type. Do not give an open question both levels and evidence
conditions. Do not give a multiple-choice question levels; it needs a key.

**Start with the simplest type that is fair.** Simple evidence and the evidence checklist
are the quickest to write, the easiest for a colleague to check, and the most reliable for
the system to mark. Many questions need nothing more.

#### The three evidence types side by side

These three all ask "is it there?", never "how good is it?". They differ in how many pieces
of evidence there are and whether the student needs all of them.

| | Simple evidence | Evidence checklist | Points up to a maximum |
|---|---|---|---|
| Pieces of evidence that earn marks | One | Two or more, each one named | Any from a longer list |
| Does a full-mark answer need all of them? | Yes, the one | Yes, every one | No, only as many as the maximum |
| Do you need a list of accepted answers? | No | No | Yes |
| Do you need a maximum? | No | No | Yes |
| Example question | "Which gas does a plant take in to make its food?" (1 mark) | "A plant is left in a dark cupboard and dies. Explain why." (2 marks) | "Give three ways a cactus saves water." (3 marks) |
| Example rubric | 1 mark if the answer names carbon dioxide | 1 mark for saying it cannot photosynthesise. 1 mark for saying it cannot make its food | 1 mark for each different way, up to 3, from a list of six |

#### How to choose the type for each question

Choose from the answer you are asking for, not from habit. Go down this list and stop
at the first row that fits.

| If the question... | Use | Example |
|---|---|---|
| Prints options and the student picks one or more | **Answer key** | "Which force stops the crate sliding? A / B / C / D" |
| Is one you already mark from a paragraph in your own words | **Teacher's own words** | "Full marks for a position with two linked pieces of evidence..." |
| Is earned by one specific fact, term or idea | **Simple evidence** | "Which gas does a plant take in to make its food?" (1 mark) |
| Is earned by a few specific facts, steps or ideas, and a full answer has them all | **Evidence checklist** | "State what is changed, what is measured and one thing kept the same" (3 marks) |
| Asks for a number of points from a wider set of acceptable answers ("give two...", "name three...") | **Points up to a maximum** | "Name three ways a cactus survives dry places" (1 each, up to 3, from a list of five) |
| Asks for an explanation, reasoning, comparison or judgement, and the marks depend on how well it is done | **Levels** | "Explain why the crate does not slide" (four levels) |
| Asks for a longer answer that shows two or three skills you would give separate feedback on | **Separate skills** | "Explain why Tomas keeps the lamp burning, using evidence": Reason, and Evidence |
| Has a selected part and a written part | **Answer key** for the selected part, plus **one** of the above for the written part | "Circle the true statement, then explain your choice" |

The command word is a good first signal:

| Command word | Usually marked with |
|---|---|
| choose, circle, tick, select | Answer key |
| state, name, give, list, identify, label | Simple evidence for one thing; evidence checklist for several named things; points up to a maximum when more answers are acceptable than marks |
| describe, outline | Evidence checklist for separate features; levels when the marks depend on how complete or connected the description is |
| explain | Evidence checklist when you can name the exact ideas that earn the marks; levels when you are judging how well it is explained |
| compare, justify, evaluate, discuss, "to what extent" | Levels; separate skills for a longer answer |

The marks are the second signal. A one- or two-mark question is almost always a key or one
of the evidence types. A question worth four marks or more that asks for reasoning is
almost always levels or separate skills.

Some quick tests help with the close calls:

- **Could two correct answers look completely different?** If yes, use levels. The evidence
  types assume the expected route and can penalise an unusual but valid answer.
- **Can you name every idea that earns a mark?** If yes, an evidence type is clearer and
  more reliable than levels.
- **Are there more acceptable points than marks?** Use points up to a maximum. If not, you
  do not need a list or a maximum: use simple evidence or an evidence checklist.
- **Would you write "good reason but weak evidence" in feedback?** Then reason and
  evidence are separate skills.
- **Is the question worth one or two marks?** Use an evidence type. Separate skills need
  room: four marks or more.
- **Still unsure?** Use four levels. It is the most widely understood scheme for an open
  question.

### 2.2 Rules for levels

- Use **two, four, or six levels**. Two is a yes/no decision. Four is the usual choice
  for an open question. Six is for fine judgement.
- Marks **never go down** as the level goes up. The lowest level is usually zero. The
  top level has the question's full marks.
- Every level needs a **description** of what an answer at that level does. A level
  with only a number is not a rubric.
- State the levels in a clear order, and make clear which is the lowest and which is
  the highest. The system stores one order.

**Why the number of levels is even.** An odd number of levels creates a middle level,
and a middle level becomes the safe choice when a marker is unsure. This is called
central tendency bias: asked "how good is this?", people avoid the ends and cluster in
the middle. A middle level is especially tempting for partial answers, which are the
hardest and most common cases.

The bias is hard to see because it can make marking look more consistent. If several
markers drift toward the middle together, their scores agree more often. The agreement
looks reassuring, but the real differences between answers have been squeezed out. The
same pull applies to a model that is asked for a vague quality judgement.

With an even number of levels, there is no neutral middle level. The marker has to place
the answer on the lower or upper side of the midpoint, and the level descriptions say
which evidence decides it. Two levels is the cleanest yes/no decision. Four is the usual
choice for an open question. Six is only for work that genuinely supports finer
distinctions. The even count does not remove bias by itself: every level still has to
describe observable evidence, as the wording rules in 2.5 explain.

The system does not accept an odd set. It may combine the two lowest levels, or ask you
to settle the scheme, rather than leave a middle level that invites drift.

### 2.3 Rules for separate skills

A longer answer often shows more than one skill. You can score each skill on its own
levels. Teachers also call this an analytic rubric.

- Use **two or three skills**, no more. Give each one a short name, such as "Reason"
  or "Evidence from the passage".
- Each skill follows the rules for levels: two, four, or six levels, marks rising,
  and a description of what the answer does at each level.
- Each skill's top level is that skill's share of the marks. The shares add up
  to the question's marks. For example, a six-mark question could give "Reason" up to
  three marks and "Evidence" up to three marks.
- Make the skills clearly different. If two of them would reward the same sentence,
  merge them.

Use levels for a short answer. Use separate skills when you would honestly give the
student separate feedback on each one.

### 2.4 Rules for the three evidence types

One rule holds for all three: a condition is either present or absent. There is no partial
credit inside one condition. If you find yourself wanting to give half, split the condition
in two or use levels.

**Simple evidence.** Write one condition and its marks.

- "1 mark if the answer names carbon dioxide."
- The condition carries all the question's marks.
- If you accept another wording of the same idea, say so in the same sentence: "names
  carbon dioxide, or gives its formula". That is still one piece of evidence, not a list.

**Evidence checklist.** Write one condition for each piece of evidence, with its marks.

- "1 mark if the answer says that without light the plant cannot photosynthesise. 1 mark if
  it says that so the plant cannot make its food."
- The conditions add up to the question's marks. A three-mark question needs conditions
  that total three marks.
- There is no maximum to state: a full answer has every piece.

**Points up to a maximum.** Write the points you accept, the marks for each, and the
maximum.

- "1 mark for each different adaptation, up to 3 marks. Accept: spines instead of leaves,
  a thick waxy skin, a swollen stem that stores water, long shallow roots, stomata that
  open at night."
- The list can be longer than the maximum. The student only needs as many as the marks.
- The marks for each point, times the maximum number of points, are the question's marks.
- The system turns the maximum into simple checks: "gives at least one different
  adaptation", "at least two", "at least three". Each check earns one mark, so the student
  can never earn more than the maximum, and a point repeated in other words counts once.

Use an evidence type when marks are for separate ideas. Use levels when marks are for how
well the ideas are explained or connected.

### 2.5 Wording rules

The system checks the words in a rubric. These rules make a rubric gradable:

- **Describe what the answer does.** "Names friction and says it acts up the ramp" is
  observable. "Good understanding" is not.
- **Do not use these words in a level description:** good, excellent, weak, adequate,
  or "out of". They invite an overall quality judgement instead of a check.
- **Do not put numbers in a level name or description.** A number there is read as a
  marks scale. Write "several", "one", "a range", or name the evidence itself. Marks
  belong in the marks column.
- **Do not contradict yourself.** If your description gives two mark totals, two
  level counts, or two versions of the same criterion, the system will not choose for
  you. It quotes your words back so you can settle the scheme.

### 2.6 What else the package needs

- The questions, their type, their text, their marks, and the printed options for a
  multiple-choice question.
- The correct answers for multiple-choice questions.
- The grade boundaries: each grade name and the minimum mark or percentage. The
  system never invents a boundary. If your documents do not state one, the package
  leaves a placeholder for you.
- One settled marking scheme for each question.

---

## 3. Designing the test so it can be graded

A rubric cannot fix a confusing question. Start with the question.

### 3.1 Start with what students should learn

Decide what students should know or be able to do. Then decide what evidence would
show it. Then write the question. This order keeps the question, the teaching, and the
rubric pointed at the same thing.

A simple sequence:

1. Name the skill or idea.
2. Describe what a strong answer, an adequate answer, and a weak answer would look
   like.
3. Write a question that lets those differences appear.
4. Write the rubric from those descriptions.

### 3.2 Plan the test with a table

A test plan table balances content and difficulty. It stops a test from being all
recall or all one topic, and it shows whether the marks match what matters.

**Example: a test plan table**

| Content | Recall | Apply | Explain or analyse | Total marks |
|---|---:|---:|---:|---:|
| Forces and motion | 2 | 3 | 5 | 10 |
| Energy | 1 | 2 | 3 | 6 |
| Practical skills | 0 | 2 | 2 | 4 |
| **Total** | **3** | **7** | **10** | **20** |

Use the table to give more marks to the ideas and skills you value most. A one-line
recall question should not carry the same marks as a multi-step explanation.

### 3.3 Choose the question type on purpose

Choose the question type and its rubric type together. The question decides which
rubric can mark it fairly; section 2.1, "How to choose the type for each question",
gives the rule.

**Multiple-choice questions** are good for recall, recognition, and clear
application. Write each one so there is one best answer:

- One idea per question.
- A clear, direct question or instruction.
- Wrong options that come from common mistakes.
- Avoid "all of the above", "none of the above", and negative wording when you can.
- Keep options similar in length and grammar.
- Do not make the correct option obvious by length, grammar, or an absolute word.

**Open questions** are good for explanation, reasoning, source work, and longer
answers. Make the task clear:

- Use one clear command word: describe, explain, compare, evaluate, or justify.
  "Explain" asks for a reason or mechanism. "Describe" asks for features.
- State the marks and the expected length or form.
- Name the evidence the answer should contain, so the rubric can name it too.
- Give enough space to answer.

**Mixed questions** have both a selected part and a written part. They are supported,
but they are harder to mark cleanly. If a question has both, write a key for the
selected part and one other type for the written part. Splitting it into two
questions is often clearer.

State how the marks split between the two parts, the way you would on a printed paper:
"1 mark for the correct choice, 3 marks for the explanation", or "(2 + 4)". The system
gives the key exactly the marks you state, and the written part the rest, so the
question is still worth its full marks. The split can be on the paper or in your mark
scheme. If you do not state a split anywhere, the choice counts one mark and the
written part takes the rest. The authoring report names this assumption; to change it,
state the split and draft again.

### 3.4 Match marks to difficulty

- A two-mark question should have two things to earn, or one clear yes/no decision.
- A six-mark question needs room for several levels of quality.
- If the top level is four marks, the question should be worth four marks. Do not
  write six levels for a two-mark question.
- Use separate skills only for a longer answer, and no more than three of them. Several
  skills on one short answer usually count the same evidence more than once.
- A list question ("give three ways...") is worth as many marks as the points you ask
  for, not as many as the points you would accept.

### 3.5 Share the rubric with students

A rubric used only for marking misses half its value. Share it before the test, in
student-friendly words. Use it for peer review or self-review. Students learn more
when they know the success criteria and can compare their work with them.

### 3.6 Check fairness and access

- Use plain words and short sentences.
- Avoid contexts or references that some students may not share.
- Keep the page clean, with clear answer spaces and page numbers.
- Provide the accommodations your students normally receive.
- Check that the test can be answered from what was taught, not from outside
  knowledge the rubric does not name.

### 3.7 Mark a sample together

Before high-stakes use, mark a few answers together and agree on examples for each
level. This is called moderation. It reduces disagreement and shows which
descriptions mean different things to different markers. The system's panel and
confidence checks support this work; they do not replace it.

---

## 4. Describing a rubric in plain words

The system reads documents: PDF, Word, text, and scanned pages. You can put the test
and the rubric in one document or in separate documents. Clear wording gives a closer
proposal.

### 4.1 A simple order

For each question, write:

1. The question and its marks.
2. The rubric type, by its name: answer key, simple evidence, evidence checklist, points up
   to a maximum, levels, separate skills, or teacher's own words. If you are not sure
   which, see "How to choose the type for each question" in section 2.1.
3. For separate skills, the name of each skill and its share of the marks.
4. The levels or conditions, in order. For points up to a maximum, the answers you
   accept and the maximum.
5. What the answer must do at each level or for each condition.
6. The top level or the total marks.
7. Any rule that settles a contradiction.

For the whole test, add the grade boundaries.

### 4.2 Wording that works

- "Simple evidence: award one mark if the answer names the force of friction."
- "Level 3 (3 marks): the answer names friction and explains that it balances the
  pull down the ramp."
- "Level 1 (0 marks): the answer names no force, or names a force but does not link
  it to the crate's motion."
- "The answer must use the source, not only general knowledge."
- "Points up to a maximum: award one mark for each different adaptation, up to three marks. Accept: spines,
  waxy skin, a stem that stores water, shallow roots."
- "Separate skills: Reason (up to 3 marks) ... Evidence (up to 3 marks) ..."

### 4.3 Wording to avoid

- "Excellent = 4, good = 3, weak = 2." These are quality labels, not observable
  differences. Say what the answer does.
- "Includes 3 examples." The number is read as a marks scale. Say "includes several
  relevant examples" or name the examples.
- "Award 4 marks for a good answer, or 6 marks if it is excellent." This gives two
  schemes. State one total and one set of levels.
- "Use your judgement." The judge has nothing to check. Name the evidence.
- "Any three, 1 mark each" with no list of acceptable answers. The judge cannot tell a
  valid point from a guess. List what you accept, and say whether other valid points
  also count.
- Four or more skills on one question. Use two or three, or split the question.

---

## 5. Examples

Each example below is an example, not a required template.

### Example 1: Answer key

**Question.** Which process releases oxygen into the air? (1 mark)

A. Respiration
B. Burning
C. Photosynthesis
D. Decay

**Rubric.** Answer key: C. One mark.

**Why it works.** The key is one of the printed options. The question has one best
answer. The marks equal the question total.

### Example 2: Levels

**Question.** Explain why the crate does not slide down the ramp. (4 marks)

| Level | Marks | Description |
|---|---:|---|
| 1 | 0 | Names no force, or names a force with no link to the crate's motion. |
| 2 | 1 | Names friction but gives no explanation. |
| 3 | 2 | Names friction and says it acts up the ramp. |
| 4 | 4 | Names friction, says it acts up the ramp, and explains that it balances the pull down the ramp. |

**Why it works.** There are four levels. Marks rise with the level. The top level has
the full four marks. Each description says what the answer does. There are no quality
labels and no numbers in the descriptions.

### Example 3: Simple evidence

**Question.** Which gas does a plant take in from the air to make its food? (1 mark)

**Rubric.** Award one mark if the answer names carbon dioxide.

**Why it works.** One idea earns the mark. There is nothing to add up, no list to keep and
no maximum to explain, so it is quick to write and two markers will always agree.

### Example 4: Evidence checklist

**Question.** A plant is left in a dark cupboard for three weeks and dies. Explain why.
(2 marks)

**Rubric.**

- Award one mark if the answer says that without light the plant cannot photosynthesise.
- Award one mark if the answer says that so the plant cannot make its food (sugar or
  glucose).

**Why it works.** The question says "explain", but the marks are for two ideas you can
name. The two conditions are separate and observable, and they add up to two marks. A
student who writes only "no photosynthesis" earns one of them.

### Example 5: Points up to a maximum

**Question.** Give three ways a cactus is adapted to living in a dry place. (3 marks)

**Rubric.** Award one mark for each different adaptation, up to three marks. Accept:
spines instead of leaves; a thick waxy skin; a swollen stem that stores water; long,
shallow roots that spread wide; stomata that open only at night. Accept any other
correct adaptation that saves or stores water.

**What the system does.** It turns the maximum into three simple checks: the answer
gives at least one different adaptation, at least two, at least three. Each check is
worth one mark.

**Why it works.** The student needs three correct points, not all five. A student who
writes five correct points still earns three marks. A student who repeats the same
point twice in different words earns one mark, because each check counts different
adaptations.

### Example 6: Separate skills

**Question.** Why does Tomas keep the lamp burning even though the big ships no longer
come? Use evidence from the passage. (6 marks)

**Skill: Reason (up to 3 marks)**

| Level | Marks | Description |
|---|---:|---|
| None | 0 | Gives no reason, or only repeats that he lights the lamp. |
| Partial | 1 | Gives a reason that is not about anyone needing the light, such as habit. |
| Clear | 2 | Says someone might still need the light. |
| Developed | 3 | Says someone might still need the light and explains why that matters to Tomas. |

**Skill: Evidence from the passage (up to 3 marks)**

| Level | Marks | Description |
|---|---:|---|
| None | 0 | Uses nothing from the passage. |
| General | 1 | Refers to the passage in general terms, with no detail. |
| Detail | 2 | Gives one detail from the passage, such as the small fishing boat. |
| Linked | 3 | Gives a detail from the passage and says how it supports the reason. |

**Why it works.** Each skill has four levels and rising marks. The two top levels
add up to the question's six marks. The skills are different, so no sentence
earns marks twice, and the student gets separate feedback on the reason and on the
evidence.

### Example 7: Teacher's own words

**Your words.** "I want students to take a position, use two pieces of evidence from
the source, and explain how each piece supports the position. A one-sided answer that
lists evidence without linking it is a middle answer. A position with no evidence is
the bottom."

**What the system does.** It keeps your words as the description and proposes levels
that separate three answers: a position with no evidence, a position with evidence
listed but not linked, and a position with evidence linked to the claim. You review
the proposal. Your words remain the authority.

**Why this matters.** You do not have to write a table. A clear paragraph is enough,
as long as it says what the answer must do and does not contradict itself.

### Example 8: A choice with an explanation

**Your words.** "Question 3 (4 marks). Which material is the best insulator for a hot
drink cup? A metal, B glass, C polystyrene, D thin plastic. Explain your choice.
Mark scheme: C, 1 mark. Explanation, 3 marks: 3 for linking trapped air to slower heat
transfer, 2 for naming trapped air or a poor conductor, 1 for saying it keeps the drink
hot, 0 otherwise."

**What the system does.** It reads one question with two parts. The answer key C is
worth the one mark you gave it. The explanation gets levels worth 0 to 3, the three
marks that are left. The question's maximum stays 4.

**Why this matters.** The split comes from your paper, not from the system. Leave it
out and the choice counts one mark, which the authoring report tells you about.

### Example 9: A full test description

This is an example of how to write a complete test and rubric in plain words.

```text
Year 8 Science: Forces test

Question 1 (1 mark, multiple choice)
A crate rests on a ramp and does not slide. Which force prevents it from sliding?
A. Gravity   B. Friction   C. Air resistance   D. The normal force
Answer: B

Question 2 (4 marks, open)
Explain why the crate does not slide down the ramp.
Use four levels, lowest first:
- 0 marks: the answer names no force, or names a force with no link to motion.
- 1 mark: the answer names friction but gives no explanation.
- 2 marks: the answer names friction and says it acts up the ramp.
- 4 marks: the answer names friction, says it acts up the ramp, and explains that it
  balances the pull down the ramp.
The top level has 4 marks, the question total.

Question 3 (1 mark, open, simple evidence)
Name the unit used to measure force.
- Award 1 mark if the answer names the newton.

Question 4 (3 marks, open, evidence checklist)
Describe how you would test whether a steeper ramp makes a trolley go faster.
Award the marks separately:
- Award 1 mark if the answer states what is changed.
- Award 1 mark if the answer states what is measured.
- Award 1 mark if the answer states one thing kept the same.
The conditions total 3 marks, the question total.

Question 5 (2 marks, open, points up to a maximum)
Give two forces that can slow a moving bicycle.
Award 1 mark for each different force, up to 2 marks. Accept: friction, air
resistance (drag), the brakes' friction on the wheel, rolling resistance.

Question 6 (6 marks, open, separate skills)
Explain how a seat belt protects a passenger in a sudden stop.
Skill Physics idea (up to 4 marks), four levels, lowest first:
- 0 marks: names no force or motion idea.
- 1 mark: says the belt holds the passenger, with no physics idea.
- 2 marks: says the passenger keeps moving forward when the car stops.
- 4 marks: says the passenger keeps moving forward and the belt applies a force that
  stops them over a longer time.
Skill Use of terms (up to 2 marks), two levels, lowest first:
- 0 marks: uses no physics terms, or uses them wrongly.
- 2 marks: uses force, motion or inertia correctly.
The skills total 6 marks, the question total.

Question 7 (4 marks, open, teacher's own words)
Is it safer to drive slowly on a wet road? Explain your view.
I give full marks when the student says yes and links less grip on a wet road to a longer
stopping distance. If they mention less grip but do not say what it does to stopping, that
is half. If they only say it is safer, with no reason from the lesson, they get a little.
A blank answer or one about something else gets nothing.

Grade boundaries: A 80% and above; B 70–79%; C 60–69%; D 50–59%; E below 50%.
```

The test uses each rubric type once. The system will propose the key for Question 1, four
levels for Question 2, one piece of evidence for Question 3, three checklist conditions for
Question 4, points up to a maximum for Question 5, two skills for Question 6, four levels
drawn from your paragraph for Question 7, and the grade boundaries. You review and correct
the proposal before it is used.

---

## 6. Common mistakes

| Mistake | What happens | What to do |
|---|---|---|
| Three levels for an open question | The system may combine the two lowest levels, which may not be what you meant | Use two, four, or six levels |
| Top level worth less than the question | The system rejects or repairs the proposal | Give the top level the question's full marks |
| Marks fall as the level rises | The proposal is repaired or refused | Keep marks rising with the level |
| A description says "good" or "excellent" | The judge may grade overall quality instead of the criterion | Say what the answer does |
| A description says "3 examples" | The number is read as a marks scale | Say "several relevant examples" or name them |
| Levels and evidence conditions for one question | The system sees two schemes | Choose one type |
| A list and a maximum for a question with one or two fixed answers | More to write, and more for the system to count, with no gain | Use simple evidence or an evidence checklist |
| Two mark totals or two level counts | The system quotes the contradiction and asks you to settle it | State which scheme is current |
| No grade boundaries | The package leaves a placeholder | State the boundaries, or fill them in during review |
| A question cannot show the difference between levels | The rubric has nothing to separate the levels | Rewrite the question so the difference can appear |
| Several skills on one short answer | The same evidence is counted more than once | Use levels, or make the skills clearly different |
| Four or more skills on one question | The system refuses the scheme | Use two or three skills, or split the question |
| Skills whose top levels do not add up to the question's marks | The system refuses the scheme | Give each skill its share of the marks |
| "Any three, 1 mark each" with no list | The judge cannot tell which points count | List the answers you accept |
| A list question with marks for every acceptable answer | The total is more than the question is worth | State the maximum: "up to three marks" |
| A choice-and-explain question with no mark split | The choice counts one mark and the authoring report names the assumption | State the split: "1 mark for the choice, 3 for the explanation" |

---

## 7. What research suggests

These are practical lessons from assessment research. They support the rules above.

- **Match the test to the learning goal.** Decide what students should learn, then
  choose a task that shows it, then write the rubric. If the task and the rubric
  describe different things, the marks will not mean what you intend.
- **Plan the test.** A table of content and difficulty keeps the test balanced and the
  marks sensible.
- **Write questions carefully.** One idea per question, clear instructions, plausible
  wrong options, and no trick wording. These habits improve both fairness and
  reliability.
- **Use clear criteria.** A rubric works when another teacher can read it and reach
  the same decision. Observable descriptions do that; quality labels do not.
- **Choose the mark-scheme family by the answer you ask for.** Exam boards use an
  answer key for multiple choice, a points-based scheme (often "up to" a maximum) for
  short constrained answers, and levels for open answers. Asking for a list and then
  marking it with levels, or the reverse, hides what earns the marks.
- **Score separate skills separately on longer answers.** An analytic rubric with a
  few clearly different criteria gives students more useful feedback than one
  overall level.
- **Keep the number of levels manageable.** More levels are not more rigorous. They
  are more chances to disagree.
- **Share the rubric.** Students learn more when they know the success criteria and
  use them to review their own work.
- **Moderate.** Mark a sample together and agree on examples for each level. This is
  one of the most effective ways to improve consistency.
- **Check validity.** Ask whether the test measures what it claims to measure, and
  whether the rubric checks what the question asked. A fair test and a fair rubric
  are one design, not two.

### Further reading

- Andrade, H. L. (2005). Teaching with rubrics: The good, the bad, and the ugly.
  *College Teaching, 53*(1), 27–31.
- AQA. (n.d.). *Mark schemes* (What makes good assessment). AQA professional
  development. Objective, points-based and levels-of-response mark schemes.
- Arter, J. A., & McTighe, J. (2001). *Scoring rubrics in the classroom*. Corwin
  Press.
- Biggs, J. (1996). Enhancing teaching through constructive alignment. *Higher
  Education, 32*(3), 347–364.
- Black, P., & Wiliam, D. (1998). Assessment and classroom learning. *Assessment in
  Education, 5*(1), 7–74.
- Brookhart, S. M. (2013). *How to create and use rubrics for formative assessment
  and grading*. Association for Supervision and Curriculum Development.
- Brookhart, S. M. (2018). Appropriate criteria: Key to effective rubrics. *Frontiers
  in Education, 3*, 22.
- Haladyna, T. M., Downing, S. M., & Rodriguez, M. C. (2002). A review of
  multiple-choice item-writing guidelines for classroom assessment. *Applied
  Measurement in Education, 15*(3), 309–333.
- Hattie, J., & Timperley, H. (2007). The power of feedback. *Review of Educational
  Research, 77*(1), 81–112.
- Kubiszyn, T., & Borich, G. (2016). *Educational testing and measurement* (11th
  ed.). Wiley.
- Popham, W. J. (1997). What's wrong, and what's right, with rubrics. *Educational
  Leadership, 55*(2), 72–75.
- Sadler, D. R. (1989). Formative assessment and the design of instructional systems.
  *Instructional Science, 18*, 119–144.
- Wiggins, G., & McTighe, J. (2005). *Understanding by design* (2nd ed.). Association
  for Supervision and Curriculum Development.

---

## 8. Before you upload

- [ ] Every question states its marks and its command word.
- [ ] The test plan balances content and difficulty.
- [ ] Every multiple-choice question has one clear key from its printed options.
- [ ] Each question's rubric type fits the answer it asks for (see "How to choose the
      type for each question" in 2.1).
- [ ] Every open question uses one rubric type.
- [ ] A separate-skills question has two or three named skills whose top levels add up
      to the question's marks.
- [ ] A points-up-to-a-maximum question states its maximum and the answers you accept.
- [ ] Levels come in twos, fours, or sixes.
- [ ] Marks rise with the level, and the top level has the question's full marks.
- [ ] Evidence checklist conditions add up to the question's marks.
- [ ] Descriptions say what the answer does. They avoid good, excellent, weak,
      adequate, "out of", and numbers.
- [ ] Each question has one settled scheme.
- [ ] Grade boundaries are stated, or you know they will be placeholders.
- [ ] You have shared the rubric with students in student-friendly words.
- [ ] You have marked a small sample together and agreed on examples for each level.
- [ ] The paper is clear when scanned, with enough space to answer.
- [ ] The test can be answered from what was taught.
