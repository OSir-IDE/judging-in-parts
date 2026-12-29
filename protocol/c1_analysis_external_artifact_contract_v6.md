# C1 external-artifact wire contract v6 — CANDIDATE

Status: first shared contract for test runner, P6 closure builder and P8
analysis. Review and freeze before implementing consumers. No code or
campaign execution is authorized by this document.
Proposed repository path: protocol/c1_analysis_external_artifact_contract_v6.md.

## 1. Authority and tag legend

[FROZEN] J17 v12 is unchanged:
SHA-256 9117c5e8c448c551918057b422ca6293e20baa5e3b88f031bfa93d1b63682234.
Analysis implementation v4 is unchanged:
SHA-256 4f20b797d8452e31f10f6adfb7c174616ccb5013458d8a6a549e86db38ce5077.
P0 report and projected-input readers retain their reviewed contracts.

[FROZEN] means inherited requirement; [INTERP] a precise implementation
of that requirement; [NEW] a proposed wire representation; [OPEN] a choice
that must be resolved before dependent code/freeze. Every field name and
encoding introduced below is [NEW], even where its content is [FROZEN].
This envelope is not a replacement for model output schema_version=2.

## 2. External layout and basic types

[FROZEN; J17 H1] Paths are relative to the operator's isolated campaign root:
inputs/refnli_test_inputs.jsonl;
materialization/p0_materialization_report.json;
segments/segment_NNNN/{records.jsonl,events.jsonl,errors.log,
gate_report.json,segment_metadata.json};
closure/final_selection_index.json; closure/output_manifest.json;
analysis/ for P8 writes only.
The existing P0 diagnostic file materialization/p0_diagnostics.log is also
inventoried. This contract does not change P0 report/input serialization.

[NEW] H = exactly 64 lowercase hexadecimal digits for SHA-256.
I = JSON integer, excluding booleans. Nonnegative counts have I>=0;
segment numbers are I in 1..9999; row_id is I in 0..1142, then checked
against the exact assigned test set T. Revisions/identities use the frozen
protocol values, never infer identities from filenames or model outputs.
Finite numeric fields are JSON numbers, not booleans, NaN or Infinity.

[NEW] Relative paths use canonical POSIX components: no leading slash,
backslash, colon, empty component, '.', '..', NUL or absolute form.
Reject exact duplicates and duplicates under Windows case-insensitive
comparison. For every component reject trailing dot/space, control characters,
':' (including alternate streams), '~' short-name spelling and reserved
Windows device stems, case-insensitively even with an extension:
CON,PRN,AUX,NUL,COM1..COM9,LPT1..LPT9,CONIN$,CONOUT$.
Generated paths use only their exact catalogued spellings. Existing paths
must resolve to the same long-form components; short/long alias expansions,
samefile collisions and ambiguous mappings cause STOP. Do not rename files
to make an invalid inventory path canonical. Symlinks/reparse points cannot
escape the campaign root. The operator-supplied root may itself be an alias:
resolve it through the frozen root/path gate before checking relative names.
No lexical rule substitutes for containment or filesystem alias checks.

[NEW] A row key K is exactly {phase,model_id,condition,row_id}.
P4 uses the four eligible model_id values and exact condition names
H-base,H-direct,H-matched,D-matched from frozen J11/J16/J17.
P5 model_id is the new operational identifier 'nli_baseline'; condition is
'NLI-baseline'. Identity is still the frozen B2 repository/revision.
These identifiers do not add an LLM model/condition or change M=4.
Key order for arrays: P4 J11 model order, listed four-condition order,
ascending row_id; then P5 ascending row_id.

[NEW] RecordRef is exactly {segment,line,sha256}; EventRef has the same
shape, interpreted in events.jsonl rather than records.jsonl.
line is a positive one-based physical LF-delimited line number, not a
zero-based row_id or count of successfully parsed records.
Every reference must resolve to a complete LF-terminated JSON object.

## 3. Bytes, hashing and persistence

[NEW] New structured artifacts use strict UTF-8 without BOM. JSON rejects
duplicate object keys and non-finite constants; exact keys are required by
the shapes below. Numeric overflow/conversion failures are controlled STOP.
Null is permitted only where the contract explicitly specifies it.

[NEW] New record/event lines serialize with ensure_ascii=True, sort_keys=True,
separators=(',',':'), allow_nan=False plus exactly one byte LF (0x0A).
No CR appears in framing; generated newlines remain escaped string content.
Metadata/gate/index/manifest objects use ensure_ascii=True, sorted keys,
indent=2, allow_nan=False and final LF, in binary writing mode.
This affects logging envelopes, not prompt text, token decoding, generated
raw text, parser semantics or P0's R30-compatible projection.

[NEW] SHA of a referenced record/event covers the exact stored line bytes,
INCLUDING its final LF, excluding all other lines. Verification never
reserializes JSON to compute the stored-byte hash. A record contains no
self-hash; an event contains no self-hash. Their refs are computed from
serialized bytes after writing/read-back where applicable.

