# C1 test-runner implementation contract v4 - CANDIDATE

Status: DOCUMENT REVIEW REQUIRED. No implementation, inference, PC4 run,
campaign access or repository mutation is authorized by this package.
Proposed repository path: protocol/c1_test_runner_implementation_contract_v4.md.

## 1. Authority, scope and unresolved dependencies

[FROZEN] J17 v12 governs PC1-PC5 and P0-P8. The external wire contract v6
governs stored bytes and references. Architecture v7 governs analysis only;
this document does not change its three-file loader or the analysis entry.
The approved numeric contract v2 and four future harness additions remain
unchanged. Baseline technical-check code and P6 closure-builder code remain
separate PC1 components; this document does not implement either of them.

Authority identities are in RUNNER_CONTRACT_REVIEW_v4.md. All authority
copies in references/ are byte-identical local reference copies, not new
freeze artifacts. Operator commits a67a7fa, 7caee5d and b95bde9 are reported
evidence, not independently inspected Git objects in this author workspace.

[FROZEN] Historical c1_j13_runner_v4.py (R23) remains immutable. The proposed
test runner is c1_test_runner_v1.py, a distinct file with its own future hash.
No frozen development output is rewritten. No module in this package is a
test runner or a candidate executable.

[NEW] Every new field, path, ordering rule and STOP name in this document is
an implementation proposal. [INTERP] identifies an interpretation of the
authorities; [OPEN] identifies a dependency that prevents code freeze. A
static PASS on this document does not establish functional PASS or PC1.

[OPEN R1] Before implementing P1, enumerate the exact authoritative JSON
pointers for development runtime/configuration evidence in R7/R14/R21 and
their referenced reports. Supply a reviewed, hash-identified binding table:
field, repository-relative source path, source SHA-256, JSON pointer, value
type, model/phase applicability. Cross-check all applicable development
reports, not only a convenient one. Values are not inferred from the current
machine. Conflicting or absent authoritative evidence is STOP, not repinning.
This package provides report shapes, not that uninspected binding table.
The FIRST binding must reconcile every recorded development `python` value
(R23 compares it with platform.python_version()) with pinned version 3.14.4
and the complete sys.version in the environment reference. Extract version
components from that verified reference. If development evidence differs,
the two authorities conflict: STOP and submit the conflict for review. Do not
bypass R23's check or silently accept the newer pin. These development source
reports are not in this ZIP; no actual compatibility is asserted here.

[OPEN R2] J17 G1.5 requires an fsync of the segment directory after atomic
metadata replacement. The target is Windows. The exact Windows durability
adapter and its reviewed synthetic fault tests must be supplied before
runner code freeze. No claim is made here that os.fsync on an ordinary
Windows directory is supported. Do not silently omit the frozen operation,
pretend success, or substitute a weaker guarantee without explicit protocol
review. No durability capability probe is authorized by this draft.

[DEFERRED] PC2 produces the actual B6 reports and 20 NLI input hashes. Their
producer contract must define final paths and schemas before the PC5 builder
is implemented. P1/E3 consume those reviewed identities, never placeholders.

## 2. Launch interface and isolation

[NEW] Proposed campaign invocation: python -I -B c1_test_runner_v1.py with
required --project-root, --campaign-root, --pc5 and --phase (P4 or P5).
No default external path. --pc5 resolves to a committed repository artifact.
--campaign-root is supplied by the operator; fixed relative wire paths are
resolved under it. The runner receives no locked-source or gold argument.
New-process continuation is an explicit operator launch, never an auto retry.
Optional --advance-to-P5 is allowed only with --phase P4 and explicitly
requests the same-process transition after successful P4 verification and
closure. Without that flag a completed P4 invocation stops at P4.
Optional --operator-decisions names an external, read-only proposal file.
Its closed input schema and inspector integration belong to the P6 builder
contract and must be reviewed before this option is implemented.
An existing event is reused by its verified EventRef, not re-appended.

[FROZEN] PC4 has a separate model-free mode that must not read any test input
or gold. The campaign interface above does not authorize PC4 execution.
[NEW] The later PC4 contract must use fabricated adapters and inputs; merely
turning inference off while reading the real campaign inputs is prohibited.

