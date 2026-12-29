# C1 PC5 builder completion specification v1

Status: DRAFT for operator approval. Repository path:
`protocol/c1_pc5_builder_completion_spec_v1.md`. It authorizes no code execution,
test access or campaign phase.

Builder contract v2, P0 specification v4 section 2a and J17 A2 already fix the
manifest format, the required kinds and the order PC1-PC5. This document fixes only
what they leave open: the exact inventory, the checks on the reports, the command and
the failures. If it conflicts with a frozen document, the frozen document prevails.

## 1. Files

| File | Role |
| --- | --- |
| `c1_build_pre_campaign_manifest_v1.py` | The builder, at the name fixed by contract v2 |
| `c1_build_pre_campaign_manifest_tests_v1.py` | Its synthetic tests |
| `protocol/c1_pre_campaign_manifest_v1.json` | The manifest that it writes |

The builder uses only the standard library and Git. It imports or executes no other
project file.

## 2. Launch

The operator launches it once, after the PC2, PC3 and PC4 reports are committed:

```text
python -I -B c1_build_pre_campaign_manifest_v1.py
  --baseline-report-sha256 HASH --encoding-reference-sha256 HASH
  --analysis-report-sha256 HASH --runner-synthetic-report-sha256 HASH
  --runner-check-report-sha256 HASH
```

The five hashes are the reviewed identities recorded in `DECISIONS.md` when the
reports were frozen. All options are required, exactly once. There is no option for a
path, a kind or another inventory. The project root is the folder of the program.

## 3. Inventory

The inventory is written in the builder: path, kind and, except for the builder
itself and the five reports, SHA-256. No directory is scanned. It has 65 entries.

| Group | Entries | Hash comes from |
| --- | --- | --- |
| Frozen files listed in the annex | 57 | The builder |
| `c1_build_pre_campaign_manifest_tests_v1.py` (`code`), this document (`specification`) | 2 | The builder, fixed when they are complete |
| `c1_build_pre_campaign_manifest_v1.py` (`code`) | 1 | Its committed bytes |
| The five reports of section 4 | 5 | The options |

**Inclusion rule.** A file enters only if it is a PC1 program, its tests or its
specification, or if a frozen document or a decision requires it in PC5. The annex applies this rule.

**Left out on purpose:**

- Builder contract v1 and capture method v1, not active.
- Environment reference v1, its repeat capture and its comparison report. Amendment
  section 8 replaced these entries with the v2 files.
- Files that J17 section C already binds (R4-R22, R24-R26, R30-R33) and that no
  document requires in PC5. P1 verifies them from J17, and P6 lists them in the
  output manifest. R23 enters because it is imported project code.
- Freeze manifests of single components, except the repeated J8 preflight, which a
  decision requires.
- The report of the load-only check, already frozen and not required in PC5.
- `DECISIONS.md`, which changes in the commit that registers PC5.
- Any test input, gold, locked source, external data or per-row model output.

## 4. Report checks

Each report must have the hash given in its option, be strict UTF-8 JSON without
duplicate keys or non-finite numbers, and satisfy its row. Types are exact.

| Report and kind | Required content |
| --- | --- |
| `protocol/c1_nli_encoding_reference_v1.json`, `nli_encoding_reference` | `report_type` `c1_nli_encoding_reference`; `schema_version` 1; `producer_sha256` equal to the baseline program; 20 `rows` with distinct integer `row_id` |
| `audit/c1_nli_baseline_technical_report_v1.json`, `baseline_technical_report` | `report_type` `c1_nli_baseline_technical_report`; `schema_version` 1; `status` `passed`; `producer_sha256` equal to the baseline program; `encoding_reference_sha256` equal to the file above; `gold_accessed` and `test_accessed` false |
| `audit/c1_analysis_pc3_synthetic_validation_v1.json`, `analysis_verification_report` | `report_type` `c1_analysis_pc3_synthetic_validation`; `report_version` 1; `status` `PASS`; `selection` `all`; 82 tests and 1605 subtests; `environment_equals_reference` true; 82 outcomes in `tests`, all `passed` |
| `audit/c1_test_runner_synthetic_report_v1.json`, `runner_dry_run_report` | `status` `PASS`; `selection` `all`; 87 tests and 1199 subtests |
| `audit/c1_test_runner_check_report_v1.json`, `runner_dry_run_report` | `report_type` `c1_test_runner_check`; `schema_version` 1; `status` `passed`; hashes of the runner, R23 and the baseline program; 320 rendering and 20 encoding comparisons matched; `llm_local_files` and `llm_weights` with the four models and valid hashes; `weights_loaded`, `test_input_read` and `gold_accessed` false |