[NEW] File SHA and byte size cover every actual byte, including incomplete
fragments. Uniform inventory line count is:
LF-byte count + 1 if a nonempty file does not end in LF, else LF-byte count.
Empty file =>0. CRLF still has one LF; CR is included in size/hash. Unicode
line separators never count as line boundaries. This count is a byte-level
inventory property, not evidence that every line parses or is complete.
The same count applies to logs, JSON, temporary and unreadable fragments.

[FROZEN; J17 G2] Serialize/validate the pending line before append. START is
written, flushed and fsynced before row computation. Then the record is
written, flushed and fsynced. Then COMPLETE is written, flushed and fsynced.
[NEW] Treat any short write or persistence failure as STOP; preserve remnants.
Never append to a file with an incomplete final fragment.
[FROZEN] Metadata creation/one-time atomic closure follows G1.5; fixed temp
name segment_metadata.json.tmp. This contract grants no extra replacement.

## 4. Row records

[NEW] A record has exactly:
wire_version=1, kind, segment, key, start_event, attempt_status,
resolution_event, payload.
kind is 'llm_record' for P4 or 'nli_record' for P5.
segment is the writing segment and must match its directory and metadata.
start_event is EventRef for that attempt's earlier START in this segment.
attempt_status is 'original' or 'recomputed_after_interruption'.
resolution_event is null for original; EventRef to the explicit G6 decision
for recomputed attempts, recorded before computation in this new segment.
The record key must match START and its input identity; flags cannot authorize
recomputation without the referenced operator decision.

### 4.1 LLM payload

[NEW; adapts runner-v4 logging fields] Exactly these 19 payload keys:
protocol_manifest_sha256,runner_sha256,schema_version,model_id,repo_id,
revision,row_id,condition,source,rendered_prompt_sha256,input_token_count,
generated_token_ids_raw,generated_token_count,terminal_eos,
terminal_eos_token_id,finish_reason,hit_max_new_tokens,raw_generated_text,parse.

[FROZEN] schema_version=2. protocol_manifest_sha256 is the frozen J12 v4
identity. model/repository/revision match frozen J11/J16. source is the
unchanged projected source string. Generated IDs/count, EOS, finish reason,
max-token flag and text have the exact frozen runner-v4 meanings.
[NEW] runner_sha256 identifies the actual PC1 test-runner bytes producing the
record; the fixed parser runner-v4 identity is pinned separately in metadata.
The PC1 test runner is a new artifact: runner v4 has no test-generation
mode and is neither edited nor declared identical to it. Consequently this
field deliberately changes provenance semantics compared with the dev
record's runner_sha256. parser_runner_sha256 in segment/manifest metadata
separately pins the unchanged runner-v4 parser. No frozen dev record changes.
The wrapper and payload row/model/condition agree exactly.
finish_reason belongs to eos,max_new_tokens,other. generated_token_count
matches len(generated_token_ids_raw); token IDs/counts are nonnegative I.
terminal_eos is boolean; terminal_eos_token_id is I or null as defined by
the frozen decoder. Do not reject valid empty outputs or invalid predictions.

[NEW] parse is exactly the complete dictionary returned by hash-verified
runner-v4 parse_output, with these 17 keys:
fence_stripped,stripped_output,normalized_candidate,json_parse_success,
json_parse_error,top_level_object,prediction_valid,label,schema_compliant,
assessment_sentence_count,assessment_within_two_sentences,
h_manipulation_applied,d_rule_evaluable,d_rule,d_rule_valid,
d_manipulation_applied,inactive_field_compliance.
Nulls and condition-specific fields retain frozen parser behavior. Store
its nested inactive-field object without reinterpretation. No new label
repair, trimming or guessed intermediate fields. P8 compares the saved
parse with recomputation from raw_generated_text before metrics.
[NEW D3; selected option a] Comparison covers the COMPLETE 17-key dictionary,
including json_parse_error, stripped_output, normalized_candidate and nested
inactive_field_compliance. Exact value/key equality, no string normalization
or ignored diagnostics. Runner, PC3 and P8 must use the same exact sys.version
and Python implementation, pinned in the reviewed environment reference;
NumPy version/platform identities remain pinned as required by architecture.
Check this environment identity before parsing/metric computation. A mismatch
is STOP, not permission to narrow the comparison. Actual version values must
be captured on the operator's target environment before code freeze.
Parser diagnostic strings stay external; never copy them to the manifest.
The adapter must not invoke runner_sha256(); it reads __file__ and is not a
parser operation. Test with that function replaced by a fail-on-call trap.

### 4.2 NLI payload

[NEW] Exactly these 13 keys:
runner_sha256,model_id,repo_id,revision,row_id,condition,
encoded_input_sha256,input_token_count,status,logits,probabilities,
predicted_label,tie.
status is 'evaluable' or 'not_evaluable_overlength'.
B2 repo/revision and B3/E5 encoding identity are unchanged.

