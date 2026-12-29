# C1 execution amendment v1: simplified persistence and environment re-pin

Status: FROZEN upon commit of this file and its DECISIONS.md entry.
Prepared 2026-12-26. Independent review by Codex: revision 1 FAIL, revision 2
FAIL with exact replacement texts, revision 3 corrections confirmed (CLOSED).
Repository path: protocol/c1_execution_amendment_v1.md.
No code, model execution, test materialization or gold access is authorized
by this document.

On 2026-12-26 the operator approved the direction in an Italian working draft,
gave the confirmation in section 2 and approved the change to one segment per
launch and the rule on system interruptions. The freeze commit is made only on
the operator's explicit decision.

## 1. Purpose and nature

This is a dated protocol deviation of execution and persistence only. It is
prepared after development outputs were generated and before the test.
It removes the event, decision and atomic-closure machinery of J17 Section G,
keeps immutable segments, and re-pins the execution environment. It changes no
estimand, prompt, model, data split, generation setting, parser, metric,
interval or multiplicity rule.

Reasons:

1. J17 G1.5 requires an fsync of the segment directory. No accepted Windows
   implementation exists, and the dependent work item R2 remains open.
2. The frozen P0 specification v4 (section 5, Windows durability contract)
   already states, for the same target: "do not require directory fsync on
   Windows". This amendment applies the same position to the test runner.
3. Directory durability protects against losing a file in a power failure.
   It does not change the estimands. Section 6 detects most losses and
   accidental alterations; section 11 states what remains undetectable.
4. Development generation (runner v3) used append-only JSONL with per-row
   flush and fsync. Frozen runner v4 contains the same logging functions.
5. The machine changed after development (section 8), so the campaign would
   stop at P1 under the current pins.

## 2. Precondition: no test output exists

Operator confirmation: **GIVEN on 2026-12-26**, in answer to an explicit
request. Statement confirmed: no C1 model or baseline output has been produced
on RefNLI test rows, and no test gold has been used. The statement must still
be true at the freeze commit.

Repository documents record no test execution. The author did not inspect the
external or locked areas; the confirmation is the operator's statement, not an
independent check. If it is found to be wrong, this amendment must not be
adopted in this form.

## 3. Unchanged requirements

- J7 parsing and schema v2, D-rule, J9 estimands, J10 v2 bootstrap and M = 4;
  no pooling across models.
- J8 backend policy; J11/J16 models and revisions; J12 v4 manifest; J13 v1/v2
  policies.
- Frozen split, 861 test rows, 114 components, label-free materialization.
- P0 specification v4 and its frozen tool; PC5 schema in its section 2a.
- J17 A2-A4, B, C, D, E, F, H and I, except for the clauses listed in
  section 9.
- One operator-run evaluation of the test. A row whose
  complete record is present is never regenerated. Every rerun is recorded
  with its reason and never silently replaces an earlier output.
- P7: the output manifest is committed before gold is used for analysis.
- Runner v4 remains immutable. The test runner is a separate file that loads
  its functions after verifying SHA-256
  `028cebdcef5378de0de7447d89346f832b58e524004dad87a1e0fbc12416133d`.

## 4. External layout

J17 H1.2 is kept, except that `closure/final_selection_index.json` is not
produced. Segments remain the unit of writing. Every runner process creates one
new directory `segments/segment_NNNN/` for one phase, P4 or P5:

| File | Written |
| --- | --- |
| `segment_metadata.json` | Once, at creation; never replaced |
| `gate_report.json` | Once, after the gates or at a gate STOP |
| `records.jsonl` | Append-only during the process |
| `errors.log` | Append-only during the process |
| `segment_close.json` | Once, at a controlled end |

There is no `events.jsonl`, temporary file, rename or directory fsync. Typed
gate payloads and post-load reports keep the paths and schemas of runner
contract v4 sections 5 and 6.

Numbering follows J17 G1.4: campaign-wide, from 1 to 9999, no gaps, exclusive
creation. After its process ends, no file of a segment is changed (J17 G1.6).
P8 writes only to `analysis/`. Only one process may write at a time.

## 5. Persistence

