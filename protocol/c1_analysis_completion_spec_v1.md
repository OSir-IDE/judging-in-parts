# C1 analysis completion specification v1

Status: DRAFT for operator approval. Repository path:
`protocol/c1_analysis_completion_spec_v1.md`. It authorizes no code execution,
test access, gold access or campaign phase.

Analysis specification v4, architecture v7, numerical contract v2 and execution
amendment v1 already fix the calculations, populations, gold rules and most of the
program. This document fixes only what they leave open. It changes no estimand,
population, interval, metric or gold rule. Its two departures from frozen wording
are declared in sections 4 and 9. Elsewhere, if it conflicts with a frozen
document, the frozen document prevails.

## 1. Files

| File | Content |
| --- | --- |
| `c1_analysis_v1.py` | Entry: verified loading and order of the P8 steps |
| `c1_analysis_io_v1.py` | Repository, campaign, gold and output checks; parser adapter |
| `c1_analysis_numeric_v1.py` | Frozen, unchanged: `d3eb4d457e121bf17a226013b08767ea9f36083c65495e445049c30f27981100` |
| `c1_analysis_synthetic_tests_v1.py` | The existing 38 numerical tests plus the groups of section 9 |

## 2. Command

```
python -I -B c1_analysis_v1.py --campaign-root PATH --p7-commit HASH --dataset PATH --split PATH
```

- The project root is the folder of the entry. No option has a default. A missing,
  unknown, abbreviated or repeated option is `arguments_invalid`.
- `--p7-commit` is the full commit hash, in lowercase. The commit must be `HEAD` or
  one of its ancestors.
- The three paths must be absolute, existing and outside the project. The two
  sources must also be outside the campaign folder. Before any campaign file is
  opened, links, junctions and files with a second name are rejected.
- The program never opens the split manifest and never parses PC5.

## 3. Authority of the expected values

| Value | Source |
| --- | --- |
| Two sibling modules | Literal hashes in the entry |
| R23, D-rule table, bootstrap matrix, dataset, split | Literal hashes in the I/O module, equal to the frozen documents |
| J17, amendment | Literal hashes, compared with the manifest identities |
| Four model IDs, repositories and revisions; baseline identity | Literals, compared with frozen policy J11 v2 and `c1_nli_baseline_checks_v1.py` by the tests |
| Environment reference v2, runner, PC5 | Manifest in the P7 commit, compared with the blobs of that commit |

At the P7 commit, the blobs of the entry, of its two modules, of R23, of the D-rule
table and of the matrix must also equal the bytes in use. The analysis is therefore
the one committed before gold is opened.

## 4. Order of P8

Every step must pass before the next. A failure is a STOP. Nothing is repaired.

**Before gold**

1. Isolated launch, options, allowlist of architecture v7 section 4, and hashes of
   both modules before either is executed.
2. P7 commit. `closure/output_manifest.json` is byte-identical to
   `audit/c1_test_output_manifest_v1.json` in that commit.
3. Runtime: the nine values equal environment reference v2.
4. Campaign folder: it contains exactly the inventoried files and the manifest, with
   equal hash, size and line count. `analysis` must not exist.
5. P0 input contract (861 rows, four fields, LF lines, hash in the manifest), then
   segment history, producer evidence and records (section 5).
6. Complete parse of every LLM record equal to the saved one. Baseline values under
   wire v6 section 4.2.
7. Aggregates recomputed from segments and records equal to those of the manifest,
   including 14,637 verified records.
8. Bootstrap matrix: hash, shape, type and range.
9. Creation of `analysis/` and of an empty `analysis/errors.log`.

**With gold**

10. Hashes of both sources, before either is parsed.
11. Split, set of the 861 test rows and 114 groups. The set must equal that of the
    input and of all 17 model-condition cells.
12. Gold labels of dataset and split equal for the 861 rows.
13. Calculation, final validation and output.