[NEW] Do not add project paths to sys.path. Read R23 bytes, verify the fixed
hash, compile those exact bytes and register its module in sys.modules before
execution. Do not import it as __main__. Verify every project dependency by
its PC5 identity before executing its bytes. Normal installed-library and
stdlib imports remain allowed. Unlisted project-code imports cause STOP.
Reject byte replacement between identity checking and execution by retaining
the verified bytes. The loader test includes malicious local stdlib shadows.

[FROZEN] Reuse frozen functions for substitution, native rendering,
tokenization, effective GenerationConfig, model loading, decoding, finish
reason and parsing. Never copy/patch them to bypass a frozen check.
[NEW] Build FrozenState explicitly from hash-verified protocol artifacts and
the frozen truth table. Do not call the historical runner main or its dev
generation workflow. Inspect each reused helper's transitive file effects.
Do not use runner_sha256() as a parser operation. Test its fail-on-call trap.
The test-runner hash in new payloads identifies the new runner, not R23.

## 3. Read-only preallocation barrier

[FROZEN; wire 6 M1] Before campaign writes or consuming a number, validate:
isolated runtime; the campaign-root containment/isolation gate; committed
PC5 identity; environment-reference hash against PC5; its schema and all nine
actual runtime fields against the frozen reference. The environment pin is
8feacb2e84e207bb5a6a19271ba0571038402be49fc83c66afbc069d460b1841.
No Python, NumPy or Windows-build change may be accepted silently.
Environment verification is read-only and is not full P1.

[NEW] Read-only Git uses an absolute verified Git executable outside the
project, --no-optional-locks and captured output; remove inherited GIT_*
environment overrides. No shell, staging, commit or checkout. Working-file
and authoritative Git-blob identities must agree for PC5 and its artifacts.
head_blob_sha256 means SHA-256 of the actual blob CONTENT bytes, not its Git
object identifier. The runner reads its own __file__ bytes and computes
SHA-256, comparing it with its unique code entry in PC5, working bytes and
HEAD blob content before campaign data reads. Report this actual identity in
payloads/metadata. No self-hash literal or runner-v4 hash substitutes for it.
Do not open R27-R29 to verify their hashes: their evidence comes only from
the approved P0 report. A failure before allocation prints only safe code
and phase; no earlier segment is modified to log it.

[FROZEN] Validate campaign-wide numbering and fixed directory syntax before
exclusive allocation. Gaps, unknown entries, collision or number >9999 are
STOP. Directory creation success consumes the next number; selection of an
integer in memory does not. A concurrent collision is STOP, never a retry
with another number. Concurrent writers are prohibited.

[NEW] Also reject a P4 launch BEFORE allocation if any P5 segment exists.
The FIRST P5 segment can be allocated only in the verified P4 process after
all required P4 keys are terminal-complete, fully G5-verified and P4 is closed.
A direct new-process --phase P5 launch with no earlier P5 segment is STOP
before allocation. To start the first P5 in a new operating-system process,
launch P4 verification with --advance-to-P5: it allocates a fresh P4 segment,
runs P4 gates/G5, performs no completed-row regeneration, closes and then
crosses the verified barrier. Later --phase P5 launches are continuations
only; they repeat G5 and cannot repair/recompute P4. This conservative
first-P5 restriction is [NEW], not a claim that J17 requires that CLI form.

## 4. Total ordering O1

[NEW] Apply this single sequence to each newly allocated P4/P5 segment:
1. Exclusive segment directory creation.
2. Initial open metadata, binary write, flush, fsync, exact read-back.
3. Exclusive empty records.jsonl, events.jsonl and errors.log, preserving
   every remnant on failure. No append to earlier segments.
4. Applicable gates, in order; persist each typed gate-payload report.
5. Persist the one wire gate_report.json, flush/fsync/read-back. If any gate
   failed, STOP here; no management event or inference START is appended.
6. Read-only check of supplied operator proposals against actual preserved
   bytes and previously recorded authority; validate the declared cases.
7. Append/flush/fsync ONLY new operator_segment_decision ARTIFACT events,
   then read-back/hash-verify them. Existing ARTIFACT decisions are verified
   and reused, never duplicated. An artifact stop_campaign stops here.
   Do not persist any operator_row_decision at this stage.
