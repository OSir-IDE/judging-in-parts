# C1 execution environment capture method v2 CANDIDATE

Status: review required before operator execution. [NEW] choices below
complete the environment-reference dependency of frozen wire v6 and
architecture v7, frozen by operator-reported commit a67a7fa. They do not
modify those documents or establish an implementation/PC1 freeze.

## 1. Scope and sources

The operator captures the actual target Windows, CPython and installed
NumPy runtime. No values are inferred from historical P0 reports. Importing
NumPy proves import compatibility only, not numerical correctness, full
PC3 success or equality of results across machines. No desired NumPy
version is chosen here and no package is installed, upgraded or removed.

Sources: wire v6 sections 4.1 and 6 (D3, E2, G1, M1), architecture v7
section 4 environment pin. Exact source hashes appear in the capture.

[C1] Operator commit output a67a7fa explicitly lists
protocol/c1_analysis_architecture_v7.md. This is the fixed committed
architecture path expected by the unchanged script. This confirmation is
from supplied operator output, not a local inspection of that repository.

## 2. Prespecified schema and comparison semantics [NEW]

The closed schema has four root keys: schema_version, status, runtime,
capture. No extra keys are allowed at any object level. Duplicate keys
are rejected. schema_version is integer 1; status is creation-time
ENVIRONMENT_REFERENCE_CANDIDATE and is preserved on later freeze.

runtime is the exact equality vector for future runner preallocation,
PC3 and P8 checks: python_implementation, python_version (full sys.version,
not abbreviated), numpy_version (imported numpy.__version__), os_name,
platform_system, platform_release, platform_version, platform_machine,
pointer_bits. Capture requires CPython, Windows/nt and a 64-bit process.
Other actual values are recorded rather than assumed. Future consumers
must recompute all nine fields and compare type and value exactly, before
parse/metric computation or segment allocation as wire v6 requires.

capture records isolated/no-bytecode true, NumPy import success, SHA-256
of the actual capture script, schema, frozen wire and architecture. It
is provenance, not a second runtime equality vector: consumers verify the
whole reference against its authoritative frozen hash and validate these
fields, but do not pretend they are rerunning the capture script.

No timestamps, absolute paths, executable paths, user names, package
locations, complete environment variables, hostname or exception messages
are exported. sys.version may include compiler/build metadata; that exact
public runtime string is intentionally preserved for D3.

The reference is deliberately limited to the shared Python/NumPy/platform
pin. torch, transformers, tokenizers, model/template revisions, inference
hardware and P6 input-replay dependencies need their own reviewed runner
and builder contracts. This file does not attest those identities, BLAS
implementation or universal floating-point portability. Same-pin PC3/P8
and repeated byte-identical output checks remain mandatory.

## 3. Operator setup and authorization

Claude reviews schema, script and method before execution. After PASS,
the operator copies the script to the project root under its unchanged
candidate name and the schema to protocol/ under its unchanged name.
Verify reviewed hashes and checkpoint them with this method and DECISIONS
using explicit paths before capture. Checkpoint authorization is only for
this capture; no locked sources or inference are authorized.

Launch with python -I -B from the same interpreter intended for runner,
PC3 and P8. Both flags are checked before non-sys imports. -I excludes
project shadow modules; -B disables bytecode cache writes. Installed
NumPy initialization still loads its libraries normally. [C3] -I excludes
user site-packages: NumPy must already be importable from this interpreter's
site-packages, including its active venv, not solely a --user installation.
No installation, upgrade or removal is performed during this procedure.
A missing dependency is reported for a separate reviewed setup decision,
not solved automatically. The script does
not import project code, runner, inference packages or arbitrary plugins,
and does not run numerical metrics, RNG, bootstrap or model inference.

[C5] Before checkpoint and capture, use git --no-optional-locks check-attr
text eol on the root capture script and the protocol schema, method v2,
wire v6 and architecture v7. Confirm text/eol=lf coverage and verify the
actual local SHA-256 values. Verify staged and committed blob bytes equal
the working files. After staging, git ls-files --eol must show i/lf w/lf
for these text files. Do not assume wildcard rules from P0 cover them.
Inspect existing .gitattributes; do not edit it or normalize approved bytes
silently. A missing rule or identity mismatch pauses capture for a separate
reviewed correction. Git checks do not open any locked source.

Required arguments: --project-root and --output. Project sanity requires
DECISIONS.md and protocol/, the three source contracts at fixed paths and
the script at its fixed root path. Schema, wire and architecture hashes
are checked before NumPy import. The script self-hash is reported; the
operator compares it with the reviewed/checkpointed hash.

--output is an absolute path ending in exactly
c1_execution_environment_reference_candidate_v1.json, in an already
existing dedicated temporary directory outside the repository. Operator
chooses that directory outside all locked/source and campaign areas.
The script resolves the existing parent and checks realpath/normcase
containment against the repository, including aliases/junctions. It
creates no directories, enumerates no directories and reads no locked
file. No shell redirection is used. Existing files, dangling links or
output inside the repository cause STOP; no replacement or automatic retry.
Filesystem layout must not be modified concurrently during capture.

## 4. Persistence and failures

Validate all values and construct the complete bytes in memory first.
Serialize sorted keys, indent 2, ensure_ascii=true, allow_nan=false,
UTF-8 without BOM and exactly one final LF. Open xb, write/flush/fsync,
close and compare binary read-back byte for byte. Windows durability uses
file fsync; directory fsync is not claimed. Successful read-back is the
completion condition. No schema validator dependency is needed: the
script implements exactly the small object/string/integer/boolean/const/
pattern/minLength subset used by this schema, with exact type checks.

