"""C1 test runner v1: rehearsal, LLM phase, baseline phase and closure.

Implements c1_test_runner_completion_spec_v1.md under execution amendment v1,
runner contract v4 (as amended) and J17 v12. Launched by the operator only:

  python -I -B c1_test_runner_v1.py check --project-root P --output-dir NEW
  python -I -B c1_test_runner_v1.py P4|P5 --project-root P --campaign-root C
      --pc5 protocol/c1_pre_campaign_manifest_v1.json --p0-report-sha256 HASH
      (--uninterrupted | --resume process|system|unknown --resume-reason TEXT
       [--storage-inspection clean|problem])
  python -I -B c1_test_runner_v1.py P6 --project-root P --campaign-root C
      --pc5 ... --p0-report-sha256 HASH --no-incident-since-last-segment

No command accepts a gold or locked-source argument. Importing this module has
no side effect. Frozen functions are called from the verified bytes of R23 and
of the baseline module; none is copied.
"""
from __future__ import annotations

import argparse
import contextlib
import gc
import hashlib
import importlib.metadata
import json
import math
import os
import re
import shutil
import subprocess
import sys
import traceback
import types
import warnings
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

RUNNER = "c1_test_runner_v1.py"
R23 = "c1_j13_runner_v4.py"
BASELINE = "c1_nli_baseline_checks_v1.py"
TESTS = "c1_test_runner_tests_v1.py"
P0_TOOL = "c1_p0_materialize_test_inputs_v1.py"
PC5 = "protocol/c1_pre_campaign_manifest_v1.json"
J17 = "protocol/j17_test_execution_spec_v12.txt"
AMENDMENT = "protocol/c1_execution_amendment_v1.md"
COMPLETION = "protocol/c1_test_runner_completion_spec_v1.md"
TYPE_CORRECTION = "protocol/c1_test_runner_r1_type_correction_v1.md"
TABLE = "protocol/c1_test_runner_r1_binding_table_v2.json"
HISTORICAL_TABLE = "protocol/c1_test_runner_r1_binding_table_candidate_v1.json"
ENVIRONMENT = "protocol/c1_execution_environment_reference_v2.json"
P0_CONTRACT = "protocol/c1_p0_materialization_report_schema_v1.json"
PAYLOAD_SCHEMA = "protocol/c1_test_runner_gate_payload_schema_candidate_v3.json"
WIRE = "protocol/c1_analysis_external_artifact_contract_v6.md"
PROMPT_MANIFEST = "protocol/j12_prompt_protocol_manifest_v4.json"
DEVELOPMENT_FREEZE = "audit/c1_j16_schema_v2_dev_artifact_freeze.json"
DEVELOPMENT_INPUT = "data/refnli_c1/refnli_dev_inputs.jsonl"
BASELINE_REPORT = "audit/c1_nli_baseline_technical_report_v1.json"
ENCODING_REFERENCE = "protocol/c1_nli_encoding_reference_v1.json"
CHECK_REPORT = "audit/c1_test_runner_check_report_v1.json"
SYNTHETIC_REPORT = "audit/c1_test_runner_synthetic_report_v1.json"
SYNTHETIC_TOTALS = {"tests_run": 87, "subtests_run": 1199}    # the approved suite

FIXED_SHA256 = {
    J17: "9117c5e8c448c551918057b422ca6293e20baa5e3b88f031bfa93d1b63682234",
    R23: "028cebdcef5378de0de7447d89346f832b58e524004dad87a1e0fbc12416133d",
    BASELINE: "3001e134129b2fb27488ef09bd8f8a84729d35712affa2a32fac38662171f429",
    AMENDMENT: "a9eba56dde8f95e2f4bc7fa8dbe9b819c01162616d51c48242b7d2487494a0be",
    P0_CONTRACT: "6c8c386adceb5db89b25582df33fb1e1d9dcfea00c74b5a275e9260f6be10e50",
    PAYLOAD_SCHEMA: "28b3c9ef2f806e2184925ed7f1bd73561f5dd654028ed7b229efcde8da528135",
    WIRE: "d8e0fe3d9442af5216c94c32013c0ee55dce7923b5716b1ef0adb1ca2f218ef6",
    TABLE: "d441ffe7ce02b8c043355027a4a51f8fe1372d76bb559b126def0476fdef9c16",
    HISTORICAL_TABLE: "bbe5f5527a1676856a885d053147298ce1268867cc1167bdd7241406b15c2c30",
    ENVIRONMENT: "d4d0538e591f95a818cf0f425498ba711dc2af9bf5e5127b591810a17c62bdc8",
}
# Kinds that PC5 must give to the artifacts used directly by this program.
REQUIRED_KINDS = {
    RUNNER: "code", R23: "code", BASELINE: "code", P0_TOOL: "code",
    TESTS: "code",
    J17: "specification", AMENDMENT: "specification", COMPLETION: "specification",
    TYPE_CORRECTION: "specification", ENVIRONMENT: "reference",
    BASELINE_REPORT: "baseline_technical_report",
    ENCODING_REFERENCE: "nli_encoding_reference",
    CHECK_REPORT: "runner_dry_run_report",
    SYNTHETIC_REPORT: "runner_dry_run_report",
}
PC5_KINDS = {"code", "specification", "reference", "baseline_technical_report",
             "nli_encoding_reference", "analysis_verification_report",
             "runner_dry_run_report"}

INPUT = "inputs/refnli_test_inputs.jsonl"
P0_REPORT = "materialization/p0_materialization_report.json"
P0_LOG = "materialization/p0_diagnostics.log"
PAYLOADS = "materialization/runner_gate_reports"
MANIFEST = "closure/output_manifest.json"
METADATA, GATES, RECORDS, ERRORS, CLOSE = (
    "segment_metadata.json", "gate_report.json", "records.jsonl", "errors.log",
    "segment_close.json")
SEGMENT_FILES = {METADATA, GATES, RECORDS, ERRORS, CLOSE}

MODELS = ["qwen2.5_7b_instruct", "llama3.1_8b_instruct", "gemma2_9b_it",
          "mistral_7b_instruct_v0.3"]
CONDITIONS = ["H-base", "H-direct", "H-matched", "D-matched"]
NLI_MODEL, NLI_CONDITION = "nli_baseline", "NLI-baseline"
TEST_ROWS = 861
SAMPLE_ROWS = 20
MAX_ROW_ID = 1142
FIELDS = ["row_id", "hypothesis", "premise", "source"]
GATE_SCHEDULE = {"P4": ["P1", "P2", "P3"], "P5": ["P1", "P2", "E3"]}
KINDS_OF_INTERRUPTION = ("process", "system", "unknown")
INSPECTED = "storage inspection: clean; "

GATE_REASONS = frozenset("""
isolated_python_required path_contract pc5_identity environment_identity
segment_numbering segment_collision segment_initialization gate_payload_persistence
gate_report_persistence p1_artifact_identity p1_p0_report_contract p1_runtime_identity
p1_configuration_identity p2_input_identity p2_input_contract p3_reference_contract
p3_rendered_hash e3_reference_contract e3_encoded_hash operator_decision_contract
anomaly_observation_changed duplicate_operator_decision g5_segment_identity
g5_record_identity g5_input_identity g6_operator_decision_required
g6_candidate_ambiguity event_consistency phase_barrier model_configuration nli_nonfinite
row_persistence segment_closure durability_unavailable management_event_persistence
row_decision_scope gate_payload_identity operator_stop_campaign
""".split())
STOP_CODES = GATE_REASONS | {"log_format", "log_sequence", "log_identity",
                             "segment_history", "resume_reason_required"}
HEX = re.compile(r"[0-9a-f]{64}")
# The only words that a STOP may show on the console next to its code.
CONSOLE_WORDS = {*MODELS, NLI_MODEL, *CONDITIONS, NLI_CONDITION, "P1", "P2", "P3", "E3", PC5,
                 PROMPT_MANIFEST, DEVELOPMENT_FREEZE, DEVELOPMENT_INPUT, *FIXED_SHA256,
                 *REQUIRED_KINDS}

LLM_KEYS = {
    "protocol_manifest_sha256", "runner_sha256", "schema_version", "model_id", "repo_id",
    "revision", "row_id", "condition", "source", "rendered_prompt_sha256",
    "input_token_count", "generated_token_ids_raw", "generated_token_count",
    "terminal_eos", "terminal_eos_token_id", "finish_reason", "hit_max_new_tokens",
    "raw_generated_text", "parse"}
DECODED_KEYS = ("generated_token_ids_raw", "generated_token_count", "terminal_eos",
                "terminal_eos_token_id", "finish_reason", "hit_max_new_tokens",
                "raw_generated_text")
NLI_KEYS = {"runner_sha256", "model_id", "repo_id", "revision", "row_id", "condition",
            "encoded_input_sha256", "input_token_count", "status", "logits",
            "probabilities", "predicted_label", "tie"}


class Stop(Exception):
    """Controlled STOP: a fixed code and optionally what it refers to."""

    def __init__(self, code, identifier=None, details=None):
        super().__init__(code)
        self.code = code
        self.identifier = identifier
        self.details = details


def stop_text(stop):
    """Console text: the identifier appears only if every word of it is fixed."""
    words = str(stop.identifier).split(" ")
    if all(word in CONSOLE_WORDS or re.fullmatch(r"segment_[0-9]{4}|[0-9]{1,4}", word)
           for word in words):
        return f"{stop.code} [{stop.identifier}]"
    return stop.code


class WriteStop(Stop):
    """A failed campaign write. The segment is left as it is, without a close."""


def require(condition, code, identifier=None):
    if not condition:
        raise Stop(code, identifier)


@contextlib.contextmanager
def mapped(code, *errors, identifier=None):
    """Turn the named exceptions into one STOP. The original stays in the traceback."""
    try:
        yield
    except Stop:
        raise
    except errors as exc:
        raise Stop(code, identifier) from exc


# --- Bytes and JSON --------------------------------------------------------

def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def is_hash(value):
    return type(value) is str and HEX.fullmatch(value) is not None


def is_int(value, low=0, high=None):
    return type(value) is int and value >= low and (high is None or value <= high)


def has_keys(value, keys):
    return type(value) is dict and set(value) == set(keys)


def canonical(value):
    """Compact form. Equal bytes imply equal keys, values and JSON types."""
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("ascii")


def same(left, right):
    return canonical(left) == canonical(right)


def pretty(value):
    return (json.dumps(value, ensure_ascii=True, sort_keys=True, indent=2,
                       allow_nan=False) + "\n").encode("ascii")


def _unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key")
    return result


def _finite(text):
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("non-finite number")
    return value


def _no_constant(text):
    raise ValueError("non-finite constant")


def strict_json(raw):
    """UTF-8 without BOM, no duplicate key, no non-finite number. ValueError if not."""
    return json.loads(raw.decode("utf-8", "strict"), object_pairs_hook=_unique_object,
                      parse_float=_finite, parse_constant=_no_constant)


def pointer(value, path):
    """RFC 6901 lookup; KeyError or IndexError if absent."""
    for part in path.split("/")[1:]:
        part = part.replace("~1", "/").replace("~0", "~")
        value = value[int(part)] if type(value) is list else value[part]
    return value


def write_new(path, data, code):
    """Exclusive creation, flush, fsync and read-back. Remnants are preserved."""
    try:
        with open(path, "xb") as handle:
            written = handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        complete = written == len(data) and path.read_bytes() == data
    except OSError as exc:
        raise WriteStop(code) from exc
    if not complete:
        raise WriteStop(code)


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --- Paths -----------------------------------------------------------------

