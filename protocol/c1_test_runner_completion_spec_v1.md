# C1 test runner completion specification v1

Status: DRAFT for operator approval. Repository path:
`protocol/c1_test_runner_completion_spec_v1.md`. It authorizes no code execution,
model load, test access or campaign phase.

Execution amendment v1 and runner contract v4 already fix most of the runner. This
document fixes only what they leave open. It changes no estimand, prompt, model,
generation setting, parser, metric or gate criterion. If it conflicts with a
frozen document outside the points listed here, the frozen document prevails.

## 1. Program and commands

One file, `c1_test_runner_v1.py`, launched by the operator with `python -I -B`:

| Command | Purpose | Writes |
| --- | --- | --- |
| `check` | Rehearsal without weights or test input (section 8) | One new report |
| `P4` | LLM generation | One new segment and its gate reports |
| `P5` | NLI baseline | One new segment and its gate reports |
| `P6` | Closure | `closure/output_manifest.json` |

Closure stays a separate operator command, as amendment section 7 requires. It is
in the same file because it repeats the same history and record checks: a second
implementation could disagree with the first.

`P4`, `P5` and `P6` require `--project-root`, `--campaign-root` and `--pc5`, whose
value must be `protocol/c1_pre_campaign_manifest_v1.json`. There are no default
external paths. No command accepts a gold or locked-source argument.

The runner loads the verified bytes of R23 and of
`c1_nli_baseline_checks_v1.py`. It copies none of their functions. The FrozenState
is built by `R23.verify_frozen_state`; the R23 command line is never called.

## 2. Declaration at every P4 or P5 launch

The operator gives exactly one of:

- `--uninterrupted`: first launch of the phase, with no incident since the last
  completed segment;
- `--resume process|system|unknown --resume-reason TEXT`.

For `system` and `unknown`, `--storage-inspection clean|problem` is also
mandatory. `problem` is always a STOP. With `clean`, the stored `resume_reason` is
`storage inspection: clean; ` followed by the text. The text must not contain test
content or predictions. Giving any of these options twice, `--uninterrupted`
included, is a STOP, and `problem`
prevails over every other value.

The runner checks what the files can show:

- `--uninterrupted` is a STOP if the phase already has a segment, or if the last
  segment of any phase is not `completed`;
- since the last segment with passed gates, no declaration may be less serious
  than an earlier one: `process` cannot follow `system` or `unknown`. An incident
  therefore remains visible after a failed initialization.

`P4`, `P5` and `P6` also require `--p0-report-sha256`. The operator copies the
value that P0 prints together with `RESULT: COMPLETE` and exit code 0. A report
file alone does not prove that P0 completed. A different hash is
`p1_p0_report_contract` before anything is created.

An incident between a completed P4 and the first P5 launch is declared on that P5
launch. An incident after a completed P5 is declared with one more P5 launch,
which verifies everything and closes without inference. `P6` requires
`--no-incident-since-last-segment`.

A missing or contradictory declaration is `resume_reason_required`. A reported
storage problem is `segment_history`.

## 3. Segment files

- `earlier_segments` is an array of exactly `{segment, files}`, by number.
  `segment` is the directory name. `files` is an array of exactly
  `{path, bytes, sha256}`, sorted by path, with the path relative to the segment.
- `files` in `segment_close.json` has the same shape and excludes the close itself.
- The hash keys of `segment_metadata.json` are `runner_sha256`,
  `parser_runner_sha256`, `j17_sha256`, `amendment_sha256`, `pc5_sha256` and
  `environment_sha256`.
- `process_id` is a string. `started_at` is UTC, `YYYY-MM-DDTHH:MM:SSZ`.
- After the metadata, empty `records.jsonl` and `errors.log` are created
  exclusively. Then the gates run.

**Close.** A controlled STOP after the metadata exists writes a `stopped` close. No
close is written after a failed write, an unexpected exception or Ctrl+C: the
segment stays abrupt, as amendment section 6.1 provides. `stop_code` is one of the
38 names of runner contract v4 section 12 or the five of amendment section 6.8.