**Declared departure.** Architecture v7 section 3 lists the parse comparison and the
baseline values after the gold sources. Here they come before. They do not need
gold, and a defect found there must not cost the single analysis run.
The gold barrier becomes stricter; no result changes.

**One run.** An existing `analysis/` folder is a STOP before gold is opened. A STOP
before step 9 writes nothing, so P8 can be launched again after the cause has been
resolved. After step 9 the folder stays as it is, and another launch needs a
recorded decision.

## 5. What P8 verifies on the campaign

The analysis cannot load the test runner: architecture v7 allows only the listed
programs. It has its own reader, which checks:

- segments numbered from 1 without gaps, with only the five files of the amendment;
- each readable `earlier_segments` equal to the actual inventory of all preceding
  segments; each complete close equal to the actual files; no P4 segment after a P5
  segment; last P4 and last P5 segments `completed`; each interruption declaration
  valid under the rule that the runner applies;
- for each segment with records: readable metadata, the six identities equal to the
  manifest, passed gates, gate payloads with the reported hash, and, for each model
  that produced rows, a post-load report with the right identities, `equal` true and
  the same source and hashes as gate P1 of that segment;
- records in canonical bytes that form exactly the global sequence of amendment
  section 6.3, with no missing, repeated or additional key;
- envelope, payload keys and types, identities, and `source` equal to the input row;
  token count, end-of-sequence, finish reason and limit consistent with each other.

An incomplete final line is accepted only in a segment without a complete close. It
is counted and never used.

P8 does not repeat the P6 work that needs tokenizers: prompt hashes, encodings and
the decoding of the token IDs. For that it relies on the count attested in the
manifest, as wire v6 N3 provides. It does not validate the gate payloads again
against their schema, which P6 has done.

## 6. Gold sources

The rules of analysis specification v4 section 3 are unchanged. Two points are
fixed:

- **Lines of the dataset.** They are split exactly as in the frozen P0 tool: strict
  UTF-8 without BOM, CRLF and CR read as LF, then `str.splitlines()`. Another rule
  could give row *i* the label of a different row.
- **Same row.** For each test row, `hypothesis`, `premise` and `source` of the
  dataset line must equal the P0 input. This shows that prediction and gold label
  belong to the same example.

`exact_record_hash` is not used, because its method is unknown. In dataset lines
outside the test set, no field is read.

## 7. From records to the numerical module

| Numerical input | Origin |
| --- | --- |
| Validity, label and flags | Same field of the recomputed parse |
| D-rule `not_evaluable` | `d_rule_evaluable` is not true; label null |
| D-rule `invalid` | Evaluable and `d_rule_valid` false; label null |
| D-rule `valid` | Evaluable and `d_rule_valid` true; label = `d_rule` |
| Baseline | `status` and `predicted_label` of the record |
| `group_id`, `gold` | Verified split CSV |

## 8. Output

Everything is written only in `analysis/`. Both JSON files are first written
exclusively under provisional names, flushed and read back. Then they receive their
final names, metadata last, without replacing any file. After a STOP, an error or an
interruption, up to the end of the last message, the program removes the result files
that this run created, recognised by file identity (volume and file number); the folder
and `errors.log` stay. A file whose identity cannot be read, or that cannot be removed,
is kept and the outcome is `output_persistence`.

| File | Content |
| --- | --- |
| `errors.log` | Warnings and full tracebacks after step 9 |
| `c1_aggregate_results_v1.json` | The aggregate payload of the numerical contract |
| `c1_analysis_operational_metadata_v1.json` | Written last; certifies completion |

The metadata has exactly `report_type`, `report_version` (1), `status`
(`completed`), `started_at`, `finished_at`, `p7_commit`, `output_manifest_sha256`,
`program_sha256` (entry, two modules, R23), `input_sha256` (P0 input, matrix, D-rule
table), `gold_provenance` (`dataset_sha256`, `split_sha256`, `rows_compared` 861,
`labels_equal` true), `environment` (reference hash and nine values),
`windows_full_build` and `aggregate_sha256`. It contains no path. The operator
records the GPU driver version at P8 separately, as already decided.

