# C1 analysis implementation architecture v7 — CANDIDATE

Status: architecture proposal for review, not code or a validation report.
P0 component freeze reported by operator: commit 46310ff.
No production P0, real-data analysis, inference or PC3 execution is authorized.

## 1. Authority and evidence

[FROZEN] Operational authority remains the following unchanged documents:

| Document | Identity | Relevant sections |
| --- | --- | --- |
| protocol/c1_analysis_implementation_spec_v4.txt | SHA-256 4f20b797d8452e31f10f6adfb7c174616ccb5013458d8a6a549e86db38ce5077; freeze af151d6 | 1–10 |
| protocol/j17_test_execution_spec_v12.txt | SHA-256 9117c5e8c448c551918057b422ca6293e20baa5e3b88f031bfa93d1b63682234; freeze 5e24f53 | A2–A4, B9, G, H, I |
| c1_j13_runner_v4.py | SHA-256 028cebdcef5378de0de7447d89346f832b58e524004dad87a1e0fbc12416133d | parse_output and frozen D-rule lookup |
| protocol/c1_p0_materialization_spec_v4.txt | SHA-256 ba55f1c5413a10c1dbb6acb75c779c6acc4cf019dca3581bf3e1e47913b31e38; freeze 3ba6564 | shared PC5 schema, section 2a |

The analysis/J17/runner identities were checked on available safe copies
while preparing this proposal. Repository commits are operator evidence,
not a claim of direct access to the Windows repository.

[FROZEN] Four eligible LLMs, four prompted conditions, M=4. D-rule is
computed from D-matched intermediates, not a fifth inference condition.
NLI baseline and secondary contrasts remain descriptive; no new intervals.

[NEW] This proposal assigns responsibilities to modules. It adds no endpoint,
analysis population, resampling matrix or recovery authorization.
[OPEN] Concrete external file schemas and output field names need a shared
implementation contract, reviewed and frozen under PC1 before dependent code.
They must implement J17 and analysis v4 without changing their bytes.

## 2. Three-file design and dependency direction

[NEW] Adopt three production files. Names are proposed repository-relative
names, not already implemented files.

| File | Responsibility | Dependency |
| --- | --- | --- |
| c1_analysis_numeric_v1.py | Typed numerical contracts, metrics, bootstrap and serialization to bytes in memory; no I/O or random generation | Standard library and pinned NumPy only |
| c1_analysis_io_v1.py | Integrity, provenance, frozen-parser adapter and external output persistence | Numerical module supplied explicitly; shared wire contract |
| c1_analysis_v1.py | Isolated entry, verified module loader and P8 orchestration | Two hard-coded module hashes plus frozen parser identity |

[NEW] The numeric module receives validated objects and returns aggregates
or serialized bytes. Writing these bytes belongs to I/O, not serialization.
It opens no files, loads no models and generates no random numbers.
The I/O module cannot be implemented before the shared external-artifact
contract is reviewed. Pure numerical work does not depend on wire schemas,
but its fixture definitions/expected answers still require review first.

[NEW] Separate review artifacts are the synthetic harness, fixture contract,
result schema and protocol/c1_analysis_external_artifact_contract_v6.md.
They are not additional production package modules. Random generation is
confined to the synthetic harness; production has no synthetic/hash bypass.

## 3. P8 input pipeline and gold barrier

[FROZEN; Analysis 2–3] The production pipeline is strictly ordered:

1. Obtain the committed output-manifest bytes from an operator-designated
   P7 commit; establish its repository/commit identity and require the
   external closure/output_manifest.json to be byte-identical.
2. Verify the index and all inventoried external files by hash, byte size
   and declared line count. Inventory includes preserved fragments and
   temporary artifacts; it does not require five files in every segment.
3. Validate selected terminal events, exact record locations and hashes,
   unresolved attempts, segment-anomaly decisions and row resolutions.
   Recognize COMPLETE and recovered_without_recomputation. No repair or
   recomputation is possible in this program.
4. Check input/selected-record structural consistency and phase/model/
   condition/status coverage without opening gold sources.