8. Full G5 verification of all prior segments, events, records, input hashes
   and effective configurations. An artifact decision waives none of these.
9. Immediately after successful G5, check validated ROW stop_campaign
   proposals before any recovery, model load or pending-key computation. If
   present, choose the first by canonical key/START order, persist/read-back
   its operator_row_decision, then operator_stop_campaign STOP, no START.
   This terminal action has no same-segment recomputation-scope exposure.
   Otherwise append explicitly authorized G6a recovery events only for
   uniquely positioned, complete, verified original records.
10. Establish all phase prerequisites and the ordered pending-key set.
11. Load the required model only after gates/verification, checking effective
    model configuration before its first START; for LLMs this is the frozen
    R23 loader, and for NLI it is the separately reviewed B2/B5 implementation.
12. For a key needing G6b/c authority, revalidate its supplied proposal and
    persist its operator_row_decision ONLY NOW, after G5 and that model's
    effective-configuration verification. Only action=recompute reaches
    this step; stop_campaign was handled immediately after G5 at step 9.
    Write START immediately after decision read-back/hash checking,
    referencing that same-segment event; then computation -> record -> COMPLETE.
    A never-started key begins with original START and needs no decision.
    Row decisions are not bulk-written ahead of subsequent model loads.

[INTERP; J17 G1.7/G5 and E1/E3] "Before any computation" here means before
any resumed row inference, including a recomputation. Technical validation,
development rendering/encoding gates and re-rendering saved inputs are
necessary before that boundary. This interpretation is explicitly proposed
for independent review; it does not authorize test inference during a gate.
Proposal validation in step 6 cannot manufacture G6a authority or accept an
unverifiable record. Ambiguous candidates, changed immutable descriptors or
duplicate decisions remain STOP. G5 at step 8 is still independently required.
G5 validates all terminals and classifies unfinished attempts under G6. A
G6b/c attempt with a validated supplied proposal can remain PENDING IN MEMORY
until step 12: it is not terminal, permission to infer, or acceptance of
unverifiable bytes. An unfinished attempt without the necessary proposal is
STOP. Terminal inconsistencies and ambiguous candidates cannot be converted
into pending recomputation. G5 must not demand a row decision persisted at
step 7, since row authority is deliberately created only at step 12.

[NEW] Artifact decisions precede G5, ordered by target-segment number then
anomaly_id. Recoveries follow canonical wire key order after G5 with explicit
operator authority. Row decisions follow canonical computation order and
immediately precede their key's START. Preserve all approved observations.
Recovery never implies an automatic operator action.

[NEW] A failed gate leaves no decision event under this chosen ordering.
A G5/model-load failure may leave ARTIFACT decisions or verified recoveries,
but no newly persisted ROW recompute decision for an unstarted key.
Artifact authority remains immutable and campaign-wide; row recompute
permission remains confined to the decision event's writing segment.

[NEW; B1 residual boundary] A failure AFTER row-decision persistence but
BEFORE its new START is fully persisted can still leave an orphan: two
appends are not atomic. On a later launch this is row_decision_scope STOP,
before model load or START, with all evidence preserved.
[NEW; review note 4] This conservative scope STOP is emitted during the
pre-G5 scan after artifact-decision handling. That scan is not a completed
G5 integrity certification. Potential orphan evidence triggers STOP only:
never derive recovery/recompute authority or a final anomaly decision from
these not-yet-G5-verified events. Preserve bytes for separate investigation;
a stopped preflight is not a claim that their provenance has been certified. Do not reuse it in
another segment, append a replacement for the same original START or infer
revocation. Resolution requires a separate reviewed protocol decision;
this contract grants no workaround. Likewise an interrupted recomputation
is not blanket permission for repeated recomputation. Explicit G6a recovery
of its complete verified record remains possible; otherwise repeat authority
requires separate review. A persisted stop_campaign decision remains terminal.
[NEW N3; explicit choice Y] This runner deliberately retains the conservative
policy for a SECOND interrupted recomputation, although wire section 5.6
can support a decision addressing each distinct unfinished START. Choice X
is not adopted here. If that recomputation has no complete recoverable record,
row_decision_scope STOP requires separate protocol review; do not silently
reinterpret the earlier permission as permission for another attempt. G6a
of a complete verified recompute record is still allowed. This is an extra
runner restriction, not a claim that the frozen wire forbids choice X.
Option A prevents G5/load failures from creating these orphans, but v4 does
not claim automatic progress across every possible persistence failure.

