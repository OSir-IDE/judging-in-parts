"""C1 P0 candidate implementation; not frozen or authorized for campaign.

Contract: protocol/c1_p0_materialization_spec_v4.txt, sections 1-8;
section 2a is the shared PC5 interface. Operator-only production CLI.
No dependencies outside the Python standard library. Test instrumentation
may replace hash constants in an isolated synthetic module instance; no
CLI argument or environment variable permits this in production.
"""
import sys

if not sys.flags.isolated:
    sys.stdout.write("STOP: isolated_python_required\n")
    raise SystemExit(2)
sys.dont_write_bytecode = True

import argparse
import csv
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import warnings
from pathlib import Path

TOOL_PATH = "c1_p0_materialize_test_inputs_v1.py"
P0_PATH = "protocol/c1_p0_materialization_spec_v4.txt"
J17_PATH = "protocol/j17_test_execution_spec_v12.txt"
RECON_PATH = "audit/c1_split_structure_recon_validation_v2.json"
INPUT_PATH = "inputs/refnli_test_inputs.jsonl"
REPORT_PATH = "materialization/p0_materialization_report.json"
LOG_PATH = "materialization/p0_diagnostics.log"
P0_SHA = "ba55f1c5413a10c1dbb6acb75c779c6acc4cf019dca3581bf3e1e47913b31e38"
J17_SHA = "9117c5e8c448c551918057b422ca6293e20baa5e3b88f031bfa93d1b63682234"
RECON_SHA = "9bec69974a3b892a74a62e5f8fc31ea11596e601ce81c7226843755e0030dfe7"
SOURCE_HASHES = {
    "dataset": "7f66bb0a9036b74ef01cd17919ccfec732077aa77d28f2056dca8d026a9c63c4",
    "split": "06eaf1493e42f2fa9ff5dd36959ef30842cd3426ccd82e21b633edd9289cbfb2",
    "split_manifest": "4231440e45866c165bbc2a47e5e174901634e46373b0f866efb0f1a1fa9c6e3d",
}
KINDS = frozenset({
    "code", "specification", "reference", "baseline_technical_report",
    "nli_encoding_reference", "analysis_verification_report",
    "runner_dry_run_report",
})
HEADERS = ["row_id", "group_id", "split", "label", "source", "exact_record_hash"]
FIELDS = ["row_id", "hypothesis", "premise", "source"]
ROW_ID = re.compile(r"(?:0|[1-9][0-9]{0,3})", re.ASCII)
HEX_SHA = re.compile(r"[0-9a-f]{64}", re.ASCII)
COUNT_PATHS = {
    ("dataset", "rows"): 1143, ("dev", "rows"): 282,
    ("dev", "groups"): 38, ("test", "rows"): 861,
    ("test", "groups"): 114, ("grouping", "components"): 152,
}


class Stop(Exception):
    """Only internally defined, constant reason codes are permitted."""


class Pairs(list):
    """JSON object pairs, distinct from arrays; no last-key-wins repair."""


def digest(data):
    return hashlib.sha256(data).hexdigest()


def json_bytes(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True,
                       allow_nan=False) + "\n").encode("utf-8", "strict")


def decode_source(data):
    if data.startswith(b"\xef\xbb\xbf"):
        raise Stop("source_bom")
    return data.decode("utf-8", "strict")


def json_pairs(text):
    return json.loads(text, object_pairs_hook=Pairs)


def unique_get(obj, key):
    if not isinstance(obj, Pairs):
        raise Stop("object_required")
    values = [value for name, value in obj if name == key]
    if len(values) != 1:
        raise Stop("required_key_occurrence")
    return values[0]