5. Verify both locked source hashes before parsing either source. Only the
   operator-run P8 program opens them; no agent or PC3 test uses them.
6. Build T from split == test. Validate all frozen coverage/group rules;
   require the label-free input and every selected model-condition set,
   including the baseline, to equal T exactly, not merely have size 861.
7. Check dataset/split gold agreement for all 861 T rows, with exactly one
   top-level dataset label field and the exact four-class vocabulary.
   Dataset gold outside T is not extracted. Do not open the split manifest.
8. Recompute parsing, validate baseline predictions, compute point results
   and intervals, then serialize aggregate outputs.

[INTERP] Checks requiring T are completed after source verification; they
cannot demand a gold-source read before the manifest/index/event barrier.
No metric runs until every section-2/3 precondition has passed.

[NEW] Source handles and row-level objects remain external/in-memory; safe
aggregate diagnostics never include paths to locked sources, raw exception
messages, predictions, gold or record keys. Writes target analysis/ only.

[FROZEN; downstream reader contract] Projected input JSONL records end only
at byte LF. Require final LF, strict UTF-8 and per-record JSON parsing.
Never use str.splitlines() on projected input: U+0085/U+2028/U+2029 may be
literal JSON string characters. Dataset ingestion follows its own frozen
line-index contract; the projected-input rule is not silently imposed on it.
[OPEN] The shared wire contract will define line counting for every other
inventoried file, including fragments and non-JSON files, so runner/closure/
analysis cannot disagree on an inventory count.

## 4. Parser and execution dependencies

[FROZEN; Analysis 4.2] Import the verified runner v4 and call its
parse_output(condition, raw_generated_text, truth_lookup). Compare all
required J7 fields with saved parsing; any difference causes STOP.
Load the frozen D-rule table after its identity check; never rewrite the
parser or infer replacement rules from model output.

[NEW] Load the runner under a non-__main__ module name, registered before
execution for dataclass support. Import must not invoke its main(), dev
loaders, frozen-state campaign checks, model loaders or generation paths.
Static inspection shows inference-library imports are inside runtime
functions; the adapter does not call those functions. PC1 tests must prove
import safety and detect accidental calls to forbidden entry points.
[NEW] The parser adapter must not call runner_sha256(), whose __file__ read
is unrelated to parsing. Its parser identity comes from the verified bytes.
Add a synthetic trap that makes runner_sha256() fail if called; importing
and parsing fabricated outputs must succeed without invoking it.

[NEW] Launch entry and harness with python -I. The entry carries the exact
paths/hashes of its two sibling production files as literals. Read and hash
both files before executing either. Compile exactly those verified bytes;
register each module in sys.modules before executing its code. No ordinary
project import or sys.path modification is allowed. Load numerical first,
then I/O with an explicitly supplied numerical-module dependency.

The table has no entry-file hash, avoiding a self-reference. PC5 pins the
entry file and both modules; the entry's literals pin the modules.
The entry reads its own bytes and records its SHA-256 in external operational
metadata. The operator compares it with the committed PC5 identity. The
self-hash is not embedded in the entry and is not proof of its own authority. The
frozen runner is a separate permitted code dependency, loaded by the same
verified-byte procedure under a non-main name after its hash check.

[NEW] 'No import outside the table' applies to project implementation code,
not the interpreter's standard library or pinned installed NumPy dependencies.
The exact permitted project-code filenames are:
- c1_analysis_v1.py (production entry);
- c1_analysis_numeric_v1.py (numerical module);
- c1_analysis_io_v1.py (I/O module);
- c1_analysis_synthetic_tests_v1.py (separately reviewed synthetic entry);
- c1_j13_runner_v4.py (separately hash-fixed parser dependency).
Any other root entry beginning c1_analysis_ causes STOP. This rejects
unexpected analysis code rather than adding it to an import search path.
Unrelated repository scripts outside this namespace are not rejected.
The production entry executes only the two table modules; its I/O adapter
may load runner v4 separately. It never loads the harness. The harness may
load the reviewed production files explicitly for synthetic verification.
The allowlist is not a blanket permission to execute all five files.