Common checks:

1. **Same versions.** The `sha256` object of the two synthetic reports names exactly
   the files that the frozen suites record, 25 for the analysis and 15 for the runner,
   each with its hash at `HEAD`. Three of them are not in the inventory. Other names
   are rejected without asking Git for those files.
2. **Same environment.** The nine values in the PC2, PC3 and PC4 `check` reports equal
   environment reference v2. The 14 package, GPU and driver values in the PC2 and
   `check` reports equal `active_runtime` in R1 table v2. The runner synthetic report
   records Python, NumPy, PyTorch and the platform name; all four must agree with the
   same two files.
3. **PC2 and PC3 before the PC4 `check`.** `project_head` in the `check` report is an
   ancestor of `HEAD`, and the two PC2 files and the PC3 report in that commit are the
   ones listed in PC5. The operator therefore commits the PC3 report before running
   `check`. The synthetic reports do not record a commit; their order is attested by the
   operator in `DECISIONS.md`.

The builder does not repeat what PC4 and P1 verify, such as the 20 encodings or the
effective baseline configuration. It does not judge the `limitations` of the PC2
report: it shows how many there are, and the operator has already reviewed them.

## 5. Order of the checks

1. Isolated Python, options, program name and folder equal to the Git root.
2. No tracked change, staged or not. The manifest exists neither on disk nor at
   `HEAD`. Untracked files are ignored.
3. For all 65 entries: the path is a normal file inside the project, without links or
   a different spelling. The working file and the blob at `HEAD` are identical and
   have the expected hash.
4. The report checks of section 4.
5. The manifest is built, written and read back.

All bytes are read once and every check uses those bytes. Git is called with
`--no-optional-locks`, without a shell, without `GIT_*` variables, and never from an
executable inside the project.

## 6. Output

The manifest has exactly the format of P0 section 2a: `manifest_type`
`c1_pre_campaign_manifest`, `schema_version` 1 and `artifacts` sorted by path, each
with `path`, `sha256` and `kind`. The bytes follow P0 section 5: UTF-8 without BOM,
sorted keys, indent 2, LF and final LF. The same commit and options give the same
bytes.

The file is created exclusively, flushed and read back. An existing file is never
changed. If writing fails or is interrupted, an incomplete file may remain: the exit
code is not 0, the next launch stops, and the operator removes the file. Only a run
with exit code 0 gives a valid candidate.

The console shows the commit, the number of entries for each kind, the number of PC2
limitations, the hash of the builder and the hash of the manifest. The operator
compares the builder hash with `DECISIONS.md`, reviews the manifest and commits it.
The builder does not stage, commit or launch anything.

| STOP | Cause |
| --- | --- |
| `isolated_python_required`, `arguments_invalid` | Launch |
| `project_state` | Root, Git, tracked change |
| `manifest_exists` | A manifest is already present or committed |
| `artifact_identity` | Path, working file, blob or hash; the path is shown |
| `report_contract` | Section 4; the report path is shown |
| `manifest_write` | Writing or read-back |

Exit codes: 0 completed, 2 STOP, 3 unexpected error, 130 Ctrl+C. An unexpected error
shows only its class. The console never repeats what the operator typed.

## 7. After PC5

A later change to any listed file requires renewed review, the applicable checks and a
new manifest (J17 A2). Because the inventory is written in the builder, a change to a
frozen file also requires a new builder version. This is intended: an obsolete
inventory cannot be produced by mistake.

