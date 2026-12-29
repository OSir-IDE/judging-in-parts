"""C1 RefNLI - candidate reconstruction of the development-input materialization.

STATUS: CANDIDATE FOR REVIEW (v2). Not executed. Not the original script.

Exit codes: 0 = PASS (byte-identical and SHA-256 match); 1 = FAIL (comparison
completed, mismatch); 2 = controlled STOP; 3 = unexpected error.

Purpose
-------
Reproduce, byte for byte, the frozen development input file
    data/refnli_c1/refnli_dev_inputs.jsonl
    SHA-256 cd2dbc669cf3da4ae3d53cd9d4f4fb6420e3c81cc6953d3f8cfdefae0c02b551
from the locked RefNLI dataset and split, writing only to a new external
temporary directory. A byte-identical result validates this procedure on the
development data; it does not prove that it is the script originally run.

Provenance of each step (see the review notes accompanying this file)
---------------------------------------------------------------------
[RECOVERED]     taken from the historical "version B" procedure in the chat
[RECONSTRUCTED] added for safety or isolation; absent from the historical text

Development mode only. There is no test mode in this candidate.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

# [RECOVERED] frozen hashes
DATASET_SHA256 = "7f66bb0a9036b74ef01cd17919ccfec732077aa77d28f2056dca8d026a9c63c4"
SPLIT_SHA256 = "06eaf1493e42f2fa9ff5dd36959ef30842cd3426ccd82e21b633edd9289cbfb2"
FROZEN_DEV_SHA256 = "cd2dbc669cf3da4ae3d53cd9d4f4fb6420e3c81cc6953d3f8cfdefae0c02b551"

EXPECTED_DEV_ROWS = 282
OUTPUT_FILENAME = "refnli_dev_inputs.reconstructed.jsonl"
PROJECT_ROOT = Path(__file__).resolve().parent
FROZEN_DEV_PATH = PROJECT_ROOT / "data" / "refnli_c1" / "refnli_dev_inputs.jsonl"


class Stop(Exception):
    """Controlled stop. The message is a fixed stage label, never data."""


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def is_within(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def parse_args(argv: list[str]) -> argparse.Namespace:
    # [RECONSTRUCTED] operator-supplied paths, no defaults
    p = argparse.ArgumentParser(description="Dev-input reconstruction candidate (dev only).")
    p.add_argument("--dataset", type=Path, required=True)
    p.add_argument("--split", type=Path, required=True)
    p.add_argument("--output-dir", type=Path, required=True)
    return p.parse_args(argv)


def run(args: argparse.Namespace) -> bool:
    dataset = args.dataset.resolve()
    split = args.split.resolve()
    out_dir = args.output_dir.resolve()

    # [RECONSTRUCTED] isolation of the output
    if is_within(out_dir, PROJECT_ROOT):
        raise Stop("output_dir_inside_project")
    if out_dir.exists():
        raise Stop("output_dir_already_exists")

    # [RECOVERED] dataset hash check; [RECONSTRUCTED] it now stops on mismatch
    if sha256_file(dataset) != DATASET_SHA256:
        raise Stop("dataset_hash_mismatch")
    # [RECONSTRUCTED] split hash check (historically only printed, not enforced)
    if sha256_file(split) != SPLIT_SHA256:
        raise Stop("split_hash_mismatch")
    # [RECONSTRUCTED] frozen dev file integrity before comparison
    if sha256_file(FROZEN_DEV_PATH) != FROZEN_DEV_SHA256:
        raise Stop("frozen_dev_hash_mismatch")

    # [RECOVERED] dataset read as UTF-8 text, split into lines
    lines = dataset.read_text(encoding="utf-8").splitlines()

    # [RECOVERED] split read with csv.DictReader, UTF-8
    with split.open(encoding="utf-8", newline="") as fh:
        split_rows = list(csv.DictReader(fh))

    # [RECOVERED] row_id parsed as int
    try:
        ids = [int(r["row_id"]) for r in split_rows]
    except (KeyError, ValueError):
        raise Stop("split_row_id_unreadable") from None

    # [RECONSTRUCTED] stronger than the historical min/max check:
    # unique row_id values covering exactly 0 .. N-1, N = dataset line count
    if len(ids) != len(set(ids)):
        raise Stop("split_row_id_not_unique")
    if set(ids) != set(range(len(lines))):
        raise Stop("split_row_id_not_full_zero_based_index")

    # [RECOVERED] selection split == "dev", ascending numeric order
    try:
        dev_ids = sorted(int(r["row_id"]) for r in split_rows if r["split"] == "dev")
    except KeyError:
        raise Stop("split_column_missing") from None
    # [RECONSTRUCTED] exact count
    if len(dev_ids) != EXPECTED_DEV_ROWS:
        raise Stop("dev_row_count_mismatch")

    # [RECONSTRUCTED] new external output only
    out_dir.mkdir(parents=True, exist_ok=False)
    out_path = out_dir / OUTPUT_FILENAME
    if out_path.resolve() == FROZEN_DEV_PATH.resolve():
        raise Stop("output_would_overwrite_frozen_dev")

    # [RECOVERED] projection, key order, serialization and line terminator:
    # json.dumps(..., ensure_ascii=False) with default separators, "\n" after
    # each record, file opened with encoding="utf-8", newline="\n" (no BOM).
    # Texts are taken exactly as parsed; no normalization.
    try:
        with out_path.open("x", encoding="utf-8", newline="\n") as f:
            for i in dev_ids:
                o = json.loads(lines[i])
                f.write(json.dumps({
                    "row_id": i,
                    "hypothesis": o["hypothesis"],
                    "premise": o["premise"],
                    "source": o["source"],
                }, ensure_ascii=False) + "\n")
    except (KeyError, json.JSONDecodeError):
        raise Stop("dataset_record_unreadable") from None

    # [RECONSTRUCTED] verification against the frozen artifact
    written = out_path.read_bytes()
    frozen = FROZEN_DEV_PATH.read_bytes()
    reconstructed_sha = hashlib.sha256(written).hexdigest()
    byte_identical = written == frozen
    hash_match = reconstructed_sha == FROZEN_DEV_SHA256

    # [RECONSTRUCTED] console: counts, hashes and outcome only
    print(f"dataset_lines: {len(lines)}")
    print(f"split_rows: {len(split_rows)}")
    print(f"dev_rows_written: {len(dev_ids)}")
    print(f"reconstructed_bytes: {len(written)}")
    print(f"frozen_bytes: {len(frozen)}")
    print(f"reconstructed_sha256: {reconstructed_sha}")
    print(f"frozen_sha256: {FROZEN_DEV_SHA256}")
    print(f"byte_identical: {byte_identical}")
    print(f"sha256_match: {hash_match}")
    passed = byte_identical and hash_match
    print("RESULT: PASS" if passed else "RESULT: FAIL")
    return passed


def main(argv: list[str] | None = None) -> int:
    try:
        passed = run(parse_args(sys.argv[1:] if argv is None else argv))
        # [RECONSTRUCTED] a completed comparison that fails must not exit 0
        return 0 if passed else 1
    except Stop as stop:
        # [RECONSTRUCTED] fixed stage label only; no data in the message
        print(f"STOP: {stop}")
        return 2
    except Exception as exc:  # noqa: BLE001
        # [RECONSTRUCTED] never print exception messages or tracebacks:
        # they may contain dataset content
        print(f"STOP: unexpected_error type={type(exc).__name__}")
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