Exit 0 = complete capture pending review; 2 = controlled STOP/interruption;
3 = unexpected technical failure. Console contains only safe phase/code
or exception class, not raw exception messages/tracebacks. No diagnostic
file is written. A failure before xb leaves no output; a failure after
creation can leave a partial file, which must remain as found. No automatic
delete, repair, repin or fallback. A new reviewed operator decision is
required before retry; fixes receive new review/checkpoint identities.

Missing/unimportable NumPy is technical failure without reference, not
an environment pin with a null version. Do not install it automatically.
[C2] Prespecify exactly TWO successful captures, as independent process
launches with the same python -I -B interpreter and unchanged checkpointed
files/environment. The operator provides two distinct already-existing
external temporary directories. Each output keeps the fixed name
c1_execution_environment_reference_candidate_v1.json; neither overwrites
anything. Do not install/update software or change environment between runs.

After both exit 0, compare complete binary bytes and SHA-256, not parsed
JSON or only selected fields. If they differ, preserve both files and
report both complete references and hashes to Claude. Do not choose one,
rerun until matching, normalize runtime fields or weaken the pin. Any
failure also stops the procedure under the failure rules above; it is not
an excuse for an automatic third launch. A corrected procedure requires
a separate reviewed decision.

Repeated capture checks stability of the actual platform values observed
on this Windows runtime, including possible differing runtime resolution
paths. This method does not claim to have independently verified CPython
3.14 platform.py internals. Matching captures do not prove future platform
stability; later runtime mismatches still cause STOP as frozen. They are
not synthetic analysis verification or a numerical portability proof.

## 5. Review and freeze after capture

Send BOTH complete reference files, their SHA-256 values, the byte-equality
result and the two operator-reported exit codes to Claude. Review actual
values and capture identities against the checkpoint before accepting the
pin. An exit-zero message alone is not evidence of the captured values.
Copy approved bytes unchanged to
protocol/c1_execution_environment_reference_v1.json and commit explicitly
with the capture evidence/decision. Its CANDIDATE status remains historical.

[C4] Active PC5 inventory must include:
- protocol/c1_execution_environment_reference_v1.json as reference;
- protocol/c1_execution_environment_reference_schema_v1.json as reference;
- c1_capture_execution_environment_candidate_v1.py as code;
- protocol/c1_execution_environment_capture_method_v2.md as specification;
- audit/c1_execution_environment_repeat_capture_v1.json as reference
  (unchanged bytes of the second complete capture);
- audit/c1_execution_environment_capture_validation_v1.json as reference
  (reviewed operator evidence of the two captures and their comparison).
The historical method v1 is not the active specification.

The first complete capture supplies the canonical reference; the second
is retained unchanged as repeat-capture evidence. The comparison report
records schema_version=1, source=operator_console_evidence,
status=TWO_CAPTURES_IDENTICAL_PENDING_FREEZE, capture_count=2,
operator_reported_exit_codes=[0,0], capture_sha256=[first,second],
identical_bytes=true, capture_script_sha256 and schema_sha256. All hashes
must match the actual files/checkpoint. These are prespecified report
fields, not values asserted before execution. That report is transcribed
operator evidence, not an independent rerun; no paths or timestamps are
included. Its creation and review happen only after the two captures.
On disagreement/failure no success report is fabricated. Both original
capture files remain preserved and are supplied for review.

All listed PC5 artifacts must meet the shared tracked-working-file/HEAD
identity rules. Frozen reference hash covers capture provenance; consumers
can check schema/script hashes against these inventoried artifacts rather
than relying on untracked or absent files. The runner takes its
expected hash from committed PC5 before allocating every segment. P6 emits
one mandatory identities.references entry at the fixed path. P8 obtains
its expected hash from the P7-sealed manifest, checks current bytes and
P7 reference blob, validates the runtime and segment environment hashes;
P8 does not parse PC5. No updates between campaign start and P8; mismatch
means STOP, not silently editing/replacing the reference.

## 6. Verification and limits of this submission

Author checks: ASCII/LF schema/script/method, JSON schema parse, AST and
in-memory compile only. No candidate module was imported, no capture was
executed, no Windows result or compatibility assertion is claimed.

Before future environment-gate code freeze, synthetic tests must cover:
all nine runtime mismatches, extra/missing fields and bool-as-int; wrong
schema/source/reference hashes and duplicate JSON keys; missing NumPy;
nonisolated/no-bytecode launch and project shadow modules; wrong script
location; output existence/link/inside-project/junction/case/8.3 aliases;
prewrite failure with no artifact; fsync/read-back interruption preserving
partials; safe diagnostics containing no sentinel exception message;
manifest missing/duplicate reference, altered P7 blob and segment hash;
preallocation mismatch creates no segment and consumes no number.

These are prescribed future tests, not executed evidence. The capture
script itself has static review pending; future gates must use the exact
schema and comparison semantics, not infer them from its output alone.

## 7. Revision history

V2 changes only the method: C1 records the operator-reported committed
architecture path; C2 prespecifies two captures and comparison; C3 explains
-I user-site exclusion; C4 fixes the PC5 inventory and comparison evidence;
C5 requires actual newline/byte checks before capture. Schema and script
remain byte-identical to the static-PASS v1 artifacts. No execution.
