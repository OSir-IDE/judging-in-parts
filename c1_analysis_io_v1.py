"""C1 analysis I/O module v1: integrity, provenance, parser adapter and output.

Implements protocol/c1_analysis_completion_spec_v1.md with analysis specification v4,
architecture v7 and execution amendment v1. It is loaded only by c1_analysis_v1.py
(or by the synthetic tests), from verified bytes and with the verified numerical
module already present as the global name `numeric`. Importing it has no side effect.

Nothing is repaired: every inconsistency is a Stop with a fixed code. No message
contains a path, a text, a label or a row number.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import traceback
import types
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

numeric = globals()["numeric"]    # supplied by the loader

ENTRY = "c1_analysis_v1.py"
R23 = "c1_j13_runner_v4.py"
RUNNER = "c1_test_runner_v1.py"
PC5 = "protocol/c1_pre_campaign_manifest_v1.json"
J17 = "protocol/j17_test_execution_spec_v12.txt"
AMENDMENT = "protocol/c1_execution_amendment_v1.md"
ENVIRONMENT = "protocol/c1_execution_environment_reference_v2.json"
TRUTH_TABLE = "protocol/d_rule_truth_table_v1.csv"
MATRIX = "protocol/j10_bootstrap_component_indices_v1.npy"
COMMITTED_MANIFEST = "audit/c1_test_output_manifest_v1.json"

FIXED_SHA256 = {
    R23: "028cebdcef5378de0de7447d89346f832b58e524004dad87a1e0fbc12416133d",
    J17: "9117c5e8c448c551918057b422ca6293e20baa5e3b88f031bfa93d1b63682234",
    AMENDMENT: "a9eba56dde8f95e2f4bc7fa8dbe9b819c01162616d51c48242b7d2487494a0be",
    TRUTH_TABLE: "c98d69d7a542e9c77c5a5dcc34193ef1c612837d21a86723e7569694d8a72000",
    MATRIX: "ed81d1d4b2a55055ac7d44c978a241deb9f1f38cbc846fba745c31b293bd6918",
}
SOURCE_SHA256 = {
    "dataset": "7f66bb0a9036b74ef01cd17919ccfec732077aa77d28f2056dca8d026a9c63c4",
    "split": "06eaf1493e42f2fa9ff5dd36959ef30842cd3426ccd82e21b633edd9289cbfb2",
}
PROMPT_MANIFEST_SHA256 = "cb1ab9cd3523ccd5ba532d65a3740d85f9e1213ac902f26247a175af361becd8"
MODELS = {    # J11 order: (repository, revision)
    "qwen2.5_7b_instruct": (
        "Qwen/Qwen2.5-7B-Instruct", "a09a35458c702b33eeacc393d103063234e8bc28"),
    "llama3.1_8b_instruct": (
        "meta-llama/Llama-3.1-8B-Instruct", "0e9e39f249a16976918f6564b8830bc894c89659"),
    "gemma2_9b_it": (
        "google/gemma-2-9b-it", "11c9b309abf73637e4b6f9a3fa1e92e615547819"),
    "mistral_7b_instruct_v0.3": (
        "mistralai/Mistral-7B-Instruct-v0.3", "c170c708c41dac9275d15a8fff4eca08d52bab71"),
}
NLI_MODEL, NLI_CONDITION = "nli_baseline", "NLI-baseline"
NLI_IDENTITY = ("MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli",
                "b3546ea6b0346eb6f8d5d68b13c7dc6d0376b3d7")

TEST_ROWS = 861
DATASET_ROWS = 1143
SPLIT_COUNTS = {"dev": (282, 38), "test": (861, 114)}    # rows, groups
MATRIX_SHAPE = (50000, 114)
MAX_NEW_TOKENS = 256
MAX_NLI_TOKENS = 512
TOLERANCE = 1e-5

INPUT = "inputs/refnli_test_inputs.jsonl"
P0_REPORT = "materialization/p0_materialization_report.json"
PAYLOADS = "materialization/runner_gate_reports"
MANIFEST = "closure/output_manifest.json"
TOP_FOLDERS = {"inputs", "materialization", "segments", "closure"}
METADATA, GATES, RECORDS, ERRORS, CLOSE = (
    "segment_metadata.json", "gate_report.json", "records.jsonl", "errors.log",
    "segment_close.json")
GATE_SCHEDULE = {"P4": ["P1", "P2", "P3"], "P5": ["P1", "P2", "E3"]}
INTERRUPTIONS = ("process", "system", "unknown")
INSPECTED = "storage inspection: clean; "
FINISH_REASONS = ("eos", "max_new_tokens", "other")

OUTPUT_FOLDER = "analysis"
ERROR_LOG = "errors.log"
PROVISIONAL = ".tmp"
AGGREGATE = "c1_aggregate_results_v1.json"
OPERATIONAL_METADATA = "c1_analysis_operational_metadata_v1.json"

FIELDS = ["row_id", "hypothesis", "premise", "source"]
SPLIT_HEADER = ["row_id", "group_id", "split", "label", "source", "exact_record_hash"]
SEGMENT_IDENTITIES = ("runner_sha256", "parser_runner_sha256", "j17_sha256",
                      "amendment_sha256", "pc5_sha256", "environment_sha256")
METADATA_KEYS = {"wire_version", "segment", "phase", "process_id", "started_at",
                 "earlier_segments", "interruption_kind", "resume_reason",
                 *SEGMENT_IDENTITIES}
LLM_KEYS = {
    "protocol_manifest_sha256", "runner_sha256", "schema_version", "model_id", "repo_id",
    "revision", "row_id", "condition", "source", "rendered_prompt_sha256",
    "input_token_count", "generated_token_ids_raw", "generated_token_count",
    "terminal_eos", "terminal_eos_token_id", "finish_reason", "hit_max_new_tokens",
    "raw_generated_text", "parse"}
NLI_KEYS = {"runner_sha256", "model_id", "repo_id", "revision", "row_id", "condition",
            "encoded_input_sha256", "input_token_count", "status", "logits",
            "probabilities", "predicted_label", "tie"}
HEX = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
ROW_ID = re.compile(r"0|[1-9][0-9]{0,3}", re.ASCII)


class Stop(Exception):
    """Controlled STOP. It carries only a fixed code."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def require(condition, code):
    if not condition:
        raise Stop(code)


