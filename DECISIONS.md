# DECISIONS.md

## Purpose

This file records methodological and design decisions for the **AI Frontiers / `rag_verifier` project** and for the newer **C1 framing study on RefNLI**.

The goal is to preserve:
- what was decided;
- when it was decided;
- why;
- what alternatives were considered and rejected;
- which decisions are frozen versus still provisional.

This log is not a results file. It should not be edited retrospectively to make later outcomes look cleaner.

**Retrospective consolidation note (2026-09-28):** Entries up to 2026-09-28 were consolidated retrospectively from chat and project history. Earlier entry dates, including 2026-09-25, should be treated as approximate decision/consolidation dates rather than guaranteed exact timestamps. From 2026-09-28 onward, every new entry uses the actual decision date. Once the project is under Git, commit history may serve as independent timing evidence.

---

# A. Project-level decisions

## 2026-09-25 — Separate the project report from the C1 scientific paper
**Status:** FROZEN

**Decision:** Maintain two distinct deliverables.

### Project report / portfolio artifact
The report will cover the full project trajectory:
- original factual-verification problem;
- `rag_verifier` architecture;
- Exp01–Exp13 development;
- official holdouts;
- baselines and blind audit;
- methodological failures and negative results;
- package replay;
- Exp15 preregistration and freeze;
- literature review;
- transition to the C1 study;
- limitations and lessons learned.

### C1 paper
The paper will focus only on the framing study using public human-annotated datasets.

**Reason:** The course/portfolio report should preserve the research process, including failed and revised ideas. The scientific paper should answer one focused research question without importing the full exploratory history.

**Rejected alternative:** Collapse everything into one paper/report.

---

## 2026-09-25 — Preserve and correctly attribute the historical advantage reduction
**Status:** FROZEN

**Decision:** The blind cross-model audit and the later sensitivity analysis are two distinct steps and must be reported separately.

- The blind cross-model audit identified an ambiguity around the distinction **“recommended ≠ practical.”**
- A global sensitivity rule based on that distinction was then applied to **all 45 Exp13 cases**. Under that rule, the historical net advantage of `rag_verifier` over direct Qwen was reduced from **5 cases to 1**.
- Therefore, the **5→1 reduction is attributed to the globally applied sensitivity rule**, not to the audit by itself.
- Separately, the historical net advantage over direct Qwen on Exp13 depended on the consistency rescue: the strict configuration without rescue scored **35/45**, compared with **37/45** for direct Qwen.

**Reason:** This preserves the methodological sequence accurately: blind audit identified the ambiguity; the global sensitivity rule quantified its effect; and the rescue analysis identified where the historical net advantage came from.

---

## 2026-09-25 — Exp13 and Exp15 remain immutable
**Status:** FROZEN

**Decision:**
- Official Exp11 result remains **37/45**.
- Official Exp13 result remains **42/45**.
- Exp15 remains frozen and parked.
- Exp15 will be executed only if needed for the course or a later project purpose.
- No changes to Exp13 or Exp15 are allowed in response to the new C1 route.

**Reason:** Preserve holdout discipline and avoid retroactive tuning.

---

# B. C1 scientific question

## 2026-09-25 — Main scientific direction: framing effects on human-annotated public data
**Status:** FROZEN

**Decision:** The main scientific line is no longer Exp15. It is a study of whether **decomposed judging changes NLI/fact-verification decisions**, evaluated against human gold labels.

Primary dataset: **RefNLI**.

Possible later datasets:
- AmbiFC;
- VitaminC as a contrastive control, with overlap auditing against RefNLI.

**Reason:** Human gold labels remove the central validity problem of synthetic/model-generated labels.

---

## 2026-09-25 — Scope of the claim
**Status:** FROZEN

**Decision:** RefNLI is treated primarily as a test of **reference/context decomposition**, not as a direct test of the broader same-referent / same-attribute decomposition used in earlier `rag_verifier` experiments.

**Reason:** RefNLI was designed around reference (in-)determinacy. Any scientific claim must stay within that scope.

**Rejected alternative:** Generalize RefNLI results directly to attribute decomposition.

---

# C. RefNLI dataset freeze

## 2026-09-25 — Dataset identity
**Status:** FROZEN

**Dataset:** `refnli.jsonl`

**SHA-256:**  
`7f66bb0a9036b74ef01cd17919ccfec732077aa77d28f2056dca8d026a9c63c4`

**Rows:** 1,143

**Schema:**
- `hypothesis`
- `premise`
- `label`
- `source`

**Gold label counts:**
- neutral: 905
- ambiguous: 135
- contradiction: 66
- entailment: 37

**Reason:** Freeze the exact dataset bytes before prompt development or model evaluation.

---

## 2026-09-25 — Keep Ambiguous as a separate class
**Status:** FROZEN

**Decision:** Do not collapse `ambiguous` into `neutral`.

**Reason:** The Neutral/Ambiguous distinction is central to RefNLI and to the framing question.

**Implication:** LLM framing experiments are evaluated as a 4-class task.

---

## 2026-09-25 — NLI baselines remain a separate 3-class analysis
**Status:** FROZEN

**Decision:** Standard NLI models such as mDeBERTa-base and DeBERTa-v3-large are not forced into the 4-class RefNLI task.

Primary NLI-baseline analysis:
- exclude gold `ambiguous`;
- evaluate entailment / contradiction / neutral only.

4-class behavior may be reported descriptively, with Ambiguous recall necessarily zero, but must not be treated as a directly comparable primary score.

**Reason:** The baseline model label space differs from RefNLI.

---

## 2026-09-28 — Test isolation, dev-only working copy, and single-use policy
**Status:** FROZEN

**Decision:** No file accessible from the project working tree may allow an agent to reconstruct RefNLI test content or test gold labels.

Operational state after the 2026-09-28 isolation pass:
- the full `refnli.jsonl` dataset is stored outside the project working tree;
- the frozen split CSV and split manifest are stored outside the project working tree;
- the nested `.git` directory from the cloned official RefNLI repository was also moved outside the project working tree, so the full dataset cannot be recovered from that local Git history;
- the only RefNLI data retained in the project is the materialized development input file **without gold labels**: `data/refnli_c1/refnli_dev_inputs.jsonl`;
- development rows: **282**;
- fields retained: `row_id`, `hypothesis`, `premise`, `source`;
- development SHA-256: `cd2dbc669cf3da4ae3d53cd9d4f4fb6420e3c81cc6953d3f8cfdefae0c02b551`;
- the full dataset, split and manifest were verified against their frozen hashes before/after relocation.

**Single-use rule:** The RefNLI test set is evaluated exactly once, after every unresolved protocol item in section J is frozen. Any rerun must be logged with its reason and cannot silently replace the original test run.

**Git status at isolation time:** As of 2026-09-28, `AI-Frontiers-Lab` was **not yet a Git repository** (`git rev-parse --is-inside-work-tree` returned “not a git repository”). Therefore there is no project-level Git history in which the full RefNLI dataset could already have been committed. The separate nested RefNLI repository metadata was removed from the working tree as described above.

**Reason:** File-name-based hiding is insufficient. The security boundary is whether test content or gold labels can be reconstructed from any artifact available to coding agents.

**Rejected alternative:** Keep the full dataset/split in the project and rely only on agent permission rules or file-name conventions.

---

# D. Grouping and split

## 2026-09-25 — Split unit is connected components, not rows
**Status:** FROZEN

**Decision:** Two rows belong to the same group if they are connected directly or transitively by:
- identical `hypothesis`, OR
- identical `premise`.

Equality uses:
- Unicode NFKC normalization;
- whitespace collapse.

No semantic similarity, fuzzy matching, embeddings, or lowercase-based approximate grouping are used.

**Observed structure:**
- 152 connected components;
- median component size: 7;
- maximum component size: 15;
- 3 components connect multiple hypotheses;
- 2 components span multiple `source` values.

**Reason:** Splitting only by row would leak repeated claims. Splitting only by hypothesis would still miss real links created by repeated premises.

---

## 2026-09-25 — Development/test ratio is 25/75
**Status:** FROZEN

**Decision:** Use approximately:
- 25% development;
- 75% test.

**Reason:** Development is used only for format/parsing stabilization, while the main goal is to estimate the framing effect with as much test information as possible.

**Rejected alternative:** 50/50 split.

---

## 2026-09-25 — Split algorithm and seed
**Status:** FROZEN

**Algorithm:** `StratifiedGroupKFold`

**Parameters:**
- `n_splits = 4`
- `shuffle = True`
- `random_state = 20260925`
- fold 0 = development
- folds 1–3 = test

**Reason:** Preserve group integrity while approximately stratifying labels.

**Anti-shopping rule:** The fold is not reselected after inspecting distributions.

---

## 2026-09-25 — Official RefNLI C1 split
**Status:** FROZEN

### Development
- rows: 282
- groups: 38
- ambiguous: 34
- contradiction: 17
- entailment: 8
- neutral: 223

### Test
- rows: 861
- groups: 114
- ambiguous: 101
- contradiction: 49
- entailment: 29
- neutral: 682

### Integrity
- group overlap: 0
- exact duplicate groups: 3
- exact duplicate groups crossing split: 0

**Split SHA-256:**  
`06eaf1493e42f2fa9ff5dd36959ef30842cd3426ccd82e21b633edd9289cbfb2`

**Manifest SHA-256:**  
`4231440e45866c165bbc2a47e5e174901634e46373b0f866efb0f1a1fa9c6e3d`

---

## 2026-09-25 — Do not rebalance by `source` post hoc
**Status:** FROZEN

**Decision:** Keep the frozen split even though the `source` proportions are not perfectly matched between dev and test.

**Reason:** Reoptimizing the split after inspecting `source` proportions would be post-hoc split optimization.

**Rejected alternative:** Change algorithm/seed to improve `source` balance.

---

## 2026-09-25 — Exact duplicates remain in the primary dataset
**Status:** FROZEN

**Decision:** Keep all 1,143 official RefNLI rows in the primary analysis.

A later sensitivity analysis may deduplicate exact duplicate records.

**Reason:** Preserve the official dataset while documenting the effect of the three exact duplicate groups.

---

# E. Prompt conditions

## 2026-09-28 — Five-condition framework
**Status:** FROZEN

The primary task definition remains the same across matched conditions.

**Amended 2026-09-28:** Exact condition wording, decomposition vocabulary, D-rule, JSON schemas, parsing rules, and prompt assembly were subsequently reviewed and frozen in the dedicated protocol entry below.

### H-base
Minimal holistic instruction with label names but without the full official class definitions.

Purpose:
- diagnostic only;
- measures behavior under an under-specified task definition.

### H-direct
Full official task/class definitions, then direct final label with no required pre-decision assessment.

Purpose:
- secondary control;
- provides the comparison for the effect of explicitly eliciting a holistic assessment before the final label.

### H-matched
Full official task/class definitions, followed by a **brief free-form holistic assessment** before the final label.

Frozen framework constraints:
- assessment is short (target: maximum two brief sentences);
- it must remain holistic rather than being decomposed into separate reference/context/relation questions;
- the model then outputs the final label.

Role:
- **primary control condition**.

### D-matched
Full official task/class definitions, identical in semantic content to H-matched, followed by a **structured reference-aware decomposition** and then the model's own final label.

Requirements:
- same task definition and same label definitions as H-matched;
- the model must emit the decomposed intermediate fields before the final label;
- **the model itself outputs the final label**;
- the exact field vocabulary remains to be frozen.

Role:
- **primary treatment condition**.

### D-rule
Secondary derived condition.

Requirements:
- no separate model prompt;
- computed deterministically from D-matched intermediate fields;
- used to separate the effect of the model's final aggregation from the effect of the structured decomposition itself.

**Reason:** Requiring an explicit pre-decision assessment in H-matched reduces the confound between “structured decomposition” and merely “being asked to produce something before answering.” H-direct remains as a secondary control for that elicitation effect.

**Important interpretation rule:** The treatment is not claimed to be “structure only.” It is defined as **structured reference-aware decomposition** and includes the imposed field structure, ordering, and named intermediate categories.

---
## 2026-09-25 — Primary contrast
**Status:** FROZEN

**Primary comparison:**  
`D-matched vs H-matched`

**Reason:** This comparison holds the task definition constant while changing the form of the required pre-decision judgment from brief holistic assessment to structured reference-aware decomposition.

**Secondary comparisons proposed:**
- H-base vs H-direct: effect of explicit task/class definitions without an assessment requirement;
- H-direct vs H-matched: effect of **eliciting an explicit pre-decision holistic assessment**, not a claim about unobservable internal computation;
- D-matched vs D-rule: effect of model aggregation vs deterministic aggregation.

---

## 2026-09-25 — Self-inconsistency is a separate outcome
**Status:** FROZEN

**Decision:** If valid D-matched intermediate fields imply one deterministic D-rule label but the model outputs another final label, this disagreement is recorded rather than silently corrected.

**Amended 2026-09-28:** The validity and denominator rules were subsequently reviewed and frozen in the dedicated D-rule entry below.

**Reason:** The inconsistency itself is scientifically informative.

---

## 2026-09-28 — D-rule invalid combinations and self-inconsistency denominator
**Status:** FROZEN

**Frozen policy:**
- the deterministic D-rule must define the complete set of valid intermediate-field combinations before any model output is inspected;
- any combination not covered by the valid truth table yields `D_rule = invalid`;
- `invalid` outputs are **not corrected, coerced, or mapped** to one of the four RefNLI labels;
- fields that are explicitly irrelevant in a given branch of the rule are ignored by that branch, and this must be documented in the frozen truth table;
- invalid outputs are reported as a separate outcome.

**Frozen reporting:**
- `invalid_rate = D_rule_invalid / all_D_matched_outputs`;
- self-inconsistency is evaluated only when D-rule is valid;
- `self_inconsistency_rate_valid = (D_matched_final_label != D_rule_label) / valid_D_rule_outputs`.

An invalid D-rule case is therefore **not automatically counted as self-inconsistent**, because no deterministic four-way label exists for comparison.

**Reason:** The rule must not silently repair or reinterpret combinations that were not preregistered.

---

# F. Prompt-development discipline
## 2026-09-28 — Primary source for the task definition: RefNLI Appendix A
**Status:** FROZEN

**Decision:** Use the RefNLI paper's **Appendix A (“RefNLI Annotation Guidelines”)** as the primary authoritative source because it reports the instructions given to the expert raters. README/paper prose outside Appendix A is secondary clarification only.

The source and transformation are frozen in three provenance artifacts:
- a verified RAW transcription including examples, stored outside the repository;
- the frozen model-facing instruction text without examples;
- a full diff documenting every transformation from RAW to model-facing instructions.

Their exact SHA-256 values are recorded in the dedicated 2026-09-28 J1-J2 freeze entry below.

**Reason:** Gold-label disagreement should not arise merely because the model received a materially different task definition from the human annotators.

---

## 2026-09-28 — Operational adaptations from the human annotation procedure
**Status:** FROZEN

### No skip option
The original annotation procedure allowed expert raters to skip excessively unclear candidate items. The released RefNLI benchmark, however, provides one of four gold labels for every retained item.

**Decision:** Model evaluation is a forced-choice four-way task (`entailment`, `contradiction`, `neutral`, `ambiguous`) with **no `skip` output**.

### No external web search
Human annotators could use external web search when needed.

**Decision:** Model inference uses **no external browsing, retrieval, or web search**. Models may use their internal background knowledge, subject to the official task instructions.

**Reason:** These adaptations keep evaluation compatible with the released four-way benchmark and avoid introducing model-specific retrieval as an uncontrolled confound. They must be disclosed as adaptations rather than described as an exact replication of the human annotation procedure.

---
## 2026-09-25 — Zero-shot primary prompts
**Status:** FROZEN

**Decision:** Primary prompts are zero-shot.

No examples from:
- RefNLI paper;
- README;
- dataset;
- test set

are included in the prompts.

**Reason:** Paper/README examples may overlap with the frozen test set.

---

## 2026-09-25 — Future few-shot condition, if any
**Status:** FROZEN RULE

If a few-shot experiment is later added:
- examples come only from development;
- the same examples are used in all prompt conditions;
- the few-shot experiment is secondary.

---

## 2026-09-25 — Prompt wording frozen before viewing model outputs
**Status:** FROZEN

**Decision:** H-base, H-direct, H-matched, D-matched, all output schemas, and the D-rule mapping are written and frozen before inspecting model outputs on development.

On development, later changes may address only:
- malformed JSON;
- invalid label strings;
- parser incompatibility;
- technically unusable output format.

Prompt edits must:
- not target accuracy;
- be applied symmetrically where applicable;
- be logged.

**Rejected alternative:** Iterative accuracy-driven prompt tuning on dev.

---


## 2026-09-28 - RefNLI annotation source and model instructions frozen
**Status:** FROZEN

**Decision:** Use the original RefNLI expert-rater instructions from Appendix A of the official paper as the canonical semantic source for the matched prompt conditions.

The source was archived as a verified RAW extraction outside the repository. The model-facing instructions were derived from that source before any C1 model output was inspected.

### Frozen artifacts

- RAW annotation guidelines SHA-256:  
  `3a08a9ffed7324f0734b30c290b58ae7a3018a0a95616d10cd08a6c195945185`

- Model instructions:  
  `protocol/refnli_model_instructions_v1.txt`  
  SHA-256:  
  `1751dedbcfc07f9178bd372323aec6cfeb66c95b25db70b8dfdf7a7e88c43205`

- Full RAW -> model-instructions diff SHA-256:  
  `dee556593fd6bc3e1720520903b2912d6fb142db5f72ec0ee752bacf88ede449`

- Transformation notes SHA-256:  
  `d9c84416234d15bb2dc0d1a5cb6d9111a7b4e5ef1c798e483d624ba8148c3f2a`

**Transformations frozen:**
- primary label definitions and additional rules derive from Appendix A;
- illustrative examples are excluded from model prompts to preserve the zero-shot design;
- `claim` is mapped to `hypothesis`;
- `evidence` is mapped to `premise`;
- source label `ambiguous reference` is mapped to output label `ambiguous`;
- skipping is disabled and one of the four labels is required;
- external web search, browsing, and tools are disabled;
- the personal-surname rule is retained without reinterpretation;
- the tension between the surname rule and the general Neutral/Ambiguous rule is documented but not resolved;
- one minimal deictic repair in Guideline 2 (`such cases` -> `the claim`) is retained because removal of its illustrative example otherwise left the phrase without an antecedent;
- the no-web instruction in Guideline 3 is appended after the original world-knowledge permission and its caution against excessive inference.

**Known limitation:** The human annotators saw illustrative examples corresponding to the Neutral/Ambiguous boundary, while the evaluated models do not. This asymmetry is identical across matched prompt conditions and therefore should not differentially favor H-matched or D-matched, but it may reduce absolute accuracy, especially on `neutral` and `ambiguous`.

**Reason:** The goal is to keep the task semantics as close as possible to the human annotation procedure while preserving the preregistered zero-shot comparison and avoiding prompt contamination from RefNLI examples.

**Rejected alternative:** Paraphrase the class definitions or include paper/dataset examples in the model prompts.

---

## 2026-09-28 - C1 prompt, decomposition, D-rule, and output protocol frozen
**Status:** FROZEN

**Decision:** Freeze the exact semantic/condition instructions for H-base, H-direct, H-matched, and D-matched; the complete D-rule; and the J7 output/parsing/assembly protocol before any C1 model output is inspected.

### Frozen condition artifacts

- H-base semantic prompt:
  `protocol/h_base_semantic_v1.txt`
  SHA-256:
  `9a82968b61a8969d831d91a69d4953e4e4a76d9f9183a6ea5f316ae3790a38ef`

- H-direct condition instruction:
  `protocol/h_direct_instruction_v1.txt`
  SHA-256:
  `709426fd7f3ed0be56077fd230e5b3ea36537bcfd9e7aa6b4e142fec07cbcb66`

- H-matched condition instruction:
  `protocol/h_matched_instruction_v1.txt`
  SHA-256:
  `378ee39d884e5c6bf3aab23f307af88f7c3ddc756cf972879fb39081190d575c`

- D-matched condition instruction:
  `protocol/d_matched_instruction_v1.txt`
  SHA-256:
  `6a84da82674ef6bd3c14381965214c93e92c482f3e4dc841cc19399171fda422`

### Condition-design decisions

- H-base is intentionally under-specified and does not receive the RefNLI class definitions or RefNLI-specific guidelines.
- The documentary title `RefNLI model annotation instructions` is not sent to models.
- Output-label order is fixed as:
  `ambiguous`, `neutral`, `contradiction`, `entailment`.
- H-direct uses `Now assign the final label.`
- H-matched elicits a brief overall assessment before the final label, limited by instruction to no more than two short sentences.
- H-direct and H-matched otherwise receive the same frozen RefNLI semantic instructions.
- D-matched uses the same before-decision / then-final-label frame as H-matched, but replaces the free overall assessment with structured reference-aware decomposition.
- The D-matched intermediate fields are an operational decomposition of the RefNLI judgment, not measurements independent of the final label.
- `reference_status` uses `determinate` / `indeterminate`; the final label name `ambiguous` is deliberately not reused as an intermediate value.

### Frozen D-rule artifacts

- Complete 24-row truth table:
  `protocol/d_rule_truth_table_v1.csv`
  SHA-256:
  `c98d69d7a542e9c77c5a5dcc34193ef1c612837d21a86723e7569694d8a72000`

- D-rule specification:
  `protocol/d_rule_spec_v1.txt`
  SHA-256:
  `b6e4bc84599a6045ff6699ef5780c80d701da336c3cfdcfe743de4d52dd285e5`

**Hash reconciliation note added 2026-09-28:** During the initial J6 materialization, SHA-256 `8cf0e5a071a568f94fe7e534e5374bed6ea0820c9965618de6694c1134080a9c` was observed for a CRLF serialization of `d_rule_truth_table_v1.csv`. Git newline normalization produced the LF serialization whose SHA-256 is `c98d69d7a542e9c77c5a5dcc34193ef1c612837d21a86723e7569694d8a72000`, which is the frozen hash recorded above.

A 2026-09-28 forensic check established that:
- the `d_rule_truth_table_v1.csv` Git object already had SHA-256 `c98d69d7a542e9c77c5a5dcc34193ef1c612837d21a86723e7569694d8a72000` at J6 commit `7da45e4`;
- the same SHA is present at current HEAD and in the working tree;
- converting only LF line endings to CRLF reproduces exactly SHA-256 `8cf0e5a071a568f94fe7e534e5374bed6ea0820c9965618de6694c1134080a9c`;
- `git diff 7da45e4..HEAD -- protocol/d_rule_truth_table_v1.csv` shows no content change.

Therefore the two historical hashes differ only because of newline serialization. The 24 truth-table rows, their values, and the frozen D-rule logic have not changed since J6. The authoritative frozen artifact is the LF/Git representation with SHA-256 `c98d69d7a542e9c77c5a5dcc34193ef1c612837d21a86723e7569694d8a72000`.

**Truth-table accounting:** 24 allowed-enum combinations = 17 valid D-rule combinations + 7 `D_rule = invalid` combinations.

**Branch policy:**
- evaluate `reference_status` first;
- a missing, duplicated, wrong-type, or out-of-vocabulary intermediate field is a J7 schema/parsing failure and the D-rule is not evaluated;
- once all intermediate fields are parseable and enum-valid, apply only the active branch;
- the inactive field is ignored by the D-rule but its compliance is reported separately;
- inactive-field misuse never repairs, alters, invalidates, or discards a D-rule result.

**Guideline 5 caveat:** The D-rule implements the general label definitions and Guideline 6 but does not separately encode the personal-surname rule in Guideline 5. Final-label / D-rule disagreement on surname cases may therefore partly reflect the already documented Guideline 5/6 tension rather than model self-inconsistency alone.

### Frozen J7 artifacts

- Canonical input block:
  `protocol/input_block_v1.txt`
  SHA-256:
  `f1b905d0a88deb42b1dc11340830a4f33e1cfa022e5de7b22db17c62601b5007`

- Promptable J2 body with documentary title removed:
  `protocol/refnli_model_instructions_prompt_body_v1.txt`
  SHA-256:
  `b5a215892cbd34bf14b1c65142632166919eddba3d65cd7d0218ee50a81c5a46`

- Direct output schema:
  `protocol/output_schema_direct_v1.txt`
  SHA-256:
  `c0425faa407e848dd07205a5f5f6bb994439283a942647c11660616f665cd061`

- H-matched output schema:
  `protocol/output_schema_h_matched_v1.txt`
  SHA-256:
  `f42ead1e1e0c045f7551b28d8fa3079bbe497e7b3e9d0a567c08d552af05636a`

- D-matched output schema:
  `protocol/output_schema_d_matched_v1.txt`
  SHA-256:
  `32730b5b63332fbc0726add678637a7fc823574f1ce5f28b64f29d923addb99f`

- Full J7 parsing/assembly specification:
  `protocol/j7_output_parsing_assembly_spec_v1.txt`
  SHA-256:
  `b740e6dbf0ab4ea1f9a826b6ede474e47d558712d1440effd327aaf8ef9d4e01`

### Frozen J7 parsing distinctions

J7 records separately:
- `prediction_valid`;
- `schema_compliant`;
- instruction/compliance outcomes;
- `h_manipulation_applied`;
- `d_rule_evaluable`;
- `d_manipulation_applied`;
- inactive-field compliance.

A valid final label is not silently discarded merely because another part of the output violates the schema or instruction.

The allowed normalization is limited to stripping one whole-output Markdown code fence when the entire stripped response is exactly one fenced block. This is recorded via `fence_stripped = true`. No other extraction, aliasing, lowercasing, or silent repair is allowed.