[FROZEN] Evaluable length <=512. logits/probabilities are arrays of three
finite numbers in entailment,neutral,contradiction index order; label is
argmax of stored logits with lowest-index maximum on an exact tie. tie is
true iff at least two maximal stored logits are exactly equal.
Overlength length >512: logits,probabilities,predicted_label,tie all null;
no inference occurs. Both statuses still receive START/record/COMPLETE.
[NEW N1; proposed fixed numerical rule] Set absolute tolerance tol=1e-5,
chosen before any test output. This is an engineering validation tolerance
for saved FP32 probabilities, not a universal proved FP32 error bound and
not a value fitted to campaign results. Validate stored logits/probabilities
as finite numbers; each stored probability must be in [0,1] exactly.
Convert saved logits to float64; m=max(logits), e_j=exp(logit_j-m),
q_j=e_j/sum(e), with index order entailment,neutral,contradiction.
Require abs(p_j-q_j)<=tol for all three indices and
abs(sum(p)-1)<=tol. Apply absolute tolerance only, no relative tolerance.
Compute in fixed class order with NumPy float64; non-finite intermediates
or comparison failures cause STOP. An extremely small reference probability
may underflow to zero; that is permitted if the checks pass.
Label/tie checks remain exact on the stored logits, independent of tol.
Do not replace stored probabilities or labels with the reference values.
Test exactly-at and beyond-tolerance cases on invented arrays, extreme
logits, underflow, non-finite rejection and ties. Review/freeze this tol
with the contract; if changed later, new review and validation are required.

## 5. Events and temporal references

[NEW] Every event has exactly:
wire_version=1,type,event_segment,event_line,phase,model_id,condition,row_id,
data.
[NEW W4] Before serializing an event, derive event_line as the existing
LF-byte count in events.jsonl plus one. Require the file empty or ending
in LF; derive from file framing, not a row or inference counter. Readers
require event_line to equal its physical line position; any disagreement
causes STOP. Event SHA covers the final serialized event line including LF.
[NEW] The runner may maintain the line count in memory after checking the
file framing/count once on opening its new segment. Increment only after a
complete successful line write; a failed/short append stops the process.
Reader position checks remain mandatory. No recount of the whole file per
event is required. Single writer only; counter drift/concurrent writes STOP.
Its top-level subject fields identify K for a row event, even when the event
is written in a later segment with a different declared inference phase.
Management-only segment decisions use the target segment's phase and null
model_id/condition/row_id. No ambiguity between event_segment (writer) and
a target record/segment. event_line matches the actual one-based line.

[NEW] Allowed types: START,COMPLETE,recovered_without_recomputation,
operator_row_decision,operator_segment_decision.
Event chronological order is segment number, then event_line. A referenced
START or decision must precede its user in that order. Self/future refs STOP.
A process crossing P4 to P5 creates a fresh segment; inference START/COMPLETE
must match that segment phase. Management events may refer to earlier phases.
[NEW W3; conservative phase barrier] Segment numbers are campaign-wide
monotonic and inference-phase order is also monotonic: no P4 segment may
be created after any P5 segment. Before first P5, all required P4 keys must
be terminal-complete and verified. An interrupted P4 row is resolved before
P5, not by returning to P4 later. If a later check discovers a P4 defect,
STOP; no automatic P4 recomputation after P5 is authorized. Any exception
requires a separate reviewed protocol decision. Later P5 management events
may still record artifact decisions concerning earlier P4 segments; this
is not P4 inference. Test rejection of P4-after-P5 and valid later P5
management of earlier P4 artifact anomalies. This is a proposed additional
STOP rule, not a claim that J17 explicitly names phase-monotonic segments.

### 5.1 START

[NEW] data exactly:
input_kind,input_sha256,attempt_status,resolution_event.
input_kind='rendered_prompt' for P4 or 'encoded_input' for P5; input_sha256 H.
Attempt/resolution fields follow section 4. A recomputation requires a
referenced prior operator_row_decision with action 'recompute'.
START SHA is later bound by record.start_event. No token/model calculation
begins until START persistence succeeds.

### 5.2 COMPLETE

[NEW] data exactly: start_event,record.
start_event EventRef and record RecordRef resolve in this writing segment.
Record is persisted before this event. Key/input/attempt links all agree.
COMPLETE after a decided recomputation is the normal terminal event; no
second terminal is allowed for the same final key.

### 5.3 recovered_without_recomputation

[NEW] data exactly: start_event,record,reason.
reason is a nonempty operator-supplied external string; no content exported.
Original START and the sole complete verifiable candidate record are in the
same earlier segment. The writing segment is new; no original file changes.
[INTERP] This terminal event is itself the G6(a) recorded operator recovery,
not a synthetic COMPLETE or an inference call. It requires exactly one
candidate record with unambiguous position, no earlier terminal for K and
all frozen G5 verification. Artifact decisions cannot supply this event.

### 5.4 operator_row_decision (G6b/c)