# --- Bytes and JSON --------------------------------------------------------

def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def is_hash(value):
    return type(value) is str and HEX.fullmatch(value) is not None


def is_int(value, low=0):
    return type(value) is int and value >= low


def has_keys(value, keys):
    return type(value) is dict and set(value) == set(keys)


def canonical(value):
    """Compact JSON. Equal bytes mean equal keys, values and JSON types."""
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("ascii")


def same(left, right):
    return canonical(left) == canonical(right)


def pretty(value):
    return (json.dumps(value, ensure_ascii=True, sort_keys=True, indent=2,
                       allow_nan=False) + "\n").encode("ascii")


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate key")
    return result


def _finite(text):
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("non-finite number")
    return value


def _refuse(text):
    raise ValueError("non-finite constant")


def strict_json(raw, code):
    """UTF-8 without BOM, no duplicate key, no non-finite number."""
    try:
        return json.loads(raw.decode("utf-8", "strict"), object_pairs_hook=_unique,
                          parse_float=_finite, parse_constant=_refuse)
    except (ValueError, RecursionError) as exc:
        raise Stop(code) from exc


def document(raw, code):
    """A complete file in the exact form in which the runner writes it."""
    value = strict_json(raw, code)
    require(pretty(value) == raw, code)
    return value


def line_count(raw):
    return raw.count(b"\n") + bool(raw and not raw.endswith(b"\n"))


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --- Locations and repository ----------------------------------------------

def _real(path):
    return os.path.normcase(os.path.realpath(path))


def within(child, parent):
    try:
        return os.path.commonpath([_real(child), _real(parent)]) == _real(parent)
    except ValueError:
        return False


def check_locations(root, campaign, dataset, split):
    """No source is opened here."""
    campaign, sources = Path(campaign), {"dataset": Path(dataset), "split": Path(split)}
    require(campaign.is_absolute() and campaign.is_dir()
            and not within(campaign, root) and not within(root, campaign), "path_contract")
    for path in sources.values():
        require(path.is_absolute() and path.is_file() and not within(path, root)
                and not within(path, campaign), "path_contract")
    require(_real(sources["dataset"]) != _real(sources["split"]), "path_contract")
    campaign = Path(os.path.realpath(campaign))
    check_links(campaign)
    return campaign, sources


def check_links(folder):
    """Before any campaign file is opened: no name may lead to a file outside it."""
    try:
        for entry in folder.iterdir():
            status = entry.lstat()
            require(not entry.is_symlink() and not entry.is_junction(), "path_contract")
            if entry.is_dir():
                check_links(entry)
            else:
                require(entry.is_file() and status.st_nlink == 1, "path_contract")
    except OSError as exc:
        raise Stop("path_contract") from exc


