"""C1 builder of the pre-campaign manifest (PC5) v1.

Implements protocol/c1_pc5_builder_completion_spec_v1.md. Launched by the operator
only, after the PC2, PC3 and PC4 reports have been reviewed and committed:

  python -I -B c1_build_pre_campaign_manifest_v1.py
      --baseline-report-sha256 HASH --encoding-reference-sha256 HASH
      --analysis-report-sha256 HASH --runner-synthetic-report-sha256 HASH
      --runner-check-report-sha256 HASH

It writes one new file and never stages, commits or launches anything.
"""
import sys

if __name__ == "__main__" and not sys.flags.isolated:    # before any other import
    print("STOP: isolated_python_required")
    raise SystemExit(2)

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import stat
import subprocess
from collections import Counter
from pathlib import Path

BUILDER = "c1_build_pre_campaign_manifest_v1.py"
MANIFEST = "protocol/c1_pre_campaign_manifest_v1.json"
ENVIRONMENT = "protocol/c1_execution_environment_reference_v2.json"
TABLE = "protocol/c1_test_runner_r1_binding_table_v2.json"
R23 = "c1_j13_runner_v4.py"
BASELINE = "c1_nli_baseline_checks_v1.py"
RUNNER = "c1_test_runner_v1.py"
RUNNER_TESTS = "c1_test_runner_tests_v1.py"
# Files whose hashes the two frozen test suites write in their reports.
NOT_LISTED = ("protocol/d_rule_truth_table_v1.csv",    # bound by J17, not PC5 entries
              "protocol/j10_bootstrap_component_indices_v1.npy",
              "protocol/j11_primary_model_set_backend_policy_v2.json")
RUNNER_SOURCES = {
    R23, BASELINE, RUNNER, RUNNER_TESTS, "c1_llm_load_check_v1.py", ENVIRONMENT, TABLE,
    NOT_LISTED[0], "protocol/c1_analysis_external_artifact_contract_v6.md",
    "protocol/c1_execution_amendment_v1.md",
    "protocol/c1_p0_materialization_report_schema_v1.json",
    "protocol/c1_test_runner_gate_payload_fixture_contract_candidate_v3.json",
    "protocol/c1_test_runner_gate_payload_schema_candidate_v3.json",
    "protocol/c1_test_runner_r1_binding_table_candidate_v1.json",
    "protocol/j17_test_execution_spec_v12.txt"}
ANALYSIS_SOURCES = RUNNER_SOURCES | {
    "c1_analysis_v1.py", "c1_analysis_io_v1.py", "c1_analysis_numeric_v1.py",
    "c1_analysis_synthetic_tests_v1.py", *NOT_LISTED[1:],
    "protocol/c1_analysis_numeric_fixture_contract_v2.json",
    "protocol/c1_analysis_numeric_golden_payload_v1.json",
    "protocol/c1_analysis_numeric_result_contract_v2.md",
    "protocol/c1_analysis_numeric_result_schema_v1.json"}

ENCODING_REFERENCE = "protocol/c1_nli_encoding_reference_v1.json"
BASELINE_REPORT = "audit/c1_nli_baseline_technical_report_v1.json"
ANALYSIS_REPORT = "audit/c1_analysis_pc3_synthetic_validation_v1.json"
SYNTHETIC_REPORT = "audit/c1_test_runner_synthetic_report_v1.json"
CHECK_REPORT = "audit/c1_test_runner_check_report_v1.json"
REPORTS = {    # option: (path, kind)
    "baseline-report-sha256": (BASELINE_REPORT, "baseline_technical_report"),
    "encoding-reference-sha256": (ENCODING_REFERENCE, "nli_encoding_reference"),
    "analysis-report-sha256": (ANALYSIS_REPORT, "analysis_verification_report"),
    "runner-synthetic-report-sha256": (SYNTHETIC_REPORT, "runner_dry_run_report"),
    "runner-check-report-sha256": (CHECK_REPORT, "runner_dry_run_report"),
}