def real(path):
    return os.path.normcase(os.path.realpath(path))


def within(child, parent):
    try:
        return os.path.commonpath([real(child), real(parent)]) == real(parent)
    except ValueError:
        return False


def valid_relative(path):
    """Canonical relative POSIX path that is safe on Windows."""
    if type(path) is not str or not path:
        return False
    for part in path.split("/"):
        if (part in ("", ".", "..") or part[-1] in ". "
                or re.search(r'[\\:~*?"<>|\x00-\x1f]', part)
                or re.fullmatch(r"(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9]|conin\$|conout\$)"
                                r"(\..*)?", part)):
            return False
    return True


def entries(folder):
    """Direct entries by name; links, junctions and hard-linked files are rejected."""
    found = {}
    for entry in sorted(folder.iterdir(), key=lambda item: item.name):
        require(not entry.is_symlink() and not entry.is_junction()
                and (entry.is_dir() or entry.is_file() and entry.stat().st_nlink == 1),
                "path_contract")
        found[entry.name] = entry
    return found


# --- Project identity ------------------------------------------------------

class Project:
    """The committed study repository, read only."""

    def __init__(self, root, own_path):
        self.root = Path(root)
        require(self.root.is_absolute() and self.root.is_dir()
                and real(self.root) == real(Path(own_path).parent)
                and Path(own_path).name == RUNNER, "path_contract")
        executable = shutil.which("git")
        require(executable is not None and not within(executable, self.root), "pc5_identity")
        self.executable = str(Path(executable).resolve())
        top = self.git("rev-parse", "--show-toplevel").decode("utf-8").strip()
        require(real(top) == real(self.root), "path_contract")
        self.head = self.git("rev-parse", "HEAD").decode("ascii").strip()
        self.dirty = set(self.git("diff", "--name-only", "--no-ext-diff", "--no-textconv",
                                  "-z", self.head).decode("utf-8").split("\0"))
        self.artifacts = None
        self.pc5_sha256 = None

    def git(self, *arguments, data=None):
        environment = {key: value for key, value in os.environ.items()
                       if not key.upper().startswith("GIT_")}
        try:
            return subprocess.run(
                [self.executable, "--no-optional-locks", "-C", str(self.root), *arguments],
                input=data, check=True, capture_output=True, env=environment).stdout
        except (OSError, subprocess.CalledProcessError) as exc:
            raise Stop("pc5_identity") from exc

    def blobs(self, paths):
        """Committed content at HEAD; None for a path that is not tracked there."""
        request = "".join(f"{self.head}:{path}\n" for path in paths).encode("utf-8")
        answer, position, found = self.git("cat-file", "--batch", data=request), 0, {}
        for path in paths:
            end = answer.index(b"\n", position)
            header = answer[position:end].split(b" ")
            position = end + 1
            if header[-1] == b"missing":
                found[path] = None
                continue
            require(len(header) == 3 and header[1] == b"blob", "pc5_identity", path)
            size = int(header[2])
            found[path] = answer[position:position + size]
            position += size + 1
        return found

    def read(self, path, expected=None, code="pc5_identity"):
        """Working bytes equal to the committed ones and to the expected hash."""
        require(valid_relative(path), "path_contract")
        try:
            raw = (self.root / path).read_bytes()
        except OSError as exc:
            raise Stop(code, path) from exc
        require(self.blobs([path])[path] == raw, code, path)
        require(expected is None or sha256(raw) == expected, code, path)
        return raw

    def load_pc5(self, path):
        """P0 specification v4 section 2a."""
        require(path == PC5, "path_contract")
        raw = self.read(path)
        with mapped("pc5_identity", ValueError):
            value = strict_json(raw)
        require(has_keys(value, ("manifest_type", "schema_version", "artifacts"))
                and value["manifest_type"] == "c1_pre_campaign_manifest"
                and type(value["schema_version"]) is int and value["schema_version"] == 1
                and type(value["artifacts"]) is list, "pc5_identity")
        artifacts, folded = {}, set()
        for item in value["artifacts"]:
            require(has_keys(item, ("path", "sha256", "kind"))
                    and valid_relative(item["path"]) and is_hash(item["sha256"])
                    and type(item["kind"]) is str and item["kind"] in PC5_KINDS
                    and item["path"] != PC5 and item["path"].casefold() not in folded,
                    "pc5_identity")
            folded.add(item["path"].casefold())
            artifacts[item["path"]] = item
        require(PC5_KINDS - {"reference"} <= {item["kind"] for item in artifacts.values()},
                "pc5_identity")
        for name, kind in REQUIRED_KINDS.items():
            require(name in artifacts and artifacts[name]["kind"] == kind,
                    "pc5_identity", name)
        for name, expected in FIXED_SHA256.items():
            require(name in artifacts and artifacts[name]["sha256"] == expected,
                    "pc5_identity", name)
        self.artifacts, self.pc5_sha256 = artifacts, sha256(raw)

    def expected(self, path):
        """Hash fixed by PC5; before PC5 exists, by this file or by HEAD."""
        if self.artifacts is not None:
            require(path in self.artifacts, "pc5_identity", path)
            return self.artifacts[path]["sha256"]
        if path in FIXED_SHA256:
            return FIXED_SHA256[path]
        blob = self.blobs([path])[path]
        require(blob is not None, "pc5_identity", path)
        return sha256(blob)


def load_module(name, raw, path):
    """Execute verified bytes; the file is not reopened and sys.path is unchanged."""
    module = types.ModuleType(name)
    module.__file__ = str(path)
    sys.modules[name] = module
    exec(compile(raw, str(path), "exec", dont_inherit=True), module.__dict__)
    return module


# --- Console and process streams -------------------------------------------

class Output:
    """Safe console. Everything else printed by the process goes to another file."""

    def __init__(self):
        self.saved = None
        self.streams = None

    def redirect(self, target):
        """In a Windows console sys.stdout and sys.stderr can write only to the console.

        They would fail on a file, so ordinary streams on descriptors 1 and 2 replace them.
        """
        sys.stdout.flush()
        sys.stderr.flush()
        if self.saved is None:
            self.streams = (sys.stdout, sys.stderr)
            self.saved = (os.dup(1), os.dup(2))
        os.dup2(target, 1)
        os.dup2(target, 2)
        sys.stdout, sys.stderr = (
            open(descriptor, "w", buffering=1, encoding="utf-8", errors="backslashreplace",
                 closefd=False) for descriptor in (1, 2))

    def restore(self):
        """Can be repeated if Ctrl+C interrupts it: the saved copies are closed last."""
        if self.saved is None:
            return
        for stream in (sys.stdout, sys.stderr):
            with contextlib.suppress(OSError, ValueError):
                stream.flush()
        for descriptor, saved in zip((1, 2), self.saved):
            os.dup2(saved, descriptor)
        sys.stdout, sys.stderr = self.streams
        copies, self.saved = self.saved, None
        for saved in copies:
            os.close(saved)

    def say(self, text):
        data = (text + "\n").encode("ascii", "backslashreplace")
        with contextlib.suppress(OSError):
            os.write(1 if self.saved is None else self.saved[0], data)


@contextlib.contextmanager
def discarded_streams(output):
    """For commands without errors.log."""
    with open(os.devnull, "ab") as sink:
        output.redirect(sink.fileno())
        try:
            yield
        finally:
            output.restore()


# --- Context: verified authorities and libraries ---------------------------

@dataclass
class Context:
    project: object
    output: object
    runner_sha256: str
    r23: object
    baseline: object
    table: dict
    schema: dict = None
    np: object = None
    campaign: Path = None
    environment: dict = None
    authorities: dict = None        # path -> expected SHA-256
    state: object = None            # R23 FrozenState
    templates: dict = None
    local_files: dict = None        # tokenizer files recorded by the check command
    p0: dict = None
    p0_sha256: str = None
    p0_confirmed: str = None        # hash that the operator copied from a complete P0
    passed: dict = field(default_factory=dict)   # gate -> details of a passed payload
    rows: list = None
    torch: object = None
    transformers: object = None
    tools: dict = field(default_factory=dict)
    nli_tokenizer: object = None
    nli_snapshot: object = None

    def identities(self):
        return {
            "runner_sha256": self.runner_sha256,
            "parser_runner_sha256": FIXED_SHA256[R23],
            "j17_sha256": FIXED_SHA256[J17],
            "amendment_sha256": FIXED_SHA256[AMENDMENT],
            "pc5_sha256": self.project.pc5_sha256,
            "environment_sha256": FIXED_SHA256[ENVIRONMENT],
        }

    def document(self, path, code="p1_artifact_identity"):
        """Parsed JSON of a repository artifact whose identity is verified again."""
        require(path in self.authorities, code, path)
        raw = (self.project.root / path).read_bytes()
        require(sha256(raw) == self.authorities[path], code, path)
        with mapped(code, ValueError, identifier=path):
            return strict_json(raw)


def open_project(root, own_path, output, pc5=None):
    """Identities required before any campaign write (amendment section 6.1)."""
    project = Project(root, own_path)
    if pc5 is not None:
        project.load_pc5(pc5)
    own = project.read(RUNNER, project.expected(RUNNER))
    r23 = load_module("c1_j13_runner_v4",
                      project.read(R23, FIXED_SHA256[R23]), project.root / R23)
    baseline = load_module("c1_nli_baseline_checks_v1",
                           project.read(BASELINE, FIXED_SHA256[BASELINE]),
                           project.root / BASELINE)
    table = strict_json(project.read(TABLE, FIXED_SHA256[TABLE]))
    reference = strict_json(project.read(ENVIRONMENT, FIXED_SHA256[ENVIRONMENT]))
    schema = strict_json(project.read(PAYLOAD_SCHEMA, FIXED_SHA256[PAYLOAD_SCHEMA]))
    ctx = Context(project, output, sha256(own), r23, baseline, table, schema)
    if pc5 is not None:
        verify_rehearsal(ctx)
    import numpy
    ctx.np = numpy
    ctx.environment = baseline.observe_environment(numpy)
    with mapped("environment_identity", baseline.BaselineStop):
        baseline.verify_environment(ctx.environment, table)
    require(same(ctx.environment, reference["runtime"]), "environment_identity")
    baseline.set_offline()
    return ctx


def verify_rehearsal(ctx):
    """PC4: both reports belong to this exact runner and passed in full."""
    raw = {path: ctx.project.read(path, ctx.project.expected(path))
           for path in (CHECK_REPORT, SYNTHETIC_REPORT)}
    with mapped("pc5_identity", ValueError, KeyError, TypeError, AttributeError):
        check, tests = (strict_json(value) for value in raw.values())
        require(check["report_type"] == "c1_test_runner_check"
                and check["status"] == "passed"
                and check["runner_sha256"] == ctx.runner_sha256, "pc5_identity", CHECK_REPORT)
        require(tests["status"] == "PASS" and tests["selection"] == "all"
                and tests["sha256"][RUNNER] == ctx.runner_sha256
                and tests["sha256"][TESTS] == ctx.project.expected(TESTS)
                and all(same(tests[name], total)
                        for name, total in SYNTHETIC_TOTALS.items()),
                "pc5_identity", SYNTHETIC_REPORT)


def open_campaign(ctx, root):
    root = Path(root)
    require(root.is_absolute() and root.is_dir() and not within(root, ctx.project.root)
            and not within(ctx.project.root, root), "path_contract")
    ctx.campaign = Path(os.path.realpath(root))
    for path in entries(ctx.campaign).values():    # no link before any file is opened
        if path.is_dir():
            entries(path)


