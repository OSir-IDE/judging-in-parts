"""C1 PC5 builder: synthetic tests (completion specification section 8).

Run: python -I -B c1_build_pre_campaign_manifest_tests_v1.py --project-root <study>
     [test classes or tests]

Every case uses a temporary Git repository with copies of the frozen files listed in
the specification and invented reports. The study repository is only read. No model
runs and no development, test or gold row is opened.
"""
import argparse
import contextlib
import copy
import hashlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
BUILDER = "c1_build_pre_campaign_manifest_v1.py"
TESTS = Path(__file__).name
SPECIFICATION = "protocol/c1_pc5_builder_completion_spec_v1.md"
MANIFEST = "protocol/c1_pre_campaign_manifest_v1.json"
ENVIRONMENT = "protocol/c1_execution_environment_reference_v2.json"
P0_TOOL = "c1_p0_materialize_test_inputs_v1.py"
RUNNER = "c1_test_runner_v1.py"
R23 = "c1_j13_runner_v4.py"
BASELINE = "c1_nli_baseline_checks_v1.py"
TABLE = "protocol/c1_test_runner_r1_binding_table_v2.json"
# Named by the reports, not in the inventory. The matrix is replaced by invented bytes.
TRUTH = "protocol/d_rule_truth_table_v1.csv"
MATRIX = "protocol/j10_bootstrap_component_indices_v1.npy"
MODELS_POLICY = "protocol/j11_primary_model_set_backend_policy_v2.json"
RUNNER_FILES = """
c1_j13_runner_v4.py
c1_llm_load_check_v1.py
c1_nli_baseline_checks_v1.py
c1_test_runner_tests_v1.py
c1_test_runner_v1.py
protocol/c1_analysis_external_artifact_contract_v6.md
protocol/c1_execution_amendment_v1.md
protocol/c1_execution_environment_reference_v2.json
protocol/c1_p0_materialization_report_schema_v1.json
protocol/c1_test_runner_gate_payload_fixture_contract_candidate_v3.json
protocol/c1_test_runner_gate_payload_schema_candidate_v3.json
protocol/c1_test_runner_r1_binding_table_candidate_v1.json
protocol/c1_test_runner_r1_binding_table_v2.json
protocol/d_rule_truth_table_v1.csv
protocol/j17_test_execution_spec_v12.txt""".split()
ANALYSIS_FILES = RUNNER_FILES + """
c1_analysis_io_v1.py
c1_analysis_numeric_v1.py
c1_analysis_synthetic_tests_v1.py
c1_analysis_v1.py
protocol/c1_analysis_numeric_fixture_contract_v2.json
protocol/c1_analysis_numeric_golden_payload_v1.json
protocol/c1_analysis_numeric_result_contract_v2.md
protocol/c1_analysis_numeric_result_schema_v1.json
protocol/j10_bootstrap_component_indices_v1.npy
protocol/j11_primary_model_set_backend_policy_v2.json""".split()
MODELS = ["qwen2.5_7b_instruct", "llama3.1_8b_instruct", "gemma2_9b_it",
          "mistral_7b_instruct_v0.3"]
ENCODING = "protocol/c1_nli_encoding_reference_v1.json"
TECHNICAL = "audit/c1_nli_baseline_technical_report_v1.json"
ANALYSIS = "audit/c1_analysis_pc3_synthetic_validation_v1.json"
SYNTHETIC = "audit/c1_test_runner_synthetic_report_v1.json"
CHECK = "audit/c1_test_runner_check_report_v1.json"
OPTIONS = {"--baseline-report-sha256": TECHNICAL, "--encoding-reference-sha256": ENCODING,
           "--analysis-report-sha256": ANALYSIS,
           "--runner-synthetic-report-sha256": SYNTHETIC,
           "--runner-check-report-sha256": CHECK}
KINDS = {TECHNICAL: "baseline_technical_report", ENCODING: "nli_encoding_reference",
         ANALYSIS: "analysis_verification_report", SYNTHETIC: "runner_dry_run_report",
         CHECK: "runner_dry_run_report"}
SECRET = "INVENTEDTEXT"
SOURCES, STUDY, ANNEX = {}, {}, {}
LAB = None


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def load(name, raw, path):
    module = types.ModuleType(name)
    module.__file__ = str(path)
    sys.modules[name] = module
    exec(compile(raw, str(path), "exec", dont_inherit=True), module.__dict__)
    return module


def dump(value):
    return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()


def git(root, *arguments):
    environment = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    return subprocess.run(
        ["git", "-c", "user.name=invented", "-c", "user.email=invented@example.invalid",
         "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", "-c", "core.hooksPath=",
         "-C", str(root), *arguments],
        check=True, capture_output=True, env=environment).stdout.decode().strip()


