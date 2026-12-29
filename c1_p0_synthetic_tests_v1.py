"""C1 P0 candidate synthetic harness; review before execution.

Run only after fixture review: python -I c1_p0_synthetic_tests_v1.py
--project-root <project> --report <aggregate-report.json>.
No dataset/split/locked path argument exists. All source files are fabricated
inside a fresh TemporaryDirectory; project reads are safe code/protocol
files, .gitattributes and read-only Git configuration. Contracts: P0 v4,
sections 2a and 7. Linux results cannot replace the required Windows run.
"""
import sys
if not sys.flags.isolated:
    sys.stdout.write("STOP: isolated_python_required\n")
    raise SystemExit(2)
sys.dont_write_bytecode = True

import argparse
import contextlib
import copy
import csv
import hashlib
import importlib.util
import io
import json
import os
import platform
import shutil
import subprocess
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

PROJECT = None
TOOL = "c1_p0_materialize_test_inputs_v1.py"
SAFE_FILES = [
    "protocol/c1_p0_materialization_spec_v4.txt",
    "protocol/j17_test_execution_spec_v12.txt",
    "protocol/c1_analysis_implementation_spec_v4.txt",
    "audit/c1_split_structure_recon_validation_v2.json",
]
KINDS = ["baseline_technical_report", "nli_encoding_reference",
         "analysis_verification_report", "runner_dry_run_report"]
GOLD = "SYNTHETIC_GOLD_SENTINEL_NOT_REFNLI"
FIXTURE_CONTRACT_PATH = "protocol/c1_p0_synthetic_fixture_contract_v1.json"
FIXTURE_CONTRACT = {
    "origin": "fabricated only; no RefNLI source content",
    "dataset_rows": 1143, "dev_rows": 282, "test_rows": 861,
    "dev_groups": 38, "test_groups": 114,
    "text": "Synthetic hypothesis/premise with numeric fabricated index",
    "source": "SYNTHETIC_SOURCE", "gold": GOLD,
    "dev_membership": "indices 0..281",
    "groups": "dev_i%38 or test_(i-282)%114, as strings",
    "test_membership": "indices 282..1142, no gold-based selection",
    "expected_bytes": "hand-specified first row plus exact stdlib default serialization",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def as_json(obj):
    return (json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=True,
                       allow_nan=False) + "\n").encode("utf-8")


def git_executable():
    executable = shutil.which("git", path=os.environ.get("PATH", ""))
    if not executable:
        raise RuntimeError("synthetic_git_unavailable")
    executable = Path(executable).resolve()
    if PROJECT is not None:
        root = os.path.normcase(os.path.realpath(PROJECT))
        resolved = os.path.normcase(os.path.realpath(executable))
        try:
            inside = os.path.commonpath([resolved, root]) == root
        except ValueError:
            inside = False
        if inside:
            raise RuntimeError("synthetic_git_executable_inside_project")
    return str(executable)


