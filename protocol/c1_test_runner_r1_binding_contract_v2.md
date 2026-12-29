# C1 runner R1 evidence-binding contract v2 - CANDIDATE

Status: CANDIDATE_PENDING_INDEPENDENT_REVIEW. Specification only.
No production/test runner, GPU operation, package probe, candidate import or
inference was executed to prepare this package. Author checks used stdlib on
supplied JSON and the AST/text of frozen R23. No locked inputs, gold, prompts
or generation JSONL were opened. No repository copy or freeze is requested
before independent PASS and the operator's subsequent freeze decision.

## 1. Authorities and scope

The companion binding table is part of this candidate, with SHA-256:
bbe5f5527a1676856a885d053147298ce1268867cc1167bdd7241406b15c2c30.
All source paths in that table are repository-relative authoritative paths;
upload suffixes such as (1) are not source identities. The 10 requested files
matched their byte SHA-256 and byte sizes in frozen R7/R21. R7, R14, R21 and
the environment reference also matched their previously frozen identities.
J17 and runner contract v4 remain unchanged. Operator commit a30b8a1 is
reported by the operator; this author did not inspect the Windows Git repo.

R1 identifies exact fields, source SHA-256, RFC 6901 JSON pointers, types,
model/phase applicability and observation APIs. It does not close R2, PC2,
P6/I/O or establish actual current inference-runtime compatibility. The
baseline post-load configuration remains DEFERRED to the PC2 producer;
no baseline configuration hash or tokenizer identity is inferred here.

## 2. First binding: Python reconciliation

All nine runtime-bearing reports (dry run, four development metadata files,
four preflight metadata files) record python = "3.14.4"; R14 records the same
short version. The table places all Python bindings before other runtime
fields. Require exact string equality to platform.python_version().
The verified environment reference contains the full pinned sys.version.
Parse its initial version with full prefix grammar
`([0-9]+)\.([0-9]+)\.([0-9]+)(?=\s)`; construct the short value from the three
captured decimal components. Require "3.14.4" and exact agreement with all
ten short-version authorities. Missing/malformed/conflicting evidence is
p1_runtime_identity STOP, before model output; no fallback or repinning.
Current sys.version must additionally equal the full pinned string exactly.
Historical reports do NOT record full sys.version: matching short versions
cannot establish the historical build date, compiler or full build identity.
This is reconciliation of the recorded evidence, not a retroactive claim.

## 3. Runtime checks and timing

The 14 named historical runtime fields are required in every applicable
source. Check all sources listed for each field, not only the first source.
The nine report dictionaries are type-sensitive identical; R14 corroborates
its nine recorded runtime fields. It lacks gpu_driver and some policy fields;
absence there is not filled with an invented value. gpu_preflight_device in
R14 explicitly binds to historical/current field gpu.

Apply these historical runtime checks in P1 for both P4 and P5; they are
separate from all nine exact environment-reference checks. Model applicability
identifies the provenance of a historical observation, not an exemption for
other models or for P5. Pin NumPy is 2.5.2; historical metadata does not record
NumPy, so no historical NumPy value is asserted. The full environment pin
supplies that current-environment requirement independently.

Observation uses the verified R23.runtime_metadata(torch) dictionary and the
per-field APIs in the table. J17/R23 runtime setup sets the frozen seed and
TF32/deterministic-algorithm policy before comparisons of those policy fields;
no fallback tuning or package/driver updates are permitted. seed is R23.SEED,
a declared constant; it is not a measurement/proof of every RNG's internal
state. Future instrumented tests must verify the prescribed seed-setting
calls and their order. Environment preallocation checks remain before any
segment creation; the complete P1 inference-runtime check remains after
initial metadata and before any model output, as frozen runner ordering says.

Use exact Python types: bool is not int; integral float is not int. Object
key sets must match; list order, scalar types, nulls and all values must match.
Never trim strings, coerce numbers, drop nulls or default missing fields.
GPU/driver/CUDA evidence is supplied metadata, not a probe of today's machine.
Absent API results or mismatch cause the reviewed runtime STOP.