## 8. Tests

All tests use a temporary Git repository with copies of the frozen files and invented
reports. They run no model and open no development, test or gold row.

| Group | Content |
| --- | --- |
| Complete run | Exact bytes, two identical runs, 65 entries |
| Real readers | The manifest, once committed, is accepted by the PC5 functions of the frozen P0 tool and of the frozen test runner |
| Inventory | Every path, kind and hash equals the annex; required entries of P0 and of the runner are present |
| Artifacts | Changed working file, changed blob, untracked, missing, link, different spelling, tracked change elsewhere |
| Reports | Each required value altered in turn; failed or partial report; duplicate key; wrong option; older program version; other environment; PC2 or PC3 files added or replaced after the `check`; extra file names never requested from Git |
| Boundary | Existing manifest preserved; failed or interrupted write; launch and options; nothing typed is shown; no other file or Git state changes |

Every failure requires its exact STOP. The builder has no PC gate of its own in J17 A2.
Its evidence is this suite, repeated during the review, plus the two readers, which
check the whole manifest again before P0 and before every inference segment.

## Annex. Frozen entries

**`code` (14)**

| Path | SHA-256 |
| --- | --- |
| `c1_analysis_io_v1.py` | `80f7e4b043b756e0d34413e8624745b46f91ca874a053139a4bd46d9ef767b45` |
| `c1_analysis_numeric_v1.py` | `d3eb4d457e121bf17a226013b08767ea9f36083c65495e445049c30f27981100` |
| `c1_analysis_synthetic_tests_v1.py` | `59af765f05434c4fdd8628256199148609b6695c451a2db333a6f9ac56a83af1` |
| `c1_analysis_v1.py` | `8ea00359172e505b1cc3f828a47c24d3f7b3b0622e2544ae4c724eb34a3c36b4` |
| `c1_capture_execution_environment_candidate_v1.py` | `c12ed90d6890935a9957c73516e0cc22f58a3759b52959c6433df68a35bbe458` |
| `c1_j13_runner_v4.py` | `028cebdcef5378de0de7447d89346f832b58e524004dad87a1e0fbc12416133d` |
| `c1_llm_load_check_v1.py` | `5b1daf4e2936f0f510cf772dd1dc16cfc28dfb57f1d863b3972471b241f85999` |
| `c1_nli_baseline_checks_tests_v1.py` | `6c6e4fd65b9b7a766a6c35f52a94d3bf13109e0dc4326de38f2ec38254ae5cbe` |
| `c1_nli_baseline_checks_v1.py` | `3001e134129b2fb27488ef09bd8f8a84729d35712affa2a32fac38662171f429` |
| `c1_p0_existing_8dot3_check_candidate_v1.py` | `4b936425ddee16fbe1fbde9d7ac2576e58e5323a50db6ed42880b2e0aeb6495d` |
| `c1_p0_materialize_test_inputs_v1.py` | `5d71ed8005c2e43900a0f6cc642af4cfad60a0af4e3ee4cfd647ebfbe7a1cf85` |
| `c1_p0_synthetic_tests_v1.py` | `9982fc80f8f0769a584ee2f7014b415a736bf266bf788b48c8b657141a91be1e` |
| `c1_test_runner_tests_v1.py` | `fb0bae4d0c21d330f5b1d56b3edd294f1903776f95e708d10e8a2b7b90cf9a99` |
| `c1_test_runner_v1.py` | `68693111443f752a5066d7cd6b9dfad476c3aadd77eaa6086feeb9c104b5ab40` |

**`specification` (28)**