Duplicate keys and original key order are preserved during parsing. A duplicated `label` makes the final prediction invalid. A duplicated D-matched intermediate field makes the D-rule non-evaluable without automatically invalidating a unique valid final label.

For manipulation-applied flags, the required assessment/intermediate fields must occur before the final `label`; post-label reasoning does not count as successful application of the assigned manipulation.

The H-matched two-sentence instruction is evaluated using the deterministic sentence-count heuristic frozen in the J7 specification. More than two sentences is a compliance violation, not an invalid prediction.

### Frozen prompt assembly

The canonical Premise/Hypothesis block is identical byte-for-byte across conditions.

H-base is assembled from:
1. `h_base_semantic_v1.txt`, which already contains the canonical input block;
2. the direct JSON-output instruction.

It must not receive a second copy of the Premise/Hypothesis block.

H-direct, H-matched, and D-matched are assembled from:
1. the frozen J2 prompt body without the documentary title;
2. the condition-specific instruction;
3. the canonical Premise/Hypothesis block;
4. the corresponding JSON-output instruction.

Components are joined according to the exact newline rule in the frozen J7 specification.

Placeholder substitution uses literal `.replace()`, not `.format()`, with fail-closed checks before and after substitution as specified in J7.

### Explicitly deferred

**Amended 2026-09-28:** J8 was subsequently reviewed and frozen in the dedicated execution/backend entry below.

J9 remains open for:
- treatment of `prediction_valid = false` in metrics;
- the primary by-assignment analysis;
- the per-protocol sensitivity analysis using manipulation-applied flags;
- the exact primary endpoint formula.

**Reason:** These decisions freeze the treatment manipulation and the technical interpretation of model output before observing C1 model behavior, while keeping decoding and statistical scoring decisions explicitly separate.

---

## 2026-09-28 - C1 execution and backend policy frozen
**Status:** FROZEN

**Decision:** Freeze the common C1 chat-template, generation, runtime, reproducibility, and quantization policy before any C1 model output is inspected.

### Frozen artifacts

- Human-readable execution/backend specification:
  `protocol/j8_execution_backend_spec_v1.txt`
  SHA-256:
  `2f7b12f6dec89bff7e87f534e9b8ccb13598c6f2ea28a7691a71d22d8ef2dc27`

- Machine-readable common backend policy:
  `protocol/j8_common_backend_policy_v1.json`
  SHA-256:
  `e639f76e60c3cb67b846c4c93db37664b95955d7a1237d1de7a8fb62c5e0b146`

### Chat/template policy

- Each condition is supplied as exactly one `user` message.
- No experiment-authored `system` message is supplied.
- The native model/tokenizer chat template is retained.
- `add_generation_prompt=True`.
- No tools are supplied.
- Native default system text inserted by a model's template is retained and treated as a backend/model property rather than part of the experimental manipulation.
- For every row and condition, record the SHA-256 of the exact final rendered prompt.
- For the fixed audit sample of the 20 development rows with the lowest `row_id`, also retain the complete rendered prompt text subject to the existing test-isolation policy.

### Tokenization policy

- Canonical rendering uses `apply_chat_template(..., tokenize=False, add_generation_prompt=True)`.
- The rendered string is then tokenized with `add_special_tokens=False`.
- Double insertion of BOS/start/special tokens is forbidden.
- Direct `apply_chat_template(..., tokenize=True)` is allowed only if token-for-token equivalence with the canonical procedure has been verified.

### Generation policy

Construct a new effective `GenerationConfig` rather than inheriting repository generation defaults.

Freeze:
- `do_sample=False`;
- `num_beams=1`;
- `num_return_sequences=1`;
- `max_new_tokens=256`;
- `repetition_penalty=1.0`;
- `use_cache=True`;
- no positive `min_new_tokens`;
- do not pass `temperature`, `top_p`, or `top_k`.

Copy native termination token IDs exactly.

Resolve `pad_token_id` in the frozen order:
1. native generation-config pad token;
2. tokenizer pad token;
3. first native EOS token.

No automatic rerun is performed after truncation.

### Finish reason

For every row record generated-token count, `hit_max_new_tokens`, and finish reason.

Evaluate finish reason in this order:
1. `eos` if the final generated token is a native EOS token;
2. otherwise `max_new_tokens` if 256 new tokens were generated;
3. otherwise `other`.

Therefore an EOS generated as token 256 is classified as `eos`.

### Runtime/reproducibility policy

- batch size exactly 1;
- `model.eval()`;
- `torch.inference_mode()`;
- no padding-based batching;
- each row is an independent generation with no shared conversation, KV cache, generated text, or hidden state;
- rows processed in ascending `row_id` order within each condition;
- fixed seed `20260928`, recorded but not treated as proof of determinism;
- do not enable `torch.use_deterministic_algorithms(True)`;
- `torch.backends.cuda.matmul.allow_tf32=False`;
- `torch.backends.cudnn.allow_tf32=False`.

The attention implementation must be explicit per selected model and frozen under J11. SDPA is used only when supported and semantically appropriate; otherwise the alternative implementation must be explicitly frozen before model output.

### Quantization/backend policy

The common primary backend is bitsandbytes 4-bit:

- `load_in_4bit=True`;
- `bnb_4bit_quant_type="nf4"`;
- `bnb_4bit_use_double_quant=True`;
- `bnb_4bit_compute_dtype=torch.bfloat16`;
- `bnb_4bit_quant_storage=torch.uint8`;
- non-quantized-module requested dtype `torch.bfloat16`;
- `device_map={"": 0}`;
- no CPU offload;
- no silent precision, quantization, placement, or attention-backend fallback.

If a selected model cannot load or run under its frozen configuration, exclusion or any model-specific exception must be decided and frozen before that model produces C1 output.

### Logging

For every model retain:
- complete native generation configuration;
- complete effective generation configuration;
- complete quantization configuration;
- requested and effective dtypes, including embeddings and `lm_head`;
- effective device placement;
- exact model/tokenizer revision;
- tokenizer class;
- chat-template SHA-256;
- attention implementation;
- any fixed dynamic template values;
- relevant PyTorch, CUDA, Transformers, Accelerate, bitsandbytes, GPU, and driver versions.

### Empirical determinism preflight

This preflight is performed **only after J1-J12 are fully frozen**.

For each selected model:
- use exactly the 20 development rows with the lowest `row_id`;
- evaluate all four prompted conditions;
- run the full 20 x 4 set twice;
- compare raw generated outputs character-for-character;
- report identical pairs out of 80 and the percentage identical.

If identity is below 100%, record the instability. Do not automatically modify the backend and do not use repeated test runs to select outputs.

The one-shot test policy remains unchanged.

### Prompt-render stability

Before the one-shot test run, re-render the same fixed 20-row development audit sample and verify its prompt hashes against the development hashes.

Any mismatch must be resolved before test generation begins.

### Model-specific J11 requirements

Before any C1 output, J11 must freeze for every selected model:
- exact Hugging Face model/tokenizer ID and revision;
- confirmed access;
- tokenizer class;
- native chat-template hash;
- exact attention implementation;
- any fixed dynamic template values such as a date string.

### Interpretation limitation

Primary C1 results under this backend concern 4-bit NF4-quantized models with BF16 computation. Generalization to full-precision inference is not assumed.

**Reason:** Explicitly freezing the complete execution path prevents repository defaults, chat-template behavior, precision, padding, attention kernels, or generation settings from becoming uncontrolled differences between conditions or runs.

---

## 2026-09-28 - C1 primary endpoint and analysis populations frozen
**Status:** FROZEN

**Decision:** Freeze the primary H-matched versus D-matched estimand, analysis populations, validity sensitivities, class-balanced secondary endpoint, and exact transition decomposition before any C1 model output is inspected.

### Frozen artifacts

- Human-readable endpoint specification:
  `protocol/j9_primary_endpoint_spec_v1.txt`
  SHA-256:
  `a3b97d2f0e6ed84c1fb1014170f65820c0cece3ec76909a00cb19b403beb93d8`

- Machine-readable endpoint policy:
  `protocol/j9_endpoint_policy_v1.json`
  SHA-256:
  `a396dda4487c5b9c058545024c42c0afbb1aa00a3768a8b40e187e6a21eba983`

### Primary estimand

The primary comparison is D-matched versus H-matched, estimated separately for each frozen evaluated model.

The primary population is the **paired-valid population**: rows for which both H-matched and D-matched have `prediction_valid = true`.

For row `i`:

`d_i = I(D_i == gold_i) - I(H_i == gold_i)`

and:

`Delta_valid = mean(d_i)`

Equivalently:

`Delta_valid = (corrective switches - harmful switches) / N_valid_pair`

Positive values indicate higher exact four-way human-gold agreement under D-matched; negative values indicate lower agreement.

### Mandatory validity reporting

Always report:
- H-matched prediction-valid rate;
- D-matched prediction-valid rate;
- paired-valid coverage.

The primary paired-valid endpoint does not silently impute labels to invalid outputs.

### Key secondary endpoint

Freeze `Delta_MacroRecall` as the key class-balanced secondary endpoint:

`MacroRecall_D - MacroRecall_H`

using the unweighted mean of recall for:
- ambiguous;
- neutral;
- contradiction;
- entailment.

It is computed on the same paired-valid population.

If any gold class has zero support in that analysis population, `Delta_MacroRecall` is undefined rather than assigning an artificial zero recall.

If `Delta_valid` and `Delta_MacroRecall` point in different directions, the result must be described as differing between item-weighted and class-balanced performance rather than as an unqualified improvement or deterioration.

A pattern is attributed specifically to Neutral only when the prespecified transition analysis supports that attribution.

`Delta_valid` is explicitly recognized as dependent on the gold-label composition of RefNLI.

### Sensitivity 1: invalid predictions counted as incorrect

Define on all 861 assigned test rows:

- H correctness = 1 only when H-matched is valid and equals gold, otherwise 0;
- D correctness = 1 only when D-matched is valid and equals gold, otherwise 0.

Then:

`Delta_all = mean(D_correct - H_correct)`

Always report `Delta_all`.

If paired-valid coverage is below 95%, `Delta_all` receives the same reporting prominence as `Delta_valid`.

A direction is described as **robust to invalid-output handling** only if `Delta_valid` and `Delta_all` have the same strict sign.

If either is exactly zero or their signs disagree, that directional robustness criterion is not met.

This rule is descriptive and does not replace J10 inference.

### Sensitivity 2: per-protocol

The per-protocol population requires:
- valid H-matched prediction;
- valid D-matched prediction;
- `h_manipulation_applied = true`;
- `d_manipulation_applied = true`.

Calculate the same exact-agreement contrast on this restricted population:

`Delta_PP = mean(C_D - C_H)`

This is a sensitivity analysis, not the primary estimand.

### Transition mechanism

Use the paired-valid population and `N_valid_pair` as the denominator for mechanism rates.

Report the full 4x4 H-matched -> D-matched transition matrix.

Partition every changed prediction into exactly one of three transition groups:
1. into Neutral;
2. out of Neutral;
3. different non-Neutral -> non-Neutral.

Within each group classify the change as:
- corrective: D is correct and H is wrong, contribution `+1`;
- harmful: H is correct and D is wrong, contribution `-1`;
- accuracy-neutral: both are wrong, contribution `0`.

For transitions into Neutral, also report descriptive `over_neutralization = into_neutral AND gold != neutral`.

`over_neutralization` includes both harmful and accuracy-neutral changes and therefore is not itself the negative contribution to `Delta_valid`.

### Exact decomposition identity

The transition analysis must reconstruct the primary endpoint exactly:

`Delta_valid = (all corrective changed predictions - all harmful changed predictions) / N_valid_pair`

with the corrective/harmful terms partitioned across the three frozen transition groups.

The identity is verified programmatically.

Any disagreement between the direct endpoint and reconstructed endpoint is treated as an analysis bug and stops interpretation.

### Cross-model reporting

No inferential pooling across models is performed.

A descriptive statement of **directional consistency across all evaluated models** is permitted only when every frozen evaluated model has the same strict sign of `Delta_valid`.

This must not be described as generalization to LLMs or to unseen model families.

### Explicitly deferred to J10

J10 remains responsible for:
- the component-cluster bootstrap algorithm;
- confidence-interval construction;
- the criterion for treating an effect as distinguishable from zero;
- the multiple-comparison policy for model-level inferential statements.

Until J10 is frozen, J9 signs and point estimates are descriptive only.

**Reason:** Exact paired gold agreement directly answers whether structured decomposition moves decisions closer to or farther from the human gold label, while the macro-recall and exact transition decomposition expose class-imbalance and mechanism effects without replacing the primary estimand.

---

## 2026-09-28 - C1 cluster-bootstrap inference policy frozen
**Status:** FROZEN

**Decision:** Freeze the component-cluster bootstrap, confidence-interval construction, finite-replicate rules, primary inferential terminology, and multiplicity policy before any C1 model output is inspected.

### Frozen artifacts

- Human-readable inference specification:
  `protocol/j10_cluster_bootstrap_spec_v1.txt`
  SHA-256:
  `397cb9aa85b2ce30eb32d1717eb65b984ebdf804b58b36928b41030e9b3c073d`

- Machine-readable inference policy:
  `protocol/j10_inference_policy_v1.json`
  SHA-256:
  `3dc5dfc733b4218a10604fff9aef0cfefdb22353aa29de2c9f567c2e4e16a022`

- Shared frozen bootstrap resampling matrix:
  `protocol/j10_bootstrap_component_indices_v1.npy`
  SHA-256:
  `ed81d1d4b2a55055ac7d44c978a241deb9f1f38cbc846fba745c31b293bd6918`

Matrix properties:
- shape `(50000, 114)`;
- dtype `uint16`;
- component-position range `0..113`.

### Bootstrap unit

The bootstrap unit is the frozen RefNLI test connected component.

The test has:
- 861 rows;
- exactly 114 connected components.

Individual rows are never resampled independently.

The canonical component ordering is constructed by:
1. sorting frozen test rows by ascending `row_id`;
2. scanning once;
3. appending each `component_id` at its first occurrence.

The resulting list must contain exactly 114 unique components.

### Shared resampling matrix

Use exactly 50,000 bootstrap replicates.

The saved `50000 x 114` matrix was generated once using:
- NumPy `PCG64`;
- seed `20260928`.

The same frozen matrix is reused for:
- every evaluated model;
- `Delta_valid`;
- `Delta_all`;
- `Delta_PP`;
- `Delta_MacroRecall`.

Do not reseed or generate model-specific/estimand-specific bootstrap samples.

Within a replicate, every row of a sampled component enters with the component's bootstrap multiplicity.

H-matched and D-matched values for the same row always enter together, preserving the paired design.

The bootstrap is not stratified.

### Point estimates

Reported point estimates always come from the original frozen test sample.

The bootstrap mean or median is never substituted for the original-sample estimate.

Bootstrap replicates are used only for uncertainty estimation.

### Percentile intervals

Use nonparametric percentile component-cluster bootstrap intervals.

Quantiles use NumPy:

`method="linear"`

The nominal 95% interval uses:
- lower quantile `0.025`;
- upper quantile `0.975`.

Do not use:
- row-level bootstrap;
- normal-approximation intervals;
- BCa intervals.

### Undefined bootstrap replicates

No undefined replicate is imputed.

- `Delta_valid` is undefined if a replicate has zero paired-valid rows.
- `Delta_PP` is undefined if a replicate has zero per-protocol rows.
- `Delta_MacroRecall` is undefined if any of the four gold classes has zero support in the relevant bootstrap population.

For every estimand report:

`finite_bootstrap_fraction = finite replicates / 50000`

A confidence interval is produced only when:

`finite_bootstrap_fraction >= 0.95`

If primary `Delta_valid` falls below this threshold:
- report its original-test point estimate;
- report the finite fraction;
- do not make an inferential interpretation for that model.

If `Delta_MacroRecall` falls below the threshold:
- report its original-test point estimate when defined;
- report the four original-test class recalls;
- report its finite fraction;
- report its CI as undefined;
- retain descriptive interpretation only.

### Primary nominal inference

For each primary model report an unadjusted 95% cluster-bootstrap CI for `Delta_valid`.

The phrase **model-specific nominal evidence** is used only when that 95% interval lies strictly on one side of zero.

An interval that contains or touches zero does not satisfy this criterion.

### Primary multiplicity family

Let `M` be the number of primary evaluated models frozen in J11.

`M` defines the multiplicity family before C1 output.

`M` must not be reduced post hoc because:
- a model fails;
- an interval is undefined;
- a model has an inconvenient result;
- an unexpected output occurs.

Any change to the primary model family must occur before C1 output and be frozen in J11.

### Bonferroni simultaneous intervals

Control familywise error across the `M` primary model-specific `Delta_valid` endpoints at:

`alpha = 0.05`

using Bonferroni simultaneous percentile intervals.

For each model:

`confidence level = 1 - 0.05/M`

with percentile bounds:

`lower = 0.05/(2*M)`

`upper = 1 - 0.05/(2*M)`

The same frozen bootstrap matrix is used.

### Confirmatory terminology

For a model:

**model-specific nominal evidence**
means its unadjusted 95% `Delta_valid` CI excludes zero.

**familywise-confirmed primary effect**
means its Bonferroni simultaneous `Delta_valid` CI excludes zero.

The phrase **inferentially established** is reserved for a primary model-specific effect satisfying the familywise-confirmed criterion.

If the simultaneous interval contains or touches zero, that model's primary effect is not called inferentially established.

### Secondary and sensitivity uncertainty

Use unadjusted 95% component-cluster percentile bootstrap CIs for:
- `Delta_all`;
- `Delta_PP`;
- `Delta_MacroRecall`;

subject to their frozen finite-replicate rules.

These remain secondary/sensitivity results.

The Bonferroni primary-model adjustment is not applied to them and they are not promoted to confirmatory primary conclusions.

### Transition mechanism

The J9 transition decomposition remains a prespecified descriptive mechanism analysis.

No separate confirmatory hypothesis-testing family is created for individual transition cells or mechanism categories.

The exact decomposition identity with `Delta_valid` must still be verified programmatically.

### Mixed-effects model

**REJECTED / SUPERSEDED.**

The previously discussed mixed-effects logistic regression with random intercept by component is not retained as an optional C1 robustness analysis.

The component-cluster bootstrap is the sole frozen inferential procedure.

This prevents an unspecified post-result robustness analysis from becoming an analytical degree of freedom.

### Relationship to J11

J11 must freeze the primary model family and therefore the value of `M`.

Once J11 is frozen, `M` determines the Bonferroni simultaneous confidence level and cannot be changed in response to C1 results.

### Interpretation boundary

A nonzero point estimate alone is descriptive.

An unadjusted 95% CI excluding zero provides model-specific nominal evidence.

Only a Bonferroni simultaneous primary CI excluding zero satisfies the frozen criterion for an inferentially established primary effect.

There is no inferential pooling across models.

**Reason:** Resampling the 114 connected components preserves the dependence structure created by repeated/reference-linked rows, while a single shared resampling matrix and frozen simultaneous-CI policy remove model-order, RNG, and post-result multiplicity degrees of freedom.

---

## 2026-09-28 - C1 primary model family and model-specific backends frozen
**Status:** FROZEN

**Decision:** Freeze the four-model primary family, exact Hugging Face revisions, tokenizer/chat-template identities, model-specific attention implementations, relevant runtime versions, and J8-compatible EOS/pad resolution before any C1 model output is inspected.

### Frozen artifacts

- Human-readable specification:
  `protocol/j11_primary_model_set_backend_spec_v2.txt`
  SHA-256:
  `21419166f26461bc1a5761c288b6588745b4d4debff13ca8686386c81694d4c4`

- Machine-readable policy:
  `protocol/j11_primary_model_set_backend_policy_v2.json`
  SHA-256:
  `26e45a6a1746aca0f4d21aa0040d83f9f687d1b7778d29a5bf68f315b18f02fe`

The earlier J11 v1 files were intermediate pre-freeze artifacts and are superseded by v2.

### Primary model family

Freeze exactly four primary evaluated models:

1. `Qwen/Qwen2.5-7B-Instruct`
2. `meta-llama/Llama-3.1-8B-Instruct`
3. `google/gemma-2-9b-it`
4. `mistralai/Mistral-7B-Instruct-v0.3`

Primary family size:

`M = 4`

All four models have separate model-specific primary `Delta_valid` endpoints.

There is no inferential pooling across models.

Qwen being the first development model is an execution-order choice only and does not give it different inferential status.

### Frozen runtime

Backend-preflight runtime:

- Python `3.14.4`
- PyTorch `2.14.0+cu130`
- Transformers `5.17.0`
- tokenizers `0.23.2`
- Accelerate `1.15.0`
- bitsandbytes `0.50.2`
- CUDA runtime `13.0`
- GPU: `NVIDIA GeForce RTX 5070 Laptop GPU`
- BF16 support verified

### Common backend

All four models follow the J8 common backend:

- `trust_remote_code=False`
- bitsandbytes 4-bit NF4
- double quantization enabled
- BF16 4-bit compute dtype
- uint8 quantization storage
- BF16 model load dtype
- `device_map={"": 0}`
- no CPU offload
- `model.eval()`
- one GPU model job at a time

No C1 model output was generated during J11 backend preflight.

### Qwen2.5-7B-Instruct

Repository:

`Qwen/Qwen2.5-7B-Instruct`

Revision:

`a09a35458c702b33eeacc393d103063234e8bc28`

Tokenizer class:

`Qwen2Tokenizer`

Chat-template SHA-256:

`cd8e9439f0570856fd70470bf8889ebd8b5d1107207f67a5efb46e342330527f`

Attention implementation:

`sdpa`

Backend preflight:

`PASS`

Effective attention implementation:

`sdpa`

4-bit load verified; all parameters observed on `cuda:0`.

### Llama-3.1-8B-Instruct

Repository:

`meta-llama/Llama-3.1-8B-Instruct`

Revision:

`0e9e39f249a16976918f6564b8830bc894c89659`

Gated access was approved and verified before freeze.

Tokenizer class:

`TokenizersBackend`

Chat-template SHA-256:

`e10ca381b1ccc5cf9db52e371f3b6651576caee0a630b452e2816b2d404d4b65`

Attention implementation:

`sdpa`

Backend preflight:

`PASS`

Effective attention implementation:

`sdpa`

The pinned native chat template contains `date_string` logic.

When no `date_string` argument is passed, the native template deterministically renders:

`Today Date: 26 Jul 2024`

with:

`Cutting Knowledge Date: December 2023`

Frozen policy:

**do not pass or override `date_string`.**

This preserves the pinned native chat-template behavior rather than injecting the runtime calendar date.

### Gemma-2-9B-it

Repository:

`google/gemma-2-9b-it`

Revision:

`11c9b309abf73637e4b6f9a3fa1e92e615547819`

Gated access was approved and verified before freeze.

Tokenizer class:

`GemmaTokenizer`

Chat-template SHA-256:

`ecd6ae513fe103f0eb62e8ab5bfa8d0fe45c1074fa398b089c93a7e70c15cfd6`

Attention implementation:

`eager`

Backend preflight:

`PASS`

Effective attention implementation:

`eager`

Reason:

In the pinned Transformers `5.17.0` runtime, Gemma2 passes architecture-specific `softcap` and `sliding_window` information to its selected attention interface.

The resolved generic SDPA implementation accepts those values through `**kwargs` but does not apply them.

The eager path:
- explicitly applies Gemma2 attention-logit softcapping;
- receives attention masks constructed with `create_sliding_window_causal_mask` for sliding-attention layers and `create_causal_mask` for full-attention layers.

Therefore `eager` is frozen for Gemma2 to preserve the architecture-specific behavior observed in the pinned runtime.

### Mistral-7B-Instruct-v0.3

Repository:

`mistralai/Mistral-7B-Instruct-v0.3`

Revision:

`c170c708c41dac9275d15a8fff4eca08d52bab71`

Tokenizer class:

`TokenizersBackend`

Chat-template SHA-256:

`e16746b40344d6c5b5265988e0328a0bf7277be86f1c335156eae07e29c82826`

Attention implementation:

`sdpa`

Backend preflight:

`PASS`

Effective attention implementation:

`sdpa`

4-bit load verified; all parameters observed on `cuda:0`.

### Native EOS and effective pad policy

The experiment GenerationConfig remains constructed fresh according to J8.

Native sampling defaults such as repository `do_sample`, `temperature`, `top_p`, and `top_k` are logged for provenance but are **not inherited**.

Native EOS is copied exactly, including list-valued EOS.

Frozen stop/pad resolution:

**Qwen**
- native EOS: `[151645, 151643]`
- effective pad: `151643`
- pad source: native generation config

**Llama**
- native EOS: `[128001, 128008, 128009]`
- effective pad: `128001`
- pad source: first native EOS

**Gemma**
- native EOS: `1`
- effective pad: `0`
- pad source: native generation config

**Mistral**
- native EOS: `2`
- effective pad: `2`
- pad source: first native EOS

List-valued EOS definitions must not be collapsed to scalar values.

The J8 EOS-first finish-reason rule remains unchanged.

### J10 multiplicity consequence

Because J11 freezes:

`M = 4`

the Bonferroni simultaneous primary confidence level defined in J10 becomes:

`1 - 0.05/4 = 0.9875`

or:

`98.75%`

with percentile bounds:

- lower `0.00625`
- upper `0.99375`

The nominal unadjusted interval remains 95%.

The primary family size must not be reduced post hoc because a model fails, an interval is undefined, or an observed result is inconvenient.

### Change control

Before any C1 model output, replacing or removing a model requires an explicit documented protocol amendment and new hashes.

After any C1 model output, the primary multiplicity family remains frozen at `M=4`.

### Interpretation boundary

