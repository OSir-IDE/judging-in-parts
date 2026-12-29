"""C1 RefNLI - structural reconnaissance of the locked split and split manifest.

STATUS: CANDIDATE FOR REVIEW (v2). Not executed.

Prints structure only:
- split CSV: the six expected headers (STOP if they differ); row counts and
  distinct group_id counts per split value; number of group_id values shared
  by more than one split value; rows with an empty group_id per split value.
  Only the split values "dev" and "test" are printed literally; any other
  value is reported under an anonymous name.
- split manifest (JSON): value types and counts. A key name is printed only
  if it belongs to an explicit allowlist AND every ancestor key on its path
  was printed. Any other key is shown as <unknown_key>; below an unknown key
  only an aggregate of types and sizes is printed, never descendant key names.

Never prints row IDs, group IDs, labels, sources, per-record hashes, texts,
manifest values or unknown key names. Does not read the dataset, does not
write any file, does not modify any source.

This reconnaissance does NOT establish that group_id represents the frozen
connected components. That correspondence check is defined and reviewed
separately, before it is executed.

Exit codes: 0 = completed; 2 = controlled STOP; 3 = unexpected error.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

SPLIT_SHA256 = "06eaf1493e42f2fa9ff5dd36959ef30842cd3426ccd82e21b633edd9289cbfb2"
MANIFEST_SHA256 = "4231440e45866c165bbc2a47e5e174901634e46373b0f866efb0f1a1fa9c6e3d"

EXPECTED_HEADERS = ["row_id", "group_id", "split", "label", "source", "exact_record_hash"]
PRINTABLE_SPLIT_VALUES = {"dev", "test"}

# Explicit allowlist of generic structural key names. Membership only allows
# the NAME to be printed; values are never printed. A name is printed only
# when every ancestor key on its path was also printed. Unknown names are
# obscured; they can be added in a later reviewed version via the operator.
ALLOWED_KEYS = frozenset({
    # versioning and provenance
    "version", "manifest_version", "schema_version", "report_type",
    "created_at", "created_at_utc", "notes", "description",
    # sources
    "dataset", "dataset_sha256", "dataset_path", "dataset_rows",
    "split_file", "split_sha256", "split_path",
    # split construction
    "method", "seed", "random_state", "n_splits", "dev_fold", "fold",
    "grouping", "grouping_rule", "group_rule", "normalization",
    "stratify", "stratification", "stratify_on",
    # tool versions
    "tool_versions", "python", "python_version", "numpy", "sklearn",
    "sklearn_version", "scikit_learn",
    # counts and summaries
    "counts", "summary", "stats", "statistics",
    "n_rows", "n_groups", "n_components", "rows", "groups", "components",
    "row_counts", "group_counts", "component_counts", "label_counts",
    "component_size", "component_sizes", "max_component_size",
    "median_component_size", "multi_hypothesis_components",
    # split and label names used as structural keys
    "split", "splits", "dev", "test", "train",
    "label", "labels", "ambiguous", "neutral", "contradiction", "entailment",
    # column names already recovered from the split CSV
    "row_id", "group_id", "source", "exact_record_hash",
})


class Stop(Exception):
    """Controlled stop. The message is a fixed stage label, never data."""


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Structural reconnaissance of split and split manifest (v2).")
    p.add_argument("--split", type=Path, required=True)
    p.add_argument("--manifest", type=Path, required=True)
    return p.parse_args(argv)


def type_name(value: object) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "str"
    if isinstance(value, list):
        return "list"
    if isinstance(value, dict):
        return "object"
    return "other"


# ---------------------------------------------------------------- split CSV

def recon_split(split: Path) -> None:
    with split.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        headers = reader.fieldnames or []
        if list(headers) != EXPECTED_HEADERS:
            raise Stop("split_headers_unexpected")
        rows = list(reader)

    print("split.headers:", EXPECTED_HEADERS, "(verified)")

    split_counts: Counter = Counter()
    groups_by_split: dict[str, set] = defaultdict(set)
    splits_by_group: dict[str, set] = defaultdict(set)
    empty_group_by_split: Counter = Counter()
    for r in rows:
        sv, gv = r["split"], r["group_id"]
        split_counts[sv] += 1
        if gv == "":
            empty_group_by_split[sv] += 1
        else:
            groups_by_split[sv].add(gv)
            splits_by_group[gv].add(sv)

    others = sorted((v for v in split_counts if v not in PRINTABLE_SPLIT_VALUES),
                    key=lambda v: -split_counts[v])
    names = {v: v for v in split_counts if v in PRINTABLE_SPLIT_VALUES}
    names.update({v: f"<other_split_value_{i + 1}>" for i, v in enumerate(others)})

    print("split.total_rows:", len(rows))
    print("split.distinct_split_values:", len(split_counts))
    for v in sorted(split_counts, key=lambda x: names[x]):
        print(f"split.value {names[v]}: rows={split_counts[v]} "
              f"distinct_group_ids={len(groups_by_split[v])} "
              f"empty_group_id_rows={empty_group_by_split[v]}")
    print("split.group_ids_in_more_than_one_split:",
          sum(1 for s in splits_by_group.values() if len(s) > 1))
    print("split.distinct_group_ids_total:", len(splits_by_group))


# ----------------------------------------------------------- split manifest

def summarize_subtree(obj: object, acc: dict) -> None:
    """Aggregate types and sizes below an unknown key; never records names."""
    acc["types"][type_name(obj)] += 1
    if isinstance(obj, dict):
        acc["object_key_counts"].append(len(obj))
        for v in obj.values():
            summarize_subtree(v, acc)
    elif isinstance(obj, list):
        acc["list_lengths"].append(len(obj))
        for v in obj:
            summarize_subtree(v, acc)


def walk_known(obj: object, path: str, types: dict, list_sizes: dict,
               unknown: dict) -> None:
    types[path][type_name(obj)] += 1
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(k, str) and k in ALLOWED_KEYS:
                walk_known(v, f"{path}.{k}", types, list_sizes, unknown)
            else:
                upath = f"{path}.<unknown_key>"
                acc = unknown.setdefault(upath, {
                    "occurrences": 0, "types": Counter(),
                    "object_key_counts": [], "list_lengths": [],
                })
                acc["occurrences"] += 1
                summarize_subtree(v, acc)
    elif isinstance(obj, list):
        list_sizes[path].append(len(obj))
        for v in obj:
            walk_known(v, f"{path}[]", types, list_sizes, unknown)


def recon_manifest(manifest: Path) -> None:
    try:
        obj = json.loads(manifest.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise Stop("manifest_not_utf8_json") from None

    types: dict = defaultdict(Counter)
    list_sizes: dict = defaultdict(list)
    unknown: dict = {}
    walk_known(obj, "$", types, list_sizes, unknown)

    for path in sorted(types):
        line = f"manifest.path {path}: " + ", ".join(
            f"{t}x{n}" for t, n in sorted(types[path].items()))
        if path in list_sizes:
            line += f" | list_len min={min(list_sizes[path])} max={max(list_sizes[path])}"
        print(line)
    for upath in sorted(unknown):
        acc = unknown[upath]
        line = (f"manifest.unknown {upath}: keys_obscured={acc['occurrences']} "
                f"descendant_types=" + ", ".join(
                    f"{t}x{n}" for t, n in sorted(acc["types"].items())))
        if acc["object_key_counts"]:
            line += (f" | object_keys min={min(acc['object_key_counts'])} "
                     f"max={max(acc['object_key_counts'])}")
        if acc["list_lengths"]:
            line += (f" | list_len min={min(acc['list_lengths'])} "
                     f"max={max(acc['list_lengths'])}")
        print(line)


def run(args: argparse.Namespace) -> None:
    split = args.split.resolve()
    manifest = args.manifest.resolve()
    if sha256_file(split) != SPLIT_SHA256:
        raise Stop("split_hash_mismatch")
    if sha256_file(manifest) != MANIFEST_SHA256:
        raise Stop("manifest_hash_mismatch")
    print("hash_check: PASS")
    recon_split(split)
    recon_manifest(manifest)
    print("RESULT: COMPLETED (structure only; group_id correspondence not assessed)")


def main(argv: list[str] | None = None) -> int:
    try:
        run(parse_args(sys.argv[1:] if argv is None else argv))
        return 0
    except Stop as stop:
        print(f"STOP: {stop}")
        return 2
    except Exception as exc:  # noqa: BLE001
        print(f"STOP: unexpected_error type={type(exc).__name__}")
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