def read_annex():
    """{path: (kind, sha256)} written in the specification, independent of the builder."""
    kind, text = None, SOURCES[SPECIFICATION].decode("utf-8")
    for line in text[text.index("## Annex"):].splitlines():
        if title := re.fullmatch(r"\*\*`(\w+)` \(\d+\)\*\*", line):
            kind = title[1]
        elif row := re.fullmatch(r"\| `(.+)` \| `([0-9a-f]{64})` \|", line):
            ANNEX[row[1]] = (kind, row[2])


class Lab:
    """The committed repository from which every case starts."""

    def __init__(self, folder):
        self.folder, self.count = folder, 0
        self.base = folder / "base"
        self.base.mkdir()
        git(self.base, "init", "-q")
        for path, raw in {**STUDY, BUILDER: SOURCES[BUILDER], TESTS: SOURCES[TESTS],
                          SPECIFICATION: SOURCES[SPECIFICATION]}.items():
            self.put(self.base, path, raw)
        self.commit(self.base)
        self.reports = self.invented_reports()
        self.commits = {}
        for paths in ((ENCODING, TECHNICAL), (ANALYSIS,), (SYNTHETIC, CHECK)):    # PC2-PC4
            for path in paths:
                self.put(self.base, path, dump(self.reports[path]))
            self.commits[paths[0]] = self.commit(self.base)
            if paths[0] == ANALYSIS:
                self.reports[CHECK]["project_head"] = self.commits[ANALYSIS]

    @staticmethod
    def put(root, path, raw):
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_bytes(raw)

    @staticmethod
    def commit(root):
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "invented")
        return git(root, "rev-parse", "HEAD")

    def invented_reports(self):
        runtime = json.loads(STUDY[ENVIRONMENT])["runtime"]
        digest = {path: sha(raw) for path, raw in STUDY.items()}
        encoding = {"report_type": "c1_nli_encoding_reference", "schema_version": 1,
                    "producer_sha256": digest[BASELINE],
                    "rows": [{"row_id": number, "input_token_count": 9,
                              "encoded_input_sha256": sha(str(number).encode())}
                             for number in range(3, 23)]}
        packages = {item["field"]: item["expected"]
                    for item in json.loads(STUDY[TABLE])["active_runtime"]}
        return {
            ENCODING: encoding,
            TECHNICAL: {
                "report_type": "c1_nli_baseline_technical_report", "schema_version": 1,
                "status": "passed", "producer_sha256": digest[BASELINE],
                "encoding_reference_sha256": sha(dump(encoding)), "gold_accessed": False,
                "test_accessed": False, "limitations": ["unexpected_synthetic_label"],
                "environment": {**runtime, "windows_full_build": "26300.1"},
                "effective_configuration": {"invented": 1.5, "runtime": dict(packages)}},
            ANALYSIS: {
                "report_type": "c1_analysis_pc3_synthetic_validation", "report_version": 1,
                "status": "PASS", "selection": "all", "tests_run": 82, "subtests_run": 1605,
                "environment_equals_reference": True, "environment": dict(runtime),
                "tests": {f"Invented.test_{number}": "passed" for number in range(82)},
                "sha256": {path: digest[path] for path in ANALYSIS_FILES}},
            SYNTHETIC: {
                "status": "PASS", "selection": "all", "tests_run": 87, "subtests_run": 1199,
                "runtime": {"python": runtime["python_version"],
                            "numpy": runtime["numpy_version"], "torch": packages["pytorch"],
                            "platform": "Windows-11-10.0.26300-SP0"},
                "sha256": {path: digest[path] for path in RUNNER_FILES}},
            CHECK: {
                "report_type": "c1_test_runner_check", "schema_version": 1,
                "status": "passed", "runner_sha256": digest[RUNNER],
                "parser_runner_sha256": digest[R23],
                "baseline_module_sha256": digest[BASELINE], "environment": dict(runtime),
                "runtime": dict(packages), "rendering_comparisons_matched": 320,
                "encoding_comparisons_matched": 20,
                **{name: {model: {"file": sha(model.encode())} for model in MODELS}
                   for name in ("llm_local_files", "llm_weights")},
                "weights_loaded": False, "test_input_read": False, "gold_accessed": False}}

    def copy(self):
        self.count += 1
        root = self.folder / f"case{self.count}"
        shutil.copytree(self.base, root)
        return root