@contextlib.contextmanager
def single_process(ctx):
    """One campaign process at a time.

    The lock is on one byte far beyond the end of the P0 report, which exists
    before the first launch and is never changed. Windows releases it when the
    process ends for any reason.
    """
    import msvcrt
    try:
        handle = open(ctx.campaign / P0_REPORT, "rb", buffering=0)
    except OSError as exc:
        raise Stop("p1_p0_report_contract") from exc
    with handle:
        handle.seek(2 ** 30)
        with mapped("segment_collision", OSError):
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        handle.seek(0)
        confirmed = sha256(handle.read()) == ctx.p0_confirmed
        try:
            require(confirmed, "p1_p0_report_contract")
            yield
        finally:
            handle.seek(2 ** 30)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


# --- P1 authorities --------------------------------------------------------

def referenced_files(value):
    """Every {path, sha256} pair, and every path-keyed {sha256} entry, in a manifest."""
    found = []
    if type(value) is dict:
        if type(value.get("path")) is str and is_hash(value.get("sha256")):
            found.append((value["path"], value["sha256"]))
        for key, item in value.items():
            if (type(item) is dict and "path" not in item and is_hash(item.get("sha256"))
                    and ("/" in key or key.endswith(".py") or key.startswith("."))):
                found.append((key, item["sha256"]))
            found.extend(referenced_files(item))
    elif type(value) is list:
        for item in value:
            found.extend(referenced_files(item))
    return found


def j17_references(raw):
    """R4-R26 and R30-R33 as listed in the frozen J17 text."""
    found = re.findall(r"^R(\d+)\s+(\S+)(?: \(commit [0-9a-f]+\))?\n\s+([0-9a-f]{64})$",
                       raw.decode("utf-8"), re.MULTILINE)
    require([int(number) for number, _, _ in found]
            == [*range(4, 27), *range(30, 34)], "p1_artifact_identity")
    return [(path, digest) for _, path, digest in found]


def load_authorities(ctx):
    """Expected hash of every repository file that P1 must verify."""
    project, expected = ctx.project, {}

    def add(path, digest):
        require(valid_relative(path) and expected.setdefault(path, digest) == digest,
                "p1_artifact_identity", path)

    for path, digest in FIXED_SHA256.items():
        add(path, digest)
    for path, digest in j17_references(project.read(
            J17, FIXED_SHA256[J17], "p1_artifact_identity")):
        add(path, digest)
    for path in (PROMPT_MANIFEST, DEVELOPMENT_FREEZE):
        for item in referenced_files(strict_json(project.read(
                path, expected[path], "p1_artifact_identity"))):
            add(*item)
    history = strict_json(project.read(
        HISTORICAL_TABLE, FIXED_SHA256[HISTORICAL_TABLE], "p1_artifact_identity"))
    for path, digest in referenced_files([history, ctx.table]):
        add(path, digest)
    if project.artifacts is not None:
        for path, item in project.artifacts.items():
            add(path, item["sha256"])
    else:
        for path in (BASELINE_REPORT, ENCODING_REFERENCE):
            add(path, project.expected(path))
    ctx.authorities = expected


def identity_checks(ctx):
    paths = sorted(ctx.authorities)
    blobs, checks = ctx.project.blobs(paths), []
    for path in paths:
        try:
            working = (ctx.project.root / path).read_bytes()
        except OSError as exc:
            raise Stop("p1_artifact_identity", path) from exc
        require(blobs[path] is not None, "p1_artifact_identity", path)
        checks.append({
            "path": path, "expected_sha256": ctx.authorities[path],
            "working_sha256": sha256(working), "head_blob_sha256": sha256(blobs[path]),
            "tracked_clean": path not in ctx.project.dirty and working == blobs[path]})
    return checks


def verify_history(ctx):
    """R1 contract v2: the historical sources still agree with each other in full."""
    history = ctx.document(HISTORICAL_TABLE)
    sources = {}

    def value(source):
        path = source["path"]
        if path not in sources:
            sources[path] = ctx.document(path)
        return pointer(sources[path], source["json_pointer"])

    with mapped("p1_runtime_identity", KeyError, IndexError):
        for item in history["runtime_bindings"]:
            require(same(value(item["source"]), item["expected"]),
                    "p1_runtime_identity", item["field"])
        prefix = re.match(r"([0-9]+)\.([0-9]+)\.([0-9]+)(?=\s)",
                          ctx.environment["python_version"])
        require(prefix is not None and ".".join(prefix.groups())
                == history["runtime_bindings"][0]["expected"], "p1_runtime_identity", "python")
    with mapped("p1_configuration_identity", KeyError, IndexError):
        for old, new in zip(history["configuration_bindings"],
                            ctx.table["configuration_bindings"], strict=True):
            model = old["model_id"]
            expected = old["expected"]
            effective = expected["effective_generation_config"]
            current = json.loads(canonical(value(new["source"])))
            current["model_runtime"]["gpu_driver"] = expected["model_runtime"]["gpu_driver"]
            require(new["model_id"] == model
                    and same(value(old["source"]), expected)
                    and same(value(old["cross_check_source"]), expected)
                    and same(value(old["dry_run_generation_cross_check"]), effective)
                    and same(expected["model_generation_config_after_override"], effective)
                    and same(current, expected), "p1_configuration_identity", model)


def runtime_checks(ctx, observed=None):
    """The 14 fields in each of the four current preflight sources."""
    checks = []
    for binding in ctx.table["configuration_bindings"]:
        source = ctx.document(binding["source"]["path"])
        for item in ctx.table["active_runtime"]:
            name = item["field"]
            expected = pointer(source, item["json_pointer"])
            require(same(expected, item["expected"]), "p1_runtime_identity", name)
            seen = expected if observed is None else observed.get(name)
            checks.append({
                "field": name, "expected": expected, "observed": seen,
                "equal": same(expected, seen),
                "source": {"path": binding["source"]["path"],
                           "sha256": binding["source"]["sha256"],
                           "json_pointer": item["json_pointer"]}})
    return checks


def configuration_checks(ctx):
    """Expected post-load objects of the four LLMs and of the baseline."""
    checks = []
    for binding in ctx.table["configuration_bindings"]:
        source = binding["source"]
        value = pointer(ctx.document(source["path"]), source["json_pointer"])
        checks.append((binding["model_id"], dict(source), binding["canonical_sha256"], value))
    report = ctx.document(BASELINE_REPORT, "p1_configuration_identity")
    require(report.get("status") == "passed"
            and report.get("producer_sha256") == FIXED_SHA256[BASELINE]
            and report.get("encoding_reference_sha256") == ctx.authorities[ENCODING_REFERENCE],
            "p1_configuration_identity", NLI_MODEL)
    checks.append((NLI_MODEL, {
        "path": BASELINE_REPORT, "sha256": ctx.authorities[BASELINE_REPORT],
        "json_pointer": "/effective_configuration"},
        report.get("effective_configuration_sha256"), report.get("effective_configuration")))
    result = []
    for model_id, source, expected, value in checks:
        observed = sha256(canonical(value))
        result.append({"model_id": model_id, "role": "post_load_source", "source": source,
                       "expected_sha256": expected, "observed_sha256": observed,
                       "equal": expected == observed})
    return result


def read_p0_report(ctx):
    """Contract of c1_p0_materialization_report_schema_v1.json."""
    code = "p1_p0_report_contract"
    contract = ctx.document(P0_CONTRACT)
    try:
        raw = (ctx.campaign / P0_REPORT).read_bytes()
    except OSError as exc:
        raise Stop(code) from exc
    with mapped(code, ValueError):
        report = strict_json(raw)
    require(raw.endswith(b"\n") and has_keys(report, contract["exact_top_level_keys"]), code)
    for name, value in contract["fixed_values"].items():
        require(same(report[name], value), code, name)
    identity = contract["identity_expectations"]
    output, empty = report["output"], report["empty_string_counts"]
    sources = {name: {"sha256": digest, "verified": True}
               for name, digest in identity["production_source_sha256"].items()}
    require(report["j17_sha256"] == identity["j17_sha256"] == FIXED_SHA256[J17]
            and report["p0_specification_sha256"] == identity["p0_specification_sha256"]
            and report["pc5_sha256"] == ctx.project.pc5_sha256
            and report["tool_sha256"] == ctx.authorities[P0_TOOL]
            and same(report["source_hashes"], sources)
            and report["python_version"] == ctx.environment["python_version"]
            and type(report["repository_commit"]) is str
            and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", report["repository_commit"])
            and type(report["git_version"]) is str
            and has_keys(output, ("path", "sha256", "bytes", "lines"))
            and output["path"] == INPUT and is_hash(output["sha256"])
            and is_int(output["bytes"]) and is_int(output["lines"])
            and output["lines"] == TEST_ROWS
            and has_keys(empty, FIELDS[1:])
            and all(is_int(count, 0, TEST_ROWS) for count in empty.values()), code)
    require(sha256(raw) == ctx.p0_confirmed, code)
    ctx.p0, ctx.p0_sha256 = report, sha256(raw)


def file_sha256(path):
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def local_model_files(ctx, model_id, weights):
    """SHA-256 of the pinned local files of one LLM: its weights, or all the others."""
    from huggingface_hub import constants
    info = ctx.state.models[model_id]
    folder = (Path(constants.HF_HUB_CACHE) / ("models--" + info["repo_id"].replace("/", "--"))
              / "snapshots" / info["revision"])
    with mapped("p1_artifact_identity", OSError, identifier=model_id):
        return {entry.name: file_sha256(entry) for entry in sorted(folder.iterdir())
                if (entry.suffix == ".safetensors") == weights}


def reject_local_copies(models):
    """Transformers prefers a relative folder with the name of the repository."""
    for info in models.values():
        require(not os.path.lexists(info["repo_id"]), "p1_artifact_identity", info["repo_id"])


def load_frozen_state(ctx):
    """R23 checks of its own frozen files, and the prompt templates."""
    with mapped("p1_artifact_identity", ctx.r23.ProtocolError):
        ctx.state = ctx.r23.verify_frozen_state(ctx.project.root)
        ctx.r23.verify_j16_final_freeze(ctx.state)
        ctx.templates = {condition: ctx.r23.prompt_template_text(ctx.state, condition)
                         for condition in CONDITIONS}
        require(ctx.state.j11["primary_model_family"]["order"] == MODELS
                and ctx.r23.CONDITIONS == CONDITIONS
                and ctx.table["model_order"] == MODELS, "p1_artifact_identity")
    reject_local_copies(ctx.state.models)


def verify_local_files(ctx, model_id, weights, code):
    """The local files are the ones recorded by the frozen check report."""
    recorded = ctx.document(CHECK_REPORT)["llm_weights" if weights else "llm_local_files"]
    require(same(local_model_files(ctx, model_id, weights), recorded[model_id]),
            code, model_id)


def verify_tokenizer_files(ctx):
    for model_id in MODELS:
        verify_local_files(ctx, model_id, False, "p1_artifact_identity")


def p1_details(ctx, runtime=None):
    """Complete P1 details; without a runtime, the details of a passed P1."""
    return {
        "pc5_sha256": ctx.project.pc5_sha256,
        "environment_sha256": FIXED_SHA256[ENVIRONMENT],
        "p0_report_sha256": ctx.p0_sha256,
        "identities": identity_checks(ctx),
        "environment_checks": [
            {"field": item["field"], "expected": item["expected"],
             "observed": ctx.environment[item["field"]],
             "equal": same(item["expected"], ctx.environment[item["field"]])}
            for item in ctx.table["active_environment"]["bindings"]],
        "development_runtime_checks": runtime_checks(ctx, runtime),
        "configuration_checks": configuration_checks(ctx),
        "p0_report_contract_passed": True,
        "locked_sources_opened": 0,
    }