[NEW] Tests prove: both hashes precede execution; hash failure executes
neither module; exact loaded project-module names match the permitted table;
module registration precedes execution; no sys.path additions; unexpected
analysis-namespace files cause STOP; fake json.py/numpy.py or module names
in cwd are never imported. Use AST checks for forbidden numeric imports and
runtime traps for accidental file reads/writes. Importing installed NumPy
is tested separately from numeric function execution; the latter must have
no filesystem I/O. AST checks alone are not a proof of purity.

[NEW D3] Compare the entire saved/recomputed parse dictionary: exact 17
keys, values and nested objects, including json_parse_error diagnostic text.
No diagnostic field is excluded or normalized to avoid a mismatch. Runner,
PC3 and P8 must use the same exact sys.version and Python implementation;
record that identity in the frozen environment reference. Any difference
causes STOP before production parsing or metrics. Never switch later to a
partial-field comparison because a real record failed the full comparison.
This follows the selected full-field interpretation of analysis v4 4.2.

[OPEN] Confirm actual Python/NumPy compatibility and pin the same environment
for the test runner, PC3 and P8 before PC1 freeze. Record sys.version, NumPy version and
platform in a frozen environment reference (PC5 kind reference) and PC3
report; compare actual identities before P8 arithmetic. Every segment's
readable metadata records environment_sha256. Runner segment opening and
P8 verify that reference's frozen hash AND the actual runtime fields, not
merely the existence of a correctly named file. Follow wire v6 E2 for crash
segments lacking readable metadata. Python/NumPy must not be updated from
campaign start through P8; an identity mismatch stops the process.
[NEW G1] Use the mandatory fixed environment-reference entry in the
P7-committed output manifest as P8's expected-hash authority. Verify current
reference bytes and the reference blob at that P7 commit against that hash,
then compare actual runtime and segment identities. Do not parse PC5 or
bootstrap the expected value from the segments. The reference path is
protocol/c1_execution_environment_reference_v1.json.
Review the exact environment-reference schema before implementing it. No compatibility claim is made here.
Standard-library and installed NumPy suffice; no inference package is needed.

[FROZEN interface] PC5 builder/direct consumers follow P0 section 2a.
This analysis cites that interface but does not acquire a new PC5 parsing
step solely because the schema was frozen after analysis v4.

## 5. Numerical design

[FROZEN; Analysis 5–9] Distinct functions implement each prescribed
population. No shared filter may silently replace paired-valid, all-row,
per-protocol, Q, P_B or valid-only baseline-comparison populations.

[NEW] Use one Estimate structure: original numerator/denominator evidence,
reduced exact rational value where defined, float64 value and a reason for
undefined values. Macro point estimates combine exact fractions before one
float conversion. Denominator-zero is expected undefined, not an exception.
Unexpected non-finite values cause STOP, never conversion to null.

[FROZEN] Transition decomposition uses exact integers, all 16 matrix cells
and prescribed switch groups. Check the identity before output.
Baseline matrices retain B9 orders: three-class order entailment, neutral,
contradiction; four-class dimensions explicitly retain their prescribed
order. [NEW] For B9.3, fix the previously unspecified 4x3 row order as
ambiguous, neutral, contradiction, entailment; columns entailment, neutral,
contradiction. This order must appear in the result schema. Do not reuse a
class order by matrix size alone.

[FROZEN] Canonical components follow first occurrence while scanning T by
ascending row_id. [NEW] I/O owns matrix ingestion: read bytes once, verify
the frozen SHA-256, then np.load(BytesIO(verified_bytes), allow_pickle=False).
Require shape (50000,114), dtype uint16 and entries in [0,113]. Pass only
the validated array to the numerical module; it opens no matrix file.
Matrix SHA-256:
ed81d1d4b2a55055ac7d44c978a241deb9f1f38cbc846fba745c31b293bd6918.