[NEW] data exactly:
start_event,case,reason,action,evidence.
case='no_record' or 'partial_or_unverifiable_record'.
action='recompute' or 'stop_campaign'.
reason nonempty external operator text. evidence is a list of external
file/boundary descriptors (section 8) documenting the observed remnants.
The original START ref is required and hash-verifies.
A recomputation can only occur in this decision's new segment, with a new
START, record marker and COMPLETE. stop_campaign permits no completion.
It is not a way to skip/drop a required row or bless an unverifiable record.
Operator input is required; the runner/analysis cannot invent the decision.
[INTERP] This narrow executable action vocabulary implements existing J17
choices; other resolutions require a separately reviewed protocol decision,
not an arbitrary action string interpreted by the program.

### 5.5 operator_segment_decision (G1.7)

[NEW] data exactly: target_segment,anomaly_ids,observed,reason,action.
target_segment precedes event_segment. anomaly_ids is a nonempty unique list.
observed is a nonempty array of exactly {anomaly_id,type,path,evidence},
using section-8 types, canonical paths and exact byte-span descriptors.
Its IDs equal anomaly_ids exactly, with no duplicate or omitted item; all
paths belong to target_segment. reason is nonempty external operator text.
The decision persists the observed deviation and its immutable byte evidence
BEFORE continuation computation; opaque IDs alone never supply authority.
At P6 the builder independently inspects the preserved original segment,
recomputes the declared anomaly properties and every span hash from actual
bytes, then requires equality with observed. Missing-file evidence requires
actual absence. Metadata parse failures/fragment boundaries and unexpected
files must agree with their declared types; a matching hash alone cannot
certify the type. Reject an observed/index/actual-byte mismatch.
The index copies/references these event-bound observations; it cannot define
or revise their meaning after the decision. EventRef binds the observation
bytes through its event SHA.
[NEW M2] For each anomaly_id, at most ONE operator_segment_decision may
appear across the whole campaign, even if a second event has identical
observed/action fields. Duplicate decision references are integrity failure:
STOP. Later continuations verify/reuse the existing event, never append a
second decision for an already decided ID. A genuinely new anomaly with a
new (segment,type,path) can require its own later decision.
A changed descriptor for an already observed/decided deterministic ID is a
terminal integrity STOP for that campaign: preserve evidence, no second
observation/decision, no automatic retry or selection of a newer descriptor.
It indicates changed immutable remnants or an inspector defect; resolution
requires a separate reviewed protocol decision, not normal G1.7 continuation.
Never rewrite the old observation or let the index choose which one prevails.
action='preserve_and_continue_verification' or 'stop_campaign'.
First action resolves only listed artifact anomalies, never row attempts.
All remnants stay unchanged, number consumed and G5–G8 still apply.
Each listed anomaly resolves only when event and observed evidence agree.
No deleting, renaming, fixing metadata or auto-authorizing recomputation.

### 5.6 Event/attempt consistency

[FROZEN] Missing START, duplicate terminal, wrong key/hash/location or
multiple candidate records with ambiguous positions => STOP.
[NEW] STARTs form ordered attempts. A later START for K is permitted only
with a validated recompute decision resolving its earlier unterminated
attempt. Decisions never supersede an already terminal-complete key.
An unselected complete candidate cannot be silently ignored. Fragments are
preserved evidence, not final records. Raw malformed event fragments can
be inventoried but cannot act as START, decision or terminal authority.
P6 requires a unique verified terminal and selected record per expected K.

## 6. Segment metadata and gates

[NEW] Metadata has exactly these 14 keys:
wire_version=1,segment,phase,models,conditions,process_id,started_at,
runner_sha256,parser_runner_sha256,j17_sha256,pc5_sha256,
environment_sha256,state,final_files.
phase P4/P5; models/conditions are intended frozen identities covered by
this segment, in protocol order; one segment can cover several models and
conditions but only one inference phase. process_id nonempty opaque string;
started_at UTC ISO-8601 timestamp. Both remain external operational data.
Parser hash is fixed runner v4. Actual runner/J17/PC5 hashes H.
[NEW E2] environment_sha256 is H of the frozen environment-reference file,
listed in PC5 as reference.
[NEW M1] BEFORE creating the segment directory, on every initial launch,
continuation or phase change, verify the reference hash against the committed
PC5 and compare actual sys.version, Python implementation, NumPy version
and prescribed platform fields. A mismatch causes STOP with no NEW campaign
artifact and no segment number consumed; existing evidence remains unchanged.
This is a read-only preallocation identity check, not the complete P1 gate.
The process still creates its new segment before the full P1 checks as J17
G1.1 requires. Once identity passes, allocate the next segment exclusively,
then persist readable metadata with that hash before any row computation.
No previous segment is modified to log a preallocation failure. Report only
safe diagnostics until a new segment exists. Directory-creation success,
not choosing a prospective number in memory, consumes the segment number.
[NEW G2] Initialization order is explicit: create/write/flush/fsync and
read-back verify initial readable segment_metadata.json; run the applicable
gates; write/flush/fsync and read-back verify gate_report.json; only after
all required gates pass may the first START be written. Initial metadata
persistence/readability failure causes STOP before any START. A gate STOP
may write its partial stopped gate report but permits no inference START.
A fault immediately after exclusive segment-directory creation may leave
G1.7 remnants, but never a START authorizing computation. Recovery/decision
management events still follow their frozen before-computation rule; they
do not permit an inference START before this metadata/gate barrier. Recording the reference hash alone
without checking runtime fields is insufficient. No inferred/default version.