The four frozen models provide four prespecified model-specific evaluations of the framing intervention.

They do not establish generalization to all LLMs or unseen model families.

Directional consistency across all four models remains descriptive under J9.

Familywise-confirmed model-specific inference follows J10.

**Reason:** Freezing exact model identities, revisions, chat templates, backend implementations, runtime dependencies, and stop-token behavior prevents model-specific execution choices from becoming post-result analytical degrees of freedom.

---

## 2026-09-28 - C1 prompt and protocol cryptographic manifest frozen
**Status:** FROZEN

**Decision:** Freeze the exact assembled user-message templates and the complete cryptographic manifest of the C1 prompt/protocol state before any C1 model output is inspected.

### Parent checkpoint

J12 was materialized from the clean tracked C1 protocol state at Git checkpoint:

`fe8b3aa`

The J6 CRLF/LF hash reconciliation and binary `.gitattributes` protections were committed before this checkpoint.

### Frozen exact assembled user-message templates

These files contain the exact user-message content **before row substitution and before application of each model's native chat template**.

**H-base**

`protocol/j12_assembled_h_base_template_v1.txt`

SHA-256:

`7c59116a8422879eec805d8f6bf523f13d9a382b44f748fd37027c1c7a2ee3a6`

Bytes:

`451`

**H-direct**

`protocol/j12_assembled_h_direct_template_v1.txt`

SHA-256:

`15244849e2062e091957f3d43bada2cde5d33e7c16ef5841a8afef3d4b7f47a2`

Bytes:

`2763`

**H-matched**

`protocol/j12_assembled_h_matched_template_v1.txt`

SHA-256:

`524de3078d7033f04b91b6e79f6aaeda30349b67e8577f0bd3da6f31257475ab`

Bytes:

`2940`

**D-matched**

`protocol/j12_assembled_d_matched_template_v1.txt`

SHA-256:

`345abc4636b3febd439f2c86fdc08d2f114a7600bf4511b1828aacb0ad591fc4`

Bytes:

`3800`

D-rule has no independent model prompt. It remains the deterministic derivation from D-matched intermediate fields frozen in J6.

### Frozen J12 manifest artifacts

Machine-readable cryptographic manifest:

`protocol/j12_prompt_protocol_manifest_v1.json`

SHA-256:

`d401af7d27ee249156f97722f46dbf619e474b914c14d9ca6d3a727c0bb92a0c`

Bytes:

`10071`

Human-readable manifest specification:

`protocol/j12_prompt_protocol_manifest_spec_v1.txt`

SHA-256:

`8573c816d905729a1987d6206b6c914c0df1065e067a9a1c254e6f52b186d2ee`

Bytes:

`7938`

### Prompt derivation integrity

Before J12 freeze, the following were verified fail-closed:

1. `refnli_model_instructions_prompt_body_v1.txt` is byte-for-byte the frozen RefNLI model instructions after removing only:
   - the title line `RefNLI model annotation instructions`;
   - the single blank line immediately following that title.

2. The `Premise/Hypothesis` block embedded at the end of H-base is byte-for-byte identical to:
   `protocol/input_block_v1.txt`.

3. Each of the four assembled templates contains exactly:
   - one `{premise}` placeholder;
   - one `{hypothesis}` placeholder.

### Assembly and substitution boundary

J7 assembly remains authoritative:

- exactly one blank line between frozen prompt components;
- literal `str.replace` substitution;
- Python `.format` is forbidden;
- fail if raw input contains literal placeholder tokens;
- fail if a placeholder remains after substitution.

The assembled J12 templates are the exact pre-substitution user-message templates.

### Chat-template rendering boundary

For execution:

- there is one user message;
- there is no experiment-authored system message;
- each model's pinned native chat template is retained;
- `add_generation_prompt=True`;
- the rendered prompt string is tokenized with `add_special_tokens=False`.

J12 freezes the pre-chat-template user content.

J11 freezes each model's native chat-template identity.

J8 requires the final exact rendered prompt string to be SHA-256 hashed for every row x condition.

### Line-ending and binary integrity

`.gitattributes` is included in the J12 manifest.

Frozen protocol text formats use repository-controlled LF line endings.

Relevant binary artifacts are explicitly protected from Git text conversion, including:

- `*.npy`
- `*.npz`
- `*.pt`
- `*.safetensors`

The authoritative J6 truth-table hash remains:

`c98d69d7a542e9c77c5a5dcc34193ef1c612837d21a86723e7569694d8a72000`

The historical:

`8cf0e5a071a568f94fe7e534e5374bed6ea0820c9965618de6694c1134080a9c`

was demonstrated before J12 to be the same truth-table text serialized with CRLF line endings only.

### Model-specific rendering constraints preserved

The J12 manifest preserves the J11 model identities and native chat-template hashes.

In particular:

- Llama receives **no `date_string` override**; its pinned native template default remains `26 Jul 2024`.
- Gemma-2 remains frozen with `attn_implementation="eager"`.

### Test isolation

J12 did not open:
- test content;
- test gold labels;
- locked test files.

The only RefNLI row-level data file hashed inside the coding-agent-accessible project is the safe label-free development input file:

`data/refnli_c1/refnli_dev_inputs.jsonl`

The locked dataset, split, manifest, annotation source, and transformation-source artifacts are represented in J12 only through their previously frozen SHA-256 references.

### Superseded/excluded material

J11 v1 files remain intermediate pre-freeze artifacts and are not part of the frozen J12 protocol.

Backup files are not part of the frozen protocol.

`DECISIONS.md` itself is not hashed inside J12 because registration of J12 necessarily changes `DECISIONS.md`.

### Freeze consequence

With J12 frozen, methodological decisions J1 through J12 are resolved before C1 model output.

The next protocol step is J13:

run Qwen2.5-7B-Instruct on the **label-free development inputs only** for format/parsing validation, under the already-frozen prompts, parser, runtime, model revision, backend, and logging rules.

This does not authorize access to test content or gold labels.

**Reason:** J12 provides a cryptographic boundary between protocol design and model-output inspection. Any later change to a hashed prompt/protocol artifact is detectable and requires an explicit documented amendment rather than silent modification.

---

## 2026-09-29 - J13 pre-execution semantics addendum frozen
**Status:** FROZEN BEFORE ANY C1 MODEL OUTPUT

**Decision:** Freeze the remaining token-to-text, execution-guardrail, dry-run, resume, and post-development amendment semantics required before implementation or execution of the C1 runner.

This addendum was reviewed before commit and received explicit PASS after the final pre-freeze corrections.

### Parent checkpoint

The addendum was materialized from the pre-output checkpoint:

`911cd1c`

No C1 model output had been generated when these decisions were frozen.

### Frozen artifacts

Authoritative human-readable policy:

`protocol/j13_preexecution_policy_v1.txt`

SHA-256:

`20e70e046cfc5337af2d0d1a1862f250d7ca85885169f24fbdb1b6efd0803e4a`

Bytes:

`12804`

Machine-readable subset:

`protocol/j13_preexecution_policy_v1.json`

SHA-256:

`9eb1a57e59866d05e6d4ca5ff5f4dbe516a4d80dd20738fde8d0c1b9aeccdc8f`

Bytes:

`3264`

### Authority rule

The TXT artifact is authoritative.

The JSON artifact is a machine-readable subset of the TXT.

If they ever diverge, execution stops until they are reconciled.

Absence of a TXT rule from the JSON does not cancel or weaken that TXT rule.

### Generated-token and decoding boundary

For each generation:

- only `full_sequence[input_length:]` is treated as generated output;
- the complete generated token-ID sequence is saved;
- if and only if the final generated token is a frozen native EOS token, exactly that one final token is removed before text decoding;
- no other generated token is removed;
- non-terminal special tokens remain present.

Decoding is frozen as:

`skip_special_tokens=False`

and:

`clean_up_tokenization_spaces=False`

The resulting string is the `raw_generated_text` from which J7 begins.

### Finish reason

The only allowed values remain those already frozen in J8:

- `eos`
- `max_new_tokens`
- `other`

Precedence is:

1. terminal native EOS -> `eos`;
2. otherwise reaching 256 generated tokens -> `max_new_tokens`;
3. otherwise -> `other`.

EOS at generated token position 256 is classified as `eos`.

The label `length` is not used.

### BOS and assistant-turn EOS guardrails

The tokenizer-only dry-run must verify the frozen BOS expectations:

- Qwen: zero BOS tokens;
- Llama: exactly one BOS token at the beginning;
- Gemma-2: exactly one BOS token at the beginning;
- Mistral: exactly one BOS token at the beginning.

The runner must not add/remove/rewrite BOS tokens to satisfy the check.

The dry-run must also resolve the assistant turn-ending token for each model and verify that its token ID belongs to that model's frozen native EOS list:

- Qwen: `<|im_end|>`
- Llama: `<|eot_id|>`
- Gemma-2: `<end_of_turn>`
- Mistral: `</s>`

Failure causes STOP before model output.

The runner must not silently add a missing turn-ending token to the EOS list.

### No input truncation

Prompt tokenization uses:

`add_special_tokens=False`

and:

`truncation=False`

For every development row:

`prompt_tokens + max_new_tokens <= model_context_limit`

must hold.

Any context-window failure causes STOP before any model output.

Input truncation is never an allowed automatic remedy.

### Resume/cache policy

Rows are processed in ascending `row_id` order within condition.

On resume:

- completed rows are not automatically regenerated;
- each cached row must contain its rendered-prompt SHA-256;
- the prompt is rerendered under the frozen protocol;
- its SHA-256 must exactly match the cached value before reuse.

Mismatch causes STOP.

### Model-free dry-run

The dry-run loads the four pinned tokenizers but no model weights and performs no generation.

It must verify at least:

- frozen artifact hashes;
- safe dev input hash;
- exactly 282 label-free dev rows;
- exact placeholder substitution;
- native chat-template rendering;
- `add_generation_prompt=True`;
- `add_special_tokens=False`;
- `truncation=False`;
- BOS behavior;
- assistant turn-ending token membership in native EOS;
- prompt token lengths;
- context-window capacity;
- parser unit tests;
- D-rule unit tests;
- synthetic token-decoding and finish-reason tests.

Exactly one complete rendered prompt per model x condition is retained for visual inspection, using the lowest dev `row_id`.

No development accuracy or gold-dependent metric is permitted.

### Mandatory parser and execution tests

The frozen test suite includes the J7 fence, JSON, label, schema, H-matched, D-matched, duplicate-key, and inactive-field cases plus:

- empty output;
- whitespace-only output;
- missing H-matched assessment;
- missing D-matched intermediate field;
- terminal EOS handling for every frozen native EOS ID;
- no-terminal-EOS handling;
- preservation of non-terminal special tokens;
- EOS exactly at token 256;
- 256 tokens without terminal EOS;
- empty generated-token sequence.

The eventual validation report must enumerate the individual tests by name.

### Handling defects after development output

Parsing-only or deterministic post-generation defects that can be corrected from preserved generated tokens do not trigger regeneration.

Instead:

- the preserved raw tokens are re-decoded/re-parsed as required;
- old and corrected parsing versions are both retained;
- the reason and version change are documented.

A development-motivated prompt-format correction requires:

- new versioned prompt artifacts;
- explicit `DECISIONS.md` amendment;
- new cryptographic manifest;
- preservation of earlier outputs;
- regeneration of every affected development row;
- use of the newly frozen version for test execution.

A substantive change after development outputs have been observed is a protocol deviation, not merely a routine new version.

Such a deviation must be documented in `DECISIONS.md` and reported in the paper, including what changed, why it changed, that it occurred after development-output inspection, and the motivating observation where applicable.

### Test isolation

Runner source code must contain no path to locked RefNLI test material, including unused constants.

Development execution uses only the frozen safe label-free dev surface.

No test content or gold labels may be accessed.

### Consequence for execution order

No C1 model output is authorized by this addendum alone.

Before runner implementation/execution, a J12 manifest v2 must cryptographically include this addendum while preserving the four J12 prompt-template hashes unchanged.

The intended next sequence is:

1. commit this addendum;
2. create and commit J12 manifest v2;
3. implement and commit the runner;
4. perform model-free validation;
5. only after successful review, begin development generation.

---

## 2026-09-29 - J12 cryptographic manifest v2 frozen
**Status:** FROZEN BEFORE ANY C1 MODEL OUTPUT

**Decision:** Freeze J12 manifest v2 as the complete pre-execution cryptographic manifest incorporating the J13 pre-execution semantics addendum while preserving the exact J12 v1 prompt templates unchanged.

The final v2 artifacts received explicit review PASS before commit.

### Parent checkpoint

J12 v2 was materialized from:

`0096826`

This is the commit containing the frozen J13 pre-execution policy.

No C1 model output had been generated when J12 v2 was materialized.

### Frozen J12 v2 artifacts

Machine-readable manifest:

`protocol/j12_prompt_protocol_manifest_v2.json`

SHA-256:

`b3b7711e60d471d80de55baf2545800b1b048c72d7549167d23f0cae4288e47e`

Bytes:

`14134`

Human-readable specification:

`protocol/j12_prompt_protocol_manifest_spec_v2.txt`

SHA-256:

`093258dd4d6e59d9a2d6d1a2f2ed3d1bb2648ec18a6d76b704a4cc2569da6354`

Bytes:

`3298`

### Relationship to J12 v1

J12 v1 remains immutable historical lineage.

J12 v2 supersedes v1 only as the complete pre-execution cryptographic manifest.

It does not change any of the four exact assembled user-message templates.

The preserved template SHA-256 values are:

- H-base:
  `7c59116a8422879eec805d8f6bf523f13d9a382b44f748fd37027c1c7a2ee3a6`

- H-direct:
  `15244849e2062e091957f3d43bada2cde5d33e7c16ef5841a8afef3d4b7f47a2`

- H-matched:
  `524de3078d7033f04b91b6e79f6aaeda30349b67e8577f0bd3da6f31257475ab`

- D-matched:
  `345abc4636b3febd439f2c86fdc08d2f114a7600bf4511b1828aacb0ad591fc4`

### Newly incorporated pre-execution layer

J12 v2 cryptographically incorporates:

`protocol/j13_preexecution_policy_v1.txt`

and:

`protocol/j13_preexecution_policy_v1.json`

The TXT remains authoritative and the JSON remains its machine-readable subset.

The incorporated layer freezes, before output generation:

- generated-token slicing;
- terminal-EOS handling;
- raw-text decoding;
- finish-reason semantics;
- BOS guardrails;
- assistant-turn EOS guardrails;
- no-truncation policy;
- context-window fail-closed policy;
- resume/cache semantics;
- model-free dry-run requirements;
- mandatory parser and decoding tests;
- post-development amendment/deviation handling.

### Determinism preflight

The J8 empirical determinism preflight remains mandatory before the one-shot test:

- 20 lowest development row_ids;
- 4 conditions;
- 2 executions per row and condition;
- separately for each frozen primary model.

For every model, the exact-match rate must be recorded.

A rate below 100%:

- is reported as a limitation;
- does not block the test;
- does not trigger a configuration change.

Therefore determinism is measured and reported, not used as an undocumented pass/fail gate.

### Four-model development gate

Before any test execution, all four frozen primary models must complete label-free development format/parsing validation.

This requirement does not itself specify a numerical invalid-output threshold.

The policy for handling a very high invalid-output rate remains an explicit open decision that must be frozen before observing development outputs from Llama, Gemma, or Mistral.

### Test isolation

J12 v2:

- does not access test content;
- does not access gold labels;
- loads no model weights;
- performs no generation.

### Consequence

J12 v2 is now the complete cryptographic boundary to be used by the runner.

The next implementation phase may begin only from this frozen state.

---

## 2026-09-29 - J13 pre-execution policy v2 frozen
**Status:** FROZEN PRE-OUTPUT AMENDMENT

**Decision:** Freeze J13 pre-execution policy v2 after the first model-free dry-run identified a Gemma-specific termination-token inconsistency before any C1 model output was generated.

The final J13 v2 artifacts received explicit review PASS before freeze registration.

### Triggering dry-run

Runner commit:

`06f4028`

Runner source SHA-256:

`2c644d92243352b6177dd07a5bdc69705e6d1f284fa5f408cbea8af68fd1f395`

The first dry-run:

- loaded tokenizer/config metadata only;
- loaded no model weights;
- performed no model generation;
- produced no C1 model output;
- executed 83 checks;
- had exactly one failure.

The sole failure was:

`gemma2_9b_it`

because the pinned native generation configuration exposed:

- native EOS: `[1]`;
- chat-template turn terminator: `<end_of_turn>`;
- turn-terminator token ID: `107`.

Qwen, Llama, and Mistral passed the corresponding tokenizer/config/render guardrails.

### Preserved audit artifact

The failed first dry-run is preserved byte-for-byte at:

`audit/c1_j13_dry_run_v1_failed_report.json`

SHA-256:

`d406d8bef5ca96155b601c55db2a5ca63b1246e8eb519f9c915b6f3475ddbd57`

This artifact is immutable audit evidence and must not be overwritten by later dry-runs.

### Frozen J13 v2 artifacts

Authoritative TXT:

`protocol/j13_preexecution_policy_v2.txt`

SHA-256:

`2fc45c7cba7915f4a7b8ed2870eb120f0ac98d70b896e9d471412fa1c2322fde`

Bytes:

`7551`

Machine-readable JSON subset:

`protocol/j13_preexecution_policy_v2.json`

SHA-256:

`760026ca003cb0ac8f38e26c4b89b0c2820891bb2f4bfa6692377fa426049286`

Bytes:

`4353`

Authority relationship:

- TXT is authoritative;
- JSON is the machine-readable subset;
- any TXT/JSON divergence requires STOP until reconciled.

### Relationship to J13 v1

J13 v1 remains preserved as historical lineage.

J13 v2 supersedes J13 v1 for C1 execution only where v2 explicitly amends it.

All other J13 v1 rules remain in force.

### Explicit Gemma EOS amendment

J8 section 8 originally required copying the native generation-config EOS exactly.

That rule remains unchanged for:

- `qwen2.5_7b_instruct`;
- `llama3.1_8b_instruct`;
- `mistral_7b_instruct_v0.3`.

For `gemma2_9b_it` only:

- native EOS remains recorded as provenance: `[1]`;
- effective EOS is frozen as `[1, 107]`;
- effective pad remains `0`;
- token `107` is the only permitted addition.

The native/effective EOS sets are therefore frozen as:

- Qwen: native `[151645, 151643]`, effective `[151645, 151643]`;
- Llama: native `[128001, 128008, 128009]`, effective `[128001, 128008, 128009]`;
- Gemma: native `[1]`, effective `[1, 107]`;
- Mistral: native `[2]`, effective `[2]`.

For Qwen, Llama, and Mistral, native and effective EOS must remain exactly identical.

For every model, the chat-template turn-ending token must belong to the effective EOS set.

Any unexpected difference is a fail-closed STOP.

### EOS-dependent execution semantics

From J13 v2 onward, the effective EOS set governs:

- generation termination;
- finish-reason classification;
- terminal-EOS stripping;
- synthetic decoding tests.

For Gemma, both terminal `1` and terminal `107` must:

- be recognized as EOS;
- be removed exactly once before decoding;
- produce `finish_reason = "eos"`.

Non-terminal occurrences must remain untouched.

### GenerationConfig enforcement

J13 v1 already required that repository sampling defaults not be inherited.

Replacing `model.generation_config` with a deep copy of the freshly constructed effective configuration implements that requirement.

The need for this implementation was identified during runner review, before any model output.

J13 v2 freezes that implementation explicitly.

The runner must:

- preserve the native model generation configuration for provenance;
- construct the effective GenerationConfig fresh under J8;
- replace `model.generation_config` with a deep copy of the effective configuration;
- verify the replacement;
- verify `do_sample = False`;
- verify `repetition_penalty = 1.0`;
- continue passing the same effective GenerationConfig explicitly to `generate()`.

For Gemma, the effective GenerationConfig must use:

`eos_token_id = [1, 107]`

### Additional output logging

Every generated row must record:

`terminal_eos_token_id`

For Gemma development output, the format report must descriptively report counts for:

- terminal EOS `1`;
- terminal EOS `107`;
- no terminal EOS / null.

This distribution is descriptive only and is not a pass/fail criterion.

### No substantive experiment change

J13 v2 does not alter:

- research question;
- RefNLI dataset or split;
- prompt templates;
- J7 parsing;
- D-rule;
- primary model membership or order;
- model revisions;
- attention implementations;
- quantization;
- dtype;
- device placement;
- max_new_tokens;
- row order;
- test isolation;
- J9 endpoints;
- J10 multiplicity;
- one-shot test policy.

### Reporting requirement

The Methods section must disclose:

"The pinned Gemma-2 generation config lacked the chat-template turn terminator (<end_of_turn>, id 107); it was added to the effective EOS set before any model output."

This is a pre-output execution amendment, not a post-result prompt, model, or endpoint change.

### New pre-generation gate

No C1 model generation may occur until all of the following are complete:

1. J13 v2 is frozen and committed.
2. A new J12 manifest version incorporates J13 v2 and the failed dry-run audit artifact.
3. Runner v2 implements J13 v2 and preserves the GenerationConfig enforcement.
4. Runner v2 is reviewed and committed.
5. The model-free dry-run under runner v2 passes.

Because Gemma v1 stopped at the turn-ending-token guardrail, the next dry-run will reach some Gemma checks for the first time. Any additional failure remains fail-closed and requires resolution before generation.

---

## 2026-09-29 - J12 cryptographic manifest v3 frozen
**Status:** FROZEN PRE-GENERATION MANIFEST

**Decision:** Freeze J12 prompt/protocol manifest v3 as the active complete pre-generation cryptographic boundary after the J13 v2 pre-output amendment.

The final J12 v3 candidate received explicit review PASS before freeze registration.

### Parent checkpoint

J12 v3 was materialized from:

`8ddaa11`

This is the commit containing the frozen J13 v2 pre-execution amendment and the preserved failed dry-run audit artifact.

No C1 model generation or C1 model output had occurred when J12 v3 was materialized.

### Frozen J12 v3 artifacts

Machine-readable manifest:

`protocol/j12_prompt_protocol_manifest_v3.json`

SHA-256:

`a507c095262d64f823d6a316ec23b69b465f884351a1c962920fcca0c7e76775`

Bytes:

`20854`

Human-readable specification:

`protocol/j12_prompt_protocol_manifest_spec_v3.txt`

SHA-256:

`25ce06e5805301d69e190eaf0094e923ab36b645718dd0eb65e9d74345386edf`

Bytes:

`6700`

### Manifest lineage

J12 v1 and J12 v2 remain preserved as historical lineage.

J12 v3 supersedes J12 v2 as the active complete pre-generation manifest.

J13 v1 remains preserved as historical lineage.

J13 v2 is the active pre-execution policy where it explicitly amends J13 v1.

All unaffected frozen J1-J12 decisions remain unchanged.

### Prompt invariance

J12 v3 does not change any assembled experimental user-message template.

The frozen prompt SHA-256 values remain:

- H-base:
  `7c59116a8422879eec805d8f6bf523f13d9a382b44f748fd37027c1c7a2ee3a6`

- H-direct:
  `15244849e2062e091957f3d43bada2cde5d33e7c16ef5841a8afef3d4b7f47a2`

- H-matched:
  `524de3078d7033f04b91b6e79f6aaeda30349b67e8577f0bd3da6f31257475ab`

- D-matched:
  `345abc4636b3febd439f2c86fdc08d2f114a7600bf4511b1828aacb0ad591fc4`

### J13 v2 incorporation

J12 v3 incorporates the frozen J13 v2 artifacts:

`protocol/j13_preexecution_policy_v2.txt`

SHA-256:

`2fc45c7cba7915f4a7b8ed2870eb120f0ac98d70b896e9d471412fa1c2322fde`

and:

`protocol/j13_preexecution_policy_v2.json`

SHA-256:

`760026ca003cb0ac8f38e26c4b89b0c2820891bb2f4bfa6692377fa426049286`

The TXT is authoritative.

The JSON is its machine-readable subset.

Any divergence requires STOP until reconciled.

### Preserved dry-run audit

J12 v3 also cryptographically incorporates:

`audit/c1_j13_dry_run_v1_failed_report.json`

SHA-256:

`d406d8bef5ca96155b601c55db2a5ca63b1246e8eb519f9c915b6f3475ddbd57`

That model-free dry-run:

- loaded no model weights;
- performed no generation;
- produced no C1 model output;
- executed 83 checks;
- had exactly one failure;
- identified the Gemma native-EOS / turn-terminator mismatch.

The audit artifact remains immutable historical evidence.

### Active EOS semantics

The active pre-execution policy uses effective EOS semantics.

For Gemma:

- native EOS provenance remains `[1]`;
- effective EOS is `[1, 107]`;
- effective pad remains `0`.

For Qwen, Llama, and Mistral, effective EOS must remain exactly identical to native EOS.

Effective EOS governs:

- turn-ending-token validation;
- generation termination;
- finish_reason;
- terminal-EOS stripping;
- synthetic decoding tests.

### GenerationConfig enforcement

Repository sampling defaults must not be inherited.

Runner v2 must preserve the frozen enforcement that:

- constructs the effective GenerationConfig fresh;
- preserves the native config for provenance;
- replaces `model.generation_config` with a deep copy of the effective configuration;
- verifies the replacement;
- verifies `do_sample = False`;
- verifies `repetition_penalty = 1.0`;
- explicitly passes the same effective configuration to `generate()`.

### Frozen-files integrity

J12 v3 extends `frozen_files` to include:

- J12 v2 JSON;
- J12 v2 specification;
- J13 v2 TXT;
- J13 v2 JSON;
- the preserved failed dry-run audit artifact.