class Repository:
    """Read-only access to the study repository at the P7 commit."""

    def __init__(self, root, commit):
        self.root, self.commit = Path(root), commit
        require(COMMIT.fullmatch(commit), "p7_commit")
        executable = shutil.which("git")
        require(executable is not None and not within(executable, root), "p7_commit")
        self.executable = str(Path(executable).resolve())
        top = self.git("rev-parse", "--show-toplevel").decode("utf-8", "strict").strip()
        require(_real(top) == _real(root), "p7_commit")
        require(self.git("cat-file", "-t", commit).strip() == b"commit", "p7_commit")
        self.git("merge-base", "--is-ancestor", commit, "HEAD")

    def git(self, *arguments, code="p7_commit"):
        environment = {key: value for key, value in os.environ.items()
                       if not key.upper().startswith("GIT_")}
        try:
            return subprocess.run(
                [self.executable, "--no-optional-locks", "--no-replace-objects",
                 "-C", str(self.root), *arguments],
                check=True, capture_output=True, env=environment,
                stdin=subprocess.DEVNULL).stdout
        except (OSError, subprocess.CalledProcessError) as exc:
            raise Stop(code) from exc

    def blob(self, path, code):
        return self.git("cat-file", "blob", f"{self.commit}:{path}", code=code)

    def read(self, path, code, expected=None):
        """Working bytes equal to those of the P7 commit and to the expected hash."""
        try:
            raw = (self.root / path).read_bytes()
        except OSError as exc:
            raise Stop(code) from exc
        require(expected is None or sha256(raw) == expected, code)
        require(self.blob(path, code) == raw, code)
        return raw


def check_programs(repository, loaded):
    """The bytes in use are the ones committed before gold is opened."""
    for path, raw in loaded.items():
        require(repository.blob(path, "program_identity") == raw, "program_identity")


def load_parser(repository):
    """Frozen parser and D-rule table. Loading runs no function of the runner."""
    raw = repository.read(R23, "program_identity", FIXED_SHA256[R23])
    repository.read(TRUTH_TABLE, "program_identity", FIXED_SHA256[TRUTH_TABLE])
    name = Path(R23).stem
    module = types.ModuleType(name)
    module.__file__ = str(repository.root / R23)
    sys.modules[name] = module
    exec(compile(raw, module.__file__, "exec", dont_inherit=True), module.__dict__)
    lookup = module.load_truth_table(repository.root / TRUTH_TABLE)[1]
    return lambda condition, text: module.parse_output(condition, text, lookup)


# --- Output manifest and environment ---------------------------------------

def read_manifest(repository, campaign):
    try:
        raw = (campaign / MANIFEST).read_bytes()
    except OSError as exc:
        raise Stop("manifest_identity") from exc
    require(repository.blob(COMMITTED_MANIFEST, "manifest_identity") == raw,
            "manifest_identity")
    code = "manifest_contract"
    manifest = document(raw, code)
    require(has_keys(manifest, ("wire_version", "manifest_type", "inventory", "identities",
                                "aggregates"))
            and same(manifest["wire_version"], 2)
            and manifest["manifest_type"] == "c1_campaign_outputs", code)
    identities = manifest["identities"]
    hashes = ("test_input_sha256", "p0_report_sha256", *SEGMENT_IDENTITIES[:-1])
    require(has_keys(identities, (*hashes, "references"))
            and all(is_hash(identities[name]) for name in hashes), code)
    for name, path in (("parser_runner_sha256", R23), ("j17_sha256", J17),
                       ("amendment_sha256", AMENDMENT)):
        require(identities[name] == FIXED_SHA256[path], code)
    for name, path in (("runner_sha256", RUNNER), ("pc5_sha256", PC5)):
        require(identities[name] == sha256(repository.blob(path, code)), code)
    for items, keys in ((manifest["inventory"], {"path", "sha256", "bytes", "lines"}),
                        (identities["references"], {"path", "sha256"})):
        require(type(items) is list and all(
            has_keys(item, keys) and type(item["path"]) is str and is_hash(item["sha256"])
            for item in items), code)
        paths = [item["path"] for item in items]
        require(paths == sorted(set(paths)), code)
    return manifest, sha256(raw)


def observe_environment():
    return {
        "python_implementation": platform.python_implementation(),
        "python_version": sys.version,
        "numpy_version": np.__version__,
        "os_name": os.name,
        "platform_system": platform.system(),
        "platform_release": platform.release(),
        "platform_version": platform.version(),
        "platform_machine": platform.machine(),
        "pointer_bits": struct.calcsize("P") * 8,
    }


def check_environment(repository, manifest):
    """The expected hash comes only from the manifest committed at P7."""
    code = "environment_identity"
    expected = [item["sha256"] for item in manifest["identities"]["references"]
                if item["path"] == ENVIRONMENT]
    require(len(expected) == 1, code)
    reference = strict_json(repository.read(ENVIRONMENT, code, expected[0]), code)
    observed = observe_environment()
    require(type(reference) is dict and same(reference.get("runtime"), observed), code)
    return {"reference_sha256": expected[0], "runtime": observed}