## 5. Gate schedule, payload locations and wire wrapper

[NEW] P4 (initial or continuation): P1, P2, P3.
P5 (initial same-process transition or later new-process continuation):
P1, P2, E3. The first-P5 preallocation rule in section 3 applies.
I/O and P6 consumers MUST accept this exact successful P5 gate sequence,
including same-process P1/P2 repetition. E3-only success is insufficient.
Stopped wrappers contain only the evaluated prefix, never invented passes.
Repeating P1/P2 on a same-process P4-to-P5 transition is an additional check;
J17 requires E3 there and P1/P2 where E4 applies. This proposal adds no
inference and changes no input/configuration. It keeps one P5 gate schedule.
All previously loaded LLM weights must be released before the P5 segment.

[NEW] Typed gate payloads live outside segments, at fixed campaign-relative
paths materialization/runner_gate_reports/segment_NNNN/P1.json, P2.json,
P3.json or E3.json. Only applicable gates are written. This is an additive
external audit namespace, not a new file within a segment and not a P0 report.
Its directory is created exclusively after readable metadata; collisions
cause STOP. The fixed segment still has exactly the five J17 files on normal
closure. P6 inventories all payload reports and any write remnants.
The P6 contract must explicitly catalogue this namespace as expected,
verify each wrapper hash against its derived payload path and typed schema,
and inventory actual remnants. A missing/corrupt/mismatching payload for a
passed wrapper is gate_payload_identity STOP; a G1.7 decision cannot waive
it and no report can be reconstructed as replacement evidence. A stopped or
interrupted segment may lack payloads: inventory its actual failed/unreadable
gate state as audit evidence, never promote it to passed. This integration
remains a required P6 deliverable, not code supplied by this package.

[NEW] Serialize each payload as ASCII UTF-8 without BOM, sorted keys, indent=2,
allow_nan=False, final LF. Prepare bytes before 'xb'; check complete writes,
flush/fsync/read-back. One payload write per applicable gate. No shell
redirection. A failed read-back never yields a passed wrapper entry.

[FROZEN] gate_report.json retains its EXACT wire-v6 shape. report_sha256 covers
the complete actual payload bytes at the derived gate path. No embedded
payload or extra field is added to the wrapper. Readers derive the path from
segment and gate, hash the bytes before parsing and apply the closed schema
plus the semantic rules here. Arbitrary dictionaries do not constitute proof.
Missing/corrupt payload -> STOP even if the wrapper says passed.

[NEW] Gate payload schema is c1_test_runner_gate_payload_schema_candidate_v3.json.
It is Draft 2020-12 with closed object keys and separate P1/P2/P3/E3 shapes.
Schema alone cannot enforce true integer Python types, byte identities,
ordering, exact source sets, evidence completeness or expected=observed.
Those validations are mandatory, not optional schema supplements.
[NEW; review notes 1-2] Every SHA-256 string in gate/post-load reports must
be EXACTLY 64 characters and FULL-MATCH [0-9a-f]{64}; no stripping, case
conversion or accepted trailing LF/CR/whitespace. Schemas add minLength=64
and maxLength=64 to every SHA pattern, retaining portable JSON Schema regex
syntax. Full-match semantic validation is still mandatory, not re.search.
All integer fields in BOTH report families (including post-load segment and
report_version) must satisfy type(value) is int, never bool or an integral
float such as 1.0. Draft 2020-12 structural integer acceptance alone does not
satisfy this check. Bad post-load integer types yield model_configuration;
the post-load and gate negative vectors prescribe exact reasons.
Passed branches additionally enforce success flags and P2/P3/E3 counts.
Completeness/uniqueness of environment and identity sets, true integer types,
source bindings, ordering and cross-field equality remain semantic checks.
Companion payload vectors specify structural and semantic outcomes.
[NEW] Payload validation uses the vector's documented check precedence:
first envelope/version/phase/key shape and true segment/report integer types
(gate_payload_identity); then gate-specific identity/typed-detail checks.
Within P1 use p1_artifact_identity for identity entries, p1_runtime_identity
for environment/development checks, and p1_configuration_identity for
configuration bindings; P2 distinguishes p2_input_identity (hash/size) from
p2_input_contract (schema/count/flags). P3/E3 use reference_contract for
shape/sample cardinality/key/order and rendered_hash/encoded_hash for actual
hash disagreement. Do not map every schema failure to one generic exception
or infer a reason from library error-message text. The ordering is explicit
and the invented vectors fix each single-fault expected reason.
[NEW] Passed payloads require reason=null and fully populated details.
Failed payloads require a safe nonempty reason. When the failure prevents
obtaining the required typed detail fields, details=null is allowed ONLY
for failed status: do not fabricate hashes or default counts. A failed report
with unavailable details can never authorize continuation. If payload
persistence itself fails, the stopped wrapper may have report_sha256=null
and the safe failure reason, as wire v6 allows; do not cite unwritten bytes.