**Wrong documents.** A close, gate report or metadata file that is complete JSON
with its final LF, but has a duplicate key, a number that cannot be represented, a
wrong shape or other bytes than the
canonical ones, is `segment_history`. Only incomplete JSON is an interrupted write.

**Payload folder.** The folder of a segment under `runner_gate_reports` is created
exclusively, once, after the metadata.

**Rows.** Each row is checked in memory, before it is written, with the same
function that checks it at a resume.

**Links.** Symbolic links, junctions and files with more than one hard link inside
the campaign folder are `path_contract`.

**One process.** From before the history check until its end, a `P4`, `P5` or `P6`
process holds an operating-system lock on one byte far beyond the end of the P0
report. That file exists before the first launch and its bytes do not change. A
launch that cannot obtain the lock stops with `segment_collision` before creating
anything. Two simultaneous processes would produce the same row twice, and the
campaign could not continue. Windows releases the lock when the process ends for
any reason.

## 4. Models and libraries

- P4, P5, P6 and `check` run with the Hugging Face libraries offline. The pinned
  revisions are already in the local cache. A missing file is a STOP, not a
  download.
- The seed is set as in the frozen preflight: before the first row of each model,
  and before the baseline pass, in every process.
- Before loading an LLM, the runner renders and tokenizes all its test prompts and
  applies the frozen BOS, end-of-turn and context-window checks of R23. A failure
  is `model_configuration`, before any output of that model.
- `check` records the SHA-256 of every weight file. P4 compares them before loading
  each model. A difference is `model_configuration`. The frozen configuration
  object does not depend on the weight values, so it cannot show altered weights.
- A folder with the name of a model repository in the launch directory is
  `p1_artifact_identity`, because Transformers would load it instead of the cache.
- The post-load object is checked under R1 contract v2 and
  `c1_test_runner_r1_type_correction_v1.md`.
- For P5 the expected object is `/effective_configuration` in
  `audit/c1_nli_baseline_technical_report_v1.json`. The 20 E3 hashes come from
  `protocol/c1_nli_encoding_reference_v1.json`. Both files must be in PC5 with
  their own kind, and the hash recorded in the first must equal the second.
- A non-finite baseline value is `nli_nonfinite`.

## 5. P1 report

- `identities` covers every PC5 artifact, R4-R26, R30-R33, every file listed by
  R15 and R21, and every source of the two R1 tables, each path once.
- PC5 must contain the P0 report contract, the gate payload schema v3 and wire
  contract v6. P1 validates the P0 report and the payloads against the first two.
- PC5 must contain both reports of section 8. Before creating anything, the runner
  requires that they passed and that both name its own SHA-256. The synthetic report
  must also cover the whole suite, name the SHA-256 of
  `c1_test_runner_tests_v1.py` listed in PC5, and give the totals of the approved
  suite, which are written in the runner. Otherwise it is `pc5_identity`.
- P1 reads the bytes of the development files only to hash them. Their rows are
  parsed only by P3 and E3, after P1 has passed.
- The local tokenizer and configuration files of the four LLMs must have the
  SHA-256 values recorded by the `check` report (section 8). A difference is
  `p1_artifact_identity`. This is the list of local file identities that wire
  contract v6 section 6 left to the closure contract; P6 repeats the check.
- `environment_checks` has the nine values of reference v2.
- `development_runtime_checks` has 56 entries: the 14 `active_runtime` fields in
  each of the four preflight metadata files bound by table v2. The historical
  sources of table v1 are still cross-checked in full. They are not reported as
  current checks, because their driver is intentionally different.
- `configuration_checks` has five entries, with role `post_load_source`: the four
  LLM objects against table v2, and the baseline object against the hash stored in
  its own report.

## 6. Validation of STOP reasons

In a gate payload and in the wrapper:

- `passed` requires `reason` null;
- `failed` requires `reason` to equal exactly one of the 38 names, with no
  trimming, case change or normalization.