def windows_full_build():
    """Build with update revision, recorded for information only."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as key:
            build = winreg.QueryValueEx(key, "CurrentBuildNumber")[0]
            return f"{build}.{winreg.QueryValueEx(key, 'UBR')[0]}"
    except (ImportError, OSError):
        return None


# --- Campaign files --------------------------------------------------------

def read_campaign(campaign, manifest):
    """Read every file once. Later steps use only these verified bytes."""
    files, folders = {}, set()

    def visit(folder, prefix):
        for entry in sorted(folder.iterdir(), key=lambda item: item.name):
            require(not entry.is_symlink() and not entry.is_junction(), "path_contract")
            name = prefix + entry.name
            if entry.is_dir():
                folders.add(name)
                visit(entry, name + "/")
            else:
                require(entry.is_file() and entry.stat().st_nlink == 1, "path_contract")
                files[name] = entry.read_bytes()

    top = {entry.name for entry in campaign.iterdir()}
    require(OUTPUT_FOLDER not in {name.casefold() for name in top}, "analysis_exists")
    require(top == TOP_FOLDERS, "inventory_mismatch")
    try:
        visit(campaign, "")
    except OSError as exc:
        raise Stop("inventory_mismatch") from exc
    # The manifest itself was compared with the P7 commit.
    require(sha256(files.pop(MANIFEST, b"")) == sha256(pretty(manifest)),
            "manifest_identity")
    actual = [{"path": path, "sha256": sha256(raw), "bytes": len(raw),
               "lines": line_count(raw)} for path, raw in sorted(files.items())]
    require(same(actual, manifest["inventory"]), "inventory_mismatch")
    return files, folders


def read_input(files, manifest):
    """The label-free P0 rows. Records end only at LF."""
    code, identities = "input_contract", manifest["identities"]
    raw = files.get(INPUT, b"")
    require(sha256(raw) == identities["test_input_sha256"]
            and sha256(files.get(P0_REPORT, b"")) == identities["p0_report_sha256"], code)
    lines = raw.split(b"\n")
    require(lines.pop() == b"" and len(lines) == TEST_ROWS, code)
    rows = [strict_json(line, code) for line in lines]
    for row in rows:
        require(type(row) is dict and list(row) == FIELDS and is_int(row["row_id"])
                and row["row_id"] < DATASET_ROWS
                and all(type(row[name]) is str for name in FIELDS[1:]), code)
    row_ids = [row["row_id"] for row in rows]
    require(row_ids == sorted(set(row_ids)), code)
    return rows


# --- Segments (amendment sections 5 and 6) ---------------------------------

@dataclass
class Segment:
    number: int
    listing: dict                  # as in earlier_segments
    metadata: dict | None
    gates_passed: bool
    status: str                    # completed, stopped or abrupt
    lines: list                    # complete record lines, without LF
    tail: bytes
    producers: set = field(default_factory=set)

    @property
    def phase(self):
        return self.metadata["phase"] if self.metadata else None


def interrupted(raw):
    """Absent, or not complete JSON followed by the final LF: an interrupted write."""
    if raw is None or not raw.endswith(b"\n"):
        return True
    try:
        json.loads(raw.decode("utf-8", "strict"), parse_int=str)
    except ValueError:
        return True
    return False


def declaration_is_valid(previous, phase, kind, reason):
    """Amendment section 5: same rule as the runner, for every stored declaration."""
    if kind is None:
        return (reason is None and not any(item.phase == phase for item in previous)
                and (not previous or previous[-1].status == "completed"))
    if kind not in INTERRUPTIONS or type(reason) is not str or not reason.strip():
        return False
    if kind != "process":
        return reason.startswith(INSPECTED) and reason[len(INSPECTED):].strip() != ""
    for item in reversed(previous):    # a serious incident stays declared until gates pass
        if item.gates_passed:
            break
        if item.metadata and item.metadata["interruption_kind"] in ("system", "unknown"):
            return False
    return True


def check_metadata(value, number, previous, identities):
    code = "segment_history"
    require(has_keys(value, METADATA_KEYS) and same(value["wire_version"], 2)
            and same(value["segment"], number) and value["phase"] in ("P4", "P5")
            and all(type(value[name]) is str for name in ("process_id", "started_at"))
            and same(value["earlier_segments"], [item.listing for item in previous])
            and declaration_is_valid(previous, value["phase"], value["interruption_kind"],
                                     value["resume_reason"]), code)
    require(all(value[name] == identities[name] for name in SEGMENT_IDENTITIES),
            "producer_evidence")


def check_gates(value, number, phase, files):
    """Shape of the gate report and identity of each payload that it cites."""
    code, schedule = "producer_evidence", GATE_SCHEDULE[phase]
    require(has_keys(value, ("wire_version", "segment", "phase", "status", "checks"))
            and same(value["wire_version"], 1) and same(value["segment"], number)
            and value["phase"] == phase and type(value["checks"]) is list
            and all(has_keys(item, ("gate", "status", "report_sha256", "reason"))
                    for item in value["checks"]), code)
    checks = value["checks"]
    statuses = [item["status"] for item in checks]
    require([item["gate"] for item in checks] == schedule[:len(checks)], code)
    passed = value["status"] == "passed"
    require(statuses == ["passed"] * len(schedule) if passed else
            value["status"] == "stopped" and bool(statuses)
            and statuses == ["passed"] * (len(statuses) - 1) + ["failed"], code)
    for item in checks:
        require(item["reason"] is None if item["status"] == "passed" else
                type(item["reason"]) is str and item["reason"] != "", code)
        if item["status"] == "failed" and item["report_sha256"] is None:
            continue
        payload = files.get(f"{PAYLOADS}/segment_{number:04d}/{item['gate']}.json", b"")
        require(sha256(payload) == item["report_sha256"], code)
        report = document(payload, code)
        require(type(report) is dict and same(
            {name: report.get(name) for name in
             ("gate", "segment", "phase", "status", "reason")},
            {"gate": item["gate"], "segment": number, "phase": phase,
             "status": item["status"], "reason": item["reason"]}), code)
    return passed


def read_segments(files, folders, manifest, environment_sha256):
    code = "segment_history"
    identities = {**manifest["identities"], "environment_sha256": environment_sha256}
    names = sorted(path[len("segments/"):] for path in folders if path.startswith("segments/"))
    require(names == [f"segment_{n:04d}" for n in range(1, len(names) + 1)]
            and not any(path.startswith("segments/") and path.count("/") != 2
                        for path in files), code)
    segments = []
    for number, name in enumerate(names, 1):
        prefix = f"segments/{name}/"
        raw = {path[len(prefix):]: data for path, data in files.items()
               if path.startswith(prefix)}
        require(set(raw) <= {METADATA, GATES, RECORDS, ERRORS, CLOSE}, code)
        listing = {"segment": name, "files": [
            {"path": path, "bytes": len(data), "sha256": sha256(data)}
            for path, data in sorted(raw.items())]}
        metadata, passed, status = None, False, "abrupt"
        if interrupted(raw.get(METADATA)):
            require(set(raw) <= {METADATA}, code)    # it is always written first
        else:
            metadata = document(raw[METADATA], code)
            check_metadata(metadata, number, segments, identities)
            require(metadata["phase"] == "P5"
                    or not any(item.phase == "P5" for item in segments), code)
            if not interrupted(raw.get(GATES)):
                passed = check_gates(document(raw[GATES], code), number,
                                     metadata["phase"], files)
            if not interrupted(raw.get(CLOSE)):
                close = document(raw[CLOSE], code)
                others = [item for item in listing["files"] if item["path"] != CLOSE]
                require(has_keys(close, ("wire_version", "segment", "status", "stop_code",
                                         "files"))
                        and same(close["wire_version"], 2) and same(close["segment"], number)
                        and same(close["files"], others)
                        and {METADATA, RECORDS, ERRORS} <= set(raw)
                        and (close["status"] == "completed" and close["stop_code"] is None
                             and passed or close["status"] == "stopped"
                             and type(close["stop_code"]) is str), code)
                status = close["status"]
        *lines, tail = raw.get(RECORDS, b"").split(b"\n")
        require(passed or not lines and not tail, "producer_evidence")
        require(not tail or status == "abrupt", "log_format")
        segments.append(Segment(number, listing, metadata, passed, status, lines, tail))
    for phase in ("P4", "P5"):
        chosen = [item for item in segments if item.phase == phase]
        require(bool(chosen) and chosen[-1].status == "completed", code)
    require(segments[-1].phase == "P5", code)
    return segments


# --- Records ---------------------------------------------------------------

def sequence(rows):
    """The global canonical order of amendment section 6.3."""
    return ([("P4", model, condition, row) for model in MODELS
             for condition in numeric.CONDITIONS for row in rows]
            + [("P5", NLI_MODEL, NLI_CONDITION, row) for row in rows])


def check_llm(payload, key, runner_sha256):
    _, model_id, condition, row = key
    ids, terminal = payload["generated_token_ids_raw"], payload["terminal_eos_token_id"]
    require(is_hash(payload["rendered_prompt_sha256"])
            and is_int(payload["input_token_count"], 1)
            and type(ids) is list and all(is_int(token) for token in ids)
            and type(payload["raw_generated_text"]) is str
            and type(payload["parse"]) is dict, "log_format")
    at_limit = len(ids) == MAX_NEW_TOKENS
    ended = payload["terminal_eos"] is True
    expected = {
        "protocol_manifest_sha256": PROMPT_MANIFEST_SHA256, "runner_sha256": runner_sha256,
        "schema_version": 2, "model_id": model_id, "repo_id": MODELS[model_id][0],
        "revision": MODELS[model_id][1], "row_id": row["row_id"], "condition": condition,
        "source": row["source"], "generated_token_count": len(ids), "terminal_eos": ended,
        "terminal_eos_token_id": ids[-1] if ended and ids else None,
        "finish_reason": "eos" if ended else "max_new_tokens" if at_limit else "other",
        "hit_max_new_tokens": at_limit}
    require(len(ids) <= MAX_NEW_TOKENS and (terminal is not None) == ended
            and same({name: payload[name] for name in expected}, expected), "log_identity")


def check_nli(payload, key, runner_sha256):
    require(is_hash(payload["encoded_input_sha256"])
            and is_int(payload["input_token_count"], 1), "log_format")
    expected = {"runner_sha256": runner_sha256, "model_id": NLI_MODEL,
                "repo_id": NLI_IDENTITY[0], "revision": NLI_IDENTITY[1],
                "row_id": key[3]["row_id"], "condition": NLI_CONDITION}
    require(same({name: payload[name] for name in expected}, expected), "log_identity")


def check_post_load(files, segment, model_id, identities):
    """The loaded configuration is the one attested by gate P1 of the same segment."""
    code, folder = "producer_evidence", f"{PAYLOADS}/segment_{segment.number:04d}"
    report = document(files.get(f"{folder}/model_{model_id}.json", b""), code)
    details = document(files[f"{folder}/P1.json"], code).get("details")
    checks = details.get("configuration_checks") if type(details) is dict else None
    require(type(checks) is list and all(type(item) is dict for item in checks), code)
    attested = [item for item in checks if item.get("model_id") == model_id
                and item.get("role") == "post_load_source"]
    require(len(attested) == 1 and attested[0].get("equal") is True, code)
    expected = {"report_version": 1, "segment": segment.number, "phase": segment.phase,
                "model_id": model_id, "runner_sha256": identities["runner_sha256"],
                "pc5_sha256": identities["pc5_sha256"], "equal": True}
    require(has_keys(report, (*expected, "source", "expected_sha256", "observed_sha256"))
            and same({name: report[name] for name in expected}, expected)
            and type(report["source"]) is dict and all(
                same(report[name], attested[0].get(name))
                for name in ("source", "expected_sha256", "observed_sha256"))
            and is_hash(report["expected_sha256"])
            and report["expected_sha256"] == report["observed_sha256"], code)


@dataclass
class Records:
    payloads: list = field(default_factory=list)    # canonical order
    exposed_segments: int = 0
    exposed_positions: set = field(default_factory=set)


def read_records(files, segments, rows, manifest):
    """All records form exactly the global sequence, each with producer evidence."""
    keys, records, identities = sequence(rows), Records(), manifest["identities"]
    for segment in segments:
        for line in segment.lines:
            record = strict_json(line, "log_format")
            require(has_keys(record, ("wire_version", "kind", "segment", "key", "payload"))
                    and canonical(record) == line and same(record["wire_version"], 2),
                    "log_format")
            position = len(records.payloads)
            require(position < len(keys), "log_sequence")
            key = keys[position]
            phase, model_id, condition, row = key
            require(phase == segment.phase and same(record["key"], {
                "phase": phase, "model_id": model_id, "condition": condition,
                "row_id": row["row_id"]}), "log_sequence")
            llm, payload = phase == "P4", record["payload"]
            require(record["kind"] == ("llm_record" if llm else "nli_record")
                    and same(record["segment"], segment.number), "log_identity")
            require(has_keys(payload, LLM_KEYS if llm else NLI_KEYS), "log_format")
            (check_llm if llm else check_nli)(payload, key, identities["runner_sha256"])
            records.payloads.append(payload)
            segment.producers.add(model_id)
        for model_id in sorted(segment.producers):
            check_post_load(files, segment, model_id, identities)
        position = len(records.payloads)
        end = len(keys) if segment.phase == "P5" else len(keys) - len(rows)
        require(segment.status != "completed" or position == end, "log_sequence")
        if segment.status != "completed" and segment.gates_passed and position < end:
            records.exposed_segments += 1
            records.exposed_positions.add(position)
    require(len(records.payloads) == len(keys), "log_sequence")
    return records


def check_parses(records, parse_output):
    """The complete saved parse equals the one recomputed by the frozen parser."""
    parses = []
    for payload in records.payloads:
        if payload["model_id"] == NLI_MODEL:
            continue
        try:
            parsed = parse_output(payload["condition"], payload["raw_generated_text"])
            equal = same(parsed, payload["parse"])
        except Exception as exc:
            raise Stop("parse_mismatch") from exc
        require(equal, "parse_mismatch")
        parses.append(parsed)
    return parses


def check_baseline(records):
    """Wire contract v6 section 4.2, absolute tolerance only."""
    code, baseline = "baseline_values", []
    for payload in records.payloads:
        if payload["model_id"] != NLI_MODEL:
            continue
        logits, probabilities = payload["logits"], payload["probabilities"]
        if payload["input_token_count"] > MAX_NLI_TOKENS:
            require(payload["status"] == "not_evaluable_overlength"
                    and logits is probabilities is payload["predicted_label"]
                    is payload["tie"] is None, code)
        else:
            require(payload["status"] == "evaluable" and all(
                type(values) is list and len(values) == 3
                and all(type(value) is float for value in values)
                for values in (logits, probabilities)), code)
            stored = np.array(logits, dtype=np.float64)
            observed = np.array(probabilities, dtype=np.float64)
            with np.errstate(over="ignore", under="ignore"):
                differences = stored - stored.max()
                exponentials = np.exp(differences)
            reference = exponentials / exponentials.sum()
            require(bool(np.isfinite(differences).all())
                    and bool(((observed >= 0.0) & (observed <= 1.0)).all())
                    and bool((np.abs(observed - reference) <= TOLERANCE).all())
                    and bool(abs(observed.sum() - 1.0) <= TOLERANCE), code)
            top = max(logits)
            require(payload["predicted_label"] == numeric.NLI_LABELS[logits.index(top)]
                    and same(payload["tie"], logits.count(top) > 1), code)
        baseline.append({"row_id": payload["row_id"], "status": payload["status"],
                         "label": payload["predicted_label"]})
    return baseline


def check_aggregates(segments, records, parses, baseline, manifest):
    """The counts of the committed manifest, computed again from the verified files."""
    cells = []
    size = len(baseline)
    llm = [item for item in records.payloads if item["model_id"] != NLI_MODEL]
    for index in range(0, len(llm), size):
        part = llm[index:index + size]
        reasons = Counter(item["finish_reason"] for item in part)
        cells.append({
            "model_id": part[0]["model_id"], "condition": part[0]["condition"],
            "rows": len(part),
            "valid_predictions": sum(item["prediction_valid"] is True
                                     for item in parses[index:index + size]),
            "finish_reasons": {name: reasons[name] for name in FINISH_REASONS},
            "max_token_hits": sum(item["hit_max_new_tokens"] for item in part)})
    evaluable = sum(item["status"] == "evaluable" for item in baseline)
    status = Counter(item.status for item in segments)
    kinds = Counter(item.metadata["interruption_kind"] for item in segments if item.metadata)
    expected = {
        "llm_cells": cells,
        "baseline": {
            "rows": size, "evaluable": evaluable, "not_evaluable_overlength": size - evaluable,
            "ties": sum(item["tie"] is True for item in records.payloads[len(llm):])},
        "segments": {
            "total": len(segments), "completed": status["completed"],
            "stopped": status["stopped"], "abrupt": status["abrupt"],
            "inert": sum(not item.gates_passed for item in segments)},
        "interruption_kinds": {name: kinds[name] for name in INTERRUPTIONS},
        "exposed_segments": records.exposed_segments,
        "possibly_recomputed_keys": len(records.exposed_positions),
        "incomplete_tails": sum(bool(item.tail) for item in segments),
        "final_records_verified": len(records.payloads)}
    require(same(manifest["aggregates"], expected), "aggregate_mismatch")


def read_matrix(repository):
    code = "bootstrap_matrix"
    raw = repository.read(MATRIX, code, FIXED_SHA256[MATRIX])
    try:
        matrix = np.load(io.BytesIO(raw), allow_pickle=False)
    except (ValueError, OSError) as exc:
        raise Stop(code) from exc
    require(matrix.shape == MATRIX_SHAPE and matrix.dtype == np.uint16
            and int(matrix.max()) < MATRIX_SHAPE[1], code)
    return matrix


# --- Output folder ---------------------------------------------------------

class Output:
    """The folder analysis/. Its creation marks the single analysis run."""

    def __init__(self, campaign):
        self.folder, self.created = campaign / OUTPUT_FOLDER, {}    # name: identity
        try:
            self.folder.mkdir()
            self.log = open(self.folder / ERROR_LOG, "xb", buffering=0)
        except FileExistsError as exc:
            raise Stop("analysis_exists") from exc
        except OSError as exc:
            raise Stop("output_persistence") from exc

    def note(self, text):
        if self.log.closed:    # a failure after the end of the log is still recorded
            self.log = open(self.folder / ERROR_LOG, "ab", buffering=0)
        self.log.write(text.encode("utf-8", "backslashreplace"))
        os.fsync(self.log.fileno())

    def exception(self):
        self.note(traceback.format_exc())

    def write(self, name, raw):
        """Provisional file: exclusive creation, flush, fsync and read-back."""
        path = self.folder / (name + PROVISIONAL)
        try:
            with open(path, "xb") as handle:
                created = os.fstat(handle.fileno())
                self.created[name] = (created.st_dev, created.st_ino)
                written = handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
            complete = written == len(raw) and path.read_bytes() == raw
        except OSError as exc:
            raise Stop("output_persistence") from exc
        require(complete, "output_persistence")
        return sha256(raw)

    def publish(self):
        """Final names in writing order. On Windows rename never replaces a file."""
        try:
            for name in self.created:
                os.rename(self.folder / (name + PROVISIONAL), self.folder / name)
        except OSError as exc:
            raise Stop("output_persistence") from exc

    def withdraw(self):
        """Remove the files created by this run, metadata first, recognised by identity."""
        complete = True
        for name, identity in reversed(self.created.items()):
            for path in (self.folder / name, self.folder / (name + PROVISIONAL)):
                try:
                    found = path.lstat()
                    if (found.st_dev, found.st_ino) == identity:
                        path.unlink()
                except FileNotFoundError:
                    pass
                except OSError:
                    complete = False    # kept and reported
        require(complete, "output_persistence")

    def close(self):
        self.log.close()


# --- Gold (analysis specification section 3) -------------------------------

def read_sources(sources):
    """Both hashes are verified before either source is parsed."""
    try:
        raw = {name: path.read_bytes() for name, path in sources.items()}
    except OSError as exc:
        raise Stop("gold_source_identity") from exc
    require(all(sha256(data) == SOURCE_SHA256[name] for name, data in raw.items()),
            "gold_source_identity")
    return raw


def decode_source(raw):
    require(not raw.startswith(b"\xef\xbb\xbf"), "gold_source_contract")
    try:
        return raw.decode("utf-8", "strict")
    except UnicodeDecodeError as exc:
        raise Stop("gold_source_contract") from exc


def read_split(raw, rows):
    """{row_id: (group_id, label)} for the test rows only."""
    code = "gold_source_contract"
    try:
        table = list(csv.reader(io.StringIO(decode_source(raw), newline=""), strict=True))
    except csv.Error as exc:
        raise Stop(code) from exc
    require(bool(table) and table[0] == SPLIT_HEADER, code)
    seen, test = set(), {}
    counts, groups = Counter(), {name: set() for name in SPLIT_COUNTS}
    for values in table[1:]:
        require(len(values) == len(SPLIT_HEADER) and ROW_ID.fullmatch(values[0])
                and values[1] != "" and values[2] in SPLIT_COUNTS, code)
        row_id, group, split = int(values[0]), values[1], values[2]
        require(row_id not in seen, code)
        seen.add(row_id)
        counts[split] += 1
        groups[split].add(group)
        if split == "test":
            require(values[3] in numeric.FOUR_LABELS, code)
            test[row_id] = (group, values[3])
    require(seen == set(range(DATASET_ROWS)) and not groups["dev"] & groups["test"]
            and {name: (counts[name], len(groups[name])) for name in groups}
            == SPLIT_COUNTS, code)
    require(set(test) == {row["row_id"] for row in rows}, "gold_row_set")
    return test


class Pairs(list):
    """Members of a JSON object, with duplicates."""


def single(pairs, name):
    values = [value for key, value in pairs if key == name]
    require(len(values) == 1 and type(values[0]) is str, "gold_source_contract")
    return values[0]


def check_dataset(raw, rows, test):
    """Same example and same gold label in the dataset, for every test row."""
    code = "gold_source_contract"
    # The line rule of the frozen P0 tool.
    text = decode_source(raw).replace("\r\n", "\n").replace("\r", "\n")
    lines = text.splitlines()
    require(len(lines) == DATASET_ROWS and all(lines), code)
    for row in rows:
        try:
            pairs = json.loads(lines[row["row_id"]], object_pairs_hook=Pairs)
        except (ValueError, RecursionError) as exc:
            raise Stop(code) from exc
        require(type(pairs) is Pairs, code)
        label = single(pairs, "label")
        require(label in numeric.FOUR_LABELS, code)
        require(all(single(pairs, name) == row[name] for name in FIELDS[1:]),
                "gold_row_text")
        require(label == test[row["row_id"]][1], "gold_label_mismatch")


# --- Numerical input (completion specification section 7) ------------------

COMMON = ("prediction_valid", "label", "schema_compliant", "fence_stripped")
EXTRA = {
    "H-base": (), "H-direct": (),
    "H-matched": ("h_manipulation_applied", "assessment_sentence_count",
                  "assessment_within_two_sentences"),
    "D-matched": ("d_manipulation_applied", "inactive_field_compliance")}


def d_rule(parsed):
    if parsed["d_rule_evaluable"] is not True:
        return {"state": "not_evaluable", "label": None}
    if parsed["d_rule_valid"] is not True:
        return {"state": "invalid", "label": None}
    return {"state": "valid", "label": parsed["d_rule"]}


def numerical_models(rows, test, parses):
    size, models = len(rows), []
    for number, model_id in enumerate(MODELS):
        start, items = number * 4 * size, []
        for index, row in enumerate(rows):
            cells = [parses[start + c * size + index] for c in range(4)]
            group, gold = test[row["row_id"]]
            items.append({
                "row_id": row["row_id"], "group_id": group, "gold": gold,
                "conditions": [
                    {"condition": name, **{key: cell[key] for key in COMMON + EXTRA[name]}}
                    for name, cell in zip(numeric.CONDITIONS, cells)],
                "d_rule": d_rule(cells[3])})
        models.append({"model_id": model_id, "rows": items})
    return models


def aggregate(rows, test, parses, baseline, matrix):
    payload = numeric.compute_aggregate(numerical_models(rows, test, parses), baseline,
                                        matrix, list(MODELS))
    return numeric.aggregate_bytes(payload)