Before P4, the intended campaign machine must pass a reviewed model-free
runtime dry run against these historical sources and the environment pin.
That future check must not open locked sources or label-free test input,
load weights or generate predictions. Its procedure/harness and report
require separate review before execution; this contract supplies no probe
command and authorizes no new execution. A mismatch is STOP, not a package,
driver or machine change to force agreement. Actual campaign P1 remains
mandatory and cannot be replaced by this preliminary check.

R23.nvidia_driver_version() invokes nvidia-smi by name through PATH, then
returns the stripped first output line. This historical binding does not
establish an absolute executable identity or prove that the first listed GPU
is the same physical device as torch CUDA device 0 on a multi-GPU machine.
Document this limitation in future runtime evidence; do not infer an
unrecorded GPU UUID/bus ID or silently change the frozen observation API.
Any proposed executable/device-selection hardening requires separate review
and compatibility assessment. The source binding remains unchanged.

## 4. Complete LLM post-load configuration identity [NEW]

For P4 define the complete configuration-hash object as the entire 12-key
metadata dictionary returned as the third result of verified
R23.load_model(state, model_info). This intentionally includes native config,
effective config, installed model config after override, backend allocation
and runtime, exactly as the historical model_backend evidence exposes them.
It is not a claim to hash every internal attribute of a model object.
Do not include prompt text, generated tokens, model outputs or unrelated
per-row fields. Do not add/drop backend keys. P5 needs its own PC2 binding.

For each model the expected object is its frozen development source at
/model_backend; the frozen preflight source at the same pointer must match
recursively, including scalar types. All four supplied pairs matched.
The table's expected value, leaf type inventory and canonical SHA are derived
from that object, not from the current machine. Re-read hash-verified source
bytes at runtime; copied expected values cannot replace the source check.

The observed object is the unmodified third return value of R23.load_model.
No new field extraction or implicit dtype conversion is invented. R23's
existing conversions are explicit: bnb_config.to_dict(); str of embedding
and output dtype; sorted str parameter-device set; sorted dtype-to-numel
counts from collect_parameter_dtype_numel; integer Linear4bit module count;
model.config._attn_implementation; native model.generation_config.to_dict()
before override; effective_gc.to_dict(); model.generation_config.to_dict()
after override; runtime_metadata(torch); requested dtype literal
"torch.bfloat16". R23 gates model class, eval, 4-bit loading and device/dtype
before returning; these predicates must remain enforced even though some are
not separate keys in the returned dictionary.

For nested to_dict results preserve the EXACT complete key sets and scalar
values of the historical source. Native/effective/after-override configs each
have their own complete observed source key set, listed through the table's
leaf inventory and expected object. Added version-dependent fields are STOP,
not silently ignored. No architectural model.config.to_dict() field list is
claimed by this contract. Strict JSON primitives only; duplicate keys,
non-finite floats and unsupported runtime objects are rejected.

Before serialization, recursively require EXACT built-in types: dict with
only exact str keys; list; str; int excluding bool; finite float; bool; or
None. Subclasses and all other objects are unsupported. A tuple is NOT
converted to a list. An integer (or other non-str) key is NOT converted to a
string. Both cause model_configuration STOP for the post-load object, even
if json.dumps would otherwise produce matching bytes. Do not normalize only
for hashing or treat successful JSON serialization as semantic validation.
Historical JSON cannot prove the exact types of the original in-memory
objects; those are a future instrumented check on the R23 return value.
A failure of that check must be reported, not repaired to manufacture PASS.

Expected and observed byte rule is frozen runner v4's compact JSON:
json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
allow_nan=False).encode("utf-8"), without BOM or final LF. No rounding,
default=str, repr, float/int coercion or implicit normalization. SHA-256 is
64 lowercase hexadecimal characters. Hash equality supplements, and does
not replace, exact shape/type/value equality. Canonical byte sizes and four
model-specific expected hashes are in the binding table. Post-load report
source is the same source path/SHA/pointer, role fixed by this contract.