def plain_runtime(runtime):
    """R1 type correction, first conversion, on a copy."""
    from torch.torch_version import TorchVersion
    require(type(runtime) is dict and "pytorch" in runtime, "p1_runtime_identity")
    version = runtime["pytorch"]
    return {**runtime, "pytorch": str(version) if type(version) is TorchVersion else version}


def load_runtime(ctx):
    """R23 policy settings, then the 14 observed runtime fields."""
    with mapped("p1_runtime_identity", ctx.r23.ProtocolError):
        _, ctx.torch, ctx.transformers, _ = ctx.r23.import_runtime(ctx.state)
        runtime = plain_runtime(ctx.r23.runtime_metadata(ctx.torch))
    with mapped("p1_runtime_identity", ctx.baseline.BaselineStop):
        ctx.baseline.require_plain_json(runtime)
        ctx.baseline.verify_runtime(runtime, ctx.table)
    return runtime


# --- Gates -----------------------------------------------------------------

def gate_p1(ctx):
    load_authorities(ctx)
    load_frozen_state(ctx)
    verify_history(ctx)
    verify_tokenizer_files(ctx)
    read_p0_report(ctx)
    ctx.passed["P1"] = p1_details(ctx)
    return p1_details(ctx, load_runtime(ctx))


def gate_p2(ctx):
    """Read the test input once and keep its rows in ascending row_id order."""
    expected = ctx.p0["output"]
    try:
        raw = (ctx.campaign / INPUT).read_bytes()
    except OSError as exc:
        raise Stop("p2_input_identity") from exc
    details = {
        "input_path": INPUT, "input_sha256": sha256(raw),
        "expected_sha256": expected["sha256"], "bytes": len(raw),
        "expected_bytes": expected["bytes"], "lf_records": raw.count(b"\n"),
        "parsed_records": TEST_ROWS, "unique_row_ids": TEST_ROWS,
        "exact_fields_passed": True, "row_id_contract_passed": True,
        "strict_utf8_passed": True, "final_lf_passed": True,
        "empty_string_counts": ctx.p0["empty_string_counts"], "gold_fields_present": False}
    require(details["input_sha256"] == expected["sha256"] and len(raw) == expected["bytes"],
            "p2_input_identity")
    require(raw.endswith(b"\n") and details["lf_records"] == TEST_ROWS, "p2_input_contract")
    with mapped("p2_input_contract", ValueError):
        rows = [strict_json(line) for line in raw.split(b"\n")[:-1]]
    for row in rows:
        require(type(row) is dict and list(row) == FIELDS
                and is_int(row["row_id"], 0, MAX_ROW_ID)
                and all(type(row[name]) is str for name in FIELDS[1:]), "p2_input_contract")
    empty = {name: sum(row[name] == "" for row in rows) for name in FIELDS[1:]}
    require(len({row["row_id"] for row in rows}) == TEST_ROWS
            and same(empty, ctx.p0["empty_string_counts"]), "p2_input_contract")
    ctx.rows = sorted(rows, key=lambda row: row["row_id"])
    ctx.passed["P2"] = details
    return details


def development_sample(ctx):
    with mapped("p3_reference_contract", ctx.r23.ProtocolError):
        return ctx.r23.load_dev_rows(ctx.state)[:SAMPLE_ROWS]


def expected_p3(ctx):
    """Details of a passed P3, from the frozen R21 references."""
    rows, comparisons = development_sample(ctx), []
    for model_id in MODELS:
        path = f"results/c1_schema_v2_dev/{model_id}/rendered_prompt_audit_20_schema_v2.jsonl"
        with mapped("p3_reference_contract", ctx.r23.ProtocolError):
            hashes = ctx.r23.load_frozen_prompt_audit_hashes(ctx.state, model_id, rows)
        for condition in CONDITIONS:
            for row in rows:
                digest = hashes[(condition, row["row_id"])]
                comparisons.append({
                    "model_id": model_id, "condition": condition, "row_id": row["row_id"],
                    "reference_path": path, "reference_sha256": ctx.authorities[path],
                    "expected_sha256": digest, "observed_sha256": digest, "equal": True})
    total = len(comparisons)
    return {"development_input_sha256": ctx.authorities[DEVELOPMENT_INPUT],
            "rows": SAMPLE_ROWS, "conditions": len(CONDITIONS), "models": len(MODELS),
            "comparisons_expected": total, "comparisons_completed": total,
            "matched": total, "comparisons": comparisons}


def expected_e3(ctx):
    """Details of a passed E3, from the committed PC2 reference."""
    code = "e3_reference_contract"
    reference = ctx.document(ENCODING_REFERENCE, code)
    rows = development_sample(ctx)
    require(reference.get("report_type") == "c1_nli_encoding_reference"
            and reference.get("repo_id") == ctx.baseline.REPO_ID
            and reference.get("revision") == ctx.baseline.REVISION
            and reference.get("producer_sha256") == FIXED_SHA256[BASELINE]
            and reference.get("development_input_sha256")
            == ctx.authorities[DEVELOPMENT_INPUT]
            and [item["row_id"] for item in reference["rows"]]
            == [row["row_id"] for row in rows]
            and all(is_hash(item["encoded_input_sha256"]) for item in reference["rows"]), code)
    comparisons = [{
        "row_id": item["row_id"], "reference_path": ENCODING_REFERENCE,
        "reference_sha256": ctx.authorities[ENCODING_REFERENCE],
        "expected_sha256": item["encoded_input_sha256"],
        "observed_sha256": item["encoded_input_sha256"], "equal": True}
        for item in reference["rows"]]
    return {"development_input_sha256": ctx.authorities[DEVELOPMENT_INPUT],
            "rows": SAMPLE_ROWS, "comparisons_expected": SAMPLE_ROWS,
            "comparisons_completed": SAMPLE_ROWS, "matched": SAMPLE_ROWS,
            "comparisons": comparisons}


def compare_sample(expected, observe, code):
    """Stop at the first difference, keeping the evaluated prefix."""
    done = []
    for item in expected["comparisons"]:
        observed = observe(item)
        done.append({**item, "observed_sha256": observed,
                     "equal": observed == item["expected_sha256"]})
        if not done[-1]["equal"]:
            raise Stop(code, details={
                **expected, "comparisons": done, "comparisons_completed": len(done),
                "matched": len(done) - 1})
    return {**expected, "comparisons": done}


def gate_p3(ctx):
    ctx.passed["P3"] = expected_p3(ctx)
    rows = {row["row_id"]: row for row in development_sample(ctx)}
    return compare_sample(
        ctx.passed["P3"],
        lambda item: llm_input(ctx, item["model_id"], item["condition"],
                               rows[item["row_id"]])[0], "p3_rendered_hash")


def gate_e3(ctx):
    ctx.passed["E3"] = expected_e3(ctx)
    rows = {row["row_id"]: row for row in development_sample(ctx)}
    with mapped("e3_reference_contract", ctx.baseline.BaselineStop):
        nli_tools(ctx)
        return compare_sample(
            ctx.passed["E3"], lambda item: nli_input(ctx, rows[item["row_id"]])[0],
            "e3_encoded_hash")


GATE_FUNCTIONS = {"P1": gate_p1, "P2": gate_p2, "P3": gate_p3, "E3": gate_e3}


# --- Payload validation ----------------------------------------------------

@dataclass
class Binding:
    """What a passed payload must cover."""
    identity_paths: set
    environment_fields: list
    runtime_fields: set
    configuration_roles: set
    models: list
    conditions: list
    sample_ids: list
    schema: dict


SOURCE_KEYS = ("path", "sha256", "json_pointer")
P1_KEYS = ("pc5_sha256", "environment_sha256", "p0_report_sha256", "identities",
           "environment_checks", "development_runtime_checks", "configuration_checks",
           "p0_report_contract_passed", "locked_sources_opened")
P2_FLAGS = {"exact_fields_passed": True, "row_id_contract_passed": True,
            "strict_utf8_passed": True, "final_lf_passed": True,
            "gold_fields_present": False}
P2_KEYS = ("input_path", "input_sha256", "expected_sha256", "bytes", "expected_bytes",
           "lf_records", "parsed_records", "unique_row_ids", "empty_string_counts",
           *P2_FLAGS)
E3_KEYS = ("development_input_sha256", "rows", "comparisons_expected",
           "comparisons_completed", "matched", "comparisons")
DETAIL_KEYS = {"P1": P1_KEYS, "P2": P2_KEYS, "P3": (*E3_KEYS, "conditions", "models"),
               "E3": E3_KEYS}


JSON_TYPES = {"object": dict, "array": list, "string": str, "integer": int,
              "boolean": bool, "null": type(None)}


def conforms(schema, rule, value):
    """The JSON Schema keywords used by payload schema v3, with exact types."""
    if "$ref" in rule:
        return conforms(schema, schema["$defs"][rule["$ref"].split("/")[-1]], value)
    if "oneOf" in rule:
        return sum(conforms(schema, item, value) for item in rule["oneOf"]) == 1
    if "type" in rule and type(value) is not JSON_TYPES[rule["type"]]:
        return False
    if "const" in rule and not same(value, rule["const"]):
        return False
    if "enum" in rule and value not in rule["enum"]:
        return False
    if type(value) is str:
        return (len(value) >= rule.get("minLength", 0)
                and ("pattern" not in rule or re.fullmatch(rule["pattern"], value) is not None))
    if type(value) is int:
        return rule.get("minimum", value) <= value <= rule.get("maximum", value)
    if type(value) is list:
        return all(conforms(schema, rule["items"], item) for item in value)
    if type(value) is dict:
        return (set(value) == set(rule["required"])
                and all(conforms(schema, rule["properties"][name], item)
                        for name, item in value.items()))
    return True


def valid_source(value):
    return (has_keys(value, SOURCE_KEYS) and valid_relative(value["path"])
            and is_hash(value["sha256"]) and type(value["json_pointer"]) is str)


def scalar_checks_pass(items, keys, required, exact):
    if type(items) is not list or not items:
        return False
    for item in items:
        if not (has_keys(item, keys) and type(item["expected"]) in (str, bool, int)
                and item["equal"] is True and same(item["expected"], item["observed"])
                and ("source" not in keys or valid_source(item["source"]))):
            return False
    names = [item["field"] for item in items]
    return set(names) == set(required) and (not exact or len(names) == len(set(names)))


def p1_stop(details, binding):
    identities = details["identities"]
    paths = [item.get("path") for item in identities if type(item) is dict]
    if not (all(is_hash(details[name]) for name in P1_KEYS[:3])
            and len(identities) == len(paths) == len(set(paths))
            and set(paths) == set(binding.identity_paths)
            and all(has_keys(item, ("path", "expected_sha256", "working_sha256",
                                    "head_blob_sha256", "tracked_clean"))
                    and is_hash(item["expected_sha256"]) and item["tracked_clean"] is True
                    and item["expected_sha256"] == item["working_sha256"]
                    == item["head_blob_sha256"] for item in identities)):
        return "p1_artifact_identity"
    if details["p0_report_contract_passed"] is not True \
            or not same(details["locked_sources_opened"], 0):
        return "p1_p0_report_contract"
    keys = ("field", "expected", "observed", "equal")
    if not (scalar_checks_pass(details["environment_checks"], keys,
                               binding.environment_fields, True)
            and scalar_checks_pass(details["development_runtime_checks"], (*keys, "source"),
                                   binding.runtime_fields, False)):
        return "p1_runtime_identity"
    checks = details["configuration_checks"]
    if not (checks and {item.get("role") for item in checks}
            == set(binding.configuration_roles)
            and all(has_keys(item, ("model_id", "role", "source", "expected_sha256",
                                    "observed_sha256", "equal"))
                    and type(item["model_id"]) is str and valid_source(item["source"])
                    and is_hash(item["expected_sha256"]) and item["equal"] is True
                    and item["expected_sha256"] == item["observed_sha256"]
                    for item in checks)):
        return "p1_configuration_identity"
    return None


