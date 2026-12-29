# Questions or fields? Protocol of the last experiment

Approved by the author and frozen on 2026-12-29, before any row was sampled and before any model ran with the new prompt.

## 1. Question and status

In the RefNLI and AmbiFC tests, all four models recognised fewer *neutral* pairs with the structured prompt (D-matched) than with the brief
assessment (H-matched). D-matched differs in two ways: it asks specific questions, and it asks for the answers in closed fields. Which of the two
goes with the loss?

- **What we already know.** The results of both tests, and an exploratory analysis of the saved AmbiFC outputs. In that analysis, most lost neutral pairs already
  had a non-neutral answer in the fields, but the field involved changed from model to model. This experiment was designed after seeing all of that.
- **What is new.** One new prompt, and AmbiFC rows whose pages were not used in the first AmbiFC test.
- **This is the last experiment of the study.** The result is reported whatever it is, and no further test follows from it.

## 2. Conditions

| Condition | Asks the three questions | Form of the answer |
|---|---|---|
| H-matched | No | Free text, at most two short sentences |
| Q-text (new) | Yes | Free text, at most two short sentences |
| D-matched | Yes | Three fields with fixed values |

H-matched and D-matched are the frozen version 2 prompts, unchanged. Q-text is the H-matched prompt with its instruction replaced by
[`q_text_instruction.txt`](q_text_instruction.txt), which puts the D-matched questions into words. Definitions, guidelines, input and output format are those
of H-matched. At most two questions apply to any row, so two sentences are enough.

The four models, their settings and the output parser are those of the previous tests.

## 3. Data

- **Source.** The three AmbiFC files `train`, `dev` and `test` (`.certain.jsonl`), pooled, with the hashes recorded in the script. Nothing is trained.
- **Excluded.** Every Wikipedia page used in the first AmbiFC test or in its format check. The other rules on eligible rows, labels and premises are unchanged.
- **Availability, counted before freezing.** After this exclusion, 2,801 pages have a *neutral* row, 508 a *contradiction* row and 1,622 an *entailment* row. None of
  these rows has a claim used in the first test. Only counts were inspected.
- **Sample.** 900 *neutral*, 150 *contradiction* and 150 *entailment* rows, 1,200 in total, with at most one row per page within a class. Neutral rows are more numerous
  because the primary endpoint uses only them.
- **Order.** SHA-256 of `judging-in-parts-ambifc-fields-v1|claim_id|wiki_passage`. The first eligible rows are taken. If a class has too few rows, the study stops.
- **Format check.** 20 further rows from pages outside the sample, never used for results.

This makes 14,400 outputs (1,200 rows, three conditions, four models).

## 4. Analysis

**Primary endpoint: neutral recall**, the share of neutral rows labelled *neutral*. Invalid outputs count as errors. For each model we estimate two differences:

- **Questions:** Q-text minus H-matched.
- **Fields:** D-matched minus Q-text.

They add up to the full difference between D-matched and H-matched.

**Uncertainty.** Bootstrap over Wikipedia pages, 50,000 replicates, percentile intervals, NumPy PCG64 with seed 20260928. Simultaneous 99.375% intervals cover the
eight comparisons (Bonferroni). A difference is *established* only if its interval excludes zero.

**Prespecified sensitivity analysis.** The same differences with *ambiguous* read as *neutral*, because AmbiFC has no *ambiguous* class. If the reading changes, both are
reported.

**Secondary, unadjusted 95% intervals.** The full difference D-matched minus H-matched in neutral recall; and all three differences in the average recall of contradiction and entailment.
The second shows whether a gain on neutral pairs comes with a loss elsewhere.

**Descriptive.** Answers by class, and the share of assessments within two sentences.

**Reading the result, for each model**

| Questions | Fields | Reading |
|---|---|---|
| Below zero | Not established | The loss goes with asking the questions |
| Not established | Below zero | The loss goes with the closed fields |
| Below zero | Below zero | Both contribute |
| Not established | Not established | The source of the loss is not established |

Any other pattern is described as it is. We call an explanation **common** only if the same difference is established below zero in at least three of the four models, in the primary
analysis. We also say whether the sensitivity analysis agrees. Otherwise we report that the source varies or is not established.

**Expected precision.** If one answer in four changes between correct and wrong, intervals extend about 4.5 points on each side, and a true difference of about 6 points is
detected with 80% probability. Smaller effects may be missed.

## 5. Execution

One script, `fields.py`, runs four steps in this order. It reuses the published AmbiFC code without changes.

1. `sample`: draws the rows. No model runs.
2. `format`: 20 rows per model and condition, plus one meaningless prompt as long as the longest test prompt. Only validity, length and memory are inspected. More than 5% invalid outputs in
   any model and condition, or insufficient memory, stops the study.
3. `test`: one run. After an interruption, completed rows are kept and only missing rows are generated.
4. `analyse`: one run.

Any later change is dated and explained. Analyses not listed here are labelled post hoc. The author launches every step; the assistant sees only aggregate output.

## 6. Limits known in advance

- Q-text and D-matched differ in more than closed answers: number of keys, wording, and length of the output.
- Models may not answer the questions they are asked in free text. We do not check this automatically.
- *Neutral* recall says nothing about overall accuracy, and the class sizes of this sample are artificial.
- One new wording was written, and other wordings could behave differently.
- The limits of the first AmbiFC test on labels, passage length and possible prior exposure apply here too.