INVENTORY = {    # kind: {path: reviewed SHA-256}
    "code": {
        "c1_analysis_io_v1.py":
            "80f7e4b043b756e0d34413e8624745b46f91ca874a053139a4bd46d9ef767b45",
        "c1_analysis_numeric_v1.py":
            "d3eb4d457e121bf17a226013b08767ea9f36083c65495e445049c30f27981100",
        "c1_analysis_synthetic_tests_v1.py":
            "59af765f05434c4fdd8628256199148609b6695c451a2db333a6f9ac56a83af1",
        "c1_analysis_v1.py":
            "8ea00359172e505b1cc3f828a47c24d3f7b3b0622e2544ae4c724eb34a3c36b4",
        "c1_build_pre_campaign_manifest_tests_v1.py":
            "5dfd2b72301ea2bfad8079c17fffc3c5cff1a04eb6c7ea0a1295557d1920547c",
        "c1_capture_execution_environment_candidate_v1.py":
            "c12ed90d6890935a9957c73516e0cc22f58a3759b52959c6433df68a35bbe458",
        "c1_j13_runner_v4.py":
            "028cebdcef5378de0de7447d89346f832b58e524004dad87a1e0fbc12416133d",
        "c1_llm_load_check_v1.py":
            "5b1daf4e2936f0f510cf772dd1dc16cfc28dfb57f1d863b3972471b241f85999",
        "c1_nli_baseline_checks_tests_v1.py":
            "6c6e4fd65b9b7a766a6c35f52a94d3bf13109e0dc4326de38f2ec38254ae5cbe",
        "c1_nli_baseline_checks_v1.py":
            "3001e134129b2fb27488ef09bd8f8a84729d35712affa2a32fac38662171f429",
        "c1_p0_existing_8dot3_check_candidate_v1.py":
            "4b936425ddee16fbe1fbde9d7ac2576e58e5323a50db6ed42880b2e0aeb6495d",
        "c1_p0_materialize_test_inputs_v1.py":
            "5d71ed8005c2e43900a0f6cc642af4cfad60a0af4e3ee4cfd647ebfbe7a1cf85",
        "c1_p0_synthetic_tests_v1.py":
            "9982fc80f8f0769a584ee2f7014b415a736bf266bf788b48c8b657141a91be1e",
        "c1_test_runner_tests_v1.py":
            "fb0bae4d0c21d330f5b1d56b3edd294f1903776f95e708d10e8a2b7b90cf9a99",
        "c1_test_runner_v1.py":
            "68693111443f752a5066d7cd6b9dfad476c3aadd77eaa6086feeb9c104b5ab40",
    },
    "specification": {
        "protocol/c1_analysis_architecture_v7.md":
            "350f478c12158ec3ba876fb3b3e3d5fcf1d9b584c03522023e49b0354765fdca",
        "protocol/c1_analysis_completion_spec_v1.md":
            "00b2352cd8176b5da95373fd41b9d4cd7e12b76e1da8e445d0f59e75c87f2be8",
        "protocol/c1_analysis_external_artifact_contract_v6.md":
            "d8e0fe3d9442af5216c94c32013c0ee55dce7923b5716b1ef0adb1ca2f218ef6",
        "protocol/c1_analysis_implementation_spec_v4.txt":
            "4f20b797d8452e31f10f6adfb7c174616ccb5013458d8a6a549e86db38ce5077",
        "protocol/c1_analysis_numeric_fixture_contract_v2.json":
            "d27e45e583b9dca540ca32c0668ab7a9c58a2ef24b351ea5cd4482d921e47ca9",
        "protocol/c1_analysis_numeric_golden_payload_v1.json":
            "edb584c8f744f858d3be94beb2a6554fd961c0a346199a0f464273423edf481a",
        "protocol/c1_analysis_numeric_result_contract_v2.md":
            "5ed91bbb7bdae9da37e2a4e7e997e708dbb40bc4cc2e08790f47caeeb42b0e76",
        "protocol/c1_analysis_numeric_result_schema_v1.json":
            "51147b96fc081c51ca7a07bb2160b454b70e9794b9b2e6d0682760cd42bcf485",
        "protocol/c1_downstream_p0_reader_contract_v1.md":
            "023b72ecaf1f31764f33f9b6315dff9567fa62af6b9edec9afafb91aab982144",
        "protocol/c1_execution_amendment_v1.md":
            "a9eba56dde8f95e2f4bc7fa8dbe9b819c01162616d51c48242b7d2487494a0be",
        "protocol/c1_execution_environment_capture_method_v2.md":
            "fd3e3eb759d731e2580dc6801ce8d24f786382c056b22a659f31de4855329b50",
        "protocol/c1_nli_baseline_checks_spec_v1.md":
            "18b43e2a9bb2db94cdbf4544cc8054b4feb23b9f7d170691132d2712daacb2a1",
        "protocol/c1_p0_existing_8dot3_method_candidate_v1.md":
            "ddda1c8462281ede2da5d50ac64ffbf409247644d91baf9e8fce98a95ed37324",
        "protocol/c1_p0_materialization_report_schema_v1.json":
            "6c8c386adceb5db89b25582df33fb1e1d9dcfea00c74b5a275e9260f6be10e50",
        "protocol/c1_p0_materialization_spec_v4.txt":
            "ba55f1c5413a10c1dbb6acb75c779c6acc4cf019dca3581bf3e1e47913b31e38",
        "protocol/c1_p0_synthetic_fixture_contract_v1.json":
            "a131b88e847ad0a7d14a5e8e8d4d6e7ddd8674cc4e42a24e94ae31348859b232",
        "protocol/c1_pc5_builder_completion_spec_v1.md":
            "0e14fdacaff212b3d869b1a38ae0ca7d39eb835f9c0d35483d5a0f28a4869723",
        "protocol/c1_pc5_builder_implementation_contract_v2.md":
            "62447705c0f0cb1e840b1d01fee0e612d4f18724369ee185d9a5e5bca6979338",
        "protocol/c1_test_runner_completion_spec_v1.md":
            "963094a70fa69009327e4daed9740411854c70b54e1e7b03df4201e543e0b9d8",
        "protocol/c1_test_runner_gate_payload_fixture_contract_candidate_v3.json":
            "1b905e8fa424e2ef1c499efaa69fe21800c1990a954f9855d52744d22309eb63",
        "protocol/c1_test_runner_gate_payload_schema_candidate_v3.json":
            "28b3c9ef2f806e2184925ed7f1bd73561f5dd654028ed7b229efcde8da528135",
        "protocol/c1_test_runner_implementation_contract_v4.md":
            "93a750230e26fba9196599cbf50e77478d97a8eebfbc33d788216bfdfa5a7a8e",
        "protocol/c1_test_runner_ordering_fixture_contract_candidate_v3.json":
            "f431c49f76d5a2d7305a28e50fefe15c43db8c33d273dde608c35b00c24c2b98",
        "protocol/c1_test_runner_post_load_configuration_schema_candidate_v3.json":
            "185c9dc719d2161903a097fefec302ec7f2359a1177982f1313dddf3ac6a005f",
        "protocol/c1_test_runner_r1_binding_contract_v2.md":
            "b6f9d6101b3008e03c30e5f6fd4e559b372dd9f9bae7b704415c18accc80748b",
        "protocol/c1_test_runner_r1_binding_table_candidate_v1.json":
            "bbe5f5527a1676856a885d053147298ce1268867cc1167bdd7241406b15c2c30",
        "protocol/c1_test_runner_r1_binding_table_v2.json":
            "d441ffe7ce02b8c043355027a4a51f8fe1372d76bb559b126def0476fdef9c16",
        "protocol/c1_test_runner_r1_type_correction_v1.md":
            "85120938a3a78227c4e408e2a13c83eee6b60c493b0e728df6fa804cf87d3e6d",
        "protocol/j17_test_execution_spec_v12.txt":
            "9117c5e8c448c551918057b422ca6293e20baa5e3b88f031bfa93d1b63682234",
    },
    "reference": {
        ".gitattributes":
            "459da880b2b9f93f8777b7be3453d807609e6bdc5fd2ac8dc0e4affbe7d7107e",
        "audit/c1_execution_environment_capture_validation_v2.json":
            "fc710b896a9c1335071748b13142979c32ba0e6bff29c8e4347b528a01885457",
        "audit/c1_execution_environment_repeat_capture_v2.json":
            "d4d0538e591f95a818cf0f425498ba711dc2af9bf5e5127b591810a17c62bdc8",
        "audit/c1_p0_existing_8dot3_validation_v1.json":
            "f042a459087d4a51a0a12c6e70798a9d8e5c1b0b50ce3c76a114488339f00b89",
        "audit/c1_p0_pc1_synthetic_validation_candidate_v1.json":
            "751f600bb3d731e9b9b0204135dccf71270071c06aacd70a5e2fe013f9a9eeb1",
        "audit/c1_p0_pc1_synthetic_validation_v2.json":
            "7a2f38165cd84ead295af939fb062b4e9b58a665730e3620b0625b6df97ad989",
        "audit/c1_split_structure_recon_validation_v2.json":
            "9bec69974a3b892a74a62e5f8fc31ea11596e601ce81c7226843755e0030dfe7",
        "protocol/c1_execution_environment_reference_schema_v1.json":
            "adc4d7708cf5df785bddd1a5120e9d3f04399289bbcf81b4ba117c2c60c2d2ac",
        "protocol/c1_execution_environment_reference_v2.json":
            "d4d0538e591f95a818cf0f425498ba711dc2af9bf5e5127b591810a17c62bdc8",
        "protocol/c1_j8_determinism_preflight_repeat_freeze_manifest_v1.json":
            "7b9bbf9774a8dd232f390a0701b686536a3071bd55ea84507c833f62da81e2ce",
        "protocol/c1_p0_combined_validation_decision_candidate_v2.md":
            "e935f955cdb2f2b81e590b5ffbc7c2f92772e0f774cecc0f1c53f9e441d3c907",
        "results/c1_j8_determinism_preflight_v4_repeat_v1/gemma2_9b_it/determinism_run_metadata.json":
            "5bd476485227b6c252ea596a282e019ca7e5c185050ab864ac2ba2e4f4b1a940",
        "results/c1_j8_determinism_preflight_v4_repeat_v1/llama3.1_8b_instruct/determinism_run_metadata.json":
            "49a24342b2be65ed878d00a902806516f1262ed62e780ceb420bde916d7152f0",
        "results/c1_j8_determinism_preflight_v4_repeat_v1/mistral_7b_instruct_v0.3/determinism_run_metadata.json":
            "83cf12484a503be5f5432b3504a7dfe304f02dcec17750aff13cb3e11e185f5e",
        "results/c1_j8_determinism_preflight_v4_repeat_v1/qwen2.5_7b_instruct/determinism_run_metadata.json":
            "fda559eea21161c8a548f8d38e441ec6a3c2f0fd794b631900500c6f7e1199e9",
    },
}
HEX = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")


