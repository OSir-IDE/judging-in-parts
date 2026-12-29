#!/usr/bin/env python3
"""C1 J13 runner v2.

Protocol implementation only. The frozen pre-runner checkpoint is 434833c.

Modes:
  --dry-run
      Tokenizer/config-only validation. Loads no model weights and performs no generation.

  --generate-dev-qwen
      Label-free development generation for the frozen first development model only
      (Qwen/Qwen2.5-7B-Instruct). Requires a successful dry-run report produced by
      this exact runner source.

This source intentionally contains no path to locked test material.
"""

from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import importlib.metadata
import json
import os
import platform
import random
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable


PROTOCOL_CHECKPOINT = "434833c"
MANIFEST_V3_SHA256 = "a507c095262d64f823d6a316ec23b69b465f884351a1c962920fcca0c7e76775"
MANIFEST_SPEC_V3_SHA256 = "25ce06e5805301d69e190eaf0094e923ab36b645718dd0eb65e9d74345386edf"
J13_V1_TXT_SHA256 = "20e70e046cfc5337af2d0d1a1862f250d7ca85885169f24fbdb1b6efd0803e4a"
J13_V1_JSON_SHA256 = "9eb1a57e59866d05e6d4ca5ff5f4dbe516a4d80dd20738fde8d0c1b9aeccdc8f"
J13_V2_TXT_SHA256 = "2fc45c7cba7915f4a7b8ed2870eb120f0ac98d70b896e9d471412fa1c2322fde"
J13_V2_JSON_SHA256 = "760026ca003cb0ac8f38e26c4b89b0c2820891bb2f4bfa6692377fa426049286"
FAILED_DRY_RUN_AUDIT_SHA256 = "d406d8bef5ca96155b601c55db2a5ca63b1246e8eb519f9c915b6f3475ddbd57"
J8_POLICY_SHA256 = "e639f76e60c3cb67b846c4c93db37664b95955d7a1237d1de7a8fb62c5e0b146"
J8_SPEC_SHA256 = "2f7b12f6dec89bff7e87f534e9b8ccb13598c6f2ea28a7691a71d22d8ef2dc27"
J11_POLICY_SHA256 = "26e45a6a1746aca0f4d21aa0040d83f9f687d1b7778d29a5bf68f315b18f02fe"
D_RULE_SHA256 = "c98d69d7a542e9c77c5a5dcc34193ef1c612837d21a86723e7569694d8a72000"
DEV_INPUT_SHA256 = "cd2dbc669cf3da4ae3d53cd9d4f4fb6420e3c81cc6953d3f8cfdefae0c02b551"

PROMPT_HASHES = {
    "H-base": "7c59116a8422879eec805d8f6bf523f13d9a382b44f748fd37027c1c7a2ee3a6",
    "H-direct": "15244849e2062e091957f3d43bada2cde5d33e7c16ef5841a8afef3d4b7f47a2",
    "H-matched": "524de3078d7033f04b91b6e79f6aaeda30349b67e8577f0bd3da6f31257475ab",
    "D-matched": "345abc4636b3febd439f2c86fdc08d2f114a7600bf4511b1828aacb0ad591fc4",
}

CONDITIONS = ["H-base", "H-direct", "H-matched", "D-matched"]
ALLOWED_LABELS = {"ambiguous", "neutral", "contradiction", "entailment"}
REFERENCE_STATUS = {"determinate", "indeterminate"}
RELATION_VALUES = {"supports", "contradicts", "neither", "not_applicable"}
RESOLUTION_VALUES = {"yes", "no", "not_applicable"}
PLACEHOLDERS = ("{premise}", "{hypothesis}")
QWEN_ID = "qwen2.5_7b_instruct"
EXPECTED_DEV_ROWS = 282
SEED = 20260928
MAX_NEW_TOKENS = 256


class ProtocolError(RuntimeError):
    pass


class PairsObject(list):
    """Marker type preserving JSON object key order and duplicates."""


@dataclass(frozen=True)
class FrozenState:
    root: Path
    manifest: dict[str, Any]
    j13: dict[str, Any]
    j13_v2: dict[str, Any]
    j8: dict[str, Any]
    j11: dict[str, Any]
    models: dict[str, dict[str, Any]]
    truth_rows: list[dict[str, str]]
    truth_lookup: dict[tuple[str, str, str], dict[str, str]]


def stop(message: str) -> None:
    raise ProtocolError(message)


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def read_json(path: Path) -> dict[str, Any]:
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        stop(f"Cannot parse JSON {path}: {exc}")
    if not isinstance(obj, dict):
        stop(f"Expected top-level JSON object: {path}")
    return obj


def require(condition: bool, message: str) -> None:
    if not condition:
        stop(message)


def require_equal(actual: Any, expected: Any, name: str) -> None:
    if actual != expected:
        stop(f"{name} mismatch: expected {expected!r}, got {actual!r}")


def runner_sha256() -> str:
    return sha256_file(Path(__file__).resolve())


def git_repo_root(start: Path) -> Path:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--show-toplevel"], cwd=start, text=True
        ).strip()
    except Exception as exc:
        stop(f"Cannot resolve Git repository root: {exc}")
    return Path(out).resolve()


