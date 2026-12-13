# Reading the AI calls: a short tutorial

*For the teacher. You need the console open in your browser. You do not need to be a programmer, and you never need to read a technical identifier.*

The grading system uses AI (artificial intelligence) models to read papers and to propose a level for each rubric line. It keeps a record of every one of those calls: the question it sent and the answer that came back, exactly as they were sent and received. This tutorial shows where that record lives in Daymark, how to read one call, and how to get from a student's grade to the call that produced it.

## What the log holds

Every time Daymark asks a model to do something — read a page, grade an answer, propose a band, write feedback — it writes the question and the answer into a log on this computer. The log is for you: it is how you can see why a grade is what it is.

Two things to know about it:

* **The log holds students' answers.** The pages and answers you uploaded are in the calls it shows. It sits on the machine that holds the console, behind the same access as every other screen.
* **The log is deleted with the class.** When you delete a class, its part of the log goes with it.

## Opening the log

1. In the left pane, open **Operations** (it starts collapsed).
2. Click **Logs**.

The Logs page always reads the grading run chosen in the top bar's **Grading run** switcher. If no run is chosen, the page says so and asks you to choose one.

The page has three tabs:

* **AI decisions** — opens first. One row per answer (a student and a rubric line), with the level the system chose, the evidence it quoted, each grader's vote and its confidence. This is the view to start with when you want to understand a grade.
* **Run log** — the run's own record: what each stage did, in order, with its time.
* **AI calls** — the raw call log this tutorial is about: one row per model call, with the exact question and answer.

Click **AI calls**.

## Reading one call

The rows list the calls newest first. The search field narrows the list by a student's name, a question or a model; the **Which calls** filter narrows it to one kind of call. The counted filters beside them show how many calls of each kind and each model are on the page.

Each closed row shows, on one line: the kind of call, the student and question it was about, the model that answered, when it was made, how long it took and what it cost.

Click a row to open it. An open row is headed by what was graded — for example "Dana Levi — Q2" — and shows its record in labelled panels:

* **Question sent to the decision model** (or **Question sent to the judge**) — the exact question the AI was asked.
* **The decision model's answer** (or **The judge's answer**) — the exact answer that came back.

Both panels are shown word for word; nothing is summarised or shortened. **Copy** copies the panel as you see it. **Copy JSON** copies the complete recorded call — JSON (JavaScript Object Notation) is the technical text the models exchange — and carries a warning, because it may contain the student's work.

A decision-model answer also reads like this:

> Chose: adequate
> Chance: none 2%; limited 3%; adequate 4%; full 91%
> confidence 0.91, needed above 0.80 — accepted

That is the decision in full: the band it chose, how likely each band was, and whether the answer was accepted on its own or sent to a judge instead. When the confidence was not enough, the line ends "— not accepted", and the question went to the judge.

## From a student's grade to the call

On a student's page (open any student from **Results**), each question has a **How was this graded?** link. Clicking it opens the AI calls view already filtered to that student, that question and this run — the calls that produced that grade, in order. No extra confirmation is needed, for any class.

The same answer is also in the **AI decisions** tab, where its panel shows the read, each grader's vote, the decision and your own action in one place.

## The same log from the command line

The same log can be read without the browser. This is optional, and an engineer will usually do it:

```
python -m aeh logs ai-calls --data-dir <data folder> --student "<name>" --full
```

You can narrow it with `--cohort`, `--package`, `--question`, `--kind` or `--outcome`, and page through with `--json`. `--full` shows the question and the answer for every call, the same two panels the browser shows.

## When something looks wrong

* **A grade surprises you** — read the call behind it, then use **Change the grade** on the student's page. Your change is recorded next to the original.
* **The answer repeats the student's words oddly, or misses their best line** — that is what the "Check" marks on the Results screen are for. Each one names its reason.
* **The log looks empty** — the calls belong to a run. Choose the run in the top bar's **Grading run** switcher, and check that you are in the right class.
* **A call shows "(not recorded)"** — the record does not hold that part of the exchange. The page says so rather than inventing an answer.