def command(repo, *args):
    result = subprocess.run(
        [git_executable(), "--no-optional-locks", "-C", str(repo), *args],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if result.returncode:
        raise RuntimeError("synthetic_git_setup_failed")
    return result.stdout


def load_tool(path):
    name = "c1_p0_fixture_module_" + sha(str(path).encode())[:16]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


class Fixture:
    def __init__(self, project):
        self.temp = tempfile.TemporaryDirectory(prefix="c1_p0_synthetic_")
        self.base = Path(self.temp.name).resolve()
        self.repo = self.base / "repo"
        self.repo.mkdir()
        command(self.repo, "init", "--quiet")
        command(self.repo, "config", "commit.gpgsign", "false")
        command(self.repo, "config", "user.name", "C1 synthetic fixture")
        command(self.repo, "config", "user.email", "c1-synthetic@example.invalid")
        # No inherited commit hooks can run on the fabricated repository.
        hookdir = self.base / "empty_hooks"
        hookdir.mkdir()
        command(self.repo, "config", "core.hooksPath", str(hookdir))
        result = subprocess.run(
            [git_executable(), "--no-optional-locks", "-C", str(project),
             "config", "--get", "core.autocrlf"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        if result.returncode not in (0, 1):
            raise RuntimeError("project_git_config_unavailable")
        self.autocrlf = result.stdout.decode().strip() or "false"
        command(self.repo, "config", "core.autocrlf", self.autocrlf)
        attrs = project / ".gitattributes"
        self.attrs = attrs.read_bytes() if attrs.is_file() else b""
        if self.attrs:
            (self.repo / ".gitattributes").write_bytes(self.attrs)
        (self.repo / "DECISIONS.md").write_bytes(b"Synthetic repository only.\n")
        for rel in [TOOL, *SAFE_FILES]:
            target = self.repo / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((project / rel).read_bytes())
        artifacts = []
        for rel in [TOOL, *SAFE_FILES]:
            kind = "code" if rel == TOOL else (
                "reference" if rel.startswith("audit/") else "specification")
            artifacts.append({"path": rel, "sha256": sha((self.repo / rel).read_bytes()), "kind": kind})
        for kind in KINDS:
            rel = "audit/synthetic_" + kind + ".json"
            (self.repo / rel).write_bytes(as_json({"synthetic_placeholder": kind}))
            artifacts.append({"path": rel, "sha256": sha((self.repo / rel).read_bytes()), "kind": kind})
        self.pc5 = {"manifest_type": "c1_pre_campaign_manifest",
                    "schema_version": 1, "artifacts": artifacts}
        self.pc5_path = self.repo / "protocol/synthetic_pc5.json"
        self.commit_pc5()
        self.module = load_tool(self.repo / TOOL)
        self.rows = [{"hypothesis": f"Synthetic hypothesis {i}",
                      "premise": f"Synthetic premise {i}", "source": "SYNTHETIC_SOURCE",
                      "label": GOLD, "extra": "DISCARDED_SYNTHETIC_FIELD"}
                     for i in range(1143)]
        self.csv_rows = [
            [str(i), f"dev_{i % 38}" if i < 282 else f"test_{(i-282) % 114}",
             "dev" if i < 282 else "test", GOLD, "SYNTHETIC_SOURCE", "UNUSED"]
            for i in range(1143)
        ]
        self.manifest = {"dataset": {"rows": 1143},
                         "dev": {"rows": 282, "groups": 38},
                         "test": {"rows": 861, "groups": 114},
                         "grouping": {"components": 152}}
        self.sources = self.base / "fabricated_sources"
        self.sources.mkdir()
        self.out = self.base / "output"
        self.snapshots = self.render()
        for name, data in self.snapshots.items():
            if sha(data) != FIXTURE_CONTRACT["baseline_source_sha256"][name]:
                raise RuntimeError("synthetic_fixture_hash_mismatch")
        self.write_sources()

    def commit_pc5(self):
        self.pc5_path.write_bytes(as_json(self.pc5))
        command(self.repo, "add", "--all")  # Fabricated repo only.
        command(self.repo, "commit", "--quiet", "-m", "Synthetic fixture only")

    def render(self, eol="\n"):
        stream = io.StringIO(newline="")
        writer = csv.writer(stream, lineterminator=eol)
        writer.writerow(["row_id", "group_id", "split", "label", "source", "exact_record_hash"])
        writer.writerows(self.csv_rows)
        return {
            "dataset": (eol.join(json.dumps(r, ensure_ascii=False) for r in self.rows) + eol).encode("utf-8", "backslashreplace"),
            "split": stream.getvalue().encode("utf-8"),
            "split_manifest": as_json(self.manifest),
        }

    def write_sources(self):
        for name, data in self.snapshots.items():
            (self.sources / name).write_bytes(data)
        # Synthetic-only instrumentation. Production main has no override.
        self.module.SOURCE_HASHES = {name: sha(data) for name, data in self.snapshots.items()}

    def args(self):
        return types.SimpleNamespace(
            dataset=str(self.sources / "dataset"), split=str(self.sources / "split"),
            split_manifest=str(self.sources / "split_manifest"),
            campaign_root=str(self.out), pre_campaign_manifest=str(self.pc5_path),
        )

    def close(self):
        self.temp.cleanup()


class P0Tests(unittest.TestCase):
    def setUp(self):
        self.f = Fixture(PROJECT)
        self.m = self.f.module

    def tearDown(self):
        self.f.close()

    def stopped(self, expected, fn, *args):
        with self.assertRaises(self.m.Stop) as caught:
            fn(*args)
        self.assertEqual(str(caught.exception), expected)

    def projection_case(self, expected, snapshots):
        self.stopped(expected, self.m.prepare_projection, snapshots)

    def cli_args(self):
        result = []
        for key, value in vars(self.f.args()).items():
            result.extend(["--" + key.replace("_", "-"), value])
        return result

    def main_result(self, expected_code, expected_reason):
        console = io.StringIO()
        with contextlib.redirect_stdout(console):
            code = self.m.main(self.cli_args())
        self.assertEqual(code, expected_code)
        self.assertIn("STOP: " + expected_reason + "\n", console.getvalue())
        self.assertIn("phase: ", console.getvalue())
        self.assertNotIn("SECRET", console.getvalue())
        self.assertNotIn("Traceback", console.getvalue())
        return console.getvalue()

    def test_golden_projection(self):
        payload, records, empty = self.m.prepare_projection(self.f.snapshots)
        independent = b"".join(
            b'{"row_id": %d, "hypothesis": "Synthetic hypothesis %d", "premise": "Synthetic premise %d", "source": "SYNTHETIC_SOURCE"}\n' % (i, i, i)
            for i in range(282, 1143))
        self.assertEqual(payload, independent)
        self.assertEqual(sha(payload), FIXTURE_CONTRACT["expected_input_sha256"])
        self.assertEqual(len(records), 861)
        self.assertEqual(empty, {"hypothesis": 0, "premise": 0, "source": 0})
        self.assertNotIn(GOLD.encode(), payload)
        self.assertNotIn(b"DISCARDED_SYNTHETIC_FIELD", payload)
        self.assertNotIn(b"\r", payload)

    def test_unicode_empty_and_crlf(self):
        self.f.rows[282].update(hypothesis="", premise="Invented café\nline", source="")
        self.f.rows[283]["hypothesis"] = "  "
        self.f.csv_rows.reverse()
        payload, records, empty = self.m.prepare_projection(self.f.render(eol="\r\n"))
        self.assertEqual(records[0]["premise"], "Invented café\nline")
        self.assertEqual(records[1]["hypothesis"], "  ")
        self.assertEqual(empty, {"hypothesis": 1, "premise": 0, "source": 1})
        self.assertNotIn(b"\r", payload)
        self.assertIn(b"\\nline", payload)

    def test_unicode_non_lf_separators(self):
        # Keep them escaped in the source physical line, raw after projection.
        lines = self.f.snapshots["dataset"].split(b"\n")
        lines[282] = lines[282].replace(b'Synthetic premise 282', b'A\\u2028B\\u2029C\\u0085D')
        payload, records, _ = self.m.prepare_projection(dict(self.f.snapshots, dataset=b"\n".join(lines)))
        self.assertEqual(records[0]["premise"], "A\u2028B\u2029C\u0085D")
        self.assertEqual(sha(payload), FIXTURE_CONTRACT["unicode_separators_input_sha256"])
        self.assertEqual(len(payload), FIXTURE_CONTRACT["unicode_separators_input_bytes"])
        self.assertEqual(len(payload.split(b"\n")) - 1, 861)
        self.assertEqual(len(payload.decode().splitlines()), 864)
        self.m.validate_input_buffer(payload, records)

    def test_row_id_fullmatch(self):
        for bad in [" 7 ", "+7", "1_0", "07", "7\n", "٧", "-7", "", "9" * 5000]:
            self.f.csv_rows[7][0] = bad
            self.projection_case("split_row_id_spelling", self.f.render())
        self.f.csv_rows[7][0] = "1143"
        self.projection_case("split_row_id_coverage", self.f.render())

    def test_csv_shape_and_membership(self):
        baseline = copy.deepcopy(self.f.csv_rows)
        for replacement in [baseline[0][:-1], baseline[0] + ["EXTRA"], []]:
            self.f.csv_rows = copy.deepcopy(baseline)
            self.f.csv_rows[0] = replacement
            self.projection_case("split_record_shape", self.f.render())
        for column, value, reason in [(0,"1","split_row_id_coverage"),
                                     (1,"","split_membership"),
                                     (2,"other","split_membership"),
                                     (2,"test","split_counts")]:
            self.f.csv_rows = copy.deepcopy(baseline)
            self.f.csv_rows[0][column] = value
            self.projection_case(reason, self.f.render())
        self.f.csv_rows = copy.deepcopy(baseline)
        for row in self.f.csv_rows[:282]:
            row[1] = "dev_0"
        self.projection_case("split_groups", self.f.render())
        self.f.csv_rows = copy.deepcopy(baseline)
        for row in self.f.csv_rows[282:]:
            row[1] = "test_0"
        self.projection_case("split_groups", self.f.render())
        self.f.csv_rows = copy.deepcopy(baseline)
        for row in self.f.csv_rows[:282]:
            if row[1] == "dev_0": row[1] = "test_0"
        self.projection_case("shared_groups", self.f.render())
        for bad in [b"bad,headers\n", self.f.snapshots["split"].replace(b"exact_record_hash", b"source", 1)]:
            self.projection_case("split_headers", dict(self.f.snapshots, split=bad))

    def test_manifest_count_contract(self):
        for branch, key in self.m.COUNT_PATHS:
            for bad in [None, True, "1143", -1]:
                obj = copy.deepcopy(self.f.manifest); obj[branch][key] = bad
                self.projection_case("manifest_count_contract", dict(self.f.snapshots, split_manifest=as_json(obj)))
            obj = copy.deepcopy(self.f.manifest); del obj[branch][key]
            self.projection_case("required_key_occurrence", dict(self.f.snapshots, split_manifest=as_json(obj)))
        self.projection_case("object_required", dict(self.f.snapshots, split_manifest=b"[]"))
        duplicate = as_json(self.f.manifest).replace(b'"rows": 1143', b'"rows": 1143, "rows": 1143')
        self.projection_case("required_key_occurrence", dict(self.f.snapshots, split_manifest=duplicate))

    def test_projected_fields_and_surrogate(self):
        baseline = copy.deepcopy(self.f.rows[282])
        for field in ["hypothesis", "premise", "source"]:
            for bad in [None, 7, []]:
                self.f.rows[282] = dict(baseline, **{field: bad})
                self.projection_case("projected_field_type", self.f.render())
            self.f.rows[282] = dict(baseline, **{field: "\ud800"})
            self.projection_case("source_encoding_or_parse", self.f.render())
            self.f.rows[282] = dict(baseline); del self.f.rows[282][field]
            self.projection_case("required_key_occurrence", self.f.render())
        lines = self.f.snapshots["dataset"].split(b"\n")
        lines[282] = b'{"hypothesis":"A","hypothesis":"B","premise":"C","source":"S"}'
        self.projection_case("required_key_occurrence", dict(self.f.snapshots, dataset=b"\n".join(lines)))

    def test_bom_blank_and_malformed(self):
        for name in self.f.snapshots:
            self.projection_case("source_bom", dict(self.f.snapshots, **{name:b"\xef\xbb\xbf" + self.f.snapshots[name]}))
        for bad, reason in [(b"","dataset_lines"),(b"{","source_encoding_or_parse"),
                            (b"[]","object_required"),(b"\xff","source_encoding_or_parse")]:
            lines = self.f.snapshots["dataset"].split(b"\n"); lines[282] = bad
            self.projection_case(reason, dict(self.f.snapshots, dataset=b"\n".join(lines)))
        self.projection_case("dataset_lines", dict(self.f.snapshots, dataset=self.f.snapshots["dataset"]+b"\n"))

    def test_discarded_fields_do_not_change_projection(self):
        lines = self.f.snapshots["dataset"].split(b"\n")
        lines[282] = lines[282][:-1] + b', "label": "ANOTHER_SYNTHETIC_GOLD"}'
        manifest = copy.deepcopy(self.f.manifest); manifest["test"]["label_counts"] = {"SYNTHETIC":"NOT_USED"}
        payload = self.m.prepare_projection(dict(self.f.snapshots, dataset=b"\n".join(lines), split_manifest=as_json(manifest)))[0]
        self.assertEqual(sha(payload), FIXTURE_CONTRACT["expected_input_sha256"])

    def test_sources_verified_before_parsing(self):
        paths = {k:self.f.sources/k for k in self.f.snapshots}
        (self.f.sources/"dataset").write_bytes(b"NOT JSON")
        self.stopped("source_hash_mismatch", self.m.read_source_snapshots, paths)
        (self.f.sources/"dataset").unlink()
        self.stopped("source_unavailable", self.m.read_source_snapshots, paths)

    def test_pc5_shapes(self):
        cases = []
        for value in [True,2,None]:
            obj=copy.deepcopy(self.f.pc5); obj["schema_version"]=value; cases.append((obj,"pc5_version"))
        for path in ["../escape","/absolute","a//b","a\\b","C:relative"]:
            obj=copy.deepcopy(self.f.pc5); obj["artifacts"][0]["path"]=path; cases.append((obj,"pc5_path"))
        for kind in ["unknown",None]:
            obj=copy.deepcopy(self.f.pc5); obj["artifacts"][0]["kind"]=kind; cases.append((obj,"pc5_kind"))
        obj=copy.deepcopy(self.f.pc5); obj["artifacts"][0]["sha256"]="A"*64; cases.append((obj,"pc5_sha256"))
        obj=copy.deepcopy(self.f.pc5); obj["artifacts"].append(obj["artifacts"][0]); cases.append((obj,"pc5_duplicate_path"))
        for kind in ["code","specification",*KINDS]:
            obj=copy.deepcopy(self.f.pc5); obj["artifacts"]=[a for a in obj["artifacts"] if a["kind"]!=kind]; cases.append((obj,"pc5_required_kinds"))
        for obj,reason in cases: self.stopped(reason,self.m.validate_pc5_structure,as_json(obj))
        self.stopped("duplicate_pc5_key", self.m.validate_pc5_structure, as_json(self.f.pc5).replace(b'"schema_version": 1',b'"schema_version": 1, "schema_version": 1'))
        self.stopped("pc5_top_level",self.m.validate_pc5_structure,b"[]")

    def test_repository_index_unchanged_and_untracked(self):
        index=self.f.repo/".git/index"; before=index.read_bytes()
        ignored=self.f.repo/"untracked_DO_NOT_OPEN.json"; ignored.write_bytes(b"SYNTHETIC_UNTRACKED_SENTINEL")
        seen=[]; original=Path.read_bytes
        def watched(path):
            seen.append(path.resolve()); return original(path)
        with patch.object(Path,"read_bytes",watched): self.m.verify_repository(self.f.pc5_path)
        self.assertNotIn(ignored.resolve(),seen)
        self.assertEqual(index.read_bytes(),before)

    def test_repository_dirty_or_untracked_prerequisite(self):
        target=self.f.repo/"audit/synthetic_baseline_technical_report.json"
        original=target.read_bytes(); target.write_bytes(b"DIRTY SYNTHETIC")
        self.stopped("git_check_failed",self.m.verify_repository,self.f.pc5_path)
        target.write_bytes(original)
        rel="audit/synthetic_untracked.json"; (self.f.repo/rel).write_bytes(b"SYNTHETIC")
        self.f.pc5["artifacts"].append({"path":rel,"sha256":sha(b"SYNTHETIC"),"kind":"reference"})
        self.f.pc5_path.write_bytes(as_json(self.f.pc5))
        command(self.f.repo,"add","--","protocol/synthetic_pc5.json")
        command(self.f.repo,"commit","--quiet","-m","Synthetic missing tracked prerequisite")
        self.stopped("git_check_failed",self.m.verify_repository,self.f.pc5_path)

    def test_pc5_all_mandatory_entries(self):
        baseline=copy.deepcopy(self.f.pc5)
        for rel in [TOOL,self.m.P0_PATH,self.m.J17_PATH,self.m.RECON_PATH]:
            for field,value,reason in [("sha256","0"*64,"pc5_artifact_hash"),
                                       ("kind","reference" if rel!=self.m.RECON_PATH else "code","pc5_required_entry")]:
                obj=copy.deepcopy(baseline)
                next(a for a in obj["artifacts"] if a["path"]==rel)[field]=value
                # Keep the generic code role present when the tool's kind changes.
                if rel==TOOL and field=="kind":
                    extra="synthetic_extra_code.py"; (self.f.repo/extra).write_bytes(b"# Synthetic\n")
                    obj["artifacts"].append({"path":extra,"sha256":sha(b"# Synthetic\n"),"kind":"code"})
                self.f.pc5=obj; self.f.commit_pc5()
                self.stopped(reason,self.m.verify_repository,self.f.pc5_path)
        self.f.pc5=copy.deepcopy(baseline)
        self.f.pc5["artifacts"].append({"path":"protocol/synthetic_pc5.json","sha256":"0"*64,"kind":"reference"})
        self.f.commit_pc5()
        self.stopped("pc5_artifact_location",self.m.verify_repository,self.f.pc5_path)

    def test_committed_manifest_and_blob_identity(self):
        original=self.m.git
        def wrong_manifest(root,*args):
            data=original(root,*args)
            return data+b" " if args==("show","HEAD:protocol/synthetic_pc5.json") else data
        with patch.object(self.m,"git",wrong_manifest):
            self.stopped("pc5_committed_bytes",self.m.verify_repository,self.f.pc5_path)
        def wrong_blob(root,*args):
            data=original(root,*args)
            return data+b" " if args==("show","HEAD:"+TOOL) else data
        with patch.object(self.m,"git",wrong_blob):
            self.stopped("pc5_artifact_hash",self.m.verify_repository,self.f.pc5_path)

    def test_missing_mandatory_entry(self):
        baseline=copy.deepcopy(self.f.pc5)
        for rel in [TOOL,self.m.P0_PATH,self.m.J17_PATH,self.m.RECON_PATH]:
            obj=copy.deepcopy(baseline)
            obj["artifacts"]=[a for a in obj["artifacts"] if a["path"]!=rel]
            if rel==TOOL:
                extra="synthetic_extra_code.py"; (self.f.repo/extra).write_bytes(b"# Synthetic\n")
                obj["artifacts"].append({"path":extra,"sha256":sha(b"# Synthetic\n"),"kind":"code"})
            self.f.pc5=obj; self.f.commit_pc5()
            self.stopped("pc5_required_entry",self.m.verify_repository,self.f.pc5_path)

    def test_location_contract(self):
        sources={k:self.f.sources/k for k in self.f.snapshots}
        for out,reason in [(self.f.repo/"out","output_inside_project"),(self.f.sources/"out","output_in_source_area"),(self.f.sources,"output_in_source_area")]:
            self.stopped(reason,self.m.check_locations,self.f.repo,sources,out)
        self.f.out.mkdir(); (self.f.out/"existing").write_bytes(b"SYNTHETIC")
        self.stopped("output_not_empty",self.m.check_locations,self.f.repo,sources,self.f.out)

    def test_successful_synthetic_materialization(self):
        state=self.m.State()
        try: outcome=self.m.materialize(self.f.args(),state)
        finally: state.close()
        data=(self.f.out/self.m.INPUT_PATH).read_bytes()
        report_data=(self.f.out/self.m.REPORT_PATH).read_bytes(); report=json.loads(report_data)
        self.assertEqual(sha(data),FIXTURE_CONTRACT["expected_input_sha256"])
        self.assertEqual(len(data),FIXTURE_CONTRACT["expected_input_bytes"])
        self.assertEqual(outcome,{"input_sha256":sha(data),"report_sha256":sha(report_data)})
        self.assertEqual({x.relative_to(self.f.out).as_posix() for x in self.f.out.rglob("*") if x.is_file()},
                         {self.m.INPUT_PATH,self.m.REPORT_PATH,self.m.LOG_PATH})
        _,identities=self.m.verify_repository(self.f.pc5_path)
        expected=json.loads(self.m.prepare_report(data,{"hypothesis":0,"premise":0,"source":0},identities))
        # Independent fixed values, key set and nested fields from reviewed contract.
        self.assertEqual(set(report),set(FIXTURE_CONTRACT["report_keys"]))
        self.assertEqual(report,expected)
        for key,value in FIXTURE_CONTRACT["report_fixed_values"].items(): self.assertEqual(report[key],value)
        self.assertEqual(report["output"],{"path":self.m.INPUT_PATH,"sha256":sha(data),"bytes":len(data),"lines":861})
        self.assertEqual(report["source_hashes"],{k:{"sha256":sha(v),"verified":True} for k,v in self.f.snapshots.items()})
        self.assertEqual(report["empty_string_counts"],{"hypothesis":0,"premise":0,"source":0})
        events=[json.loads(line) for line in (self.f.out/self.m.LOG_PATH).read_bytes().split(b"\n") if line]
        self.assertEqual([e["status"] for e in events],["initialized","verified"])
        self.assertEqual([e["phase"] for e in events],["initialization","completion"])
        self.assertEqual(events[0]["git_version"],identities["git_version"])
        self.assertNotIn(GOLD.encode(),report_data)
        self.assertNotIn(b"\r",data+report_data)
        self.stopped("output_not_empty",self.m.materialize,self.f.args(),self.m.State())

    def test_main_prewrite_failures(self):
        (self.f.sources/"dataset").write_bytes(b"NOT JSON")
        self.main_result(2,"source_hash_mismatch")
        self.assertFalse(self.f.out.exists())
        self.f.rows[282]["premise"]="\ud800"
        self.f.snapshots=self.f.render(); self.f.write_sources()
        self.main_result(2,"source_encoding_or_parse")
        self.assertFalse(self.f.out.exists())

    def test_fsync_input_and_report_preserved(self):
        for filename,phase in [("refnli_test_inputs.jsonl","input_write"),("p0_materialization_report.json","report_write")]:
            self.f.out=self.f.base/("out_"+phase)
            descriptor_names={}; original_open=Path.open; original_fsync=self.m.os.fsync
            def watched_open(path,*args,**kwargs):
                handle=original_open(path,*args,**kwargs)
                if "b" in (args[0] if args else kwargs.get("mode","r")):
                    descriptor_names[handle.fileno()]=path.name
                return handle
            def fail_fsync(fd):
                if descriptor_names.get(fd)==filename: raise OSError("SECRET_SOURCE_IO_MESSAGE")
                return original_fsync(fd)
            with patch.object(Path,"open",watched_open),patch.object(self.m.os,"fsync",fail_fsync):
                console=self.main_result(3,"OSError")
            self.assertIn("phase: "+phase,console)
            self.assertTrue((self.f.out/(self.m.INPUT_PATH if phase=="input_write" else self.m.REPORT_PATH)).exists())
            if phase=="input_write": self.assertFalse((self.f.out/self.m.REPORT_PATH).exists())
            log=(self.f.out/self.m.LOG_PATH).read_bytes()
            self.assertNotIn(b"SECRET",log)
            event=json.loads(log.split(b"\n")[-2]); self.assertEqual(event["phase"],phase)
            self.assertEqual(event["exception_type"],"OSError")

    def test_readback_failure_no_report(self):
        target=self.f.out/self.m.INPUT_PATH; original=Path.read_bytes
        def corrupt(path):
            data=original(path)
            return data+b"CORRUPTED" if path==target else data
        with patch.object(Path,"read_bytes",corrupt): self.main_result(2,"output_readback_mismatch")
        self.assertTrue(target.exists())
        self.assertFalse((self.f.out/self.m.REPORT_PATH).exists())

    def test_interrupt_before_initialization(self):
        with patch.object(self.m,"verify_repository",side_effect=KeyboardInterrupt()):
            console=self.main_result(130,"interrupted")
        self.assertIn("phase: repository",console)
        self.assertFalse(self.f.out.exists())

    def test_interrupt_with_log_open(self):
        original=self.m.write_verified
        def interrupt(path,data):
            if path.name=="refnli_test_inputs.jsonl": raise KeyboardInterrupt()
            return original(path,data)
        with patch.object(self.m,"write_verified",interrupt): self.main_result(130,"interrupted")
        events=[json.loads(x) for x in (self.f.out/self.m.LOG_PATH).read_bytes().split(b"\n") if x]
        self.assertEqual(events[-1]["exception_type"],"interrupted")
        self.assertEqual(events[-1]["phase"],"input_write")

    def test_handler_warnings_and_base_exception(self):
        output=io.StringIO()
        def fail(args,state):
            self.m.warnings.warn("SECRET_WARNING",UserWarning)
            raise SystemExit(9)
        with patch.object(self.m,"materialize",fail),contextlib.redirect_stdout(output):
            self.assertEqual(self.m.main(self.cli_args()),2)
        self.assertIn("STOP: controlled_base_exception",output.getvalue())
        self.assertNotIn("SECRET",output.getvalue())

    def test_isolated_cli_shadow_modules(self):
        marker=self.f.base/"shadow_marker"
        for name in ["json.py","csv.py"]:
            (self.f.repo/name).write_text("from pathlib import Path\nPath("+repr(str(marker))+").write_text('BAD')\n",encoding="utf-8")
        result=subprocess.run([sys.executable,"-I",str(self.f.repo/TOOL),*self.cli_args()],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        self.assertEqual(result.returncode,2)
        self.assertEqual(result.stdout.replace(b"\r\n",b"\n"),b"STOP: source_hash_mismatch\nphase: source_hashes\n")
        self.assertFalse(marker.exists())
        self.assertNotIn(b"Traceback",result.stderr)
        result=subprocess.run([sys.executable,str(self.f.repo/TOOL)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        self.assertEqual(result.returncode,2)
        self.assertEqual(result.stdout.replace(b"\r\n",b"\n"),b"STOP: isolated_python_required\n")
        self.assertFalse(marker.exists())

    def test_missing_git_and_copied_tool(self):
        with patch.object(self.m.shutil,"which",return_value=None): self.main_result(2,"git_unavailable")
        with patch.object(self.m.subprocess,"run",side_effect=FileNotFoundError("SECRET")):
            self.stopped("git_unavailable",self.m.git,self.f.repo,"status")
        copied=self.f.base/"copied"; copied.mkdir()
        (copied/TOOL).write_bytes((self.f.repo/TOOL).read_bytes())
        module=load_tool(copied/TOOL)
        with self.assertRaises(module.Stop) as caught: module.verify_repository(self.f.pc5_path)
        self.assertEqual(str(caught.exception),"project_root_contract")

    def test_git_environment_and_absolute_executable(self):
        fake=self.f.base/"git.exe"; fake.write_bytes(b"SYNTHETIC")
        with patch.dict(os.environ,{"GIT_CONFIG_COUNT":"1","GIT_OBJECT_DIRECTORY":"SECRET"}), \
             patch.object(self.m.shutil,"which",return_value=str(fake)), \
             patch.object(self.m.subprocess,"run",return_value=types.SimpleNamespace(returncode=0,stdout=b"OK")) as run:
            self.assertEqual(self.m.git(self.f.repo,"status"),b"OK")
        args,kwargs=run.call_args
        self.assertEqual(args[0][0],str(fake.resolve()))
        self.assertFalse(any(k.upper().startswith("GIT_") for k in kwargs["env"]))
        inside=self.f.repo/"git.exe"
        with patch.object(self.m.shutil,"which",return_value=str(inside)):
            self.stopped("git_executable_inside_project",self.m.git,self.f.repo,"status")

    def test_alias_paths(self):
        target=self.f.repo/"audit/synthetic_baseline_technical_report.json"; alias=self.f.repo/"audit/synthetic_alias.json"
        try: os.link(target,alias)
        except OSError: self.skipTest("hardlink_capability_unavailable")
        self.f.pc5["artifacts"].append({"path":alias.relative_to(self.f.repo).as_posix(),"sha256":sha(alias.read_bytes()),"kind":"reference"})
        self.f.commit_pc5()
        self.stopped("pc5_alias_duplicate",self.m.verify_repository,self.f.pc5_path)

    @unittest.skipUnless(os.name=="nt","requires_target_windows")
    def test_windows_junction_destinations(self):
        sources={k:self.f.sources/k for k in self.f.snapshots}
        for target,reason in [(self.f.repo,"output_inside_project"),(self.f.sources,"output_in_source_area")]:
            link=self.f.base/("junction_"+target.name)
            result=subprocess.run([os.environ.get("COMSPEC",r"C:\Windows\System32\cmd.exe"),"/d","/c","mklink","/J",str(link),str(target)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            self.assertEqual(result.returncode,0,"synthetic_junction_setup_failed")
            try: self.stopped(reason,self.m.check_locations,self.f.repo,sources,link/"new_output")
            finally: os.rmdir(link)

    @unittest.skipUnless(os.name=="nt","requires_target_windows")
    def test_windows_short_name_alias(self):
        import ctypes
        function=ctypes.windll.kernel32.GetShortPathNameW
        function.argtypes=[ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_uint]
        function.restype=ctypes.c_uint
        buffer=ctypes.create_unicode_buffer(32768)
        count=function(str(self.f.repo),buffer,len(buffer))
        self.assertTrue(0<count<len(buffer),"short_path_lookup_failed")
        if buffer.value.lower()==str(self.f.repo).lower(): self.skipTest("8dot3_alias_not_available_on_volume")
        sources={k:self.f.sources/k for k in self.f.snapshots}
        self.stopped("output_inside_project",self.m.check_locations,self.f.repo,sources,Path(buffer.value)/"new_output")

    @unittest.skipUnless(os.name=="nt","requires_target_windows")
    def test_windows_case_alias(self):
        alias=Path(str(self.f.repo).swapcase())
        if not alias.exists(): self.skipTest("target_volume_case_sensitive")
        sources={k:self.f.sources/k for k in self.f.snapshots}
        self.stopped("output_inside_project",self.m.check_locations,self.f.repo,sources,alias/"new_output")


class RecordingResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.passed = []
    def addSuccess(self, test):
        self.passed.append(test.id())
        super().addSuccess(test)


def main():
    global PROJECT
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    PROJECT = args.project_root.resolve()
    for rel in [TOOL, *SAFE_FILES, FIXTURE_CONTRACT_PATH]:
        if not (PROJECT / rel).is_file():
            raise SystemExit("STOP: missing_safe_project_artifact")
    if args.report.exists():
        raise SystemExit("STOP: report_already_exists")
    FIXTURE_CONTRACT.clear()
    FIXTURE_CONTRACT.update(json.loads((PROJECT / FIXTURE_CONTRACT_PATH).read_bytes()))
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(P0Tests)
    result = unittest.TextTestRunner(verbosity=2, resultclass=RecordingResult).run(suite)
    pending = [item.id() for item, _ in result.skipped]
    if os.name != "nt": pending.insert(0, "target_windows_os_and_python_run")
    payload = {
        "report_type": "c1_p0_pc1_synthetic_validation_candidate",
        "status": "SYNTHETIC_CHECKS_PASSED_PENDING_REVIEW" if result.wasSuccessful() and not pending else "INCOMPLETE_OR_FAILED_SYNTHETIC_VALIDATION",
        "tool_sha256": sha((PROJECT / TOOL).read_bytes()),
        "test_harness_sha256": sha(Path(__file__).read_bytes()),
        "fixture_contract": FIXTURE_CONTRACT,
        "fixture_contract_sha256": sha(as_json(FIXTURE_CONTRACT)),
        "python_version": sys.version, "python_isolated": bool(sys.flags.isolated),
        "os_name": os.name, "platform": platform.platform(),
        "project_core_autocrlf": subprocess.run(
            [git_executable(), "--no-optional-locks", "-C", str(PROJECT), "config", "--get", "core.autocrlf"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.decode().strip() or "false",
        "gitattributes_sha256": sha((PROJECT / ".gitattributes").read_bytes())
            if (PROJECT / ".gitattributes").is_file() else None,
        "tests_run": result.testsRun, "passed_test_ids": result.passed,
        "failed_test_ids": [test.id() for test, _ in result.failures],
        "error_test_ids": [test.id() for test, _ in result.errors],
        "skipped_tests": [{"test": test.id(), "reason": reason} for test, reason in result.skipped],
        "suite_pass": result.wasSuccessful() and not result.skipped,
        "pending_required_target_checks": pending,
        "real_sources_accessed": False, "campaign_authorized": False,
    }
    with args.report.open("xb") as handle:
        handle.write(as_json(payload))
    print("Report SHA256:", sha(args.report.read_bytes()))
    print("No code freeze or production P0 authorization is established by this report.")
    return 0 if result.wasSuccessful() and not result.skipped else 1


if __name__ == "__main__":
    raise SystemExit(main())