class Stop(Exception):
    """Fixed code and, where relevant, a path written in this file."""

    def __init__(self, code, path=""):
        super().__init__(f"{code} {path}".strip())


def require(condition, code, path=""):
    if not condition:
        raise Stop(code, path)


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def same(left, right):
    """Equality of JSON values that also distinguishes 1, 1.0 and true."""
    return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


class SafeParser(argparse.ArgumentParser):
    """Usage errors never repeat what the operator typed."""

    def error(self, message):
        raise Stop("arguments_invalid")


def parse_arguments(argv):
    """{report path: reviewed SHA-256}"""
    parser = SafeParser(add_help=False, allow_abbrev=False)
    for name in REPORTS:
        parser.add_argument("--" + name, action="append", required=True)
    values = vars(parser.parse_args(argv))
    require(all(len(items) == 1 and HEX.fullmatch(items[0]) for items in values.values()),
            "arguments_invalid")
    return {path: values[name.replace("-", "_")][0] for name, (path, _) in REPORTS.items()}


# --- Repository -------------------------------------------------------------

class Project:
    def __init__(self, own_path):
        self.root = Path(own_path).resolve().parent
        executable = shutil.which("git")
        require(executable is not None, "project_state")
        self.executable = Path(executable).resolve()
        require(Path(own_path).name == BUILDER
                and not self.executable.is_relative_to(self.root), "project_state")
        top = self.git("rev-parse", "--show-toplevel").decode("utf-8").strip()
        require(Path(top).resolve() == self.root, "project_state")
        # Staged and unstaged changes. Unlike diff, status never refreshes the index here.
        require(self.git("status", "--porcelain", "--untracked-files=no") == b"",
                "project_state")
        self.head = self.git("rev-parse", "HEAD").decode("ascii").strip()

    def git(self, *arguments, data=None, stop=("project_state",)):
        """Read-only Git command; any failure is the given STOP."""
        environment = {key: value for key, value in os.environ.items()
                       if not key.upper().startswith("GIT_")}
        try:
            return subprocess.run(
                [str(self.executable), "--no-optional-locks", "-C", str(self.root),
                 *arguments], input=data, check=True, capture_output=True,
                env=environment).stdout
        except (OSError, subprocess.CalledProcessError) as exc:
            raise Stop(*stop) from exc

    def blobs(self, paths, commit=None):
        """{path: bytes in the commit, or None}; the default commit is HEAD."""
        commit = commit or self.head
        request = "".join(f"{commit}:{path}\n" for path in paths).encode("ascii")
        answer, position, found = self.git("cat-file", "--batch", data=request), 0, {}
        for path in paths:
            end = answer.index(b"\n", position)
            header, position = answer[position:end].split(b" "), end + 1
            found[path] = None
            if header[-1] != b"missing":
                size = int(header[2])
                if header[1] == b"blob":    # not a folder
                    found[path] = answer[position:position + size]
                position += size + 1
        return found

    def read(self, path):
        """Bytes of a normal file at exactly this path, without links."""
        location = self.root / path
        try:
            state = os.lstat(location)
            require(stat.S_ISREG(state.st_mode) and state.st_nlink == 1
                    and os.path.realpath(location) == str(location),
                    "artifact_identity", path)
            return location.read_bytes()
        except OSError as exc:
            raise Stop("artifact_identity", path) from exc