Runner v2 must verify the complete `frozen_files` mapping at startup.

### Determinism semantics

The frozen J8 empirical determinism preflight remains descriptive, not an undocumented test gate.

For every model:

- the exact-match rate must be recorded;
- a value below 100% is reported as a limitation;
- it does not block the one-shot test;
- it does not trigger a configuration change.

### Test safety

J12 v3 confirms:

- no test content was read;
- no gold labels were read;
- no model generation was performed by manifest construction.

### Remaining pre-generation gate

J12 v3 itself is now frozen.

No C1 model generation may begin until:

1. runner v2 implements J13 v2 and J12 v3;
2. runner v2 is reviewed and committed;
3. runner v2 verifies the complete frozen-files mapping;
4. runner v2 completes the model-free dry-run successfully.

Because the first dry-run stopped Gemma at the turn-ending-token guardrail, some later Gemma guardrails will execute for the first time under runner v2.

Any additional failure remains fail-closed and must be resolved before generation.

---

## 2026-10-02 - J13 runner v2 model-free dry-run PASS
**Status:** RESOLVED / FROZEN PRE-GENERATION GATE

**Decision:** The committed J13 runner v2 completed its required model-free dry-run successfully before any C1 model generation.

Runner commit:

`b3ab984`

Runner:

`c1_j13_runner_v2.py`

Runner SHA-256:

`ba07b5fb1fbd6b91b3c8829052171bbd60668b07e5f309641930bbfbb9112ba1`

Protocol checkpoint verified by the runner:

`434833c`

### Preserved PASS report

The successful dry-run report is preserved byte-for-byte at:

`audit/c1_j13_dry_run_v2_pass_report.json`

SHA-256:

`71446dce9c45315bc69ab848fbd8417ace3d45eb3a83673215afe200bb154cff`

### Dry-run result

The model-free dry-run reported:

- `overall_pass = true`;
- 101 tests executed;
- 101 tests passed;
- 0 tests failed;
- 33 frozen files verified;
- 282 development rows verified;
- no model weights loaded;
- no model generation performed.

All four frozen model configurations passed tokenizer, chat-template, BOS, prompt-rendering, context-window, parser, D-rule, and synthetic decode/finish-reason guardrails.

### Gemma termination amendment verification

The dry-run verified the frozen J13 v2 Gemma semantics:

- native EOS provenance: `[1]`;
- effective EOS: `[1, 107]`;
- effective pad: `0`;
- `<end_of_turn>` token id: `107`;
- token 107 is not in native EOS;
- token 107 is in effective EOS.

Synthetic decode tests passed for both Gemma EOS ids `1` and `107`, including:

- terminal EOS removal exactly once;
- two consecutive terminal EOS tokens remove exactly one;
- non-terminal EOS preservation;
- EOS at generated token 256 classified as `eos`;
- 256 tokens without terminal EOS classified as `max_new_tokens`.

### GenerationConfig verification scope

The dry-run verified the effective GenerationConfig constructed from the frozen policy for all four models.

The actual replacement of `model.generation_config` is necessarily verified only when a model is loaded for generation.

Runner v2 contains a fail-closed runtime check requiring the loaded model's `generation_config` to be replaced by and equal to a deep copy of the effective configuration, including:

- `do_sample = False`;
- `repetition_penalty = 1.0`.

### Remaining pre-generation gates

The runner-v2/dry-run gate is resolved.

No C1 model generation may begin until the remaining pre-generation checks are resolved:

1. visual inspection of representative rendered prompts;
2. the development invalid-output action policy is frozen before any model output is observed.

The existing J15 invalid-output-policy item therefore remains OPEN at this checkpoint.

---

## 2026-10-02 - Visual prompt gate PASS and J15 invalid-output policy frozen
**Status:** RESOLVED / FROZEN BEFORE ANY C1 MODEL OUTPUT

### Visual prompt inspection

Representative rendered prompts from the successful runner-v2 dry-run were manually inspected before any C1 generation.

The inspection covered:

- Qwen H-matched;
- Llama H-matched;
- Gemma D-matched.

The following checks passed:

- files decode as UTF-8;
- no literal mojibake is present;
- expected Unicode punctuation is preserved;
- `Premise:` occurs exactly once;
- `Hypothesis:` occurs exactly once;
- premise precedes hypothesis;
- Qwen contains its expected native default system message;
- Llama contains the frozen native `Today Date: 26 Jul 2024`;
- Gemma contains no system turn;
- assistant/model generation prefixes are in the expected template positions.

No prompt content or protocol setting was changed after this inspection.

### J15 invalid-output action policy

The development invalid-output policy is frozen before observing any C1 model output.

The trigger is evaluated separately for each model x condition.

For each such cell:

`prediction_valid_rate = prediction_valid_count / 282`

A cell is flagged as having a **very high invalid-output rate** iff:

`prediction_valid_rate < 0.90`

Because each development condition contains 282 rows, this is equivalent to:

- `prediction_valid_count <= 253`, or
- `prediction_invalid_count >= 29`.

The threshold is diagnostic only.

If the threshold is crossed:

1. the frozen prompt is not changed;
2. the frozen output schema is not changed;
3. the frozen parser is not changed;
4. the generation configuration is not changed;
5. the backend is not changed;
6. the model is not excluded post hoc from the primary model set;
7. no format-only retry or corrective regeneration is introduced on the basis of the observed invalid-output rate;
8. the model proceeds under the frozen configuration;
9. the invalid-output rate is reported explicitly as a limitation;
10. the preregistered valid-only and all-row endpoints remain the basis of analysis.

In particular, crossing the threshold does not alter the frozen four-model family (`M = 4`) used by the inferential protocol.

### Scope of the trigger

The J15 threshold is defined only on J7 `prediction_valid`.

The following remain separate descriptive/compliance quantities and do not independently activate J15:

- `schema_compliant`;
- H-matched manipulation compliance;
- D-matched manipulation compliance;
- H-matched sentence-count compliance;
- D inactive-field compliance;
- D-rule evaluability.

Their behavior is reported according to the already frozen protocol.

### Consequence

After this freeze, the visual-prompt gate and J15 pre-output gate are resolved.

Subject to the existing runner fail-closed checks, Qwen development generation may begin without any remaining pre-generation methodological decision being conditioned on observed C1 outputs.

---

## 2026-10-02 - J16 declared format-only development remediation
**Status:** FROZEN POST-QWEN-DEV / PRE-TEST PROTOCOL DEVIATION

### Why this deviation exists

The first Qwen development run was technically valid but failed the preregistered output-format requirements in three of four conditions.

Observed `prediction_valid` counts were:

- H-base: 80 / 282;
- H-direct: 279 / 282;
- H-matched: 0 / 282;
- D-matched: 32 / 282.

Therefore:

- total valid outputs: 391 / 1128;
- total invalid outputs: **737 / 1128**.

The earlier figure of 734 invalid outputs was an arithmetic error and is superseded by the verified count of 737.

A mechanical audit established that all 737 invalid outputs begin with `- `. This surface form is consistent with the bullet-list presentation used in the frozen output-schema instructions.

No development gold labels are available in the generation environment and no accuracy analysis was performed.

Preserved format-failure audit:

`audit/c1_qwen_dev_v1_format_failure_summary.json`

SHA-256:

`e6ead0e9d22c7b1e7bfc56b250a80baa6ae8587e3cd0f4458a33807acde65fa7`

The original Qwen v1 generation artifacts must remain preserved byte-for-byte and must not be deleted, overwritten, or silently replaced.

### Human exposure during diagnosis

To diagnose the failure, Claude viewed a small number of raw Qwen outputs, approximately four per condition, including the model-produced label strings.

ChatGPT also accessed the generated development JSONL to compute and verify format-only diagnostics and viewed representative malformed outputs, including model-produced label strings.

No development gold labels were available to either reviewer, no accuracy was computed, and the diagnosis concerned output form only.

From this decision onward, any human-facing diagnostic inspection used to decide whether another format revision is needed must preserve syntax and field names while redacting model-produced value strings.

### Relationship to J15

J15 remains the historical record of the policy frozen before the first C1 model output.

J16 is an explicitly declared post-Qwen-development protocol deviation.

It supersedes J15 only for the narrowly defined format-remediation and final format-eligibility procedure below.

It does not authorize semantic prompt tuning, parser repair, constrained decoding, or test-informed changes.

### Permitted remediation

Only the three frozen output-schema instruction files may receive format-only successor versions.

The amendment may:

- replace bullet-list key presentation with a literal JSON-object skeleton;
- express allowed values in ordinary prose rather than bullet-list form.

The amendment must not change:

- task semantics;
- RefNLI label definitions;
- field names;
- field order;
- allowed field values;
- H-matched or D-matched reasoning requirements;
- input block;
- parser;
- D-rule;
- generation configuration;
- quantization;
- attention backend;
- dataset or split;
- test data.

The same schema version must be used across all four primary models.

### Revision budget

The original frozen schemas are v1.

At most two global format-only successor versions are permitted:

- v2;
- if necessary, one final v3.

This is a global budget, not a per-model budget.

All four models must first complete format validation on v2.

If every model x condition cell reaches the acceptance criterion on v2, v2 becomes the final common schema version and v3 is not created.

If any model x condition cell fails on v2, one global v3 may be designed using only redacted syntactic diagnostics from the v2 failures.

If v3 is created, **all four models**, including any model that passed v2, must be rerun on development with v3.

Final model eligibility is then determined only from v3.

No v4 format-remediation schema is permitted under J16.

### Format acceptance criterion

For each model x condition cell:

`prediction_valid_rate >= 0.95`

is required to pass format validation.

With 282 development rows per condition, this means:

- at least 268 valid predictions;
- at most 14 invalid predictions.

This criterion is format-only.

Development label accuracy must not be inspected or computed.

### Final model eligibility

After the final permitted common schema version:

- a model passes format validation only if **all four conditions** satisfy `prediction_valid_rate >= 0.95`;
- a model failing the criterion in any condition is excluded from the confirmatory model family;
- excluded models are reported separately as development format-validation failures;
- no additional prompt revision, parser repair, constrained decoding, or corrective regeneration is permitted for an excluded model.

The one-shot test proceeds only if at least **two models** pass the final format-validation gate.

If fewer than two models pass, the study stops before any test execution.

### Confirmatory family size and multiplicity

The original J10 v1 specification fixed `M = 4`.

J16 prospectively supersedes that fixed family-size assumption for the final confirmatory analysis.

For the final test:

`M = number of models that pass the final common-schema format-validation gate`

and M must be determined and frozen **before any test execution**.

The Bonferroni simultaneous confidence level defined by J10 must use this final eligible-model M.

Because J10 v1 encodes the earlier fixed-M assumption, a versioned **J10 v2** policy/specification implementing this eligibility-based M rule must be created, reviewed, frozen, and incorporated into the next complete protocol manifest before test execution.

Eligibility is determined only from development format validity and not from development accuracy, test outcomes, or estimated treatment effects.

### Versioning requirements

The remediation must use new immutable artifacts.

At minimum:

- output-schema v2 files;
- assembled prompt-template v2 artifacts/hashes;
- J10 v2 inference policy/specification;
- a new complete J12 manifest version;
- runner v3.

The frozen v1 schemas, previous manifests, runner v2, Qwen v1 outputs, and all prior audit artifacts remain historical and byte-identical.

### Prohibited responses to the failure

The following remain prohibited:

- making the J7 parser more permissive;
- repairing malformed model outputs;
- extracting labels from invalid outputs;
- constrained JSON decoding;
- semantic prompt tuning based on development outputs;
- inspecting or optimizing development accuracy;
- accessing test data before all pre-test gates are frozen.

### Consequence

This deviation was adopted after observing the Qwen development format failure but before any test access or test execution.

Its purpose is solely to restore a measurable confirmatory comparison while keeping the remediation bounded, globally versioned, auditable, and independent of gold-label performance.

No prompt file has been modified at the time J16 is frozen.

---

## 2026-10-02 - J16 schema v2 format-only amendment frozen
**Status:** FROZEN / CLAUDE-REVIEWED FORMAT-ONLY SUCCESSOR

Following the J16 remediation policy, Claude reviewed the three candidate output-schema v2 files and returned PASS for the amendment as format-only.

The review confirmed preservation of:

- task semantics;
- field names;
- field order;
- allowed values and their order;
- the string type of `assessment`;
- all non-format reasoning requirements.

The only intended change from v1 is the presentation of the required output form:

- bullet-list key descriptions are replaced by literal JSON-object skeletons;
- allowed values are stated in ordinary prose;
- `"..."` is explicitly identified as a placeholder.

No parser, D-rule, input block, semantic instruction, generation configuration, backend, dataset, or split was changed.

Frozen v2 output-schema hashes:

- `protocol/output_schema_direct_v2.txt`
  - SHA-256: `2fd06bd82c7834a761cb562365e3fa56e80ba5c8de13192ce3c81904c779b131`

- `protocol/output_schema_h_matched_v2.txt`
  - SHA-256: `43acccb13bc5566799561e331e3b87f00a695d53ffb9b4f062a4af4e67be0d8d`

- `protocol/output_schema_d_matched_v2.txt`
  - SHA-256: `d591113757543d3e50112c7ac3c29b6eea17ec754f84396cad04166945255804`

All three files use LF line endings and end with exactly one terminal LF.

The v1 schema files remain immutable and retain their previously frozen hashes.

No model generation was performed during this freeze.

---

## 2026-10-02 - J16 assembled template v2 artifacts frozen
**Status:** FROZEN / CLAUDE-REVIEWED FORMAT-ONLY ASSEMBLIES

Claude reviewed the four assembled template v2 candidates and returned PASS.

Each v2 template was constructed by replacing exactly one occurrence of the corresponding frozen output-schema v1 block with its J16-approved output-schema v2 successor.

For every condition, an independent check verified:

`template_v2 == template_v1.replace(schema_v1, schema_v2)`

with exactly one occurrence of `schema_v1` in `template_v1`.

Therefore, all assembled user-message content outside the output-schema block is byte-identical to v1.

The native model chat-template/system framing is not contained in these assembled user-message artifacts and remains governed separately by the frozen J8/J11 model protocol.

Frozen assembled-template v2 hashes:

- H-base
  - `protocol/j12_assembled_h_base_template_v2.txt`
  - SHA-256: `45e23d4d9ff1a37d4fdf40f958394c3d90c323cfd54258026bf21351eaff3799`

- H-direct
  - `protocol/j12_assembled_h_direct_template_v2.txt`
  - SHA-256: `1dc1dfb246cde40dfb10ed0fa3254ecde38ffabb3dd3cdb139c2d6ef40fc4e4d`

- H-matched
  - `protocol/j12_assembled_h_matched_template_v2.txt`
  - SHA-256: `aaa961c66023b516cba9873881aaba402fae33b73fc8a77ff29a01028b39e01b`

- D-matched
  - `protocol/j12_assembled_d_matched_template_v2.txt`
  - SHA-256: `57840e2a3ca70d757f15c7fbcc1538dd092ab2f6a0a861d116f0af55f5a133d7`

### Required J12 v4 reconstruction check

Before J12 manifest v4 is frozen, all four assembled template v2 artifacts must also be rebuilt from their canonical component files using the same frozen J12 assembly rule used for v1:

- strip the terminal newline from each component for assembly;
- join components with exactly one blank line;
- append exactly one terminal LF.

For every condition, J12 v4 must fail closed unless:

`rebuilt_from_components == frozen_template_v2`

and unless the rebuilt template contains exactly:

- one `{premise}` placeholder;
- one `{hypothesis}` placeholder.

This reconstruction check is additional to the already-passed exact v1-to-v2 schema-replacement check.

No generation was performed during this freeze.

---

## 2026-10-02 - J10 v2 inference policy frozen
**Status:** FROZEN / CLAUDE-REVIEWED J16 MULTIPLICITY SUCCESSOR

Claude reviewed J10 v2 and returned PASS.

J10 v2 implements the inferential consequence of the already-frozen J16 development format-eligibility rule.

The candidate primary family remains the four models frozen under J11.

The final confirmatory family contains only models that pass the final common-schema J16 development format-validation gate.

A model is eligible only if all four development conditions satisfy:

`prediction_valid_rate >= 0.95`

on the final common schema version.

For an executed test:

`M = number of eligible candidate primary models`

with:

`M in {2, 3, 4}`

If fewer than two candidate models are eligible, the study stops before any test execution.

M is determined exclusively from development format validity and is frozen before any test access or test execution.

Development accuracy, test outcomes, estimated treatment effects, undefined test intervals, or inconvenient results cannot alter eligibility or M.

### Bonferroni rule

The J10 v1 formulas are unchanged:

`confidence level = 1 - 0.05/M`

`lower quantile = 0.05/(2*M)`

`upper quantile = 1 - 0.05/(2*M)`

Explicit values are:

- M = 4:
  - confidence level = 0.9875;
  - lower quantile = 0.00625;
  - upper quantile = 0.99375.

- M = 3:
  - confidence level = 0.9833333333333333;
  - lower quantile = 0.008333333333333333;
  - upper quantile = 0.9916666666666667.

- M = 2:
  - confidence level = 0.975;
  - lower quantile = 0.0125;
  - upper quantile = 0.9875.

### Frozen J10 v2 artifacts

- `protocol/j10_cluster_bootstrap_spec_v2.txt`
  - SHA-256: `b0183ad6b0f6801fa6dca979424a9bcefa9aebd7044170089d13a9edf42b8f53`

- `protocol/j10_inference_policy_v2.json`
  - SHA-256: `ba4e8ce12000f9e08f0fddf8749f85e57649265e884b87ebe555f9b43343626d`

### Unchanged J10 framework

J10 v2 does not change:

- the 114-component cluster bootstrap unit;
- the frozen 50000 x 114 bootstrap matrix;
- B = 50000;
- NumPy PCG64 seed 20260928;
- uint16 bootstrap indices;
- shared bootstrap replicates across models and estimands;
- percentile bootstrap;
- NumPy quantile method `linear`;
- unadjusted nominal 95 percent intervals;
- finite-bootstrap threshold >= 0.95;
- undefined-replicate handling;
- J9 estimands;
- secondary/sensitivity interval rules;
- inferential terminology;
- the prohibition on inferential pooling across models.

The frozen bootstrap matrix remains:

`protocol/j10_bootstrap_component_indices_v1.npy`

SHA-256:

`ed81d1d4b2a55055ac7d44c978a241deb9f1f38cbc846fba745c31b293bd6918`

A programmatic comparison of the JSON policies verified that every top-level section other than `version` and `primary_multiplicity` is identical between J10 v1 and J10 v2.

Claude also corrected an earlier review comment: `quantile_method = linear` and the canonical component-order rule were already present in J10 v1 and are not J10 v2 additions.

### Lineage for J12 manifest v4

J12 manifest v4 must:

- include J10 v2 as the active frozen inference specification/policy;
- retain J10 v1 as historical lineage;
- retain the same frozen v1 bootstrap matrix and SHA-256;
- record that J10 v2 supersedes J10 v1 only for the J16-driven definition of final primary-family membership and M.

No model generation was performed during this freeze.

No test data was accessed.

---

## 2026-10-03 - J12 manifest v4 frozen
**Status:** FROZEN / CLAUDE-REVIEWED / PRE-J16-REMEDIATION-GENERATION CHECKPOINT

J12 manifest v4 is the active cryptographic protocol boundary after the declared J16 format-only remediation and before any schema-v2 model generation.

Claude reviewed the initial J12 v4 candidate and returned PASS.

Claude subsequently reviewed the described final delta adding:
- the recovered Qwen v1 format report;
- the pre-J16 raw-output-viewing disclosure;

and returned PASS for freeze.

The final delta PASS was based on the explicitly described and mechanically verified delta rather than a complete rereading of the final JSON.

### Frozen J12 v4 artifacts

- `protocol/j12_prompt_protocol_manifest_v4.json`
  - SHA-256: `cb1ab9cd3523ccd5ba532d65a3740d85f9e1213ac902f26247a175af361becd8`
  - bytes: 33898

- `protocol/j12_prompt_protocol_manifest_spec_v4.txt`
  - SHA-256: `dabd6136c9356993e26609351a3e0b1ea5522fd13e09d4b92fefebdddf4a19b8`
  - bytes: 8166

### Recovered and frozen Qwen v1 format report

- `audit/c1_qwen_dev_v1/qwen_dev_format_report_v2.json`
  - SHA-256: `569acc471334878687aafaad0cce22e1183b0dee1d0b251e40c30b6113db2b9c`
  - bytes: 8498

A matching local copy was recovered from:

`%USERPROFILE%\Downloads\qwen_dev_format_report_v2.json`

Before freezing:
- SHA-256 matched exactly;
- byte count matched exactly;
- embedded hashes for Qwen generation, run metadata, and rendered-prompt audit matched the already-preserved artifacts;
- embedded protocol identity matched J12 manifest v3 and runner v2.

The audit copy is byte-identical to the recovered local copy.

Its frozen status is:

`local_matching_copy_recovered_and_frozen`

This does not assert an independently demonstrated provenance chain back to the exact instant the report was originally written.

### Active prompt boundary

The active assembled user-message templates are v2:

- H-base:
  `45e23d4d9ff1a37d4fdf40f958394c3d90c323cfd54258026bf21351eaff3799`

- H-direct:
  `1dc1dfb246cde40dfb10ed0fa3254ecde38ffabb3dd3cdb139c2d6ef40fc4e4d`

- H-matched:
  `aaa961c66023b516cba9873881aaba402fae33b73fc8a77ff29a01028b39e01b`

- D-matched:
  `57840e2a3ca70d757f15c7fbcc1538dd092ab2f6a0a861d116f0af55f5a133d7`

All four were reconstructed from canonical components under the frozen J12 assembly rule and matched their frozen v2 files byte-for-byte.

Every active template contains exactly one `{premise}` and exactly one `{hypothesis}` placeholder.

The active output schemas are v2 and are format-only successors under J16.

### Active inference boundary

J10 v2 is active:

- spec:
  `b0183ad6b0f6801fa6dca979424a9bcefa9aebd7044170089d13a9edf42b8f53`

- policy:
  `ba4e8ce12000f9e08f0fddf8749f85e57649265e884b87ebe555f9b43343626d`

The bootstrap matrix remains unchanged:

`ed81d1d4b2a55055ac7d44c978a241deb9f1f38cbc846fba745c31b293bd6918`

J10 v1 remains historical lineage.

### J16 active gate

All four J11 candidate models must be validated on schema v2.

For each model x condition cell:

`prediction_valid_rate >= 0.95`

On 282 development rows this means:
- at least 268 valid predictions;
- at most 14 invalid predictions.

If every v2 cell passes, v2 is the final common schema.

If any v2 cell fails, exactly one final global schema v3 may be designed using only redacted syntactic diagnostics, after which all four candidate models must be rerun on v3.

No later format-remediation schema version is permitted.

A model is finally eligible only if all four conditions pass the threshold on the final common schema version.

At least two eligible models are required before the one-shot test.

Final M equals the number of eligible models and is frozen before any test access or execution.

### Historical Qwen schema-v1 development run

The preserved Qwen schema-v1 development run contained:
- 1128 outputs;
- 391 prediction-valid outputs;
- 737 prediction-invalid outputs.

No development gold labels were available.

No development accuracy was computed.

The format failure was used only to motivate and diagnose the declared J16 format-only remediation.

### Raw-output viewing disclosure

Before the J16 freeze:
- Claude viewed approximately four raw Qwen schema-v1 development outputs per condition, including model-produced labels, for format-only diagnosis;
- ChatGPT accessed the Qwen schema-v1 generation output and representative malformed outputs, including model-produced labels, for format-only diagnosis.

No development gold labels were available and no development accuracy was computed.

### Current execution state

At the J12 v4 freeze:
- Qwen schema-v1 development generation has occurred;
- schema-v2 generation has not occurred;
- no test content has been accessed;
- no test gold labels have been accessed;
- no test generation has occurred;
- no test result has been observed.

### Next gate

Before any schema-v2 model generation:
1. runner v3 must use J12 manifest v4 and active schema/template v2 artifacts;
2. runner v3 must preserve J7 parsing and assembly semantics except for the already-frozen schema-v2 artifact substitution;
3. runner v3 must preserve J8 generation semantics;
4. runner v3 must preserve J11 model/backend configuration;
5. runner v3 must preserve J13 v2 decoding/EOS/resume semantics;
6. runner v3 must implement the J16 95-percent development format gate;
7. runner v3 must receive explicit review PASS and be committed;
8. runner v3 model-free dry-run must PASS before schema-v2 generation.

No generation was performed during the J12 v4 freeze.

No test data was accessed.

---

## 2026-10-04 - J13 runner v3 dry-run PASS
**Status:** PASS / MODEL-FREE / PRE-SCHEMA-V2-GENERATION

Runner v3 commit:
`f8bb098`

Runner SHA-256:
`d206c2013454eed24e60500d18cb5d60abd1f78b21273f1740c08fba023eb1bf`

Dry-run report:
`audit/c1_j13_dry_run_v3/dry_run_report_v3.json`

SHA-256:
`82597394d214045f5e286dcf045f85f252e57adaf60ec964bc544ae7cfe492b8`

Bytes:
`50540`

Dry-run result:
- overall PASS;
- 101/101 tests passed;
- 0 failed tests;
- 282 development inputs;
- all 51 J12-v4 frozen files verified;
- all four J11 candidate models passed tokenizer/config/render guardrails;
- no model weights loaded;
- no generation performed;
- no test content or gold accessed.

Visual prompt gate:
- 16/16 representative rendered prompts inspected;
- all 16 hashes matched the values recorded in the dry-run report;
- exactly one Premise and one Hypothesis per prompt, in Premise -> Hypothesis order;
- active JSON schema v2 appeared exactly once;
- native chat framing matched each frozen model;
- Llama retained the native fixed `Today Date: 26 Jul 2024`;
- no prompt duplication or framing contamination observed.