Post-load report persistence/read-back remains before ROW decisions/START.
Mismatch is model_configuration, not a new retry/recomputation permission.
The same backend metadata runtime must still match the P1/pin authorities.

## 5. Effective generation cross-check and Gemma provenance

For each model require effective_generation_config and
model_generation_config_after_override identical, type-sensitive. The entire
historical effective_generation_config also equals the dry-run counterpart
at /models/<model_id>/effective_generation_config for all four models.
All four comparisons were checked against supplied source bytes.

Gemma has native EOS 1 and effective EOS [1,107]. This is an EXISTING frozen
exception in R15 j13_v2_execution_amendment and R20 effective_eos_by_model;
it is also explicitly enforced in R23. It is not a conflict to fix by copying
R14's native value into the effective config. Effective and native roles
remain distinct. Other models retain their frozen native/effective values.

## 6. Preflight summary and source-role limits

The supplied aggregate J8 report is hash-verified supporting provenance and
has no runtime/configuration object. It supplies no fabricated runtime
binding. Format/accuracy reports, prompt audits and generation records were
not needed for this table and were not inspected. P1's complete R4-R26 and
R30-R33 identities, all R15/R21 inventory identities and P3 prompt-reference
checks remain required by J17. This binding table does not replace them.

## 7. Required synthetic tests before affected code/harness freeze

These are prespecified tests to implement and independently review; none was
run against a candidate runner in this preparation.
1. Every listed source is mandatory; absent/altered source or wrong pointer
   fails closed. Type-sensitive conflicts in a single development/preflight
   source cannot be bypassed by selecting a different agreeing source.
2. Python binding first: short-version mismatch/malformed full-pin prefix;
   current full sys.version mismatch with short version unchanged; no silent
   repin. A full historical sys.version must never be invented.
3. GPU/driver/CUDA/library mismatch; true bool vs int/float; runtime field
   missing/extra; NumPy checked against the pin without claiming historical
   NumPy evidence. Each check cites its exact authoritative source.
4. All four metadata pair checks, dry-run effective-config checks and R14
   overlapping runtime checks. Gemma native 1/effective [1,107] passes its
   existing frozen exception; changed/order-reversed effective list fails.
5. Known canonical bytes/hash from each table expected object. Omitted null,
   extra nested key, dtype spelling change, bool-as-int, 1.0 vs 1,
   non-finite value, unsupported object, changed allocation/count or
   changed effective/after-override config fails exact semantic validation.
   Explicit negative cases: replace an expected list with an equal-valued
   tuple, and replace a string object key with an integer key. Both require
   model_configuration STOP before post-load success or ROW decision/START;
   neither may be normalized, even when serialization is possible.
6. Loader/API traps: no candidate CLI/dev main invocation, no sys.path
   modification, no model loading before gate order allows it; model
   configuration check and post-load persistence before ROW decision/START.
7. TF32/seed/deterministic setup call ordering is instrumented; seed field
   alone must not be accepted as proof of actual setup calls.
8. Baseline config cannot use a P4 binding; missing PC2 authority is STOP.
   Gate reason must match the frozen 38-name STOP vocabulary exactly, with
   separate negative vectors for unknown/newline-suffixed reason as required
   by the a30b8a1 operator decision. Existing approved fixtures stay unchanged.
   This gate rule is a cross-component dependency, not an R1-only authority:
   it must be incorporated into the independently reviewed P6/I/O contract
   (or a separately reviewed runner-contract revision) with those vectors
   before the affected code/harness freeze. R1 PASS alone does not satisfy
   that incorporation. Runner contract v4 remains byte-identical.

## 8. Review and next work

Independent review must check source hashes, pointer values/types, all
cross-source comparisons, the complete post-load hash scope and extraction
API, especially the [NEW] choice in section 4. This is a proposed R1 LLM
binding, not automatic closure or code freeze. Preserve this candidate and
all authorities byte-identically until a review result.
R2 Windows durability, baseline PC2/B6 producer, P6 inspector/builder and I/O
integration remain required. No current capability or runtime is inferred.