| Path | SHA-256 |
| --- | --- |
| `protocol/c1_analysis_architecture_v7.md` | `350f478c12158ec3ba876fb3b3e3d5fcf1d9b584c03522023e49b0354765fdca` |
| `protocol/c1_analysis_completion_spec_v1.md` | `00b2352cd8176b5da95373fd41b9d4cd7e12b76e1da8e445d0f59e75c87f2be8` |
| `protocol/c1_analysis_external_artifact_contract_v6.md` | `d8e0fe3d9442af5216c94c32013c0ee55dce7923b5716b1ef0adb1ca2f218ef6` |
| `protocol/c1_analysis_implementation_spec_v4.txt` | `4f20b797d8452e31f10f6adfb7c174616ccb5013458d8a6a549e86db38ce5077` |
| `protocol/c1_analysis_numeric_fixture_contract_v2.json` | `d27e45e583b9dca540ca32c0668ab7a9c58a2ef24b351ea5cd4482d921e47ca9` |
| `protocol/c1_analysis_numeric_golden_payload_v1.json` | `edb584c8f744f858d3be94beb2a6554fd961c0a346199a0f464273423edf481a` |
| `protocol/c1_analysis_numeric_result_contract_v2.md` | `5ed91bbb7bdae9da37e2a4e7e997e708dbb40bc4cc2e08790f47caeeb42b0e76` |
| `protocol/c1_analysis_numeric_result_schema_v1.json` | `51147b96fc081c51ca7a07bb2160b454b70e9794b9b2e6d0682760cd42bcf485` |
| `protocol/c1_downstream_p0_reader_contract_v1.md` | `023b72ecaf1f31764f33f9b6315dff9567fa62af6b9edec9afafb91aab982144` |
| `protocol/c1_execution_amendment_v1.md` | `a9eba56dde8f95e2f4bc7fa8dbe9b819c01162616d51c48242b7d2487494a0be` |
| `protocol/c1_execution_environment_capture_method_v2.md` | `fd3e3eb759d731e2580dc6801ce8d24f786382c056b22a659f31de4855329b50` |
| `protocol/c1_nli_baseline_checks_spec_v1.md` | `18b43e2a9bb2db94cdbf4544cc8054b4feb23b9f7d170691132d2712daacb2a1` |
| `protocol/c1_p0_existing_8dot3_method_candidate_v1.md` | `ddda1c8462281ede2da5d50ac64ffbf409247644d91baf9e8fce98a95ed37324` |
| `protocol/c1_p0_materialization_report_schema_v1.json` | `6c8c386adceb5db89b25582df33fb1e1d9dcfea00c74b5a275e9260f6be10e50` |
| `protocol/c1_p0_materialization_spec_v4.txt` | `ba55f1c5413a10c1dbb6acb75c779c6acc4cf019dca3581bf3e1e47913b31e38` |
| `protocol/c1_p0_synthetic_fixture_contract_v1.json` | `a131b88e847ad0a7d14a5e8e8d4d6e7ddd8674cc4e42a24e94ae31348859b232` |
| `protocol/c1_pc5_builder_implementation_contract_v2.md` | `62447705c0f0cb1e840b1d01fee0e612d4f18724369ee185d9a5e5bca6979338` |
| `protocol/c1_test_runner_completion_spec_v1.md` | `963094a70fa69009327e4daed9740411854c70b54e1e7b03df4201e543e0b9d8` |
| `protocol/c1_test_runner_gate_payload_fixture_contract_candidate_v3.json` | `1b905e8fa424e2ef1c499efaa69fe21800c1990a954f9855d52744d22309eb63` |
| `protocol/c1_test_runner_gate_payload_schema_candidate_v3.json` | `28b3c9ef2f806e2184925ed7f1bd73561f5dd654028ed7b229efcde8da528135` |
| `protocol/c1_test_runner_implementation_contract_v4.md` | `93a750230e26fba9196599cbf50e77478d97a8eebfbc33d788216bfdfa5a7a8e` |
| `protocol/c1_test_runner_ordering_fixture_contract_candidate_v3.json` | `f431c49f76d5a2d7305a28e50fefe15c43db8c33d273dde608c35b00c24c2b98` |
| `protocol/c1_test_runner_post_load_configuration_schema_candidate_v3.json` | `185c9dc719d2161903a097fefec302ec7f2359a1177982f1313dddf3ac6a005f` |
| `protocol/c1_test_runner_r1_binding_contract_v2.md` | `b6f9d6101b3008e03c30e5f6fd4e559b372dd9f9bae7b704415c18accc80748b` |
| `protocol/c1_test_runner_r1_binding_table_candidate_v1.json` | `bbe5f5527a1676856a885d053147298ce1268867cc1167bdd7241406b15c2c30` |
| `protocol/c1_test_runner_r1_binding_table_v2.json` | `d441ffe7ce02b8c043355027a4a51f8fe1372d76bb559b126def0476fdef9c16` |
| `protocol/c1_test_runner_r1_type_correction_v1.md` | `85120938a3a78227c4e408e2a13c83eee6b60c493b0e728df6fa804cf87d3e6d` |
| `protocol/j17_test_execution_spec_v12.txt` | `9117c5e8c448c551918057b422ca6293e20baa5e3b88f031bfa93d1b63682234` |