The inspection was format/framing-only and was not used for semantic tuning.

This completes the J12-v4 pre-schema-v2-generation gate.

No model generation was performed during this freeze.

---

## 2026-10-04 - J16 schema v2 final common schema and model eligibility frozen
**Status:** PASS / FINAL COMMON SCHEMA / PRE-TEST

J16 schema-v2 development format gate was reviewed independently and passed.

Frozen conclusions:
- all 16 model ? condition cells passed the frozen J16 threshold;
- every cell had 282/282 prediction-valid outputs;
- output schema v2 is the final common schema;
- the single global schema v3 is neither needed nor permitted;
- final eligible models are Qwen2.5-7B-Instruct, Llama-3.1-8B-Instruct, Gemma-2-9B-it, and Mistral-7B-Instruct-v0.3;
- final confirmatory family size is `M = 4`;
- J10 v2 therefore uses Bonferroni tails `0.00625` and `0.99375` (98.75% simultaneous primary CIs);
- no development gold labels were available or inspected;
- no development accuracy, label distributions, transition matrices, or treatment-effect estimates were computed.

Runner v3:
- Git commit: `f8bb098`
- SHA-256: `d206c2013454eed24e60500d18cb5d60abd1f78b21273f1740c08fba023eb1bf`

J16 global gate report:
- `results/c1_schema_v2_dev/j16_schema_v2_format_gate_report.json`
- SHA-256: `fca444e3563b010798edbf3f2375dff5d07929fe28654b17fe4afadbcfb9138d`

Artifact-freeze manifest:
- `audit/c1_j16_schema_v2_dev_artifact_freeze.json`
- SHA-256: `b0cd27bb154e1a60be94e6f3b5d50bd82471dcbf95ef1a363614b38d085b35f9`
- 4052 bytes
- inventories 17 immutable schema-v2 development artifacts.

Frozen artifacts:
- `results/c1_schema_v2_dev/qwen2.5_7b_instruct/dev_generation_schema_v2.jsonl` ? SHA-256 `b2a291da943b2b8abeb9e315f43859846941e304071f37ba331ec9bcadb0111a`, 1904085 bytes, 1128 lines
- `results/c1_schema_v2_dev/qwen2.5_7b_instruct/dev_run_metadata_schema_v2.json` ? SHA-256 `250e083e5491454dad0df4190c61b37ebf61bf936580f59f354fb07a7bcbceb9`, 9706 bytes
- `results/c1_schema_v2_dev/qwen2.5_7b_instruct/rendered_prompt_audit_20_schema_v2.jsonl` ? SHA-256 `360bbb0d0712df16ea59272952e34011047ef2e11585d95ce941b061648b828f`, 266416 bytes, 80 lines
- `results/c1_schema_v2_dev/qwen2.5_7b_instruct/dev_format_report_schema_v2.json` ? SHA-256 `f3da618ff6d8301c91636e443233626da831e209244769bcf9fcec0e679d5f0e`, 4669 bytes
- `results/c1_schema_v2_dev/llama3.1_8b_instruct/dev_generation_schema_v2.jsonl` ? SHA-256 `a934245bd55eebaa52a9c372d68add6d46d13a342e59bbcda504d394183d959d`, 1967409 bytes, 1128 lines
- `results/c1_schema_v2_dev/llama3.1_8b_instruct/dev_run_metadata_schema_v2.json` ? SHA-256 `154e4607c520281a51d846053991858e81525641ed530b31c6e4ecab7b861a25`, 9792 bytes
- `results/c1_schema_v2_dev/llama3.1_8b_instruct/rendered_prompt_audit_20_schema_v2.jsonl` ? SHA-256 `a4851f71e6866eea361d7cb6d309a045d08ebef7cdec5467bb289f2024274aa4`, 273376 bytes, 80 lines
- `results/c1_schema_v2_dev/llama3.1_8b_instruct/dev_format_report_schema_v2.json` ? SHA-256 `3eee89bf75413f67fc05156e9020b42a57818f153849c618e6bc96944c6285b1`, 4768 bytes
- `results/c1_schema_v2_dev/gemma2_9b_it/dev_generation_schema_v2.jsonl` ? SHA-256 `d4a3580bfafb64297ae54ba12dda2007031b5d752702485a2a96868edaae3ff3`, 1883325 bytes, 1128 lines
- `results/c1_schema_v2_dev/gemma2_9b_it/dev_run_metadata_schema_v2.json` ? SHA-256 `36e0116c267581ede25d2b3e978aaa49cc5f57ce77b09d69f28e96124467dc12`, 9601 bytes
- `results/c1_schema_v2_dev/gemma2_9b_it/rendered_prompt_audit_20_schema_v2.jsonl` ? SHA-256 `3c4dd7d8d81c13a4718e79fb74bad4cc84c028c1def4006bec4e3a491a762b9d`, 259056 bytes, 80 lines
- `results/c1_schema_v2_dev/gemma2_9b_it/dev_format_report_schema_v2.json` ? SHA-256 `31226e6322ee6ccb00c771e56d4f0a75d765a1ce6c3e78396c296a232e0892b9`, 4628 bytes
- `results/c1_schema_v2_dev/mistral_7b_instruct_v0.3/dev_generation_schema_v2.jsonl` ? SHA-256 `e658fc7d16fcc9b6323c366af631d943c075711059daa92e615bb7a17717c4a1`, 1949414 bytes, 1128 lines
- `results/c1_schema_v2_dev/mistral_7b_instruct_v0.3/dev_run_metadata_schema_v2.json` ? SHA-256 `abbc8540497691ac88c56e11b468ea38cc39bf14caa2759f4cede7e61107d4c4`, 9541 bytes
- `results/c1_schema_v2_dev/mistral_7b_instruct_v0.3/rendered_prompt_audit_20_schema_v2.jsonl` ? SHA-256 `221579400b4ed71425533e5a6f1c501747c3a17f358f9e6ddbf0cd41fd2f5919`, 255536 bytes, 80 lines
- `results/c1_schema_v2_dev/mistral_7b_instruct_v0.3/dev_format_report_schema_v2.json` ? SHA-256 `2cc07b53f69fd4266f77de2125277e660ac865747c4122ace56caa5b2375e864`, 4582 bytes
- `results/c1_schema_v2_dev/j16_schema_v2_format_gate_report.json` ? SHA-256 `fca444e3563b010798edbf3f2375dff5d07929fe28654b17fe4afadbcfb9138d`, 4889 bytes

Descriptive compliance observations are not eligibility criteria and do not alter `M = 4`. In particular, D-rule validity, inactive-field compliance, and H-matched sentence-count compliance remain descriptive quantities only.

The schema-v2 generation JSONL files were hashed and line-counted for this freeze but were not semantically inspected and were not used to compute development label statistics or accuracy.

Next mandatory pre-test gate: J8 determinism preflight on the final schema v2. No test execution is permitted before that gate is completed and frozen.

---

# G. Model protocol

## 2026-09-25 — First development model
**Status:** PROVISIONAL UNTIL PROMPTS ARE FROZEN

Start with:
- Qwen2.5-7B-Instruct

Purpose:
- validate execution and output format on development.

Only the label-free C1 development inputs may be used before full protocol freeze. Test content and gold labels remain isolated outside the working tree.

---

## 2026-09-25 — Multiple open model families
**Status:** PROVISIONAL

Candidate open models released before RefNLI publication include:
- Qwen2.5-7B;
- Llama-3.1-8B;
- Gemma-2-9B;
- Mistral-7B-v0.3.

Final model set is not yet frozen.

**Reason:** Cross-family replication is needed if the framing effect is to be interpreted as broader than one model.

---

## 2026-09-25 — Prefer pre-RefNLI model releases
**Status:** FROZEN PRINCIPLE

**Decision:** Prefer models released before RefNLI where practical.

**Reason:** Reduce the risk that a model has directly seen the paper/repository.

---

## 2026-09-25 — Decoding
**Status:** FROZEN PRINCIPLE; exact backend settings still to record

Use deterministic decoding:
- greedy;
- temperature 0 / equivalent deterministic configuration;
- same decoding policy across prompt conditions and, where technically possible, across models.

Exact generation/backend parameters will be frozen with the prompts.

---

# H. Statistical analysis

## 2026-09-25 — Effective test unit is the connected component
**Status:** FROZEN

**Decision:** The test contains 861 rows but only 114 connected components.

Rows sharing a component are not treated as independent for primary inference.

**Reason:** Multiple premises often share the same hypothesis and framing effects may move together within a claim/component.

---

## 2026-09-25 — Primary endpoint is global, not class-specific
**Status:** FROZEN

**Amended 2026-09-28:** The exact primary endpoint, analysis populations, invalid-output sensitivity, class-balanced secondary endpoint, and transition decomposition were subsequently reviewed and frozen in the dedicated J9 entry below.

The primary framing effect is defined over the entire test set rather than separately for Entailment, Contradiction, Neutral, or Ambiguous.

Key quantities will include:
- transitions into Neutral from H-matched to D-matched;
- how many such transitions are corrective relative to human gold;
- how many are excessive.

Per-class results remain descriptive/secondary because rare classes may occupy only a small number of components.

---

## 2026-09-25 — Cluster bootstrap is the primary inferential method
**Status:** FROZEN

**Decision:** Primary uncertainty/inference uses bootstrap resampling of the **114 connected test components**, not independent row resampling.

**Reason:** Avoid pseudo-replication from correlated rows within a hypothesis/premise component.

**Amended 2026-09-28 - REJECTED / SUPERSEDED:** The previously considered mixed-effects logistic regression with random intercept by component is not part of the C1 analysis protocol. The frozen component-cluster bootstrap is the sole prespecified inferential procedure. This removes an otherwise unspecified post-result robustness-analysis degree of freedom.

**Rejected alternative as primary:** ordinary row-level McNemar/Bowker p-values assuming all 861 rows are independent.

---

## 2026-09-25 — Row-level transition tables remain descriptive
**Status:** FROZEN

Report:
- full H-matched → D-matched transition matrix;
- label distributions;
- per-class precision/recall/F1;
- corrective vs excessive transitions;
- model self-inconsistency.

These are descriptive unless paired with the preregistered cluster-aware uncertainty procedure.

---

# I. `rag_verifier` in C1

## 2026-09-25 — Do not force `rag_verifier` onto RefNLI
**Status:** FROZEN PRINCIPLE

**Decision:** Measure applicability before treating `rag_verifier` as a baseline.

Potential descriptive quantity:

`applicability_rate = representable RefNLI items / 1143`

If applicability is very low, `rag_verifier` remains a software-reuse demonstration rather than a scientific baseline.

**Reason:** Its symbolic parser was built for a narrow family of value anchors, whereas RefNLI is general NLI.

---

# J. Next unresolved decisions

These must be resolved and frozen before any C1 model output is inspected:

1. **RESOLVED / FROZEN:** Archive and hash the verbatim Appendix A annotation-guideline source.
2. **RESOLVED / FROZEN:** Freeze the RAW -> model-instruction transformation policy and its diff.
3. **RESOLVED / FROZEN:** Review and freeze the two operational adaptations: **no skip** and **no external web search**.
4. **RESOLVED / FROZEN:** Review and freeze the **five-condition framework**: H-base, H-direct, H-matched, D-matched, D-rule.
5. **RESOLVED / FROZEN:** Freeze the exact H-matched assessment instruction and the exact D-matched intermediate-field vocabulary.
6. **RESOLVED / FROZEN:** Freeze the complete D-rule truth table, including `invalid` combinations and ignored fields by branch.
7. **RESOLVED / FROZEN:** Freeze exact output JSON schemas and the valid-only self-inconsistency denominator.
8. **RESOLVED / FROZEN:** Freeze exact decoding/backend parameters, chat-template/runtime policy, and common quantization backend.
9. **RESOLVED / FROZEN:** Freeze the exact primary endpoint, analysis populations, sensitivities, and transition decomposition.
10. **RESOLVED / FROZEN:** Freeze the component-cluster bootstrap, confidence intervals, inferential criterion, and model-family multiplicity policy.
11. **RESOLVED / FROZEN:** Freeze the four-model primary family, exact revisions, tokenizer/chat-template identities, model-specific attention implementations, runtime, and EOS/pad policy.
12. **RESOLVED / FROZEN:** Create and record the complete cryptographic prompt/protocol manifest and exact assembled user-message templates.
13. Only then run Qwen2.5-7B on the label-free development inputs for format/parsing validation.
14. **OPEN / MUST RESOLVE BEFORE TEST:** Before any test execution, all four frozen primary models must run on the label-free development set and complete their format/parsing validation; the frozen J8 empirical determinism preflight (20 lowest dev row_ids x 4 conditions x 2 executions per model) must also be completed before the one-shot test run.
15. **RESOLVED / FROZEN BEFORE ANY C1 MODEL OUTPUT:** For each model x condition on the 282-row development set, `prediction_valid < 0.90` (equivalently <=253 valid or >=29 invalid) is flagged as a very high invalid-output rate. The trigger is diagnostic only: no prompt/schema/parser/generation/backend correction and no post-hoc model exclusion are permitted on this basis. The frozen configuration is retained, the limitation is reported, and preregistered valid-only and all-row endpoints remain in force.
16. **RESOLVED / FROZEN PRE-OUTPUT:** J13 v2 explicitly amends Gemma termination semantics: native EOS `[1]` remains provenance, effective EOS is `[1, 107]`; effective EOS governs generation termination, finish_reason, terminal-EOS stripping, and decoding tests.
17. **RESOLVED / FROZEN PRE-GENERATION:** J12 manifest v3 is frozen; runner v2 was reviewed and committed at `b3ab984`; the model-free dry-run v2 passed 101/101 tests with 0 failures, verified all 33 frozen files, loaded no model weights, and performed no generation. The preserved PASS report SHA-256 is `71446dce9c45315bc69ab848fbd8417ace3d45eb3a83673215afe200bb154cff`.
18. **RESOLVED / FROZEN POST-QWEN-DEV / PRE-TEST:** J16 declares a narrowly scoped format-only development remediation after the Qwen v1 format failure. A single common schema version must be used across all models; only global schema v2 and, if needed, one final v3 are permitted. Passing requires >=95% `prediction_valid` in every condition. After the final version, failing models are excluded prospectively by this pre-test eligibility rule; the one-shot test requires at least two eligible models. Final Bonferroni M equals the number of eligible models and requires a versioned J10 v2 before test.

---
## 2026-09-28 - Operational execution rules
**Status:** FROZEN

**Decision:**
- Claude Code may be used as an execution agent for repository reconnaissance and agreed implementation tasks only after test isolation has been verified.
- Run at most one GPU model job at a time.
- Claude Code must not access, request, reconstruct, or receive the locked RefNLI full-dataset, split, manifest, gold-label, or test artifacts.

**Reason:** Reduce accidental test leakage, VRAM/resource conflicts, and uncontrolled execution while keeping methodological decisions under explicit human review.

**Scope:** These are operational and reproducibility rules, not scientific treatment conditions.

---

# K. Proposals not yet decided

The following ideas have been discussed but are **not methodological commitments** unless promoted to a dated FROZEN entry above:

- **Codex as reviewer:** possible independent technical/code review role; exact scope not yet frozen.
- **Crowdsourcing:** reserve option if future human validation becomes necessary; no protocol or platform selected.
- **AmbiFC:** possible later replication dataset.
- **VitaminC:** possible later contrastive-control dataset, conditional on an overlap audit against RefNLI.

These proposals must not be treated as already-decided study design choices.

---

# Historical note

The C1 study is motivated by earlier `rag_verifier` experiments, but its scientific evidence is kept separate from those development and post-holdout analyses.

The project report may explain that:
- symbolic-only verification confused value type with factual relation;
- direct NLI and direct LLM judging showed different failure modes;
- decomposition changed relation judgments;
- the historical net advantage over direct Qwen on Exp13 depended on the consistency rescue (**strict configuration: 35/45**);
- the blind cross-model audit identified the “recommended ≠ practical” ambiguity;
- a separate global sensitivity rule applied to all 45 cases reduced the historical net advantage from **5 cases to 1**;
- these observations motivated the cleaner human-gold C1 study.

Those statements must be presented with their correct status:
- development finding;
- official holdout result;
- post-holdout diagnostic;
- hypothesis;
- or new C1 result.


## 2026-10-05 - J8 determinism preflight frozen

**Status:** FROZEN upon commit of this entry and the inventoried artifacts.

**Decision:** Freeze the J8 empirical determinism preflight, executed once
with runner v4, commit `7e591d5`, on protocol checkpoint `b2ca7e3`,
schema v2, M = 4.

**References:**
- Runner SHA-256: `028cebdcef5378de0de7447d89346f832b58e524004dad87a1e0fbc12416133d`.
- Protocol manifest SHA-256: `cb1ab9cd3523ccd5ba532d65a3740d85f9e1213ac902f26247a175af361becd8`.
- J16 freeze SHA-256: `b0cd27bb154e1a60be94e6f3b5d50bd82471dcbf95ef1a363614b38d085b35f9`.

**Result:**
- Required J8 metric (run 1 vs run 2): 80/80 exact raw-text matches
  for every model; 20/20 in every condition.
- Prespecified supplemental metric (run 1 vs frozen J16 dev):
  80/80 exact raw-text matches for every model; 20/20 in every condition.
- Both metrics remain descriptive and non-blocking. No backend or
  configuration change was made in response to the results.
- These findings concern the fixed dev sample and evaluated environment;
  they do not guarantee determinism on all future inputs.

**Artifacts:** 34 files inventoried in
`protocol/c1_j8_determinism_preflight_freeze_manifest_v1.json`,
SHA-256 `9affa1bb051de7083894898358bdce933824d8ab872bfe029b3e758538118fc8`.
Includes global and per-model reports, both raw JSONL runs, metadata,
dry-run v4 report and 16 visual prompts. Reference dev outputs and prompt
audits remain in the J16 freeze.

**Safety:** No test access or generation, no development gold access,
accuracy, label-distribution or transition analysis. No preflight rerun
during freeze preparation.

**Next gate (J8 sections 5 and 20):** Immediately before the one-shot test,
in the test execution environment, re-render the fixed development audit
sample (20 lowest dev row_ids x 4 conditions x 4 models; 320 hashes),
without generation, and verify exact equality with the frozen J16
schema-v2 development prompt-audit hashes. Any mismatch stops generation
until investigated and explicitly resolved, subject to the frozen
protocol. The determinism preflight provides supporting evidence but
does not replace this check.


## 2026-10-05 - One descriptive NLI baseline included in C1

**Status:** DECIDED, specification pending.

**Decision:** Include one descriptive NLI baseline:
`MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli`.
The exact revision and execution configuration remain to be pinned before
baseline validation and test inference. Inclusion was decided before
the baseline development-length measurement and before any C1 test access.

The baseline is planned within the single frozen test-evaluation campaign.
It does not enter the primary J9 contrast, M = 4, or the Bonferroni family.

The frozen three-class evaluation rule remains active: exclude gold
ambiguous for the principal NLI-baseline evaluation. Any LLM comparison
must state its population, coverage and invalid-output handling explicitly.

**Next step:** tokenizer/config-only inspection and input-length measurement
on the frozen label-free development input. No weights, predictions,
gold labels or test content. The overlength-input policy remains unresolved
and must be frozen before test execution.

## 2026-10-05 - D2 group_id correspondence-check script frozen

**Status:** FROZEN upon commit of this entry and the script.

**Artifact:** `c1_group_id_correspondence_check_candidate_v2.py`
SHA-256: `bd4e251435a609e89a6132bc605dc060f5c1e8b4c54d6a83e4ffa325697f03c4`.

**Review:** Script v2 and J17 v8 received Claude PASS as candidates.
J17 v8 remains unfrozen; this commit freezes only the D2 check script
and its prespecified method before execution on real data.

**Method:** Verify the frozen dataset, split and split-manifest hashes;
verify unique row_ids covering all 1143 zero-based dataset line indices;
reconstruct connected components in memory using equal normalized
hypothesis OR equal normalized premise, with transitive closure.
Normalization is NFKC followed by whitespace collapse and stripping
via " ".join(text.split()), without lowercase or approximate matching.
Verify exact partition equivalence with group_id in both directions.

**Outcome:** PASS requires normalized partition equivalence and split
integrity: dev 282 rows / 38 groups, test 861 rows / 114 groups,
no other split values, no shared groups and no crossing components.
Raw-equality results and component statistics are diagnostic only.
On FAIL, group_id is not established for analysis; the method is not
adjusted in response to the result. Any resolution is separately recorded.

**Execution boundary:** Operator-only technical verification of locked
sources. No agent access, gold analysis, predictions, source modification
or split reassignment. Console exports only approved aggregate diagnostics.
Execution and its result remain pending.

## 2026-10-05 - D2 group_id correspondence result frozen

**Status:** FROZEN upon commit of this entry and the report.

**Evidence:** `audit/c1_group_id_correspondence_validation_v2.json`
SHA-256: `7e76ce9a3c74ffd8b4d568377347a0fff93dbd867c6594148d9856c44e04efa9`.
Claude reviewed the report content and J17 v9 candidate with PASS.

**Execution:** The operator executed the script frozen at commit `c2f0138`,
SHA-256 `bd4e251435a609e89a6132bc605dc060f5c1e8b4c54d6a83e4ffa325697f03c4`.
The report records operator console evidence, not an independent
recalculation by its writer. No check was rerun to prepare this freeze.

**Result:** PASS, exit code 0. Normalized connected components and group_id
induce exactly the same partition: 152 components and 152 groups,
with no multiple mappings and no component crossing splits.
Split integrity holds: dev 282 rows / 38 groups, test 861 rows / 114 groups,
no other split values and no shared groups.

**Decision:** group_id is established as the identifier of the frozen
connected components. Neither the split nor the J10 canonical ordering
rule is changed. Raw-equality equivalence and component statistics remain
diagnostic and do not determine the PASS.

**Safety:** Operator-only technical source reading; no gold use or export,
no predictions, source modifications or row-level information exported.

**Scope:** Freeze the result report without modifying its bytes.
Its embedded PASS_PENDING_FREEZE status records its creation-time state;
this committed decision records the subsequent freeze.
J17 remains a candidate pending closure of external storage layout
and final review.

## 2026-10-05 - J17 test-execution specification frozen

**Status:** FROZEN upon commit of this entry, the final manifest
and its six new artifacts.

**Specification:** `protocol/j17_test_execution_spec_v12.txt`
SHA-256: `9117c5e8c448c551918057b422ca6293e20baa5e3b88f031bfa93d1b63682234`.

**Freeze manifest:** `protocol/c1_j17_test_execution_freeze_manifest_v1.json`
SHA-256: `ae14874c20f74d640e2190d511dc4ed02df2d082773bc16099f95c94a7a8e216`.
It inventories six new artifacts and references two previously frozen
D2 artifacts. The draft manifest is excluded from the commit.

**Review:** J17 v12 received review PASS. Claude reviewed the freeze
inventory with PASS and requested the header and Section J status
clarifications now incorporated into the final manifest.

**Scope:** Freeze the operational specification for the single C1
test-evaluation campaign: isolated operator-only materialization,
frozen runner-v4 reuse, pre-inference rendering and encoding gates,
LLM inference followed by one descriptive NLI baseline, persistent
segmented execution, explicit interruption recovery, immutable outputs,
output-manifest commit before gold analysis, and aggregate-only exports.

**Prerequisite evidence:** D2 established group_id as the frozen connected-
component identifier. Its script was frozen before execution at c2f0138;
its PASS report was frozen unchanged at 28a3594.

**Historical headers:** The specification retains its approved CANDIDATE
header and review-stage Section J wording. This decision, the final
manifest and their commit establish the freeze without changing those bytes.

**Protocol retained:** Output schema v2, four eligible LLMs, M = 4,
J9 endpoints and J10 v2 multiplicity remain unchanged.
The NLI baseline is descriptive only and does not enter the J9 estimands,
M or the Bonferroni family.

**Safety:** No locked-source reading, predictions, gold analysis or
check reruns occurred during freeze preparation. Previously performed
operator technical checks remain explicitly documented.

**Next work:** Prepare the P0 materialization specification and the
analysis-code implementation specification before PC1. Complete PC1-PC5
in the frozen order before starting the campaign.
The J17 freeze does not authorize test execution.


## 2026-10-05 - C1 analysis implementation specification frozen

**Status:** FROZEN upon commit of this entry, the specification and manifest.

**Specification:** `protocol/c1_analysis_implementation_spec_v4.txt`
SHA-256: `4f20b797d8452e31f10f6adfb7c174616ccb5013458d8a6a549e86db38ce5077`.

**Freeze manifest:** `protocol/c1_analysis_implementation_freeze_manifest_v1.json`
SHA-256: `fb3b8e4ab790ad9e515cc45455491ad188dae945a09d1578b9c27386e2cad96b`.

**Review:** Claude reviewed v3 with PASS. V4 restores the historical v2
closure note and explicitly records its supersession in v3.
Operational sections 1-10 are unchanged from the reviewed v3.

**Scope:** Freeze the implementation specification for P8 analysis:
verified final-record selection, exact test-row populations, frozen
parser reuse, J9 estimands and transitions, J10 v2 cluster bootstrap,
J17 baseline metrics, and prespecified secondary descriptive comparisons.
Undefined values and deterministic aggregate exports are specified.

**Gold provenance:** In operator-run P8, after the output-manifest commit
and integrity checks, every test label in the frozen split must match
dataset field `label`. Missing, duplicated, invalid or mismatching labels
cause STOP before metrics. No fallback, relabelling or row omission.

