"""C1 analysis v1: verified loading and order of phase P8.

Implements protocol/c1_analysis_completion_spec_v1.md. Launched by the operator
only, once, after the output manifest has been committed (P7):

  python -I -B c1_analysis_v1.py --campaign-root PATH --p7-commit HASH
      --dataset PATH --split PATH

The two sibling modules are executed only from bytes whose hashes are written
here. Importing this file has no side effect.
"""
from __future__ import annotations

import argparse
import hashlib
import signal
import sys
import types
import warnings
from pathlib import Path

MODULES = {    # in loading order
    "c1_analysis_numeric_v1.py":
        "d3eb4d457e121bf17a226013b08767ea9f36083c65495e445049c30f27981100",
    "c1_analysis_io_v1.py":
        "80f7e4b043b756e0d34413e8624745b46f91ca874a053139a4bd46d9ef767b45",
}
NAMESPACE = "c1_analysis_"
PERMITTED = {*MODULES, "c1_analysis_v1.py", "c1_analysis_synthetic_tests_v1.py"}
OPTIONS = ("campaign-root", "p7-commit", "dataset", "split")


class Stop(Exception):
    """Controlled STOP before the I/O module is available."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


class SafeParser(argparse.ArgumentParser):
    """Usage errors never repeat what the operator typed."""

    def error(self, message):
        raise Stop("arguments_invalid")


def parse_arguments(argv):
    parser = SafeParser(add_help=False, allow_abbrev=False)
    for name in OPTIONS:
        parser.add_argument("--" + name, action="append", required=True)
    values = vars(parser.parse_args(argv))
    if any(len(items) != 1 for items in values.values()):
        raise Stop("arguments_invalid")
    return {name: items[0] for name, items in values.items()}


def load_modules(root):
    """Hash both files before executing either. Returns their bytes and modules."""
    try:
        unexpected = any(entry.name.casefold().startswith(NAMESPACE)
                         and entry.name not in PERMITTED for entry in root.iterdir())
        sources = {name: (root / name).read_bytes() for name in MODULES}
    except OSError as exc:
        raise Stop("program_identity") from exc
    if unexpected or any(hashlib.sha256(raw).hexdigest() != MODULES[name]
                         for name, raw in sources.items()):
        raise Stop("program_identity")
    loaded = []
    for name, raw in sources.items():
        module = types.ModuleType(Path(name).stem)
        module.__file__ = str(root / name)
        if loaded:
            module.numeric = loaded[0]    # the explicit dependency of the I/O module
        sys.modules[module.__name__] = module
        exec(compile(raw, module.__file__, "exec", dont_inherit=True), module.__dict__)
        loaded.append(module)
    return sources, *loaded


class Messages:
    """Warnings go to errors.log. Those issued before it exists are kept for it."""

    def __init__(self):
        self.pending, self.output = [], None

    def show(self, message, category, filename, lineno, file=None, line=None):
        text = warnings.formatwarning(message, category, filename, lineno, line)
        if self.output is None:
            self.pending.append(text)
        else:
            self.output.note(text)

    def attach(self, output):
        self.output = output
        for text in self.pending:
            output.note(text)

    def fail(self):
        """No result remains after a failure, whenever it occurs. Ctrl+C is ignored meanwhile."""
        if self.output is None:
            return
        handler = signal.signal(signal.SIGINT, signal.SIG_IGN)
        try:
            self.output.withdraw()
        finally:
            try:
                self.output.exception()
                self.output.close()
            finally:
                signal.signal(signal.SIGINT, handler)


def analyse(options, root, own_bytes, sources, io, messages, say):
    """Completion specification section 4, steps 1-13."""
    started = io.utc_now()
    campaign, gold_paths = io.check_locations(
        root, options["campaign_root"], options["dataset"], options["split"])
    say("program and options verified")
    repository = io.Repository(root, options["p7_commit"])
    io.check_programs(repository, {io.ENTRY: own_bytes, **sources})
    parse_output = io.load_parser(repository)
    manifest, manifest_sha256 = io.read_manifest(repository, campaign)
    say(f"output manifest equal to the P7 commit: {manifest_sha256}")
    environment = io.check_environment(repository, manifest)
    say("environment verified")
    files, folders = io.read_campaign(campaign, manifest)
    say(f"inventory verified: {len(files)} files")
    rows = io.read_input(files, manifest)
    segments = io.read_segments(files, folders, manifest, environment["reference_sha256"])
    records = io.read_records(files, segments, rows, manifest)
    parses = io.check_parses(records, parse_output)
    baseline = io.check_baseline(records)
    io.check_aggregates(segments, records, parses, baseline, manifest)
    say(f"campaign verified: {len(segments)} segments, {len(records.payloads)} records")
    matrix = io.read_matrix(repository)
    say("bootstrap matrix verified")

    output = io.Output(campaign)
    messages.attach(output)
    say("opening gold sources")
    gold = io.read_sources(gold_paths)
    test = io.read_split(gold["split"], rows)
    io.check_dataset(gold["dataset"], rows, test)
    say(f"gold labels verified: {len(test)} rows")
    result = io.aggregate(rows, test, parses, baseline, matrix)
    aggregate_sha256 = output.write(io.AGGREGATE, result)
    programs = {io.ENTRY: own_bytes, **sources}
    output.write(io.OPERATIONAL_METADATA, io.pretty({
        "report_type": "c1_analysis_operational_metadata", "report_version": 1,
        "status": "completed", "started_at": started, "finished_at": io.utc_now(),
        "p7_commit": repository.commit, "output_manifest_sha256": manifest_sha256,
        "program_sha256": {**{name: io.sha256(raw) for name, raw in programs.items()},
                           io.R23: io.FIXED_SHA256[io.R23]},
        "input_sha256": {
            "test_input": manifest["identities"]["test_input_sha256"],
            "bootstrap_matrix": io.FIXED_SHA256[io.MATRIX],
            "d_rule_table": io.FIXED_SHA256[io.TRUTH_TABLE]},
        "gold_provenance": {
            "dataset_sha256": io.sha256(gold["dataset"]),
            "split_sha256": io.sha256(gold["split"]),
            "rows_compared": len(test), "labels_equal": True},
        "environment": environment, "windows_full_build": io.windows_full_build(),
        "aggregate_sha256": aggregate_sha256}))
    output.publish()
    output.close()
    say(f"P8 COMPLETED\naggregate SHA-256: {aggregate_sha256}")


def console(text):
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def main(argv=None, say=console):
    messages = Messages()
    controlled = [Stop]
    try:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("default")
                warnings.showwarning = messages.show
                if not sys.flags.isolated:
                    raise Stop("isolated_python_required")
                sys.dont_write_bytecode = True
                options = parse_arguments(argv)
                own_path = Path(__file__).resolve()
                own_bytes = own_path.read_bytes()
                sources, numeric, io = load_modules(own_path.parent)
                controlled += [numeric.NumericStop, io.Stop]
                analyse(options, own_path.parent, own_bytes, sources, io, messages, say)
            return 0
        except BaseException:
            messages.fail()
            raise
    except tuple(controlled) as stop:
        say(f"P8 STOP: {stop.code}")
        return 2
    except KeyboardInterrupt:
        say("P8 INTERRUPTED")
        return 130
    except Exception as exc:
        say(f"P8 ERROR: unexpected [{type(exc).__name__}]")
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