### 5.1 Row record

Each record has exactly `wire_version`, `kind`, `segment`, `key`, `payload`.

- `wire_version` is integer 2. `kind` is `llm_record` or `nli_record`.
- `segment` is the writing segment number.
- `key` is `{phase, model_id, condition, row_id}` as in wire v6 section 2.
- `payload` keeps the 19 LLM keys of wire v6 section 4.1 or the 13 NLI keys of
  section 4.2, with all their value rules.

Byte rules follow wire v6 section 3. The record is serialized and validated in
memory, appended, flushed and fsynced before the next row starts. Any short
write or failed flush/fsync causes STOP. Baseline inputs over 512 tokens are
recorded without inference and without START/COMPLETE.

### 5.2 Segment metadata

`segment_metadata.json` has exactly: `wire_version` (2), `segment`, `phase`,
`process_id`, `started_at`; the SHA-256 of runner, runner-v4 parser, J17, this
amendment, PC5 and environment reference; `earlier_segments`;
`interruption_kind`; and `resume_reason`.

- `earlier_segments` lists, for every earlier segment in order, the name, byte
  size and SHA-256 of every file present.
- Every launch declares whether it resumes interrupted work, even if no earlier
  segment of that phase survives. A continuation requires a nonempty
  `resume_reason` and an `interruption_kind` of `process`, `system` or
  `unknown`. Both fields are null only for an uninterrupted first launch of a
  phase. A prior unfinished launch cannot be declared a fresh start. An
  ordinary phase transition is not an interruption.

It is written, flushed, fsynced and read back before any gate runs.

### 5.3 Segment close

`segment_close.json` has exactly: `wire_version` (2), `segment`, `status`
(`completed` or `stopped`), `stop_code` (safe code or null), and `files`, with
the byte size and SHA-256 of every other file in the segment. It is written
last, exclusively, then flushed, fsynced and read back. `completed` requires
passed gates, every key of the phase present and verified under section 6.3, and
successful persistence. A `stopped` close never certifies phase completion.

Closure is classified under section 6.1. A partial close cannot authorize a
phase transition.

## 6. Verification and continuation

### 6.1 Before a new segment is created

The runner checks isolated launch, campaign-root containment, PC5 identity, the
environment, numbering, file names and segment history. For history it hashes
the bytes of earlier segments without interpreting records:

- The exact set, sizes and hashes of all other segment files are verified
  against each complete close. A mismatch, or a complete close with the wrong
  shape, is STOP. A missing close, or one that is empty or is not complete JSON
  followed by the final LF, is an interrupted write: the segment is abrupt. All
  bytes are preserved and inventoried.
- Each readable metadata file must enumerate every preceding segment exactly
  once, including empty directories with empty file lists. Each list is compared
  with the actual complete inventories. Only a section 6.4 inert remnant may
  lack a readable list. A missing list is never inferred and a mismatch in a
  readable one is never ignored.

Section 6.7 is also checked here before a P5 segment is created. A
failure causes STOP and creates nothing. If the new segment itself cannot be
initialized, its remnants are preserved and its number stays consumed.

### 6.2 Gates

P4 runs P1, P2, P3. P5 runs P1, P2, E3. `gate_report.json` keeps the wire v6
section 6 shape and binds each payload by SHA-256. Schemas and payload vectors
v3 are unchanged. The input is read only after P1.

### 6.3 After the gates and before inference

The records of all earlier segments, in segment order, must form exactly one
prefix of the global canonical sequence: models in J11 order; within each
model, the four conditions; within each condition, ascending row_id; then the
baseline by ascending row_id. For every record:

- the format, key, wrapper/payload agreement and source are correct;
- model, revision, runner and manifest identities are correct;
- the prompt or encoded-input SHA-256 and the input token count, recomputed
  from the P2-verified input, are equal;
- the saved parse equals the recomputed parse; baseline value rules hold;
- its producing segment has readable metadata with the campaign environment,
  passed gates with matching payloads and, for its model, a valid post-load
  report.

Any failure causes STOP. Nothing is repaired.

### 6.4 Incomplete artifacts

Two incomplete states are accepted, preserved unchanged and counted:

- **Incomplete tail:** in an abrupt segment, bytes after the last LF of
  `records.jsonl` are not a record. They stay where they are and are ignored.
- **Inert segment:** a segment without readable metadata or a passed gate
  report, whose `records.jsonl` is absent or empty.

A segment lacking producer evidence but containing record bytes, a tail in a
closed segment, or a malformed LF-terminated line causes STOP. Resolution
requires a separate reviewed decision.

### 6.5 Continuation

There is no automatic restart. Before any further computation the operator
explicitly authorizes continuation in the new segment metadata. This replaces
the per-row decisions of J17 B8 and G6 and choice Y of runner contract v4
section 4. The runner computes the next key of the sequence in the new segment
and never regenerates a row whose complete record is present.

Rows run strictly in sequence. After a `process` interruption, with confirmed
writes intact, only the next key can have been started without being saved.

A `system` interruption is a power loss, operating-system crash or storage
fault. An `unknown` interruption is treated in the same way. The study then
relies on the operating system and drive having honoured fsync, and confirmed
rows or whole segments may have disappeared undetectably. For both kinds:

- `resume_reason` records the storage inspection and its outcome;
- known or suspected loss, conflicting history or inability to account for a
  known launch requires STOP and a separate reviewed decision;
- a clean inspection does not prove survival.

The same rule applies before closure if the incident occurred after the last
row. All known incidents are carried into the next successful declaration, even
across failed initializations.

If a phase has all its records but no `completed` close, the operator continues
the same phase: a new segment runs its gates, verifies the full prefix and
closes without new inference.

### 6.6 Counting possible recomputations

P6 derives the count from the files; the runner does not estimate it. A segment
is exposed when it has no `completed` close, its gates passed, and a next key of
its phase remained after its last record. The next key is reconstructed
separately at each segment boundary, from all records up to and including that
segment. Each exposed segment counts once; keys are deduplicated by the full
key.

P6 also validates every passed gate report against its typed external payloads,
even with zero records, and the post-load source of every producing model.
External remnants are inventoried separately. Declarations are counted
separately from incidents, and any discrepancy is resolved before P7.

The manifest reports:

- `exposed_segments`: possible repeated attempts;
- `possibly_recomputed_keys`: number of distinct keys concerned.

Segments stopped before their gates passed are not exposed. These counts
conservatively cover possible repeat work visible in surviving segments with
confirmed writes intact, including stops before inference. They are not counts
of actual inferences, nor upper bounds after `system` or `unknown`
interruptions.

### 6.7 Normal transition from P4 to P5

Before any P5 segment is allocated, the runner requires a verified `completed`
P4 close covering the full P4 prefix, with matching file inventories and no
later unfinished P4 work. Otherwise it stops without consuming a number.

The first P5 runs in a new process after release of all LLM weights. This
replaces the process restriction of J17 A4 and the same-process and
`--advance-to-P5` requirements of runner contract v4 sections 2, 3 and 5. P5
repeats P1, P2 and E3 and verifies all 13,776 P4 records under section 6.3
before any baseline work.

P4 is never allocated after an identified P5 segment. An inert directory with no
readable phase and no gate or record evidence consumes a number only.
Conflicting phase evidence causes STOP.

### 6.8 STOP names

Gate reasons use only the 38 frozen names; names tied to retired events or
decisions are not reachable. Outside gates, the applicable frozen names remain
and five are added: `log_format`, `log_sequence`, `log_identity`,
`segment_history`, `resume_reason_required`.

### 6.9 Threat model

These checks address accidental faults and operator mistakes under one trusted
operator. Before the first independent file hash, accidental or deliberate
changes that preserve all checked relationships can escape detection. Input
reconstruction and parse checks cannot prove the original generated output or
logits. The report states this limitation.

## 7. Closure and analysis hand-off

P6 is a separate operator command after a verified `completed` P5 close. It
repeats sections 6.1 and 6.3 on all
segments and requires exactly 14,637 records: 13,776 LLM and 861 baseline. It
then writes `closure/output_manifest.json` exclusively. Differences from wire
v6 section 9:

- `wire_version` is 2; `identities` also contains the amendment SHA-256; the
  environment entry points to reference v2;
- `inventory` covers every regular file except the manifest itself;
- `aggregates` has exactly `llm_cells` and `baseline` (unchanged), `segments`
  (`total`, `completed`, `stopped`, `abrupt`, `inert`; completed +
  stopped + abrupt = total, and inert is an overlapping flag), `interruption_kinds`,
  `exposed_segments`, `possibly_recomputed_keys`, `incomplete_tails` and
  `final_records_verified` (14,637).

`final_records_verified` replaces `final_records_g5_verified` and keeps its N3
meaning: every input hash was recomputed at P6. Reasons remain in external
metadata; the manifest lists interruptions only as counts. It contains no row
key, prediction, reason or gold value.

Before opening gold, P8 verifies that the external manifest is byte-identical
to the P7 commit, that the inventory is complete and matches, that the segment
history is consistent, that the records form the full sequence with valid
producer evidence, and that the attested count is 14,637. This replaces
selection through the index and all event checks. All later steps of analysis
specification v4 are unchanged.

## 8. Environment re-pin

Read-only observation on 2026-12-26:

| Field | Development / frozen pin | Observed |
| --- | --- | --- |
| Windows `platform_version` | 10.0.26200 | 10.0.26300 |
| NVIDIA driver | 592.01 | 616.56 |
| Python | 3.14.4 | 3.14.4 |
| PyTorch | 2.14.0+cu130 | 2.14.0+cu130 |
| Transformers | 5.17.0 | 5.17.0 |
| bitsandbytes | 0.50.2 | 0.50.2 |
| NumPy | 2.5.2 | 2.5.2 |

Only the Windows version and NVIDIA driver may change. Every other frozen
runtime value must be equal.

1. **Reference v2.** Capture the environment with the frozen capture script,
   schema and method, unchanged, including the two prescribed captures. Store
   the approved bytes at
   `protocol/c1_execution_environment_reference_v2.json`, the second capture at
   `audit/c1_execution_environment_repeat_capture_v2.json` and the comparison at
   `audit/c1_execution_environment_capture_validation_v2.json`. The temporary
   output name fixed by the script does not change. Reference v1
   (`8feacb2e84e207bb5a6a19271ba0571038402be49fc83c66afbc069d460b1841`)
   remains as history. For the campaign, PC3 and P8, v2 replaces v1 wherever
   the pin is cited, including the numerical contract and its fixtures. Their
   expected numerical answers do not change.
2. **P0 synthetic tests.** Repeat them on the new Windows version, as P0
   specification v4 section 7 requires for the planned target.
3. **J8 preflight.** Repeat the dry run and determinism preflight with
   unmodified runner v4 in new output directories: 20 development rows x 4
   conditions x 4 models x 2 runs = 640 generations. The October preflight
   remains frozen and is not replaced.
4. **Driver and configuration pin.** The historical R1 sources are still
   cross-checked against each other in full. For each model, `/model_backend` in
   the new preflight metadata must equal the historical object in every key,
   type and value except `/model_runtime/gpu_driver`. All four must report the
   same driver. Before PC5, a reviewed binding table v2 records the path,
   SHA-256 and pointer of the four new metadata files, the approved driver and
   the four canonical configuration hashes. The table and its four sources are
   frozen before the revised P1 comparisons are implemented and before the
   independent R1 runtime check. P1 uses the new driver in both phases. P4
   post-load reports cite the corresponding new metadata file, its hash and the
   `/model_backend` pointer bound by the table. P5 keeps its separate PC2
   authority. Exact in-memory types are checked
   by the test runner before serialization; saved JSON does not prove them.

Interpretation fixed before step 3 is executed:

| Check | Consequence of a difference |
| --- | --- |
| Rendered-prompt hashes, 320 expected; repeated without generation at P3 | STOP until investigated and resolved (J8 sections 5 and 20) |
| Run 1 against run 2, out of 80 per model | Reported; does not block the test (J8 section 19) |
| Run 1 against frozen development outputs, out of 80 per model | Reported; does not block the test (rule of the frozen preflight) |