## 6. P1 identity and runtime report

[FROZEN; J17 C] Complete P1 before reading label-free test or dev data. Verify
R4-R26, R30-R33, every frozen file referenced by R15/R21, J17 and EVERY PC5
artifact. Runtime library versions, GPU, driver and CUDA must match all
applicable development evidence. Do not replace these checks with the newer
Python/NumPy environment pin: both sets of requirements must hold.

[NEW] Common payload fields: report_version=1, gate, segment, phase, status
('passed'/'failed'), reason (null or safe STOP code). Details below.
P1 details has exactly pc5_sha256, environment_sha256, p0_report_sha256,
identities, environment_checks, development_runtime_checks,
configuration_checks, p0_report_contract_passed, locked_sources_opened.
identities entries: path, expected_sha256, working_sha256, head_blob_sha256,
tracked_clean. Paths are repository-relative, no locked-source entries.
No missing mandatory identity entry and no duplicate under wire path rules.
All hashes equal and tracked_clean=true for a passed report.

[NEW] Environment checks cover exactly all nine schema runtime fields, with
expected and observed scalar values and equal=true. Development-runtime
checks cover every applicable recorded field, including python, pytorch,
transformers, tokenizers, accelerate, bitsandbytes, cuda_runtime, gpu,
gpu_driver, bf16_supported, TF32 flags, deterministic_algorithms and seed
where recorded. Each check cites its hash-verified source path and JSON
pointer; R1 binds the required instances and value types before code freeze.
Configuration checks cite model_id, configuration role, source identity,
and expected/observed canonical-configuration SHA-256. Missing checks or
inapplicable comparisons cannot be replaced by a generic overall boolean.
Model-weight-dependent effective checks are repeated after load before START;
their failure is a post-gate STOP, not retroactive editing of P1.
[NEW N4] Persist a typed post-load configuration report at
materialization/runner_gate_reports/segment_NNNN/model_<model_id>.json.
The angle-bracket slot is replaced literally by the exact verified model_id;
there are no angle brackets or extra transformations in the actual filename.
Example for synthetic_model_01 in segment 3:
materialization/runner_gate_reports/segment_0003/model_synthetic_model_01.json.
[NEW B2] model_id must FULL-MATCH ^[a-z0-9][a-z0-9_.]*$ AND contain no '..'. Thus
only lowercase ASCII letters, digits, underscore and isolated dot are allowed;
no slash, backslash, colon, spaces, trailing dot/space or device-name alias.
Also enforce the frozen phase/model allowlist and the FULL wire path gate,
including reserved stems and containment. Lexical validity alone is not model
identity or safe filesystem resolution. The post-load schema v2 enforces the
character/no-'..'/no-trailing-dot rules; identity and filesystem checks remain
semantic. A bad model_id causes path_contract before filename construction
or opening. Never sanitize or quote a bad identifier into an accepted one.
Exact report fields:
report_version=1, segment, phase, model_id, runner_sha256, pc5_sha256,
source, expected_sha256, observed_sha256, equal.
source is {path,sha256,json_pointer}; R1 or the reviewed baseline producer
contract binds it. Canonicalize the COMPLETE effective configuration and hash
it against the frozen expected configuration, not an observed value promoted
to reference.
[NEW N5] Configuration HASH BYTES are compact JSON of the extracted complete
configuration object: ensure_ascii=True, sort_keys=True, separators=(',',':'),
allow_nan=False, UTF-8 without BOM, NO final LF. This differs from the pretty
report's own serialization. Preserve scalar types and array order; no Unicode
normalization, omitted nulls, rounding, float-to-int conversion, default=str,
repr or guessed conversion. Only JSON primitives, lists and string-keyed
objects are allowed; reject duplicate keys/non-finite numbers/unsupported
values. R1 must bind the exact field set, extraction API and any specifically
reviewed conversion (e.g. a dtype field) for LLM/baseline effective configs.
Until that binding exists no expected configuration hash is inferred.
Expected and observed are hashed through the SAME specified byte rule.
Binary exclusive canonical report JSON, fsync/read-back; equal=true
and hash equality are required before row decisions/START for that model.
At most one report per actually loaded model in a segment. This is external
payload evidence, not a sixth segment file or a mutation of the gate wrapper.
P6 must inventory/verify these reports for selected-record producer models
and segments. Missing or mismatching report -> model_configuration STOP.
Its companion closed schema is
c1_test_runner_post_load_configuration_schema_candidate_v3.json.
No success report is fabricated
when configuration verification or persistence fails.