**Synthetic verification:** Transition identity uses exactly 1000
synthetic datasets with seeds 0-999. Bootstrap equivalence cases and
integrity-failure tests are prespecified; verification remains pending PC3.

**Protocol retained:** Schema v2, four eligible LLMs, M = 4, J9 endpoints
and J10 v2 inference remain unchanged. Baseline and secondary comparisons
are descriptive and outside the Bonferroni family.

**Historical header:** The CANDIDATE header and review-stage closure
wording remain unchanged; this decision and the freeze commit establish
the subsequent frozen status.

**Safety:** No locked-source reading, predictions, gold analysis or
real-data check reruns occurred during freeze preparation.

**Next work:** Specify P0 before PC1 implementation, then complete
J17 PC1-PC5 in order. This freeze does not authorize test execution.


## 2026-10-08 - C1 P0 materialization specification frozen

**Status:** FROZEN upon commit of this entry, the specification,
structural evidence and freeze manifest.

**Specification:** `protocol/c1_p0_materialization_spec_v4.txt`
SHA-256: `ba55f1c5413a10c1dbb6acb75c779c6acc4cf019dca3581bf3e1e47913b31e38`.

**Structural evidence:** `audit/c1_split_structure_recon_validation_v2.json`
SHA-256: `9bec69974a3b892a74a62e5f8fc31ea11596e601ce81c7226843755e0030dfe7`.

**Freeze manifest:** `protocol/c1_p0_materialization_freeze_manifest_v1.json`
SHA-256: `8bd5794230f39491f39b1ef61d0cc1157c0560cf0627e32424204c993034443f`.

**Review:** Claude gave unconditional PASS to P0 v4 and PASS to the
structural report as transcribed operator evidence.

**Scope:** Freeze the separate operator-run materializer contract:
source identity, frozen split selection, label-free projection, exact
R30-compatible serialization, pre-write validation, binary persistence,
read-back verification and completion report. Empty strings are preserved
and counted; no row is filtered or repaired.

**Shared PC5 interface:** Section 2a is the common schema for the PC5
builder and consumers. PC1 implementation contracts for the builder,
runner and analysis must cite it. Direct consumers validate that schema;
this citation does not require the analysis to add a new PC5 parsing step.
Frozen J17 and analysis-specification bytes remain unchanged.

**Identity and isolation:** Isolated Python launch is mandatory.
Read-only Git checks use --no-optional-locks. All PC5 artifacts must be
tracked and match both working-tree and HEAD-blob identities.
The structural report is a mandatory PC5 reference.

**Diagnostics:** Optional stack-location diagnostics are excluded.
P0 logs only the specified safe stage/type and identity metadata;
raw exception messages, tracebacks and source contents are not retained.

**Evidence limit:** The structural report records previously supplied
console evidence, not a rerun or independent recalculation. It establishes
manifest field paths and types, not their unseen scalar values. A mismatch
in the prescribed count checks causes STOP before output initialization.

**Historical status:** Preserve the approved CANDIDATE header and the
report's EVIDENCE_PENDING_FREEZE status without changing their bytes.
This decision and its commit establish the subsequent frozen status.

**Safety:** No locked-source reading, check reruns, predictions or gold
analysis occurred during freeze preparation.

**Next work:** PC1 implementation and synthetic verification, followed by
PC2-PC5 in the frozen J17 order. This freeze does not authorize P0 or test
inference.

## 2026-10-08 - C1 P0 pre-validation implementation checkpoint

**Status:** STATIC REVIEW PASS; functional validation pending.

**Review:** Claude reviewed candidate revision 3 with static PASS.
Fixtures and expected hashes were reviewed before execution under P0
section 7. No functional PASS or completion of PC1 is asserted.

**Artifacts and SHA-256:**
- `c1_p0_materialize_test_inputs_v1.py`
  `5d71ed8005c2e43900a0f6cc642af4cfad60a0af4e3ee4cfd647ebfbe7a1cf85`
- `c1_p0_synthetic_tests_v1.py`
  `9982fc80f8f0769a584ee2f7014b415a736bf266bf788b48c8b657141a91be1e`
- `protocol/c1_p0_synthetic_fixture_contract_v1.json`
  `a131b88e847ad0a7d14a5e8e8d4d6e7ddd8674cc4e42a24e94ae31348859b232`
- `protocol/c1_pc5_builder_implementation_contract_v1.md`
  `ac8a5add8bd8030f2c00655b4e69c1c3e07808a795c20755fd85fa3eab711f22`
- `protocol/c1_p0_materialization_report_schema_v1.json`
  `6c8c386adceb5db89b25582df33fb1e1d9dcfea00c74b5a275e9260f6be10e50`
- `protocol/c1_downstream_p0_reader_contract_v1.md`
  `023b72ecaf1f31764f33f9b6315dff9567fa62af6b9edec9afafb91aab982144`

**Identity:** Local candidate hashes match reviewed identities.
All six files have text/eol=lf attributes. The analysis specification
blob at af151d6 matches its frozen SHA-256.

**Next step:** Commit this checkpoint before operator execution of the
synthetic harness on the target Windows/Python environment, with its
report outside the repository. Failures or skips prevent complete
validation; any correction receives a new review and checkpoint.

**Boundary:** No production P0, locked-source reading, predictions or
gold analysis is authorized by this checkpoint. Other PC1 components
and J17 PC2-PC5 remain outstanding.

## 2026-10-08 - P0 complementary 8.3 verification checkpoint

**Status:** STATIC REVIEW PASS; complementary execution pending.

**Review:** Claude gave static PASS to candidate revision 2 of the
script, method and builder contract v2 before execution.

**Artifacts and SHA-256:**
- `c1_p0_existing_8dot3_check_candidate_v1.py`
  `4b936425ddee16fbe1fbde9d7ac2576e58e5323a50db6ed42880b2e0aeb6495d`
- `protocol/c1_p0_existing_8dot3_method_candidate_v1.md`
  `ddda1c8462281ede2da5d50ac64ffbf409247644d91baf9e8fce98a95ed37324`
- `protocol/c1_pc5_builder_implementation_contract_v2.md`
  `62447705c0f0cb1e840b1d01fee0e612d4f18724369ee185d9a5e5bca6979338`

**Original evidence:** Operator checkpoint 623f7c3 confirmed.
The original report remains unchanged, SHA-256
`751f600bb3d731e9b9b0204135dccf71270071c06aacd70a5e2fe013f9a9eeb1`:
30 tests passed, zero failures/errors, one short-name alias skip.

**Prespecified method:** Verify tool, original report, runtime and
gitattributes identities. Resolve long forms with GetLongPathNameW,
then short forms with GetShortPathNameW on six fixed directory slots.
Test the verified tool's pathname functions, including swapcase.
No directory enumeration or volume-configuration changes.

**Outcomes:** ALIAS_CASE_VERIFIED requires at least one real alias and
all assertions passing. FAILED blocks closure. NO_ALIAS_AVAILABLE
does not waive the gap and requires a separate reviewed decision.
API and prerequisite errors remain technical STOP.
The original report is not replaced or relabelled.

**PC5 interface:** Complementary script is code; method and active
builder v2 are specifications; P0 validation reports and gitattributes
are references. Builder v1 remains historical and is excluded from
the active PC5 inventory. These reports do not replace PC3 evidence.

**Boundary:** Function-level verification only. No production P0,
locked-source reading, predictions or gold analysis. No complete
functional PASS or completion of PC1 is asserted.

## 2026-10-08 - C1 P0 component validation and code frozen

**Status:** FROZEN upon commit of this entry and its three evidence files.

**Review:** Claude gave PASS to the combined decision v2 after verifying
both operator reports. No tests were rerun to prepare this freeze.

**Combined decision:**
`protocol/c1_p0_combined_validation_decision_candidate_v2.md`
SHA-256: `e935f955cdb2f2b81e590b5ffbc7c2f92772e0f774cecc0f1c53f9e441d3c907`.

**Original synthetic evidence:**
`audit/c1_p0_pc1_synthetic_validation_candidate_v1.json`
SHA-256: `751f600bb3d731e9b9b0204135dccf71270071c06aacd70a5e2fe013f9a9eeb1`.
31 tests: 30 passed, zero failures/errors, one short-name alias skip.
The incomplete status, suite_pass false and skipped test remain unchanged.

**Complementary evidence:**
`audit/c1_p0_existing_8dot3_validation_v1.json`
SHA-256: `f042a459087d4a51a0a12c6e70798a9d8e5c1b0b50ce3c76a114488339f00b89`.
ALIAS_CASE_VERIFIED: three real alias pairs passed five primary and
five swapcase assertions each. Exit code 0 was reported by the operator.
Tool, runtime and gitattributes identities match the original report.

**Decision:** Accept the combined evidence as sufficient to close the
PC1 synthetic-validation gap for existing 8.3 aliases in the P0 tool's
pathname functions on the recorded Windows/Python environment.
End-to-end short-name materialization remains untested.
Neither report is replaced, relabelled or presented as a 31/31 PASS.

**Code scope:** Freeze the unchanged P0 tool, harness, fixture contract,
report schema and downstream reader contract checkpointed at 623f7c3,
and the complementary script, method and active builder contract v2
checkpointed at c94ab01. Their exact identities are recorded in the
preceding checkpoint entries. Builder v1 remains historical.

**Path limits:** The project has an existing short-name alias; this does
not establish current volume policy. Source-parent and campaign-parent
paths were not examined. All frozen production path gates remain required;
uncertain containment causes STOP. No new fallback procedure is adopted.

**PC5:** Both reports and this decision are references; complementary
script is code and its method is a specification. These reports cannot
replace the analysis verification report required for PC3.

**Historical status:** Preserve all approved candidate headers and report
statuses. This entry and its commit establish the subsequent freeze.

**Boundary:** No real-source materialization, locked-source reading,
predictions or gold analysis occurred during this freeze preparation.
This component freeze does not complete PC1 or authorize production P0.
Remaining PC1 components and J17 PC2-PC5 are still required.

## 2026-10-08 - C1 analysis architecture and external wire contract frozen

**Status:** FROZEN upon commit of this entry, both documents and manifest.

**Review:** Claude gave PASS to external wire contract v6 and
analysis architecture v7. Approved document bytes remain unchanged.

**Wire contract:** `protocol/c1_analysis_external_artifact_contract_v6.md`
SHA-256: `d8e0fe3d9442af5216c94c32013c0ee55dce7923b5716b1ef0adb1ca2f218ef6`.

**Architecture:** `protocol/c1_analysis_architecture_v7.md`
SHA-256: `350f478c12158ec3ba876fb3b3e3d5fcf1d9b584c03522023e49b0354765fdca`.

**Manifest:** `protocol/c1_analysis_architecture_wire_freeze_manifest_v1.json`
SHA-256: `5bfbd8e7643ccdb0b03830148a882774e82e410784856a56534d98ed154d6da6`.

**Scope:** Freeze the three-file analysis architecture and shared
external-artifact contract for the test runner, P6 builder and P8 analysis.
Frozen J17, analysis specification, P0 specification and runner-v4 bytes
remain unchanged. Their references are inventoried in the manifest.

**Environment:** The reference schema and actual operator-captured
Python/NumPy identity remain pending before code freeze. No runtime values
are inferred or established by this document freeze.

**Runner dependency O1:** The runner implementation contract must fix
the total ordering of metadata, gates, gate_report, G5 verification,
decision/recovery events and the first START, with fault-injection tests.
This entry does not choose that ordering.

**Next work:** Reviewed environment schema and capture script; numerical
result contract and enumerated fixtures; runner and P6 builder contracts.
These dependencies remain required before their implementation freezes.

**Historical headers:** Preserve the approved CANDIDATE headers.
This entry, the manifest and their commit establish the frozen status.

**Boundary:** No locked-source reading, predictions, gold analysis or
candidate execution occurred during this freeze preparation.
This freezes documents only, does not complete PC1 and does not authorize
production P0, test inference or P8.

## 2026-10-08 - C1 execution environment capture checkpoint

**Status:** STATIC REVIEW PASS; two operator captures pending.

**Review:** Claude gave static PASS to the unchanged schema and script,
and PASS to capture method v2. No actual environment pin is established.

**Artifacts and SHA-256:**
- `c1_capture_execution_environment_candidate_v1.py`
  `c12ed90d6890935a9957c73516e0cc22f58a3759b52959c6433df68a35bbe458`
- `protocol/c1_execution_environment_reference_schema_v1.json`
  `adc4d7708cf5df785bddd1a5120e9d3f04399289bbcf81b4ba117c2c60c2d2ac`
- `protocol/c1_execution_environment_capture_method_v2.md`
  `fd3e3eb759d731e2580dc6801ce8d24f786382c056b22a659f31de4855329b50`

**Copy identity:** The reviewed method candidate is copied byte-identically
under the active repository name above. The script retains its candidate
filename. Schema and script bytes are unchanged from their reviewed v1.

**Prerequisites:** Wire v6 and architecture v7 were frozen at a67a7fa.
The operator verified reviewed local hashes and text/eol=lf attributes
and LF bytes for the three artifacts and both frozen source documents.
Staged and committed byte identities remain required before capture.

**Authorized capture scope:** After this checkpoint commit, perform exactly
two independent launches with python -I -B using the same intended
runner/PC3/P8 interpreter and unchanged environment. Each writes the fixed
candidate filename exclusively in a different existing external temporary
directory, outside repository, locked-source and campaign areas.
No package installation, update or removal is part of this procedure.

**Comparison:** Require two exit codes 0, identical complete bytes and
identical SHA-256 values. Preserve and submit both complete references,
hashes, comparison result and operator-reported exit codes for review.
A failure or disagreement stops the procedure; no automatic third launch,
selection of one result, normalization or silent repinning is authorized.

**Comparison evidence:** After successful captures, prepare only the
prespecified report fields in UTF-8 without BOM, sorted keys, indent=2,
ensure_ascii=true, allow_nan=false and one final LF. No paths or timestamps.
It is operator evidence, not an independent rerun, and requires review
before its commit. Capture provenance and active PC5 inventory follow
method v2; the historical method v1 is not active.

**Boundary:** No capture has occurred during checkpoint preparation.
This checkpoint does not freeze actual environment values, complete PC1,
or authorize locked-source reading, production P0, predictions or P8.

## 2026-10-08 - C1 execution environment reference frozen

**Status:** FROZEN upon commit of this entry and the three new reference
and evidence files. Capture script, schema and method identities are
retained unchanged from checkpoint f30457f.

**Review:** Claude gave PASS to both complete captures and subsequently
to the comparison report. No capture was rerun for freeze preparation.

**Environment identity:** environment_sha256 is
`8feacb2e84e207bb5a6a19271ba0571038402be49fc83c66afbc069d460b1841`.

**Runtime:** CPython;
sys.version `3.14.4 (tags/v3.14.4:23116f9, Apr  7 2026, 14:10:54) [MSC v.1944 64 bit (AMD64)]`;
NumPy `2.5.2`;
os_name `nt`;
platform_system `Windows`;
platform_release `11`;
platform_version `10.0.26200`;
platform_machine `AMD64`;
pointer_bits `64`.
All nine fields are compared exactly under the reviewed method.

**Evidence:** Two independent captures produced identical complete bytes:
935 bytes each. Both exit codes 0 are operator-reported.
Claude independently checked the supplied files and their byte identity.
The comparison report is transcribed operator console evidence.
The failed shell-quoting comparison did not execute its Python body;
the corrected read-only comparison succeeded. No third capture occurred.

**Required future PC5 inventory:**
- `protocol/c1_execution_environment_reference_v1.json` (reference)
  SHA-256: `8feacb2e84e207bb5a6a19271ba0571038402be49fc83c66afbc069d460b1841`
- `protocol/c1_execution_environment_reference_schema_v1.json` (reference)
  SHA-256: `adc4d7708cf5df785bddd1a5120e9d3f04399289bbcf81b4ba117c2c60c2d2ac`
- `c1_capture_execution_environment_candidate_v1.py` (code)
  SHA-256: `c12ed90d6890935a9957c73516e0cc22f58a3759b52959c6433df68a35bbe458`
- `protocol/c1_execution_environment_capture_method_v2.md` (specification)
  SHA-256: `fd3e3eb759d731e2580dc6801ce8d24f786382c056b22a659f31de4855329b50`
- `audit/c1_execution_environment_repeat_capture_v1.json` (reference)
  SHA-256: `8feacb2e84e207bb5a6a19271ba0571038402be49fc83c66afbc069d460b1841`
- `audit/c1_execution_environment_capture_validation_v1.json` (reference)
  SHA-256: `4a1a5448b2d2966c328c3d64654a582c8ccb352d3ee7ce5c756874a78e4466c5`

This records the required inventory; it does not create or freeze PC5.
The historical method v1 is not the active specification.

**Scope:** Freeze the approved environment reference, repeat-capture
evidence and comparison report unchanged, and establish the unchanged
reviewed capture script, schema and method as their frozen provenance.

**Runtime discipline:** Runner preallocation, PC3 and P8 must verify the
prescribed exact runtime fields and authoritative reference identity.
No Python, NumPy or Windows-build change between campaign start and P8
may be silently accepted or repinned. Any mismatch causes STOP.
P8 obtains the expected reference hash from the P7-sealed manifest and
checks the reference blob at P7, without parsing PC5.

**Limits:** The pin does not establish inference-package, tokenizer,
template, BLAS or hardware identities, numerical correctness or future
platform stability. Those dependencies and synthetic checks remain pending.

**Historical status:** Preserve ENVIRONMENT_REFERENCE_CANDIDATE and
TWO_CAPTURES_IDENTICAL_PENDING_FREEZE in the approved files.
This entry and its commit establish their subsequent frozen status.

**Boundary:** No locked-source reading, predictions, gold analysis or
new capture occurred during freeze preparation. This freeze does not
complete PC1 or authorize production P0, test inference or P8.

## 2026-10-08 - C1 numerical result contract and fixtures frozen

**Status:** FROZEN upon commit of this entry and the four approved artifacts.

**Review:** Claude gave static PASS to numerical contract v2, fixture v2,
result schema v1 and golden payload v1. Independent checks covered the
prescribed fixture answers, matrix rows, schema and assembled payload.
This is specification review, not functional module validation or PC3.

**Artifacts and SHA-256:**
- `protocol/c1_analysis_numeric_result_contract_v2.md`
  SHA-256: `5ed91bbb7bdae9da37e2a4e7e997e708dbb40bc4cc2e08790f47caeeb42b0e76`
- `protocol/c1_analysis_numeric_fixture_contract_v2.json`
  SHA-256: `d27e45e583b9dca540ca32c0668ab7a9c58a2ef24b351ea5cd4482d921e47ca9`
- `protocol/c1_analysis_numeric_result_schema_v1.json`
  SHA-256: `51147b96fc081c51ca7a07bb2160b454b70e9794b9b2e6d0682760cd42bcf485`
- `protocol/c1_analysis_numeric_golden_payload_v1.json`
  SHA-256: `edb584c8f744f858d3be94beb2a6554fd961c0a346199a0f464273423edf481a`

**Scope:** Freeze exact numerical reporting structures, populations,
rational/count evidence, undefined reasons and precedence, matrix orders,
interval rules, prespecified synthetic inputs and expected answers.
Approved candidate headers and statuses remain unchanged.

**Correction history:** V1's interpolation literal confused a decimal rank
literal with the actual binary64 product. V2 corrects the expected value
to 0.9750000000001364. This author error was found during static review,
before candidate or PC3 execution; no failed run is relabelled.

**Existing dependencies:** Architecture v7 and wire v6 remain frozen at
a67a7fa. The environment reference remains frozen at 7caee5d, SHA-256
8feacb2e84e207bb5a6a19271ba0571038402be49fc83c66afbc069d460b1841.
Frozen J17, analysis specification and bootstrap matrix remain unchanged.
Reference copies, the matrix and review diff are not new freeze artifacts.

**Required harness additions before its freeze:**
1. A separately reviewed inactive-field case with a branch observed=0,
   retaining both branch/field pairs and testing zero_population.
2. A separately reviewed assembled case with different models, unordered
   model input and at least one identifiable undefined result block.
3. Semantic validation and negative cases beyond JSON Schema: model and
   condition order, true integer types, reduced exact fractions, value
   equality to float(exact), ordered interval bounds and count consistency.
4. Include bootstrap_fixture_matrix_row in the harness STOP vocabulary.
   Write and independently review the 1000-seed per-row oracle before
   harness freeze; it must not call production population/transition helpers.

These additions are required future harness deliverables. They do not
modify the four frozen artifacts or claim that the existing golden payload
covers those additional cases. Their new identities require review.

**Verification limits:** Claude's quantile check used NumPy 2.5.3;
formal PC3 must use the frozen operator pin, NumPy 2.5.2.
Neither the 1000-seed candidate harness nor the analysis module has been
executed. Toy fixtures and interval stubs cannot satisfy production
861-row/114-component integrity or replace the frozen bootstrap matrix.

**Next work:** Runner implementation contract, including total event/gate
ordering and P1/P2/P3/E3 schemas; P6 builder contract; complete I/O and
harness contracts. Numeric implementation follows its frozen requirements.
Formal PC2-PC5 and the campaign remain subject to J17's frozen order.

**Boundary:** No locked-source reading, predictions, gold analysis or
new candidate execution occurred during this freeze preparation.
This specification freeze does not complete PC1 or authorize production
P0, test inference, real-data P8 or a formal PC3 execution.

## 2026-10-08 - C1 test-runner implementation specifications frozen

**Status:** FROZEN upon commit of this entry and the five approved artifacts.

**Review:** Claude gave static PASS to runner specification v3 and to the
limited v4 delta. This is specification review only, not functional runner
validation, PC3 or PC4 evidence. No candidate was executed for this freeze.

**Artifacts and SHA-256:**
- `protocol/c1_test_runner_implementation_contract_v4.md`
  SHA-256: `93a750230e26fba9196599cbf50e77478d97a8eebfbc33d788216bfdfa5a7a8e`
- `protocol/c1_test_runner_gate_payload_schema_candidate_v3.json`
  SHA-256: `28b3c9ef2f806e2184925ed7f1bd73561f5dd654028ed7b229efcde8da528135`
- `protocol/c1_test_runner_post_load_configuration_schema_candidate_v3.json`
  SHA-256: `185c9dc719d2161903a097fefec302ec7f2359a1177982f1313dddf3ac6a005f`
- `protocol/c1_test_runner_ordering_fixture_contract_candidate_v3.json`
  SHA-256: `f431c49f76d5a2d7305a28e50fefe15c43db8c33d273dde608c35b00c24c2b98`
- `protocol/c1_test_runner_gate_payload_fixture_contract_candidate_v3.json`
  SHA-256: `1b905e8fa424e2ef1c499efaa69fe21800c1990a954f9855d52744d22309eb63`

**Scope:** Freeze the runner implementation contract v4, gate schema v3,
post-load schema v3, ordering fixture v3 and payload fixture v3.
Preserve approved candidate headers and statuses, exact file bytes and
the candidate filenames used by schema references.
The 77 ordering cases and 39 payload vectors are prespecified expectations,
not an executed test report.

**Ordering and policy:** Preserve the reviewed O1 sequence and phase barrier.
Artifact decisions precede G5; recompute decisions follow G5 and their
model's verified post-load report, immediately before their own START.
Valid row stop_campaign is recorded immediately after G5, before recoveries,
model loading or inference, using operator_stop_campaign.
The orphan decision/START limitation and conservative second-recomputation
policy Y remain explicit; neither is presented as a frozen-wire prohibition.

**Identity and types:** Both report families require exact integer types
and full-match SHA-256 identities of exactly 64 lowercase hexadecimal
characters. Post-load filenames and model identifiers follow the reviewed
lexical, frozen-identity and filesystem gates. Pre-G5 row_decision_scope
STOP does not certify the scanned events or establish new authority.

**Required semantic addition before code freeze:** For a failed gate payload,
reason must equal one of the reviewed 38 controlled STOP names exactly.
For a passed payload, reason remains null. No trimming, case conversion,
trailing LF/CR or other normalization is allowed. Add separately reviewed
negative vectors for unknown and newline-suffixed reasons before harness
freeze. This future requirement does not alter these five approved files.

**Open dependencies:** R1 actual development-runtime/configuration bindings,
starting with reconciliation of development Python against the frozen
3.14.4 environment pin; R2 Windows directory-durability implementation;
PC2/B6 reference producer contract; P6 inspector/builder and I/O integration.
No actual compatibility or durability capability is inferred here.

**PC5:** These five artifacts are required specifications in the future
reviewed inventory. This entry neither creates nor freezes PC5.
Frozen J17, wire v6, architecture v7, environment and numerical artifacts
remain unchanged. Review diffs and reference copies are not freeze targets.

**Next work:** Resolve the R1 evidence bindings, then complete the remaining
durability, PC2 producer and P6/I/O contracts before their code freezes.

**Boundary:** No locked-source reading, real test-input reading, predictions,
gold analysis or candidate execution occurred during freeze preparation.
This document freeze does not complete PC1 or authorize production P0,
test inference, PC3, PC4 or P8.

## 2026-10-08 - C1 runner R1 evidence bindings frozen

**Status:** FROZEN upon commit of this entry and the two approved artifacts.

**Review:** Claude gave static PASS to R1 v1 and to the contract-only v2
delta. This is specification review, not functional runner validation or
proof that the campaign machine satisfies the runtime requirements.

**Artifacts and SHA-256:**
- `protocol/c1_test_runner_r1_binding_contract_v2.md`
  SHA-256: `b6f9d6101b3008e03c30e5f6fd4e559b372dd9f9bae7b704415c18accc80748b`
