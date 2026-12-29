# C1 NLI baseline checks: producer specification v1

Status: approved by the operator for implementation on 2026-12-26; independent review
pending. It authorizes no code execution, model load or
test access. It implements J17 v12 sections B2-B6 and E3/E5 and closes the PC2
producer dependency left open by runner contract v4 (sections 1 and 9) and R1
contract v2. It changes no frozen rule. Tags: [FROZEN] fixed elsewhere;
[NEW] chosen here.

## 1. Scope

[FROZEN] PC2 checks the baseline on 282 label-free development rows and six
invented pairs. No gold, test data or accuracy is involved.

[NEW] One file, `c1_nli_baseline_checks_v1.py`, has two uses:

1. **PC2 program**, launched by the operator:
   `python -I -B c1_nli_baseline_checks_v1.py --project-root <path> --output-dir <new path>`
2. **Module for P5.** The test runner loads the same verified bytes and calls the
   same functions for identity, loading, encoding, seeding and inference. The
   baseline is therefore implemented once, and what PC2 checks is what P5 runs.

Importing the module has no side effect: no model library import, file access or
seed change.

## 2. Fixed identities

| Item | SHA-256 |
| --- | --- |
| `protocol/j17_test_execution_spec_v12.txt` | `9117c5e8c448c551918057b422ca6293e20baa5e3b88f031bfa93d1b63682234` |
| `protocol/c1_test_runner_r1_binding_table_v2.json` | `d441ffe7ce02b8c043355027a4a51f8fe1372d76bb559b126def0476fdef9c16` |
| `c1_j13_runner_v4.py` (R23) | `028cebdcef5378de0de7447d89346f832b58e524004dad87a1e0fbc12416133d` |
| `data/refnli_c1/refnli_dev_inputs.jsonl` (R24) | `cd2dbc669cf3da4ae3d53cd9d4f4fb6420e3c81cc6953d3f8cfdefae0c02b551` |
| `audit/c1_nli_baseline_dev_length_check_v1.json` (R25) | `354347931538031e37bd3eb7b27cfc094b5487e47103846dfb15b54b2c33739a` |
| `protocol/j17_nli_baseline_synthetic_pairs_v1.jsonl` (R26) | `261cc52ee37c04058dc5d17e32b4144a28504fb915279dc825bda570604dafd9` |

[FROZEN] Repository `MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli`,
revision `b3546ea6b0346eb6f8d5d68b13c7dc6d0376b3d7`.

[NEW] Local snapshot files at that revision, hashed on 2026-12-26 without loading
the model. The snapshot must contain exactly these files. The tokenizer,
config and model are loaded from that directory. The complete set is checked before
the first load and again immediately after the model load. A difference in names or
hashes found by either check causes STOP:

| File | SHA-256 |
| --- | --- |
| `config.json` | `7f9d420b616691c5b575bab8839719aefbddc656d8e1316519414b097ce43e3d` |
| `model.safetensors` | `c03cd208bf920b4fbbb182a0535859a566e8acc3477d2b536bf87b769978524b` |
| `tokenizer.json` | `7aa118770f066a74530d161c7d0b994d0629cc0ff3a0df213f184192773f960a` |
| `tokenizer_config.json` | `556a192d83e3edb45a09a6207095dd9295c3b2279062e5cc430feac4cb7a0817` |
| `spm.model` | `c679fbf93643d19aab7ee10c0b99e460bdbc02fedf34b92b05af343b4af586fd` |
| `special_tokens_map.json` | `fcfbeb4e25cd37fb5b8030406394253b245230fd3b552750092bab7d24d827da` |
| `added_tokens.json` | `cd0141b19e809eb963a8f8244fad72530233f729e1f6960d281e1fbb3537b2fb` |

## 3. Order of the PC2 run

1. Isolated Python. The project HEAD is recorded and the program bytes equal its
   committed copy. The output directory does not exist and is outside the project.
2. Every identity of section 2 is verified before its bytes are used.
3. The nine `active_environment` values of table v2 are compared exactly.
4. [FROZEN] TF32 is disabled and deterministic algorithms are not enabled. The
   fourteen `active_runtime` values of table v2 are then compared exactly.
