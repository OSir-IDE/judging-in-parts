# Second dataset: AmbiFC. Protocol

Approved by the author and frozen on 2026-12-29, by the commit that adds this file. At that time no row had been sampled and no model had
run on AmbiFC.

## 1. Question and status

On a class-balanced set of ordinary fact-verification pairs, are labels less accurate after the structured prompt (D-matched) than after
the brief assessment (H-matched)?

- **A new test, not an exact replication.** AmbiFC has no *ambiguous* class and does not target reference mismatch.
- **What we already know.** The RefNLI test results are known: accuracy was lower with D-matched in all four models, and no difference in
  macro recall was established. No AmbiFC result with these prompts is known.
- **Why AmbiFC.** It was named as a possible later dataset in `DECISIONS.md` on 2026-09-25, before any model output.
- **What was read.** The assistant read the AmbiFC paper, which prints a few example pairs, and the official README and code. Nobody has
  opened the data files for this study.
- **Publication.** The result is reported whatever its direction.

## 2. Data

- **Source.** Official AmbiFC files (Glockner et al., 2024), `test.certain.jsonl` and `dev.certain.jsonl`, pooled. We train nothing, so
  the split between them has no role here. SHA-256: test `673223e0f99f20572965ab737dd255a84cf4244dd94f01f524601a063888c992`, dev
  `a99d904610557396ab393bab2ec49d1722511be59b75f40c0b5cd331628e3b05`.
- **Gold label.** The official aggregated passage label: supporting = *entailment*, refuting = *contradiction*, neutral = *neutral*.
- **Excluded.** Rows with a missing label or empty text, and repeated claim-passage pairs after the first.
- **Hypothesis.** The claim, unchanged.
- **Premise.** `Wikipedia page: {entity}. Section: {section}.`, a line break, then the non-empty sentences joined by spaces. When
  the section title is empty, the `Section` part is left out. The authors
  of AmbiFC also gave their models the page and section titles. Without them, a passage may not say whom it is about.

**Available rows** (counts only, 2026-12-29; no text was read):

| Class | Rows | Wikipedia pages |
|---|---|---|
| entailment | 1,518 | 822 |
| contradiction | 499 | 342 |
| neutral | 5,561 | 1,835 |

**Sample.** 300 rows per class, 900 in total, with at most one row per Wikipedia page within a class. The same page can appear in different classes.

**Random choice.** Within each class, rows are ordered by the SHA-256 of `judging-in-parts-ambifc-v1|claim_id|wiki_passage`. Going down this
order, a row is taken if its page has not been used in that class, until 300 rows are reached. Nobody chooses or replaces rows by hand.

**How this rule was set.** A first draft used the test file alone and limited rows per page only if every class had 300 pages. The test file has
335 contradiction rows from 231 pages. After seeing these counts, and before any sampling or model output, we pooled the two files so that
rows within a class come from different pages.

## 3. Conditions and models

- H-matched and D-matched only, with the frozen version 2 prompts **unchanged**.
- The prompts still offer four labels. Here *ambiguous* is never the gold label, so it counts as an error in the primary analysis.
- The same four models, revisions, 4-bit setting, greedy decoding, 256-token limit and output parser as in the RefNLI test.

This makes 7,200 outputs (900 rows, two conditions, four models).

## 4. Analysis

**Primary endpoint.** For each model, accuracy of D-matched minus accuracy of H-matched on all sampled rows. Invalid outputs count as errors.
Because classes have equal size, accuracy equals the average recall of the three classes.

**Uncertainty.** Bootstrap over Wikipedia pages, 50,000 replicates, percentile intervals, NumPy PCG64 with seed 20260928. Resampling whole pages lets class sizes vary, so each
replicate averages the three class recalls. A replicate without rows of some class is drawn again. Simultaneous 98.75% intervals cover the four
models (Bonferroni). A difference is *established* only if its interval excludes zero.

**Prespecified sensitivity analysis.** The same difference with *ambiguous* answers read as *neutral*, because AmbiFC annotators had no
*ambiguous* option. If it leads to a different reading from the primary analysis, both are reported side by side.

**Descriptive only.** Class recall, label changes, share of *ambiguous* answers, D-rule, validity.

**Reading the result, for each model**

| Primary interval | Reading |
|---|---|
| Entirely below zero | D-matched is less accurate here too, with balanced classes |
| Entirely above zero | D-matched is more accurate here; the RefNLI loss does not extend to this setting |
| Includes zero | No difference established. This is not evidence of equivalence |

Results are given per model. RefNLI and AmbiFC results are not pooled.

**Expected precision.** If one answer in three changes between correct and wrong, intervals extend about 5 points on each side, and a true
difference of about 6 to 7 points is detected with 80% probability. Pages shared between classes can change this slightly. Smaller effects may be missed.

## 5. Execution

1. Freeze and publish this protocol with the scripts, after testing them on invented rows: `ambifc_sample.py`, `ambifc_run.py`,
   `ambifc_analyse.py`, `ambifc_common.py`, `ambifc_tests.py`. They reuse the prompts, model loading, decoding and parser of the RefNLI test, unchanged.
2. **Draw the sample.** No model runs. Every prompt plus 256 tokens must fit the context of every model. A row that does not fit is replaced by
   the next eligible row in the fixed order, for all models. If fewer than 300 rows fit in a class, the study stops.
3. **Format and memory check.** 20 rows from `train.certain.jsonl`, chosen with the same fixed order and never used for results. Only validity and
   length are inspected. Each model also answers one meaningless prompt as long as its longest test prompt, to check GPU memory. If more than 5% of
   the 20 outputs are invalid in any model and condition, or memory is not enough, stop and decide openly before the test.
4. **Run the test once.** After an interruption, completed rows are kept and only missing rows are generated.
5. **Run the analysis once** and record the results.

Any later change is dated and explained. Analyses not listed here are labelled post hoc. The author opens the data and launches every run; the
assistant sees only aggregate output.

## 6. Limits known in advance

- AmbiFC passages can have up to 20 sentences, longer than RefNLI premises.
- AmbiFC labels come from crowd workers with their own guidelines. They do not follow the RefNLI guidelines used in the prompts.
- Only pairs that no annotator marked as uncertain are used, so they may be easier than average.
- Claims derive from BoolQ and passages from Wikipedia. The models may have seen both.
- Accuracy on a balanced sample does not estimate accuracy at natural class frequencies.

## 7. Amendments

**Amendment 1, 2026-12-29, before sampling and before any model output.** The sampling script stopped without drawing the sample, because some
Wikipedia pages in `train.certain.jsonl` also occur in the test or dev file. We had assumed, from the AmbiFC paper, that the splits share no page.
The 20 rows of the format check are now taken only from pages that occur in neither file. The rule for the test sample does not change:
at most one row per page within a class, whichever file the row comes from.