- `protocol/c1_test_runner_r1_binding_table_candidate_v1.json`
  SHA-256: `bbe5f5527a1676856a885d053147298ce1268867cc1167bdd7241406b15c2c30`

**Copy identity:** The approved contract candidate is copied byte-identically
under the active repository name above. The table retains its candidate
filename. Approved headers and statuses remain unchanged.

**Scope:** Freeze the R1 LLM evidence bindings: 19 source identities,
135 runtime bindings, nine environment bindings and four complete
12-key R23 backend-metadata configuration objects with canonical hashes.
Source paths, JSON pointers, exact types, observation APIs and model/phase
applicability are prescribed. Baseline configuration remains DEFERRED_PC2.

**Verified historical consistency:** The nine runtime-bearing documents
agree on all 14 runtime fields; R14 corroborates its nine recorded fields.
All ten short Python values are 3.14.4, consistent with the prefix of the
frozen full sys.version. Historical full sys.version was not recorded and
is not reconstructed or claimed. Development/preflight backend pairs and
dry-run effective-generation configurations agree for all four models.
Gemma native EOS 1 versus effective [1,107] is an existing frozen exception.

**Configuration rule:** Use the complete metadata returned as the third
result of verified R23.load_model. Exact built-in types are required before
serialization. Tuples, non-string keys and subclasses cause controlled STOP;
no conversion or normalization may manufacture agreement.
The hash scope does not claim every internal model attribute.

**Required future checks:** Implement and independently review the
prescribed synthetic and instrumented tests before affected code/harness
freeze. A separately reviewed model-free runtime check on the intended
campaign machine is required before P4; campaign P1 remains mandatory.
No such check or capability probe is authorized by this freeze preparation.

**Post-load preparation note:** A trial load without generation, inspection
of the third return value's exact types and subsequent weight release is a
proposal for the future pre-P4 procedure or P6/I/O contract. Its scope,
ordering, evidence and execution require separate review. It is not adopted
or executed by this entry. The model-free runtime check cannot establish
the types of an actual loaded-model return value.

**Limits:** R23 observes the driver through PATH-selected nvidia-smi and its
first output line; multi-GPU device correspondence and absolute executable
identity are not established. The seed field is a declared constant, not
proof of RNG state; setup calls and ordering require instrumented tests.

**Cross-component dependency:** Exact equality of failed gate reason with
the reviewed 38-name STOP vocabulary, without normalization, must enter a
reviewed P6/I/O contract or runner-contract revision with negative vectors
before affected code/harness freeze. R1 PASS alone does not satisfy this.
Runner specification v4 frozen at a30b8a1 remains unchanged.

**PC5:** Both artifacts are required specifications in the future reviewed
inventory. Reference copies, prior versions, review notes and diffs are not
new freeze targets. This entry does not create or freeze PC5.

**Open work:** R2 Windows directory durability, PC2/B6 producer and baseline
bindings, P6 inspector/builder and I/O integration. Current-machine runtime
compatibility and in-memory loaded-model types remain unverified.

**Boundary:** No locked-source reading, real test-input reading, model
loading, predictions, gold analysis or candidate execution occurred during
freeze preparation. This specification freeze does not complete PC1 or
authorize production P0, test inference, PC3, PC4 or P8.

## 2026-12-26 - C1 execution amendment v1 frozen

**Status:** FROZEN upon commit of this entry and the amendment.

**Decision:** Keep immutable segments, but replace the event, decision and
atomic-closure machinery of J17 Section G with one verified record per row and
recorded continuation. Allow P5 to start in a new process. Re-pin the execution
environment. Do not adopt R2.

**Artifact:** `protocol/c1_execution_amendment_v1.md`
SHA-256: `a9eba56dde8f95e2f4bc7fa8dbe9b819c01162616d51c48242b7d2487494a0be`.

**Timing:** Adopted after development generation and before the test.
Operator confirmation, given on 2026-12-26: no C1 model or baseline output has
been produced on RefNLI test rows, and no test gold has been used.

**Reason:** J17 G1.5 requires a directory fsync with no accepted Windows
implementation. The frozen P0 specification v4 already does not require it on
Windows. The guarantee concerns file survival after power loss, not the
estimands. Windows and the NVIDIA driver also changed after development.

**Unchanged:** Prompts, output schema v2, parser, D-rule, four models, M = 4,
split, J9 estimands, J10 v2 inference, descriptive NLI baseline, single
operator-run evaluation, output-manifest commit before gold analysis and
aggregate-only export. All frozen files remain byte-identical.

**Superseded:** Only the clauses listed in section 9 of the amendment.

**Accepted limit.** After a system or unknown interruption, confirmed rows or
whole segments may be lost undetectably. File-derived counts may understate
repetitions. Sections 6 and 12 require explicit review of suspected loss and
disclosure of residual uncertainty.

**R2:** The 386 synthetic cases and related candidates are archived unchanged,
not adopted, and support no result or claim.

**Rejected alternatives:**
- complete R2 before the test: further infrastructure work with no effect on
  the estimands;
- restore driver 592.01: the Windows version would still differ;
- block the test if repeated development outputs differ from October: this
  would add a rule stricter than the frozen J8 policy.

**Review:** Independent review by Codex. Round 1: FAIL on revision 1. Round 2:
FAIL on revision 2, scientific design unchanged, with exact replacement texts,
incorporated in revision 3. Closure
check limited to those corrections: CLOSED. After it, only the status and
approval wording at the top of the amendment was updated.

**Boundary:** No model execution, test access or gold analysis occurred while
preparing this entry. It does not complete PC1 or authorize the campaign.

## 2026-12-26 - C1 execution amendment v1: update suspension replaced

**Status:** FROZEN upon commit of this entry.

**Decision:** The operator does not suspend Windows or driver updates for the
whole period from the environment capture to the end of P8. This entry replaces
only the sentence "Windows and driver updates are suspended from the capture
until P8 ends" in section 8 of `protocol/c1_execution_amendment_v1.md`. It also
fixes how "No updates between campaign start and P8" in section 5 of
`protocol/c1_execution_environment_capture_method_v2.md` is read: no pinned
value may change, and an automatic update that leaves every pinned value
unchanged is accepted and recorded. No frozen file is edited.

**Replacement rule:**
- Every existing exact environment check is retained: before each segment, at
  PC3 and at P8, and the driver check at P1. A mismatch still causes STOP.
- After a mismatch nothing continues automatically. Before the campaign starts,
  the affected evidence of section 8 is repeated and frozen again. After it has
  started, a separate reviewed decision is required, and completed rows are
  never regenerated.
- From campaign start to the end of P8 the operator does not deliberately
  install Windows, driver, Python or package updates. An automatic restart that
  stops P4 or P5 is recorded as a `system` interruption.
- The operator records the full Windows build, including the update revision,
  and the driver version at the capture, at each P4 or P5 launch and at P8.

**Reason:** On 2026-12-26 the operator decided not to pause updates.
Exact checks, not the suspension, detect a change in the pinned values.

**Accepted limit:** Monthly Windows updates may leave `platform_version`
unchanged and therefore pass the checks. The recorded update revisions make such
changes visible, and any difference is disclosed in the report.

**Unchanged:** All scientific definitions, pins, checks and other clauses of the
amendment. No model execution, test access or gold analysis occurred.

## 2026-12-26 - C1 execution environment reference v2 frozen

**Status:** FROZEN upon commit of this entry and the three new files. It
completes step 1 of section 8 of C1 execution amendment v1.

**Environment identity:** the active environment_sha256 is
`d4d0538e591f95a818cf0f425498ba711dc2af9bf5e5127b591810a17c62bdc8`.
It replaces reference v1
(`8feacb2e84e207bb5a6a19271ba0571038402be49fc83c66afbc069d460b1841`),
which remains unchanged as history.

**Change from v1:** only `platform_version`, from `10.0.26200` to
`10.0.26300`. The other eight runtime fields and all capture identities are
equal, including Python 3.14.4 and NumPy 2.5.2.

**Evidence:** Two independent captures with the unchanged frozen script, schema
and method produced identical complete bytes, 935 bytes each. Both exit codes 0
are operator-reported. Claude checked both files, their byte identity and their
values. No third capture was made.

**Recorded versions at capture:** full Windows build `26300.10251`; NVIDIA
driver `616.56`. They are recorded under the update rule of 2026-12-26 and are
not part of the reference.

**Files:**
- `protocol/c1_execution_environment_reference_v2.json`
  SHA-256: `d4d0538e591f95a818cf0f425498ba711dc2af9bf5e5127b591810a17c62bdc8`
- `audit/c1_execution_environment_repeat_capture_v2.json`
  SHA-256: `d4d0538e591f95a818cf0f425498ba711dc2af9bf5e5127b591810a17c62bdc8`
- `audit/c1_execution_environment_capture_validation_v2.json`
  SHA-256: `fc710b896a9c1335071748b13142979c32ba0e6bff29c8e4347b528a01885457`

All three enter the PC5 inventory as `reference`, with the unchanged schema,
script and method. The CANDIDATE and PENDING_FREEZE values inside the files are
historical; this entry and its commit establish their frozen status.

**Limits:** The reference does not pin the driver, the inference packages or
hardware. Those are covered by the remaining steps of section 8. It proves
neither numerical correctness nor future platform stability.

**Boundary:** No model execution, test access or gold analysis occurred. This
freeze does not complete PC1 or authorize the campaign.

## 2026-12-26 - C1 P0 synthetic validation repeated on Windows 10.0.26300

**Status:** FROZEN upon commit of this entry and the new report. It completes
step 2 of section 8 of C1 execution amendment v1.

**Result:** 31 tests, 31 passed, zero failures, errors or skips. Exit code 0 is
operator-reported. Claude checked the report.

**Report:** `audit/c1_p0_pc1_synthetic_validation_v2.json`
SHA-256: `7a2f38165cd84ead295af939fb062b4e9b58a665730e3620b0625b6df97ad989`.

**Identities:** The P0 tool, harness, fixture contract, `.gitattributes`,
`core.autocrlf` and Python version equal those of the 2026-10-08 report. Only
the platform changed, from `Windows-11-10.0.26200-SP0` to
`Windows-11-10.0.26300-SP0`.

**Short-name case:** In October this test was skipped because the temporary
directory had no short-name form. For this single run, before execution, the
operator was asked to set TEMP and TMP to a directory under a parent with an
existing 8.3 alias. The unchanged harness then ran the test, and it passed. The
frozen complementary 8.3 script was not run: it is bound to the October report
and platform.

**Relation to October evidence:** The October reports and combined decision
remain unchanged as history. The new report is the current target-environment
evidence and enters the PC5 inventory as `reference`.

**Limits:** Fabricated data only. End-to-end materialization through a
short-name path remains untested. The report does not authorize production P0.

**Boundary:** No real-source materialization, model execution, test access or
gold analysis occurred. PC1 remains incomplete.

## 2026-12-26 - C1 J8 determinism preflight repeated on the campaign environment

**Status:** FROZEN upon commit of this entry, the manifest and its 34 files. It
completes step 3 of section 8 of C1 execution amendment v1. The October
preflight remains frozen and unchanged.

**Execution:** One dry run and one preflight with unmodified runner v4, launched
by the operator from commit `f49f3ce` in new output directories. Exit codes 0
are operator-reported. Full Windows build `26300.10251`; NVIDIA driver `616.56`.
An unrelated CPU job was observed running on the machine during generation.

**Dry run:** 101 of 101 checks passed. The 16 visual prompts are byte-identical
to October.

**Result, out of 80 comparisons per model:**

| Model | Run 1 vs run 2 | Run 1 vs frozen development outputs |
| --- | --- | --- |
| Qwen2.5-7B-Instruct | 80/80 (100%) | 80/80 (100%) |
| Llama-3.1-8B-Instruct | 80/80 (100%) | 80/80 (100%) |
| Gemma-2-9B-it | 80/80 (100%) | 80/80 (100%) |
| Mistral-7B-Instruct-v0.3 | 80/80 (100%) | 80/80 (100%) |

All 320 rendered-prompt hashes matched the frozen audit. Both output
comparisons are descriptive and non-blocking. No setting was changed.

**Configuration:** For each model the complete run metadata equals October in
every key, type and value except `/model_backend/model_runtime/gpu_driver`,
from `592.01` to `616.56`. The driver is the same for all four models.

**Manifest:** `protocol/c1_j8_determinism_preflight_repeat_freeze_manifest_v1.json`
SHA-256: `7b9bbf9774a8dd232f390a0701b686536a3071bd55ea84507c833f62da81e2ce`.

**Metadata sources for binding table v2:**
- `results/c1_j8_determinism_preflight_v4_repeat_v1/qwen2.5_7b_instruct/determinism_run_metadata.json`
  SHA-256: `fda559eea21161c8a548f8d38e441ec6a3c2f0fd794b631900500c6f7e1199e9`
- `results/c1_j8_determinism_preflight_v4_repeat_v1/llama3.1_8b_instruct/determinism_run_metadata.json`
  SHA-256: `49a24342b2be65ed878d00a902806516f1262ed62e780ceb420bde916d7152f0`
- `results/c1_j8_determinism_preflight_v4_repeat_v1/gemma2_9b_it/determinism_run_metadata.json`
  SHA-256: `5bd476485227b6c252ea596a282e019ca7e5c185050ab864ac2ba2e4f4b1a940`
- `results/c1_j8_determinism_preflight_v4_repeat_v1/mistral_7b_instruct_v0.3/determinism_run_metadata.json`
  SHA-256: `83cf12484a503be5f5432b3504a7dfe304f02dcec17750aff13cb3e11e185f5e`

**Limits:** The result concerns 20 development rows on this environment. It does
not guarantee identical outputs on every test row.

**Next step:** Reviewed binding table v2 (section 8, step 4), before the revised
P1 comparisons are implemented. The 320-hash check is repeated without
generation at P3.

**Boundary:** No test access or generation, gold access, accuracy, label
distribution or transition analysis. Model answers were not inspected during
freeze preparation. This entry does not authorize the campaign.

## 2026-12-26 - C1 runner R1 binding table v2 frozen

**Status:** FROZEN upon commit of this entry and the table. It completes step 4
of section 8 of C1 execution amendment v1.

**Artifact:** `protocol/c1_test_runner_r1_binding_table_v2.json`
SHA-256: `d441ffe7ce02b8c043355027a4a51f8fe1372d76bb559b126def0476fdef9c16`.
The CANDIDATE status inside the reviewed bytes is historical.

**Review:** Independent read-only review by Codex: PASS on all five questions,
including recomputation of the four canonical configuration hashes.

**Decision:** The table gives the active current-machine expectations: 14
runtime fields, nine environment fields and four complete LLM configuration
objects. The approved NVIDIA driver is `616.56`. Only the driver and
`platform_version` differ from the historical values.

**Relation to table v1:** Table v1 and R1 contract v2 stay frozen and in force
for historical sources, observation APIs, exact-type rules and the canonical
byte rule. Baseline configuration remains DEFERRED_PC2.

**For the runner specification:** Check the environment before a segment is
created and reconcile Python first in P1. Check exact in-memory types before
serialization; saved JSON cannot establish them.

**PC5:** The table is a required `specification`. Its four source metadata files
and the repeated-preflight manifest are `reference` entries.

**Boundary:** No model execution, test access or gold analysis occurred during
preparation or review. The separately reviewed model-free runtime check of R1
section 3 is still required before P4. PC1 remains incomplete.

## 2026-12-26 - C1 numerical analysis module v1 frozen

**Status:** FROZEN upon commit of this entry and the module. This is one PC1
code artifact; PC1 remains incomplete.

**Artifact:** `c1_analysis_numeric_v1.py`
SHA-256: `d3eb4d457e121bf17a226013b08767ea9f36083c65495e445049c30f27981100`.

**Scope:** The pure numerical layer of the frozen numerical result contract v2:
J9 estimands, transitions, condition and diagnostic tables, J17 B9 metrics,
secondary contrasts, J10 v2 intervals, payload validation and serialization. It
uses the standard library and NumPy only, opens no file and generates no random
number.

**Review:** Independent read-only review by Codex. Rounds 1 and 2 returned FAIL.
In the module they found a missing row-ID type check and missing cross-checks in
the final payload validation; no wrong formula was reported. Round 1 also asked
for additions to the tests. After the operator chose a closure check limited to
the last changed lines, Codex returned CLOSED.

**Checks:** 38 synthetic tests passed with no skip, on invented rows and the
frozen bootstrap index matrix: all frozen numeric fixtures, byte equality with
the golden payload, the 1000 transition seeds, bootstrap equivalence and two
identical runs at production size. This is not the formal PC3 run.

**Known test limit:** The synthetic harness is still a working file outside this
repository, SHA-256
`2c00641c6c23171ee102f5a2935a4365135faad5b68ec89c45580b90b936e563`. It covers the
numerical layer only. It will be completed with the I/O, parser and integrity
groups, reviewed and frozen before PC3.

**Interface choices:** The four eligible model IDs are supplied by the I/O
module after verification. An inconsistent final payload uses STOP
`numeric_input_contract`.

**Boundary:** No model execution, test access, gold access or real result was
used. Any later change to the module requires renewed review and checks.

## 2026-12-26 - C1 NLI baseline checks v1 frozen

**Status:** FROZEN upon commit of this entry and the three artifacts. PC1
remains incomplete.

**Artifacts:**

- `protocol/c1_nli_baseline_checks_spec_v1.md`
  SHA-256: `18b43e2a9bb2db94cdbf4544cc8054b4feb23b9f7d170691132d2712daacb2a1`
- `c1_nli_baseline_checks_v1.py`
  SHA-256: `3001e134129b2fb27488ef09bd8f8a84729d35712affa2a32fac38662171f429`
- `c1_nli_baseline_checks_tests_v1.py`
  SHA-256: `6c6e4fd65b9b7a766a6c35f52a94d3bf13109e0dc4326de38f2ec38254ae5cbe`

The specification keeps its review-stage header. This entry and its commit
establish the freeze without changing the reviewed bytes.

**Scope:** The PC2 program for J17 v12 B2-B6 and E5, and the baseline functions
that the P5 runner reuses for identity, loading, encoding, seeding and
inference. The specification fixes the two PC2 output paths and schemas and the
effective configuration that P5 must reproduce. It changes no frozen rule.

**Precision:** The pinned weights are stored in FP16 and the library keeps the
stored type by default. The program requests FP32 and requires all 435,064,835
parameters to be FP32 on GPU 0. Missing or mismatched weights cause STOP.

**Review:** Independent read-only review by Codex. Rounds 1 and 2 returned FAIL.
The defects concerned report publication, file identity during loading, library
messages, one late length check, schema detail and test coverage. The planned
rounds then ended, and a closure check limited to the three remaining points
returned CLOSED on all of them, with no new blocking problem.

**Known limit:** The model files are verified before the first load and after
the model load. A replacement that is reversed between the two checks would not
be detected.

**Checks:** 35 synthetic tests passed with no skip, on invented rows with a fake
tokenizer and model and CPU tensors. They do not show how the real model loads.
Only the operator's PC2 run does.

**Open issue for P4, not changed here:** `torch.__version__` is a `TorchVersion`,
a subclass of `str`, and R23 returns it unconverted. The exact-type rule of R1
contract v2 section 4 would therefore cause STOP for every LLM even when the
configuration is correct. The review confirmed this. An operator decision is
required before the test runner is frozen. The baseline specification defines
its own explicit conversion.

**Boundary:** The real model was not loaded. No test access, gold access or real
result was used. PC2 runs only after all PC1 code is frozen. Any later change to
the program requires renewed review and checks.

## 2026-12-26 - C1 test runner v1 frozen

**Status:** FROZEN upon commit of this entry and the six artifacts. PC1 remains
incomplete.

**Artifacts:**

- `protocol/c1_test_runner_completion_spec_v1.md`
  SHA-256: `963094a70fa69009327e4daed9740411854c70b54e1e7b03df4201e543e0b9d8`
- `protocol/c1_test_runner_r1_type_correction_v1.md`
  SHA-256: `85120938a3a78227c4e408e2a13c83eee6b60c493b0e728df6fa804cf87d3e6d`
- `c1_test_runner_v1.py`
  SHA-256: `68693111443f752a5066d7cd6b9dfad476c3aadd77eaa6086feeb9c104b5ab40`
- `c1_test_runner_tests_v1.py`
  SHA-256: `fb0bae4d0c21d330f5b1d56b3edd294f1903776f95e708d10e8a2b7b90cf9a99`
- `c1_llm_load_check_v1.py`
  SHA-256: `5b1daf4e2936f0f510cf772dd1dc16cfc28dfb57f1d863b3972471b241f85999`
- `audit/c1_llm_load_check_report_v1.json`
  SHA-256: `f8d9ed964f9ff50be0b14192ed8465e8d6f322bdf1f631b042c3829f3e8bd9ca`

The two specifications keep their review-stage headers. This entry and its commit
establish the freeze without changing the reviewed bytes.

**Scope:** The program for `check`, P4, P5 and the P6 closure under execution
amendment v1 and runner contract v4, its synthetic tests, and the load-only check
of the four LLMs. The completion specification fixes only what the frozen
documents leave open. No estimand, prompt, model, generation setting, parser,
metric or gate criterion changes.

**Type issue closed:** The operator approved the R1 type correction. Before the
exact-type check, on a copy, the runner converts `TorchVersion` at the PyTorch
version and `QuantizationMethod` at the quantization method to plain text. No
other conversion is allowed. This closes the open issue recorded with the baseline
checks. R1 contract v2, table v2 and R23 keep their bytes.

**Specification changes after the first approval:** Review added or clarified
these rules, which the operator approved again before this commit:

- one process at a time, and exact, non-repeated launch options;
- `--p0-report-sha256`, copied by the operator from a completed P0;
- PC5 must contain the P0 report contract, payload schema v3, wire contract v6,
  the test suite and both PC4 reports, which must name this exact runner;
- P1 also covers every source of the two R1 tables;
- tokenizer, configuration and weight files are bound to the `check` report, and
  weights are compared before each load;
- a local folder named like a model repository causes STOP;
- each row is validated before it is written; links, damaged documents and untyped
  gate details cause STOP; an interrupted closure can be resumed;
- the manifest references cover the J17 section C sources and all PC5 artifacts
  except code;
- the console repeats nothing that was typed or read;
- the load-only check opens no prompt or development file.

**Review:** Independent read-only review by Codex. Rounds 1 and 2 returned FAIL.
The planned rounds then ended, and a closure check limited to the remaining points
returned CLOSED. The operator's first load-only launch then stopped with
`OSError` and wrote no report: in a real Windows console, library messages could
not be redirected to a file. The defect would also have stopped P4 and P5. It was
corrected. A short check left one point open, on Ctrl+C while the console is
restored. After its correction the last check returned CLOSED.

**Checks:** 87 synthetic tests passed with no skip, on invented rows and fake
models, including one in a real Windows console. This is not the PC4 run. The
runner requires these totals, 87 tests and 1199 subtests, in the PC4 report.

**Load-only check:** Passed on the second launch, on the campaign computer. The
configuration of all four LLMs equals table v2 after the two conversions, and no
other unusual type exists. No prompt, development row, test row or generation was
used. The report names the previous runner version, SHA-256
`b7c904ce5664bd723a2b4a665d17a0ae8006aadd47d2129c6576ff2aec4288ff`.
The frozen version differs from it only in the console redirect and restore code
and in the required test totals. Loading, conversion and comparison are the same,
so the load was not repeated. The last check verified this and agreed.

**Weights:** The operator compared the local files of the four LLMs with the
checksums published by Hugging Face for the pinned revisions, with
`hf cache verify`. All 41 local files match. Every weight shard listed by the
model indexes is present.

**Boundary:** No generation, test access, gold access or real result was used.
PC2 to PC5 and P0 still have to run, in their order, and this entry does not
authorize them. Any later change to these programs requires renewed review and
checks.

## 2026-12-27 - C1 analysis program v1 frozen

**Status:** FROZEN upon commit of this entry and the four artifacts. PC1 remains
incomplete.

**Artifacts:**

- `protocol/c1_analysis_completion_spec_v1.md`
  SHA-256: `00b2352cd8176b5da95373fd41b9d4cd7e12b76e1da8e445d0f59e75c87f2be8`
- `c1_analysis_v1.py`
  SHA-256: `8ea00359172e505b1cc3f828a47c24d3f7b3b0622e2544ae4c724eb34a3c36b4`
- `c1_analysis_io_v1.py`
  SHA-256: `80f7e4b043b756e0d34413e8624745b46f91ca874a053139a4bd46d9ef767b45`
- `c1_analysis_synthetic_tests_v1.py`
  SHA-256: `59af765f05434c4fdd8628256199148609b6695c451a2db333a6f9ac56a83af1`

The specification keeps its review-stage header. This entry and its commit
establish the freeze without changing the reviewed bytes.

**Scope:** The entry program and the I/O module for phase P8, and the complete
synthetic tests for PC3. The numerical module `c1_analysis_numeric_v1.py`, frozen
earlier, keeps its bytes. The completion specification fixes only what the frozen
documents leave open. No estimand, metric, bootstrap rule, parser or gold rule
changes.

**Specification changes after the first approval:** Review added or clarified
these rules, which the operator approved again before this commit:

- links, junctions and files with a second name are rejected before any campaign
  file is opened;
- each interruption declaration must be valid under the rule of the runner;
- each post-load report must have the same source and hashes as gate P1 of its
  segment;
- the two result files receive their final names only when both are complete,
  metadata last and without replacing a file;
- after a STOP, an error or an interruption, up to the end of the last message, the
  program removes the result files that it created, recognised by file identity. A
  file that it cannot identify or remove is kept and the outcome is
  `output_persistence`. Exit code 0 is therefore required before any use of the
  results.