[NEW] Construct component multiplicities in int64, then weighted int64
sufficient statistics. Recompute supports and denominators per replicate.
Retain separate undefined masks. Never accumulate in uint16. Batch size,
if needed for memory, is an implementation parameter tested for invariance,
not a reason to omit or reorder replicates.

[FROZEN] Quantiles use float64 and numpy.quantile(method='linear') over finite
replicates only; the 0.95 availability threshold and M=4 probabilities are
unchanged. [INTERP] For B=50000, interval availability uses integer
arithmetic: finite_count * 20 >= B * 19, equivalent to finite_count >=47500.
Report the fraction separately; do not decide availability by rounded floats.
Undefined indicators are null; defined intervals touching zero
produce false. Nominal and adjusted directions remain separate.

## 6. Synthetic verification design

[FROZEN] Freeze definitions and test code under PC1 before PC3 execution.
The reviewed fixture contract will contain all parameters/expected answers.
No real RefNLI texts, labels, dev predictions or test records are fixtures.
The frozen bootstrap matrix is permissible resampling metadata, not gold.

| Suite group | Construction and independent oracle | Source |
| --- | --- | --- |
| Hand-computed metrics | Explicit small tables with integer expected counts and rational results; invalid/empty/support-zero cases | 10.1 |
| Transition property suite | Exactly 1000 datasets, seeds 0–999, none discarded; direct per-row switch/correctness oracle | 10.2 |
| Bootstrap equivalence | Synthetic 114 components; naive repeated-row expansion versus optimized weighted statistics | 10.3 |
| Canonical order | IDs intentionally ordered differently from first appearance | 10.4 |
| Intervals and undefined | Finite fractions below/at/above 0.95; direct quantile reference; zero bounds | 10.5 |
| Parser | Fabricated raw output plus saved fields; exact mismatch STOP | 10.6 |
| Integrity/provenance | Fabricated complete campaign tree and one defect per case; exact STOP reason, no metric output | 10.7 |
| Determinism | Two synthetic runs, separate output directories, exact aggregate-byte equality | 10.8 |
| Baseline | Hand-calculated 3x3, 4x3, 3x5 cases, zero predictions/support, invalid and ambiguous | 10.9 |
| Secondary reporting | Every contrast orientation, different valid sets, empty Q and all D-rule states | 10.10 |

[NEW, proposed generator for review] Seed 0 constructs an empty metric
population. For seed s=1..999, n=1+(s mod 861). A fresh random.Random(s)
performs exactly seven draws for each row, in this order:
1. gold index = randrange(4);
2. H candidate index = randrange(4);
3. D candidate index = randrange(4);
4. H-valid = randrange(5) != 0;
5. D-valid = randrange(5) != 0;
6. H-manipulation = randrange(4) != 0;
7. D-manipulation = randrange(4) != 0.
Class indices use ambiguous, neutral, contradiction, entailment. All seven
draws occur even when a prediction is invalid. Replace invalid candidate
labels with None only after all draws; never skip a draw based on validity. Invalid predictions are represented as absent,
not a fifth label. This suite tests transition arithmetic, not parser
validity or production source adapters. The fixture contract records this
algorithm, exact Python version and draw order before freeze.
Python identity remains [OPEN] until confirmed for the analysis environment. No random generation is
added to the production program.

[FROZEN] Equivalence uses real frozen-matrix row IDs
0,1,2,3,4,10,100,1000,10000,49999 and separately labelled synthetic rows:
all component 0; all component 113; each component once; 57 each of 0/113.
Compare integer statistics exactly and undefined masks exactly. Both oracle
and optimized values use the same final float64 ratio/mean order; finite
values must match exactly. The oracle expands rows and does not call the
optimized statistic builder. Synthetic matrix rows never enter P8 inference.

[NEW] Provide explicit bootstrap fixtures for: no paired-valid records in
component 0; paired-valid but no per-protocol records in component 113;
a gold class missing when only either extreme component is selected;
and a complementary fixture with all four classes supported. Exact row
lists, flags, class assignments and hand-derived expectations are fixed in
the fixture contract before code/test execution, not left to the harness.