def read_artifacts(project, reviewed):
    """Section 5, step 3. Returns the manifest entries and the verified bytes."""
    expected = {path: (kind, digest) for kind, files in INVENTORY.items()
                for path, digest in files.items()}
    expected.update((path, (kind, reviewed[path])) for path, kind in REPORTS.values())
    blobs = project.blobs([*expected, BUILDER])
    require(blobs[BUILDER] is not None, "artifact_identity", BUILDER)
    expected[BUILDER] = ("code", sha256(blobs[BUILDER]))
    entries, files = [], {}
    for path, (kind, digest) in sorted(expected.items()):
        raw = project.read(path)
        require(raw == blobs[path] and sha256(raw) == digest, "artifact_identity", path)
        entries.append({"path": path, "sha256": digest, "kind": kind})
        files[path] = raw
    return entries, files


# --- Reports ----------------------------------------------------------------

def unique(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("duplicate key")
    return value


def refuse(constant):
    raise ValueError(constant)


def finite(text):
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("not finite")
    return value


def document(raw, path):
    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                           parse_float=finite, parse_constant=refuse)
    except (ValueError, RecursionError) as exc:
        raise Stop("report_contract", path) from exc
    require(type(value) is dict, "report_contract", path)
    return value


def member(value, *names):
    """Nested JSON value, or None if a level is missing or is not an object."""
    for name in names:
        value = value.get(name) if type(value) is dict else None
    return value