def p2_stop(details, binding):
    if not (is_hash(details["input_sha256"]) and is_int(details["bytes"])
            and same(details["input_sha256"], details["expected_sha256"])
            and same(details["bytes"], details["expected_bytes"])):
        return "p2_input_identity"
    empty = details["empty_string_counts"]
    if not (details["input_path"] == INPUT
            and all(same(details[name], TEST_ROWS)
                    for name in ("lf_records", "parsed_records", "unique_row_ids"))
            and all(details[name] is value for name, value in P2_FLAGS.items())
            and has_keys(empty, FIELDS[1:])
            and all(is_int(count, 0, TEST_ROWS) for count in empty.values())):
        return "p2_input_contract"
    return None


def comparison_stop(details, order, constants, reference_code, hash_code):
    items = details["comparisons"]
    keys = {"reference_path", "reference_sha256", "expected_sha256", "observed_sha256",
            "equal", *order[0]}
    if not (is_hash(details["development_input_sha256"])
            and all(same(details[name], value) for name, value in constants.items())
            and type(items) is list and len(items) == len(order)
            and all(has_keys(item, keys)
                    and same({name: item[name] for name in place}, place)
                    and valid_relative(item["reference_path"])
                    and is_hash(item["reference_sha256"]) and is_hash(item["expected_sha256"])
                    and is_hash(item["observed_sha256"])
                    for item, place in zip(items, order))):
        return reference_code
    if not all(item["equal"] is True and item["expected_sha256"] == item["observed_sha256"]
               for item in items):
        return hash_code
    return None


def p3_stop(details, binding):
    order = [{"model_id": model, "condition": condition, "row_id": row_id}
             for model in binding.models for condition in binding.conditions
             for row_id in binding.sample_ids]
    total = len(order)
    return comparison_stop(details, order, {
        "rows": len(binding.sample_ids), "conditions": len(binding.conditions),
        "models": len(binding.models), "comparisons_expected": total,
        "comparisons_completed": total, "matched": total},
        "p3_reference_contract", "p3_rendered_hash")


def e3_stop(details, binding):
    order = [{"row_id": row_id} for row_id in binding.sample_ids]
    total = len(order)
    return comparison_stop(details, order, {
        "rows": total, "comparisons_expected": total, "comparisons_completed": total,
        "matched": total}, "e3_reference_contract", "e3_encoded_hash")


def payload_is_valid(payload, schema):
    """The envelope and its reason; for a failed payload also its null or typed details."""
    if not (has_keys(payload, ("report_version", "gate", "segment", "phase", "status",
                               "reason", "details"))
            and same(payload["report_version"], 1) and is_int(payload["segment"], 1, 9999)
            and type(payload["phase"]) is str and payload["phase"] in GATE_SCHEDULE
            and type(payload["gate"]) is str
            and payload["gate"] in GATE_SCHEDULE[payload["phase"]]
            and reason_is_valid(payload["status"], payload["reason"])):
        return False
    return (payload["status"] == "passed" or payload["details"] is None or conforms(
        schema, schema["$defs"][payload["gate"].lower()], payload["details"]))


def payload_stop(payload, binding):
    """None for a valid passed payload, otherwise its STOP code.

    A valid failed payload returns its own reason and never authorizes anything.
    """
    try:
        return _payload_stop(payload, binding)
    except (TypeError, ValueError, AttributeError):    # a value of the wrong JSON type
        return "gate_payload_identity"


def _payload_stop(payload, binding):
    envelope = "gate_payload_identity"
    if not payload_is_valid(payload, binding.schema):
        return envelope
    if payload["status"] == "failed":
        return payload["reason"]
    gate, details = payload["gate"], payload["details"]
    if not has_keys(details, DETAIL_KEYS[gate]):
        return envelope
    if gate == "P1" and not all(type(details[name]) is list for name in (
            "identities", "environment_checks", "development_runtime_checks",
            "configuration_checks")):
        return envelope
    return {"P1": p1_stop, "P2": p2_stop, "P3": p3_stop, "E3": e3_stop}[gate](
        details, binding)


def reason_is_valid(status, reason):
    """Passed: null. Failed: exactly one of the 38 frozen names."""
    if status == "passed":
        return reason is None
    return status == "failed" and type(reason) is str and reason in GATE_REASONS


def valid_model_id(value):
    return (type(value) is str and re.fullmatch(r"[a-z0-9][a-z0-9_.]*", value) is not None
            and ".." not in value and valid_relative(value))


def post_load_stop(report):
    if type(report) is not dict or not valid_model_id(report.get("model_id")):
        return "path_contract"
    if not (has_keys(report, ("report_version", "segment", "phase", "model_id",
                              "runner_sha256", "pc5_sha256", "source", "expected_sha256",
                              "observed_sha256", "equal"))
            and same(report["report_version"], 1) and is_int(report["segment"], 1, 9999)
            and report["phase"] in ("P4", "P5") and is_hash(report["runner_sha256"])
            and is_hash(report["pc5_sha256"]) and valid_source(report["source"])
            and is_hash(report["expected_sha256"]) and report["equal"] is True
            and report["expected_sha256"] == report["observed_sha256"]):
        return "model_configuration"
    return None


def campaign_binding(ctx, gate):
    """Development rows are read only for the two gates that compare them."""
    return Binding(
        schema=ctx.schema,
        identity_paths=set(ctx.authorities),
        environment_fields=[item["field"]
                            for item in ctx.table["active_environment"]["bindings"]],
        runtime_fields={item["field"] for item in ctx.table["active_runtime"]},
        configuration_roles={"post_load_source"}, models=MODELS, conditions=CONDITIONS,
        sample_ids=[row["row_id"] for row in development_sample(ctx)]
        if gate in ("P3", "E3") else [])


# --- Segment history (amendment section 6.1) -------------------------------

def segment_name(number):
    return f"segment_{number:04d}"


def payload_path(ctx, number, name):
    return ctx.campaign / PAYLOADS / segment_name(number) / (name + ".json")


@dataclass
class Segment:
    number: int
    inventory: list
    metadata: dict
    gates: dict
    close: dict
    records: bytes

    @property
    def name(self):
        return segment_name(self.number)

    @property
    def phase(self):
        return self.metadata["phase"] if self.metadata else None

    @property
    def gates_passed(self):
        return self.gates is not None and self.gates["status"] == "passed"

    @property
    def status(self):
        return self.close["status"] if self.close else "abrupt"

    @property
    def inert(self):
        return not self.records and not (self.metadata and self.gates_passed)

    def listing(self):
        return {"segment": self.name, "files": self.inventory}


def read_document(raw, valid):
    """None for an interrupted write; STOP for a complete document that is wrong."""
    if raw is None or not raw.endswith(b"\n"):
        return None
    try:
        json.loads(raw.decode("utf-8", "strict"), parse_int=str)    # syntax only
    except ValueError:
        return None
    with mapped("segment_history", ValueError):    # complete, but not acceptable
        value = strict_json(raw)
    require(valid(value) and raw == pretty(value), "segment_history")
    return value


def file_entry(name, raw):
    return {"path": name, "bytes": len(raw), "sha256": sha256(raw)}


def valid_gate_report(value, number, phase):
    if not (has_keys(value, ("wire_version", "segment", "phase", "status", "checks"))
            and same(value["wire_version"], 1) and same(value["segment"], number)
            and value["phase"] == phase and type(value["checks"]) is list):
        return False
    schedule, checks = GATE_SCHEDULE[phase], value["checks"]
    for item in checks:
        if not (has_keys(item, ("gate", "status", "report_sha256", "reason"))
                and reason_is_valid(item["status"], item["reason"])
                and (is_hash(item["report_sha256"])
                     or item["status"] == "failed" and item["report_sha256"] is None)):
            return False
    statuses = [item["status"] for item in checks]
    if [item["gate"] for item in checks] != schedule[:len(checks)]:
        return False
    if value["status"] == "passed":
        return statuses == ["passed"] * len(schedule)
    return (value["status"] == "stopped" and bool(statuses)
            and statuses == ["passed"] * (len(statuses) - 1) + ["failed"])


def valid_close(value, number, files, gates_passed):
    return (has_keys(value, ("wire_version", "segment", "status", "stop_code", "files"))
            and same(value["wire_version"], 2) and same(value["segment"], number)
            and same(value["files"], files)
            and (value["status"] == "completed" and value["stop_code"] is None
                 and gates_passed
                 or value["status"] == "stopped" and type(value["stop_code"]) is str
                 and value["stop_code"] in STOP_CODES))


def declaration_is_valid(previous, phase, kind, reason):
    """Spec section 2, applied to a launch and to every stored declaration."""
    if kind is None:
        return (reason is None and not any(item.phase == phase for item in previous)
                and (not previous or previous[-1].status == "completed"))
    if kind not in KINDS_OF_INTERRUPTION or type(reason) is not str or not reason.strip():
        return False
    if kind != "process":
        return reason.startswith(INSPECTED) and bool(reason[len(INSPECTED):].strip())
    for item in reversed(previous):
        if item.metadata and item.metadata["interruption_kind"] in ("system", "unknown") \
                and not item.gates_passed:
            return False
        if item.gates_passed:
            break
    return True


def read_segment(ctx, folder, number, previous):
    files = entries(folder)
    require(set(files) <= SEGMENT_FILES and all(path.is_file() for path in files.values()),
            "segment_history", folder.name)
    raw = {name: path.read_bytes() for name, path in files.items()}
    inventory = [file_entry(name, raw[name]) for name in sorted(raw)]

    def valid_metadata(value):
        identities = ctx.identities()
        return (has_keys(value, ("wire_version", "segment", "phase", "process_id",
                                 "started_at", "earlier_segments", "interruption_kind",
                                 "resume_reason", *identities))
                and same(value["wire_version"], 2) and same(value["segment"], number)
                and type(value["phase"]) is str and value["phase"] in GATE_SCHEDULE
                and type(value["process_id"]) is str and value["process_id"] != ""
                and type(value["started_at"]) is str
                and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value["started_at"])
                and all(value[name] == digest for name, digest in identities.items())
                and same(value["earlier_segments"], [item.listing() for item in previous])
                and declaration_is_valid(previous, value["phase"],
                                         value["interruption_kind"], value["resume_reason"]))

    metadata = read_document(raw.get(METADATA), valid_metadata)
    # The metadata is the first file written, so nothing else can exist without it.
    require(metadata is not None or set(raw) <= {METADATA}, "segment_history", folder.name)
    gates = close = None
    if metadata is not None:
        phase = metadata["phase"]
        require(phase == "P5" or not any(item.phase == "P5" for item in previous),
                "segment_history", folder.name)
        gates = read_document(raw.get(GATES),
                              lambda value: valid_gate_report(value, number, phase))
        passed = gates is not None and gates["status"] == "passed"
        others = [item for item in inventory if item["path"] != CLOSE]
        close = read_document(raw.get(CLOSE),
                              lambda value: valid_close(value, number, others, passed))
        require(passed or not raw.get(RECORDS), "segment_history", folder.name)
        require(close is None or {METADATA, RECORDS, ERRORS} <= set(raw),
                "segment_history", folder.name)
    return Segment(number, inventory, metadata, gates, close, raw.get(RECORDS, b""))