def arguments(root, **replaced):
    """The reviewed hashes, taken from the committed reports."""
    values = []
    for option, path in OPTIONS.items():
        location = root / path
        values += [option, replaced.get(option) or (
            sha(location.read_bytes()) if location.is_file() else "0" * 64)]
    return values


class Case(unittest.TestCase):
    maxDiff = None

    def run_builder(self, root, argv=None, change=None):
        """(exit code, console). The Git state must never change."""
        builder = load("builder", (root / BUILDER).read_bytes(), root / BUILDER)
        lines = []
        index = (root / ".git/index").read_bytes()
        head = git(root, "rev-parse", "HEAD")
        with (change(builder) if change else contextlib.nullcontext()):
            code = builder.main(arguments(root) if argv is None else argv,
                                root / BUILDER, lines.append)
        self.assertEqual((root / ".git/index").read_bytes(), index)
        self.assertEqual(git(root, "rev-parse", "HEAD"), head)
        self.assertNotIn(SECRET, "\n".join(lines))
        return code, "\n".join(lines)

    def stops(self, root, expected, **options):
        before = self.untracked(root)
        code, console = self.run_builder(root, **options)
        self.assertEqual((code, console), (2, "STOP: " + expected))
        self.assertEqual(self.untracked(root), before)

    @staticmethod
    def untracked(root):
        return git(root, "status", "--porcelain", "--untracked-files=all")


class CompleteRun(Case):
    def expected(self, root):
        """The manifest computed from the annex and the committed files."""
        entries = {**ANNEX, TESTS: ("code", sha(SOURCES[TESTS])),
                   BUILDER: ("code", sha(SOURCES[BUILDER])),
                   SPECIFICATION: ("specification", sha(SOURCES[SPECIFICATION])),
                   **{path: (kind, sha((root / path).read_bytes()))
                      for path, kind in KINDS.items()}}
        lines = ['{', '  "artifacts": [']
        for number, path in enumerate(sorted(entries), 1):
            kind, digest = entries[path]
            lines += ['    {', f'      "kind": "{kind}",', f'      "path": "{path}",',
                      f'      "sha256": "{digest}"',
                      '    }' + ("," if number < len(entries) else "")]
        lines += ['  ],', '  "manifest_type": "c1_pre_campaign_manifest",',
                  '  "schema_version": 1', '}', '']
        return len(entries), "\n".join(lines).encode()

    def test_two_runs_give_the_expected_bytes(self):
        for _ in range(2):
            root = LAB.copy()
            (root / "untracked.txt").write_text(SECRET)
            before = self.untracked(root)
            code, console = self.run_builder(root)
            count, raw = self.expected(root)
            self.assertEqual((code, count), (0, 65), console)
            self.assertEqual((root / MANIFEST).read_bytes(), raw)
            self.assertEqual(console.splitlines(), [
                "commit: " + git(root, "rev-parse", "HEAD"),
                "analysis_verification_report: 1", "baseline_technical_report: 1",
                "code: 16", "nli_encoding_reference: 1", "reference: 15",
                "runner_dry_run_report: 2", "specification: 29",
                "limitations declared by the PC2 report: 1",
                f"{sha(SOURCES[BUILDER])}  {BUILDER}",
                "PC5 CANDIDATE WRITTEN: 65 entries", f"{sha(raw)}  {MANIFEST}"])
            self.assertEqual(sorted(self.untracked(root).splitlines()),
                             sorted([*before.splitlines(), "?? " + MANIFEST]))

    def test_real_readers_accept_the_committed_manifest(self):
        root = LAB.copy()
        (root / "DECISIONS.md").write_text("invented")    # required by the P0 tool
        LAB.commit(root)
        self.assertEqual(self.run_builder(root)[0], 0)
        LAB.commit(root)
        digest = sha((root / MANIFEST).read_bytes())
        tool = load("p0_tool", STUDY[P0_TOOL], root / P0_TOOL)
        self.assertEqual(tool.verify_repository(root / MANIFEST)[1]["pc5_sha256"], digest)
        runner = load("runner", STUDY[RUNNER], root / RUNNER)
        project = runner.Project(root, root / RUNNER)
        project.load_pc5(MANIFEST)
        self.assertEqual((project.pc5_sha256, len(project.artifacts)), (digest, 65))
        runner.verify_rehearsal(types.SimpleNamespace(
            project=project, runner_sha256=sha(STUDY[RUNNER])))

    def test_inventory_equals_the_annex(self):
        builder = load("builder", SOURCES[BUILDER], HERE / BUILDER)
        inventory = {path: (kind, digest) for kind, files in builder.INVENTORY.items()
                     for path, digest in files.items()}
        self.assertEqual(inventory, {
            **ANNEX, TESTS: ("code", sha(SOURCES[TESTS])),
            SPECIFICATION: ("specification", sha(SOURCES[SPECIFICATION]))})
        self.assertEqual(len(ANNEX), 57)