No result of these checks may change a prompt, model or setting. No accuracy,
label distribution or transition statistic is computed on them.

Windows and driver updates are suspended from the capture until P8 ends. A
later mismatch causes STOP and requires a recorded decision.

## 9. Relation to frozen documents

Frozen bytes remain unchanged. The table and the exceptions listed after it are
exhaustive.

| Document | Superseded | Retained |
| --- | --- | --- |
| J17 v12 | A4: processes only through interruption (section 6.7). C: driver equality with development. B8: per-row decision and interruption list, now counts plus external reasons. G1.1: segment opening checks. G1.2: same-process transition. G1.3: file set. G1.5, G1.7, G2, G3, G6-G8. G5: fixed-file, metadata, final-hash, open-segment and event checks, replaced by sections 5 and 6. H1.2 and I1-I3: index, event and decision provisions, and I2 anomaly and missing-file aggregates, replaced by sections 4 and 7 | The two [FROZEN] rules opening G; G1.4, G1.6, G4; identity, configuration, input recomputation and STOP on mismatch of G5; preserved partial output; everything else |
| Wire contract v6 | Section 2 RecordRef/EventRef and layout of changed files; section 3 START/COMPLETE and metadata replacement; section 4 envelope and START/COMPLETE for overlength rows; section 5; section 6 metadata shape, environment v1 path and references to retired events, recovery and index; sections 7 and 8; section 9 as listed in section 7; matching tests in 10 | Payloads, path and byte rules, tolerance 1e-5, gate report, environment evidence per producing segment, N3 recomputation |
| Runner contract v4 | Section 1 R2 dependency; section 2 `--advance-to-P5` and `--operator-decisions`; section 3 first-P5 restriction and active environment hash; section 5 first-P5 process wording; section 4; section 6 driver and post-load sources as in section 8; section 10 event and decision rules; section 11 [FROZEN] START/COMPLETE markers and G1.5 closure; section 12 cases for retired mechanisms | Isolation, verified loading, numbering, gate schedule and payloads, write checks, frozen inference configuration |
| Ordering fixtures v3 (77 cases) | Entire set, retained as history | None; replaced by section 10 |
| Gate and post-load schemas v3, payload vectors v3 (39) | None | Unchanged |
| R1 contract v2 and table v1 | Expected current `gpu_driver` and `platform_version`; post-load expected source and hash, as in section 8; the R2 dependency of section 8 | Historical cross-checks and every other binding |
| P0 specification v4 | None; its reference to J17 G is read with this amendment for inference segments only | Everything |
| Analysis specification v4 | Index, event and attempt checks in sections 2 and 10.7 | Every calculation, population, gold rule and other synthetic test |
| Analysis architecture v7 | Index and event parts of sections 3, 4, 6 and 8 (N3); environment v1 path | Three-file design, producer environment check and gold barrier |
| Environment capture method v2 | Section 5 final destinations and matching PC5 entries, replaced by section 8 | Temporary names, script, schema, review and evidence rules |
| Numerical contract v2 and fixtures v2 | Environment reference identity only | All numerical content |

Further exceptions and clarifications:

- Section 8 replaces the active environment path and hash for every active
  consumer.
- Throughout N3, `final_records_verified` is read for
  `final_records_g5_verified`. The full P6 recomputation and the P8 count check
  remain. P8 does not replay tokenizers.
- `DECISIONS.md` provisions on O1 ordering and choice Y follow section 6.
- The 77-case file stays inventoried as historical specification evidence only.
- Both historical R1 artifacts stay in PC5.
- The reviewed unknown-reason and newline-suffixed-reason vectors must enter a
  reviewed P6/I/O or runner specification before the affected code freeze, as
  `DECISIONS.md` already requires.

R2, its 386 synthetic cases and related candidates are not adopted. They are
archived unchanged as development history and support no result or claim.

PC5 lists this amendment as a `specification`, together with J17 v12, whose
fixed path and hash are required by the frozen P0 tool. It also lists the new
evidence of section 8. Environment reference v2 is the only active reference.

## 10. Closed verification list

