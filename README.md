# Judging in Parts: Structured versus Holistic LLM Judgments on RefNLI

Code, frozen protocol, decision log and aggregate results for a study of four open language models on RefNLI.
The study compares a structured, reference-aware decomposition (D-matched) with a brief holistic assessment (H-matched),
under the same task definitions. The internal name of the study is **C1**, and files keep that prefix.

**Result in brief.** D-matched was less accurate in all four models. No difference was established in macro recall. Always
answering *neutral* would score 79.2%, above every condition, so accuracy must be read together with class recall.

## Contents

| Path | Content |
|---|---|
| `DECISIONS.md` | Dated log of every methodological decision, deviation and result |
| `protocol/` | Frozen prompts, D-rule, metrics, inference and execution specifications |
| `c1_*.py` | Runner, analysis and test code |
| `audit/c1_test_aggregate_results_v1.json` | Aggregate test results, the source of every reported result |
| `audit/`, `results/` | Validation, format and determinism reports |
| `ambifc/` | Protocol and code of a second test, on AmbiFC, fixed before sampling and before any model output |
| `FILES_SHA256.txt` | SHA-256 of each file copied from the original study repository |
| `EXCLUDED_FILES.csv` | Files left out of this copy, with their SHA-256 and the reason |

## What is not included

RefNLI texts, prompts rendered with them and row-level model outputs are not redistributed. The dataset is available from its authors:
<https://github.com/refnli-authors/refnli>. Some scripts and manifests refer to excluded files, so the full test run cannot be
repeated from this copy alone. The study files are unmodified copies of the original commit `1cb3c85`; that repository, with
its full history, is not public.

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