5. Tokenizer and config are loaded offline and the B2 identity is verified.
6. All 282 rows and six pairs are encoded (section 4).
7. The model is loaded once and its configuration is verified (section 5).
8. The seed is reset and pass 1 runs over the 282 rows; the seed is reset and
   pass 2 runs; the seed is reset and the six pairs run once (section 6).
9. The two output files are written (section 7).

Rows run by ascending `row_id`; pairs run in file order.

## 4. Encoding

[FROZEN] `tokenizer(premise, hypothesis)`, special tokens added, no truncation or
padding, text exactly as stored. The operational limit is 512 tokens. The hash
follows E5: compact JSON array of input token IDs, no LF.

[NEW] The 282 lengths must reproduce R25: minimum 28, maximum 128, none above 512.
R25 used the same tokenizer and versions, so a difference is an encoding defect:
STOP. An invented pair above 512 tokens is also a STOP. Both checks precede the
model load. All tokenizer outputs are passed to the model.

## 5. Loading and effective configuration

[FROZEN] GPU 0, FP32, no quantization, offload, autocast or fallback.

[NEW] **Explicit FP32.** The stored weights are FP16 and the library default keeps
the stored type. Loading therefore requires all of the following:

- `AutoModelForSequenceClassification`, `dtype=torch.float32`,
  `device_map={"": 0}`, `trust_remote_code=False`, `use_safetensors=True`,
  `local_files_only=True`, with the hub libraries set offline before import;
- no missing or mismatched weight. Otherwise part of the model, for example the
  classifier, could be randomly initialized without an error;
- class `DebertaV2ForSequenceClassification`, `eval()` mode, every parameter on
  `cuda:0`, and exactly 435,064,835 parameters, all `torch.float32`.

[NEW] The **effective configuration object** has exactly these keys. It is the
complete object that P5 must reproduce:

`repo_id`, `revision`, `snapshot_files` (file name to SHA-256), `model_class`,
`model_type`, `labels_by_index`, `label2id`, `max_position_embeddings`,
`tokenizer_class`, `tokenizer_is_fast`, `tokenizer_model_max_length`,
`pair_order`, `add_special_tokens`, `truncation`, `padding`, `max_input_tokens`,
`requested_dtype`, `parameter_numel_by_dtype`, `parameter_devices`,
`unexpected_weight_keys` (sorted), `effective_attention_implementation`,
`batch_size`, `training_mode`, `inference_mode`, `autocast_enabled`, `runtime`.

`runtime` is the 14-field result of `R23.runtime_metadata(torch)` with one
explicit conversion: `pytorch` becomes `str(torch.__version__)`. PyTorch returns a
`TorchVersion`, a subclass of `str`, with the same text. Exact built-in types are
then checked in memory before serialization. The hash uses the canonical byte rule of
runner contract v4 (compact, sorted keys, ASCII, no final LF).

## 6. Inference and checks

[FROZEN] Batch size 1, `torch.inference_mode()`, seed 20260928 for Python, NumPy,
PyTorch and CUDA before each pass. Three logits in index order; probabilities are
their softmax; the label is the highest logit, lowest index on an exact tie. A
non-finite value causes STOP. There is no retry.

[NEW] Probabilities are computed with `torch.softmax` on the FP32 logits. Every
result must also satisfy the frozen value check of wire v6 section 4.2 (absolute
tolerance 1e-5), so that a record P5 would later reject is found here.

Interpretation, fixed before the run:

| Outcome | Consequence |
| --- | --- |
| Different label between passes | [FROZEN] Reported as a limitation; does not block |
| Different logits, same label | [FROZEN] Maximum absolute difference reported; does not block |
| Unexpected label on an invented pair | [FROZEN] Investigated and reported; pairs, model and settings do not change |
| Any identity, configuration, encoding or finiteness failure | STOP |

## 7. Output files

[NEW] Both use the frozen report format: UTF-8 without BOM, sorted keys, indent 2,
final LF, no NaN. Each is written exclusively under the final name plus `.partial`,
flushed, read back and compared, then renamed without overwriting as the last act.
A remaining `.partial` file is evidence of a failure, not a result. The encoding
reference is written first; the technical report cites its hash and is written
last. A run without a valid report is not a PC2 result.

After operator review the unchanged bytes are registered at the paths below.

### 7.1 `protocol/c1_nli_encoding_reference_v1.json`