def scan_history(ctx):
    """Every earlier segment, checked without interpreting its records."""
    folder = ctx.campaign / "segments"
    segments = []
    if folder.exists():
        found = entries(folder)
        require(list(found) == [segment_name(n) for n in range(1, len(found) + 1)]
                and len(found) <= 9999 and all(path.is_dir() for path in found.values()),
                "segment_numbering")
        for number, path in enumerate(found.values(), 1):
            segments.append(read_segment(ctx, path, number, segments))
    return segments


def check_layout(ctx, segments, closing):
    """Only catalogued files may exist, so nothing surprising is met at closure."""
    top = entries(ctx.campaign)
    require(set(top) <= {"inputs", "materialization", "segments", "closure"}
            and all(path.is_dir() for path in top.values()), "path_contract")
    allowed = {"inputs": {Path(INPUT).name},
               "materialization": {Path(P0_REPORT).name, Path(P0_LOG).name,
                                   Path(PAYLOADS).name}}
    for name, expected in allowed.items():
        found = entries(ctx.campaign / name) if name in top else {}
        require(set(found) <= expected and all(
            path.is_file() for key, path in found.items() if key != Path(PAYLOADS).name),
            "path_contract")
    # P6 may have been interrupted before its manifest: an empty folder is harmless.
    if "closure" in top:
        require(not entries(top["closure"]), "segment_closure" if closing else "phase_barrier")
    folder = ctx.campaign / PAYLOADS
    if not folder.exists():
        return
    phases = {item.name: item.phase for item in segments}
    for name, path in entries(folder).items():
        require(phases.get(name) is not None and path.is_dir(), "segment_history", name)
        models = MODELS if phases[name] == "P4" else [NLI_MODEL]
        names = {gate + ".json" for gate in GATE_SCHEDULE[phases[name]]}
        names |= {f"model_{model}.json" for model in models}
        found = entries(path)
        require(set(found) <= names and all(item.is_file() for item in found.values()),
                "segment_history", name)


def phase_total(phase):
    return TEST_ROWS * (len(MODELS) * len(CONDITIONS) if phase == "P4" else 1)


def check_barrier(segments, phase):
    """Amendment section 6.7."""
    phases = {item.phase for item in segments}
    if phase == "P4":
        require("P5" not in phases, "phase_barrier")
        return
    earlier = [item for item in segments if item.phase == "P4"]
    require(bool(earlier) and earlier[-1].status == "completed"
            and sum(item.records.count(b"\n") for item in earlier) == phase_total("P4"),
            "phase_barrier")


# --- The segment being written ---------------------------------------------

class Writer:
    """Creates one segment and writes each of its files once or append-only."""

    def __init__(self, ctx, phase, previous, kind, reason):
        self.ctx, self.phase, self.number = ctx, phase, len(previous) + 1
        require(self.number <= 9999, "segment_numbering")
        self.folder = ctx.campaign / "segments" / segment_name(self.number)
        self.records = self.log = None
        code = "segment_initialization"
        require(not (ctx.campaign / PAYLOADS / self.folder.name).exists(),
                "segment_collision")
        try:
            self.folder.parent.mkdir(exist_ok=True)
            self.folder.mkdir()
        except FileExistsError as exc:
            raise Stop("segment_collision") from exc
        except OSError as exc:
            raise WriteStop(code) from exc
        write_new(self.folder / METADATA, pretty({
            "wire_version": 2, "segment": self.number, "phase": phase,
            "process_id": str(os.getpid()), "started_at": utc_now(), **ctx.identities(),
            "earlier_segments": [item.listing() for item in previous],
            "interruption_kind": kind, "resume_reason": reason}), code)
        try:
            self.records = open(self.folder / RECORDS, "xb", buffering=0)
            self.log = open(self.folder / ERRORS, "xb", buffering=0)
            payloads = ctx.campaign / PAYLOADS
            payloads.mkdir(exist_ok=True)
            (payloads / self.folder.name).mkdir()
        except OSError as exc:
            self.release()
            raise WriteStop(code) from exc

    def payload(self, name, value, code):
        data = pretty(value)
        write_new(payload_path(self.ctx, self.number, name), data, code)
        return sha256(data)

    def append(self, record):
        data = canonical(record) + b"\n"
        try:
            complete = self.records.write(data) == len(data)
            os.fsync(self.records.fileno())
        except OSError as exc:
            raise WriteStop("row_persistence") from exc
        if not complete:
            raise WriteStop("row_persistence")

    def log_exception(self):
        with contextlib.suppress(OSError, ValueError):
            self.log.write(traceback.format_exc().encode("utf-8", "backslashreplace"))
            os.fsync(self.log.fileno())

    def release(self):
        """Close the append-only files. Nothing is written to them afterwards."""
        self.ctx.output.restore()
        for handle in (self.records, self.log):
            if handle is not None:
                handle.close()

    def close(self, status, stop_code=None):
        try:
            self.release()
            files = [file_entry(name, path.read_bytes())
                     for name, path in entries(self.folder).items()]
        except OSError as exc:
            raise WriteStop("segment_closure") from exc
        write_new(self.folder / CLOSE, pretty({
            "wire_version": 2, "segment": self.number, "status": status,
            "stop_code": stop_code, "files": files}), "segment_closure")


def run_gates(ctx, writer):
    """Persist one payload per gate, then the single gate report."""
    checks, failure = [], None
    for gate in GATE_SCHEDULE[writer.phase]:
        details = reason = None
        try:
            details = GATE_FUNCTIONS[gate](ctx)
        except Stop as stop:
            require(stop.code in GATE_REASONS, "gate_payload_identity")
            failure, reason, details = stop, stop.code, stop.details
        payload = {"report_version": 1, "gate": gate, "segment": writer.number,
                   "phase": writer.phase, "status": "failed" if reason else "passed",
                   "reason": reason, "details": details}
        if failure is None:
            reason = payload_stop(payload, campaign_binding(ctx, gate))
            if reason is None and not same(details, ctx.passed[gate]):
                reason = "gate_payload_identity"
            if reason is not None:
                failure = Stop(reason, gate)
                payload.update(status="failed", reason=reason)
        if failure is not None and not payload_is_valid(payload, ctx.schema):
            payload["details"] = None    # not typed: never written as evidence
        check = {"gate": gate, "status": payload["status"], "report_sha256": None,
                 "reason": reason}
        try:
            check["report_sha256"] = writer.payload(gate, payload, "gate_payload_persistence")
        except WriteStop as stop:
            check.update(status="failed", reason=stop.code)
            failure = stop
        checks.append(check)
        ctx.output.say(f"{writer.phase} {gate}: {check['status']}")
        if failure is not None:
            break
    write_new(writer.folder / GATES, pretty({
        "wire_version": 1, "segment": writer.number, "phase": writer.phase,
        "status": "stopped" if failure else "passed", "checks": checks}),
        "gate_report_persistence")
    if failure is not None:
        raise failure


# --- Model inputs ----------------------------------------------------------

def llm_tools(ctx, model_id):
    if model_id not in ctx.tools:
        info = ctx.state.models[model_id]
        # Library errors here include a file missing from the local cache.
        with mapped("model_configuration", Exception, identifier=model_id):
            tokenizer, _, limit, turn = ctx.r23.load_tokenizer_and_config(ctx.state, info)
            eos = ctx.r23.effective_eos_ids(ctx.state, info)
        require(turn["in_effective_eos"] is True, "model_configuration", model_id)
        ctx.tools[model_id] = (info, tokenizer, limit, eos)
    return ctx.tools[model_id]


def llm_input(ctx, model_id, condition, row):
    """(rendered-prompt SHA-256, token IDs) with the frozen BOS and context checks."""
    info, tokenizer, limit, _ = llm_tools(ctx, model_id)
    r23 = ctx.r23
    with mapped("model_configuration", r23.ProtocolError,
                identifier=f"{model_id} {condition} {row['row_id']}"):
        rendered = r23.render_user_prompt(
            tokenizer, r23.substitute_prompt(ctx.templates[condition], row))
        ids = r23.tokenize_rendered(tokenizer, rendered)
        r23.verify_bos_guardrail(ctx.state, info, ids)
        r23.require(len(ids) + r23.MAX_NEW_TOKENS <= limit, "context window")
    return r23.sha256_text(rendered), ids


def nli_tools(ctx):
    if ctx.nli_tokenizer is None:
        import transformers
        ctx.nli_snapshot = ctx.baseline.locate_snapshot()
        ctx.nli_tokenizer, _ = ctx.baseline.load_tokenizer_and_config(
            transformers, ctx.nli_snapshot)
    return ctx.nli_tokenizer


def nli_input(ctx, row):
    encoded = ctx.baseline.encode_pair(nli_tools(ctx), row["premise"], row["hypothesis"])
    return ctx.baseline.encoded_input_sha256(encoded["input_ids"]), encoded


def sequence(ctx):
    """The global canonical order of all campaign keys."""
    keys = [("P4", model, condition, row) for model in MODELS for condition in CONDITIONS
            for row in ctx.rows]
    return keys + [("P5", NLI_MODEL, NLI_CONDITION, row) for row in ctx.rows]


def key_object(item):
    phase, model_id, condition, row = item
    return {"phase": phase, "model_id": model_id, "condition": condition,
            "row_id": row["row_id"]}


def key_text(item):
    return f"{item[1]} {item[2]} row {item[3]['row_id']}"


def wrap(number, item, payload):
    return {"wire_version": 2, "kind": "llm_record" if item[0] == "P4" else "nli_record",
            "segment": number, "key": key_object(item), "payload": payload}


# --- Records (amendment sections 5.1 and 6.3) ------------------------------

def llm_payload(ctx, item, prompt_sha256, token_count, generated):
    """Rebuild the complete payload from the input and the generated IDs."""
    _, model_id, condition, row = item
    info, tokenizer, _, eos = llm_tools(ctx, model_id)
    decoded = ctx.r23.decode_generated_tokens(tokenizer, generated, eos)
    return {
        "protocol_manifest_sha256": ctx.r23.MANIFEST_V4_SHA256,
        "runner_sha256": ctx.runner_sha256, "schema_version": 2, "model_id": model_id,
        "repo_id": info["repo_id"], "revision": info["revision"], "row_id": row["row_id"],
        "condition": condition, "source": row["source"],
        "rendered_prompt_sha256": prompt_sha256, "input_token_count": token_count,
        **{name: decoded[name] for name in DECODED_KEYS},
        "parse": ctx.r23.parse_output(condition, decoded["raw_generated_text"],
                                      ctx.state.truth_lookup)}


def nli_payload(ctx, item, input_sha256, token_count, prediction):
    evaluable = prediction is not None
    empty = dict.fromkeys(("logits", "probabilities", "predicted_label", "tie"))
    return {
        "runner_sha256": ctx.runner_sha256, "model_id": NLI_MODEL,
        "repo_id": ctx.baseline.REPO_ID, "revision": ctx.baseline.REVISION,
        "row_id": item[3]["row_id"], "condition": NLI_CONDITION,
        "encoded_input_sha256": input_sha256, "input_token_count": token_count,
        "status": "evaluable" if evaluable else "not_evaluable_overlength",
        **(prediction if evaluable else empty)}