def check_reports(project, files):
    """Section 4. Returns the number of limitations declared by the PC2 report."""
    digest = {path: sha256(raw) for path, raw in files.items()}
    others = project.blobs(NOT_LISTED)    # required by PC3 and never empty
    require(all(others.values()), "report_contract", ANALYSIS_REPORT)
    committed = {path: sha256(raw) for path, raw in others.items()}
    environment = json.loads(files[ENVIRONMENT])["runtime"]
    table = json.loads(files[TABLE])
    packages = {item["field"]: item["expected"] for item in table["active_runtime"]}
    report = {path: document(files[path], path) for path, _ in REPORTS.values()}

    def check(path, condition):
        require(condition, "report_contract", path)

    def fixed(path, **values):
        for name, value in values.items():
            check(path, name in report[path] and same(report[path][name], value))

    def same_environment(path):
        observed = {name: member(report[path], "environment", name) for name in environment}
        check(path, same(observed, environment))

    fixed(ENCODING_REFERENCE, report_type="c1_nli_encoding_reference", schema_version=1,
          producer_sha256=digest[BASELINE])
    rows = report[ENCODING_REFERENCE].get("rows")
    check(ENCODING_REFERENCE, type(rows) is list and len(rows) == 20)
    numbers = [member(row, "row_id") for row in rows]
    check(ENCODING_REFERENCE, all(type(number) is int for number in numbers)
          and len(set(numbers)) == 20)

    fixed(BASELINE_REPORT, report_type="c1_nli_baseline_technical_report", schema_version=1,
          status="passed", producer_sha256=digest[BASELINE],
          encoding_reference_sha256=digest[ENCODING_REFERENCE],
          gold_accessed=False, test_accessed=False)
    same_environment(BASELINE_REPORT)
    check(BASELINE_REPORT, same(
        member(report[BASELINE_REPORT], "effective_configuration", "runtime"), packages))
    limitations = report[BASELINE_REPORT].get("limitations")
    check(BASELINE_REPORT, type(limitations) is list)

    fixed(ANALYSIS_REPORT, report_type="c1_analysis_pc3_synthetic_validation",
          report_version=1, status="PASS", selection="all", tests_run=82, subtests_run=1605,
          environment_equals_reference=True,
          sha256={path: {**digest, **committed}[path] for path in ANALYSIS_SOURCES})
    same_environment(ANALYSIS_REPORT)
    outcomes = report[ANALYSIS_REPORT].get("tests")
    check(ANALYSIS_REPORT, type(outcomes) is dict and len(outcomes) == 82
          and all(same(outcome, "passed") for outcome in outcomes.values()))

    fixed(SYNTHETIC_REPORT, status="PASS", selection="all", tests_run=87, subtests_run=1199,
          sha256={path: {**digest, **committed}[path] for path in RUNNER_SOURCES},
          runtime={"python": environment["python_version"],
                   "numpy": environment["numpy_version"], "torch": packages["pytorch"],
                   "platform": "{platform_system}-{platform_release}-{platform_version}-SP0"
                               .format(**environment)})

    fixed(CHECK_REPORT, report_type="c1_test_runner_check", schema_version=1,
          status="passed", runner_sha256=digest[RUNNER], parser_runner_sha256=digest[R23],
          baseline_module_sha256=digest[BASELINE], runtime=packages,
          rendering_comparisons_matched=320, encoding_comparisons_matched=20,
          weights_loaded=False, test_input_read=False, gold_accessed=False)
    same_environment(CHECK_REPORT)
    for name in ("llm_local_files", "llm_weights"):
        models = report[CHECK_REPORT].get(name)
        check(CHECK_REPORT, type(models) is dict
              and set(models) == set(table["model_order"])
              and all(type(hashes) is dict and hashes and all(
                  type(value) is str and HEX.fullmatch(value) for value in hashes.values())
                  for hashes in models.values()))
    check_order(project, files, report[CHECK_REPORT].get("project_head"))
    return len(limitations)