**`reference` (15)**

| Path | SHA-256 |
| --- | --- |
| `.gitattributes` | `459da880b2b9f93f8777b7be3453d807609e6bdc5fd2ac8dc0e4affbe7d7107e` |
| `audit/c1_execution_environment_capture_validation_v2.json` | `fc710b896a9c1335071748b13142979c32ba0e6bff29c8e4347b528a01885457` |
| `audit/c1_execution_environment_repeat_capture_v2.json` | `d4d0538e591f95a818cf0f425498ba711dc2af9bf5e5127b591810a17c62bdc8` |
| `audit/c1_p0_existing_8dot3_validation_v1.json` | `f042a459087d4a51a0a12c6e70798a9d8e5c1b0b50ce3c76a114488339f00b89` |
| `audit/c1_p0_pc1_synthetic_validation_candidate_v1.json` | `751f600bb3d731e9b9b0204135dccf71270071c06aacd70a5e2fe013f9a9eeb1` |
| `audit/c1_p0_pc1_synthetic_validation_v2.json` | `7a2f38165cd84ead295af939fb062b4e9b58a665730e3620b0625b6df97ad989` |
| `audit/c1_split_structure_recon_validation_v2.json` | `9bec69974a3b892a74a62e5f8fc31ea11596e601ce81c7226843755e0030dfe7` |
| `protocol/c1_execution_environment_reference_schema_v1.json` | `adc4d7708cf5df785bddd1a5120e9d3f04399289bbcf81b4ba117c2c60c2d2ac` |
| `protocol/c1_execution_environment_reference_v2.json` | `d4d0538e591f95a818cf0f425498ba711dc2af9bf5e5127b591810a17c62bdc8` |
| `protocol/c1_j8_determinism_preflight_repeat_freeze_manifest_v1.json` | `7b9bbf9774a8dd232f390a0701b686536a3071bd55ea84507c833f62da81e2ce` |
| `protocol/c1_p0_combined_validation_decision_candidate_v2.md` | `e935f955cdb2f2b81e590b5ffbc7c2f92772e0f774cecc0f1c53f9e441d3c907` |
| `results/c1_j8_determinism_preflight_v4_repeat_v1/gemma2_9b_it/determinism_run_metadata.json` | `5bd476485227b6c252ea596a282e019ca7e5c185050ab864ac2ba2e4f4b1a940` |
| `results/c1_j8_determinism_preflight_v4_repeat_v1/llama3.1_8b_instruct/determinism_run_metadata.json` | `49a24342b2be65ed878d00a902806516f1262ed62e780ceb420bde916d7152f0` |
| `results/c1_j8_determinism_preflight_v4_repeat_v1/mistral_7b_instruct_v0.3/determinism_run_metadata.json` | `83cf12484a503be5f5432b3504a7dfe304f02dcec17750aff13cb3e11e185f5e` |
| `results/c1_j8_determinism_preflight_v4_repeat_v1/qwen2.5_7b_instruct/determinism_run_metadata.json` | `fda559eea21161c8a548f8d38e441ec6a3c2f0fd794b631900500c6f7e1199e9` |