Any other value is `gate_payload_identity`. The details of a failed payload are null
or conform to payload schema v3; otherwise the result is the same, also when the
declared reason is itself `gate_payload_identity`. The runner replaces details that
do not conform with null before writing. Two vectors are added to the 39 frozen
ones, which do not change:

| Case | Base vector | `reason` | Expected STOP |
| --- | --- | --- | --- |
| `failed_unknown_reason` | `failed_null_details_is_preserved_failure` | `"invented_reason"` | `gate_payload_identity` |
| `failed_newline_suffixed_reason` | same | `"p1_runtime_identity\n"` | `gate_payload_identity` |

## 7. P6 and the output manifest

P6 creates no segment. It repeats PC5, environment, P0 report, input, history and
record checks on all segments. It recomputes every prompt and encoding hash with
the tokenizers only, without weights or GPU inference. The manifest is prepared
and validated in memory, then written once, flushed and read back.

Exact shapes that amendment section 7 leaves open:

- `identities` has the wire v6 keys plus `amendment_sha256`. `references` lists,
  sorted by path, J17, R4-R26, R30-R33 and every PC5 artifact whose kind is not
  `code`. Locked-source hashes
  are not repeated: `p0_report_sha256` binds them.
- `segments` has `total`, `completed`, `stopped`, `abrupt`, `inert`.
- `interruption_kinds` has `process`, `system`, `unknown`, each counting the
  readable metadata files with that declaration.
- `exposed_segments`, `possibly_recomputed_keys`, `incomplete_tails` and
  `final_records_verified` are integers.

An empty `closure` folder, left by an interrupted P6, does not prevent a new P6 or
the P5 launch that declares the incident.

If `output_manifest.json` already exists, even partially, P6 stops with
`segment_closure` and changes nothing. Resolution needs a recorded decision.

P6 has no error log, because a new file would alter the inventory. An unexpected
error shows only its class name.

## 8. PC4

PC4 has two parts, both without weights, test input or gold:

1. **Synthetic tests.** `c1_test_runner_tests_v1.py` runs the closed list of
   amendment section 10, items 1-16 as they apply to the runner and closure, the
   41 payload vectors and the applicable R1 tests. It uses temporary directories,
   invented rows and fake models. P8 cases belong to the analysis tests.
2. **`check` on the campaign machine.** It runs the R1 runtime check, the
   environment and R1 source checks, the 320 development rendering comparisons and
   the 20 encoding comparisons, offline. It also records the SHA-256 of every local
   file of the four LLMs, weights included. It reveals a P1, P3 or E3 problem
   before P0, when no test input exists yet. It needs the committed PC2 reports and
   writes its report to a new directory outside the project.

Reports: `audit/c1_test_runner_synthetic_report_v1.json` and
`audit/c1_test_runner_check_report_v1.json`, both PC5 kind `runner_dry_run_report`.
They contain code hashes, versions, counts and outcomes, and no text.

## 9. Load-only check before the freeze

Fake models cannot show the exact in-memory types returned by a real load. Before
the runner is frozen, the operator runs a separate reviewed script once. For each
of the four LLMs it:

- loads the model with `R23.load_model`, as in the preflight;
- lists the location and type of every value that is not an exact built-in type;
- applies the type correction and compares the object and its hash with table v2;
- releases the model.

It uses no prompt, development row, test row or generation, and opens none of those
files, not even to hash them. It reads only the backend, model and end-of-sequence
policies (J8, J11, J13 v2) and table v2 with its four sources. The result is
technical evidence, not a campaign phase and not a replacement for PC4. If it
finds a difference, no expected value is changed and work stops for a decision.

## 10. Console and exit codes

The console shows command, phase, model, condition, row counter, hashes, counts
and final status. A STOP shows its code. It also shows what the code refers to, but
only if every word is a fixed name of the program (model, condition, gate, segment
or frozen file) or a row number. A usage error shows only the usage line and a
fixed message, never the arguments received. Library
messages, warnings and full tracebacks go only to `errors.log`.

Exit codes: 0 completed, 2 controlled STOP, 3 unexpected error, 130 Ctrl+C.
