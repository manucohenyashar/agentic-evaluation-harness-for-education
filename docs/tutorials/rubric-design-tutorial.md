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

- **One score per skill.** Each skill is scored separately. For example, "uses
  evidence", "explains reasoning", and "reaches a conclusion" each get a score. This
  gives detailed feedback. The system uses this kind for open questions.
- **One overall score.** The whole answer gets one judgement. This is faster but gives
  less useful feedback. The system can support it, but most teachers get better
  results with one score per skill.

Rubrics can also be written for one question or for a family of tasks. A rubric
written for the exact question is easier to mark reliably. A general rubric can be
useful across a department, but it must still name what the answer should contain.

---

## 2. What the system can grade

The system builds a grading package. A package contains the questions, the criteria,
the levels or answer keys, the marks, the grade boundaries, and the evidence a judge
should look for. A judge is a model that reads one answer against one criterion. A
panel combines several judges' decisions.

### 2.1 Four rubric types

| Type | Use it for | What you describe | Marks |
|---|---|---|---|
| **Answer key** | Multiple-choice questions | The correct option letter or letters from the printed options | The question's marks |
| **Levels** | Open questions with several levels of quality | Two, four, or six levels. Each level has a name, a short description, and marks | Marks rise with the level; the top level has the question's full marks |
| **Levels from your prose** | Open questions where you wrote a paragraph about how you mark | Your own marking words, quoted as written | The top level has the question's full marks |
| **Checklist** | Open questions where separate pieces of evidence earn separate marks | One condition for each mark or group of marks | The conditions add up to the question's marks |

A question uses one type. Do not give an open question both levels and a checklist.
Do not give a multiple-choice question levels; it needs a key.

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
describe observable evidence, as the wording rules in 2.4 explain.

The system does not accept an odd set. It may combine the two lowest levels, or ask you
to settle the scheme, rather than leave a middle level that invites drift.

### 2.3 Rules for checklists

- Write one condition for each mark or group of marks. For example, "award one mark if
  the answer names the independent variable."
- Each condition is either present or absent. There is no partial credit inside one
  condition.
- The conditions must add up to the question's marks. A three-mark question needs
  conditions that total three marks.

Use a checklist when marks are for separate pieces of evidence. Use levels when marks
are for how well the pieces are explained or connected.

### 2.4 Wording rules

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

### 2.5 What else the package needs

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
selected part and a checklist or levels for the written part. Splitting it into two
questions is often clearer.

### 3.4 Match marks to difficulty

- A two-mark question should have two things to earn, or one clear yes/no decision.
- A six-mark question needs room for several levels of quality.
- If the top level is four marks, the question should be worth four marks. Do not
  write six levels for a two-mark question.
- Keep the number of criteria small. One criterion per question is clearest. Two or
  three can work. Many criteria on one short answer usually count the same evidence
  more than once.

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
2. The rubric type: levels, checklist, or answer key.
3. The levels or conditions, in order.
4. What the answer must do at each level or for each condition.
5. The top level or the total marks.
6. Any rule that settles a contradiction.

For the whole test, add the grade boundaries.

### 4.2 Wording that works

- "Award one mark if the answer names the force of friction."
- "Level 3 (3 marks): the answer names friction and explains that it balances the
  pull down the ramp."
- "Level 1 (0 marks): the answer names no force, or names a force but does not link
  it to the crate's motion."
- "The answer must use the source, not only general knowledge."

### 4.3 Wording to avoid

- "Excellent = 4, good = 3, weak = 2." These are quality labels, not observable
  differences. Say what the answer does.
- "Includes 3 examples." The number is read as a marks scale. Say "includes several
  relevant examples" or name the examples.
- "Award 4 marks for a good answer, or 6 marks if it is excellent." This gives two
  schemes. State one total and one set of levels.
- "Use your judgement." The judge has nothing to check. Name the evidence.

---

## 5. Examples

Each example below is an example, not a required template.

### Example 1: A multiple-choice answer key

**Question.** Which process releases oxygen into the air? (1 mark)

A. Respiration
B. Burning
C. Photosynthesis
D. Decay

**Rubric.** Answer key: C. One mark.

**Why it works.** The key is one of the printed options. The question has one best
answer. The marks equal the question total.

### Example 2: An open question with four levels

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

### Example 3: An evidence checklist

**Question.** Describe how you would test whether light is needed for
photosynthesis. (3 marks)

**Rubric.**

- Award one mark if the answer names the thing you change (light present or absent).
- Award one mark if the answer names the thing you measure (for example, starch or
  oxygen).
- Award one mark if the answer names one thing you keep the same (for example,
  temperature or leaf type).

**Why it works.** The three conditions are separate and observable. They add up to
three marks. A student who plans a good test but forgets a control still earns
partial credit.

### Example 4: Levels taken from your own words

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

### Example 5: A full test description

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

Question 3 (3 marks, open, checklist)
Award the marks separately:
- Award 1 mark if the answer states what is changed.
- Award 1 mark if the answer states what is measured.
- Award 1 mark if the answer states one thing kept the same.
The conditions total 3 marks, the question total.

Grade boundaries: A 80% and above; B 70–79%; C 60–69%; D 50–59%; E below 50%.
```

The system will propose the key for Question 1, four levels for Question 2, three
checklist conditions for Question 3, and the grade boundaries. You review and correct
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
| Levels and a checklist for one question | The system sees two schemes | Choose one type |
| Two mark totals or two level counts | The system quotes the contradiction and asks you to settle it | State which scheme is current |
| No grade boundaries | The package leaves a placeholder | State the boundaries, or fill them in during review |
| A question cannot show the difference between levels | The rubric has nothing to separate the levels | Rewrite the question so the difference can appear |
| Many criteria on one short answer | The same evidence is counted more than once | Use one criterion, or make the criteria clearly different |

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
- [ ] Every open question uses one rubric type.
- [ ] Levels come in twos, fours, or sixes.
- [ ] Marks rise with the level, and the top level has the question's full marks.
- [ ] Checklist conditions add up to the question's marks.
- [ ] Descriptions say what the answer does. They avoid good, excellent, weak,
      adequate, "out of", and numbers.
- [ ] Each question has one settled scheme.
- [ ] Grade boundaries are stated, or you know they will be placeholders.
- [ ] You have shared the rubric with students in student-friendly words.
- [ ] You have marked a small sample together and agreed on examples for each level.
- [ ] The paper is clear when scanned, with enough space to answer.
- [ ] The test can be answered from what was taught.