class Artifacts(Case):
    REFERENCE = "audit/c1_split_structure_recon_validation_v2.json"

    def test_other_bytes(self):
        """Committed changes, so that only the hash can reveal them."""
        for path in (P0_TOOL, "protocol/c1_execution_amendment_v1.md", self.REFERENCE,
                     TESTS, ".gitattributes"):
            root = LAB.copy()
            LAB.put(root, path, (root / path).read_bytes() + b"\n")
            LAB.commit(root)
            with self.subTest(path):
                self.stops(root, "artifact_identity " + path)

    def test_not_committed_or_missing(self):
        for path in (R23, TECHNICAL):
            for kept in (True, False):
                root = LAB.copy()
                raw = (root / path).read_bytes()
                git(root, "rm", "-q", path)
                LAB.commit(root)
                if kept:
                    LAB.put(root, path, raw)
                argv = arguments(root, **({"--baseline-report-sha256": sha(raw)}
                                          if path == TECHNICAL else {}))
                with self.subTest(path, kept=kept):
                    self.stops(root, "artifact_identity " + path, argv=argv)

    def test_working_file_hidden_from_git(self):
        """Git reports no change, but the bytes differ from the commit."""
        root = LAB.copy()
        git(root, "update-index", "--assume-unchanged", R23)
        LAB.put(root, R23, b"other")
        self.stops(root, "artifact_identity " + R23)
        root = LAB.copy()
        git(root, "update-index", "--assume-unchanged", BUILDER)
        LAB.put(root, BUILDER, SOURCES[BUILDER] + b"\n")
        self.stops(root, "artifact_identity " + BUILDER)

    def test_blob_differs_from_the_working_file(self):
        root = LAB.copy()
        raw = (root / R23).read_bytes()
        LAB.put(root, R23, b"other")
        LAB.commit(root)
        git(root, "update-index", "--assume-unchanged", R23)
        LAB.put(root, R23, raw)
        self.stops(root, "artifact_identity " + R23)

    def test_builder_not_committed(self):
        root = LAB.copy()
        git(root, "rm", "-q", "--cached", BUILDER)
        git(root, "commit", "-q", "-m", "invented")
        self.stops(root, "artifact_identity " + BUILDER)

    def test_links_and_other_spelling(self):
        def second_name(root):
            os.link(root / R23, root.parent / (root.name + "_second"))

        def spelling(root):
            os.rename(root / R23, root / "other")
            os.rename(root / "other", root / R23.replace("runner", "Runner"))

        def folder(root):
            os.mkdir(root / "x")
            os.rename(root / "x", root / "x2")
            os.rename(root / "audit", root / "Audit2")
            os.rename(root / "Audit2", root / "Audit")
        for change, path in ((second_name, R23), (spelling, R23),
                             (folder, "audit/c1_analysis_pc3_synthetic_validation_v1.json")):
            root = LAB.copy()
            change(root)
            with self.subTest(change.__name__):
                self.assertEqual(git(root, "status", "--porcelain", "-uno"), "")
                self.stops(root, "artifact_identity " + path)

    def test_project_state(self):
        def changed(root):
            LAB.put(root, TRUTH, b"other")

        def staged(root):
            raw = (root / TRUTH).read_bytes()
            LAB.put(root, TRUTH, b"other")
            git(root, "add", TRUTH)
            LAB.put(root, TRUTH, raw)

        def staged_only(root):
            LAB.put(root, "new.txt", b"new")
            git(root, "add", "new.txt")

        def no_repository(root):
            os.rename(root / ".git", root.parent / (root.name + "_git"))
        for change in (changed, staged, staged_only):
            root = LAB.copy()
            change(root)
            with self.subTest(change.__name__):
                self.stops(root, "project_state")
        with self.subTest("folder inside another repository"):
            root = LAB.copy()
            inner = root / "inner"
            inner.mkdir()
            shutil.copy(root / BUILDER, inner)
            builder = load("builder", SOURCES[BUILDER], inner / BUILDER)
            lines = []
            self.assertEqual(builder.main(arguments(root), inner / BUILDER, lines.append), 2)
            self.assertEqual(lines, ["STOP: project_state"])
        with self.subTest("other program name"):
            root = LAB.copy()
            shutil.copy(root / BUILDER, root / "copy.py")
            builder = load("builder", SOURCES[BUILDER], root / "copy.py")
            lines = []
            self.assertEqual(builder.main(arguments(root), root / "copy.py", lines.append), 2)
            self.assertEqual(lines, ["STOP: project_state"])
        for found in (None, "inside"):
            root = LAB.copy()
            answer = found and str(root / "git.cmd")
            if found:    # it would work, but anyone could have written it
                (root / "git.cmd").write_text(f'@"{shutil.which("git")}" %*\n')
            with self.subTest("git", found=found):
                self.stops(root, "project_state", change=lambda builder: patch.object(
                    builder.shutil, "which", return_value=answer))
        with self.subTest("no repository"):
            root = LAB.copy()
            no_repository(root)
            builder = load("builder", SOURCES[BUILDER], root / BUILDER)
            lines = []
            self.assertEqual(builder.main(arguments(root), root / BUILDER, lines.append), 2)
            self.assertEqual(lines, ["STOP: project_state"])

    def test_git_variables_are_ignored(self):
        root = LAB.copy()
        with patch.dict(os.environ, {"GIT_DIR": str(LAB.folder / "absent")}):
            self.assertEqual(self.run_builder(root)[0], 0)