def check_order(project, files, commit):
    """PC2 and PC3 were committed, with the listed bytes, before the PC4 check ran."""
    stop = ("report_contract", CHECK_REPORT)
    require(type(commit) is str and COMMIT.fullmatch(commit), *stop)
    project.git("merge-base", "--is-ancestor", commit, project.head, stop=stop)
    earlier = project.blobs([BASELINE_REPORT, ENCODING_REFERENCE, ANALYSIS_REPORT], commit)
    require(all(files[path] == raw for path, raw in earlier.items()), *stop)


# --- Manifest ---------------------------------------------------------------

def write_manifest(path, raw):
    """Exclusive creation, flush, fsync and read-back."""
    try:
        with open(path, "xb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        written = path.read_bytes()
    except FileExistsError as exc:
        raise Stop("manifest_exists") from exc
    except OSError as exc:
        raise Stop("manifest_write") from exc
    require(written == raw, "manifest_write")


def build(argv, own_path, say):
    reviewed = parse_arguments(argv)
    project = Project(own_path)
    path = project.root / MANIFEST
    require(not os.path.lexists(path) and project.blobs([MANIFEST])[MANIFEST] is None,
            "manifest_exists")
    entries, files = read_artifacts(project, reviewed)
    limitations = check_reports(project, files)
    raw = (json.dumps({"manifest_type": "c1_pre_campaign_manifest", "schema_version": 1,
                       "artifacts": entries}, ensure_ascii=False, indent=2, sort_keys=True,
                      allow_nan=False) + "\n").encode("utf-8")
    write_manifest(path, raw)
    say(f"commit: {project.head}")
    for kind, count in sorted(Counter(entry["kind"] for entry in entries).items()):
        say(f"{kind}: {count}")
    say(f"limitations declared by the PC2 report: {limitations}")
    say(f"{sha256(files[BUILDER])}  {BUILDER}")
    say(f"PC5 CANDIDATE WRITTEN: {len(entries)} entries\n{sha256(raw)}  {MANIFEST}")


def console(text):
    print(text, flush=True)


def main(argv=None, own_path=__file__, say=console):
    try:
        build(argv, own_path, say)
        return 0
    except Stop as stop:
        say(f"STOP: {stop}")
        return 2
    except KeyboardInterrupt:
        say("INTERRUPTED")
        return 130
    except Exception as exc:
        say(f"ERROR: unexpected [{type(exc).__name__}]")
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