No row-level file is written. The frozen documents permit one but do not require it;
it would duplicate test gold next to the predictions, and no result needs it.

The operator reviews the aggregate file and copies it unchanged to
`audit/c1_test_aggregate_results_v1.json`. The program never writes to the project.

**Console.** It shows steps, counts, hashes and final status. It never shows an
estimate, a label, a text, a row number, a path or an option value. An unexpected
error shows only its class. The program does not redirect the console streams. Exit
codes: 0 completed, 2 controlled STOP, 3 unexpected error, 130 Ctrl+C.

**STOP names**, besides the three of the numerical module:

| Group | Names |
| --- | --- |
| Start | `isolated_python_required`, `arguments_invalid`, `path_contract`, `program_identity` |
| Manifest | `p7_commit`, `manifest_identity`, `manifest_contract`, `environment_identity`, `inventory_mismatch` |
| Campaign | `segment_history`, `producer_evidence`, `log_format`, `log_sequence`, `log_identity`, `parse_mismatch`, `baseline_values`, `aggregate_mismatch`, `input_contract` |
| Matrix | `bootstrap_matrix` |
| Gold | `gold_source_identity`, `gold_source_contract`, `gold_row_set`, `gold_row_text`, `gold_label_mismatch` |
| Output | `analysis_exists`, `output_persistence` |

## 9. Tests and PC3 report

All data are invented. The complete harness adds to the 38 numerical tests:

| Group | Content |
| --- | --- |
| Loader | Hashes before execution, wrong hash executes nothing, unexpected `c1_analysis_` file, false `json.py` and `numpy.py` in the launch folder, no `sys.path` change |
| Parser | Real R23 on invented outputs; a trap on `runner_sha256()`; each of the 17 saved fields altered in turn |
| Complete run | 14,637 records, 1,143 invented source rows, 114 groups. Point results compared with separate reference code. Two runs give identical bytes |
| Interrupted run | Resumed segments, incomplete line, stopped and inert segments |
| Integrity | One altered invariant for each case of section 10.7 as adapted by the amendment, with other links recomputed so that the intended check is reached |
| Gold | Every case of section 10.7, plus a displaced dataset row and Unicode line separators |
| Boundary | Every STOP of steps 1-9 occurs without opening either source; no STOP leaves an aggregate file; inputs unchanged; writes only in `analysis/` |
| Console | No invented text or label is shown; one launch in a real Windows console |

Every failure case requires its exact STOP name. Invented files cannot have the real
hashes, so the harness replaces the expected hashes in memory. The production
programs have no option that does this.

**Declared departure.** The campaign folders of these tests are produced by the
frozen `c1_test_runner_v1.py` with the fake models of `c1_test_runner_tests_v1.py`,
which also reads the frozen baseline and load-check programs.
Architecture v7 section 4 does not list these files among the programs the harness may
load; this is allowed for the tests only. If analysis and runner read the format
differently, this shows it before the campaign. Folders written by hand would only
repeat the analysis author's reading. The analysis itself never loads the runner.

**Report.** `audit/c1_analysis_pc3_synthetic_validation_v1.json`, PC5 kind
`analysis_verification_report`. It contains the outcome of every test, test and
subtest totals, the 1,000 seeds, the replicate IDs, the hashes of the harness, of
every program loaded and of every frozen file read, and the nine environment values. `status` is `PASS` only if:

- every test ran and passed, with none skipped;
- the totals equal those of the approved suite, written in the harness;
- the environment equals reference v2.

A selection of tests can never produce `PASS`. An existing report is never
overwritten. The operator runs PC3. Before writing PC5, the PC5 builder must require
`PASS` and the same program hashes as PC5; that rule belongs to the builder.