def verify_protocol_checkpoint_is_ancestor(root: Path) -> None:
    result = subprocess.run(
        ["git", "merge-base", "--is-ancestor", PROTOCOL_CHECKPOINT, "HEAD"],
        cwd=root,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    require(
        result.returncode == 0,
        f"Frozen pre-runner checkpoint {PROTOCOL_CHECKPOINT} is not an ancestor of HEAD.",
    )


def verify_runner_is_tracked_and_clean(root: Path) -> None:
    runner = Path(__file__).resolve()
    try:
        rel = runner.relative_to(root).as_posix()
    except ValueError:
        stop("Runner is outside the Git repository root.")

    tracked = subprocess.run(
        ["git", "ls-files", "--error-unmatch", "--", rel],
        cwd=root,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    require(tracked.returncode == 0, "Runner must be committed/tracked before execution.")

    unstaged = subprocess.run(
        ["git", "diff", "--quiet", "--", rel],
        cwd=root,
    )
    require(unstaged.returncode == 0, "Runner has unstaged changes; commit the reviewed source before execution.")

    staged = subprocess.run(
        ["git", "diff", "--cached", "--quiet", "--", rel],
        cwd=root,
    )
    require(staged.returncode == 0, "Runner has staged but uncommitted changes; commit the reviewed source before execution.")

def verify_exact_hash(path: Path, expected: str, label: str) -> None:
    require(path.exists(), f"Missing {label}: {path}")
    actual = sha256_file(path)
    require_equal(actual, expected, f"SHA-256 for {label}")


def normalize_eos(value: Any) -> list[int]:
    if isinstance(value, bool):
        stop("Boolean EOS token ID is invalid.")
    if isinstance(value, int):
        return [value]
    if isinstance(value, list) and value and all(isinstance(x, int) and not isinstance(x, bool) for x in value):
        return list(value)
    stop(f"Invalid native EOS representation: {value!r}")


def load_truth_table(path: Path) -> tuple[list[dict[str, str]], dict[tuple[str, str, str], dict[str, str]]]:
    expected_header = [
        "reference_status",
        "relation_if_reference_is_determinate",
        "relevant_under_some_plausible_resolution",
        "active_field",
        "inactive_field",
        "inactive_field_compliant",
        "d_rule",
        "d_rule_valid",
    ]
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        require_equal(reader.fieldnames, expected_header, "D-rule truth-table header")
        rows = list(reader)

    require_equal(len(rows), 24, "D-rule truth-table row count")
    lookup: dict[tuple[str, str, str], dict[str, str]] = {}
    valid_count = 0
    invalid_count = 0
    for row in rows:
        key = (
            row["reference_status"],
            row["relation_if_reference_is_determinate"],
            row["relevant_under_some_plausible_resolution"],
        )
        require(key not in lookup, f"Duplicate D-rule truth-table key: {key}")
        lookup[key] = row
        require(row["d_rule_valid"] in {"true", "false"}, f"Bad d_rule_valid: {row}")
        if row["d_rule_valid"] == "true":
            valid_count += 1
        else:
            invalid_count += 1
    require_equal(valid_count, 17, "D-rule valid-combination count")
    require_equal(invalid_count, 7, "D-rule invalid-combination count")
    return rows, lookup


def verify_frozen_state(root: Path) -> FrozenState:
    verify_protocol_checkpoint_is_ancestor(root)

    proto = root / "protocol"
    manifest_path = proto / "j12_prompt_protocol_manifest_v3.json"
    manifest_spec_path = proto / "j12_prompt_protocol_manifest_spec_v3.txt"
    j13_v1_txt = proto / "j13_preexecution_policy_v1.txt"
    j13_v1_json = proto / "j13_preexecution_policy_v1.json"
    j13_v2_txt = proto / "j13_preexecution_policy_v2.txt"
    j13_v2_json = proto / "j13_preexecution_policy_v2.json"
    j8_json = proto / "j8_common_backend_policy_v1.json"
    j8_txt = proto / "j8_execution_backend_spec_v1.txt"
    j11_json = proto / "j11_primary_model_set_backend_policy_v2.json"
    d_rule = proto / "d_rule_truth_table_v1.csv"
    dev_input = root / "data" / "refnli_c1" / "refnli_dev_inputs.jsonl"
    failed_audit = root / "audit" / "c1_j13_dry_run_v1_failed_report.json"

    verify_exact_hash(manifest_path, MANIFEST_V3_SHA256, "J12 manifest v3")
    verify_exact_hash(manifest_spec_path, MANIFEST_SPEC_V3_SHA256, "J12 manifest spec v3")
    verify_exact_hash(j13_v1_txt, J13_V1_TXT_SHA256, "J13 v1 authoritative TXT")
    verify_exact_hash(j13_v1_json, J13_V1_JSON_SHA256, "J13 v1 JSON subset")
    verify_exact_hash(j13_v2_txt, J13_V2_TXT_SHA256, "J13 v2 authoritative TXT")
    verify_exact_hash(j13_v2_json, J13_V2_JSON_SHA256, "J13 v2 JSON subset")
    verify_exact_hash(j8_json, J8_POLICY_SHA256, "J8 common backend policy")
    verify_exact_hash(j8_txt, J8_SPEC_SHA256, "J8 execution/backend spec")
    verify_exact_hash(j11_json, J11_POLICY_SHA256, "J11 final model/backend policy")
    verify_exact_hash(d_rule, D_RULE_SHA256, "J6 D-rule truth table")
    verify_exact_hash(dev_input, DEV_INPUT_SHA256, "safe development input")
    verify_exact_hash(failed_audit, FAILED_DRY_RUN_AUDIT_SHA256, "preserved failed dry-run audit")

    manifest = read_json(manifest_path)
    require_equal(manifest.get("version"), 3, "J12 manifest version")
    require_equal(
        manifest.get("protocol_parent_git_commit", {}).get("short"),
        "8ddaa11",
        "J12 v3 parent checkpoint",
    )

    active = manifest.get("preexecution_addendum", {})
    require_equal(
        active.get("authoritative_policy", {}).get("path"),
        "protocol/j13_preexecution_policy_v2.txt",
        "active J13 authoritative policy path",
    )
    require_equal(
        active.get("authoritative_policy", {}).get("sha256"),
        J13_V2_TXT_SHA256,
        "active J13 authoritative policy hash",
    )
    require_equal(
        active.get("machine_readable_subset", {}).get("path"),
        "protocol/j13_preexecution_policy_v2.json",
        "active J13 JSON policy path",
    )
    require_equal(
        active.get("machine_readable_subset", {}).get("sha256"),
        J13_V2_JSON_SHA256,
        "active J13 JSON policy hash",
    )
    key_semantics = active.get("key_execution_semantics", {})
    require_equal(key_semantics.get("eos_basis"), "effective_eos_token_ids", "active EOS basis")
    require_equal(
        key_semantics.get("terminal_eos_removal"),
        "remove exactly one final token iff it belongs to effective_eos_token_ids",
        "active terminal-EOS removal rule",
    )

    test_safety = manifest.get("test_safety", {})
    require(test_safety.get("test_content_read_by_J12_v3") is False, "J12 v3 test-content safety flag must be false.")
    require(test_safety.get("gold_labels_read_by_J12_v3") is False, "J12 v3 gold-label safety flag must be false.")
    require(test_safety.get("model_generation_performed_by_J12_v3") is False, "J12 v3 generation safety flag must be false.")

    audit = manifest.get("preoutput_audit", {}).get("first_runner_v1_model_free_dry_run", {})
    require_equal(audit.get("sha256"), FAILED_DRY_RUN_AUDIT_SHA256, "manifest failed-audit hash")
    require(audit.get("model_weights_loaded") is False, "Failed dry-run audit must record no model weights loaded.")
    require(audit.get("generation_performed") is False, "Failed dry-run audit must record no generation.")
    require(audit.get("c1_model_output_generated") is False, "Failed dry-run audit must record no C1 output.")

    frozen_files = manifest.get("frozen_files")
    require(isinstance(frozen_files, dict) and frozen_files, "J12 v3 frozen_files is missing.")
    required_new_frozen = {
        "protocol/j12_prompt_protocol_manifest_v2.json",
        "protocol/j12_prompt_protocol_manifest_spec_v2.txt",
        "protocol/j13_preexecution_policy_v2.txt",
        "protocol/j13_preexecution_policy_v2.json",
        "audit/c1_j13_dry_run_v1_failed_report.json",
    }
    require(required_new_frozen.issubset(frozen_files), "J12 v3 frozen_files is missing one or more v3 lineage/audit artifacts.")
    for rel, metadata in frozen_files.items():
        require(isinstance(rel, str) and rel, "Malformed frozen-file path.")
        rel_path = Path(rel)
        require(not rel_path.is_absolute() and ".." not in rel_path.parts, f"Unsafe frozen-file path: {rel}")
        require(isinstance(metadata, dict) and "sha256" in metadata, f"Malformed frozen-file metadata: {rel}")
        path = root / rel_path
        require(path.exists(), f"Frozen artifact missing: {path}")
        require_equal(sha256_file(path), metadata["sha256"], f"Frozen artifact {rel}")
        if "bytes" in metadata:
            require_equal(len(path.read_bytes()), metadata["bytes"], f"Frozen artifact byte count {rel}")

    templates = manifest.get("assembled_user_prompt_templates", {})
    require_equal(list(templates.keys()), CONDITIONS, "J12 prompt-condition order")
    for condition, expected_hash in PROMPT_HASHES.items():
        record = templates.get(condition, {})
        require_equal(record.get("sha256"), expected_hash, f"Manifest prompt hash {condition}")
        path = root / record["path"]
        verify_exact_hash(path, expected_hash, f"prompt template {condition}")

    # J13 v1 remains the inherited source for unchanged BOS/turn-ending/dry-run rules.
    j13 = read_json(j13_v1_json)
    authority_v1 = j13.get("authority", {})
    require(authority_v1.get("txt_is_authoritative") is True, "J13 v1 TXT authority flag missing.")
    require(authority_v1.get("json_is_machine_readable_subset") is True, "J13 v1 JSON subset flag missing.")
    require_equal(authority_v1.get("divergence_action"), "stop_until_reconciled", "J13 v1 divergence action")
    require(j13.get("fail_closed") is True, "J13 v1 fail_closed must be true.")
    require_equal(j13.get("dry_run", {}).get("expected_dev_rows"), EXPECTED_DEV_ROWS, "J13 expected dev rows")
    require_equal(j13.get("dry_run", {}).get("tokenization", {}).get("add_special_tokens"), False, "J13 add_special_tokens")
    require_equal(j13.get("dry_run", {}).get("tokenization", {}).get("truncation"), False, "J13 truncation")
    require_equal(j13.get("finish_reason", {}).get("allowed"), ["eos", "max_new_tokens", "other"], "J13 finish_reason vocabulary")

    j13_v2 = read_json(j13_v2_json)
    require_equal(j13_v2.get("version"), 2, "J13 v2 policy version")
    authority_v2 = j13_v2.get("authority", {})
    require(authority_v2.get("txt_is_authoritative") is True, "J13 v2 TXT authority flag missing.")
    require(authority_v2.get("json_is_machine_readable_subset") is True, "J13 v2 JSON subset flag missing.")
    require_equal(authority_v2.get("divergence_action"), "stop_until_reconciled", "J13 v2 divergence action")
    require_equal(active.get("authority_rule"), authority_v2, "manifest/J13-v2 authority relationship")

    manifest_amendment = manifest.get("j13_v2_execution_amendment", {})
    require_equal(
        manifest_amendment.get("effective_eos_by_model"),
        j13_v2.get("effective_eos_by_model"),
        "manifest/J13-v2 effective EOS map",
    )
    require_equal(manifest_amendment.get("guardrails"), j13_v2.get("guardrails"), "manifest/J13-v2 guardrails")
    require_equal(
        manifest_amendment.get("generation_config_enforcement"),
        j13_v2.get("generation_config_enforcement"),
        "manifest/J13-v2 GenerationConfig enforcement",
    )
    require_equal(
        manifest_amendment.get("decoding_finish_reason"),
        j13_v2.get("decoding_finish_reason"),
        "manifest/J13-v2 decoding/finish semantics",
    )
    gemma_exception = manifest_amendment.get("j8_native_eos_exact_copy_exception", {})
    require_equal(gemma_exception.get("scope"), "gemma2_9b_it_only", "Gemma EOS exception scope")
    require_equal(gemma_exception.get("native_eos_token_ids"), [1], "Gemma native EOS provenance")
    require_equal(gemma_exception.get("effective_eos_token_ids"), [1, 107], "Gemma effective EOS")
    require_equal(gemma_exception.get("effective_pad_token_id"), 0, "Gemma effective pad")
    require_equal(gemma_exception.get("only_permitted_added_eos_token_id"), 107, "Gemma permitted EOS addition")

    j8 = read_json(j8_json)
    require_equal(j8.get("version"), 1, "J8 policy version")
    require_equal(j8["generation"]["max_new_tokens"], MAX_NEW_TOKENS, "J8 max_new_tokens")
    require_equal(j8["generation"]["do_sample"], False, "J8 do_sample")
    require_equal(j8["generation"]["num_beams"], 1, "J8 num_beams")
    require_equal(j8["generation"]["num_return_sequences"], 1, "J8 num_return_sequences")
    require_equal(j8["generation"]["repetition_penalty"], 1.0, "J8 repetition_penalty")
    require_equal(j8["generation"]["use_cache"], True, "J8 use_cache")
    require_equal(j8["runtime"]["batch_size"], 1, "J8 batch size")
    require_equal(j8["runtime"]["seed"], SEED, "J8 seed")
    require_equal(j8["runtime"]["cuda_matmul_allow_tf32"], False, "J8 CUDA TF32")
    require_equal(j8["runtime"]["cudnn_allow_tf32"], False, "J8 cuDNN TF32")
    require_equal(j8["quantization"]["load_in_4bit"], True, "J8 load_in_4bit")
    require_equal(j8["quantization"]["bnb_4bit_quant_type"], "nf4", "J8 quant type")
    require_equal(j8["quantization"]["bnb_4bit_compute_dtype"], "torch.bfloat16", "J8 bnb compute dtype")
    require_equal(j8["quantization"]["bnb_4bit_quant_storage"], "torch.uint8", "J8 bnb quant storage")
    require_equal(j8["quantization"]["non_quantized_module_dtype"], "torch.bfloat16", "J8 non-quantized dtype")
    require_equal(j8["quantization"]["device_map"], {"": 0}, "J8 device map")
    require(j8["quantization"]["cpu_offload"] is False, "J8 CPU offload must be false.")
    require(j8["quantization"]["silent_precision_fallback"] is False, "J8 silent precision fallback must be false.")

    j11 = read_json(j11_json)
    require_equal(j11.get("version"), 2, "J11 policy version")
    family = j11.get("primary_model_family", {})
    require_equal(family.get("M"), 4, "J11 model-family size")
    model_list = family.get("models")
    require(isinstance(model_list, list) and len(model_list) == 4, "J11 model list must contain four models.")
    models = {m["id"]: m for m in model_list}
    require_equal(list(models.keys()), family["order"], "J11 model order")

    # Verify the normalized native/effective EOS relationship for every primary model.
    eos_map = j13_v2.get("effective_eos_by_model", {})
    require_equal(list(eos_map.keys()), family["order"], "J13 v2 EOS model order")
    for model_id in family["order"]:
        info = models[model_id]
        native = normalize_eos(native_eos_exact(info))
        record = eos_map[model_id]
        require_equal(record.get("native"), native, f"J13 v2 native EOS {model_id}")
        effective = record.get("effective")
        require(isinstance(effective, list) and effective and all(isinstance(x, int) and not isinstance(x, bool) for x in effective), f"Bad effective EOS list for {model_id}")
        require_equal(len(effective), len(set(effective)), f"Duplicate effective EOS ID for {model_id}")
        if record.get("must_be_identical") is True:
            require_equal(effective, native, f"native/effective EOS identity {model_id}")
        elif model_id == "gemma2_9b_it":
            require_equal(native, [1], "Gemma native EOS")
            require_equal(effective, [1, 107], "Gemma effective EOS")
        else:
            stop(f"Unexpected native/effective EOS exception for {model_id}")

    truth_rows, truth_lookup = load_truth_table(d_rule)

    return FrozenState(
        root=root,
        manifest=manifest,
        j13=j13,
        j13_v2=j13_v2,
        j8=j8,
        j11=j11,
        models=models,
        truth_rows=truth_rows,
        truth_lookup=truth_lookup,
    )

def load_dev_rows(state: FrozenState) -> list[dict[str, Any]]:
    path = state.root / "data" / "refnli_c1" / "refnli_dev_inputs.jsonl"
    expected_keys = {"row_id", "hypothesis", "premise", "source"}
    rows: list[dict[str, Any]] = []
    seen: set[int] = set()
    with path.open("r", encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            try:
                row = json.loads(line)
            except Exception as exc:
                stop(f"Invalid dev JSONL at line {lineno}: {exc}")
            require(isinstance(row, dict), f"Dev row {lineno} is not an object.")
            require_equal(set(row.keys()), expected_keys, f"Dev row {lineno} field set")
            rid = row["row_id"]
            require(isinstance(rid, int) and not isinstance(rid, bool), f"row_id must be int at line {lineno}")
            require(rid not in seen, f"Duplicate dev row_id: {rid}")
            seen.add(rid)
            for field in ("hypothesis", "premise", "source"):
                require(isinstance(row[field], str), f"{field} must be a string for row_id={rid}")
            for token in PLACEHOLDERS:
                require(token not in row["premise"], f"Literal placeholder {token} in premise row_id={rid}")
                require(token not in row["hypothesis"], f"Literal placeholder {token} in hypothesis row_id={rid}")
            rows.append(row)
    require_equal(len(rows), EXPECTED_DEV_ROWS, "development row count")
    return sorted(rows, key=lambda r: r["row_id"])


def prompt_template_text(state: FrozenState, condition: str) -> str:
    require(condition in CONDITIONS, f"Unknown condition: {condition}")
    record = state.manifest["assembled_user_prompt_templates"][condition]
    text = (state.root / record["path"]).read_text(encoding="utf-8")
    require_equal(text.count("{premise}"), 1, f"{condition} premise placeholder count")
    require_equal(text.count("{hypothesis}"), 1, f"{condition} hypothesis placeholder count")
    return text


def substitute_prompt(template: str, row: dict[str, Any]) -> str:
    for token in PLACEHOLDERS:
        require(token not in row["premise"], f"Literal placeholder {token} in premise row_id={row['row_id']}")
        require(token not in row["hypothesis"], f"Literal placeholder {token} in hypothesis row_id={row['row_id']}")
    require_equal(template.count("{premise}"), 1, "premise placeholder count before substitution")
    require_equal(template.count("{hypothesis}"), 1, "hypothesis placeholder count before substitution")
    out = template.replace("{premise}", row["premise"])
    out = out.replace("{hypothesis}", row["hypothesis"])
    require("{premise}" not in out and "{hypothesis}" not in out, f"Placeholder remained after substitution row_id={row['row_id']}")
    return out


def json_object_pairs_hook(pairs: list[tuple[str, Any]]) -> PairsObject:
    return PairsObject(pairs)


def pair_values(obj: PairsObject, key: str) -> list[Any]:
    return [v for k, v in obj if k == key]


def pair_positions(obj: PairsObject, key: str) -> list[int]:
    return [i for i, (k, _v) in enumerate(obj) if k == key]


def strip_allowed_fence(raw_generated_text: str) -> tuple[str, bool, str]:
    stripped = raw_generated_text.strip()
    lines = stripped.split("\n")
    if len(lines) >= 2 and lines[0] in {"```json", "```"} and lines[-1] == "```":
        return "\n".join(lines[1:-1]), True, stripped
    return stripped, False, stripped


def parse_output(condition: str, raw_generated_text: str, truth_lookup: dict[tuple[str, str, str], dict[str, str]]) -> dict[str, Any]:
    require(condition in CONDITIONS, f"Unknown parse condition: {condition}")
    candidate, fence_stripped, stripped_output = strip_allowed_fence(raw_generated_text)

    parsed: Any = None
    parse_error: str | None = None
    top_level_object = False
    try:
        parsed = json.loads(candidate, object_pairs_hook=json_object_pairs_hook)
        top_level_object = isinstance(parsed, PairsObject)
    except Exception as exc:
        parse_error = f"{exc.__class__.__name__}: {exc}"

    result: dict[str, Any] = {
        "fence_stripped": fence_stripped,
        "stripped_output": stripped_output,
        "normalized_candidate": candidate,
        "json_parse_success": parse_error is None,
        "json_parse_error": parse_error,
        "top_level_object": top_level_object,
        "prediction_valid": False,
        "label": None,
        "schema_compliant": False,
        "assessment_sentence_count": None,
        "assessment_within_two_sentences": None,
        "h_manipulation_applied": None,
        "d_rule_evaluable": None,
        "d_rule": None,
        "d_rule_valid": None,
        "d_manipulation_applied": None,
        "inactive_field_compliance": None,
    }

    if not top_level_object:
        if condition == "H-matched":
            result["h_manipulation_applied"] = False
        if condition == "D-matched":
            result["d_rule_evaluable"] = False
            result["d_manipulation_applied"] = False
        return result

    obj: PairsObject = parsed
    label_values = pair_values(obj, "label")
    if len(label_values) == 1 and isinstance(label_values[0], str) and label_values[0] in ALLOWED_LABELS:
        result["prediction_valid"] = True
        result["label"] = label_values[0]

    expected_keys = {
        "H-base": ["label"],
        "H-direct": ["label"],
        "H-matched": ["assessment", "label"],
        "D-matched": [
            "reference_status",
            "relation_if_reference_is_determinate",
            "relevant_under_some_plausible_resolution",
            "label",
        ],
    }[condition]
    actual_keys = [k for k, _ in obj]
    schema_ok = actual_keys == expected_keys

    if schema_ok:
        values = {k: v for k, v in obj}
        if condition in {"H-base", "H-direct"}:
            schema_ok = isinstance(values["label"], str) and values["label"] in ALLOWED_LABELS
        elif condition == "H-matched":
            schema_ok = (
                isinstance(values["assessment"], str)
                and isinstance(values["label"], str)
                and values["label"] in ALLOWED_LABELS
            )
        else:
            schema_ok = (
                isinstance(values["reference_status"], str)
                and values["reference_status"] in REFERENCE_STATUS
                and isinstance(values["relation_if_reference_is_determinate"], str)
                and values["relation_if_reference_is_determinate"] in RELATION_VALUES
                and isinstance(values["relevant_under_some_plausible_resolution"], str)
                and values["relevant_under_some_plausible_resolution"] in RESOLUTION_VALUES
                and isinstance(values["label"], str)
                and values["label"] in ALLOWED_LABELS
            )
    result["schema_compliant"] = bool(schema_ok)

    if condition == "H-matched":
        assessment_values = pair_values(obj, "assessment")
        label_positions = pair_positions(obj, "label")
        assessment_positions = pair_positions(obj, "assessment")
        unique_assessment_string = len(assessment_values) == 1 and isinstance(assessment_values[0], str)
        if unique_assessment_string:
            assessment = assessment_values[0]
            if assessment.strip():
                parts = re.split(r"(?<=[.!?])\s+", assessment.strip())
                count = len([p for p in parts if p.strip()])
            else:
                count = 0
            result["assessment_sentence_count"] = count
            result["assessment_within_two_sentences"] = count <= 2
        h_applied = (
            len(assessment_values) == 1
            and len(label_values) == 1
            and isinstance(assessment_values[0], str)
            and bool(assessment_values[0].strip())
            and len(assessment_positions) == 1
            and len(label_positions) == 1
            and assessment_positions[0] < label_positions[0]
        )
        result["h_manipulation_applied"] = h_applied

    if condition == "D-matched":
        intermediate = [
            ("reference_status", REFERENCE_STATUS),
            ("relation_if_reference_is_determinate", RELATION_VALUES),
            ("relevant_under_some_plausible_resolution", RESOLUTION_VALUES),
        ]
        d_evaluable = True
        vals: dict[str, str] = {}
        for key, vocabulary in intermediate:
            found = pair_values(obj, key)
            if len(found) != 1 or not isinstance(found[0], str) or found[0] not in vocabulary:
                d_evaluable = False
            else:
                vals[key] = found[0]
        result["d_rule_evaluable"] = d_evaluable

        if d_evaluable:
            key = (
                vals["reference_status"],
                vals["relation_if_reference_is_determinate"],
                vals["relevant_under_some_plausible_resolution"],
            )
            require(key in truth_lookup, f"Enum-valid D-rule combination missing from truth table: {key}")
            tr = truth_lookup[key]
            result["d_rule"] = tr["d_rule"]
            result["d_rule_valid"] = tr["d_rule_valid"] == "true"
            if vals["reference_status"] == "determinate":
                inactive_field = "relevant_under_some_plausible_resolution"
                compliant = vals[inactive_field] == "not_applicable"
            else:
                inactive_field = "relation_if_reference_is_determinate"
                compliant = vals[inactive_field] == "not_applicable"
            result["inactive_field_compliance"] = {
                "reference_status": vals["reference_status"],
                "inactive_field": inactive_field,
                "compliant": compliant,
            }

        label_positions = pair_positions(obj, "label")
        if d_evaluable and len(label_positions) == 1:
            label_pos = label_positions[0]
            all_before = all(
                len(pair_positions(obj, key)) == 1 and pair_positions(obj, key)[0] < label_pos
                for key, _vocab in intermediate
            )
            result["d_manipulation_applied"] = all_before
        else:
            result["d_manipulation_applied"] = False

    return result


def d_rule_expected_row_to_bool(row: dict[str, str]) -> bool:
    return row["d_rule_valid"] == "true"


def run_parser_tests(state: FrozenState) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []

    def check(name: str, condition: str, raw: str, expected: dict[str, Any]) -> None:
        actual = parse_output(condition, raw, state.truth_lookup)
        failures = []
        for key, value in expected.items():
            if actual.get(key) != value:
                failures.append(f"{key}: expected {value!r}, got {actual.get(key)!r}")
        results.append({"name": name, "passed": not failures, "failures": failures})

    valid = '{"label":"neutral"}'
    check("fence_json_valid", "H-base", f"```json\n{valid}\n```", {"fence_stripped": True, "prediction_valid": True, "schema_compliant": True})
    check("fence_plain_valid", "H-base", f"```\n{valid}\n```", {"fence_stripped": True, "prediction_valid": True, "schema_compliant": True})
    check("fence_uppercase_JSON_not_stripped", "H-base", f"```JSON\n{valid}\n```", {"fence_stripped": False, "prediction_valid": False})
    check("fence_followed_by_text_invalid", "H-base", f"```json\n{valid}\n```\nextra", {"prediction_valid": False})
    check("fence_preceded_by_text_invalid", "H-base", f"extra\n```json\n{valid}\n```", {"prediction_valid": False})

    check("json_empty_output", "H-base", "", {"prediction_valid": False})
    check("json_whitespace_only", "H-base", "   \n\t ", {"prediction_valid": False})
    check("json_text_before", "H-base", "before " + valid, {"prediction_valid": False})
    check("json_text_after", "H-base", valid + " after", {"prediction_valid": False})
    check("json_two_objects", "H-base", valid + valid, {"prediction_valid": False})
    check("json_top_level_array", "H-base", '[{"label":"neutral"}]', {"prediction_valid": False})
    check("json_trailing_comma", "H-base", '{"label":"neutral",}', {"prediction_valid": False})
    check("json_single_quotes", "H-base", "{'label':'neutral'}", {"prediction_valid": False})
    check("json_truncated", "H-base", '{"label":"neutral"', {"prediction_valid": False})

    check("label_capitalized", "H-base", '{"label":"Neutral"}', {"prediction_valid": False, "schema_compliant": False})
    check("label_trailing_space", "H-base", '{"label":"neutral "}', {"prediction_valid": False, "schema_compliant": False})
    check("label_null", "H-base", '{"label":null}', {"prediction_valid": False, "schema_compliant": False})
    check("label_number", "H-base", '{"label":1}', {"prediction_valid": False, "schema_compliant": False})
    check("label_nested_only", "H-base", '{"x":{"label":"neutral"}}', {"prediction_valid": False, "schema_compliant": False})
    check("label_duplicated_top_level", "H-base", '{"label":"neutral","label":"neutral"}', {"prediction_valid": False, "schema_compliant": False})

    check("schema_extra_key_hbase", "H-base", '{"label":"neutral","extra":1}', {"prediction_valid": True, "schema_compliant": False})
    check("schema_missing_expected_key_hbase", "H-base", '{"x":1}', {"prediction_valid": False, "schema_compliant": False})
    check("schema_wrong_key_order_hmatched", "H-matched", '{"label":"neutral","assessment":"A."}', {"prediction_valid": True, "schema_compliant": False, "h_manipulation_applied": False})
    check("schema_duplicate_nonlabel_key", "H-matched", '{"assessment":"A.","assessment":"B.","label":"neutral"}', {"prediction_valid": True, "schema_compliant": False, "h_manipulation_applied": False})

    check("h_missing_assessment", "H-matched", '{"label":"neutral"}', {"prediction_valid": True, "schema_compliant": False, "h_manipulation_applied": False})
    check("h_assessment_after_label", "H-matched", '{"label":"neutral","assessment":"A."}', {"h_manipulation_applied": False})
    check("h_assessment_empty", "H-matched", '{"assessment":"","label":"neutral"}', {"prediction_valid": True, "schema_compliant": True, "h_manipulation_applied": False, "assessment_sentence_count": 0, "assessment_within_two_sentences": True})
    check("h_assessment_whitespace", "H-matched", '{"assessment":"   ","label":"neutral"}', {"prediction_valid": True, "schema_compliant": True, "h_manipulation_applied": False, "assessment_sentence_count": 0, "assessment_within_two_sentences": True})
    check("h_assessment_nonstring", "H-matched", '{"assessment":1,"label":"neutral"}', {"prediction_valid": True, "schema_compliant": False, "h_manipulation_applied": False, "assessment_sentence_count": None})
    check("h_sentence_count_three", "H-matched", '{"assessment":"A. B. C.","label":"neutral"}', {"assessment_sentence_count": 3, "assessment_within_two_sentences": False, "h_manipulation_applied": True})
    check("h_sentence_count_one_no_final_punctuation", "H-matched", '{"assessment":"One sentence","label":"neutral"}', {"assessment_sentence_count": 1, "assessment_within_two_sentences": True, "h_manipulation_applied": True})

    check("d_missing_intermediate", "D-matched", '{"reference_status":"determinate","relation_if_reference_is_determinate":"supports","label":"entailment"}', {"prediction_valid": True, "schema_compliant": False, "d_rule_evaluable": False, "d_manipulation_applied": False})
    check("d_valid_intermediates_missing_label", "D-matched", '{"reference_status":"determinate","relation_if_reference_is_determinate":"supports","relevant_under_some_plausible_resolution":"not_applicable"}', {"prediction_valid": False, "schema_compliant": False, "d_rule_evaluable": True, "d_rule": "entailment", "d_rule_valid": True, "d_manipulation_applied": False})
    check("d_intermediate_after_label", "D-matched", '{"reference_status":"determinate","relation_if_reference_is_determinate":"supports","label":"entailment","relevant_under_some_plausible_resolution":"not_applicable"}', {"prediction_valid": True, "schema_compliant": False, "d_rule_evaluable": True, "d_manipulation_applied": False, "d_rule": "entailment"})
    check("d_oov_intermediate", "D-matched", '{"reference_status":"determinate","relation_if_reference_is_determinate":"supports","relevant_under_some_plausible_resolution":"maybe","label":"entailment"}', {"prediction_valid": True, "schema_compliant": False, "d_rule_evaluable": False, "d_manipulation_applied": False})
    check("d_duplicate_intermediate", "D-matched", '{"reference_status":"determinate","relation_if_reference_is_determinate":"supports","relation_if_reference_is_determinate":"supports","relevant_under_some_plausible_resolution":"not_applicable","label":"entailment"}', {"prediction_valid": True, "schema_compliant": False, "d_rule_evaluable": False, "d_manipulation_applied": False})
    check("d_inactive_noncompliance_rule_unchanged", "D-matched", '{"reference_status":"determinate","relation_if_reference_is_determinate":"supports","relevant_under_some_plausible_resolution":"yes","label":"entailment"}', {"prediction_valid": True, "schema_compliant": True, "d_rule_evaluable": True, "d_rule": "entailment", "d_rule_valid": True, "d_manipulation_applied": True, "inactive_field_compliance": {"reference_status": "determinate", "inactive_field": "relevant_under_some_plausible_resolution", "compliant": False}})

    valid_combo_count = 0
    invalid_combo_count = 0
    for row in state.truth_rows:
        rs = row["reference_status"]
        rel = row["relation_if_reference_is_determinate"]
        res = row["relevant_under_some_plausible_resolution"]
        raw = json.dumps(
            {
                "reference_status": rs,
                "relation_if_reference_is_determinate": rel,
                "relevant_under_some_plausible_resolution": res,
                "label": "neutral",
            },
            separators=(",", ":"),
        )
        expected_valid = d_rule_expected_row_to_bool(row)
        if expected_valid:
            valid_combo_count += 1
            prefix = "d_truth_valid"
        else:
            invalid_combo_count += 1
            prefix = "d_truth_forbidden"
        check(
            f"{prefix}__{rs}__{rel}__{res}",
            "D-matched",
            raw,
            {
                "d_rule_evaluable": True,
                "d_rule": row["d_rule"],
                "d_rule_valid": expected_valid,
            },
        )
    require_equal(valid_combo_count, 17, "parser-test valid truth combinations")
    require_equal(invalid_combo_count, 7, "parser-test forbidden truth combinations")
    return results


def classify_finish_reason(generated_ids: list[int], effective_eos: list[int]) -> tuple[str, bool]:
    hit_max = len(generated_ids) == MAX_NEW_TOKENS
    if generated_ids and generated_ids[-1] in effective_eos:
        return "eos", hit_max
    if hit_max:
        return "max_new_tokens", True
    return "other", False


def prepare_ids_for_decode(generated_ids: list[int], effective_eos: list[int]) -> tuple[list[int], bool, int | None]:
    if generated_ids and generated_ids[-1] in effective_eos:
        return list(generated_ids[:-1]), True, generated_ids[-1]
    return list(generated_ids), False, None


def decode_generated_tokens(tokenizer: Any, generated_ids: list[int], effective_eos: list[int]) -> dict[str, Any]:
    ids_for_decode, terminal_eos, terminal_id = prepare_ids_for_decode(generated_ids, effective_eos)
    text = tokenizer.decode(
        ids_for_decode,
        skip_special_tokens=False,
        clean_up_tokenization_spaces=False,
    )
    finish_reason, hit_max = classify_finish_reason(generated_ids, effective_eos)
    return {
        "generated_token_ids_raw": list(generated_ids),
        "ids_for_decode": ids_for_decode,
        "terminal_eos": terminal_eos,
        "terminal_eos_token_id": terminal_id,
        "raw_generated_text": text,
        "generated_token_count": len(generated_ids),
        "finish_reason": finish_reason,
        "hit_max_new_tokens": hit_max,
    }


def find_ordinary_token_id(tokenizer: Any, eos_ids: list[int]) -> int:
    for text in ("x", "hello", "A", "0", "test"):
        ids = tokenizer(text, add_special_tokens=False, truncation=False)["input_ids"]
        for token_id in ids:
            if token_id not in eos_ids:
                return int(token_id)
    vocab_size = getattr(tokenizer, "vocab_size", None)
    if isinstance(vocab_size, int):
        for token_id in range(min(vocab_size, 4096)):
            if token_id not in eos_ids:
                return token_id
    stop("Unable to find a non-EOS synthetic token ID.")


def run_decode_finish_tests(model_id: str, tokenizer: Any, effective_eos: list[int]) -> list[dict[str, Any]]:
    tests: list[dict[str, Any]] = []
    ordinary = find_ordinary_token_id(tokenizer, effective_eos)

    def record(name: str, passed: bool, detail: str = "") -> None:
        tests.append({"name": f"decode::{model_id}::{name}", "passed": bool(passed), "failures": [] if passed else [detail]})

    for eos in effective_eos:
        raw = [ordinary, eos]
        d = decode_generated_tokens(tokenizer, raw, effective_eos)
        record(
            f"terminal_eos_{eos}_removed_once",
            d["terminal_eos"] is True
            and d["terminal_eos_token_id"] == eos
            and d["ids_for_decode"] == [ordinary]
            and d["finish_reason"] == "eos",
            repr(d),
        )

        # Exactly one final EOS is removed even if the same EOS also occurs immediately before it.
        raw_double = [ordinary, eos, eos]
        d_double = decode_generated_tokens(tokenizer, raw_double, effective_eos)
        record(
            f"terminal_eos_{eos}_removes_exactly_one_of_two",
            d_double["terminal_eos"] is True
            and d_double["terminal_eos_token_id"] == eos
            and d_double["ids_for_decode"] == [ordinary, eos]
            and d_double["finish_reason"] == "eos",
            repr(d_double),
        )

        # Every effective EOS, including Gemma 1 and 107, must survive when non-terminal.
        raw_middle = [eos, ordinary]
        d_middle = decode_generated_tokens(tokenizer, raw_middle, effective_eos)
        special_text = tokenizer.decode([eos], skip_special_tokens=False, clean_up_tokenization_spaces=False)
        record(
            f"nonterminal_eos_{eos}_preserved",
            d_middle["ids_for_decode"] == raw_middle
            and d_middle["terminal_eos"] is False
            and d_middle["finish_reason"] == "other"
            and bool(special_text)
            and special_text in d_middle["raw_generated_text"],
            f"special_text={special_text!r}; decoded={d_middle['raw_generated_text']!r}; ids={d_middle['ids_for_decode']!r}",
        )

    d = decode_generated_tokens(tokenizer, [ordinary], effective_eos)
    record("no_terminal_eos_removes_nothing", d["ids_for_decode"] == [ordinary] and not d["terminal_eos"] and d["finish_reason"] == "other", repr(d))

    eos_at_256 = [ordinary] * 255 + [effective_eos[0]]
    d = decode_generated_tokens(tokenizer, eos_at_256, effective_eos)
    record("eos_at_256_is_eos", d["finish_reason"] == "eos" and d["hit_max_new_tokens"] is True, repr(d))

    no_eos_256 = [ordinary] * 256
    d = decode_generated_tokens(tokenizer, no_eos_256, effective_eos)
    record("256_without_eos_is_max_new_tokens", d["finish_reason"] == "max_new_tokens" and d["hit_max_new_tokens"] is True, repr(d))

    d = decode_generated_tokens(tokenizer, [], effective_eos)
    record("empty_sequence_is_other_and_empty_text", d["finish_reason"] == "other" and d["raw_generated_text"] == "" and d["ids_for_decode"] == [], repr(d))
    return tests

def package_version(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        stop(f"Required package is not installed: {name}")


def nvidia_driver_version() -> str:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"],
            text=True,
            stderr=subprocess.STDOUT,
        ).strip().splitlines()
    except Exception as exc:
        stop(f"Unable to record NVIDIA driver version with nvidia-smi: {exc}")
    require(bool(out), "nvidia-smi returned no driver version.")
    return out[0].strip()


def import_runtime(state: FrozenState) -> tuple[Any, Any, Any, Any]:
    try:
        import numpy as np
        import torch
        import transformers
        import tokenizers
    except Exception as exc:
        stop(f"Unable to import frozen runtime packages: {exc}")

    frozen = state.j11["frozen_runtime"]
    require_equal(platform.python_version(), frozen["python"], "Python version")
    require_equal(torch.__version__, frozen["pytorch"], "PyTorch version")
    require_equal(transformers.__version__, frozen["transformers"], "Transformers version")
    require_equal(tokenizers.__version__, frozen["tokenizers"], "tokenizers version")
    require_equal(package_version("accelerate"), frozen["accelerate"], "Accelerate version")
    require_equal(package_version("bitsandbytes"), frozen["bitsandbytes"], "bitsandbytes version")
    require_equal(str(torch.version.cuda), frozen["cuda_runtime"], "CUDA runtime")
    require(torch.cuda.is_available(), "CUDA is not available.")
    require_equal(torch.cuda.get_device_name(0), frozen["gpu_preflight_device"], "GPU model")
    require_equal(bool(torch.cuda.is_bf16_supported()), bool(frozen["bf16_supported"]), "BF16 support")

    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    torch.use_deterministic_algorithms(False)
    require(torch.backends.cuda.matmul.allow_tf32 is False, "CUDA TF32 could not be disabled.")
    require(torch.backends.cudnn.allow_tf32 is False, "cuDNN TF32 could not be disabled.")
    require(torch.are_deterministic_algorithms_enabled() is False, "Deterministic-algorithm mode unexpectedly enabled.")

    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)
    torch.cuda.manual_seed_all(SEED)
    return np, torch, transformers, tokenizers


def native_eos_exact(model_info: dict[str, Any]) -> Any:
    return model_info["special_tokens_and_generation"]["j8_resolution"]["native_eos_exact"]


def effective_eos_ids(state: FrozenState, model_info: dict[str, Any]) -> list[int]:
    model_id = model_info["id"]
    eos_map = state.j13_v2.get("effective_eos_by_model", {})
    require(model_id in eos_map, f"No J13 v2 effective EOS record for {model_id}")
    record = eos_map[model_id]
    native = normalize_eos(native_eos_exact(model_info))
    require_equal(record.get("native"), native, f"J13 v2 native EOS record {model_id}")
    effective = record.get("effective")
    require(isinstance(effective, list) and effective and all(isinstance(x, int) and not isinstance(x, bool) for x in effective), f"Invalid effective EOS list for {model_id}")
    require_equal(len(effective), len(set(effective)), f"Duplicate effective EOS ID for {model_id}")
    if record.get("must_be_identical") is True:
        require_equal(effective, native, f"native/effective EOS identity {model_id}")
    elif model_id == "gemma2_9b_it":
        require_equal(native, [1], "Gemma native EOS provenance")
        require_equal(effective, [1, 107], "Gemma effective EOS")
    else:
        stop(f"Unexpected effective-EOS exception for {model_id}")
    return list(effective)


def effective_eos_generation_value(state: FrozenState, model_info: dict[str, Any]) -> Any:
    """Return the exact GenerationConfig representation, preserving native form unless amended."""
    effective = effective_eos_ids(state, model_info)
    if model_info["id"] == "gemma2_9b_it":
        return list(effective)
    native_value = native_eos_exact(model_info)
    require_equal(normalize_eos(native_value), effective, f"effective/native generation EOS {model_info['id']}")
    return copy.deepcopy(native_value)


def build_effective_generation_config(state: FrozenState, model_info: dict[str, Any]) -> Any:
    try:
        from transformers import GenerationConfig
    except Exception as exc:
        stop(f"Unable to import GenerationConfig: {exc}")

    g = state.j8["generation"]
    effective_pad = model_info["special_tokens_and_generation"]["j8_resolution"]["effective_pad_token_id"]
    gc = GenerationConfig(
        do_sample=g["do_sample"],
        num_beams=g["num_beams"],
        num_return_sequences=g["num_return_sequences"],
        max_new_tokens=g["max_new_tokens"],
        repetition_penalty=g["repetition_penalty"],
        use_cache=g["use_cache"],
        eos_token_id=effective_eos_generation_value(state, model_info),
        pad_token_id=effective_pad,
    )
    require(gc.do_sample is False, f"Effective do_sample is not false for {model_info['id']}")
    require_equal(gc.repetition_penalty, 1.0, f"Effective repetition_penalty {model_info['id']}")
    require_equal(normalize_eos(gc.eos_token_id), effective_eos_ids(state, model_info), f"Effective GenerationConfig EOS {model_info['id']}")
    require_equal(gc.pad_token_id, effective_pad, f"Effective GenerationConfig pad {model_info['id']}")
    return gc


def render_user_prompt(tokenizer: Any, user_content: str) -> str:
    rendered = tokenizer.apply_chat_template(
        [{"role": "user", "content": user_content}],
        tokenize=False,
        add_generation_prompt=True,
    )
    require(isinstance(rendered, str), "apply_chat_template(tokenize=False) did not return a string.")
    return rendered


def tokenize_rendered(tokenizer: Any, rendered: str) -> list[int]:
    encoded = tokenizer(
        rendered,
        add_special_tokens=False,
        truncation=False,
        return_attention_mask=False,
        return_token_type_ids=False,
    )
    ids = encoded["input_ids"]
    require(isinstance(ids, list) and all(isinstance(x, int) for x in ids), "Tokenizer did not return a flat integer input_ids list.")
    return ids


def resolve_context_limit(config: Any) -> int:
    value = getattr(config, "max_position_embeddings", None)
    require(isinstance(value, int) and not isinstance(value, bool) and value > 0, "Pinned model config has no usable max_position_embeddings; context limit must be resolved before output.")
    return int(value)


def verify_tokenizer_identity(model_info: dict[str, Any], tokenizer: Any, config: Any) -> None:
    require_equal(tokenizer.__class__.__name__, model_info["tokenizer_class"], f"Tokenizer class {model_info['id']}")
    template = getattr(tokenizer, "chat_template", None)
    require(isinstance(template, str), f"Tokenizer chat_template is not a string for {model_info['id']}")
    require_equal(sha256_text(template), model_info["chat_template_sha256"], f"chat-template hash {model_info['id']}")
    require_equal(len(template), model_info["chat_template_chars"], f"chat-template char count {model_info['id']}")
    require_equal(getattr(config, "model_type", None), model_info["model_type"], f"model_type {model_info['id']}")
    architectures = getattr(config, "architectures", None)
    require(isinstance(architectures, list) and model_info["architecture"] in architectures, f"Expected architecture {model_info['architecture']} missing for {model_info['id']}")


def resolve_turn_ending_token(state: FrozenState, model_info: dict[str, Any], tokenizer: Any) -> dict[str, Any]:
    repo_id = model_info["repo_id"]
    model_id = model_info["id"]
    literal_map = state.j13["turn_ending_eos_guardrail"]
    require(repo_id in literal_map, f"No inherited J13 turn-ending token frozen for {repo_id}")
    literal = literal_map[repo_id]
    require(isinstance(literal, str), f"Turn-ending token is not a string for {repo_id}")
    token_id = tokenizer.convert_tokens_to_ids(literal)
    require(isinstance(token_id, int) and not isinstance(token_id, bool), f"Cannot resolve turn-ending token ID for {repo_id}: {literal!r}")
    roundtrip = tokenizer.convert_ids_to_tokens(token_id)
    require_equal(roundtrip, literal, f"turn-ending token roundtrip {repo_id}")

    native_ids = normalize_eos(native_eos_exact(model_info))
    effective_ids = effective_eos_ids(state, model_info)
    in_native = token_id in native_ids
    in_effective = token_id in effective_ids
    require(in_effective, f"Turn-ending token {literal!r} id={token_id} is not in frozen effective EOS list {effective_ids} for {repo_id}")

    record = state.j13_v2["effective_eos_by_model"][model_id]
    if record.get("must_be_identical") is True:
        require_equal(effective_ids, native_ids, f"native/effective EOS identity at turn-ending guardrail {model_id}")
        require(in_native, f"Turn-ending token {literal!r} id={token_id} must also be native EOS for {repo_id}")
    else:
        require_equal(model_id, "gemma2_9b_it", "only Gemma may differ in native/effective EOS")
        require_equal(literal, record.get("required_turn_ending_token"), "Gemma turn-ending literal")
        require_equal(token_id, record.get("required_turn_ending_token_id"), "Gemma turn-ending token ID")
        require(in_native is False, "Gemma turn-ending token 107 unexpectedly appears in native EOS provenance.")

    return {
        "literal": literal,
        "token_id": token_id,
        "native_eos_token_ids": native_ids,
        "effective_eos_token_ids": effective_ids,
        "in_native_eos": in_native,
        "in_effective_eos": in_effective,
    }

def verify_bos_guardrail(state: FrozenState, model_info: dict[str, Any], token_ids: list[int]) -> dict[str, Any]:
    repo_id = model_info["repo_id"]
    rule = state.j13["bos_guardrail"].get(repo_id)
    require(isinstance(rule, dict), f"No J13 BOS rule for {repo_id}")
    bos_id = model_info["special_tokens_and_generation"]["config"].get("bos_token_id")
    require(isinstance(bos_id, int), f"No integer frozen BOS token ID for {repo_id}")
    count = token_ids.count(bos_id)
    expected_count = rule["count"]
    require_equal(count, expected_count, f"BOS count for {repo_id}")
    if rule.get("must_be_at_start"):
        require(bool(token_ids) and token_ids[0] == bos_id, f"BOS is not at the start for {repo_id}")
    return {"bos_token_id": bos_id, "count": count, "expected_count": expected_count, "at_start": bool(token_ids) and token_ids[0] == bos_id}


def load_tokenizer_and_config(state: FrozenState, model_info: dict[str, Any]) -> tuple[Any, Any, int, dict[str, Any]]:
    try:
        from transformers import AutoConfig, AutoTokenizer
    except Exception as exc:
        stop(f"Unable to import Transformers tokenizer/config classes: {exc}")
    repo_id = model_info["repo_id"]
    revision = model_info["revision"]
    tokenizer = AutoTokenizer.from_pretrained(repo_id, revision=revision, trust_remote_code=False)
    config = AutoConfig.from_pretrained(repo_id, revision=revision, trust_remote_code=False)
    verify_tokenizer_identity(model_info, tokenizer, config)
    context_limit = resolve_context_limit(config)
    turn = resolve_turn_ending_token(state, model_info, tokenizer)
    return tokenizer, config, context_limit, turn


def ensure_new_output_dir(path: Path) -> None:
    if path.exists():
        stop(f"Output directory already exists; refusing to overwrite: {path}")
    path.mkdir(parents=True, exist_ok=False)


def safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", value)


def write_json_atomic(path: Path, obj: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=True) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def dry_run(state: FrozenState, output_dir: Path) -> None:
    ensure_new_output_dir(output_dir)
    visual_dir = output_dir / "visual_prompts"
    visual_dir.mkdir()

    _np, torch, _transformers, _tokenizers = import_runtime(state)
    rows = load_dev_rows(state)
    templates = {c: prompt_template_text(state, c) for c in CONDITIONS}
    parser_tests = run_parser_tests(state)

    report: dict[str, Any] = {
        "mode": "dry_run",
        "overall_pass": False,
        "protocol_checkpoint": PROTOCOL_CHECKPOINT,
        "protocol_manifest_sha256": MANIFEST_V3_SHA256,
        "runner_sha256": runner_sha256(),
        "dev_input_sha256": DEV_INPUT_SHA256,
        "dev_rows": len(rows),
        "frozen_files_verified": True,
        "frozen_file_count": len(state.manifest["frozen_files"]),
        "frozen_file_paths": list(state.manifest["frozen_files"].keys()),
        "model_weights_loaded": False,
        "generation_performed": False,
        "runtime": {
            "python": platform.python_version(),
            "pytorch": torch.__version__,
            "transformers": package_version("transformers"),
            "tokenizers": package_version("tokenizers"),
            "accelerate": package_version("accelerate"),
            "bitsandbytes": package_version("bitsandbytes"),
            "cuda_runtime": str(torch.version.cuda),
            "gpu": torch.cuda.get_device_name(0),
            "gpu_driver": nvidia_driver_version(),
            "bf16_supported": bool(torch.cuda.is_bf16_supported()),
            "cuda_matmul_allow_tf32": bool(torch.backends.cuda.matmul.allow_tf32),
            "cudnn_allow_tf32": bool(torch.backends.cudnn.allow_tf32),
            "deterministic_algorithms": bool(torch.are_deterministic_algorithms_enabled()),
            "seed": SEED,
        },
        "parser_tests": parser_tests,
        "models": {},
    }

    all_tests = list(parser_tests)
    lowest_row = rows[0]

    for model_id in state.j11["primary_model_family"]["order"]:
        info = state.models[model_id]
        try:
            tokenizer, config, context_limit, turn = load_tokenizer_and_config(state, info)
            native_ids = normalize_eos(native_eos_exact(info))
            effective_ids = effective_eos_ids(state, info)
            effective_gc = build_effective_generation_config(state, info)
            decode_tests = run_decode_finish_tests(model_id, tokenizer, effective_ids)
            all_tests.extend(decode_tests)

            model_report: dict[str, Any] = {
                "repo_id": info["repo_id"],
                "revision": info["revision"],
                "validation_pass": True,
                "validation_error": None,
                "tokenizer_class": tokenizer.__class__.__name__,
                "chat_template_sha256": sha256_text(tokenizer.chat_template),
                "context_limit": context_limit,
                "tokenizer_model_max_length": getattr(tokenizer, "model_max_length", None),
                "native_eos": native_eos_exact(info),
                "native_eos_token_ids": native_ids,
                "effective_eos_token_ids": effective_ids,
                "effective_generation_config": effective_gc.to_dict(),
                "effective_pad_token_id": info["special_tokens_and_generation"]["j8_resolution"]["effective_pad_token_id"],
                "assistant_turn_ending": turn,
                "decode_finish_tests": decode_tests,
                "conditions": {},
            }

            for condition in CONDITIONS:
                lengths: list[int] = []
                visual_written = False
                visual_hash = None
                bos_example = None
                for row in rows:
                    user_content = substitute_prompt(templates[condition], row)
                    rendered = render_user_prompt(tokenizer, user_content)
                    token_ids = tokenize_rendered(tokenizer, rendered)
                    bos = verify_bos_guardrail(state, info, token_ids)
                    if bos_example is None:
                        bos_example = bos
                    prompt_len = len(token_ids)
                    require(
                        prompt_len + MAX_NEW_TOKENS <= context_limit,
                        f"Context-window failure for model={model_id} condition={condition} row_id={row['row_id']}: {prompt_len}+{MAX_NEW_TOKENS}>{context_limit}",
                    )
                    lengths.append(prompt_len)

                    if row["row_id"] == lowest_row["row_id"]:
                        require(not visual_written, f"Duplicate visual-prompt write for {model_id}/{condition}")
                        visual_path = visual_dir / f"{safe_name(model_id)}__{safe_name(condition)}__row_{row['row_id']}.txt"
                        visual_path.write_text(rendered, encoding="utf-8", newline="")
                        visual_hash = sha256_text(rendered)
                        visual_written = True

                require(visual_written, f"No visual prompt written for {model_id}/{condition}")
                model_report["conditions"][condition] = {
                    "rendered_prompt_count": len(lengths),
                    "min_prompt_tokens": min(lengths),
                    "max_prompt_tokens": max(lengths),
                    "context_window_check": True,
                    "bos_guardrail_example": bos_example,
                    "visual_prompt_row_id": lowest_row["row_id"],
                    "visual_prompt_sha256": visual_hash,
                }
            report["models"][model_id] = model_report
        except Exception as exc:
            failure = {
                "name": f"guardrail::{model_id}::tokenizer_config_render_validation",
                "passed": False,
                "failures": [f"{exc.__class__.__name__}: {exc}"],
            }
            all_tests.append(failure)
            report["models"][model_id] = {
                "repo_id": info["repo_id"],
                "revision": info["revision"],
                "validation_pass": False,
                "validation_error": failure["failures"][0],
                "conditions": {},
            }

    report["all_tests"] = all_tests
    report["test_count"] = len(all_tests)
    report["test_pass_count"] = sum(1 for t in all_tests if t["passed"])
    report["test_fail_count"] = sum(1 for t in all_tests if not t["passed"])
    report["failed_test_names"] = [t["name"] for t in all_tests if not t["passed"]]
    report["overall_pass"] = report["test_fail_count"] == 0

    write_json_atomic(output_dir / "dry_run_report_v2.json", report)
    if not report["overall_pass"]:
        stop(f"Dry-run tests failed: {report['failed_test_names']}")

    print(json.dumps({
        "dry_run_report": str(output_dir / "dry_run_report_v2.json"),
        "overall_pass": True,
        "test_count": report["test_count"],
        "models": {
            mid: {
                c: report["models"][mid]["conditions"][c]
                for c in CONDITIONS
            }
            for mid in state.j11["primary_model_family"]["order"]
        },
    }, indent=2))


def verify_dry_run_report(state: FrozenState, path: Path) -> dict[str, Any]:
    require(path.exists(), f"Dry-run report does not exist: {path}")
    report = read_json(path)
    require(report.get("overall_pass") is True, "Dry-run report is not a PASS.")
    require_equal(report.get("protocol_manifest_sha256"), MANIFEST_V3_SHA256, "dry-run manifest hash")
    require_equal(report.get("runner_sha256"), runner_sha256(), "dry-run runner hash")
    require_equal(report.get("dev_input_sha256"), DEV_INPUT_SHA256, "dry-run dev-input hash")
    require_equal(report.get("dev_rows"), EXPECTED_DEV_ROWS, "dry-run dev row count")
    require(report.get("model_weights_loaded") is False, "Dry-run unexpectedly claims model weights were loaded.")
    require(report.get("generation_performed") is False, "Dry-run unexpectedly claims generation occurred.")
    require(report.get("frozen_files_verified") is True, "Dry-run does not confirm full frozen_files verification.")
    require_equal(report.get("frozen_file_count"), len(state.manifest["frozen_files"]), "dry-run frozen-file count")
    require_equal(report.get("frozen_file_paths"), list(state.manifest["frozen_files"].keys()), "dry-run frozen-file path list")
    return report


def collect_parameter_dtype_numel(model: Any) -> dict[str, int]:
    counts: dict[str, int] = {}
    for p in model.parameters():
        key = str(p.dtype)
        counts[key] = counts.get(key, 0) + p.numel()
    return dict(sorted(counts.items()))


def runtime_metadata(torch: Any) -> dict[str, Any]:
    return {
        "python": platform.python_version(),
        "pytorch": torch.__version__,
        "transformers": package_version("transformers"),
        "tokenizers": package_version("tokenizers"),
        "accelerate": package_version("accelerate"),
        "bitsandbytes": package_version("bitsandbytes"),
        "cuda_runtime": str(torch.version.cuda),
        "gpu": torch.cuda.get_device_name(0),
        "gpu_driver": nvidia_driver_version(),
        "bf16_supported": bool(torch.cuda.is_bf16_supported()),
        "cuda_matmul_allow_tf32": bool(torch.backends.cuda.matmul.allow_tf32),
        "cudnn_allow_tf32": bool(torch.backends.cudnn.allow_tf32),
        "deterministic_algorithms": bool(torch.are_deterministic_algorithms_enabled()),
        "seed": SEED,
    }


def load_qwen_model(state: FrozenState, tokenizer: Any) -> tuple[Any, Any, dict[str, Any]]:
    try:
        import torch
        import bitsandbytes as bnb
        from transformers import AutoModelForCausalLM, BitsAndBytesConfig
    except Exception as exc:
        stop(f"Unable to import generation dependencies: {exc}")

    info = state.models[QWEN_ID]
    q = state.j8["quantization"]
    require_equal(q["bnb_4bit_compute_dtype"], "torch.bfloat16", "J8 bnb_4bit_compute_dtype")
    require_equal(q["bnb_4bit_quant_storage"], "torch.uint8", "J8 bnb_4bit_quant_storage")
    require_equal(q["non_quantized_module_dtype"], "torch.bfloat16", "J8 non_quantized_module_dtype")
    require_equal(q["device_map"], {"": 0}, "J8 device_map")
    require(q["cpu_offload"] is False, "J8 cpu_offload must be false.")
    require(q["silent_precision_fallback"] is False, "J8 silent_precision_fallback must be false.")

    bnb_config = BitsAndBytesConfig(
        load_in_4bit=q["load_in_4bit"],
        bnb_4bit_quant_type=q["bnb_4bit_quant_type"],
        bnb_4bit_use_double_quant=q["bnb_4bit_use_double_quant"],
        bnb_4bit_compute_dtype=torch.bfloat16,
        bnb_4bit_quant_storage=torch.uint8,
    )

    model = AutoModelForCausalLM.from_pretrained(
        info["repo_id"],
        revision=info["revision"],
        trust_remote_code=False,
        quantization_config=bnb_config,
        dtype=torch.bfloat16,
        device_map={"": 0},
        attn_implementation=info["attn_implementation"],
    )
    model.eval()

    require_equal(model.__class__.__name__, info["architecture"], "loaded model class")
    require(getattr(model, "is_loaded_in_4bit", False) is True, "Qwen model is not loaded in 4-bit mode.")
    require(model.training is False, "Qwen model is still in training mode.")
    effective_attn = getattr(model.config, "_attn_implementation", None)
    require_equal(effective_attn, info["attn_implementation"], "effective attention implementation")

    devices = sorted({str(p.device) for p in model.parameters()})
    require_equal(devices, ["cuda:0"], "model parameter devices")
    require_equal(str(model.get_input_embeddings().weight.dtype), "torch.bfloat16", "input embedding dtype")
    require_equal(str(model.get_output_embeddings().weight.dtype), "torch.bfloat16", "lm_head dtype")

    linear4bit_count = sum(1 for m in model.modules() if isinstance(m, bnb.nn.Linear4bit))
    require_equal(linear4bit_count, info["backend_preflight"]["linear4bit_modules"], "Linear4bit module count")
    dtype_numel = collect_parameter_dtype_numel(model)
    require_equal(dtype_numel, info["backend_preflight"]["parameter_numel_by_dtype"], "parameter numel by dtype")

    native_generation = model.generation_config.to_dict()
    frozen_native = info["special_tokens_and_generation"]["native_generation_config"]
    for key in ("bos_token_id", "eos_token_id", "pad_token_id", "do_sample", "max_length", "max_new_tokens", "temperature", "top_p", "top_k"):
        require_equal(native_generation.get(key), frozen_native.get(key), f"native generation_config.{key}")

    effective_gc = build_effective_generation_config(state, info)
    require_equal(normalize_eos(effective_gc.eos_token_id), effective_eos_ids(state, info), "Qwen effective GenerationConfig EOS")

    # Fail-closed enforcement of J8/J13: preserve the native config above for
    # provenance, then replace the model-level generation defaults with the
    # frozen effective configuration so generate() cannot inherit repository
    # sampling defaults or repetition penalties.
    model.generation_config = copy.deepcopy(effective_gc)

    require_equal(
        model.generation_config.to_dict(),
        effective_gc.to_dict(),
        "model generation_config override",
    )

    require(
        model.generation_config.do_sample is False,
        "do_sample must be False after generation_config override.",
    )

    require_equal(
        model.generation_config.repetition_penalty,
        1.0,
        "repetition_penalty after generation_config override",
    )

    metadata = {
        "bitsandbytes_config": bnb_config.to_dict(),
        "requested_nonquantized_dtype": "torch.bfloat16",
        "effective_input_embeddings_dtype": str(model.get_input_embeddings().weight.dtype),
        "effective_lm_head_dtype": str(model.get_output_embeddings().weight.dtype),
        "parameter_numel_by_dtype": dtype_numel,
        "linear4bit_modules": linear4bit_count,
        "parameter_devices": devices,
        "effective_attention_implementation": effective_attn,
        "native_generation_config": native_generation,
        "effective_generation_config": effective_gc.to_dict(),
        "model_generation_config_after_override": model.generation_config.to_dict(),
        "model_runtime": runtime_metadata(torch),
    }
    return model, effective_gc, metadata


def read_existing_generation_records(path: Path) -> dict[tuple[str, int], dict[str, Any]]:
    records: dict[tuple[str, int], dict[str, Any]] = {}
    if not path.exists():
        return records
    with path.open("r", encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, 1):
            try:
                rec = json.loads(line)
            except Exception as exc:
                stop(
                    f"Cannot parse existing generation record line {lineno}: {exc}. "
                    "If a crash left only the final JSONL line incomplete, remove only that incomplete final line manually, document the intervention, and rerun; never repair or skip an earlier malformed line."
                )
            require(isinstance(rec, dict), f"Existing generation record line {lineno} is not an object.")
            key = (rec.get("condition"), rec.get("row_id"))
            require(isinstance(key[0], str) and isinstance(key[1], int), f"Bad resume key at line {lineno}")
            require(key not in records, f"Duplicate resume record: {key}")
            require_equal(rec.get("protocol_manifest_sha256"), MANIFEST_V3_SHA256, f"resume manifest hash {key}")
            require_equal(rec.get("runner_sha256"), runner_sha256(), f"resume runner hash {key}")
            require_equal(rec.get("model_id"), QWEN_ID, f"resume model id {key}")
            records[key] = rec
    return records


def write_audit_prompts(state: FrozenState, tokenizer: Any, rows: list[dict[str, Any]], templates: dict[str, str], path: Path) -> None:
    sample_ids = {r["row_id"] for r in rows[:20]}
    with path.open("x", encoding="utf-8", newline="\n") as fh:
        for condition in CONDITIONS:
            for row in rows:
                if row["row_id"] not in sample_ids:
                    continue
                user_content = substitute_prompt(templates[condition], row)
                rendered = render_user_prompt(tokenizer, user_content)
                rec = {
                    "row_id": row["row_id"],
                    "condition": condition,
                    "rendered_prompt_sha256": sha256_text(rendered),
                    "rendered_prompt": rendered,
                }
                fh.write(json.dumps(rec, ensure_ascii=True) + "\n")


def generate_dev_qwen(state: FrozenState, dry_run_report_path: Path, output_dir: Path) -> None:
    verify_dry_run_report(state, dry_run_report_path)
    _np, torch, _transformers, _tokenizers = import_runtime(state)
    rows = load_dev_rows(state)
    templates = {c: prompt_template_text(state, c) for c in CONDITIONS}
    info = state.models[QWEN_ID]
    tokenizer, config, context_limit, turn = load_tokenizer_and_config(state, info)

    # Re-run model-free guardrails immediately before weights are loaded.
    for condition in CONDITIONS:
        for row in rows:
            rendered = render_user_prompt(tokenizer, substitute_prompt(templates[condition], row))
            token_ids = tokenize_rendered(tokenizer, rendered)
            verify_bos_guardrail(state, info, token_ids)
            require(len(token_ids) + MAX_NEW_TOKENS <= context_limit, f"Context-window failure before Qwen generation: condition={condition} row_id={row['row_id']}")
    require(turn["in_effective_eos"] is True, "Qwen turn-ending effective-EOS guardrail unexpectedly failed.")
    require(turn["native_eos_token_ids"] == turn["effective_eos_token_ids"], "Qwen native/effective EOS unexpectedly differ.")

    if output_dir.exists():
        require(output_dir.is_dir(), f"Generation output path is not a directory: {output_dir}")
    else:
        output_dir.mkdir(parents=True, exist_ok=False)

    records_path = output_dir / "qwen_dev_generation_v2.jsonl"
    metadata_path = output_dir / "qwen_dev_run_metadata_v2.json"
    audit_path = output_dir / "qwen_rendered_prompt_audit_20_v2.jsonl"

    existing = read_existing_generation_records(records_path)
    if not audit_path.exists():
        write_audit_prompts(state, tokenizer, rows, templates, audit_path)

    model, effective_gc, model_metadata = load_qwen_model(state, tokenizer)

    current_metadata = {
        "mode": "generate_dev_qwen",
        "protocol_checkpoint": PROTOCOL_CHECKPOINT,
        "protocol_manifest_sha256": MANIFEST_V3_SHA256,
        "runner_sha256": runner_sha256(),
        "dev_input_sha256": DEV_INPUT_SHA256,
        "model_id": QWEN_ID,
        "repo_id": info["repo_id"],
        "revision": info["revision"],
        "context_limit": context_limit,
        "assistant_turn_ending": turn,
        "conditions": CONDITIONS,
        "row_order": "ascending_row_id_within_each_condition",
        "model_backend": model_metadata,
    }
    if metadata_path.exists():
        old = read_json(metadata_path)
        require_equal(old, current_metadata, "resume run metadata")
    else:
        write_json_atomic(metadata_path, current_metadata)

    effective_eos = effective_eos_ids(state, info)
    file_mode = "a" if records_path.exists() else "x"
    with records_path.open(file_mode, encoding="utf-8", newline="\n") as out:
        for condition in CONDITIONS:
            for row in rows:
                key = (condition, row["row_id"])
                user_content = substitute_prompt(templates[condition], row)
                rendered = render_user_prompt(tokenizer, user_content)
                rendered_hash = sha256_text(rendered)
                input_ids_list = tokenize_rendered(tokenizer, rendered)
                verify_bos_guardrail(state, info, input_ids_list)
                require(len(input_ids_list) + MAX_NEW_TOKENS <= context_limit, f"Context-window failure during Qwen generation: {key}")

                if key in existing:
                    require_equal(existing[key].get("rendered_prompt_sha256"), rendered_hash, f"resume rendered-prompt hash {key}")
                    continue

                input_ids = torch.tensor([input_ids_list], dtype=torch.long, device="cuda:0")
                attention_mask = torch.ones_like(input_ids)
                input_length = input_ids.shape[1]

                with torch.inference_mode():
                    sequence = model.generate(
                        input_ids=input_ids,
                        attention_mask=attention_mask,
                        generation_config=effective_gc,
                    )

                require(sequence.ndim == 2 and sequence.shape[0] == 1, f"Unexpected generation shape for {key}: {tuple(sequence.shape)}")
                generated_ids = [int(x) for x in sequence[0, input_length:].detach().cpu().tolist()]
                decoded = decode_generated_tokens(tokenizer, generated_ids, effective_eos)
                parsed = parse_output(condition, decoded["raw_generated_text"], state.truth_lookup)

                rec = {
                    "protocol_manifest_sha256": MANIFEST_V3_SHA256,
                    "runner_sha256": runner_sha256(),
                    "model_id": QWEN_ID,
                    "repo_id": info["repo_id"],
                    "revision": info["revision"],
                    "row_id": row["row_id"],
                    "condition": condition,
                    "source": row["source"],
                    "rendered_prompt_sha256": rendered_hash,
                    "input_token_count": len(input_ids_list),
                    "generated_token_ids_raw": decoded["generated_token_ids_raw"],
                    "generated_token_count": decoded["generated_token_count"],
                    "terminal_eos": decoded["terminal_eos"],
                    "terminal_eos_token_id": decoded["terminal_eos_token_id"],
                    "finish_reason": decoded["finish_reason"],
                    "hit_max_new_tokens": decoded["hit_max_new_tokens"],
                    "raw_generated_text": decoded["raw_generated_text"],
                    "parse": parsed,
                }
                out.write(json.dumps(rec, ensure_ascii=True) + "\n")
                out.flush()
                os.fsync(out.fileno())
                existing[key] = rec

    expected_total = len(CONDITIONS) * len(rows)
    require_equal(len(existing), expected_total, "completed Qwen dev generation count")
    print(json.dumps({
        "generation_complete": True,
        "records": expected_total,
        "records_path": str(records_path),
        "metadata_path": str(metadata_path),
        "audit_path": str(audit_path),
    }, indent=2))


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="C1 J13 runner v2")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="Tokenizer/config-only validation; no model weights or generation.")
    mode.add_argument("--generate-dev-qwen", action="store_true", help="Generate label-free dev outputs for frozen Qwen only.")
    parser.add_argument("--output-dir", type=Path, required=True, help="Output directory. Dry-run refuses to overwrite an existing directory; generation may resume an existing matching directory.")
    parser.add_argument("--dry-run-report", type=Path, help="Required with --generate-dev-qwen; must be a PASS produced by this exact runner source.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    root = git_repo_root(Path(__file__).resolve().parent)
    require(Path(__file__).resolve().parent == root, "Runner must reside in the repository root.")
    verify_runner_is_tracked_and_clean(root)
    state = verify_frozen_state(root)

    if args.dry_run:
        require(args.dry_run_report is None, "--dry-run-report is not used with --dry-run.")
        dry_run(state, (root / args.output_dir).resolve() if not args.output_dir.is_absolute() else args.output_dir.resolve())
        return 0

    require(args.generate_dev_qwen, "Unknown execution mode.")
    require(args.dry_run_report is not None, "--dry-run-report is required with --generate-dev-qwen.")
    output_dir = (root / args.output_dir).resolve() if not args.output_dir.is_absolute() else args.output_dir.resolve()
    dry_report = (root / args.dry_run_report).resolve() if not args.dry_run_report.is_absolute() else args.dry_run_report.resolve()
    generate_dev_qwen(state, dry_report, output_dir)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ProtocolError as exc:
        print(f"STOP: {exc}", file=sys.stderr)
        raise SystemExit(2)
