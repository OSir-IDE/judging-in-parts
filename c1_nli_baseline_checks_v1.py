"""C1 NLI baseline checks v1: shared baseline functions and the PC2 program.

Implements c1_nli_baseline_checks_spec_v1.md (J17 v12 B2-B6, E3 and E5).

PC2, launched by the operator:
  python -I -B c1_nli_baseline_checks_v1.py --project-root <study> --output-dir <new dir>

The P5 runner loads these same verified bytes and calls the same functions for
identity, loading, encoding, seeding and inference. Importing the module has no
side effect. No gold label, test input or accuracy is used here.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import logging
import math
import os
import platform
import random
import struct
import subprocess
import sys
import types
from datetime import datetime, timezone
from pathlib import Path

REPO_ID = "MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli"
REVISION = "b3546ea6b0346eb6f8d5d68b13c7dc6d0376b3d7"
SNAPSHOT_FILES = {
    "added_tokens.json": "cd0141b19e809eb963a8f8244fad72530233f729e1f6960d281e1fbb3537b2fb",
    "config.json": "7f9d420b616691c5b575bab8839719aefbddc656d8e1316519414b097ce43e3d",
    "model.safetensors": "c03cd208bf920b4fbbb182a0535859a566e8acc3477d2b536bf87b769978524b",
    "special_tokens_map.json": "fcfbeb4e25cd37fb5b8030406394253b245230fd3b552750092bab7d24d827da",
    "spm.model": "c679fbf93643d19aab7ee10c0b99e460bdbc02fedf34b92b05af343b4af586fd",
    "tokenizer.json": "7aa118770f066a74530d161c7d0b994d0629cc0ff3a0df213f184192773f960a",
    "tokenizer_config.json": "556a192d83e3edb45a09a6207095dd9295c3b2279062e5cc430feac4cb7a0817",
}
SOURCES = {
    "protocol/j17_test_execution_spec_v12.txt":
        "9117c5e8c448c551918057b422ca6293e20baa5e3b88f031bfa93d1b63682234",
    "protocol/c1_test_runner_r1_binding_table_v2.json":
        "d441ffe7ce02b8c043355027a4a51f8fe1372d76bb559b126def0476fdef9c16",
    "c1_j13_runner_v4.py":
        "028cebdcef5378de0de7447d89346f832b58e524004dad87a1e0fbc12416133d",
    "data/refnli_c1/refnli_dev_inputs.jsonl":
        "cd2dbc669cf3da4ae3d53cd9d4f4fb6420e3c81cc6953d3f8cfdefae0c02b551",
    "audit/c1_nli_baseline_dev_length_check_v1.json":
        "354347931538031e37bd3eb7b27cfc094b5487e47103846dfb15b54b2c33739a",
    "protocol/j17_nli_baseline_synthetic_pairs_v1.jsonl":
        "261cc52ee37c04058dc5d17e32b4144a28504fb915279dc825bda570604dafd9",
}
TABLE, R23, DEV_INPUT, LENGTHS, PAIRS = list(SOURCES)[1:]

LABELS = ["entailment", "neutral", "contradiction"]
MODEL_CLASS = "DebertaV2ForSequenceClassification"
TOKENIZER_CLASS = "DebertaV2Tokenizer"
MODEL_TYPE = "deberta-v2"
PARAMETERS = 435064835
MAX_TOKENS = 512
SEED = 20260928
TOLERANCE = 1e-5
DEV_ROWS = 282
REFERENCE_ROWS = 20

ENCODING_FILE = "c1_nli_encoding_reference_v1.json"
REPORT_FILE = "c1_nli_baseline_technical_report_v1.json"


class BaselineStop(Exception):
    """Controlled STOP: a fixed code and optionally a row or case identifier.

    Library failures add only the exception class name, never its message.
    """

    def __init__(self, code, identifier=None, error=None):
        super().__init__(code)
        self.code = code
        self.identifier = identifier
        self.error = error


def _require(condition, code, identifier=None):
    if not condition:
        raise BaselineStop(code, identifier)


# --- Bytes and JSON --------------------------------------------------------

def sha256_bytes(raw):
    return hashlib.sha256(raw).hexdigest()


def require_plain_json(value, code="model_configuration"):
    """Accept only exact built-in JSON types with string keys and finite floats."""
    kind = type(value)
    if kind is dict:
        for key, item in value.items():
            _require(type(key) is str, code)
            require_plain_json(item, code)
    elif kind is list:
        for item in value:
            require_plain_json(item, code)
    elif kind is float:
        _require(math.isfinite(value), code)
    else:
        _require(value is None or kind in (str, int, bool), code)


def configuration_sha256(configuration):
    """Canonical byte rule of runner contract v4 for configuration objects."""
    require_plain_json(configuration)
    return sha256_bytes(json.dumps(
        configuration, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
        allow_nan=False).encode("utf-8"))


def report_bytes(report):
    require_plain_json(report, "report_write")
    return (json.dumps(report, ensure_ascii=True, sort_keys=True, indent=2,
                       allow_nan=False) + "\n").encode("utf-8")


def _same(observed, expected):
    return type(observed) is type(expected) and observed == expected


# --- Baseline functions shared by PC2 and P5 -------------------------------

def set_offline():
    """Must run before the first import of huggingface_hub or transformers."""
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"


def locate_snapshot():
    """Return the pinned local snapshot after checking its complete file set."""
    from huggingface_hub import constants
    _require(constants.HF_HUB_OFFLINE is True, "snapshot_identity")
    folder = (Path(constants.HF_HUB_CACHE) / ("models--" + REPO_ID.replace("/", "--"))
              / "snapshots" / REVISION)
    verify_snapshot(folder)
    return folder


def verify_snapshot(folder):
    _require(folder.is_dir(), "snapshot_identity")
    _require({entry.name for entry in folder.iterdir()} == set(SNAPSHOT_FILES),
             "snapshot_identity")
    for name, expected in SNAPSHOT_FILES.items():
        with open(folder / name, "rb") as handle:
            observed = hashlib.file_digest(handle, "sha256").hexdigest()
        _require(observed == expected, "snapshot_identity", name)


@contextlib.contextmanager
def quiet_libraries():
    """Library log messages may repeat the text of an error; codes report it."""
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        yield
    finally:
        logging.disable(previous)


def configure_backend(torch):
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False


def observe_runtime(r23, torch):
    """R23.runtime_metadata with one explicit conversion.

    torch.__version__ is a TorchVersion, a str subclass. Its text is unchanged;
    only the type becomes the exact str required for configuration objects.
    """
    runtime = r23.runtime_metadata(torch)
    _require(type(runtime) is dict and isinstance(runtime.get("pytorch"), str),
             "runtime_identity")
    runtime["pytorch"] = str(runtime["pytorch"])
    return runtime


def verify_runtime(runtime, table):
    expected = {item["field"]: item["expected"] for item in table["active_runtime"]}
    _require(len(expected) == 14 and set(runtime) == set(expected), "runtime_identity")
    for field, value in expected.items():
        _require(_same(runtime[field], value), "runtime_identity", field)


def load_tokenizer_and_config(transformers, snapshot):
    options = {"local_files_only": True, "trust_remote_code": False}
    try:
        with quiet_libraries():
            tokenizer = transformers.AutoTokenizer.from_pretrained(str(snapshot), **options)
            config = transformers.AutoConfig.from_pretrained(str(snapshot), **options)
    except Exception as exc:
        raise BaselineStop("baseline_identity", error=type(exc).__name__) from exc
    verify_identity(tokenizer, config)
    return tokenizer, config


def verify_identity(tokenizer, config):
    """J17 B2 identity and label mapping."""
    checks = (
        (type(tokenizer).__name__, TOKENIZER_CLASS),
        (tokenizer.is_fast, True),
        (tokenizer.model_max_length, MAX_TOKENS),
        (config.model_type, MODEL_TYPE),
        (config.num_labels, len(LABELS)),
        (config.id2label, dict(enumerate(LABELS))),
        (config.label2id, {label: index for index, label in enumerate(LABELS)}),
        (config.max_position_embeddings, MAX_TOKENS),
    )
    for observed, expected in checks:
        _require(_same(observed, expected), "baseline_identity")


def encode_pair(tokenizer, premise, hypothesis):
    """J17 B3 encoding. Returns every tokenizer output as a flat integer list."""
    encoded = dict(tokenizer(premise, hypothesis, add_special_tokens=True,
                             truncation=False, padding=False))
    ids = encoded.get("input_ids")
    _require(type(ids) is list and len(ids) > 0 and "attention_mask" in encoded,
             "input_encoding")
    for values in encoded.values():
        _require(type(values) is list and len(values) == len(ids)
                 and all(type(item) is int for item in values), "input_encoding")
    return encoded


def encoded_input_sha256(input_ids):
    """J17 E5: SHA-256 of the compact JSON array of input token IDs."""
    return sha256_bytes(json.dumps(input_ids, separators=(",", ":")).encode("utf-8"))


def load_model(torch, transformers, snapshot):
    """J17 B5: FP32 on GPU 0. Any missing or mismatched weight is a STOP.

    The snapshot is verified again after loading. A difference in names or
    hashes found by either check is a STOP.
    """
    try:
        with quiet_libraries():
            model, info = transformers.AutoModelForSequenceClassification.from_pretrained(
                str(snapshot), dtype=torch.float32, device_map={"": 0},
                trust_remote_code=False, use_safetensors=True, local_files_only=True,
                output_loading_info=True)
    except Exception as exc:
        raise BaselineStop("model_load", error=type(exc).__name__) from exc
    for field in ("missing_keys", "mismatched_keys", "error_msgs"):
        _require(len(info[field]) == 0, "model_load")
    verify_snapshot(snapshot)
    model.eval()
    return model, sorted(info["unexpected_keys"])


def effective_configuration(torch, tokenizer, model, unexpected_keys, runtime):
    """Verify the loaded model and return the complete object P5 must reproduce."""
    verify_identity(tokenizer, model.config)
    numel = {}
    for parameter in model.parameters():
        name = str(parameter.dtype)
        numel[name] = numel.get(name, 0) + parameter.numel()
    configuration = {
        "repo_id": REPO_ID,
        "revision": REVISION,
        "snapshot_files": dict(SNAPSHOT_FILES),
        "model_class": type(model).__name__,
        "model_type": model.config.model_type,
        "labels_by_index": [model.config.id2label[index] for index in range(len(LABELS))],
        "label2id": dict(model.config.label2id),
        "max_position_embeddings": model.config.max_position_embeddings,
        "tokenizer_class": type(tokenizer).__name__,
        "tokenizer_is_fast": tokenizer.is_fast,
        "tokenizer_model_max_length": tokenizer.model_max_length,
        "pair_order": ["premise", "hypothesis"],
        "add_special_tokens": True,
        "truncation": False,
        "padding": False,
        "max_input_tokens": MAX_TOKENS,
        "requested_dtype": "torch.float32",
        "parameter_numel_by_dtype": numel,
        "parameter_devices": sorted({str(p.device) for p in model.parameters()}),
        "unexpected_weight_keys": list(unexpected_keys),
        "effective_attention_implementation":
            getattr(model.config, "_attn_implementation", None),
        "batch_size": 1,
        "training_mode": model.training,
        "inference_mode": True,
        "autocast_enabled": torch.is_autocast_enabled("cuda"),
        "runtime": dict(runtime),
    }
    require_plain_json(configuration)
    checks = (
        ("model_class", MODEL_CLASS),
        ("parameter_numel_by_dtype", {"torch.float32": PARAMETERS}),
        ("parameter_devices", ["cuda:0"]),
        ("training_mode", False),
        ("autocast_enabled", False),
    )
    for field, expected in checks:
        _require(_same(configuration[field], expected), "model_configuration", field)
    _require(type(configuration["effective_attention_implementation"]) is str,
             "model_configuration", "effective_attention_implementation")
    return configuration


def set_seed(np, torch):
    """J17 B5: reset before every complete pass over a row set."""
    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)
    torch.cuda.manual_seed_all(SEED)


def predict(np, torch, model, encoded, identifier=None):
    """One evaluable input, batch size 1. The caller handles inputs over 512."""
    _require(len(encoded["input_ids"]) <= MAX_TOKENS, "input_encoding", identifier)
    _require(model.training is False and torch.is_autocast_enabled("cuda") is False,
             "model_configuration", identifier)
    with torch.inference_mode():
        batch = {name: torch.tensor([values], dtype=torch.long, device="cuda:0")
                 for name, values in encoded.items()}
        logits = model(**batch).logits
        _require(tuple(logits.shape) == (1, len(LABELS)) and logits.dtype == torch.float32,
                 "prediction_values", identifier)
        probabilities = torch.softmax(logits[0], dim=-1)
        logits, probabilities = logits[0].tolist(), probabilities.tolist()
    return build_prediction(np, logits, probabilities, identifier)


def build_prediction(np, logits, probabilities, identifier=None):
    _require(all(math.isfinite(value) for value in logits + probabilities),
             "nonfinite_value", identifier)
    verify_probabilities(np, logits, probabilities, identifier)
    top = max(logits)
    return {
        "logits": logits,
        "probabilities": probabilities,
        "predicted_label": LABELS[logits.index(top)],
        "tie": logits.count(top) > 1,
    }


def verify_probabilities(np, logits, probabilities, identifier=None):
    """Value check of wire contract v6 section 4.2, absolute tolerance only."""
    stored = np.array(logits, dtype=np.float64)
    observed = np.array(probabilities, dtype=np.float64)
    exponentials = np.exp(stored - stored.max())
    reference = exponentials / exponentials.sum()
    _require(bool(np.isfinite(reference).all())
             and bool(((observed >= 0.0) & (observed <= 1.0)).all())
             and bool((np.abs(observed - reference) <= TOLERANCE).all())
             and bool(abs(observed.sum() - 1.0) <= TOLERANCE),
             "prediction_values", identifier)


# --- PC2 program -----------------------------------------------------------

def _git(root, *arguments):
    try:
        return subprocess.run(["git", "--no-optional-locks", "-C", str(root), *arguments],
                              check=True, capture_output=True).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        raise BaselineStop("project_state", error=type(exc).__name__) from exc


def verify_project(root, own_bytes):
    """The program must be the committed one at the recorded project HEAD."""
    head = _git(root, "rev-parse", "HEAD").decode("ascii").strip()
    _require(_git(root, "show", f"{head}:{Path(__file__).name}") == own_bytes,
             "project_state")
    return head


def verify_output_directory(root, output):
    _require(output.is_absolute() and output == output.resolve() and not output.exists()
             and output.parent.is_dir() and not output.is_relative_to(root.resolve()),
             "output_directory")


def read_sources(root):
    raw = {}
    for relative, expected in SOURCES.items():
        try:
            raw[relative] = (root / relative).read_bytes()
        except OSError as exc:
            raise BaselineStop("source_identity", relative, type(exc).__name__) from exc
        _require(sha256_bytes(raw[relative]) == expected, "source_identity", relative)
    return raw


def load_r23(raw, path):
    """Execute the verified R23 bytes; the file is not reopened."""
    name = "c1_j13_runner_v4"
    module = types.ModuleType(name)
    module.__file__ = str(path)
    sys.modules[name] = module
    exec(compile(raw, str(path), "exec"), module.__dict__)
    return module


def observe_environment(np):
    """Same nine observations as the frozen environment capture script."""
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


def verify_environment(environment, table):
    expected = {item["field"]: item["expected"]
                for item in table["active_environment"]["bindings"]}
    _require(len(expected) == 9 and set(environment) == set(expected),
             "environment_identity")
    for field, value in expected.items():
        _require(_same(environment[field], value), "environment_identity", field)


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


def parse_rows(raw, keys, identifier, expected_rows, code):
    """Parse JSON Lines split only on LF, so text is kept exactly as stored."""
    lines = raw.split(b"\n")
    _require(lines.pop() == b"", code)
    rows = [json.loads(line) for line in lines]
    _require(len(rows) == expected_rows, code)
    for row in rows:
        _require(type(row) is dict and set(row) == set(keys), code)
        _require(all(type(value) is str for key, value in row.items()
                     if key != identifier), code)
    _require(len({row[identifier] for row in rows}) == expected_rows, code)
    return rows


def encode_development(tokenizer, raw, lengths_report):
    rows = parse_rows(raw, ("row_id", "hypothesis", "premise", "source"), "row_id",
                      DEV_ROWS, "development_encoding")
    _require(all(type(row["row_id"]) is int for row in rows), "development_encoding")
    rows.sort(key=lambda row: row["row_id"])
    encoded = [(row["row_id"], encode_pair(tokenizer, row["premise"], row["hypothesis"]))
               for row in rows]
    lengths = [len(item["input_ids"]) for _, item in encoded]
    expected = lengths_report["lengths"]
    _require(min(lengths) == expected["min"] and max(lengths) == expected["max"]
             and sum(length > MAX_TOKENS for length in lengths) == expected["rows_over_512"],
             "development_encoding")
    return encoded


def run_pass(np, torch, model, encoded):
    set_seed(np, torch)
    return [predict(np, torch, model, item, identifier) for identifier, item in encoded]


def compare_passes(first, second):
    """Aggregates only. Development predictions are never written or printed."""
    rows = len(first)
    _require(rows == len(second) == DEV_ROWS, "unexpected_error")
    pairs = list(zip(first, second))
    identical = sum(a["predicted_label"] == b["predicted_label"] for a, b in pairs)
    return {
        "rows": rows,
        "passes": 2,
        "identical_labels": identical,
        "identical_label_percent": 100.0 * identical / rows,
        "max_abs_logit_difference": max(
            abs(x - y) for a, b in pairs for x, y in zip(a["logits"], b["logits"])),
        "rows_with_identical_logits": sum(a["logits"] == b["logits"] for a, b in pairs),
        "ties_pass_1": sum(item["tie"] for item in first),
        "ties_pass_2": sum(item["tie"] for item in second),
    }


def write_new(path, data):
    """Verify a temporary file, then publish it by renaming as the last act.

    On Windows, the only platform accepted by verify_environment, os.rename
    fails if the final name exists.
    """
    partial = path.with_name(path.name + ".partial")
    try:
        with open(partial, "xb") as handle:
            _require(handle.write(data) == len(data), "report_write", path.name)
            handle.flush()
            os.fsync(handle.fileno())
        _require(partial.read_bytes() == data, "report_write", path.name)
        os.rename(partial, path)
    except OSError as exc:
        raise BaselineStop("report_write", path.name, type(exc).__name__) from exc


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def run_pc2(root, output):
    """Run every check, publish the report as the last act and return its summary."""
    started = utc_now()
    own_bytes = Path(__file__).read_bytes()
    head = verify_project(root, own_bytes)
    verify_output_directory(root, output)
    raw = read_sources(root)
    table = json.loads(raw[TABLE])
    r23 = load_r23(raw[R23], root / R23)

    import numpy as np
    environment = observe_environment(np)
    verify_environment(environment, table)

    set_offline()
    import torch
    import transformers
    configure_backend(torch)
    runtime = observe_runtime(r23, torch)
    verify_runtime(runtime, table)

    snapshot = locate_snapshot()
    tokenizer, _ = load_tokenizer_and_config(transformers, snapshot)
    development = encode_development(tokenizer, raw[DEV_INPUT], json.loads(raw[LENGTHS]))
    pairs = parse_rows(raw[PAIRS], ("case_id", "premise", "hypothesis", "expected_label"),
                       "case_id", 6, "source_identity")
    encoded_pairs = [(pair["case_id"],
                      encode_pair(tokenizer, pair["premise"], pair["hypothesis"]))
                     for pair in pairs]
    for case_id, item in encoded_pairs:
        _require(len(item["input_ids"]) <= MAX_TOKENS, "input_encoding", case_id)

    model, unexpected = load_model(torch, transformers, snapshot)
    configuration = effective_configuration(torch, tokenizer, model, unexpected, runtime)

    first = run_pass(np, torch, model, development)
    second = run_pass(np, torch, model, development)
    diagnostics = run_pass(np, torch, model, encoded_pairs)

    lengths = [len(item["input_ids"]) for _, item in development]
    comparison = compare_passes(first, second)
    comparison.update(min_tokens=min(lengths), max_tokens=max(lengths),
                      rows_over_512=sum(length > MAX_TOKENS for length in lengths))
    synthetic = [{"case_id": pair["case_id"], "expected_label": pair["expected_label"],
                  "as_expected": result["predicted_label"] == pair["expected_label"],
                  **result} for pair, result in zip(pairs, diagnostics)]
    limitations = []
    if comparison["identical_labels"] != comparison["rows"]:
        limitations.append("label_mismatch_between_passes")
    if not all(item["as_expected"] for item in synthetic):
        limitations.append("unexpected_synthetic_label")

    producer = sha256_bytes(own_bytes)
    reference = report_bytes({
        "report_type": "c1_nli_encoding_reference",
        "schema_version": 1,
        "repo_id": REPO_ID,
        "revision": REVISION,
        "development_input_sha256": SOURCES[DEV_INPUT],
        "producer_sha256": producer,
        "encoding": {"pair_order": ["premise", "hypothesis"], "add_special_tokens": True,
                     "truncation": False, "padding": False,
                     "hash_input": "compact_json_input_ids_utf8_no_lf"},
        "rows": [{"row_id": row_id, "input_token_count": len(item["input_ids"]),
                  "encoded_input_sha256": encoded_input_sha256(item["input_ids"])}
                 for row_id, item in development[:REFERENCE_ROWS]],
    })
    report = report_bytes({
        "report_type": "c1_nli_baseline_technical_report",
        "schema_version": 1,
        "status": "passed",
        "project_head": head,
        "producer_sha256": producer,
        "started_utc": started,
        "finished_utc": utc_now(),
        "sources": [{"path": path, "sha256": digest} for path, digest in SOURCES.items()],
        "encoding_reference_sha256": sha256_bytes(reference),
        "environment": {**environment, "windows_full_build": windows_full_build()},
        "effective_configuration": configuration,
        "effective_configuration_sha256": configuration_sha256(configuration),
        "development": comparison,
        "synthetic_pairs": synthetic,
        "limitations": limitations,
        "gold_accessed": False,
        "test_accessed": False,
    })
    try:
        output.mkdir()
    except OSError as exc:
        raise BaselineStop("output_directory", error=type(exc).__name__) from exc
    summary = "\n".join((
        "PASS: technical checks completed",
        f"{sha256_bytes(reference)}  {ENCODING_FILE}",
        f"{sha256_bytes(report)}  {REPORT_FILE}",
        "limitations: " + (", ".join(limitations) or "none")))
    write_new(output / ENCODING_FILE, reference)
    write_new(output / REPORT_FILE, report)
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        _require(sys.flags.isolated == 1, "isolated_python_required")
        summary = run_pc2(args.project_root, args.output_dir)
    except BaselineStop as stop:
        detail = "".join(f" [{item}]" for item in (stop.identifier, stop.error)
                         if item is not None)
        print(f"STOP: {stop.code}{detail}")
        return 2
    except (Exception, KeyboardInterrupt) as exc:
        print(f"STOP: unexpected_error [{type(exc).__name__}]")
        return 2
    # The report is published: a console failure can no longer change the outcome.
    with contextlib.suppress(Exception, KeyboardInterrupt):
        print(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