def rebuilt_llm(ctx, item, saved):
    generated = saved["generated_token_ids_raw"]
    require(type(generated) is list and len(generated) <= ctx.r23.MAX_NEW_TOKENS
            and all(is_int(token) for token in generated), "log_format", key_text(item))
    prompt_sha256, ids = llm_input(ctx, item[1], item[2], item[3])
    # Altered IDs can make the tokenizer itself fail.
    with mapped("log_identity", Exception, identifier=key_text(item)):
        return llm_payload(ctx, item, prompt_sha256, len(ids), generated)


def rebuilt_nli(ctx, item, saved):
    with mapped("log_identity", ctx.baseline.BaselineStop, identifier=key_text(item)):
        input_sha256, encoded = nli_input(ctx, item[3])
    count, prediction = len(encoded["input_ids"]), None
    if count <= ctx.baseline.MAX_TOKENS:
        for name in ("logits", "probabilities"):
            require(type(saved[name]) is list and len(saved[name]) == 3
                    and all(type(value) is float for value in saved[name]),
                    "log_format", key_text(item))
        with mapped("log_format", ctx.baseline.BaselineStop, identifier=key_text(item)):
            prediction = ctx.baseline.build_prediction(
                ctx.np, saved["logits"], saved["probabilities"])
    return nli_payload(ctx, item, input_sha256, count, prediction)


def verify_record(ctx, line, number, item):
    """One stored line against the expected key and everything that can be recomputed."""
    name = key_text(item) if item else None
    with mapped("log_format", ValueError, identifier=name):
        record = strict_json(line)
    require(has_keys(record, ("wire_version", "kind", "segment", "key", "payload"))
            and canonical(record) == line, "log_format", name)
    require(item is not None and same(record["key"], key_object(item)), "log_sequence", name)
    llm = item[0] == "P4"
    saved = record["payload"]
    require(has_keys(saved, LLM_KEYS if llm else NLI_KEYS), "log_format", name)
    payload = (rebuilt_llm if llm else rebuilt_nli)(ctx, item, saved)
    require(same(record, wrap(number, item, payload)), "log_identity", name)
    return payload


def verify_producer(ctx, segment):
    """Every payload cited by a gate report, and the post-load report of each producer."""
    for check in segment.gates["checks"] if segment.gates else []:
        if check["report_sha256"] is None:
            continue
        code, name = "gate_payload_identity", f"{segment.name} {check['gate']}"
        try:
            raw = payload_path(ctx, segment.number, check["gate"]).read_bytes()
        except OSError as exc:
            raise Stop(code, name) from exc
        require(sha256(raw) == check["report_sha256"], code, name)
        with mapped(code, ValueError, identifier=name):
            payload = strict_json(raw)
        require(raw == pretty(payload), code, name)
        require(payload_is_valid(payload, ctx.schema), code, name)
        observed = payload_stop(payload, campaign_binding(ctx, check["gate"]))
        require(observed == check["reason"] and all(
            payload[field] == value for field, value in (
                ("gate", check["gate"]), ("segment", segment.number),
                ("phase", segment.phase), ("status", check["status"]))), code, name)
        if check["status"] == "passed":
            require(same(payload["details"], ctx.passed[check["gate"]]), code, name)


def post_load_report(ctx, number, model_id):
    check = next(item for item in ctx.passed["P1"]["configuration_checks"]
                 if item["model_id"] == model_id)
    return {"report_version": 1, "segment": number,
            "phase": "P5" if model_id == NLI_MODEL else "P4", "model_id": model_id,
            "runner_sha256": ctx.runner_sha256, "pc5_sha256": ctx.project.pc5_sha256,
            "source": check["source"], "expected_sha256": check["expected_sha256"],
            "observed_sha256": check["expected_sha256"], "equal": True}


def verify_post_load(ctx, segment, model_id):
    code, name = "model_configuration", f"{segment.name} {model_id}"
    try:
        raw = payload_path(ctx, segment.number, "model_" + model_id).read_bytes()
    except OSError as exc:
        raise Stop(code, name) from exc
    require(raw == pretty(post_load_report(ctx, segment.number, model_id)), code, name)


@dataclass
class Verified:
    payloads: list = field(default_factory=list)     # one per record, canonical order
    exposed: int = 0
    exposed_keys: set = field(default_factory=set)
    tails: int = 0


def verify_records(ctx, segments, keys, verified=None):
    """The records of all segments form exactly one prefix of the canonical sequence."""
    verified = verified or Verified()
    for segment in segments:
        verify_producer(ctx, segment)
        lines = segment.records.split(b"\n")
        tail = lines.pop()
        if tail:
            require(segment.status == "abrupt", "log_format", segment.name)
            verified.tails += 1
        producers = set()
        for line in lines:
            position = len(verified.payloads)
            item = keys[position] if position < len(keys) else None
            require(item is None or item[0] == segment.phase, "log_sequence", segment.name)
            verified.payloads.append(verify_record(ctx, line, segment.number, item))
            producers.add(item[1])
        for model_id in sorted(producers):
            verify_post_load(ctx, segment, model_id)
        position = len(verified.payloads)
        if (segment.status != "completed" and segment.gates_passed
                and position < len(keys) and keys[position][0] == segment.phase):
            verified.exposed += 1
            verified.exposed_keys.add(position)
        if segment.status == "completed":
            require(position == (phase_total("P4") if segment.phase == "P4" else len(keys)),
                    "log_sequence", segment.name)
    return verified


# --- Inference -------------------------------------------------------------

def plain_backend(metadata):
    """R1 type correction, both conversions, on a copy."""
    from transformers.utils.quantization_config import QuantizationMethod
    code = "model_configuration"
    require(type(metadata) is dict and type(metadata.get("model_runtime")) is dict
            and type(metadata.get("bitsandbytes_config")) is dict
            and "quant_method" in metadata["bitsandbytes_config"], code)
    quantization = metadata["bitsandbytes_config"]
    method = quantization["quant_method"]
    return {
        **metadata, "model_runtime": plain_runtime(metadata["model_runtime"]),
        "bitsandbytes_config": {
            **quantization, "quant_method":
            method.value if type(method) is QuantizationMethod else method}}


def verify_configuration(ctx, writer, model_id, observed):
    """Exact types, exact values, then the persistent post-load report."""
    report = post_load_report(ctx, writer.number, model_id)
    source = report["source"]
    expected = pointer(ctx.document(source["path"], "model_configuration"),
                       source["json_pointer"])
    with mapped("model_configuration", ctx.baseline.BaselineStop, identifier=model_id):
        ctx.baseline.require_plain_json(observed)
    require(same(observed, expected)
            and sha256(canonical(observed)) == report["expected_sha256"]
            and post_load_stop(report) is None, "model_configuration", model_id)
    writer.payload("model_" + model_id, report, "gate_payload_persistence")


def generate_ids(torch, model, generation_config, ids):
    """The generation call of R23, for one prompt."""
    input_ids = torch.tensor([ids], dtype=torch.long, device="cuda:0")
    with torch.inference_mode():
        output = model.generate(input_ids=input_ids,
                                attention_mask=torch.ones_like(input_ids),
                                generation_config=generation_config)
    require(output.ndim == 2 and output.shape[0] == 1, "model_configuration")
    return [int(token) for token in output[0, input_ids.shape[1]:].detach().cpu().tolist()]


def release_memory(ctx):
    gc.collect()
    ctx.torch.cuda.empty_cache()


def save_row(ctx, writer, item, payload):
    """Verify the exact bytes under the rules of a later resume, then append them."""
    record = wrap(writer.number, item, payload)
    verify_record(ctx, canonical(record), writer.number, item)
    writer.append(record)


def show_progress(ctx, item, done, total):
    if done == 1 or done % 25 == 0 or done == total:
        ctx.output.say(f"{key_text(item)} ({done}/{total})")


def infer_llm(ctx, writer, pending):
    for model_id in MODELS:
        items = [item for item in pending if item[1] == model_id]
        if not items:
            continue
        for condition in CONDITIONS:
            for row in ctx.rows:
                llm_input(ctx, model_id, condition, row)
        ctx.output.say(f"verifying weights and loading {model_id}")
        verify_local_files(ctx, model_id, True, "model_configuration")
        # A library failure while loading is not retried and has no fallback.
        with mapped("model_configuration", Exception, identifier=model_id):
            model, generation_config, metadata = ctx.r23.load_model(
                ctx.state, ctx.state.models[model_id])
        verify_configuration(ctx, writer, model_id, plain_backend(metadata))
        ctx.baseline.set_seed(ctx.np, ctx.torch)
        for done, item in enumerate(items, 1):
            prompt_sha256, ids = llm_input(ctx, model_id, item[2], item[3])
            generated = generate_ids(ctx.torch, model, generation_config, ids)
            save_row(ctx, writer, item, llm_payload(
                ctx, item, prompt_sha256, len(ids), generated))
            show_progress(ctx, item, done, len(items))
        del model
        release_memory(ctx)


def nli_stop(stop):
    code = "nli_nonfinite" if stop.code == "nonfinite_value" else "model_configuration"
    return Stop(code, stop.identifier)


def infer_nli(ctx, writer, pending):
    if not pending:
        return
    baseline, torch = ctx.baseline, ctx.torch
    ctx.output.say(f"loading {NLI_MODEL}")
    try:
        tokenizer = nli_tools(ctx)
        model, unexpected = baseline.load_model(torch, ctx.transformers, ctx.nli_snapshot)
        runtime = plain_runtime(ctx.r23.runtime_metadata(torch))
        observed = baseline.effective_configuration(torch, tokenizer, model, unexpected,
                                                    runtime)
        verify_configuration(ctx, writer, NLI_MODEL, observed)
        baseline.set_seed(ctx.np, torch)
        for done, item in enumerate(pending, 1):
            input_sha256, encoded = nli_input(ctx, item[3])
            count, prediction = len(encoded["input_ids"]), None
            if count <= baseline.MAX_TOKENS:
                prediction = baseline.predict(ctx.np, torch, model, encoded,
                                              item[3]["row_id"])
            save_row(ctx, writer, item, nli_payload(
                ctx, item, input_sha256, count, prediction))
            show_progress(ctx, item, done, len(pending))
    except baseline.BaselineStop as stop:
        raise nli_stop(stop) from stop


def run_segment(ctx, writer, previous):
    """Gates, full verification of the past, remaining rows, own verification."""
    phase = writer.phase
    run_gates(ctx, writer)
    if phase == "P5":
        ctx.passed["P3"] = expected_p3(ctx)
    keys = sequence(ctx)
    ctx.output.say("verifying earlier records")
    verified = verify_records(ctx, previous, keys)
    done = len(verified.payloads)
    end = phase_total("P4") if phase == "P4" else len(keys)
    require(phase == "P4" or done >= phase_total("P4"), "phase_barrier")
    pending = keys[done:end]
    ctx.output.say(f"{phase}: {len(pending)} rows to compute")
    (infer_llm if phase == "P4" else infer_nli)(ctx, writer, pending)
    current = read_segment(ctx, writer.folder, writer.number, previous)
    verify_records(ctx, [current], keys, verified)
    require(len(verified.payloads) == end, "log_sequence")