class Reports(Case):
    def altered(self, path, value, others=None):
        """A repository in which one report was committed with other content."""
        root = LAB.copy()
        LAB.put(root, path, value if type(value) is bytes else dump(value))
        for name, raw in (others or {}).items():
            LAB.put(root, name, raw)
        LAB.commit(root)
        return root

    def test_each_required_value(self):
        required = {
            ENCODING: ("report_type", "schema_version", "producer_sha256"),
            TECHNICAL: ("report_type", "schema_version", "status", "producer_sha256",
                        "encoding_reference_sha256", "gold_accessed", "test_accessed"),
            ANALYSIS: ("report_type", "report_version", "status", "selection", "tests_run",
                       "subtests_run", "environment_equals_reference"),
            SYNTHETIC: ("status", "selection", "tests_run", "subtests_run"),
            CHECK: ("report_type", "schema_version", "status", "runner_sha256",
                    "parser_runner_sha256", "baseline_module_sha256", "weights_loaded",
                    "rendering_comparisons_matched", "encoding_comparisons_matched",
                    "test_input_read", "gold_accessed", "project_head")}
        other = {bool: lambda value: not value, int: float, str: lambda value: "0" * 64}
        for path, names in required.items():
            for name in names:
                for missing in (True, False):
                    report = copy.deepcopy(LAB.reports[path])
                    if missing:
                        del report[name]
                    else:
                        report[name] = other[type(report[name])](report[name])
                    with self.subTest(path, name=name, missing=missing):
                        self.stops(self.altered(path, report), "report_contract " + path)

    def test_failed_or_partial_reports(self):
        cases = ((ANALYSIS, {"status": "FAIL"}), (ANALYSIS, {"status": "SELECTION"}),
                 (ANALYSIS, {"selection": ["T15Gold"]}), (ANALYSIS, {"tests_run": 81}),
                 (ANALYSIS, {"subtests_run": 1604}), (SYNTHETIC, {"status": "FAIL"}),
                 (SYNTHETIC, {"tests_run": 88}), (SYNTHETIC, {"subtests_run": 0}),
                 (TECHNICAL, {"schema_version": True}), (TECHNICAL, {"limitations": None}),
                 (TECHNICAL, {"gold_accessed": 0}),
                 (CHECK, {"rendering_comparisons_matched": 0}),
                 (CHECK, {"encoding_comparisons_matched": 19}))
        for path, change in cases:
            with self.subTest(path, **change):
                self.stops(self.altered(path, {**LAB.reports[path], **change}),
                           "report_contract " + path)

    def test_environment(self):
        for path in (TECHNICAL, ANALYSIS, CHECK):
            for name, value in LAB.reports[path]["environment"].items():
                if name == "windows_full_build":
                    continue
                for new in ("other", None):
                    report = copy.deepcopy(LAB.reports[path])
                    report["environment"][name] = new
                    if new is None:
                        del report["environment"][name]
                    if type(value) is int and new:
                        report["environment"][name] = float(value)
                    with self.subTest(path, name=name, new=new):
                        self.stops(self.altered(path, report), "report_contract " + path)
            with self.subTest(path, environment=None):
                self.stops(self.altered(path, {**LAB.reports[path], "environment": None}),
                           "report_contract " + path)
        for path, place in ((CHECK, ()), (TECHNICAL, ("effective_configuration",))):
            for name in (*LAB.reports[CHECK]["runtime"], None):
                report = copy.deepcopy(LAB.reports[path])
                holder = report[place[0]] if place else report
                if name is None:
                    del holder["runtime"]
                else:
                    holder["runtime"][name] = "other"
                with self.subTest(path, package=name):
                    self.stops(self.altered(path, report), "report_contract " + path)
        with self.subTest("no configuration"):
            self.stops(self.altered(TECHNICAL, {
                **LAB.reports[TECHNICAL], "effective_configuration": None}),
                "report_contract " + TECHNICAL)
        for change in ({"python": "3.14.4"}, {"numpy": "2.5.3"}, {"torch": "2.13.0+cu130"},
                       {"platform": "Windows-11-10.0.26200-SP0"}, None):
            report = copy.deepcopy(LAB.reports[SYNTHETIC])
            report["runtime"] = change and {**report["runtime"], **change}
            with self.subTest(SYNTHETIC, change=change):
                self.stops(self.altered(SYNTHETIC, report), "report_contract " + SYNTHETIC)

    def test_program_versions(self):
        """Each file that the frozen suites record is present, with its committed hash."""
        for path in (ANALYSIS, SYNTHETIC):
            for name in LAB.reports[path]["sha256"]:
                for new in (None, "0" * 64):
                    report = copy.deepcopy(LAB.reports[path])
                    report["sha256"][name] = new
                    if new is None:
                        del report["sha256"][name]
                    with self.subTest(path, name=name, new=new):
                        self.stops(self.altered(path, report), "report_contract " + path)
            with self.subTest(path, sha256=None):
                self.stops(self.altered(path, {**LAB.reports[path], "sha256": []}),
                           "report_contract " + path)

    def test_extra_names_are_never_requested(self):
        """Even with the right hash, for example the hash of a tracked result file."""
        extra, raw = "results/invented_rows.jsonl", b"invented"
        for path in (ANALYSIS, SYNTHETIC):
            report = copy.deepcopy(LAB.reports[path])
            report["sha256"][extra] = sha(raw)
            root = self.altered(path, report, {extra: raw})
            requested = []

            def change(builder):
                git_command = builder.Project.git

                def recorded(project, *arguments, data=None, **options):
                    requested.append(repr((arguments, data)))
                    return git_command(project, *arguments, data=data, **options)
                return patch.object(builder.Project, "git", recorded)
            with self.subTest(path):
                self.stops(root, "report_contract " + path, change=change)
                self.assertTrue(requested)
                self.assertNotIn("invented_rows", "".join(requested))

    def test_partial_evidence(self):
        """Reports whose status is good but whose content is not complete."""
        def rows(change):
            def edit(report):
                change(report["rows"])
            return ENCODING, edit

        def outcomes(change):
            return ANALYSIS, lambda report: change(report["tests"])

        def models(name, change):
            return CHECK, lambda report: change(report[name])
        cases = {
            "19 rows": rows(lambda value: value.pop()),
            "21 rows": rows(lambda value: value.append({"row_id": 99})),
            "one row twice": rows(lambda value: value.append({"row_id": 4})),
            "repeated row": rows(lambda value: value[0].update(row_id=4)),
            "row number as text": rows(lambda value: value[0].update(row_id="3")),
            "row number true": rows(lambda value: value[0].update(row_id=True)),
            "row not an object": rows(lambda value: value.__setitem__(0, 3)),
            "no rows": (ENCODING, lambda report: report.update(rows=None)),
            "one failed test": outcomes(lambda value: value.update(
                {"Invented.test_7": "failed"})),
            "one test fewer": outcomes(lambda value: value.pop("Invented.test_7")),
            "tests as a list": (ANALYSIS, lambda report: report.update(
                tests=["passed"] * 82))}
        for name in ("llm_local_files", "llm_weights"):
            cases.update({
                f"{name}: missing": (CHECK, lambda report, name=name: report.pop(name)),
                f"{name}: list": (CHECK, lambda report, name=name: report.update(
                    {name: MODELS})),
                f"{name}: one model fewer": models(name, lambda value: value.pop(MODELS[2])),
                f"{name}: other model": models(name, lambda value: value.update(
                    other=value.pop(MODELS[2]))),
                f"{name}: no file": models(name, lambda value: value.update(
                    {MODELS[3]: {}})),
                f"{name}: not an object": models(name, lambda value: value.update(
                    {MODELS[3]: ["file"]})),
                f"{name}: bad hash": models(name, lambda value: value[MODELS[0]].update(
                    file="A" * 64)),
                f"{name}: null hash": models(name, lambda value: value[MODELS[0]].update(
                    file=None))})
        for name, (path, edit) in cases.items():
            report = copy.deepcopy(LAB.reports[path])
            edit(report)
            with self.subTest(name):
                self.stops(self.altered(path, report), "report_contract " + path)

    def test_a_file_named_by_a_report_changed_later(self):
        """It is not in the inventory, so only the report can reveal it."""
        for raw in (b"other", None):
            root = LAB.copy()
            if raw is None:
                (root / TRUTH).unlink()
            else:
                LAB.put(root, TRUTH, raw)
            LAB.commit(root)
            with self.subTest(raw):
                self.stops(root, "report_contract " + ANALYSIS)

    def test_required_files_absent_or_empty(self):
        """Reports in the right order that declare what Git gives for such a path."""
        tree = "folder"
        listing = b"100644 file\0" + hashlib.sha1(b"blob 8\0invented").digest()
        for path in (TRUTH, MATRIX, MODELS_POLICY):
            for raw, digest in ((None, None), (b"", ""), (b"", sha(b"")),
                                (tree, sha(listing))):
                root = LAB.copy()
                (root / path).unlink()
                if raw is tree:
                    LAB.put(root, path + "/file", b"invented")
                elif raw is not None:
                    LAB.put(root, path, raw)
                for name in (ANALYSIS, SYNTHETIC):
                    report = copy.deepcopy(LAB.reports[name])
                    if path in report["sha256"]:
                        report["sha256"][path] = digest
                    LAB.put(root, name, dump(report))
                head = LAB.commit(root)
                LAB.put(root, CHECK, dump({**LAB.reports[CHECK], "project_head": head}))
                LAB.commit(root)
                with self.subTest(path, raw=raw, digest=digest):
                    self.stops(root, "report_contract " + ANALYSIS)

    def test_files_replaced_after_the_check(self):
        """The PC2 and PC3 files are valid, but the PC4 check followed other ones."""
        encoding = {**LAB.reports[ENCODING], "invented": 1}
        technical = {**LAB.reports[TECHNICAL], "encoding_reference_sha256": sha(dump(encoding))}
        for files in ({ENCODING: encoding, TECHNICAL: technical},
                      {TECHNICAL: {**LAB.reports[TECHNICAL], "limitations": []}},
                      {ANALYSIS: {**LAB.reports[ANALYSIS], "invented": 1}}):
            root = LAB.copy()
            for path, value in files.items():
                LAB.put(root, path, dump(value))
            LAB.commit(root)
            with self.subTest(list(files)):
                self.stops(root, "report_contract " + CHECK)

    def test_commit_of_the_check(self):
        """Before PC2 or PC3, outside the history of HEAD, unknown or abbreviated."""
        root = LAB.copy()
        first = git(root, "rev-list", "--max-parents=0", "HEAD")
        git(root, "switch", "-q", "-c", "other", LAB.reports[CHECK]["project_head"])
        LAB.put(root, "other.txt", b"other")
        other = LAB.commit(root)
        git(root, "switch", "-q", "-")
        for name, value in {"first": first, "before PC3": LAB.commits[ENCODING],
                            "unknown": "0" * 40, "other": other, "short": other[:12],
                            "HEAD": "HEAD", "option": "--help", "number": 1}.items():
            LAB.put(root, CHECK, dump({**LAB.reports[CHECK], "project_head": value}))
            LAB.commit(root)
            with self.subTest(name):
                self.stops(root, "report_contract " + CHECK)

    def test_documents(self):
        for path in KINDS:
            raw = dump(LAB.reports[path])
            cases = {
                "duplicate key": raw.replace(b"{", b'{"x": 1, "x": 1,', 1),
                "not a number": raw.replace(b"{", b'{"x": NaN,', 1),
                "infinite": raw.replace(b"{", b'{"x": 1e999,', 1),
                "BOM": b"\xef\xbb\xbf" + raw, "not UTF-8": raw.replace(b"{", b'{"\xff": 1,', 1),
                "list": b"[]", "empty": b"", "nested": b"[" * 200000}
            for name, value in cases.items():
                if name != "duplicate key" and path != CHECK:
                    continue
                with self.subTest(path, name=name):
                    self.stops(self.altered(path, value), "report_contract " + path)

    def test_reviewed_hash(self):
        """The committed report is valid, but it is not the reviewed one."""
        for option, path in OPTIONS.items():
            root = LAB.copy()
            with self.subTest(option):
                self.stops(root, "artifact_identity " + path,
                           argv=arguments(root, **{option: "1" * 64}))


