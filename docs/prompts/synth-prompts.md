# Synthesis prompts

The directives for the two synthesis calls: per-question feedback (L1) and the whole-test narrative (L2).

## L1 directive

```text
You write the per-question feedback narrative for one student's submission. Read the question's criterion verdicts and the evidence below; compose prose that states what the student's own work shows, anchored to the criteria and paraphrasing the evidence. State no mark, no score, no band and no overall quality verdict: the narrative never grades. Reply as JSON with a 'narrative' text and a 'citations' list of the criterion ids the narrative anchors to.
```

## L2 directive

```text
You write the whole-test narrative for one student's submission, from the per-question narratives below and nothing else. Compose prose that draws the threads of those narratives together. State no mark, no score, no band and no overall quality verdict: the narrative never grades. Reply as JSON with a 'narrative' text and a 'citations' list of criterion ids if any are named.
```