[NEW G1] The fixed environment-reference repository-relative path is
protocol/c1_execution_environment_reference_v1.json. P6 must include exactly
one entry for that path in identities.references of output_manifest.json,
with the SHA-256 of the frozen reference verified under PC5. Its value is
not guessed or taken from segment metadata. Missing/duplicate environment
entry prevents successful closure. The reference schema and actual runtime
values are separate reviewed deliverables before code freeze; no placeholder
reference or invented version can satisfy this entry.

P8 first establishes the P7 committed manifest identity under J17 I3. It
then obtains the expected environment hash from that mandatory references
entry, WITHOUT parsing PC5 and WITHOUT deriving the value from the segments.
Resolve the reference's fixed path inside the identified protocol repository,
read its bytes and verify SHA-256 against the sealed entry before parsing.
Also require the blob at that path in the identified P7 commit to have the
same hash; the current working file alone cannot change the pinned authority.
Missing entry/file/blob, wrong hash or altered bytes => STOP. Actual runtime
fields must equal the verified reference values. Then require every readable
segment metadata environment_sha256 to equal that independently sourced hash. Every selected final record must originate in a
segment with readable, validated environment evidence matching that pin.
An otherwise valid selected record with missing/mismatching environment
evidence causes STOP; do not guess its producer Python from nearby segments.

[NEW; crash-artifact compatibility] G1.7 may preserve audit-only segments
with missing/partial metadata. They are inventoried with their observed
anomalies and resolutions, not assigned a fabricated environment hash.
They may supply no selected final record without verifiable producer
environment metadata. Their attempts still require G5-G8 handling; an
artifact resolution alone cannot waive this new environment evidence gate.
Any necessary recomputation remains subject to the explicit G6 decision and
phase barrier, never automatically authorized. This conservative additional
STOP condition requires review with E2; it does not repair old metadata.

[NEW] Freeze actual environment-reference values and schema before code
freeze. No Python/NumPy update is permitted between campaign start and P8.
If the runtime changes, STOP and record it; never silently repin the campaign.
state open: final_files=null. state closed: final_files has exactly the four
fixed filenames records.jsonl,events.jsonl,errors.log,gate_report.json,
each value exactly {sha256,bytes,lines}. Metadata never includes its own hash.
At P6 its actual bytes are inventoried, including open/interrupted states.

[NEW] gate_report exactly:
wire_version=1,segment,phase,status,checks.
status 'passed' or 'stopped'; checks is an ordered array of exactly
{gate,status,report_sha256,reason} entries. gate names P1,P2,P3,E3;
status 'passed'/'failed'; report_sha256 H or null, reason safe code or null.
P4 requires P1/P2/P3 passed; initial P5 requires E3 passed, and P1/P2 when
required by E4. A resumption repeats the applicable frozen gates; phase
transition is not a waiver. A stopped report records only completed checks
including the failure where available; unrun gates are not marked passed.
[DEFERRED N2] Report payload schemas for P1/P2/P3/E3 and full environment
evidence are owned by the separate runner implementation contract. They
must be reviewed/frozen before gate producer/consumer code, but do not block
freezing this wire wrapper once its own decisions pass review. Their hashes
and physical locations must be specified there. This wrapper cannot replace
the actual P1 identity/P3 rendering/E3 encoding checks; untyped arbitrary
report dictionaries are not accepted as sufficient gate evidence.

[FROZEN] gate_report written once after gates/before inference, or on a
controlled gate STOP. Abrupt failure before writing is G1.7 evidence.
Closed segment hashes supplement, never replace, row/event verification.
errors.log is an external text log, not an authority for any completion.

[INTERP N3; explicit P6/P8 boundary] J17 I1 requires, at P6:
"every final record verifies as in G5."
G5 includes checking that the record's rendered-prompt or encoded-input
hash "recomputes identically". Therefore the P6 closure builder must
recompute every selected record's input hash from the verified projected
input, with frozen rendering/encoding dependencies, before completing P6.
START/record equality alone is insufficient. No weights or generation are
needed, but tokenizer/template/encoding identities must be frozen for P6.
[DEFERRED] The builder contract must enumerate repositories/revisions and
local file identities of all four LLM tokenizers, templates/configuration,
baseline tokenizer/encoding rules, transformers/tokenizers versions and
applicable dependencies. No weights or GPU are needed for this replay.
PC1 review and PC5 inventory must bind those exact producer dependencies;
this wire document is not their incomplete implementation specification.

J17 I3 describes P8 verifying committed-manifest byte identity, inventoried
files and index, and selecting records only through the verified index.
Under this interpretation, P8 verifies those links, events/resolutions and
all prescribed source/parse checks, but does not independently rerender or
re-encode model inputs. It requires the committed P6 attestation below.
The analysis therefore adds no tokenizer/inference-library dependency.
This interpretation must receive review PASS before freeze; it does not
claim P8 independently repeats every P6 computation.