**Review:** Independent read-only review by Codex. Rounds 1 and 2 returned FAIL.
The planned rounds then ended, and a closure check limited to the remaining points
returned CLOSED. One request was accepted only in part: P8 requires a non-empty
reason for a failed gate, but does not repeat the runner's lists of reasons and
STOP codes, because an unknown code cannot change a row, a count or a result. The
reviewer agreed.

**Checks:** 82 synthetic tests and 1605 subtests passed with no skip, on invented
rows and labels and on campaigns produced by the frozen runner with fake models.
This is not the PC3 run. The harness requires these totals to report `PASS`.

**Boundary:** No model, development row, test row, gold label or real result was
used. PC2 to PC5 and P0 to P8 still have to run, in their order, and this entry does
not authorize them. Any later change to these programs requires renewed review and
checks.

## 2026-12-27 - C1 PC5 manifest builder v1 frozen

**Status:** FROZEN upon commit of this entry and the three artifacts. With this
freeze the project code planned for PC1 is complete.

**Artifacts:**

- `protocol/c1_pc5_builder_completion_spec_v1.md`
  SHA-256: `0e14fdacaff212b3d869b1a38ae0ca7d39eb835f9c0d35483d5a0f28a4869723`
- `c1_build_pre_campaign_manifest_v1.py`
  SHA-256: `fb763a0fce2cad4d7afc2ef5c0dc27578b2a384dc9400e99cc780f7307206588`
- `c1_build_pre_campaign_manifest_tests_v1.py`
  SHA-256: `5dfd2b72301ea2bfad8079c17fffc3c5cff1a04eb6c7ea0a1295557d1920547c`

The specification keeps its review-stage header. This entry and its commit
establish the freeze without changing the reviewed bytes.

**Scope:** The program that writes `protocol/c1_pre_campaign_manifest_v1.json` under
builder contract v2, and its synthetic tests. The inventory has 65 entries: 16 code,
29 specification, 15 reference and 5 reports. It is written in the program with the
expected hashes, except for the program itself and the five reports, whose reviewed
hashes the operator gives at launch. No scientific rule, estimand, metric, parser or
gold rule changes.

**Specification changes after the first approval:** Review made these rules
stricter, and the operator approved them again before this commit:

- the reports must contain the complete evidence, not only a passed status and the
  totals: 20 distinct rows in the encoding reference, 82 passed outcomes in PC3, 320
  rendering and 20 encoding comparisons and the file hashes of the four models in the
  PC4 `check`;
- the 14 package, GPU and driver values of R1 table v2 must also agree, and in the
  runner synthetic report the PyTorch version and the platform;
- each synthetic report must name exactly the files that its frozen suite records;
- numbers that are not finite are rejected.

**Order of the next phases:** The PC2 files and the PC3 report must be committed
before the PC4 `check` runs, because the builder verifies them in the commit recorded
by the `check`. The two synthetic reports do not record a commit. The operator
attests their order in this file when each report is frozen.

**Review:** Independent read-only review by Codex. Rounds 1 and 2 returned FAIL. The
planned rounds then ended, and a closure check limited to the remaining points
returned CLOSED.

**Checks:** 29 synthetic tests passed with no skip, in temporary repositories with
invented reports. The manifest produced there was accepted by the frozen readers of
P0 and of the runner. The builder has not been launched on this repository, and the
PC2 and PC4 `check` reports do not exist yet.

**Boundary:** No model, development row, test row, gold label or real result was
used. PC2 to PC5 and P0 to P8 still have to run, in their order, and this entry does
not authorize them. A later change to a file with a fixed hash in the inventory also
requires a new version of the builder, with renewed review and checks.

## 2026-12-27 - C1 PC2 baseline technical checks passed and frozen

**Status:** PASSED. The two reports are FROZEN upon commit of this entry.

**Artifacts:**

- `protocol/c1_nli_encoding_reference_v1.json`
  SHA-256: `dfb5effd9bb7949cba4ebdb20e0d38207bac5449743ad393af86c21d45beb410`
- `audit/c1_nli_baseline_technical_report_v1.json`
  SHA-256: `d3128cf78506cab4f8a196b3cc13df0bb1c6317ee78d2e1b32d2a50244595086`

**Run:** Launched once by the operator with exit code 0, at project commit
`a402153ebe595b714408d90050006da0d970e197`, with the frozen program
`c1_nli_baseline_checks_v1.py`
(`3001e134129b2fb27488ef09bd8f8a84729d35712affa2a32fac38662171f429`). The bytes
written by the program are registered unchanged.

**Result:**

- two passes over the 282 label-free development rows: 282 identical labels, 282
  rows with identical logits, maximum absolute difference 0.0, no tie;
- encoded lengths from 28 to 128 tokens, none above 512, as in the frozen length
  report;
- the six invented pairs received the expected label;
- limitations: none.

The identity of the model files, the effective FP32 configuration, the environment
and the 14 runtime values agree with the frozen references. The hash of the effective
configuration that P5 must reproduce is
`c3c1aa9f6326ebd70188c27bf4083e65b3019baf5609494dfc0d1d7038b352be`.

**Console:** The run printed one library `FutureWarning` about `torch.jit.script` on
Python 3.14. It did not affect the checks above.

**Interpretation:** These are technical checks. Identical passes show repeatability
in this run and environment. Six invented pairs do not measure quality, and no
accuracy was computed.

**Boundary:** No gold label or test input was used. PC3 is next, and this entry does
not authorize it. A later change to the baseline program requires renewed review and
a new PC2.

## 2026-12-27 - C1 PC3 analysis synthetic validation passed and frozen

**Status:** PASSED. The report is FROZEN upon commit of this entry.

**Artifact:**

- `audit/c1_analysis_pc3_synthetic_validation_v1.json`
  SHA-256: `9a8ed5c95743427c87b229c0897a8ec357bcad6c66e9453324ba7db07a259028`

**Run:** Launched by the operator after the freeze of the PC2 reports, with `main` at
`d1f5306bac67059a12257e7832bd37dcc19e4b6e`, using the frozen harness
`c1_analysis_synthetic_tests_v1.py`
(`59af765f05434c4fdd8628256199148609b6695c451a2db333a6f9ac56a83af1`). The bytes
written by the harness are registered unchanged.

**Result:** `PASS` on the complete suite: 82 tests and 1605 subtests, no skip. The 25
files named in the report have the hashes of the commit above, and the environment
equals reference v2.

**Order:** The report contains no time and no commit. Its bytes are identical to those
of the review-stage run with the same programs, so the file alone cannot show which
run produced it. With this entry the operator attests that it comes from the official
run, after PC2 and before PC4.

**Interpretation:** The suite uses invented data and fake models. It verifies the
analysis programs and is not a result of the study.

**Boundary:** No model, development row, test input or gold label was used. PC4 is
next, and this entry does not authorize it. A later change to an analysis program
requires renewed review and a new PC3.

## 2026-12-27 - C1 PC4 runner dry-run passed and frozen

**Status:** PASSED. The two reports are FROZEN upon commit of this entry.

**Artifacts:**

- `audit/c1_test_runner_synthetic_report_v1.json`
  SHA-256: `1d1f75030ffcfe60921d27a58bb080feb7411d2ce3c1f03f766f792296edcb53`
- `audit/c1_test_runner_check_report_v1.json`
  SHA-256: `73399debb1faeb49c33a9f43400242b38ca67ffd39ab8ec3357449ea4dea2850`

**Runs:** Both launched by the operator after the freeze of the PC2 and PC3 reports,
with `main` at `1b5e696842fcf4b19dff96f518a0165a5941ada2`. The runner is
`c1_test_runner_v1.py`
(`68693111443f752a5066d7cd6b9dfad476c3aadd77eaa6086feeb9c104b5ab40`) and its tests are
`c1_test_runner_tests_v1.py`
(`fb0bae4d0c21d330f5b1d56b3edd294f1903776f95e708d10e8a2b7b90cf9a99`). The bytes
written by the programs are registered unchanged.

**Synthetic tests:** `PASS` on the complete suite: 87 tests and 1199 subtests, on
invented rows and fake models.

**`check` on the campaign machine:** `passed`:

- 104 frozen files with the expected identity;
- 5 model configurations and 56 runtime comparisons equal to their frozen sources;
  this includes the model-free runtime check required before P4 by amendment
  section 13;
- 320 development rendering comparisons and 20 encoding comparisons matched;
- the SHA-256 of the local files of the four LLMs, weights included, is recorded. P1
  and each model load must find the same files.

**Order:** The `check` report records the commit above, which contains the PC2 and
PC3 reports. The synthetic report contains no time and no commit, and its bytes are
identical to those of the review-stage run with the same programs. With this entry
the operator attests that it comes from the official run, after PC3 and before the
`check`.

**Boundary:** No weight was loaded, no model generated an answer, and no test input
or gold label was read. The `check` read the label-free development inputs. PC5 is
next, and this entry does not authorize it. Until the campaign ends, a change to the
recorded model files, packages, driver or programs causes a STOP.

## 2026-12-27 - C1 PC5 pre-campaign manifest v1 frozen

**Status:** FROZEN upon commit of this entry. The pre-campaign gates PC1 to PC5 are
complete.

**Artifact:**

- `protocol/c1_pre_campaign_manifest_v1.json`
  SHA-256: `dd65cf9ac8c4026fd4dabe8f7bffcbf14ff89bb53f5279541c6ec032d3319118`

**Run:** Launched once by the operator with exit code 0, at project commit
`54077405647b273e8c23f8298bfec47f0e6b5dee`, with the frozen program
`c1_build_pre_campaign_manifest_v1.py`
(`fb763a0fce2cad4d7afc2ef5c0dc27578b2a384dc9400e99cc780f7307206588`) and the five
report hashes registered in the PC2, PC3 and PC4 entries. The bytes written by the
program are registered unchanged.

**Content:** 65 entries: 16 code, 29 specification, 15 reference and the five reports
of PC2, PC3 and PC4. The PC2 report declares no limitation.

**Checks:** Before the launch, the expected bytes were computed separately from the
frozen inventory and the committed files. The written file has the same SHA-256. The
frozen P0 validator accepts its structure.

**Consequence:** The campaign uses exactly these files. A change to a listed file
causes a STOP. It requires renewed review, the applicable checks of PC2 to PC4 and a
new PC5 before a new attempt.

**Boundary:** No model, test input or gold label was used. P0 is next. It reads the
locked sources to materialize the test inputs, and this entry does not authorize
it. Only the operator runs P0 to P8.

## 2026-12-28 - C1 P0 test-input materialization complete

**Status:** COMPLETE. The campaign has started. No model has run on the test.

**Run:** Launched by the operator with exit code 0, using the frozen tool
`c1_p0_materialize_test_inputs_v1.py`
(`5d71ed8005c2e43900a0f6cc642af4cfad60a0af4e3ee4cfd647ebfbe7a1cf85`) listed in PC5
(`dd65cf9ac8c4026fd4dabe8f7bffcbf14ff89bb53f5279541c6ec032d3319118`). `main` was at
`7b31af9bdf512963c41669d9e51b5ef5e7514dbe`.

**Result, from the console output reported by the operator:**

- source hash checks: PASS;
- 1143 dataset lines and 1143 split rows;
- 861 test rows written, in 114 test groups;
- `inputs/refnli_test_inputs.jsonl`
  SHA-256: `ed3cb1c78de0f2a4024b56080b66fbd597ffcb20cf2af142ada7cc22225d70fc`
- `materialization/p0_materialization_report.json`
  SHA-256: `0b8de18063f15f1c32d5dad2cf917a189375791140072111be2e4518134c8503`

Both files stay in the external campaign area and are not copied into this
repository. The coding agent did not open that area or the locked sources, so this
entry records the console output and not an independent reading of the report. The
runner verifies the report and the input in gates P1 and P2.

**Use:** P4, P5 and P6 receive the report SHA-256 above in `--p0-report-sha256`. The
campaign area must not be changed by hand.

**Boundary:** The tool parsed the locked records and discarded the gold fields in
memory. No gold value was used, shown or exported, and no prediction was made. This
entry does not authorize P4.

## 2026-12-29 - C1 P4 LLM generation on the test complete

**Status:** COMPLETE. The four LLMs have run once on the test. The NLI baseline (P5)
has not run and the outputs have not been scored.

**Run:** Launched by the operator, declared `--uninterrupted`, with exit code 0, using
the frozen runner `c1_test_runner_v1.py`
(`68693111443f752a5066d7cd6b9dfad476c3aadd77eaa6086feeb9c104b5ab40`) listed in PC5
(`dd65cf9ac8c4026fd4dabe8f7bffcbf14ff89bb53f5279541c6ec032d3319118`) and the P0 report
`0b8de18063f15f1c32d5dad2cf917a189375791140072111be2e4518134c8503`. `main` was at
`940b3e5ffa0ed30652496ef9124a528fce99e3fa`.

**Result, from the final console lines reported by the operator:**

- last model `mistral_7b_instruct_v0.3`, condition D-matched, row 1142, counter
  3444/3444 (861 rows in 4 conditions);
- `P4 segment_0001 COMPLETED`: one segment, no resume.

The runner prints `COMPLETED` only after gates P1, P2 and P3 have passed and it has
read back and verified all the P4 records of the frozen sequence: 861 rows, 4
conditions and 4 models, 13776 records. This count follows from the runner code; the
operator reported only the last lines of the console.

**Not verified here:** The coding agent did not open the campaign area, so this entry
is not an independent reading of the records. The output files are hashed at the P6
closure. The number of valid predictions is not known at this point.

**Boundary:** No gold value was used and no metric was computed. The campaign area,
the PC5 files and the frozen environment stay unchanged until the campaign ends. An
incident before the first P5 launch must be declared on that launch. This entry does
not authorize P5.

## 2026-12-29 - C1 P5 NLI baseline on the test complete

**Status:** COMPLETE. The NLI baseline has run once on the test. With P4, all the
inference planned for the campaign is done. The outputs have not been scored.

**Run:** Launched by the operator in a new process after P4, declared
`--uninterrupted`, with exit code 0, using the frozen runner `c1_test_runner_v1.py`
(`68693111443f752a5066d7cd6b9dfad476c3aadd77eaa6086feeb9c104b5ab40`) listed in PC5
(`dd65cf9ac8c4026fd4dabe8f7bffcbf14ff89bb53f5279541c6ec032d3319118`) and the P0 report
`0b8de18063f15f1c32d5dad2cf917a189375791140072111be2e4518134c8503`. `main` was at
`566e7f4a52c5144dc803b788d4da983b7834f404`.

**Model:** `MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli`, revision
`b3546ea6b0346eb6f8d5d68b13c7dc6d0376b3d7`.

**Result, from the final console line reported by the operator:**
`P5 segment_0002 COMPLETED`. The segment number shows that P4 and P5 used one segment
each, with no resume.

The runner prints `COMPLETED` only after gates P1, P2 and E3 have passed, the earlier
13776 P4 records have been verified, and the P5 records have been read back and
verified up to the end of the frozen sequence: 861 baseline records, 14637 records in
total. These counts follow from the runner code; the operator reported only the last
line of the console.

**Not verified here:** The coding agent did not open the campaign area, so this entry
is not an independent reading of the records. The number of rows that are not evaluable
because they exceed 512 tokens is not known at this point. The output files are hashed
at the P6 closure.

**Boundary:** No gold value was used and no metric was computed. The campaign area,
the PC5 files and the frozen environment stay unchanged until the campaign ends. An
incident before P6 must be declared with one more P5 launch. This entry does not
authorize P6.

## 2026-12-29 - C1 P6 campaign closure complete

**Status:** COMPLETE. The external output manifest has been written. It has not yet
been committed to this repository (P7) and the outputs have not been scored.

**Run:** Launched by the operator, declared `--no-incident-since-last-segment`,
using the frozen runner `c1_test_runner_v1.py`
(`68693111443f752a5066d7cd6b9dfad476c3aadd77eaa6086feeb9c104b5ab40`) listed in PC5
(`dd65cf9ac8c4026fd4dabe8f7bffcbf14ff89bb53f5279541c6ec032d3319118`) and the P0 report
`0b8de18063f15f1c32d5dad2cf917a189375791140072111be2e4518134c8503`. `main` was at
`39b547604abd20888b29dfb250398f9d950ec4c4`.

**Result, from the console output reported by the operator:**

- `P6 COMPLETED: 14637 records verified` (13776 LLM and 861 baseline records);
- `closure/output_manifest.json`
  SHA-256: `b74097c0003b1ffbeffa5324f3c1cf908b724c7315eae8e4224942808061eaff`

The exit code was 0. The runner prints these two lines only after the manifest has been
written and read back.

P6 repeated the identity, input, history and record checks on all segments and
recomputed every prompt and encoding hash with the tokenizers only. No model was
loaded.

**Not verified here:** The coding agent did not open the campaign area. The aggregates
in the manifest (valid predictions, finish reasons, rows that are not evaluable,
interruption counts) are reported when the manifest is committed at P7.

**Use:** P7 commits a byte-identical copy of the manifest as
`audit/c1_test_output_manifest_v1.json` before gold is used for analysis. P8 compares
the external manifest with that commit. From this point the campaign area must not
change, except for the new outputs of P8 in `analysis/`.

**Boundary:** No gold value was used and no metric was computed. This entry does not
authorize P8.

## 2026-12-29 - C1 P7 output manifest committed before gold analysis

**Status:** SEALED. The output manifest of the campaign is committed here before gold
is used for analysis. The outputs have not been scored.

**File:** `audit/c1_test_output_manifest_v1.json`
SHA-256: `b74097c0003b1ffbeffa5324f3c1cf908b724c7315eae8e4224942808061eaff`
(23922 bytes). It was copied by the operator from `closure/output_manifest.json`. The
hash equals the one printed by P6, so the copy is byte-identical to the file that P6
wrote.

**Checks on the committed copy:**

- `wire_version` 2, type `c1_campaign_outputs`, canonical JSON with LF line endings;
- the runner and PC5 identities and all 76 references equal the blobs at
  `44682a89db7b09bf5fd11f87475034662c507569`;
- the test input and P0 report identities equal those recorded for P0;
- the inventory lists 24 files. It contains no row text, prediction or gold value.

**Aggregates written by P6:**

| Item | Value |
|---|---|
| LLM records | 13776: 861 in each of the 16 model and condition cells |
| Valid predictions | 861 of 861 in every cell |
| Finish reason | `eos` for every record; no output reached the 256-token limit |
| Baseline records | 861, all evaluable; 0 over 512 tokens; 0 ties |
| Segments | 2 completed; 0 stopped, abrupt or inert |
| Interruptions | 0 process, 0 system, 0 unknown |
| Exposed segments, possibly recomputed keys, incomplete tails | 0, 0, 0 |
| Final records verified | 14637 |

The operator's declarations agree with these counts: P4 and P5 were declared
uninterrupted and P6 was declared without incidents. There is no discrepancy to
resolve. A valid prediction has the required format; these counts say nothing about
correctness.

**Note:** The two `errors.log` files are not empty (5 and 3 lines). They also receive
the output that libraries write during a run, and both segments closed as completed.
The coding agent did not open them.

**Use:** P8 receives the full hash of the commit that adds this entry and the manifest
in `--p7-commit`. It compares the external manifest and the campaign files with that
commit before it opens gold. This entry does not authorize P8.

## 2026-12-29 - C1 P8 analysis complete and aggregate results recorded

**Status:** COMPLETE. The test has been run and analysed once. The campaign P0-P8 is
closed.

**Run:** Launched once by the operator with exit code 0, using the frozen entry
`c1_analysis_v1.py`
(`8ea00359172e505b1cc3f828a47c24d3f7b3b0622e2544ae4c724eb34a3c36b4`) and P7 commit
`1ccd9653d84ba4d629d456f80058a676524565a8`. The console reported 24 inventoried files,
2 segments, 14637 records and gold labels verified for 861 rows. GPU driver 616.56 and
Windows build 26300.10251, observed by the coding agent shortly after the run.

**File:** `audit/c1_test_aggregate_results_v1.json`
SHA-256: `557dfb057749ebfeeb7380e26bb4a41559ad95dcbe3e04e68c52637ad6d3499a`.
Unchanged copy made by the operator; the hash equals the one printed by P8. It holds
aggregates only. The coding agent did not open the campaign area or the gold sources.

### Primary result: D-matched minus H-matched

All predictions are valid in both conditions, so the paired-valid population is the
full test set: 861 rows in 114 components. `Delta_valid`, `Delta_all` and `Delta_PP`
are therefore equal. Intervals are component-bootstrap percentile intervals with
50000 replicates.

| Model | H-matched accuracy | D-matched accuracy | Delta_valid | 95% interval | Bonferroni interval (M = 4) |
|---|---|---|---|---|---|
| `qwen2.5_7b_instruct` | 0.7549 | 0.5981 | -0.1568 | [-0.2078, -0.1082] | [-0.2212, -0.0958] |
| `llama3.1_8b_instruct` | 0.7503 | 0.6806 | -0.0697 | [-0.1031, -0.0369] | [-0.1124, -0.0278] |
| `gemma2_9b_it` | 0.7724 | 0.5157 | -0.2567 | [-0.3136, -0.2019] | [-0.3301, -0.1872] |
| `mistral_7b_instruct_v0.3` | 0.6876 | 0.5296 | -0.1580 | [-0.2048, -0.1123] | [-0.2177, -0.0997] |

The effect is negative and familywise-confirmed for all four models, and the direction
is consistent across them. On this test, the structured reference-aware decomposition
has lower item-weighted accuracy than the matched holistic prompt.

### Key class-balanced secondary endpoint: Delta_MacroRecall

| Model | Delta_MacroRecall | 95% interval |
|---|---|---|
| `qwen2.5_7b_instruct` | +0.0191 | [-0.0489, +0.0785] |
| `llama3.1_8b_instruct` | +0.0124 | [-0.0311, +0.0577] |
| `gemma2_9b_it` | -0.0384 | [-0.0932, +0.0291] |
| `mistral_7b_instruct_v0.3` | -0.0600 | [-0.1306, +0.0077] |

Every interval contains zero: no class-balanced difference is established in either
direction. For Qwen and Llama the point estimate has the opposite sign to
`Delta_valid`. Under the frozen J9 rule, their result is described as differing between
item-weighted and class-balanced performance, not as an unqualified deterioration.

### Descriptive results, without intervals or inferential claims

Accuracy over 861 rows. D-rule accuracy uses its own population, shown in brackets.

| Model | H-base | H-direct | H-matched | D-matched | D-rule (valid rows) |
|---|---|---|---|---|---|
| `qwen2.5_7b_instruct` | 0.5436 | 0.7236 | 0.7549 | 0.5981 | 0.7770 (861) |
| `llama3.1_8b_instruct` | 0.5436 | 0.6643 | 0.7503 | 0.6806 | 0.6728 (810) |
| `gemma2_9b_it` | 0.4564 | 0.6806 | 0.7724 | 0.5157 | 0.6880 (859) |
| `mistral_7b_instruct_v0.3` | 0.4472 | 0.6330 | 0.6876 | 0.5296 | 0.1932 (735) |

Predictions that move out of neutral from H-matched to D-matched, by effect on
correctness:

| Model | Correct to wrong | Wrong to correct | Wrong to wrong |
|---|---|---|---|
| `qwen2.5_7b_instruct` | 184 | 25 | 18 |
| `llama3.1_8b_instruct` | 103 | 9 | 25 |
| `gemma2_9b_it` | 253 | 20 | 15 |
| `mistral_7b_instruct_v0.3` | 188 | 23 | 18 |

The loss of accuracy comes mainly from rows that H-matched labels neutral correctly and
D-matched does not.

NLI baseline on the 760 rows whose gold is not ambiguous: accuracy 0.7316, macro
recall 0.8546, macro F1 0.5844. On the same rows the H-matched accuracy of the four
LLMs ranges from 0.7303 to 0.8645. The baseline has three labels and cannot predict
ambiguous.

### Limits

- Class supports are unbalanced: 682 neutral, 101 ambiguous, 49 contradiction, 29
  entailment. As an arithmetic reference that was not prespecified, always answering
  neutral would give 682/861 = 0.7921, above every model and condition here.
  Accuracy must therefore be read together with the class recalls.
- The structured treatment is not claimed to isolate structure only: its ordering,
  fields and named categories are part of the manipulation.
- The results concern these four quantized models, these prompts and this test set.
- The environment changed between development and test, as recorded in the execution
  amendment. No interruption, exposed segment or recomputed key occurred.
- The checks address accidental faults under one trusted operator (amendment section
  6.9), and no power-loss durability is claimed. The final report must include every
  disclosure in amendment section 12.
- The test set has now been seen. Any further analysis on it is post hoc.

## 2026-12-29 - C1 Windows build and driver not recorded at the P4 and P5 launches

**Status:** DISCLOSED DEVIATION. No result or frozen file changes.

**Omission:** The entry "C1 execution amendment v1: update suspension replaced"
(2026-12-26) requires the full Windows build and the driver version to be recorded at
each P4 or P5 launch and at P8. They were recorded at the capture and at P8, but not at
the P4 and P5 launches. The omission was noticed after P8.

**Evidence that is available:**

- Windows build 26300.10251 and NVIDIA driver 616.56 were recorded on 2026-12-26 and
  observed again after P8;
- the Windows system log shows one start since 2026-12-20, on 2026-12-22, so the
  machine was not restarted between the capture and P8;
- the driver was read as 616.56 between P4 and P5 and again after P5;
- P4 and P5 passed gate P1, which stops on a different Windows version or driver.

This evidence is indirect. It indicates that both values were unchanged at the two
launches, but it does not replace the missing records. The report discloses the
omission.