def run_phase(ctx, phase, kind, reason):
    """One P4 or P5 process. Every check before Writer creates nothing."""
    previous = scan_history(ctx)
    check_layout(ctx, previous, closing=False)
    check_barrier(previous, phase)
    require(declaration_is_valid(previous, phase, kind, reason), "resume_reason_required")
    writer = Writer(ctx, phase, previous, kind, reason)
    ctx.output.say(f"{phase} {writer.folder.name} started")
    ctx.output.redirect(writer.log.fileno())
    try:
        run_segment(ctx, writer, previous)
    except WriteStop:
        writer.log_exception()
        raise
    except Stop as stop:
        writer.log_exception()
        writer.close("stopped", stop.code)
        raise
    except BaseException:
        writer.log_exception()
        raise
    else:
        writer.close("completed")
    finally:
        writer.release()
    ctx.output.say(f"{phase} {writer.folder.name} COMPLETED")


# --- P6 closure ------------------------------------------------------------

def line_count(raw):
    return raw.count(b"\n") + bool(raw and not raw.endswith(b"\n"))


def campaign_inventory(ctx):
    found = []

    def visit(folder, prefix):
        for name, path in entries(folder).items():
            relative = prefix + name
            require(valid_relative(relative), "path_contract")
            if path.is_dir():
                visit(path, relative + "/")
            else:
                raw = path.read_bytes()
                found.append({"path": relative, "sha256": sha256(raw), "bytes": len(raw),
                              "lines": line_count(raw)})

    visit(ctx.campaign, "")
    return sorted(found, key=lambda item: item["path"])


def aggregates(segments, verified):
    payloads = verified.payloads
    cells = []
    for model_id in MODELS:
        for condition in CONDITIONS:
            chosen = [item for item in payloads
                      if item["model_id"] == model_id and item["condition"] == condition]
            reasons = Counter(item["finish_reason"] for item in chosen)
            cells.append({
                "model_id": model_id, "condition": condition, "rows": len(chosen),
                "valid_predictions": sum(item["parse"]["prediction_valid"]
                                         for item in chosen),
                "finish_reasons": {name: reasons[name]
                                   for name in ("eos", "max_new_tokens", "other")},
                "max_token_hits": sum(item["hit_max_new_tokens"] for item in chosen)})
    baseline = [item for item in payloads if item["model_id"] == NLI_MODEL]
    evaluable = [item for item in baseline if item["status"] == "evaluable"]
    status = Counter(item.status for item in segments)
    kinds = Counter(item.metadata["interruption_kind"] for item in segments if item.metadata)
    return {
        "llm_cells": cells,
        "baseline": {"rows": len(baseline), "evaluable": len(evaluable),
                     "not_evaluable_overlength": len(baseline) - len(evaluable),
                     "ties": sum(item["tie"] for item in evaluable)},
        "segments": {"total": len(segments), "completed": status["completed"],
                     "stopped": status["stopped"], "abrupt": status["abrupt"],
                     "inert": sum(item.inert for item in segments)},
        "interruption_kinds": {name: kinds[name] for name in KINDS_OF_INTERRUPTION},
        "exposed_segments": verified.exposed,
        "possibly_recomputed_keys": len(verified.exposed_keys),
        "incomplete_tails": verified.tails,
        "final_records_verified": len(payloads)}


def verify_packages(ctx):
    """P6 replays tokenizers only: no CUDA observation is needed."""
    expected = {item["field"]: item["expected"] for item in ctx.table["active_runtime"]}
    for name in ("transformers", "tokenizers"):
        require(importlib.metadata.version(name) == expected[name],
                "p1_runtime_identity", name)


def run_closure(ctx):
    segments = scan_history(ctx)
    check_layout(ctx, segments, closing=True)
    require(bool(segments) and segments[-1].phase == "P5"
            and segments[-1].status == "completed", "phase_barrier")
    check_barrier(segments, "P5")
    load_authorities(ctx)
    load_frozen_state(ctx)
    verify_history(ctx)
    verify_tokenizer_files(ctx)
    verify_packages(ctx)
    read_p0_report(ctx)
    ctx.passed["P1"] = p1_details(ctx)
    reason = p1_stop(ctx.passed["P1"], campaign_binding(ctx, "P1"))
    require(reason is None, reason)
    gate_p2(ctx)
    ctx.passed.update(P3=expected_p3(ctx), E3=expected_e3(ctx))
    keys = sequence(ctx)
    ctx.output.say("verifying all records")
    verified = verify_records(ctx, segments, keys)
    require(len(verified.payloads) == len(keys)
            == phase_total("P4") + phase_total("P5"), "log_sequence")
    # Wire v6 section 9: J17 section C references and every PC5 artifact except code.
    references = {J17: FIXED_SHA256[J17], **dict(j17_references(ctx.project.read(
        J17, FIXED_SHA256[J17], "p1_artifact_identity")))}
    references.update((path, item["sha256"]) for path, item in ctx.project.artifacts.items()
                      if item["kind"] != "code")
    identities = ctx.identities()
    del identities["environment_sha256"]    # it is the reference v2 entry below
    inventory = campaign_inventory(ctx)
    listed = {item["path"]: item["sha256"] for item in inventory}
    for segment in segments:
        for item in segment.inventory:
            require(listed.get(f"segments/{segment.name}/{item['path']}") == item["sha256"],
                    "segment_history", segment.name)
    require(listed.get(INPUT) == ctx.p0["output"]["sha256"]
            and listed.get(P0_REPORT) == ctx.p0_sha256, "segment_history")
    manifest = pretty({
        "wire_version": 2, "manifest_type": "c1_campaign_outputs", "inventory": inventory,
        "identities": {"test_input_sha256": ctx.p0["output"]["sha256"],
                       "p0_report_sha256": ctx.p0_sha256, **identities,
                       "references": [{"path": path, "sha256": digest}
                                      for path, digest in sorted(references.items())]},
        "aggregates": aggregates(segments, verified)})
    path = ctx.campaign / MANIFEST
    try:
        path.parent.mkdir(exist_ok=True)
    except OSError as exc:
        raise WriteStop("segment_closure") from exc
    write_new(path, manifest, "segment_closure")
    ctx.output.say(f"P6 COMPLETED: {len(keys)} records verified")
    ctx.output.say(f"{sha256(manifest)}  {MANIFEST}")


# --- PC4 rehearsal ---------------------------------------------------------

def run_check(ctx, folder):
    """Everything that P1, P3 and E3 need, without weights, test input or PC5."""
    folder = Path(folder)
    require(folder.is_absolute() and not folder.exists() and folder.parent.is_dir()
            and not within(folder, ctx.project.root), "path_contract")
    started = utc_now()
    load_authorities(ctx)
    identities = identity_checks(ctx)
    for item in identities:
        require(item["tracked_clean"] and item["expected_sha256"] == item["working_sha256"]
                == item["head_blob_sha256"], "p1_artifact_identity", item["path"])
    load_frozen_state(ctx)
    verify_history(ctx)
    configurations = configuration_checks(ctx)
    for item in configurations:
        require(item["equal"], "p1_configuration_identity", item["model_id"])
    runtime = load_runtime(ctx)
    checks = runtime_checks(ctx, runtime)
    ctx.output.say("hashing the local files of the four models")
    local_files, local_weights = ({
        model_id: local_model_files(ctx, model_id, weights) for model_id in MODELS}
        for weights in (False, True))
    rendered = gate_p3(ctx)
    encoded = gate_e3(ctx)
    report = pretty({
        "report_type": "c1_test_runner_check", "schema_version": 1, "status": "passed",
        "started_utc": started, "finished_utc": utc_now(),
        "project_head": ctx.project.head, "runner_sha256": ctx.runner_sha256,
        "parser_runner_sha256": FIXED_SHA256[R23],
        "baseline_module_sha256": FIXED_SHA256[BASELINE],
        "environment": ctx.environment, "runtime": runtime,
        "identities_verified": len(identities), "runtime_checks": len(checks),
        "configuration_checks": len(configurations),
        "rendering_comparisons_matched": rendered["matched"],
        "encoding_comparisons_matched": encoded["matched"],
        "llm_local_files": local_files, "llm_weights": local_weights,
        "weights_loaded": False, "test_input_read": False, "gold_accessed": False})
    try:
        folder.mkdir()
    except OSError as exc:
        raise WriteStop("path_contract") from exc
    name = Path(CHECK_REPORT).name
    write_new(folder / name, report, "gate_report_persistence")
    ctx.output.say(f"CHECK PASSED\n{sha256(report)}  {name}")


# --- Command line ----------------------------------------------------------

class SafeParser(argparse.ArgumentParser):
    """Usage errors never repeat what the operator typed. Subcommands inherit this."""

    def error(self, message):
        self.exit(2, f"{self.format_usage()}STOP: invalid command line\n")


def parse_arguments(argv):
    parser = SafeParser(prog=RUNNER, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("check", "P4", "P5", "P6"):
        command = commands.add_parser(name, allow_abbrev=False)
        command.add_argument("--project-root", required=True)
        if name == "check":
            command.add_argument("--output-dir", required=True)
            continue
        command.add_argument("--campaign-root", required=True)
        command.add_argument("--pc5", required=True)
        command.add_argument("--p0-report-sha256", required=True)
        if name == "P6":
            command.add_argument("--no-incident-since-last-segment", action="store_true")
            continue
        command.add_argument("--uninterrupted", action="count", default=0)
        for option in ("--resume", "--resume-reason", "--storage-inspection"):
            command.add_argument(option, action="append", default=[])
    return parser.parse_args(argv)


def declaration(arguments):
    """(interruption_kind, resume_reason) from the operator's explicit options."""
    code = "resume_reason_required"
    given = (arguments.resume, arguments.resume_reason, arguments.storage_inspection)
    require("problem" not in arguments.storage_inspection, "segment_history")
    require(arguments.uninterrupted <= 1 and all(len(values) <= 1 for values in given), code)
    kind, reason, inspection = (values[0] if values else None for values in given)
    if arguments.uninterrupted:
        require(kind is reason is inspection is None, code)
        return None, None
    require(kind in KINDS_OF_INTERRUPTION and reason is not None and reason.strip() != "",
            code)
    if kind == "process":
        require(inspection is None, code)
        return kind, reason
    require(inspection == "clean", code)
    return kind, INSPECTED + reason


def execute(arguments, output):
    require(sys.flags.isolated == 1, "isolated_python_required")
    for name in [name for name in os.environ if name.upper().startswith("GIT_")]:
        del os.environ[name]
    command = arguments.command
    declared = declaration(arguments) if command in GATE_SCHEDULE else None
    if command == "P6":
        require(arguments.no_incident_since_last_segment, "resume_reason_required")
    own_path = Path(__file__).resolve()
    if command == "check":
        with discarded_streams(output):
            ctx = open_project(arguments.project_root, own_path, output)
            run_check(ctx, arguments.output_dir)
        return
    ctx = open_project(arguments.project_root, own_path, output, arguments.pc5)
    ctx.p0_confirmed = arguments.p0_report_sha256
    open_campaign(ctx, arguments.campaign_root)
    with single_process(ctx):
        if command == "P6":
            with discarded_streams(output):
                run_closure(ctx)
        else:
            run_phase(ctx, command, *declared)


def main(argv=None, output=None):
    arguments = parse_arguments(argv)
    output = output or Output()
    warnings.simplefilter("default")
    try:
        execute(arguments, output)
        return 0
    except Stop as stop:
        output.say(f"{arguments.command} STOP: {stop_text(stop)}")
        return 2
    except KeyboardInterrupt:
        output.say(f"{arguments.command} INTERRUPTED")
        return 130
    except Exception as exc:
        output.say(f"{arguments.command} ERROR: unexpected [{type(exc).__name__}]")
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