[FROZEN] P0 report validates the complete 31-key approved schema, all fixed
values and nested shapes, current PC5/J17/P0/tool identities, source hashes
and successful operator completion evidence. Preserve the report's original
format; do not reserialize it for hashing. Gold-used/exported and predictions
flags are false. locked_sources_opened=0 for the runner, not for P0.
The P0 input SHA and byte/line counts are stored for P2; do not read that
input during P1. A report file alone does not establish successful P0.

## 7. P2 label-free input report

[FROZEN] After P1, read the exact external input as bytes once, compare SHA,
size and physical LF count with the verified P0 report before parsing.
[NEW] P2 details exactly: input_path, input_sha256, expected_sha256,
bytes, expected_bytes, lf_records, parsed_records, unique_row_ids,
exact_fields_passed, row_id_contract_passed, strict_utf8_passed,
final_lf_passed, empty_string_counts, gold_fields_present.
input_path is the fixed wire relative name. Required counts are 861, unique
row_ids=861, gold_fields_present=false, and all validation booleans true.
The four exact fields/order/types follow the frozen downstream reader.
row_id is a true integer in 0..1142, unique; text fields are unchanged strings.
Empty strings are preserved. The runner cannot independently reconstruct
split membership without opening locked sources; that evidence remains P0.
Never silently drop, repair or reorder a malformed record.

[FROZEN] Split JSONL only at byte LF; strict UTF-8, final LF, no BOM, duplicate
keys, blank records or non-finite constants. Never str.splitlines(). U+0085,
U+2028 and U+2029 in field content are not record separators. After validation
process rows by ascending integer row_id, using the retained verified input.
Prevent path-byte replacement from being silently accepted during resume.

## 8. P3 rendered development prompt report

[FROZEN; J17 E1/E2] Select the lowest 20 dev row_ids from R24, not from test
input. Cross four frozen model IDs and four conditions: exactly 320 hashes.
Verify R24 and R21 reference files by identity before reading. Use frozen
R23 substitution, native rendering, tokenization and EOS guards. No weights,
inference, raw prompts, tokens or model predictions enter the gate report.