[NEW] Successful P6 manifest aggregates include
final_records_g5_verified=14637, counted ONLY after each unique expected
selected key passes every applicable G5 verification, including the input
hash recomputation. Overlength baseline rows are included via their encoded
input hash. Any failed key stops closure, with no successful manifest.
P8 checks this count against its verified unique selection count and the
fixed expected total. Aggregate equality is an attestation, not proof that
a faulty builder executed G5 correctly. PC1 review/testing and PC5 code
identity bind that producer; P7 seals its evidence but cannot correct bugs.

[NEW] Builder tests must alter raw input/content or record input hashes
while recomputing record/event/index links so that those links remain
self-consistent. Actual G5 input recomputation must still reject the case.
Test both LLM rendering and NLI encoding and all recovered/recomputed final
record paths. Do not accept a test that only detects a stale record SHA.
P8 tests check missing/wrong attestation, count equality and manifest/record
link integrity; they cannot be advertised as independent rendering replay.

## 7. Final selection index (external only)

[NEW] Exact keys:
wire_version=1,index_type='c1_final_selection',selections,
row_resolutions,segment_anomalies.

selections: ordered array of exactly {key,record,terminal_type,terminal_event}.
terminal_type is COMPLETE or recovered_without_recomputation; terminal_event
is EventRef. It must resolve to that actual event with matching K/record.
Exactly 14637 entries: 4*4*861 P4 plus 861 P5, one for each expected key.
No extra row keys, silent intersections or duplicate selections.

row_resolutions: ordered array exactly {key,start_event,decision_event,case,
action,record}. Records all G6(a/b/c) resolutions; decision_event refers to
recovered_without_recomputation for (a), operator_row_decision otherwise.
case also admits 'complete_record_without_terminal' for (a);
action 'recover_without_recomputation' for (a), existing action otherwise.
record RecordRef for recovered/recomputed final result, null if campaign
stopped. A successful P6 index has no unresolved/stopped required row.
Every resolution/event must be represented exactly once; no invented rows.

segment_anomalies: ordered array of section-8 anomaly objects. Their
observation fields must equal the immutable decision's observed items;
P6 rederives actual properties and byte evidence, never trusts index flags.
P8 independently checks the event/index observation equality and raw-span
hashes from inventoried bytes; neither index nor event rewrites the remnant.
Sort resolutions by key then decision-event position; anomalies by segment
and anomaly_id. The entire index is external and immutable after P7.

## 8. Artifact anomalies and partial-byte evidence

[NEW] Anomaly exactly:
anomaly_id,target_segment,type,path,evidence,resolution_event.
anomaly_id is a campaign-local opaque identifier, unique, assigned before
operator decision and immutable thereafter. No identifier goes in manifest.
Allowed types: missing_fixed_file,temporary_metadata,unreadable_metadata,
partial_file_fragment,unexpected_file.
path canonical external-relative location; a missing file has empty evidence.
evidence is an array of exactly {path,offset,bytes,sha256}, describing raw
byte spans, not guessed JSON content. offset is nonnegative I, bytes is
nonnegative I and sha256 is H of exactly that span. Positive-length spans
remain the normal case; a whole unreadable nonempty file is a full-span item.
[NEW D1] An existing zero-byte regular file has exactly one zero-length
item for that file: offset=0,bytes=0,sha256=
e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855.
This item is valid ONLY if the real file exists and has size zero. Never
use a zero-length span of a nonempty file. An empty evidence list is reserved
for an actually absent file (missing_fixed_file), not an existing empty file.
Presence/type/size must be checked separately from the empty-byte digest.
An empty valid records/events/errors file is not itself an anomaly; this
representation only describes an independently established anomaly such as
a zero-byte temporary metadata file or unreadable zero-byte metadata.
Span boundaries must stay within the inventoried immutable file. A partial
JSONL tail begins after the last complete LF; an LF-terminated malformed
line can be referenced as a span but cannot become a valid record/event.
resolution_event EventRef for its operator_segment_decision, or null while
unresolved; P6 requires all material artifact anomalies resolved.

[INTERP] Row-associated fragment problems additionally need G6 row handling.
A resolved artifact anomaly does not discharge an unresolved row attempt.
Inconsistency prohibited by G7 remains STOP even with an artifact decision.
The preserved file SHA/size/lines remain in manifest irrespective of anomaly
resolution; missing files are absent, not fake zero-byte inventory entries.

[NEW D2] The operator-run P6 closure-builder implementation includes a
separate read-only inspection command, --describe-segment-anomalies, for
one specified preserved segment. This command is a reviewed PC1 component,
not the campaign runner entry: it does not create a segment, run gates or
inference, recover rows, open gold sources or modify campaign files.
It derives observed descriptors from file existence, actual bytes, physical
boundaries, parseability and exact span hashes. It produces only
{target_segment,observed}, with observed entries of section 5.5, ordered by
path then type; no raw text, predictions, exception messages or gold.
Producer identity and inspector tests are fixed under the builder contract
before this command is used on real outputs. The operator does not compute
span offsets/hashes manually.

