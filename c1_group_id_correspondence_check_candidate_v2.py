"""C1 RefNLI - group_id correspondence check (J17 D2).

STATUS: CANDIDATE FOR REVIEW (v2). Not executed on real data.

Checks whether the partition of rows induced by the split column `group_id`
equals the partition into connected components defined by the frozen grouping
rule (equal normalized hypothesis OR equal normalized premise, transitive
closure). Components are rebuilt in memory only, for comparison. The split
is never reconstructed, reassigned or modified.

Run by the operator in the isolated environment. Prints only hashes, counts
and booleans: never text, row_id, group_id, source or gold values. Writes no
file and modifies no source.

Normalization (J17 D2, [INTERP], confirmed before execution):
    unicodedata.normalize("NFKC", text), then " ".join(result.split())
This is the agreed implementation of the frozen NFKC and whitespace-collapse
rule, including removal of leading/trailing whitespace; it is not claimed to
be recovered original code. No lowercase conversion or approximate matching.
A diagnostic variant with raw (unnormalized) equality is also reported; it
never replaces the primary result.

Exit codes: 0 = PASS (equivalence holds and split integrity holds);
1 = FAIL (comparison completed, equivalence or integrity does not hold);
2 = controlled STOP; 3 = unexpected error.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import statistics
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

DATASET_SHA256 = "7f66bb0a9036b74ef01cd17919ccfec732077aa77d28f2056dca8d026a9c63c4"
SPLIT_SHA256 = "06eaf1493e42f2fa9ff5dd36959ef30842cd3426ccd82e21b633edd9289cbfb2"
MANIFEST_SHA256 = "4231440e45866c165bbc2a47e5e174901634e46373b0f866efb0f1a1fa9c6e3d"

EXPECTED_HEADERS = ["row_id", "group_id", "split", "label", "source", "exact_record_hash"]
EXPECTED_DATASET_ROWS = 1143
EXPECTED = {"dev": (282, 38), "test": (861, 114)}


class Stop(Exception):
    """Controlled stop. The message is a fixed stage label, never data."""


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split())


def raw(text: str) -> str:
    return text


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="group_id correspondence check (J17 D2).")
    p.add_argument("--dataset", type=Path, required=True)
    p.add_argument("--split", type=Path, required=True)
    p.add_argument("--manifest", type=Path, required=True)
    return p.parse_args(argv)


class UnionFind:
    def __init__(self, n: int) -> None:
        self.parent = list(range(n))

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def components(hyps: list[str], prems: list[str], norm) -> list[int]:
    n = len(hyps)
    uf = UnionFind(n)
    first_h: dict[str, int] = {}
    first_p: dict[str, int] = {}
    for i in range(n):
        h, p = norm(hyps[i]), norm(prems[i])
        if h in first_h:
            uf.union(i, first_h[h])
        else:
            first_h[h] = i
        if p in first_p:
            uf.union(i, first_p[p])
        else:
            first_p[p] = i
    return [uf.find(i) for i in range(n)]


def equivalence(comp_of: list[int], group_of: list[str]) -> dict:
    groups_by_comp: dict[int, set] = defaultdict(set)
    comps_by_group: dict[str, set] = defaultdict(set)
    for c, g in zip(comp_of, group_of):
        groups_by_comp[c].add(g)
        comps_by_group[g].add(c)
    multi_g = sum(1 for s in groups_by_comp.values() if len(s) > 1)
    multi_c = sum(1 for s in comps_by_group.values() if len(s) > 1)
    return {
        "components": len(groups_by_comp),
        "group_ids": len(comps_by_group),
        "components_mapping_to_more_than_one_group_id": multi_g,
        "group_ids_mapping_to_more_than_one_component": multi_c,
        "equivalent": multi_g == 0 and multi_c == 0,
    }


def run(args: argparse.Namespace) -> bool:
    dataset = args.dataset.resolve()
    split = args.split.resolve()
    manifest = args.manifest.resolve()

    # Step 1: locked-source hashes
    if sha256_file(dataset) != DATASET_SHA256:
        raise Stop("dataset_hash_mismatch")
    if sha256_file(split) != SPLIT_SHA256:
        raise Stop("split_hash_mismatch")
    if sha256_file(manifest) != MANIFEST_SHA256:
        raise Stop("manifest_hash_mismatch")
    print("hash_check: PASS")

    # Dataset: only hypothesis and premise are used
    lines = dataset.read_text(encoding="utf-8").splitlines()
    if len(lines) != EXPECTED_DATASET_ROWS:
        raise Stop("dataset_row_count_unexpected")
    hyps: list[str] = []
    prems: list[str] = []
    try:
        for line in lines:
            o = json.loads(line)
            hyps.append(o["hypothesis"])
            prems.append(o["premise"])
    except (KeyError, json.JSONDecodeError, TypeError):
        raise Stop("dataset_record_unreadable") from None
    if not all(isinstance(x, str) for x in hyps + prems):
        raise Stop("dataset_text_field_not_string")

    # Split: headers, row_id coverage
    with split.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        if list(reader.fieldnames or []) != EXPECTED_HEADERS:
            raise Stop("split_headers_unexpected")
        split_rows = list(reader)
    try:
        ids = [int(r["row_id"]) for r in split_rows]
    except ValueError:
        raise Stop("split_row_id_unreadable") from None
    # Step 2
    if len(ids) != len(set(ids)):
        raise Stop("split_row_id_not_unique")
    if set(ids) != set(range(len(lines))):
        raise Stop("split_row_id_not_full_zero_based_index")

    group_of = [""] * len(lines)
    split_of = [""] * len(lines)
    for r, i in zip(split_rows, ids):
        group_of[i] = r["group_id"]
        split_of[i] = r["split"]
    if any(g == "" for g in group_of):
        raise Stop("empty_group_id")

    # Step 5: split integrity
    integrity_ok = True
    for name, (exp_rows, exp_groups) in EXPECTED.items():
        rows_n = sum(1 for s in split_of if s == name)
        groups_n = len({g for g, s in zip(group_of, split_of) if s == name})
        ok = rows_n == exp_rows and groups_n == exp_groups
        integrity_ok &= ok
        print(f"split.{name}: rows={rows_n} group_ids={groups_n} matches_expected={ok}")
    other_rows = sum(1 for s in split_of if s not in EXPECTED)
    splits_by_group: dict[str, set] = defaultdict(set)
    for g, s in zip(group_of, split_of):
        splits_by_group[g].add(s)
    shared = sum(1 for s in splits_by_group.values() if len(s) > 1)
    integrity_ok &= other_rows == 0 and shared == 0
    print(f"split.rows_with_other_split_values: {other_rows}")
    print(f"split.group_ids_in_more_than_one_split: {shared}")

    # Steps 3-4: primary (normalized) equivalence
    comp_norm = components(hyps, prems, normalize)
    eq = equivalence(comp_norm, group_of)
    for k, v in eq.items():
        print(f"primary_normalized.{k}: {v}")

    comps_by_split: dict[int, set] = defaultdict(set)
    for c, s in zip(comp_norm, split_of):
        comps_by_split[c].add(s)
    crossing = sum(1 for s in comps_by_split.values() if len(s) > 1)
    print(f"primary_normalized.components_spanning_more_than_one_split: {crossing}")

    # Aggregate descriptive statistics of reconstructed components
    sizes: dict[int, int] = defaultdict(int)
    hyp_sets: dict[int, set] = defaultdict(set)
    for i, c in enumerate(comp_norm):
        sizes[c] += 1
        hyp_sets[c].add(normalize(hyps[i]))
    size_values = list(sizes.values())
    print(f"primary_normalized.component_size_median: {statistics.median(size_values)}")
    print(f"primary_normalized.component_size_max: {max(size_values)}")
    print("primary_normalized.components_with_more_than_one_hypothesis: "
          f"{sum(1 for s in hyp_sets.values() if len(s) > 1)}")

    # Diagnostic variant: raw equality (never replaces the primary result)
    eq_raw = equivalence(components(hyps, prems, raw), group_of)
    for k, v in eq_raw.items():
        print(f"diagnostic_raw.{k}: {v}")

    passed = eq["equivalent"] and integrity_ok and crossing == 0
    print(f"split_integrity_ok: {integrity_ok}")
    print("RESULT: PASS" if passed else "RESULT: FAIL")
    return passed


def main(argv: list[str] | None = None) -> int:
    try:
        passed = run(parse_args(sys.argv[1:] if argv is None else argv))
        return 0 if passed else 1
    except Stop as stop:
        print(f"STOP: {stop}")
        return 2
    except Exception as exc:  # noqa: BLE001
        # never print exception messages or tracebacks: they may contain data
        print(f"STOP: unexpected_error type={type(exc).__name__}")
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