[NEW] Exact integer valid-replicate counts 47499,47500,47501 of 50000
exercise the finite-fraction threshold. Counts must match the masks; do not
merely inject a precomputed fraction into the interval function.

[NEW] Integration fixtures contain all four model identities, all four LLM
conditions, baseline statuses and an invented 861-row T. They use fabricated
1143-row sources and 114 test groups, full segment/event/index structures,
and both terminal-event types. Negative cases mutate exactly one invariant.
Include G1.7 preserved incomplete segments with and without valid resolutions;
a resolved artifact anomaly never substitutes for row/event verification.

[NEW] Every failure test asserts the exact controlled STOP and absence of
aggregate metric output. An arbitrary exception does not count as PASS.
Unexpected errors and skipped required tests make verification incomplete.
Assertions include short/long CSV rows, duplicated label keys, stale record
hashes, missing+extra row swaps, Unicode non-LF separators, immutable input
bytes, protected-directory writes and null-versus-false distinctions.

## 7. Results and verification report

[FROZEN; Analysis 9] Aggregate result JSON: sorted keys, indent 2, UTF-8
without BOM, LF and final LF, allow_nan=False. Fixed array orders; no process
IDs, timestamps, elapsed time or output-dependent paths in result payload.
Row-level intermediates remain external; no repository export of them.
[OPEN] Specify exact schema, reason vocabulary and output filenames before
implementation. Each estimate must retain population evidence as required;
one general null must not hide which denominator or interval failed.

[NEW] Operational metadata and PC3 verification report are distinct from
the deterministic result payload. The report records every case/outcome,
all seed IDs, all code/contract/dependency hashes, matrix identity and runtime.
Full-suite success requires no failed/error/skipped required case.
The original report is preserved if validation fails; no silent replacement.
Only the frozen analysis-verification report satisfies the PC3 PC5 kind.
P0 reports remain references and cannot replace it.

## 8. Review and implementation sequence

1. Review this v7 and the shared deliverable: the shared external-artifact
   contract for runner, closure builder and analysis. Resolve its open items
   before writing integrity/provenance/adapter/orchestrator code.
2. In parallel after review, define pure numerical result and fixture
   contracts, then implement/review the numerical stratum. Its synthetic
   checks use invented inputs and do not declare the formal PC3 gate passed.
3. Implement the I/O stratum only against the reviewed shared wire contract.
   Review all production code, loader, test harness and fixed fixtures;
   freeze exact code/contract identities under PC1 before formal PC3.
4. Complete every PC1 component, then PC2 baseline technical checks, then
   authorized PC3 execution in the frozen order. Preserve all reports.
5. Review/freeze PC3 evidence, complete PC4 and commit PC5 before campaign.

Architecture v2 incorporates M1 (pure/I/O separation and wire contract
first), M2 (three files, explicit verified-byte loader), M3 (integer threshold)
and M4 (seven exact random draws). Architecture v3 added A1 (exact code allowlist), A2 (external operational
entry self-hash) and A3 (I/O owns verified-byte matrix loading).
Architecture v4 aligns the wire-contract v3 path, selects full-dictionary
parse comparison with an exact Python pin, and adds the runner_sha256 trap.
Architecture v5 aligns the wire v4 path and fixes the stale review-version
wording. It incorporates segment environment evidence and the campaign-wide
runtime pin requirement. Architecture v6 aligns the wire v5 path and states
G1's expected-environment authority explicitly. Architecture v7 changes only
the wire v6 reference and current review/version labels; its approved design
is unchanged. No module code has been written.

[INTERP; shared wire v6 N3] P6 performs the full G5 input-hash recomputation
under J17 I1. P8 verifies its committed aggregate attestation plus index,
events, record bytes and source consistency without loading tokenizers.
This preserves a trust boundary: P8 is not an independent rendering replay.
Builder tests must detect input/record mismatches with otherwise self-consistent
hash links; manifest commitment alone does not prove a correct P6 algorithm.

This candidate is a review document only. No code, tests, bootstrap
replicates, metrics or locked-source inspection were executed to prepare it.