[NEW E1] The inspector takes a mandatory --output PATH. It preconstructs
the full proposal bytes as strict UTF-8 without BOM, sorted JSON keys,
indent=2, ensure_ascii=True, allow_nan=False, LF and final LF. It opens that
file in exclusive binary mode ('xb'), checks full write, flushes/fsyncs and
rereads exact bytes. Existing output path => STOP; never replace a proposal.
The output's resolved path must be OUTSIDE the campaign root, using the
same canonicalization/alias/containment gate, and remain in an isolated
operator-only location. Validate destination before creating a file; no new
campaign directory/file is created and no source is modified. Suppress
bytecode writes. A persistence failure preserves its partial proposal and
causes STOP; only successful read-back supplies usable decision input.
This command is read-only with respect to campaign evidence, with exactly
one permitted new external proposal write. Stdout carries safe diagnostics
only, never observed descriptors. No shell redirection creates the proposal;
PowerShell/text stdout newline or encoding transformations are irrelevant.

The operator examines the metadata locally and chooses reason/action; the
later continuation receives that proposal and persists full observed in its
immutable operator_segment_decision before computation. The continuation
rechecks current remnant properties/hashes against the supplied observation;
changed/ambiguous remnants cause STOP. At P6 the builder independently
rechecks again and the final index references the event. The inspector
cannot authorize any decision or recomputation and does not replace P6.

[NEW G3] Anomaly IDs are deterministic labels, never random or process-local
counters. For target_segment I, type string and canonical relative path,
form the three-element JSON array [target_segment,type,path], where path
is relative to the CAMPAIGN ROOT (not the segment), in canonical POSIX form.
Serialize as ASCII bytes with ensure_ascii=True and separators=(',',':'),
no final LF. The segment number is a JSON integer, never a padded string.
anomaly_id = 'anomaly_' followed by the lowercase SHA-256 of those bytes.
One anomaly per (segment,type,path); evidence changes do not change the ID
or permit reusing a decision for changed evidence. A changed descriptor
causes the terminal integrity STOP under M2, never a replacement decision.
P6 verifies the deterministic ID and
the full observation separately. No evidence content is omitted from checks
because the ID matches. Repeat inspection of unchanged bytes must give the
same IDs regardless of process/output filename; include that synthetic test.
IDs are not computed proof of a deviation. The immutable decision event, not the later index, binds
meaning. No sidecar is written into an earlier segment to assign/fix an ID.
[DEFERRED D2] Freeze remaining inspector CLI details and tests with the
builder contract before real inspection. The ID algorithm is fixed above. The binary --output persistence
rule is fixed here, not deferred to shell behavior. This requirement does not invent
an unreviewed helper to run now; this wire contract fixes its responsibilities.

## 9. Output manifest (committable; no per-row data)

[NEW] Exact top-level keys:
wire_version=1,manifest_type='c1_campaign_outputs',inventory,
identities,aggregates.
No timestamp, key list, row locations, anomaly IDs, operator reasons,
absolute paths, predictions or gold. Relative file inventory paths are
permitted by J17 I2; they are not row-selection positions.

inventory is sorted by path, each entry exactly {path,sha256,bytes,lines}.
It covers EVERY actual regular file at P6, including P0 diagnostics, all
segments/remnants and the index; excludes only closure/output_manifest.json.
No leftover closure temporary file is omitted. Unexpected files require
explicit treatment, not a silent ignore list. analysis/ has no P8 results
at P6; P8 additions are outside this sealed P6 inventory by phase boundary.
[NEW] Reject unrecognized/nonregular filesystem entries unless an explicit
reviewed resolution defines how they are safely preserved and inventoried;
this contract never dereferences links to read outside the isolated root.

identities exactly:
test_input_sha256,p0_report_sha256,runner_sha256,j17_sha256,pc5_sha256,
parser_runner_sha256,references.
references is sorted by protocol-relative path, each exactly {path,sha256},
covering all applicable Section C/PC5 frozen references including this
contract and the mandatory protocol/c1_execution_environment_reference_v1.json
entry defined in G1. The environment entry is required even though reference
is otherwise a PC5 kind that can contain additional optional artifacts. Locked-source identities are taken only from verified P0 report
entries, never by runner opening sources. No locked absolute path is stored.

aggregates exactly: llm_cells,terminal_events,row_resolutions,segments,
segment_anomalies,baseline,final_records_g5_verified.
final_records_g5_verified is I=14637 for successful closure, under N3.
llm_cells has 16 objects exactly {model_id,condition,rows,valid_predictions,
finish_reasons,max_token_hits}; rows=861, finish_reasons exactly
{eos,max_new_tokens,other} counts sum to rows, all zero categories retained.
terminal_events exactly {COMPLETE,recovered_without_recomputation} counts
sum to selected keys. row_resolutions exactly
{recover_without_recomputation,recompute,stop_campaign} counts; successful
closure stop_campaign=0. Counts derive from verified external index/events.
segments exactly {total,open,closed}, open+closed=total, all segments counted.
segment_anomalies exactly {by_type,resolved,unresolved,missing_fixed_files};
by_type retains all section-8 types; unresolved=0 for successful closure;
missing_fixed_files counts missing fixed files, not inferred placeholder files.
baseline exactly {rows,evaluable,not_evaluable_overlength,ties}; rows=861,
evaluable+not_evaluable_overlength=rows; ties among evaluable rows only.