[NEW] P3 details exactly: development_input_sha256, rows, conditions, models,
comparisons_expected, comparisons_completed, matched, comparisons.
Each comparison exactly: model_id, condition, row_id, reference_path,
reference_sha256, expected_sha256, observed_sha256, equal.
Reference files are those explicitly frozen in R21. comparison order is J11
model order, wire condition order, ascending dev row_id. A passed report has
20/4/4, 320/320/320, no duplicate/missing key and every equal=true.
Do not use historical Qwen schema-v1 prompt hashes. On first mismatch, STOP;
the failed report retains the evaluated prefix and identifies the mismatch
by hashes and keys only. No reference chosen from the observed rendered hash.
[NEW N7] A gate mismatch cannot be resolved by an artifact/row decision.
Preserve the failed report and investigate. Changes to code, configuration
or reference require applicable review, checks and renewed freeze/PC5 under
J17 A2; do not change expected hashes to observed values. If no protocol
change is needed, permission/conditions for an explicit later launch must
be recorded separately. No runtime bypass or automatic retry is available.
This same rule applies to P1/P2/E3 mismatches, not just P3.

## 9. E3 NLI development encoding report

[FROZEN] Same 20 lowest dev row_ids. B2 tokenizer/revision and mapping verified;
premise first, hypothesis second, add_special_tokens=true, truncation=false,
padding=false. E5 token-ID-array serialization hashes the exact compact UTF-8
JSON array without LF, no other fields. No inference, weights or text exports.

[NEW] E3 details exactly: development_input_sha256, rows,
comparisons_expected, comparisons_completed, matched, comparisons.
Comparison exactly row_id, reference_path, reference_sha256, expected_sha256,
observed_sha256, equal. Order ascending dev row_id. Passed=20/20/20, all match.
Expected hashes come solely from the actual frozen PC2/B6 reference; missing
PC2 artifacts cause STOP. R25 length report cannot replace that reference.
The reference file's future schema/path is the PC2 producer dependency.

## 10. G5, explicit recovery and pending-row selection

[FROZEN] Verify all earlier segments without modifying any. Closed final-file
hashes and producer environment evidence supplement record/event checks.
Hash referenced LF-terminated record/event bytes INCLUDING LF, not their
reserialization. Verify key, position, START precedence, terminal uniqueness,
attempt marker and every decision reference. Re-render/re-encode the inputs
for record hashes under frozen identities/configuration; no GPU inference.
Do not trust an auto-consistent altered START/record/COMPLETE hash chain.

[FROZEN] Complete verified keys are never regenerated. G6a is an explicit
operator recovery, not an automatic path. G6b/c require the approved supplied
decision before the new attempt. More than one candidate, uncertain boundary,
wrong key/hash or terminal inconsistency is STOP. A partial record is preserved.
Artifact decisions cannot authorize recomputation or supply a terminal event.
Changed observed evidence for an already decided anomaly is terminal STOP.
Reuse applies ONLY to operator_segment_decision artifact authority, never
same-segment recompute permission. G6a refers to the actual START/record,
not permission to repeat a previous decision's computation. Orphan row
permissions are rejected under row_decision_scope in section 4.

[FROZEN] Compute automatically only keys with no START anywhere. Add keys
with a verified explicit recompute decision for THIS segment; mark them
recomputed_after_interruption and reference that earlier decision event.
Canonical order is J11 models, four conditions, ascending row_id; then NLI.
Stop before creating P5 if P4 has an unresolved/missing final key. Wire phase
barrier prohibits P4 segments after P5 began; no ordinary continuation waiver.

## 11. Computation, logging, termination and closure

[FROZEN] LLM configuration remains frozen: no retry for empty, invalid,
truncated or malformed generated text, no attention/backend/dtype fallback.
One model load across its conditions, release before the next. Invalid output
still yields the original record and COMPLETE when technically valid.

[FROZEN] Baseline B2/B5 uses GPU0 FP32, eval/inference_mode, batch1, seed
20260928 per pass, no TF32/autocast/quantization/offload. Length>512 is a
completed non-evaluable record: no inference, null prediction fields, not a
STOP or dropped row. Exact argmax ties choose the lowest index. Non-finite
values cause STOP. Wire's float64 softmax checks use absolute tolerance 1e-5.
No baseline result enters the four-model inferential family.

[FROZEN] For every attempt prepare the START byte line, persist and verify
before inference; persist record before COMPLETE; verify all returned refs.
Any short write, fsync, read-back or decoding failure stops with remnants
preserved. No automatic retry and no appending after an incomplete fragment.
Ctrl-C ends the process without extending prior segments on the next launch.