Synthetic, model-free tests for the runner, closure and log reader. Each states
the expected STOP or counts and the calls that must not occur.

1. Complete P4, P5 and closure.
2. Process interruption after a saved row, inside one model and between two
   models: continuation without regenerating it.
3. Incomplete tail: preserved in place, not used, counted.
4. Malformed LF-terminated line, or tail in a closed segment: STOP.
5. Duplicated, missing, extra or out-of-order key, including a later model
   started before an earlier one is complete: STOP.
6. Wrong prompt, input, token count, runner, model or parse identity: STOP.
7. Changed, shortened or missing inventory member, omitted predecessor or
   conflicting close: STOP. Simulated unanchored suffix loss and missing first
   segment with a declared incident: the system/unknown policy applies and
   automatic detection is never claimed.
8. Interruption of each creation and closure write: empty directories, partial
   metadata and interrupted closes are preserved. Records without producer
   evidence, passed gate reports without matching payloads even at zero rows,
   and altered post-load sources: STOP. LLM and NLI input mismatches are tested
   with all file links recomputed.
9. Missing reason, kind or inspection outcome: STOP before computation. Unknown
   cause, failed initialization during continuation, and interruption after the
   last P5 row are covered.
10. Two passed-gate interruptions on one key separated by a failed gate, then
    success: two exposures, one distinct key. Passed-gate interruption before
    loading with work remaining: one exposure. Full phase: none. An overlength
    key and all segment totals are reconciled.
11. Premature P5 and P4 after P5: STOP before allocation. Normal two-process
    transition, final-row recovery without inference, inert directory without a
    phase, and P5 gate STOP followed by P5 continuation: accepted.
12. Baseline inputs of 512 and 513 tokens; saved length different from the
    recomputed length: STOP.
13. Any of the 14,637 records missing: no manifest. Wrong attestation,
    inventory or history at P8: STOP before gold is opened.
14. Console and committed files contain no text, prediction or label. The
    external error log may contain library messages; the code adds no row
    content to them.
15. Environment mismatch, or campaign root inside the project: STOP.
16. One case for each other reachable STOP and each failed write, flush, fsync
    or read-back.

Still required: the analysis tests of specification v4 section 10, with 10.7
adapted to these segments; the numerical tests; the 39 gate-payload vectors,
with the reviewed unknown-reason and newline-suffixed-reason vectors; the
applicable R1 tests; and the identity and access tests of the retained clauses.

A further check is added only if its absence could make an identified number or
statement of the study wrong. This scope rule prevents open-ended
infrastructure work; it does not permit removing a listed check.

## 11. What is weakened

- Directory entries and confirmed lines are not proved to survive a power
  failure. An undetected loss of the newest rows would lead to recomputing them
  under the same frozen configuration, without a record of the first result.
- The files cannot prove whether the next row had been started. It is counted
  as a possible recomputation.
- The October preflight found 80/80 identical repetitions per model. This does
  not guarantee determinism on every test row.
- Development and test environments differ in Windows version and driver.

## 12. Required disclosure

The report must state: the date and reason of this amendment, and that it
followed development and preceded the test; the environment difference and the
repeated preflight counts and percentages; the numbers and kinds of
interruptions, exposed segments, possibly recomputed keys and incomplete tails;
the limitation of section 6.9; and that no power-loss durability is claimed.
Known interruptions are reported separately from file-derived exposures, and
operator declarations are reconciled with surviving evidence before P7. After
any `system` or `unknown` interruption, the report must state that confirmed
rows or entire segments may have disappeared, that earlier outputs may differ
and that the number of repeated keys may exceed the reported count.

## 13. Order of remaining work

1. Reviewer confirmation of the round 2 corrections, then freeze.
2. Environment capture, P0 synthetic tests and J8 preflight (section 8).
3. PC1: runner, baseline checks, closure, analysis and PC5 builder; independent
   review, with at most two rounds planned per file. An unresolved defect
   blocks the freeze and is decided by the operator.
4. PC2, PC3, PC4 and PC5 in the J17 order. The separately reviewed model-free
   runtime check of R1 section 3 is run on the campaign machine before P4.
5. P0-P8, run by the operator only.