PC5 kind `nli_encoding_reference`. Keys: `report_type`, `schema_version`,
`repo_id`, `revision`, `development_input_sha256`, `producer_sha256`, `encoding`,
`rows`. `rows` contains the 20 lowest development `row_id` values in ascending
order, each with `row_id`, `input_token_count` and `encoded_input_sha256`.

Fixed values, exact in type: `report_type` is `"c1_nli_encoding_reference"`,
`schema_version` is the integer `1`, and `encoding` is
`{"add_special_tokens": true, "hash_input": "compact_json_input_ids_utf8_no_lf",
"padding": false, "pair_order": ["premise", "hypothesis"], "truncation": false}`.

### 7.2 `audit/c1_nli_baseline_technical_report_v1.json`

PC5 kind `baseline_technical_report`. `report_type` is
`"c1_nli_baseline_technical_report"` and `schema_version` is the integer `1`. Keys:

- `report_type`, `schema_version`, `status` (`passed`), `project_head`,
  `producer_sha256`, `started_utc`, `finished_utc`;
- `sources`: path and SHA-256 of every item in the first table of section 2;
- `encoding_reference_sha256`;
- `environment`: the nine values, plus the full Windows build with its update
  revision, recorded for information;
- `effective_configuration` and `effective_configuration_sha256`;
- `development`: `rows`, `passes`, `min_tokens`, `max_tokens`, `rows_over_512`,
  `identical_labels`, `identical_label_percent`, `max_abs_logit_difference`,
  `rows_with_identical_logits`, `ties_pass_1`, `ties_pass_2`;
- `synthetic_pairs`: for each pair `case_id`, `expected_label`,
  `predicted_label`, `logits`, `probabilities`, `tie`, `as_expected`;
- `limitations`: fixed codes `label_mismatch_between_passes` and
  `unexpected_synthetic_label`, or an empty list;
- `gold_accessed`, `test_accessed`: both `false`.

[NEW] The report contains no development text, per-row prediction or label
distribution. Development predictions stay in memory and are discarded.

## 8. Use in P5

- E3 takes its 20 expected hashes only from file 7.1.
- The P5 post-load report cites file 7.2 with pointer `/effective_configuration`.
- The code cannot contain the hashes of these two files, because PC2 runs after
  the code is frozen. The runner takes them from the committed PC5 manifest.
- PC2 runs only when all PC1 code is frozen. Any later change to this file
  requires renewed review and a new PC2.

## 9. STOP

After a STOP the program prints only `STOP: <code>` and, where relevant, a `row_id` or
`case_id`, source path or field name. A library error adds only the exception
class name, never its message. Library log messages are silenced
during loading; a library progress bar without row content may appear. Once the
technical report is published the outcome is PASS, and a failure while printing the
summary does not change it. Text and predictions are never shown. No valid report is written
after a STOP.

Codes: `isolated_python_required`, `project_state`, `output_directory`,
`source_identity`, `environment_identity`, `runtime_identity`,
`snapshot_identity`, `baseline_identity`, `input_encoding`,
`development_encoding`, `model_load`, `model_configuration`, `nonfinite_value`,
`prediction_values`, `report_write`, `unexpected_error`.

A repeated PC2 run needs a recorded reason and uses a new output directory. A
completed run is not repeated to obtain a better result.

## 10. Synthetic tests (closed list)

Model-free, with invented rows and a fake tokenizer and model:

1. Complete run: expected counts, order, seed resets and file bytes.
2. Import without side effects.
3. Each source, snapshot, environment or runtime mismatch: STOP before loading.
4. Wrong label order, label count, tokenizer class or length limit: STOP.
5. A FP16 parameter, a parameter off GPU 0, a missing or mismatched weight,
   wrong parameter count, training mode, snapshot changed during loading: STOP
   before inference. Library log messages during loading are not shown.
6. Inputs of 512 and 513 tokens; lengths that differ from R25: STOP in PC2.
7. E5 hash on hand-written token IDs; premise and hypothesis swapped.
8. Tie on two and three logits; NaN and infinity; probability outside tolerance.
9. Different labels and different logits between passes: reported, not STOP.
10. Unexpected invented-pair label: reported, not STOP.
11. Existing output directory, or one inside the project: STOP without writing.
12. Interrupted or unverifiable write: no valid technical report.
13. No text or per-row development prediction in console or reports.

These tests do not prove that the real library reports weights, types and
versions as expected. Only the PC2 run on the GPU shows that.