[FROZEN] Full warning/exception/traceback material stays in this segment's
external errors.log; safe console only phase, model/condition, row_id, counts,
hashes and safe STOP code. Do not print captured subprocess stderr or raw
exception text. No test premise/hypothesis/prediction/raw prompt on console.
No full rendered test prompts retained as auxiliary files. The runtime pin,
gate reports and metadata do not authorize exporting per-row results to Git.

[FROZEN] Normal closure uses J17 G1.5: all four fixed files finalized,
hash/size/line counts computed from actual bytes; write the fixed temp
metadata file exclusively, flush/fsync/read-back, atomic replace exactly
once, directory durability operation and final read-back. R2 must resolve
the target-platform operation before implementation freeze. No repair of
old temp metadata. A failure preserves actual open/temp/closed remnants;
do not falsely declare durable closure. P6 independently inventories them.

[NEW] Exit0 means the requested inference phase completed and closed, not
PC5/P6/P7/P8 or campaign completion. Controlled STOP=2 (including a valid operator_stop_campaign);
unexpected failure=3;
KeyboardInterrupt=130. Preserve failure evidence. No post-error close that
rewrites interrupted metadata. A controlled gate STOP persists its stopped
wrapper when possible but does not force normal metadata closure.

## 12. Verification requirements and STOP vocabulary

[NEW] Companion ordering fixtures are proposals for a later model-free
harness, not an executed test report. Every negative case must assert its
exact STOP code, forbidden calls/writes and unchanged earlier-segment bytes.
Fault injection must cover each persistence boundary, including directory
creation, metadata read-back, payload write, wrapper read-back, decision
write, G5, recovery, model load, START/record/COMPLETE and atomic closure.
Use only invented rows, fake model adapters and temporary repositories.
PC4 runs never open real test input; successful synthetic tests are not PC3.
[NEW N4] Every per-case flag/count/order/remnant claim is a required harness
assertion with instrumented calls and byte snapshots, not descriptive metadata.
Duplicated boundary traces do not permit the harness to skip distinct fault
sites. Cases involving multiple models must separately instrument their load,
post-load report, decision, START, computation and release calls by model_id.

[NEW] Minimum safe STOP names: isolated_python_required, path_contract,
pc5_identity, environment_identity, segment_numbering, segment_collision,
segment_initialization, gate_payload_persistence, gate_report_persistence,
p1_artifact_identity, p1_p0_report_contract, p1_runtime_identity,
p1_configuration_identity, p2_input_identity, p2_input_contract,
p3_reference_contract, p3_rendered_hash, e3_reference_contract,
e3_encoded_hash, operator_decision_contract, anomaly_observation_changed,
duplicate_operator_decision, g5_segment_identity, g5_record_identity,
g5_input_identity, g6_operator_decision_required, g6_candidate_ambiguity,
event_consistency, phase_barrier, model_configuration, nli_nonfinite,
row_persistence, segment_closure, durability_unavailable,
management_event_persistence, row_decision_scope, gate_payload_identity,
operator_stop_campaign.
Management decision/recovery persistence uses management_event_persistence;
row_persistence is reserved for START/record/COMPLETE. A supplied
stop_campaign action yields operator_stop_campaign, preserves its event
and creates no START. operator_decision_contract is reserved for malformed
or inapplicable proposals, not a valid operator choice. Each listed controlled STOP needs a fixture. Unexpected
errors and Ctrl-C assert exits 3 and 130, not an expected controlled STOP.
These are new names, not revisions of P0 or analysis STOP vocabularies.
The implementation must map unexpected exceptions separately, never accept
any exception as proof of the expected STOP. Missing bindings/dependencies
are STOP; they cannot yield a report marked passed.

## 13. Review and next work

Review this candidate and its schema/fixture companions before any copy/checkpoint.
Explicitly review O1 interpretation, repeated P5 gates and additional external
gate-payload paths. Resolve R1/R2 and the PC2 producer contract before affected
code freeze. This candidate is not advertised as unconditionally freezable.
Then complete the P6 builder/inspector and I/O/harness contracts, including
the four mandatory numeric harness additions and independent 1000-seed
oracle. All applicable code must pass review and the frozen PC1-PC5 order
before any operator campaign execution. No test execution is a next step
authorized by this draft.