[FROZEN; J17 I3] P7 commits a byte-identical manifest copy before P8 gold
analysis. Manifest is not self-inventoried; commit establishes its identity.
[NEW] Proposed committed destination:
audit/c1_test_output_manifest_v1.json. P8 accepts explicit P7 commit and fixed
repository-relative manifest path, retrieves the Git blob in read-only mode,
and compares full bytes, not a working-tree-only hash. Commit must exist in
repository history; uncommitted files cannot supply P7 authority.

[NEW] At P8 verify complete coverage of the sealed pre-analysis area, not
only hashes of listed files. New/unlisted input/materialization/segment/
closure artifacts cause STOP. P8 never adds to those areas. analysis/ is
excluded only for new P8 outputs, not as a place to hide pre-P7 campaign files.

## 10. Verification obligations and limits

[NEW] Test the contract using invented fixtures, not locked data:
- byte SHA scope, final LF, physical line indexing, pretty file line counts;
- Unicode newlines inside strings and malformed/unterminated preserved tails;
- START/record/COMPLETE persistence-order fault injection;
- recovery pointing to the sole original candidate without modification;
- authorized recomputation with linked decision and multiple START attempts;
- duplicate terminals, missing START, ambiguous records and stale byte hashes;
- missing/partial metadata, fixed temporary file and retained anomaly spans;
- opaque-ID-only segment decisions rejected; observed byte/type/absence
  mismatch rejected; index cannot redefine an immutable observation;
- artifact resolution plus still-unresolved row must fail;
- missing file versus existing zero-byte temporary/metadata file distinguished;
- zero-span descriptor on a nonempty file rejected, wrong empty digest rejected;
- inspector source immutability, accurate descriptors and changed-remnant STOP;
- --output binary UTF-8/LF read-back, existing-path STOP and outside-root gate;
- proposal short-write/fsync/read-back failures preserve partial output;
- segment environment pin checked before directory creation, including phase
  changes; mismatch creates no campaign artifact and consumes no number;
- missing/duplicate environment reference in sealed manifest rejected;
- altered reference working bytes/blob, wrong SHA and actual runtime rejected;
- expected environment hash comes from P7 manifest, not a segment/PC5 parser;
- fault after segment creation cannot leave START without readable metadata;
- faults in metadata/gate persistence cannot reach inference START;
- deterministic anomaly IDs across repeat inspection/process/output location;
- matching deterministic ID with changed evidence gives terminal STOP;
- second decision for the same ID rejected, even if descriptor/action identical;
- later continuation reuses one verified resolution event, not a new decision;
- P8 pin/actual-runtime/segment hash mismatch and missing producer evidence;
- G1.7 metadata remnants remain audit-only, no fabricated environment hash;
- inspector cannot create a segment, authorize recovery or disclose contents;
- complete parse equality including diagnostic strings and nested objects;
- exact Python-pin mismatch STOP; parser never calls runner_sha256();
- management recovery in a later different-phase segment;
- P4-after-P5 rejected by the proposed phase barrier;
- event_line derives from LF count and incorrect positions cause STOP;
- Windows case/path aliases, trailing dot/space, reserved stems, '~' and ':';
- fixed N1 absolute tolerance, exact label/tie rules and extreme logits;
- N3 self-consistent link tampering rejected by P6 input recomputation;
- all expected key sets, extra files and file-alias containment failures;
- correct index selection with no row-level information in manifest;
- exact inventory of P0 diagnostic file and all preserved fragments;
- P7 committed-byte mismatch, wrong reference commit and immutable old outputs.
Every failure requires its exact safe STOP reason; no arbitrary exception PASS.

[NEW M3] Fixed invented ID test vector (root-relative POSIX path):
input array:
[3,"temporary_metadata","segments/segment_0003/segment_metadata.json.tmp"]
Exact compact ASCII bytes, with NO final LF:
[3,"temporary_metadata","segments/segment_0003/segment_metadata.json.tmp"]
Expected ID:
anomaly_29e182e23583154b95c1f61bc36e5064125b983fda07604285284af0063b8fb9
Verify this literal expected ID, not an expected value generated by calling
the implementation under test. Padded-string segment or segment-relative
path must not be accepted as equivalent input to this vector.

N1 is the explicit proposed tolerance above; N3 is the explicit proposed
P6/P8 interpretation. Both need review before freeze, not runtime discretion.
N2 gate payloads are deferred to the runner contract before gate code.
Environment pin/result schema/fixture hashes are separate deliverables;
this contract is not the result schema or evidence of PC3 completion.

No frozen record is repaired/relabelled; no model output is regenerated by
closure or analysis. New action vocabularies and committed-path choice above
are proposals for review, not already frozen decisions. If the reviewer
finds a conflict with J17, the contract is corrected before execution.