class Boundary(Case):
    def test_existing_manifest(self):
        root = LAB.copy()
        LAB.put(root, MANIFEST, b"other")
        self.stops(root, "manifest_exists")
        self.assertEqual((root / MANIFEST).read_bytes(), b"other")
        LAB.commit(root)
        self.stops(root, "manifest_exists")
        git(root, "update-index", "--assume-unchanged", MANIFEST)
        os.remove(root / MANIFEST)
        self.stops(root, "manifest_exists")

    def test_manifest_created_meanwhile(self):
        root = LAB.copy()

        def change(builder):
            check = builder.check_reports

            def late(project, files):
                LAB.put(root, MANIFEST, b"other")
                return check(project, files)
            return patch.object(builder, "check_reports", late)
        self.assertEqual(self.run_builder(root, change=change), (2, "STOP: manifest_exists"))
        self.assertEqual((root / MANIFEST).read_bytes(), b"other")

    def test_failed_writes(self):
        """No failure ends with exit code 0, and the next launch stops."""
        for error, expected in ((OSError(SECRET), (2, "STOP: manifest_write")),
                                (KeyboardInterrupt(), (130, "INTERRUPTED")),
                                (ValueError(SECRET), (3, "ERROR: unexpected [ValueError]"))):
            root = LAB.copy()
            with self.subTest(expected[1]):
                self.assertEqual(self.run_builder(root, change=lambda builder: patch.object(
                    builder.os, "fsync", side_effect=error)), expected)
                self.stops(root, "manifest_exists")
        root = LAB.copy()

        def change(builder):
            read = builder.Path.read_bytes
            return patch.object(builder.Path, "read_bytes", lambda path: (
                b"other" if path.name == Path(MANIFEST).name else read(path)))
        with self.subTest("read-back"):
            self.assertEqual(self.run_builder(root, change=change),
                             (2, "STOP: manifest_write"))

    def test_arguments(self):
        root = LAB.copy()
        good = arguments(root)
        cases = {"none": [], "one missing": good[2:], "repeated": good + good[:2],
                 "uppercase": [good[0], "A" * 64, *good[2:]],
                 "short": [good[0], "a" * 63, *good[2:]], "text": [good[0], SECRET, *good[2:]],
                 "final LF": [good[0], good[1] + "\n", *good[2:]],
                 "unknown": [*good, "--" + SECRET, "x"], "positional": [*good, SECRET],
                 "abbreviated": ["--baseline", *good[1:]], "help": ["--help"]}
        for name, argv in cases.items():
            with self.subTest(name):
                self.stops(root, "arguments_invalid", argv=argv)

    def test_real_launch(self):
        """Isolated launch completes; without -I nothing in the folder is imported."""
        root = LAB.copy()
        (root / "json.py").write_text(f"print('{SECRET}')")
        for isolated, code in ((False, 2), (True, 0)):
            answer = subprocess.run(
                [sys.executable, *(["-I"] if isolated else []), "-B", str(root / BUILDER),
                 *arguments(root)], capture_output=True, cwd=root)
            with self.subTest(isolated=isolated):
                self.assertEqual((answer.returncode, answer.stderr), (code, b""))
                self.assertNotIn(SECRET.encode(), answer.stdout)
                self.assertEqual((root / MANIFEST).exists(), isolated)
                if not isolated:
                    self.assertEqual(answer.stdout.strip(), b"STOP: isolated_python_required")

    def test_import_has_no_effect(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            load("builder", SOURCES[BUILDER], LAB.folder / "absent" / BUILDER)
        self.assertEqual(output.getvalue(), "")


def main():
    global LAB
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("names", nargs="*")
    options = parser.parse_args()
    for path in (BUILDER, TESTS):
        SOURCES[path] = (HERE / path).read_bytes()
    local = HERE / SPECIFICATION    # in the study, or next to the programs in review
    SOURCES[SPECIFICATION] = (local if local.exists() else HERE / local.name).read_bytes()
    read_annex()
    for path in (*ANNEX, TRUTH, MODELS_POLICY):
        STUDY[path] = (options.project_root / path).read_bytes()
    STUDY[MATRIX] = b"invented"
    this, loader = sys.modules["__main__"], unittest.defaultTestLoader
    suite = (loader.loadTestsFromNames(options.names, this) if options.names
             else loader.loadTestsFromModule(this))
    folder = Path(tempfile.mkdtemp(prefix="c1_pc5_")).resolve()
    try:
        LAB = Lab(folder)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
    finally:
        def writable(function, path, error):
            os.chmod(path, stat.S_IRWXU)
            function(path)
        shutil.rmtree(folder, onexc=writable)
    passed = result.testsRun > 0 and result.wasSuccessful() and not result.skipped
    print("PASS" if passed else "FAIL", result.testsRun, "tests,",
          "selection" if options.names else "complete")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