def strict_object(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise Stop("duplicate_pc5_key")
        out[key] = value
    return out


def validate_pc5_structure(data):
    """Shared schema validator: frozen P0 specification section 2a."""
    try:
        obj = json.loads(decode_source(data), object_pairs_hook=strict_object)
    except ValueError:
        raise Stop("pc5_encoding_or_json") from None
    if not isinstance(obj, dict) or set(obj) != {
        "manifest_type", "schema_version", "artifacts"
    }:
        raise Stop("pc5_top_level")
    if obj["manifest_type"] != "c1_pre_campaign_manifest":
        raise Stop("pc5_type")
    if type(obj["schema_version"]) is not int or obj["schema_version"] != 1:
        raise Stop("pc5_version")
    artifacts = obj["artifacts"]
    if not isinstance(artifacts, list) or not artifacts:
        raise Stop("pc5_artifacts")
    seen = set()
    kinds = set()
    for item in artifacts:
        if not isinstance(item, dict) or set(item) != {"path", "sha256", "kind"}:
            raise Stop("pc5_artifact_shape")
        path, sha, kind = item["path"], item["sha256"], item["kind"]
        if not isinstance(path, str) or not path or "\\" in path or ":" in path:
            raise Stop("pc5_path")
        if any(part in ("", ".", "..") for part in path.split("/")):
            raise Stop("pc5_path")
        if path in seen:
            raise Stop("pc5_duplicate_path")
        if not isinstance(sha, str) or not HEX_SHA.fullmatch(sha):
            raise Stop("pc5_sha256")
        if not isinstance(kind, str) or kind not in KINDS:
            raise Stop("pc5_kind")
        seen.add(path)
        kinds.add(kind)
    if not (KINDS - {"reference"}).issubset(kinds):
        raise Stop("pc5_required_kinds")
    return artifacts


def canonical(path):
    return os.path.normcase(os.path.realpath(os.fspath(path)))


def same_path(left, right):
    if canonical(left) == canonical(right):
        return True
    if Path(left).exists() and Path(right).exists():
        return os.path.samefile(left, right)
    return False


def within(child, parent):
    try:
        return os.path.commonpath([canonical(child), canonical(parent)]) == canonical(parent)
    except ValueError:
        return False


def git(root, *args):
    env = {k: v for k, v in os.environ.items()
           if not k.upper().startswith("GIT_")}
    # Resolve outside the working directory before CreateProcess on Windows.
    executable = shutil.which("git", path=env.get("PATH", ""))
    if not executable:
        raise Stop("git_unavailable")
    executable = Path(executable).resolve()
    if within(executable, root):
        raise Stop("git_executable_inside_project")
    try:
        result = subprocess.run(
            [str(executable), "--no-optional-locks", "-C", str(root), *args],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
            shell=False, check=False,
        )
    except OSError:
        raise Stop("git_unavailable") from None
    if result.returncode:
        raise Stop("git_check_failed")
    return result.stdout


def verify_repository(pc5_path):
    root = Path(__file__).resolve().parent
    tool = Path(__file__).resolve()
    if tool.name != TOOL_PATH or not (root / "DECISIONS.md").is_file():
        raise Stop("project_root_contract")
    if not (root / "protocol").is_dir():
        raise Stop("project_root_contract")
    for rel in (P0_PATH, J17_PATH):
        if not (root / rel).is_file():
            raise Stop("project_root_contract")
    top = git(root, "rev-parse", "--show-toplevel").decode("utf-8").strip()
    if not same_path(top, root):
        raise Stop("git_root_mismatch")
    git(root, "diff", "--no-ext-diff", "--no-textconv", "--quiet")
    git(root, "diff", "--no-ext-diff", "--no-textconv", "--cached", "--quiet")
    commit = git(root, "rev-parse", "HEAD").decode("ascii").strip()
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", commit):
        raise Stop("git_commit_id")
    pc5 = Path(pc5_path).resolve()
    if not within(pc5, root / "protocol") or not pc5.is_file():
        raise Stop("pc5_location")
    pc5_rel = pc5.relative_to(root).as_posix()
    pc5_data = pc5.read_bytes()
    if git(root, "show", "HEAD:" + pc5_rel) != pc5_data:
        raise Stop("pc5_committed_bytes")
    artifacts = validate_pc5_structure(pc5_data)
    identities = {}
    resolved = []
    for item in artifacts:
        rel = item["path"]
        path = (root / rel).resolve()
        if not within(path, root) or same_path(path, pc5):
            raise Stop("pc5_artifact_location")
        if any(same_path(path, previous) for previous in resolved):
            raise Stop("pc5_alias_duplicate")
        resolved.append(path)
        blob = git(root, "show", "HEAD:" + rel)
        local = path.read_bytes()
        if digest(local) != item["sha256"] or digest(blob) != item["sha256"]:
            raise Stop("pc5_artifact_hash")
        identities[rel] = item
    required = {
        TOOL_PATH: ("code", digest(tool.read_bytes())),
        P0_PATH: ("specification", P0_SHA),
        J17_PATH: ("specification", J17_SHA),
        RECON_PATH: ("reference", RECON_SHA),
    }
    for rel, (kind, sha) in required.items():
        if rel not in identities or identities[rel]["kind"] != kind:
            raise Stop("pc5_required_entry")
        if identities[rel]["sha256"] != sha:
            raise Stop("pc5_required_identity")
    git_version = git(root, "--version").decode("ascii", "strict").strip()
    if not re.fullmatch(r"git version [0-9A-Za-z.+_-]+", git_version):
        raise Stop("git_version_contract")
    return root, {
        "git_version": git_version,
        "repository_commit": commit, "pc5_sha256": digest(pc5_data),
        "tool_sha256": required[TOOL_PATH][1], "p0_specification_sha256": P0_SHA,
        "j17_sha256": J17_SHA,
    }


def check_locations(root, sources, campaign):
    out = Path(campaign).resolve()
    for path in sources.values():
        if not path.is_file() or within(path, root):
            raise Stop("source_location")
        if within(out, path.parent) or same_path(out, path):
            raise Stop("output_in_source_area")
    if within(out, root):
        raise Stop("output_inside_project")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise Stop("output_not_empty")
    for rel in (INPUT_PATH, REPORT_PATH, LOG_PATH):
        target = out / rel
        if within(target.resolve(), root) or target.exists():
            raise Stop("output_destination")
        if any(within(target.resolve(), src.parent) for src in sources.values()):
            raise Stop("output_in_source_area")
    return out


def read_source_snapshots(sources):
    try:
        snapshots = {name: path.read_bytes() for name, path in sources.items()}
    except OSError:
        raise Stop("source_unavailable") from None
    for name, data in snapshots.items():
        if digest(data) != SOURCE_HASHES[name]:
            raise Stop("source_hash_mismatch")
    return snapshots


def prepare_projection(snapshots):
    try:
        return _prepare_projection(snapshots)
    except (ValueError, csv.Error):
        raise Stop("source_encoding_or_parse") from None


def _prepare_projection(snapshots):
    text = decode_source(snapshots["dataset"])
    # Same universal-newline semantics as R30.read_text(), then splitlines().
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.splitlines()
    if len(lines) != 1143 or any(not line for line in lines):
        raise Stop("dataset_lines")
    reader = csv.reader(io.StringIO(decode_source(snapshots["split"]), newline=""), strict=True)
    if next(reader, None) != HEADERS:
        raise Stop("split_headers")
    entries = []
    for values in reader:
        if len(values) != 6 or any(not isinstance(v, str) for v in values):
            raise Stop("split_record_shape")
        token, group, split = values[:3]
        if not ROW_ID.fullmatch(token):
            raise Stop("split_row_id_spelling")
        entries.append((int(token), group, split))
        values.clear()  # Discard label/source/exact_record_hash immediately.
    ids = [item[0] for item in entries]
    if len(entries) != 1143 or len(set(ids)) != 1143 or set(ids) != set(range(1143)):
        raise Stop("split_row_id_coverage")
    groups = {name: set() for name in ("dev", "test")}
    counts = {name: 0 for name in groups}
    for _, group, split in entries:
        if split not in groups or group == "":
            raise Stop("split_membership")
        groups[split].add(group)
        counts[split] += 1
    if counts != {"dev": 282, "test": 861}:
        raise Stop("split_counts")
    if len(groups["dev"]) != 38 or len(groups["test"]) != 114:
        raise Stop("split_groups")
    if groups["dev"] & groups["test"]:
        raise Stop("shared_groups")
    manifest = json_pairs(decode_source(snapshots["split_manifest"]))
    for (branch, key), expected in COUNT_PATHS.items():
        value = unique_get(unique_get(manifest, branch), key)
        if type(value) is not int or value != expected:
            raise Stop("manifest_count_contract")
    test_ids = sorted(i for i, _, split in entries if split == "test")
    projected = []
    empty = {key: 0 for key in FIELDS[1:]}
    for i in test_ids:
        obj = json_pairs(lines[i])
        record = {"row_id": i}
        for field in FIELDS[1:]:
            value = unique_get(obj, field)
            if not isinstance(value, str):
                raise Stop("projected_field_type")
            record[field] = value
            empty[field] += (value == "")
        projected.append(record)
    payload = b"".join(
        (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8", "strict")
        for row in projected
    )
    validate_input_buffer(payload, projected)
    return payload, projected, empty


def validate_input_buffer(data, projected):
    if data.startswith(b"\xef\xbb\xbf") or b"\r" in data or not data.endswith(b"\n"):
        raise Stop("input_serialization")
    parts = data.split(b"\n")[:-1]
    if len(parts) != 861:
        raise Stop("input_record_count")
    for encoded, expected in zip(parts, projected):
        parsed = json.loads(encoded.decode("utf-8", "strict"))
        if not isinstance(parsed, dict) or list(parsed) != FIELDS or parsed != expected:
            raise Stop("input_projection_readback")
        if type(parsed["row_id"]) is not int or any(not isinstance(parsed[k], str) for k in FIELDS[1:]):
            raise Stop("input_schema_readback")
        if encoded + b"\n" != (json.dumps(expected, ensure_ascii=False) + "\n").encode("utf-8", "strict"):
            raise Stop("input_serialization")
    actual_ids = [row["row_id"] for row in projected]
    if actual_ids != sorted(set(actual_ids)):
        raise Stop("input_row_id_order")


def prepare_report(payload, empty, identities):
    report = {
        "report_type": "c1_p0_test_input_materialization", "report_version": 1,
        "status": "COMPLETE", **identities, "python_version": sys.version,
        "python_isolated": bool(sys.flags.isolated),
        "source_hashes": {name: {"sha256": sha, "verified": True} for name, sha in SOURCE_HASHES.items()},
        "dataset_lines": 1143, "split_rows": 1143,
        "dev_rows": 282, "dev_groups": 38, "test_rows": 861, "test_groups": 114,
        "total_groups": 152, "shared_groups": 0, "empty_group_id_rows": 0,
        "manifest_count_checks_passed": True, "row_index_coverage_passed": True,
        "output": {"path": INPUT_PATH, "sha256": digest(payload), "bytes": len(payload), "lines": 861},
        "output_schema": FIELDS, "selection": "split == test",
        "projection_verified": True, "empty_string_counts": empty,
        "gold_values_used": False, "gold_values_exported": False,
        "predictions_performed": False,
    }
    return json_bytes(report)


class State:
    def __init__(self):
        self.phase = "arguments"
        self.log = None

    def event(self, status, **safe_fields):
        if self.log is not None:
            payload = (json.dumps({"phase": self.phase, "status": status, **safe_fields},
                                  ensure_ascii=True, sort_keys=True, allow_nan=False,
                                  separators=(",", ":")) + "\n").encode("utf-8")
            if self.log.write(payload) != len(payload):
                raise Stop("diagnostic_short_write")
            self.log.flush()
            os.fsync(self.log.fileno())

    def close(self):
        if self.log is not None:
            handle, self.log = self.log, None
            handle.close()


def write_verified(path, data):
    with path.open("xb") as handle:
        if handle.write(data) != len(data):
            raise Stop("output_short_write")
        handle.flush()
        os.fsync(handle.fileno())
    if path.read_bytes() != data:
        raise Stop("output_readback_mismatch")


def materialize(args, state):
    state.phase = "repository"
    root, identities = verify_repository(args.pre_campaign_manifest)
    state.phase = "locations"
    sources = {name: Path(getattr(args, name)).resolve() for name in SOURCE_HASHES}
    campaign = check_locations(root, sources, args.campaign_root)
    state.phase = "source_hashes"
    snapshots = read_source_snapshots(sources)
    state.phase = "projection"
    try:
        payload, projected, empty = prepare_projection(snapshots)
        report = prepare_report(payload, empty, identities)
    except (ValueError, csv.Error):
        raise Stop("source_encoding_or_parse") from None
    state.phase = "initialization"
    if not campaign.exists():
        campaign.mkdir(parents=True, exist_ok=False)
    if any(campaign.iterdir()):
        raise Stop("output_not_empty")
    (campaign / "inputs").mkdir(exist_ok=False)
    (campaign / "materialization").mkdir(exist_ok=False)
    # Recheck resolved new paths; preserve everything if initialization fails.
    for rel in (INPUT_PATH, REPORT_PATH, LOG_PATH):
        target = campaign / rel
        if not within(target.resolve(), campaign) or within(target.resolve(), root):
            raise Stop("initialized_destination")
        if any(within(target.resolve(), p.parent) for p in sources.values()):
            raise Stop("initialized_destination")
    state.log = (campaign / LOG_PATH).open("xb")
    state.event("initialized", repository_commit=identities["repository_commit"],
                python_version=sys.version, python_isolated=bool(sys.flags.isolated),
                git_version=identities["git_version"])
    state.phase = "input_write"
    write_verified(campaign / INPUT_PATH, payload)
    validate_input_buffer((campaign / INPUT_PATH).read_bytes(), projected)
    state.phase = "report_write"
    write_verified(campaign / REPORT_PATH, report)
    state.phase = "completion"
    state.event("verified")
    return {"input_sha256": digest(payload), "report_sha256": digest(report)}


class SafeParser(argparse.ArgumentParser):
    def error(self, message):
        raise Stop("arguments_invalid")


def parse_args(argv):
    parser = SafeParser(add_help=False, allow_abbrev=False)
    for name in ("dataset", "split", "split-manifest", "campaign-root", "pre-campaign-manifest"):
        parser.add_argument("--" + name, required=True)
    return parser.parse_args(argv)


def main(argv=None):
    state = State()
    outcome = None
    code = 0
    reason = None
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            outcome = materialize(parse_args(sys.argv[1:] if argv is None else argv), state)
        except Stop as exc:
            code, reason = 2, str(exc)
        except KeyboardInterrupt:
            code, reason = 130, "interrupted"
        except Exception as exc:
            code, reason = 3, type(exc).__name__
        except BaseException:
            code, reason = 2, "controlled_base_exception"
        try:
            for warning in caught:
                state.event("warning_suppressed", exception_type=warning.category.__name__)
            if reason is not None:
                state.event("stopped", exception_type=reason)
            state.close()
        except KeyboardInterrupt:
            code, reason = 130, "interrupted"
        except Exception:
            code, reason = 2, "diagnostic_persistence_failed"
        except BaseException:
            code, reason = 2, "controlled_base_exception"
    if code:
        print("STOP: " + reason)
        print("phase: " + state.phase)
        return code
    print("source_hash_checks: PASS")
    print("dataset_lines: 1143")
    print("split_rows: 1143")
    print("test_rows_written: 861")
    print("test_groups: 114")
    print("input_sha256: " + outcome["input_sha256"])
    print("report_sha256: " + outcome["report_sha256"])
    print("RESULT: COMPLETE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
