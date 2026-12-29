# Judging in Parts: Structured versus Holistic LLM Judgments on RefNLI

Code, frozen protocol, decision log and aggregate results for a study of four open language models on RefNLI.
The study compares a structured, reference-aware decomposition (D-matched) with a brief holistic assessment (H-matched),
under the same task definitions. The internal name of the study is **C1**, and files keep that prefix.

## Results in brief

**RefNLI (main study, 861 test pairs).** D-matched was less accurate in all four models. No difference was established in macro recall. Always
answering *neutral* would score 79.2%, above every condition, so accuracy must be read together with class recall.

**AmbiFC (second test, 900 pairs, equal classes).** The loss did not recur in every model. The table gives the accuracy of D-matched minus H-matched, in
percentage points, with simultaneous 98.75% intervals. AmbiFC has no *ambiguous* class, so that answer counts as an error in the primary analysis.

| Model | Primary analysis | *Ambiguous* read as *neutral* |
|---|---|---|
| Qwen2.5-7B | +4.9 [+1.3, +8.4] | +5.8 [+2.5, +9.1] |
| Llama-3.1-8B | −0.9 [−4.3, +2.5] | −1.0 [−4.4, +2.4] |
| Gemma-2-9B | −1.6 [−4.6, +1.4] | −0.3 [−3.0, +2.3] |
| Mistral-7B-v0.3 | −9.4 [−14.2, −4.7] | −1.7 [−5.6, +2.2] |

D-matched was more accurate for Qwen. It was less accurate for Mistral only when *ambiguous* counts as an error. No difference was established for Llama or
Gemma, which does not show that the two prompts are equivalent. The AmbiFC test was designed after the RefNLI results were known; its protocol and code were
published here before sampling, with one amendment.

## Contents

| Path | Content |
|---|---|
| `DECISIONS.md` | Dated log of every methodological decision, deviation and result |
| `protocol/` | Frozen prompts, D-rule, metrics, inference and execution specifications |
| `c1_*.py` | Runner, analysis and test code |
| `audit/c1_test_aggregate_results_v1.json` | Aggregate RefNLI test results, the source of every reported RefNLI result |
| `audit/`, `results/` | Validation, format and determinism reports |
| `ambifc/` | Protocol and code of the second test, on AmbiFC, fixed before sampling and before any model output |
| `ambifc/results/` | Aggregate results, sample manifest and run reports of the AmbiFC test |
| `ambifc_fields/` | Protocol, new prompt and code of a last experiment, on unused AmbiFC pages: do the questions or the closed fields go with the loss of neutral answers? Fixed before sampling; no results yet |
| `FILES_SHA256.txt` | SHA-256 of each file copied from the original study repository |
| `EXCLUDED_FILES.csv` | Files left out of this copy, with their SHA-256 and the reason |

## What is not included

RefNLI texts, prompts rendered with them and row-level model outputs are not redistributed. The dataset is available from its authors:
<https://github.com/refnli-authors/refnli>. Some scripts and manifests refer to excluded files, so the full test run cannot be
repeated from this copy alone. The study files are unmodified copies of the original commit `1cb3c85`; that repository, with
its full history, is not public.

AmbiFC texts, the sampled rows and their model outputs are not included either. The dataset is available from
<https://github.com/CambridgeNLIP/verification-real-world-info-needs>; `ambifc/ambifc_sample.py` draws the same sample from the files whose hashes are in
`ambifc/results/sample_manifest.json`.

`DECISIONS.md` also mentions earlier, separate experiments (Exp11 to Exp15). They are not part of this study.

## License

Everything is released under the MIT License ([LICENSE](LICENSE)), except the files below.

These files reproduce, with changes, the annotation guidelines in Appendix A of Chen et al. (2025), *On Reference
(In-)Determinacy in Natural Language Inference*, <https://arxiv.org/abs/2502.05793>. They are released under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), the license of that article
([full text](LICENSE-CC-BY-SA-4.0.txt)):

- `protocol/refnli_model_instructions_v1.txt`
- `protocol/refnli_model_instructions_prompt_body_v1.txt`
- `protocol/h_base_semantic_v1.txt`
- `protocol/j12_assembled_*_template_v1.txt` and `protocol/j12_assembled_*_template_v2.txt`

Main changes: the illustrative examples were removed, *claim* and *evidence* were mapped to *hypothesis* and *premise*, skipping and
web search were disabled, and the output format was added. The full list is in `DECISIONS.md`, in the entries of 2026-09-28.
The authors of RefNLI have not reviewed or endorsed this work.
