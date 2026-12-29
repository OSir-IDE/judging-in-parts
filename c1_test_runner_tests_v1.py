"""C1 test runner: synthetic tests (completion specification section 8, part 1).

Run: python -I -B c1_test_runner_tests_v1.py --project-root <study>
     [--report <new report.json>] [unittest names]

The runner under test is executed through its real command line on an invented
study: a temporary git repository, invented rows and fake models. From the real
study the tests read only the parser runner R23, the D-rule truth table, J17, the
two R1 tables, the P0 report contract, the payload schema, the environment
reference and the invented gate vectors. No model, GPU, development row, test row
or gold label is opened.
"""
import sys
if not sys.flags.isolated:
    sys.stdout.write("STOP: isolated_python_required\n")
    raise SystemExit(2)
sys.dont_write_bytecode = True

import argparse
import contextlib
import copy
import enum
import hashlib
import json
import math
import msvcrt
import os
import platform
import random
import shutil
import subprocess
import tempfile
import types
import unittest
import warnings
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import numpy as np
import torch
from huggingface_hub import constants as hub_constants

HERE = Path(__file__).resolve().parent
SOURCES = {name: (HERE / name).read_bytes() for name in (
    "c1_test_runner_v1.py", "c1_nli_baseline_checks_v1.py", "c1_llm_load_check_v1.py")}
SECRET = "INVENTEDTEXT"
VECTORS = "protocol/c1_test_runner_gate_payload_fixture_contract_candidate_v3.json"
TRUTH = "protocol/d_rule_truth_table_v1.csv"
STUDY = {}
FAKE_SOURCE = '''"""Invented stand-in: its functions come from the test process."""
import sys
globals().update(sys.modules["c1_fakes"].{name})
'''
ROWS = 3


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def load(name, raw, path):
    module = types.ModuleType(name)
    module.__file__ = str(path)
    sys.modules[name] = module
    exec(compile(raw, str(path), "exec", dont_inherit=True), module.__dict__)
    return module


def dump(value):
    return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode("ascii")


def line(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":")).encode("ascii") + b"\n"


def place(document, path, value):
    """Create the location of a JSON pointer."""
    parts = path.split("/")[1:]
    for part in parts[:-1]:
        document = document.setdefault(part, {})
    if type(value) is dict and type(document.get(parts[-1])) is dict:
        document[parts[-1]].update(copy.deepcopy(value))
    else:
        document[parts[-1]] = copy.deepcopy(value)


# --- Fakes -----------------------------------------------------------------

class Tokenizer:
    """One token per character. IDs 1 and 2 are BOS and EOS."""

    def __init__(self, model_id):
        self.model_id = model_id

    def apply_chat_template(self, messages, tokenize, add_generation_prompt):
        assert tokenize is False and add_generation_prompt is True
        return f"<{self.model_id}>{messages[0]['content']}"

    def __call__(self, text, **options):
        assert options["add_special_tokens"] is False
        return {"input_ids": [1, *(ord(letter) + 10 for letter in text)]}

    def decode(self, ids, skip_special_tokens, clean_up_tokenization_spaces):
        assert not skip_special_tokens and not clean_up_tokenization_spaces
        return "".join(chr(token - 10) for token in ids)


class DebertaV2Tokenizer:
    def __call__(self, premise, hypothesis, **options):
        ids = [1, *map(ord, premise), 2, *map(ord, hypothesis), 2]
        return {"input_ids": ids, "token_type_ids": [0] * len(ids),
                "attention_mask": [1] * len(ids)}


ANSWERS = (
    '{"label": "neutral"}',
    SECRET + " not json",
    '{"assessment": "One. Two.", "label": "entailment"}',
    '{"reference_status": "determinate", "relation_if_reference_is_determinate": '
    '"supports", "relevant_under_some_plausible_resolution": "not_applicable", '
    '"label": "entailment"}',
)


def invented_answer(ids):
    """Generated IDs as a fixed function of the prompt; every finish reason occurs."""
    choice = sum(ids) % 7
    if choice == 5:
        return [ord("x") + 10] * 256
    if choice == 6:
        return [ord("y") + 10] * 4
    text = [ord(letter) + 10 for letter in ANSWERS[choice % 4]]
    return [*text, 2]


class Interrupted(BaseException):
    """A process that ends without running any handler of its own."""


class FakeTorch(types.ModuleType):
    def __init__(self, events):
        super().__init__("torch")
        self.cuda = types.SimpleNamespace(
            manual_seed_all=lambda seed: events.append(("seed", seed)),
            empty_cache=lambda: events.append(("release",)))
        self.__version__ = torch.__version__

    def __getattr__(self, name):
        return getattr(torch, name)

    def tensor(self, values, dtype, device):
        assert device == "cuda:0"
        return torch.tensor(values, dtype=dtype)

    def manual_seed(self, seed):
        return torch.default_generator.manual_seed(seed)


class QuantizationMethod(str, enum.Enum):
    BITS_AND_BYTES = "bitsandbytes"


QuantizationMethod.__module__ = "transformers.utils.quantization_config"


def draws():
    """One value from each random generator that the frozen preflight resets."""
    return (random.random(), float(np.random.random()),
            float(torch.rand(1, generator=torch.default_generator)))


def fake_transformers():
    """The package and the one submodule that holds the real enumeration class."""
    modules = {name: types.ModuleType(name) for name in (
        "transformers", "transformers.utils", "transformers.utils.quantization_config")}
    modules["transformers.utils.quantization_config"].QuantizationMethod = QuantizationMethod
    return modules


class World:
    """Behaviour of the fake libraries. Tests change its attributes."""

    def __init__(self, table, backends, baseline_configuration):
        self.table = table
        self.backends = backends
        self.baseline_configuration = baseline_configuration
        self.reset()

    def reset(self):
        self.events = []
        self.generations = 0
        self.before_generation = lambda number: None
        self.answer = invented_answer
        self.logits = lambda row_id: [float(row_id % 3), 1.0, float(row_id % 2)]
        self.runtime = {item["field"]: item["expected"] for item in self.table["active_runtime"]}
        self.runtime["pytorch"] = torch.__version__
        self.environment = {item["field"]: item["expected"]
                            for item in self.table["active_environment"]["bindings"]}
        self.metadata = lambda value: value
        self.baseline_metadata = lambda value: value
        self.context_limit = 100_000
        self.bos_ok = lambda model_id, ids: True
        self.render = lambda model_id, text: text
        self.torch = FakeTorch(self.events)
        self.load_error = None

    # R23 functions
    def import_runtime(self, state):
        self.events.append(("import_runtime",))
        return np, self.torch, types.SimpleNamespace(), None

    def load_llm(self, state, info):
        self.events.append(("load", info["id"]))
        self.new_model = True
        print(SECRET, "library message")
        warnings.warn(SECRET + " library warning")
        if self.load_error:
            raise self.load_error
        backend = copy.deepcopy(self.backends[info["id"]])
        backend["bitsandbytes_config"]["quant_method"] = QuantizationMethod.BITS_AND_BYTES
        backend["model_runtime"] = dict(self.runtime)
        world = self

        class Model:
            def generate(self, input_ids, attention_mask, generation_config):
                assert generation_config == ("greedy", info["id"])
                assert torch.is_inference_mode_enabled()
                assert attention_mask.tolist() == [[1] * input_ids.shape[1]]
                world.started()
                ids = input_ids[0].tolist()
                return torch.tensor([ids + world.answer(ids)])
        return Model(), ("greedy", info["id"]), self.metadata(backend)

    def load_nli(self, *arguments):
        self.events.append(("load", "nli_baseline"))
        self.new_model = True
        return object(), []

    def started(self):
        """Called at each inference: the first one of a model shows the random state."""
        self.generations += 1
        if self.new_model:
            self.events.append(("first inference", draws()))
            self.new_model = False
        self.before_generation(self.generations)

    # Baseline functions
    def predict(self, numpy, torch_, model, encoded, identifier=None):
        self.started()
        logits = self.logits(identifier)
        exponentials = [math.exp(value) for value in logits]
        return self.baseline["build_prediction"](
            numpy, logits, [value / sum(exponentials) for value in exponentials], identifier)


# --- Invented study --------------------------------------------------------

class Lab:
    """Temporary repository with the frozen layout and invented content."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.root = self.folder / "study"
        self.root.mkdir()
        self.runner = load("runner_under_test", SOURCES["c1_test_runner_v1.py"],
                           self.root / "c1_test_runner_v1.py")
        self.files = {}
        self.build_files()
        self.install_fakes()
        self.commit()
        self.write_pc5()

    def put(self, path, raw):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        self.files[path] = sha(raw)
        return self.files[path]

    def build_files(self):
        r = self.runner
        history = json.loads(STUDY[r.HISTORICAL_TABLE])
        table = json.loads(STUDY[r.TABLE])
        documents = {}

        def bind(source, value):
            place(documents.setdefault(source["path"], {}), source["json_pointer"], value)

        self.backends = {}
        for old, new in zip(history["configuration_bindings"], table["configuration_bindings"]):
            expected = old["expected"]
            bind(old["source"], expected)
            bind(old["cross_check_source"], expected)
            bind(old["dry_run_generation_cross_check"], expected["effective_generation_config"])
            current = copy.deepcopy(expected)
            current["model_runtime"]["gpu_driver"] = table["approved_gpu_driver"]
            bind(new["source"], current)
            self.backends[old["model_id"]] = current
        for item in history["runtime_bindings"]:
            bind(item["source"], item["expected"])
        self.models = [{"id": model_id, "repo_id": f"invented/{model_id}", "revision": "rev"}
                       for model_id in r.MODELS]
        family = {"order": list(r.MODELS), "models": self.models}
        for path, value in (("protocol/j8_common_backend_policy_v1.json", {}),
                            ("protocol/j13_preexecution_policy_v2.json", {}),
                            ("protocol/j11_primary_model_set_backend_policy_v2.json",
                             {"primary_model_family": family})):
            documents.setdefault(path, {}).update(value)
        environment = json.loads(STUDY[r.ENVIRONMENT])
        documents[r.ENVIRONMENT] = environment
        for path, document in documents.items():
            self.put(path, dump(document))

        invented = [path for path, _ in r.j17_references(STUDY[r.J17])]
        others = [r.AMENDMENT, r.COMPLETION, r.TYPE_CORRECTION, r.P0_TOOL,
                  "audit/invented_analysis_report.json", "protocol/invented_template.txt"]
        for path in (*invented, *others):
            if path not in self.files:
                self.put(path, f"invented {path}\n".encode())
        self.dev_rows = [{"row_id": 2 * n, "hypothesis": f"{SECRET} dev {n}",
                          "premise": f"premise {n}", "source": "invented"}
                         for n in range(r.SAMPLE_ROWS + 2)]
        self.put(r.DEVELOPMENT_INPUT, b"".join(map(line, self.dev_rows)))
        for model_id in r.MODELS:
            self.put(f"results/c1_schema_v2_dev/{model_id}/"
                     "rendered_prompt_audit_20_schema_v2.jsonl", model_id.encode() + b"\n")

        def refresh(value):
            """Replace each real hash with the one of the invented file."""
            if type(value) is dict:
                if type(value.get("path")) is str and "sha256" in value:
                    if value["path"] not in self.files:
                        self.put(value["path"], f"invented {value['path']}\n".encode())
                    value["sha256"] = self.files[value["path"]]
                for item in value.values():
                    refresh(item)
            elif type(value) is list:
                for item in value:
                    refresh(item)

        self.put(r.R23, FAKE_SOURCE.format(name="r23").encode())
        self.put(r.BASELINE, FAKE_SOURCE.format(name="baseline").encode())
        self.put(r.PROMPT_MANIFEST, dump({
            "frozen_files": {"protocol/j8_execution_backend_spec_v1.txt": {
                "sha256": self.files["protocol/j8_execution_backend_spec_v1.txt"]}},
            "templates": {"path": "protocol/invented_template.txt",
                          "sha256": self.files["protocol/invented_template.txt"]}}))
        self.put(r.DEVELOPMENT_FREEZE, dump({"artifacts": [
            {"path": path, "sha256": digest} for path, digest in self.files.items()
            if path.startswith("results/c1_schema_v2_dev/")]}))
        text = STUDY[r.J17].decode("utf-8")
        for path, digest in r.j17_references(STUDY[r.J17]):
            text = text.replace(digest, self.files[path])
        self.put(r.J17, text.encode("utf-8"))
        self.put(r.PAYLOAD_SCHEMA, STUDY[r.PAYLOAD_SCHEMA])
        self.put(r.WIRE, b"invented wire contract\n")
        refresh(history)
        self.put(r.HISTORICAL_TABLE, dump(history))
        refresh(table)
        self.put(r.TABLE, dump(table))
        self.table = table
        contract = json.loads(STUDY[r.P0_CONTRACT])
        contract["identity_expectations"]["j17_sha256"] = self.files[r.J17]
        self.contract = contract
        self.put(r.P0_CONTRACT, dump(contract))
        self.put(r.RUNNER, SOURCES[r.RUNNER])
        for path in r.FIXED_SHA256:
            r.FIXED_SHA256[path] = self.files[path]

        self.baseline = load("real_baseline", SOURCES["c1_nli_baseline_checks_v1.py"],
                             "real_baseline")
        configuration = {"invented": True, "values": [1, 2.5, None, "x"]}
        reference = dump({
            "report_type": "c1_nli_encoding_reference", "repo_id": self.baseline.REPO_ID,
            "revision": self.baseline.REVISION, "producer_sha256": self.files[r.BASELINE],
            "development_input_sha256": self.files[r.DEVELOPMENT_INPUT],
            "rows": [{"row_id": row["row_id"], "encoded_input_sha256": sha(json.dumps(
                DebertaV2Tokenizer()(row["premise"], row["hypothesis"])["input_ids"],
                separators=(",", ":")).encode())}
                for row in self.dev_rows[:r.SAMPLE_ROWS]]})
        self.put(r.BASELINE_REPORT, dump({
            "status": "passed", "producer_sha256": self.files[r.BASELINE],
            "encoding_reference_sha256": self.put(r.ENCODING_REFERENCE, reference),
            "effective_configuration": configuration,
            "effective_configuration_sha256": self.baseline.configuration_sha256(
                configuration)}))
        self.world = World(table, self.backends, configuration)

        self.hub = self.folder / "hub"
        for model_id in r.MODELS:
            snapshot = self.hub / f"models--invented--{model_id}" / "snapshots" / "rev"
            snapshot.mkdir(parents=True)
            (snapshot / "tokenizer.json").write_bytes(model_id.encode())
            (snapshot / "model.safetensors").write_bytes(b"weights " + model_id.encode())

    def install_fakes(self):
        r, world, real = self.runner, self.world, STUDY["r23_module"]
        models = {info["id"]: info for info in self.models}
        state = types.SimpleNamespace(
            root=self.root, models=models, truth_lookup=STUDY["truth"],
            j11={"primary_model_family": {"order": list(r.MODELS)}})

        def frozen_state(root):
            assert root == self.root
            return state

        def bos(state, info, ids):
            real.require(world.bos_ok(info["id"], ids), "BOS " + SECRET)

        def render(tokenizer, text):
            return world.render(tokenizer.model_id, real.render_user_prompt(tokenizer, text))

        def template(state, condition):
            return condition + "|{premise}|{hypothesis}"

        def audit_hashes(state, model_id, rows):
            tokenizer = Tokenizer(model_id)
            return {(condition, row["row_id"]): sha(real.render_user_prompt(
                tokenizer, real.substitute_prompt(template(state, condition), row)).encode())
                for condition in r.CONDITIONS for row in rows}

        fakes = types.ModuleType("c1_fakes")
        fakes.r23 = {
            **{name: getattr(real, name) for name in (
                "ProtocolError", "require", "CONDITIONS", "MAX_NEW_TOKENS",
                "MANIFEST_V4_SHA256", "substitute_prompt", "tokenize_rendered",
                "sha256_text", "decode_generated_tokens", "parse_output", "FrozenState")},
            "J8_POLICY_SHA256": self.files["protocol/j8_common_backend_policy_v1.json"],
            "J13_V2_JSON_SHA256": self.files["protocol/j13_preexecution_policy_v2.json"],
            "J11_POLICY_SHA256": self.files[
                "protocol/j11_primary_model_set_backend_policy_v2.json"],
            "verify_frozen_state": frozen_state,
            "verify_j16_final_freeze": lambda state: None,
            "prompt_template_text": template, "render_user_prompt": render,
            "load_dev_rows": lambda state: copy.deepcopy(self.dev_rows),
            "load_frozen_prompt_audit_hashes": audit_hashes,
            "import_runtime": world.import_runtime,
            "runtime_metadata": lambda torch_: dict(world.runtime),
            "load_tokenizer_and_config": lambda state, info: (
                Tokenizer(info["id"]), None, world.context_limit,
                {"in_effective_eos": True}),
            "effective_eos_ids": lambda state, info: [2],
            "verify_bos_guardrail": bos, "load_model": world.load_llm}
        world.baseline = {name: value for name, value in vars(self.baseline).items()
                          if not name.startswith("__")}
        fakes.baseline = {
            **world.baseline,
            "observe_environment": lambda numpy: dict(world.environment),
            "set_offline": lambda: world.events.append(("offline",)),
            "locate_snapshot": lambda: "invented snapshot",
            "load_tokenizer_and_config": lambda transformers, snapshot: (
                DebertaV2Tokenizer(), None),
            "load_model": world.load_nli,
            "effective_configuration": lambda *args: world.baseline_metadata(
                copy.deepcopy(world.baseline_configuration)),
            "predict": world.predict}
        sys.modules["c1_fakes"] = fakes

    def git(self, *arguments):
        environment = {key: value for key, value in os.environ.items()
                       if not key.startswith("GIT_")}
        return subprocess.run(["git", "-C", str(self.root), *arguments], check=True,
                              capture_output=True, env=environment).stdout

    def commit(self):
        if not (self.root / ".git").exists():
            self.git("init", "-q")
            for name, value in (("user.name", "invented"), ("user.email", "x@example.invalid"),
                                ("core.autocrlf", "false"), ("commit.gpgsign", "false")):
                self.git("config", name, value)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "invented")

    def write_pc5(self):
        """Run the check command, then commit its report and an invented PC5."""
        r = self.runner
        folder = self.folder / "check"
        code, console = self.launch("check", "--project-root", self.root,
                                    "--output-dir", folder)
        assert code == 0, console
        self.check_console = console
        self.check_report = (folder / Path(r.CHECK_REPORT).name).read_bytes()
        self.put(r.CHECK_REPORT, self.check_report)
        self.put(r.TESTS, b"invented suite\n")
        self.synthetic = {"status": "PASS", "selection": "all", **r.SYNTHETIC_TOTALS,
                          "sha256": {path: self.files[path] for path in (r.RUNNER, r.TESTS)}}
        self.put(r.SYNTHETIC_REPORT, dump(self.synthetic))
        kinds = {**{path: "reference" for path in r.FIXED_SHA256}, **r.REQUIRED_KINDS,
                 "audit/invented_analysis_report.json": "analysis_verification_report"}
        self.pc5 = {"manifest_type": "c1_pre_campaign_manifest", "schema_version": 1,
                    "artifacts": [{"path": path, "sha256": self.files[path], "kind": kind}
                                  for path, kind in kinds.items()]}
        self.put(r.PC5, dump(self.pc5))
        self.commit()

    def launch(self, *arguments):
        """The real entry point. Returns the exit code and the operator's console."""
        console = []
        output = self.runner.Output()
        output.say = console.append
        with patch.dict(sys.modules, fake_transformers()), \
                patch.object(hub_constants, "HF_HUB_CACHE", str(self.hub)):
            try:
                code = self.runner.main([str(item) for item in arguments], output)
            finally:
                output.restore()
        return code, "\n".join(console)


LAB = None


def invented_rows(count, overlength=()):
    rows = []
    for n in range(count):
        premise = f"premise {n} \u00e8"
        if n in overlength:
            premise = "p" * overlength[n]
        rows.append({"row_id": n + 5, "hypothesis": f"{SECRET} {n}", "premise": premise,
                     "source": "" if n == 1 else "invented"})
    return rows


class Campaign:
    """One campaign directory with an invented P0 result."""

    def __init__(self, folder, rows):
        self.root = Path(folder)
        self.rows = rows
        r = LAB.runner
        raw = b"".join((json.dumps(row, ensure_ascii=False, separators=(",", ":"))
                        + "\n").encode("utf-8") for row in rows)
        empty = {name: sum(row[name] == "" for row in rows) for name in r.FIELDS[1:]}
        identity = LAB.contract["identity_expectations"]
        self.report = {
            **LAB.contract["fixed_values"], "empty_string_counts": empty,
            "git_version": "git version invented", "j17_sha256": identity["j17_sha256"],
            "output": {"path": r.INPUT, "sha256": sha(raw), "bytes": len(raw),
                       "lines": len(rows)},
            "p0_specification_sha256": identity["p0_specification_sha256"],
            "pc5_sha256": LAB.files[r.PC5],
            "python_version": LAB.world.environment["python_version"],
            "repository_commit": "a" * 40, "tool_sha256": LAB.files[r.P0_TOOL],
            "source_hashes": {name: {"sha256": digest, "verified": True} for name, digest
                              in identity["production_source_sha256"].items()}}
        (self.root / "inputs").mkdir(parents=True)
        (self.root / "materialization").mkdir()
        (self.root / r.INPUT).write_bytes(raw)
        self.write_report()

    def write_report(self):
        (self.root / LAB.runner.P0_REPORT).write_bytes(dump(self.report))

    def confirmation(self):
        """The hash that P0 prints when it completes."""
        path = Path(self.root) / LAB.runner.P0_REPORT
        return sha(path.read_bytes()) if path.exists() else "0" * 64

    def run(self, command, *options):
        if not options:
            options = ("--no-incident-since-last-segment",) if command == "P6" \
                else ("--uninterrupted",)
        return LAB.launch(command, "--project-root", LAB.root, "--campaign-root", self.root,
                          "--pc5", LAB.runner.PC5,
                          "--p0-report-sha256", self.confirmation(), *options)

    def resume(self, command):
        return self.run(command, "--resume", "process", "--resume-reason", "invented crash")

    def segment(self, number):
        return self.root / "segments" / f"segment_{number:04d}"

    def segments(self):
        folder = self.root / "segments"
        return sorted(folder.iterdir()) if folder.exists() else []

    def records(self):
        found = []
        for folder in self.segments():
            path = folder / "records.jsonl"
            if path.exists():
                found += [json.loads(item) for item in path.read_bytes().split(b"\n")[:-1]]
        return found

    def contents(self):
        return [(record["key"], record["payload"]) for record in self.records()]

    def snapshot(self):
        return {str(path.relative_to(self.root)): path.read_bytes() if path.is_file() else None
                for path in self.root.rglob("*")}

    def manifest(self):
        return json.loads((self.root / LAB.runner.MANIFEST).read_bytes())

    def edit(self, number, name, change):
        path = self.segment(number) / name
        path.write_bytes(change(path.read_bytes()))

    def drop_close(self, number):
        """Turn a closed segment into an abrupt one."""
        (self.segment(number) / "segment_close.json").unlink()


class Case(unittest.TestCase):
    # Git answers are reused where a test never changes the invented repository.
    # CompleteRun and Repository always run the real git.
    reuse_git = True
    git_answers = {}

    def setUp(self):
        if self.reuse_git:
            project = LAB.runner.Project
            original, answers = project.git, Case.git_answers

            def reused(instance, *arguments, data=None):
                key = (str(instance.root), arguments, data)
                if key not in answers:
                    answers[key] = original(instance, *arguments, data=data)
                return answers[key]
            patcher = patch.object(project, "git", reused)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.folder = Path(tempfile.mkdtemp(dir=LAB.folder))
        self.count = 0
        LAB.world.reset()
        self.use_rows(ROWS)

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def use_rows(self, count):
        patcher = patch.object(LAB.runner, "TEST_ROWS", count)
        patcher.start()
        self.addCleanup(patcher.stop)

    def campaign(self, rows=None, source=None):
        self.count += 1
        folder = self.folder / f"campaign{self.count}"
        if source is None:
            return Campaign(folder, rows or invented_rows(ROWS))
        shutil.copytree(source.root, folder)
        copied = copy.copy(source)
        copied.root = folder
        return copied

    def passes(self, answer):
        self.assertEqual(answer[0], 0, answer[1])
        return answer[1]

    def stops(self, answer, code):
        self.assertEqual(answer[0], 2, answer[1])
        self.assertRegex(answer[1].split("\n")[-1], rf"STOP: {code}( \[|$)")
        return answer[1]

    def interrupt_at(self, campaign, command, number, launch=None):
        """End the process just before the given model call."""
        def interrupt(call):
            if call == number:
                raise Interrupted
        LAB.world.generations = 0
        LAB.world.before_generation = interrupt
        with self.assertRaises(Interrupted):
            (launch or campaign.run)(command)
        LAB.world.before_generation = lambda call: None

    def finished(self):
        """A complete campaign up to P5, built once and copied."""
        if Case.complete is None:
            folder = LAB.folder / "complete"
            source = Campaign(folder, invented_rows(ROWS))
            self.passes(source.run("P4"))
            self.passes(source.run("P5"))
            Case.complete = source
        return self.campaign(source=Case.complete)

    complete = None


# --- Tests -----------------------------------------------------------------

class FrozenFormats(unittest.TestCase):
    def test_constants_match_the_study(self):
        fresh = load("fresh_runner", SOURCES["c1_test_runner_v1.py"], "fresh_runner")
        for path, digest in fresh.FIXED_SHA256.items():
            raw = SOURCES[path] if path in SOURCES else STUDY[path]
            self.assertEqual(sha(raw), digest, path)
        self.assertEqual(len(fresh.GATE_REASONS), 38)
        self.assertEqual(len(fresh.STOP_CODES), 43)
        self.assertEqual(len(fresh.j17_references(STUDY[fresh.J17])), 27)
        self.assertEqual((fresh.TEST_ROWS, fresh.SAMPLE_ROWS), (861, 20))
        self.assertEqual(fresh.MODELS, json.loads(STUDY[fresh.TABLE])["model_order"])

    def vectors(self):
        fixture = json.loads(STUDY[VECTORS])
        base = next(item for item in fixture["vectors"]
                    if item["case_id"] == "failed_null_details_is_preserved_failure")
        added = [{**base, "case_id": name, "expected_STOP": "gate_payload_identity",
                  "payload": {**base["payload"], "reason": reason}}
                 for name, reason in (("failed_unknown_reason", "invented_reason"),
                                      ("failed_newline_suffixed_reason",
                                       "p1_runtime_identity\n"))]
        return fixture, fixture["vectors"] + added

    def binding(self, context):
        return LAB.runner.Binding(
            set(context["mandatory_identity_paths"]), context["environment_fields"],
            set(context["required_runtime_fields"]),
            set(context["required_configuration_roles"]), context["model_order"],
            context["condition_order"], context["development_sample_row_ids"],
            json.loads(STUDY[LAB.runner.PAYLOAD_SCHEMA]))

    def test_41_payload_vectors(self):
        fixture, vectors = self.vectors()
        self.assertEqual(len(vectors), 41)
        binding = self.binding(fixture["synthetic_binding_context"])
        for item in vectors:
            with self.subTest(item["case_id"]):
                stop = (LAB.runner.payload_stop(item["payload"], binding)
                        if item["schema_kind"] == "gate"
                        else LAB.runner.post_load_stop(item["payload"]))
                self.assertEqual(stop, item["expected_STOP"])

    def test_wrong_json_types_in_a_payload_are_a_stop(self):
        fixture, vectors = self.vectors()
        binding = self.binding(fixture["synthetic_binding_context"])
        for item in vectors[:4]:
            for name in item["payload"]["details"]:
                for wrong in (None, [], {}, [None], [{}], "x", 1.5, [[1]]):
                    payload = copy.deepcopy(item["payload"])
                    payload["details"][name] = wrong
                    with self.subTest(case=item["case_id"], field=name, value=wrong):
                        self.assertIn(LAB.runner.payload_stop(payload, binding),
                                      LAB.runner.GATE_REASONS)

    def test_failed_payload_details_follow_the_schema(self):
        """A failed payload keeps its reason only with null or typed details."""
        fixture, vectors = self.vectors()
        binding = self.binding(fixture["synthetic_binding_context"])

        def stop(payload, details):
            return LAB.runner.payload_stop({
                **payload, "status": "failed", "reason": "p2_input_identity",
                "details": details}, binding)
        for item in vectors[:4]:
            payload = item["payload"]
            good = payload["details"]
            self.assertEqual(stop(payload, good), "p2_input_identity")
            self.assertEqual(stop(payload, None), "p2_input_identity")
            self.assertEqual(stop(payload, {**good, "extra": 1}), "gate_payload_identity")
            for name, value in good.items():
                wrong = {**good, name: value + 0.0 if type(value) is int else 1.5}
                missing = {key: other for key, other in good.items() if key != name}
                with self.subTest(case=item["case_id"], field=name):
                    self.assertEqual(stop(payload, wrong), "gate_payload_identity")
                    self.assertEqual(stop(payload, missing), "gate_payload_identity")
                if type(value) is list:
                    first = {**value[0], "equal" if "equal" in value[0] else
                             "tracked_clean": 1}
                    self.assertEqual(stop(payload, {**good, name: [first]}),
                                     "gate_payload_identity")
            self.assertEqual(stop(payload, dict.fromkeys(good, "invented")),
                             "gate_payload_identity")

    def test_configuration_bytes(self):
        vector = json.loads(STUDY[VECTORS])["configuration_canonicalization_vector"]
        raw = LAB.runner.canonical(vector["input"])
        self.assertEqual((len(raw), sha(raw)),
                         (vector["expected_byte_count"], vector["expected_sha256"]))

    def test_strict_json(self):
        for raw in (b'\xef\xbb\xbf{}', b'{"a":1,"a":1}', b'{"a":NaN}', b'{"a":1e999}',
                    b'{"a":-Infinity}', b'\xff', b'{', b'{} {}'):
            with self.subTest(raw), self.assertRaises(ValueError):
                LAB.runner.strict_json(raw)

    def test_relative_paths(self):
        valid = LAB.runner.valid_relative
        self.assertTrue(valid("a/b_1.json"))
        for path in ("", "/a", "a/", "a//b", "../a", "a/..", "a\\b", "c:/a", "a:b", "a ",
                     "a.", "NUL", "con.txt", "a/com1.x", "a\n", "PROGRA~1", "a?", None, 1):
            with self.subTest(path):
                self.assertFalse(valid(path))


class CompleteRun(Case):
    """Amendment section 10, items 1, 12 and 14."""
    reuse_git = False

    def recount(self, campaign):
        """Aggregates computed again from the raw records only."""
        payloads = [record["payload"] for record in campaign.records()]
        cells = []
        for model_id in LAB.runner.MODELS:
            for condition in LAB.runner.CONDITIONS:
                chosen = [p for p in payloads
                          if (p["model_id"], p["condition"]) == (model_id, condition)]
                reasons = Counter(p["finish_reason"] for p in chosen)
                cells.append({
                    "model_id": model_id, "condition": condition, "rows": len(chosen),
                    "valid_predictions": len([p for p in chosen if p["parse"]["label"]]),
                    "finish_reasons": {name: reasons.get(name, 0)
                                       for name in ("eos", "max_new_tokens", "other")},
                    "max_token_hits": len([p for p in chosen
                                           if len(p["generated_token_ids_raw"]) == 256])})
        baseline = [p for p in payloads if p["model_id"] == "nli_baseline"]
        long = [p for p in baseline if p["input_token_count"] > 512]
        ties = [p for p in baseline if p not in long
                and sorted(p["logits"])[1] == sorted(p["logits"])[2]]
        return cells, {"rows": len(baseline), "evaluable": len(baseline) - len(long),
                       "not_evaluable_overlength": len(long), "ties": len(ties)}

    def check_manifest(self, campaign, count):
        r, manifest = LAB.runner, campaign.manifest()
        self.assertEqual(set(manifest), {"wire_version", "manifest_type", "inventory",
                                         "identities", "aggregates"})
        listed = {item["path"]: item for item in manifest["inventory"]}
        actual = {path.relative_to(campaign.root).as_posix(): path.read_bytes()
                  for path in campaign.root.rglob("*") if path.is_file()}
        del actual[r.MANIFEST]
        self.assertEqual(list(listed), sorted(actual))
        for path, raw in actual.items():
            lines = raw.count(b"\n") + (1 if raw and raw[-1:] != b"\n" else 0)
            self.assertEqual(listed[path], {"path": path, "sha256": sha(raw),
                                            "bytes": len(raw), "lines": lines})
        self.assertEqual(manifest["identities"], {
            "test_input_sha256": sha(actual[r.INPUT]),
            "p0_report_sha256": sha(actual[r.P0_REPORT]),
            "runner_sha256": LAB.files[r.RUNNER], "j17_sha256": LAB.files[r.J17],
            "pc5_sha256": LAB.files[r.PC5], "parser_runner_sha256": LAB.files[r.R23],
            "amendment_sha256": LAB.files[r.AMENDMENT],
            "references": [{"path": path, "sha256": LAB.files[path]} for path in sorted(
                {item["path"] for item in LAB.pc5["artifacts"] if item["kind"] != "code"}
                | {path for path, _ in r.j17_references(STUDY[r.J17])})]})
        listed = {item["path"] for item in manifest["identities"]["references"]}
        self.assertLessEqual({r.WIRE, r.J17, r.ENVIRONMENT, r.DEVELOPMENT_INPUT}, listed)
        cells, baseline = self.recount(campaign)
        found = manifest["aggregates"]
        self.assertEqual(found["llm_cells"], cells)
        self.assertEqual(found["baseline"], baseline)
        self.assertEqual(found["final_records_verified"], count)
        return found

    def test_full_size_campaign(self):
        self.use_rows(861)
        rows = invented_rows(861, {7: 512 - 3 - len(SECRET) - 2, 8: 512 - 3 - len(SECRET) - 1})
        campaign = self.campaign(rows)
        with patch.object(LAB.runner.os, "fsync"):
            consoles = [self.passes(campaign.run(name)) for name in ("P4", "P5", "P6")]
        aggregates = self.check_manifest(campaign, 14637)
        records = campaign.records()
        self.assertEqual([tuple(record["key"].values()) for record in records], [
            *((condition, model, "P4", row["row_id"]) for model in LAB.runner.MODELS
              for condition in LAB.runner.CONDITIONS for row in rows),
            *(("NLI-baseline", "nli_baseline", "P5", row["row_id"]) for row in rows)])
        limits = [record["payload"] for record in records[-861:]][7:9]
        self.assertEqual([(p["input_token_count"], p["status"], p["logits"] is None)
                          for p in limits],
                         [(512, "evaluable", False), (513, "not_evaluable_overlength", True)])
        self.assertEqual(aggregates["segments"], {
            "total": 2, "completed": 2, "stopped": 0, "abrupt": 0, "inert": 0})
        self.assertGreater(aggregates["baseline"]["ties"], 0)
        for console in consoles:
            self.assertNotIn(SECRET, console)

    def test_library_text_reaches_only_the_error_log(self):
        campaign = self.finished()
        self.assertIn(SECRET.encode(), (campaign.segment(1) / "errors.log").read_bytes())
        for folder in campaign.segments():
            for name in ("segment_metadata.json", "gate_report.json", "segment_close.json"):
                self.assertNotIn(SECRET.encode(), (folder / name).read_bytes())
        for path in (campaign.root / LAB.runner.PAYLOADS).rglob("*.json"):
            self.assertNotIn(SECRET.encode(), path.read_bytes())
        self.passes(campaign.run("P6"))
        self.assertNotIn(SECRET.encode(),
                         (campaign.root / LAB.runner.MANIFEST).read_bytes())

    def test_order_of_runtime_model_seed_and_release(self):
        seed = LAB.world.runtime["seed"]

        def fresh():
            random.seed(seed)
            np.random.seed(seed)
            torch.default_generator.manual_seed(seed)
            return draws()

        def model(name, release=(("release",),)):
            return [("load", name), ("seed", seed), ("first inference", fresh()), *release]
        launch = [("offline",), ("import_runtime",)]
        campaign = self.campaign()
        self.interrupt_at(campaign, "P4", 15)
        self.assertEqual(LAB.world.events, launch + model(LAB.runner.MODELS[0])
                         + model(LAB.runner.MODELS[1], ()))
        LAB.world.events.clear()
        self.passes(campaign.resume("P4"))
        self.assertEqual(LAB.world.events, launch + [
            event for name in LAB.runner.MODELS[1:] for event in model(name)])
        LAB.world.events.clear()
        self.passes(campaign.run("P5"))
        self.assertEqual(LAB.world.events, launch + model("nli_baseline", ()))

    def test_generated_text_is_rebuilt_from_the_ids(self):
        for record in self.finished().records()[:48]:
            payload = record["payload"]
            self.assertEqual(payload["generated_token_count"],
                             len(payload["generated_token_ids_raw"]))
            self.assertEqual(payload["hit_max_new_tokens"],
                             payload["generated_token_count"] == 256)

    def test_check_command(self):
        report = json.loads(LAB.check_report)
        self.assertEqual((report["rendering_comparisons_matched"],
                          report["encoding_comparisons_matched"], report["runtime_checks"]),
                         (320, 20, 56))
        self.assertEqual(set(report["llm_local_files"][LAB.runner.MODELS[0]]),
                         {"tokenizer.json"})
        self.assertEqual(report["llm_weights"][LAB.runner.MODELS[0]],
                         {"model.safetensors": sha(b"weights "
                                                   + LAB.runner.MODELS[0].encode())})
        self.assertNotIn(SECRET.encode(), LAB.check_report)
        self.assertNotIn(("load", LAB.runner.MODELS[0]), LAB.world.events)


class Interruptions(Case):
    """Items 2, 3, 8, 10 and 11."""

    def test_saved_rows_are_never_generated_again(self):
        reference = self.finished().contents()
        for phase, calls in (("P4", (1, 2, 3, 4, 12, 13, 25, 48)), ("P5", (1, 2, 3))):
            for call in calls:
                with self.subTest(phase=phase, call=call):
                    campaign = self.campaign()
                    if phase == "P5":
                        self.passes(campaign.run("P4"))
                    self.interrupt_at(campaign, phase, call)
                    LAB.world.generations = 0
                    self.passes(campaign.resume(phase))
                    total = 48 if phase == "P4" else 3
                    self.assertEqual(LAB.world.generations, total - call + 1)
                    if phase == "P4":
                        self.passes(campaign.run("P5"))
                    self.passes(campaign.run("P6"))
                    self.assertEqual(campaign.contents(), reference)
                    aggregates = campaign.manifest()["aggregates"]
                    self.assertEqual((aggregates["exposed_segments"],
                                      aggregates["possibly_recomputed_keys"]), (1, 1))
                    self.assertEqual(aggregates["interruption_kinds"],
                                     {"process": 1, "system": 0, "unknown": 0})

    def test_ctrl_c_leaves_an_abrupt_segment(self):
        campaign = self.campaign()

        def interrupt(call):
            if call == 5:
                raise KeyboardInterrupt
        LAB.world.before_generation = interrupt
        code, console = campaign.run("P4")
        self.assertEqual((code, console.split("\n")[-1]), (130, "P4 INTERRUPTED"))
        self.assertFalse((campaign.segment(1) / "segment_close.json").exists())

    def test_unexpected_error_shows_only_its_class(self):
        campaign = self.campaign()

        def fail(call):
            raise RuntimeError(SECRET)
        LAB.world.before_generation = fail
        code, console = campaign.run("P4")
        self.assertEqual((code, console.split("\n")[-1]),
                         (3, "P4 ERROR: unexpected [RuntimeError]"))
        self.assertIn(SECRET.encode(), (campaign.segment(1) / "errors.log").read_bytes())
        self.assertFalse((campaign.segment(1) / "segment_close.json").exists())

    def test_incomplete_tail_is_ignored_and_counted(self):
        reference = self.finished().contents()
        for tail in (b"{", b'{"kind":"llm_record"}', b"\xff\xfe"):
            with self.subTest(tail):
                campaign = self.campaign()
                self.interrupt_at(campaign, "P4", 5)
                campaign.edit(1, "records.jsonl", lambda raw: raw + tail)
                self.passes(campaign.resume("P4"))
                self.passes(campaign.run("P5"))
                self.passes(campaign.run("P6"))
                self.assertEqual(campaign.contents()[4:], reference[4:])
                self.assertEqual(campaign.manifest()["aggregates"]["incomplete_tails"], 1)

    def test_complete_line_cut_before_its_newline_is_a_tail(self):
        campaign = self.campaign()
        self.interrupt_at(campaign, "P4", 5)
        campaign.edit(1, "records.jsonl", lambda raw: raw[:-1])
        LAB.world.generations = 0
        self.passes(campaign.resume("P4"))
        self.assertEqual(LAB.world.generations, 45)

    def test_every_creation_and_write_can_fail(self):
        """A failed write leaves no close; the next launch completes the phase."""
        reference = self.finished().contents()
        runner = LAB.runner
        real_write, real_append = runner.write_new, runner.Writer.append
        expected = {"P4": ["segment_initialization", *["gate_payload_persistence"] * 3,
                           "gate_report_persistence", *["gate_payload_persistence"] * 4,
                           "segment_closure"],
                    "P5": ["segment_initialization", *["gate_payload_persistence"] * 3,
                           "gate_report_persistence", "gate_payload_persistence",
                           "segment_closure"]}
        for phase, codes in expected.items():
            for position, code in enumerate(codes):
                for cut in (0, 7, None):
                    with self.subTest(phase=phase, write=position, cut=cut):
                        campaign = self.campaign()
                        if phase == "P5":
                            self.passes(campaign.run("P4"))
                        calls = []

                        def failing(path, data, stop):
                            calls.append(path)
                            if len(calls) != position + 1:
                                return real_write(path, data, stop)
                            path.write_bytes(data[:cut])
                            raise runner.WriteStop(stop)
                        with patch.object(runner, "write_new", failing):
                            self.stops(campaign.run(phase), code)
                        closed = campaign.segment(1 if phase == "P4" else 2) \
                            / "segment_close.json"
                        self.assertEqual(closed.exists(), position == len(codes) - 1)
                        done = position == len(codes) - 1 and cut is None
                        if done:
                            continue
                        self.passes(campaign.resume(phase))
                        if phase == "P4":
                            self.passes(campaign.run("P5"))
                        self.passes(campaign.run("P6"))
                        self.assertEqual(campaign.contents(), reference)

        campaign = self.campaign()

        def failing_append(writer, record):
            if record["key"]["row_id"] == 6:
                writer.records.write(b'{"half')
                raise runner.WriteStop("row_persistence")
            real_append(writer, record)
        with patch.object(runner.Writer, "append", failing_append):
            self.stops(campaign.run("P4"), "row_persistence")
        self.passes(campaign.resume("P4"))

    def test_rows_just_written_are_checked_before_the_close(self):
        runner = LAB.runner
        real_append = runner.Writer.append

        def wrong_append(writer, record):
            if record["key"]["condition"] == "D-matched" and record["key"]["row_id"] == 6:
                record = {**record, "payload": {**record["payload"], "input_token_count": 1}}
            real_append(writer, record)

        def lost_append(writer, record):
            if record["key"]["row_id"] != 7:
                real_append(writer, record)
        for change, code in ((wrong_append, "log_identity"), (lost_append, "log_sequence")):
            campaign = self.campaign()
            with self.subTest(code), patch.object(runner.Writer, "append", change):
                self.stops(campaign.run("P4"), code)
            close = json.loads((campaign.segment(1) / "segment_close.json").read_bytes())
            self.assertEqual((close["status"], close["stop_code"]), ("stopped", code))

    def test_invalid_row_is_never_written(self):
        """More IDs than the generation limit: STOP with every earlier row intact."""
        campaign = self.campaign()
        LAB.world.answer = lambda ids: ([20] * 257 if LAB.world.generations == 5
                                        else invented_answer(ids))
        self.stops(campaign.run("P4"), "log_format")
        self.assertEqual((LAB.world.generations, len(campaign.records())), (5, 4))
        LAB.world.reset()
        self.passes(campaign.resume("P4"))
        self.assertEqual(LAB.world.generations, 44)

    def test_closure_interrupted_before_the_manifest(self):
        """A system incident during P6 is declared with one more P5 launch."""
        campaign = self.finished()

        def interrupt(path, data, code):
            raise Interrupted
        with patch.object(LAB.runner, "write_new", interrupt), \
                self.assertRaises(Interrupted):
            campaign.run("P6")
        self.assertTrue((campaign.root / "closure").is_dir())
        self.passes(campaign.run("P5", "--resume", "system", "--resume-reason", "blackout",
                                 "--storage-inspection", "clean"))
        self.passes(campaign.run("P6"))

    def test_low_level_write_failures(self):
        runner = LAB.runner
        target = self.folder / "file"

        class Short:
            def __init__(self, handle):
                self.handle = handle

            def __enter__(self):
                return self

            def __exit__(self, *error):
                self.handle.close()

            def write(self, data):
                return self.handle.write(data[:-1])

            def __getattr__(self, name):
                return getattr(self.handle, name)

        def broken(*args):
            raise OSError(SECRET)
        import builtins
        faults = {
            "existing": lambda: target.write_bytes(b"old") and contextlib.nullcontext(),
            "fsync": lambda: patch.object(runner.os, "fsync", broken),
            "short write": lambda: patch.object(
                runner, "open", lambda *a, **k: Short(builtins.open(*a, **k)), create=True),
            "read-back": lambda: patch.object(Path, "read_bytes", lambda self: b"other"),
            "unreadable": lambda: patch.object(Path, "read_bytes", broken)}
        for name, fault in faults.items():
            with self.subTest(name):
                target.unlink(missing_ok=True)
                with fault(), self.assertRaises(runner.WriteStop):
                    runner.write_new(target, b"data", "segment_closure")
        self.assertTrue(target.exists())

        for name, handle, fault in (
                ("short", types.SimpleNamespace(write=lambda d: len(d) - 1, fileno=lambda: 0),
                 lambda *a: None),
                ("error", types.SimpleNamespace(write=broken, fileno=lambda: 0),
                 lambda *a: None),
                ("fsync", types.SimpleNamespace(write=len, fileno=lambda: 0), broken)):
            writer = runner.Writer.__new__(runner.Writer)
            writer.records = handle
            with self.subTest(append=name), patch.object(runner.os, "fsync", fault), \
                    self.assertRaises(runner.WriteStop) as raised:
                writer.append({"a": 1})
            self.assertEqual(raised.exception.code, "row_persistence")

    def test_records_or_log_not_created(self):
        """A segment with metadata only is inert and does not block the campaign."""
        for missing in (("records.jsonl", "errors.log"), ("errors.log",)):
            campaign = self.campaign()
            self.interrupt_at(campaign, "P4", 1)
            folder = campaign.segment(1)
            for name in (*missing, "gate_report.json"):
                (folder / name).unlink()
            shutil.rmtree(campaign.root / LAB.runner.PAYLOADS)
            with self.subTest(missing):
                self.passes(campaign.resume("P4"))
                self.passes(campaign.run("P5"))
                self.passes(campaign.run("P6"))
                aggregates = campaign.manifest()["aggregates"]
                self.assertEqual(aggregates["segments"]["inert"], 1)
                self.assertEqual(aggregates["exposed_segments"], 0)

    def test_empty_segment_directory_is_inert(self):
        campaign = self.campaign()
        campaign.segment(1).mkdir(parents=True)
        self.passes(campaign.resume("P4"))
        self.passes(campaign.run("P5"))
        self.passes(campaign.run("P6"))
        self.assertEqual(campaign.manifest()["aggregates"]["segments"],
                         {"total": 3, "completed": 2, "stopped": 0, "abrupt": 1, "inert": 1})

    def test_exposure_counts(self):
        """Two exposures of one key, separated by a segment with a failed gate."""
        campaign = self.campaign()
        self.interrupt_at(campaign, "P4", 5)
        LAB.world.runtime["seed"] = 1
        self.stops(campaign.resume("P4"), "p1_runtime_identity")
        LAB.world.runtime["seed"] = 20260928
        self.interrupt_at(campaign, "P4", 1, campaign.resume)
        self.interrupt_at(campaign, "P4", 3, campaign.resume)
        self.passes(campaign.resume("P4"))
        self.passes(campaign.run("P5"))
        self.passes(campaign.run("P6"))
        aggregates = campaign.manifest()["aggregates"]
        self.assertEqual((aggregates["exposed_segments"],
                          aggregates["possibly_recomputed_keys"]), (3, 2))
        self.assertEqual(aggregates["segments"],
                         {"total": 6, "completed": 2, "stopped": 1, "abrupt": 3, "inert": 1})

    def test_final_row_saved_without_close(self):
        for phase, number in (("P4", 1), ("P5", 2)):
            with self.subTest(phase):
                campaign = self.campaign()
                self.passes(campaign.run("P4"))
                if phase == "P5":
                    self.passes(campaign.run("P5"))
                campaign.drop_close(number)
                if phase == "P4":
                    before = campaign.snapshot()
                    self.stops(campaign.resume("P5"), "phase_barrier")
                    self.assertEqual(campaign.snapshot(), before)
                else:
                    self.stops(campaign.run("P6"), "phase_barrier")
                LAB.world.generations = 0
                self.passes(campaign.resume(phase))
                self.assertEqual(LAB.world.generations, 0)
                if phase == "P4":
                    self.passes(campaign.run("P5"))
                self.passes(campaign.run("P6"))
                self.assertEqual(campaign.manifest()["aggregates"]["exposed_segments"], 0)

    def test_incident_after_completed_p5(self):
        campaign = self.finished()
        self.stops(campaign.run("P6", "--pc5", LAB.runner.PC5), "resume_reason_required")
        LAB.world.generations = 0
        self.passes(campaign.run("P5", "--resume", "system", "--resume-reason", "blackout",
                                 "--storage-inspection", "clean"))
        self.assertEqual(LAB.world.generations, 0)
        self.passes(campaign.run("P6"))
        self.assertEqual(campaign.manifest()["aggregates"]["interruption_kinds"],
                         {"process": 0, "system": 1, "unknown": 0})

    def test_phase_barrier(self):
        campaign = self.campaign()
        self.stops(campaign.run("P5"), "phase_barrier")
        self.assertEqual(campaign.segments(), [])
        self.interrupt_at(campaign, "P4", 5)
        self.stops(campaign.resume("P5"), "phase_barrier")
        self.stops(campaign.run("P6"), "phase_barrier")
        self.passes(campaign.resume("P4"))
        self.stops(campaign.run("P6"), "phase_barrier")
        self.passes(campaign.run("P5"))
        self.stops(campaign.resume("P4"), "phase_barrier")
        self.assertEqual(len(campaign.segments()), 3)

    def test_p5_continues_after_a_gate_stop(self):
        campaign = self.campaign()
        self.passes(campaign.run("P4"))
        LAB.world.runtime["seed"] = 1
        self.stops(campaign.run("P5"), "p1_runtime_identity")
        LAB.world.runtime["seed"] = 20260928
        self.stops(campaign.run("P5"), "resume_reason_required")
        self.passes(campaign.resume("P5"))
        self.passes(campaign.run("P6"))

    def test_one_process_at_a_time(self):
        campaign = self.campaign()
        self.interrupt_at(campaign, "P4", 5)
        before = campaign.snapshot()
        with open(campaign.root / LAB.runner.P0_REPORT, "rb", buffering=0) as handle:
            handle.seek(2 ** 30)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            for answer in (campaign.resume("P4"), campaign.run("P6")):
                self.stops(answer, "segment_collision")
            handle.seek(2 ** 30)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        self.assertEqual(campaign.snapshot(), before)
        self.passes(campaign.resume("P4"))


class Declarations(Case):
    """Item 9."""

    def test_missing_or_contradictory(self):
        campaign = self.campaign()
        text = ("--resume-reason", "invented")
        for options, code in (
                (("--resume", "process"), "resume_reason_required"),
                (text, "resume_reason_required"),
                (("--resume", "other", *text), "resume_reason_required"),
                (("--resume", "process", "--resume-reason", "  "), "resume_reason_required"),
                (("--uninterrupted", "--resume", "process", *text), "resume_reason_required"),
                (("--uninterrupted", *text), "resume_reason_required"),
                (("--uninterrupted", "--storage-inspection", "clean"),
                 "resume_reason_required"),
                (("--resume", "process", *text, "--storage-inspection", "clean"),
                 "resume_reason_required"),
                (("--resume", "system", *text), "resume_reason_required"),
                (("--resume", "unknown", *text), "resume_reason_required"),
                (("--uninterrupted", "--uninterrupted"), "resume_reason_required"),
                (("--resume", "process", "--resume", "process", *text),
                 "resume_reason_required"),
                (("--resume", "process", *text, *text), "resume_reason_required"),
                (("--resume", "system", *text, "--storage-inspection", "clean",
                  "--storage-inspection", "clean"), "resume_reason_required"),
                (("--resume", "system", *text, "--storage-inspection", "problem",
                  "--storage-inspection", "clean"), "segment_history"),
                (("--resume", "system", *text, "--storage-inspection", "maybe"),
                 "resume_reason_required"),
                (("--resume", "system", *text, "--storage-inspection", "problem"),
                 "segment_history")):
            with self.subTest(options):
                self.stops(campaign.run("P4", *options), code)
                self.assertEqual(campaign.segments(), [])
        self.stops(campaign.run("P4", "--storage-inspection", "clean"),
                   "resume_reason_required")

    def test_uninterrupted_needs_a_closed_history(self):
        campaign = self.campaign()
        self.interrupt_at(campaign, "P4", 5)
        self.stops(campaign.run("P4"), "resume_reason_required")
        self.assertEqual(len(campaign.segments()), 1)
        self.passes(campaign.resume("P4"))
        self.stops(campaign.run("P4"), "resume_reason_required")

    def test_declaration_cannot_become_less_serious(self):
        campaign = self.campaign()
        self.interrupt_at(campaign, "P4", 5)
        system = ("--resume", "system", "--resume-reason", "blackout",
                  "--storage-inspection", "clean")
        LAB.world.runtime["seed"] = 1
        self.stops(campaign.run("P4", *system), "p1_runtime_identity")
        LAB.world.runtime["seed"] = 20260928
        self.stops(campaign.resume("P4"), "resume_reason_required")
        self.interrupt_at(campaign, "P4", 1, lambda name: campaign.run(name, *system))
        self.passes(campaign.resume("P4"))
        metadata = json.loads((campaign.segment(3) / "segment_metadata.json").read_bytes())
        self.assertEqual((metadata["interruption_kind"], metadata["resume_reason"]),
                         ("system", "storage inspection: clean; blackout"))


class SavedRecords(Case):
    """Items 4, 5, 6 and 13."""

    def interrupted(self, phase):
        name = "_interrupted_" + phase
        if name not in SavedRecords.saved:
            source = Campaign(LAB.folder / name, invented_rows(ROWS, {0: 600}))
            if phase == "P5":
                self.passes(source.run("P4"))
            self.interrupt_at(source, phase, 6 if phase == "P4" else 2)
            SavedRecords.saved[name] = source
        return self.campaign(source=SavedRecords.saved[name])

    saved = {}

    def changed(self, phase, change):
        """Change the parsed records of the interrupted segment and resume."""
        campaign = self.interrupted(phase)
        number = 1 if phase == "P4" else 2

        def edit(raw):
            records = [json.loads(item) for item in raw.split(b"\n")[:-1]]
            return b"".join(map(line, change(records) or records))
        campaign.edit(number, "records.jsonl", edit)
        return campaign.resume(phase)

    def test_unchanged_records_are_accepted(self):
        for phase in ("P4", "P5"):
            self.passes(self.changed(phase, lambda records: records))

    def test_every_saved_value_is_checked(self):
        def variants(value):
            if type(value) is bool:
                return [not value, int(value)]
            if type(value) is int:
                return [value + 1, float(value), bool(value)]
            if type(value) is float:
                return [value + 0.25, None]
            if type(value) is str:
                return [value + "x", None]
            if type(value) is list:
                return [value + value[-1:], value[:-1], None]
            if type(value) is dict:
                return [{**value, "extra": 1}, None]
            return [0, "x", False]
        codes = r"(log_format|log_identity|log_sequence)"
        for phase in ("P4", "P5"):
            source = self.interrupted(phase).records()
            for index in ((-1, 0) if phase == "P4" else (-1, -2)):
                record = source[index]
                fields = [(name,) for name in record]
                fields += [("key", name) for name in record["key"]]
                fields += [("payload", name) for name in record["payload"]]
                fields += [("payload", "parse", name)
                           for name in record["payload"].get("parse", ())]
                for field in fields:
                    target = record
                    for name in field:
                        target = target[name]
                    for value in variants(target):
                        def change(records):
                            place = records[index]
                            for name in field[:-1]:
                                place = place[name]
                            place[field[-1]] = value
                        with self.subTest(phase=phase, record=index, field=field,
                                          value=str(value)[:20]):
                            self.stops(self.changed(phase, change), codes)

    def test_order_and_set_of_rows(self):
        cases = {
            "duplicate": lambda records: records[:2] + records[1:],
            "missing": lambda records: records[:1] + records[2:],
            "first missing": lambda records: records[1:],
            "swapped": lambda records: [records[1], records[0], *records[2:]]}
        for name, change in cases.items():
            with self.subTest(name):
                self.stops(self.changed("P4", change), "log_sequence")

    def test_extra_row_after_the_last(self):
        campaign = self.finished()
        for phase, number in (("P4", 1), ("P5", 2)):
            copied = self.campaign(source=campaign)
            if phase == "P4":
                shutil.rmtree(copied.segment(2))
                shutil.rmtree(copied.root / LAB.runner.PAYLOADS / "segment_0002")
            copied.drop_close(number)
            copied.edit(number, "records.jsonl",
                        lambda raw: raw + raw.split(b"\n")[-2] + b"\n")
            with self.subTest(phase):
                self.stops(copied.resume(phase), "log_sequence")

    def test_malformed_lines(self):
        cases = {
            "not json": lambda raw: b"{]\n" + raw,
            "blank": lambda raw: b"\n" + raw,
            "spaces": lambda raw: raw.replace(b'":', b'": ', 1),
            "carriage return": lambda raw: raw.replace(b"\n", b"\r\n", 1),
            "bom": lambda raw: b"\xef\xbb\xbf" + raw,
            "duplicate key": lambda raw: raw.replace(b'{"key"', b'{"kind":"x","key"', 1),
            "non-finite": lambda raw: raw.replace(b'"wire_version":2', b'"wire_version":NaN', 1),
            "array": lambda raw: b"[]\n" + raw}
        for name, change in cases.items():
            campaign = self.interrupted("P4")
            campaign.edit(1, "records.jsonl", change)
            with self.subTest(name):
                self.stops(campaign.resume("P4"), "log_format")

    def test_tail_in_a_closed_segment(self):
        campaign = self.finished()
        shutil.rmtree(campaign.segment(2))
        shutil.rmtree(campaign.root / LAB.runner.PAYLOADS / "segment_0002")
        campaign.edit(1, "records.jsonl", lambda raw: raw + b"{")
        raw = (campaign.segment(1) / "records.jsonl").read_bytes()

        def close(old):
            value = json.loads(old)
            for item in value["files"]:
                if item["path"] == "records.jsonl":
                    item.update(bytes=len(raw), sha256=sha(raw))
            return dump(value)
        campaign.edit(1, "segment_close.json", close)
        self.stops(campaign.run("P5"), "log_format")

    def test_missing_record_gives_no_manifest(self):
        """A consistent history that lacks one row cannot be closed."""
        campaign = self.finished()
        for number, name in ((2, "P5"), (1, "P4")):
            copied = self.campaign(source=campaign)
            path = copied.segment(number) / "records.jsonl"
            path.write_bytes(b"\n".join(path.read_bytes().split(b"\n")[:-2]) + b"\n")
            self.repair(copied)
            with self.subTest(name):
                self.stops(copied.run("P6"),
                           "log_sequence" if name == "P5" else "phase_barrier")
                self.assertFalse((copied.root / LAB.runner.MANIFEST).exists())

    def repair(self, campaign):
        """Rewrite every close and predecessor list to match the files."""
        previous = []
        for folder in campaign.segments():
            path = folder / "segment_metadata.json"
            path.write_bytes(dump({**json.loads(path.read_bytes()),
                                   "earlier_segments": previous}))
            files = [{"path": item.name, "bytes": item.stat().st_size,
                      "sha256": sha(item.read_bytes())} for item in sorted(folder.iterdir())]
            path = folder / "segment_close.json"
            path.write_bytes(dump({**json.loads(path.read_bytes()), "files": [
                item for item in files if item["path"] != path.name]}))
            files = [{"path": item.name, "bytes": item.stat().st_size,
                      "sha256": sha(item.read_bytes())} for item in sorted(folder.iterdir())]
            previous = [*previous, {"segment": folder.name, "files": files}]

    def test_records_need_their_post_load_report(self):
        campaign = self.interrupted("P4")
        path = (campaign.root / LAB.runner.PAYLOADS / "segment_0001"
                / f"model_{LAB.runner.MODELS[0]}.json")
        raw = path.read_bytes()
        path.write_bytes(raw.replace(b'"segment": 1', b'"segment": 2'))
        self.stops(campaign.resume("P4"), "model_configuration")
        copied = self.interrupted("P4")
        (copied.root / path.relative_to(campaign.root)).unlink()
        self.stops(copied.resume("P4"), "model_configuration")

    def test_changed_gate_payload(self):
        for name in ("P1", "P2", "P3"):
            campaign = self.interrupted("P4")
            path = campaign.root / LAB.runner.PAYLOADS / "segment_0001" / f"{name}.json"
            path.write_bytes(path.read_bytes().replace(b"1", b"2", 1))
            with self.subTest(name):
                self.stops(campaign.resume("P4"), "gate_payload_identity")

    def test_consistent_payload_with_other_values(self):
        """A payload and its gate report agree, but describe another campaign."""
        campaign = self.interrupted("P4")
        path = campaign.root / LAB.runner.PAYLOADS / "segment_0001" / "P1.json"
        payload = json.loads(path.read_bytes())
        payload["details"]["p0_report_sha256"] = "b" * 64
        path.write_bytes(dump(payload))

        def report(raw):
            value = json.loads(raw)
            value["checks"][0]["report_sha256"] = sha(path.read_bytes())
            return dump(value)
        campaign.edit(1, "gate_report.json", report)
        self.stops(campaign.resume("P4"), "gate_payload_identity")

    def test_untyped_details_of_a_failed_gate(self):
        """They are never written, and never accepted, even with the same STOP code."""
        def failed(ctx):
            raise LAB.runner.Stop("gate_payload_identity", details={"extra": 1})
        campaign = self.campaign()
        with patch.dict(LAB.runner.GATE_FUNCTIONS, {"P1": failed}):
            self.stops(campaign.run("P4"), "gate_payload_identity")
        path = campaign.root / LAB.runner.PAYLOADS / "segment_0001" / "P1.json"
        payload = json.loads(path.read_bytes())
        self.assertEqual((payload["reason"], payload["details"]),
                         ("gate_payload_identity", None))
        for details, accepted in (({"extra": 1}, False), (None, True)):
            path.write_bytes(dump({**payload, "details": details}))

            def report(raw):
                value = json.loads(raw)
                value["checks"][0]["report_sha256"] = sha(path.read_bytes())
                return dump(value)
            campaign.edit(1, "gate_report.json", report)
            self.repair(campaign)
            if accepted:
                self.passes(campaign.resume("P4"))
            else:
                self.stops(campaign.resume("P4"), "gate_payload_identity")
                shutil.rmtree(campaign.segments()[-1])
                shutil.rmtree(path.parent.with_name("segment_0002"))


class History(Case):
    """Item 7."""

    def two_segments(self):
        if History.source is None:
            campaign = Campaign(LAB.folder / "history", invented_rows(ROWS))
            self.interrupt_at(campaign, "P4", 5)
            self.interrupt_at(campaign, "P4", 4, campaign.resume)
            History.source = campaign
        return self.campaign(source=History.source)

    source = None

    def expect(self, change, code="segment_history", launch=None):
        campaign = self.two_segments()
        change(campaign)
        before = campaign.snapshot()
        self.stops((launch or campaign.resume)("P4"), code)
        self.assertEqual(campaign.snapshot(), before)

    def metadata(self, number, **values):
        def change(campaign):
            campaign.edit(number, "segment_metadata.json",
                          lambda raw: dump({**json.loads(raw), **values}))
        return change

    def test_changed_or_missing_member(self):
        def delete(name):
            return lambda c: (c.segment(1) / name).unlink()
        cases = {
            "record changed": lambda c: c.edit(1, "records.jsonl",
                                               lambda raw: raw.replace(b"neutral", b"neutraL")),
            "record lost": lambda c: c.edit(1, "records.jsonl",
                                            lambda raw: b"\n".join(raw.split(b"\n")[:-2]) + b"\n"),
            "log changed": lambda c: c.edit(1, "errors.log", lambda raw: raw + b"x"),
            "log missing": delete("errors.log"), "records missing": delete("records.jsonl"),
            "gates missing": delete("gate_report.json"),
            "metadata missing": delete("segment_metadata.json"),
            "unknown file": lambda c: (c.segment(1) / "x.txt").write_bytes(b""),
            "unknown folder": lambda c: (c.segment(1) / "x").mkdir(),
            "close added": lambda c: (c.segment(1) / "segment_close.json").write_bytes(b""),
            "truncated metadata": lambda c: c.edit(2, "segment_metadata.json",
                                                   lambda raw: raw[:-9])}
        for name, change in cases.items():
            with self.subTest(name):
                self.expect(change)

    def test_omitted_predecessor(self):
        campaign = self.two_segments()
        raw = json.loads((campaign.segment(2) / "segment_metadata.json").read_bytes())
        for name, listing in (("omitted", []), ("twice", raw["earlier_segments"] * 2)):
            with self.subTest(name):
                self.expect(self.metadata(2, earlier_segments=listing))

    def test_metadata_values(self):
        for values in ({"runner_sha256": "a" * 64}, {"environment_sha256": "a" * 64},
                       {"amendment_sha256": None}, {"segment": 1}, {"segment": 2.0},
                       {"phase": "P6"}, {"wire_version": 1}, {"extra": 1},
                       {"process_id": 7}, {"started_at": "2026-12-26"},
                       {"interruption_kind": None, "resume_reason": None},
                       {"interruption_kind": "system"}, {"resume_reason": ""}):
            with self.subTest(values):
                self.expect(self.metadata(2, **values))

    def test_conflicting_close(self):
        def write(**values):
            def change(campaign):
                folder = campaign.segment(2)
                files = [{"path": item.name, "bytes": item.stat().st_size,
                          "sha256": sha(item.read_bytes())}
                         for item in sorted(folder.iterdir())]
                (folder / "segment_close.json").write_bytes(dump({
                    "wire_version": 2, "segment": 2, "status": "stopped",
                    "stop_code": "model_configuration", "files": files, **values}))
            return change
        campaign = self.two_segments()
        write()(campaign)
        self.passes(campaign.resume("P4"))
        for values in ({"files": []}, {"segment": 1}, {"status": "completed"},
                       {"stop_code": "invented"}, {"stop_code": None}, {"extra": 1}):
            with self.subTest(values):
                self.expect(write(**values))

    def test_completed_close_without_all_rows(self):
        campaign = self.two_segments()
        folder = campaign.segment(2)
        files = [{"path": item.name, "bytes": item.stat().st_size,
                  "sha256": sha(item.read_bytes())} for item in sorted(folder.iterdir())]
        (folder / "segment_close.json").write_bytes(dump({
            "wire_version": 2, "segment": 2, "status": "completed", "stop_code": None,
            "files": files}))
        self.stops(campaign.resume("P4"), "log_sequence")

    def test_complete_documents_with_duplicate_keys(self):
        """They are wrong documents, not interrupted writes."""
        def duplicate(raw):
            return raw.replace(b"{\n", b'{\n  "segment": 9,\n', 1)

        def close(campaign):
            (campaign.segment(2) / "segment_close.json").write_bytes(
                b'{"status": "stopped", "status": "completed"}\n')
        for name, change in (
                ("metadata", lambda c: c.edit(2, "segment_metadata.json", duplicate)),
                ("gates", lambda c: c.edit(2, "gate_report.json", duplicate)),
                ("close", close),
                ("huge integer", lambda c: (c.segment(2) / "segment_close.json").write_bytes(
                    b'{"segment": ' + b"9" * 5000 + b"}\n"))):
            with self.subTest(name):
                self.expect(change)

    def test_numbering_and_layout(self):
        def partial_manifest(campaign):
            (campaign.root / "closure").mkdir()
            (campaign.root / LAB.runner.MANIFEST).write_bytes(b"{")
        cases = {
            "gap": (lambda c: c.segment(1).rename(c.segment(4)), "segment_numbering"),
            "unknown name": (lambda c: (c.root / "segments" / "x").mkdir(),
                             "segment_numbering"),
            "file in segments": (lambda c: (c.root / "segments" / "segment_0003")
                                 .write_bytes(b""), "segment_numbering"),
            "top level": (lambda c: (c.root / "notes.txt").write_bytes(b""), "path_contract"),
            "input folder": (lambda c: (c.root / "inputs" / "x").write_bytes(b""),
                             "path_contract"),
            "payload folder": (lambda c: (c.root / LAB.runner.PAYLOADS / "segment_0009")
                               .mkdir(), "segment_history"),
            "payload name": (lambda c: (c.root / LAB.runner.PAYLOADS / "segment_0001"
                                        / "E3.json").write_bytes(b"{}"), "segment_history"),
            "partial manifest": (partial_manifest, "phase_barrier")}
        for name, (change, code) in cases.items():
            with self.subTest(name):
                self.expect(change, code)

    def test_lost_segment_after_a_declared_incident(self):
        """Loss of the last segment is visible only through the records that remain."""
        def system(name):
            return self.current.run(name, "--resume", "system", "--resume-reason", "blackout",
                                    "--storage-inspection", "clean")
        campaign = self.current = self.two_segments()
        shutil.rmtree(campaign.segment(2))
        self.stops(system("P4"), "segment_history")
        campaign = self.current = self.two_segments()
        campaign.edit(1, "records.jsonl", lambda raw: b"\0" * len(raw))
        self.stops(system("P4"), "segment_history")

    def test_links_are_rejected(self):
        for relative in ("segments/segment_0002", "segments", "materialization", "inputs"):
            campaign = self.two_segments()
            link = campaign.root / relative
            target = self.folder / "elsewhere" / link.name
            target.parent.mkdir(exist_ok=True)
            shutil.move(link, target)
            subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                           check=True, capture_output=True)
            try:
                with self.subTest(relative):
                    self.stops(campaign.resume("P4"), "path_contract")
            finally:
                os.rmdir(link)
        campaign = self.two_segments()
        log = campaign.segment(2) / "errors.log"
        log.unlink()
        os.link(campaign.segment(1) / "errors.log", log)
        self.stops(campaign.resume("P4"), "path_contract")


class Gates(Case):
    """Items 15 and 16, and the applicable R1 tests."""

    def fails(self, code, phase="P4", campaign=None):
        campaign = campaign or self.campaign()
        self.stops(campaign.run(phase), code)
        folder = campaign.segments()[-1]
        close = json.loads((folder / "segment_close.json").read_bytes())
        self.assertEqual((close["status"], close["stop_code"]), ("stopped", code))
        report = json.loads((folder / "gate_report.json").read_bytes())
        self.assertEqual((report["status"], report["checks"][-1]["reason"]),
                         ("stopped", code))
        self.assertEqual((folder / "records.jsonl").read_bytes(), b"")
        return campaign, report

    def test_environment_stops_before_any_creation(self):
        for name in LAB.world.environment:
            LAB.world.reset()
            LAB.world.environment[name] = "other"
            campaign = self.campaign()
            with self.subTest(name):
                self.stops(campaign.run("P4"), "environment_identity")
                self.assertEqual(campaign.segments(), [])
        LAB.world.reset()
        LAB.world.environment["pointer_bits"] = 64.0
        self.stops(self.campaign().run("P4"), "environment_identity")

    def test_roots(self):
        campaign = self.campaign()
        inside = LAB.root / "inside"
        shutil.copytree(campaign.root, inside)
        self.addCleanup(shutil.rmtree, inside)
        for root in (inside, LAB.root, LAB.folder, "relative", campaign.root / "missing"):
            campaign.root = root
            with self.subTest(root):
                self.stops(campaign.run("P4"), "path_contract")
        self.assertFalse((inside / "segments").exists())

    def test_pc5_path(self):
        campaign = self.campaign()
        answer = LAB.launch("P4", "--project-root", LAB.root, "--campaign-root",
                            campaign.root, "--pc5", "protocol/other.json",
                            "--p0-report-sha256", campaign.confirmation(), "--uninterrupted")
        self.stops(answer, "path_contract")

    def test_every_runtime_field(self):
        for name, value in list(LAB.world.runtime.items()):
            wrongs = [int(value)] if type(value) is bool else \
                [value + 1, float(value)] if type(value) is int else [str(value) + "x"]
            for wrong in wrongs:
                LAB.world.reset()
                LAB.world.runtime[name] = wrong
                with self.subTest(field=name, value=wrong):
                    self.fails("p1_runtime_identity")
        LAB.world.reset()
        version = type("TorchVersion", (str,), {"__module__": "torch.torch_version"})
        LAB.world.runtime["pytorch"] = version(torch.__version__)
        self.fails("p1_runtime_identity")
        LAB.world.reset()
        del LAB.world.runtime["gpu"]
        self.fails("p1_runtime_identity")

    def test_p0_report(self):
        changes = [(name, None) for name in LAB.contract["exact_top_level_keys"]]
        changes += [("dataset_lines", 1143.0), ("gold_values_used", 0), ("extra", 1),
                    ("repository_commit", "a" * 39), ("tool_sha256", "a" * 64)]
        for name, value in changes:
            campaign = self.campaign()
            campaign.report = {**campaign.report, name: value}
            campaign.write_report()
            with self.subTest(field=name, value=value):
                self.fails("p1_p0_report_contract", campaign=campaign)
        campaign = self.campaign()
        with patch.object(campaign, "confirmation", lambda: "0" * 64):
            for command in ("P4", "P5", "P6"):
                self.stops(campaign.run(command), "p1_p0_report_contract")
        self.assertEqual(campaign.segments(), [])
        (campaign.root / LAB.runner.P0_REPORT).unlink()
        self.stops(campaign.run("P4"), "p1_p0_report_contract")

    def test_input_identity_and_contract(self):
        campaign = self.campaign()
        path = campaign.root / LAB.runner.INPUT
        path.write_bytes(path.read_bytes().replace(b"premise 0", b"premise 9"))
        self.fails("p2_input_identity", campaign=campaign)
        campaign = self.campaign()
        (campaign.root / LAB.runner.INPUT).unlink()
        self.fails("p2_input_identity", campaign=campaign)
        rows = invented_rows(ROWS)
        cases = {
            "gold field": [{**row, "label": "x"} for row in rows],
            "field order": [dict(reversed(row.items())) for row in rows],
            "duplicate row": [rows[0], rows[0], rows[2]],
            "boolean row_id": [{**rows[0], "row_id": True}, *rows[1:]],
            "row_id out of range": [*rows[:2], {**rows[2], "row_id": 1143}],
            "number as text": [{**rows[0], "premise": 5}, *rows[1:]]}
        for name, changed in cases.items():
            with self.subTest(name):
                self.fails("p2_input_contract", campaign=self.campaign(changed))
        campaign = self.campaign()
        campaign.report["empty_string_counts"]["source"] = 0
        campaign.write_report()
        self.fails("p2_input_contract", campaign=campaign)

    def test_input_is_read_only_after_p1(self):
        campaign = self.campaign()
        (campaign.root / LAB.runner.INPUT).unlink()
        LAB.world.runtime["seed"] = 1
        self.fails("p1_runtime_identity", campaign=campaign)

    def test_development_rows_are_read_only_after_p1(self):
        """P1 fails on an altered identity before any development row is read."""
        ctx_rows = []
        real = LAB.runner.development_sample

        def recorded(ctx):
            ctx_rows.append(ctx.passed.get("P2") is not None)
            return real(ctx)
        with patch.object(LAB.runner, "development_sample", recorded):
            with patch.object(LAB.runner.Project, "blobs", lambda self, paths: {
                    path: (LAB.root / path).read_bytes() + (
                        b"x" if len(paths) > 1 and path == LAB.runner.AMENDMENT else b"")
                    for path in paths}):
                self.fails("p1_artifact_identity")
            self.assertEqual(ctx_rows, [])
            self.passes(self.campaign().run("P4"))
        self.assertTrue(ctx_rows and all(ctx_rows))

    def test_first_rendering_difference_keeps_the_prefix(self):
        model = LAB.runner.MODELS[1]
        LAB.world.render = lambda model_id, text: (
            text + "x" if model_id == model and "H-direct|premise 3|" in text else text)
        campaign, _ = self.fails("p3_rendered_hash")
        payload = json.loads((campaign.root / LAB.runner.PAYLOADS / "segment_0001"
                              / "P3.json").read_bytes())
        done = 80 + 20 + 4
        self.assertEqual((payload["details"]["comparisons_completed"],
                          payload["details"]["matched"],
                          len(payload["details"]["comparisons"])), (done, done - 1, done))
        self.assertFalse(payload["details"]["comparisons"][-1]["equal"])
        LAB.world.reset()
        self.passes(campaign.resume("P4"))

    def test_encoding_difference(self):
        campaign = self.campaign()
        self.passes(campaign.run("P4"))
        original = DebertaV2Tokenizer.__call__

        def changed(self, premise, hypothesis, **options):
            encoded = original(self, premise, hypothesis, **options)
            encoded["input_ids"][0] = 9
            return encoded
        with patch.object(DebertaV2Tokenizer, "__call__", changed):
            self.fails("e3_encoded_hash", "P5", campaign)

    def test_locks_model_configuration(self):
        """R1 section 4: exact types and values of the post-load object."""
        def edit(path, value):
            def change(backend):
                place(backend, path, value)
                return backend
            return change

        def integer_key(backend):
            backend["parameter_devices"] = {0: "cuda:0"}
            return backend

        class Text(str):
            pass

        class Homonym(str, enum.Enum):
            BITS_AND_BYTES = "bitsandbytes"
        Homonym.__module__ = QuantizationMethod.__module__
        Homonym.__name__ = Homonym.__qualname__ = "QuantizationMethod"
        cases = {
            "value": edit("/effective_generation_config/max_new_tokens", 257),
            "integer as float": edit("/effective_generation_config/max_new_tokens", 256.0),
            "boolean as integer": edit("/effective_generation_config/do_sample", 0),
            "tuple": edit("/effective_generation_config/eos_token_id", (1, 2)),
            "integer key": integer_key,
            "text subclass elsewhere": edit("/effective_attention_implementation",
                                            Text("sdpa")),
            "quant_method subclass": edit("/bitsandbytes_config/quant_method",
                                          Text("bitsandbytes")),
            "quant_method homonym": edit("/bitsandbytes_config/quant_method",
                                         Homonym.BITS_AND_BYTES),
            "extra key": edit("/extra", 1),
            "not finite": edit("/bitsandbytes_config/llm_int8_threshold", float("nan"))}
        for name, change in cases.items():
            LAB.world.reset()
            LAB.world.metadata = change
            campaign = self.campaign()
            with self.subTest(name):
                self.stops(campaign.run("P4"), "model_configuration")
                self.assertEqual(LAB.world.generations, 0)
                self.assertEqual(campaign.records(), [])

    def test_plain_text_is_accepted_without_conversion(self):
        """Exact strings need no correction."""
        def change(backend):
            backend["bitsandbytes_config"]["quant_method"] = "bitsandbytes"
            return backend
        LAB.world.metadata = change
        LAB.world.runtime["pytorch"] = str(torch.__version__)
        self.passes(self.campaign().run("P4"))

    def test_baseline_configuration_and_values(self):
        source = self.campaign()
        self.passes(source.run("P4"))

        def set_nan(world):
            world.logits = lambda row_id: [float("nan"), 0.0, 0.0]

        def set_configuration(world):
            world.baseline_metadata = lambda value: {**value, "invented": 1}
        for name, change, code in (("nan", set_nan, "nli_nonfinite"),
                                   ("configuration", set_configuration,
                                    "model_configuration")):
            LAB.world.reset()
            change(LAB.world)
            campaign = self.campaign(source=source)
            with self.subTest(name):
                self.stops(campaign.run("P5"), code)
                LAB.world.reset()
                self.passes(campaign.resume("P5"))
                self.passes(campaign.run("P6"))

    def test_prompt_checks_precede_loading(self):
        for name, change in (
                ("context", lambda world: setattr(world, "context_limit", 290)),
                ("bos", lambda world: setattr(world, "bos_ok", lambda model, ids: not (
                    model == LAB.runner.MODELS[0]
                    and "premise 2".encode() in bytes(i - 10 for i in ids[1:] if i < 200))))):
            LAB.world.reset()
            change(LAB.world)
            campaign = self.campaign([{**row, "premise": row["premise"] + " " * 40}
                                      for row in invented_rows(ROWS)])
            if name == "bos":
                LAB.dev_rows, saved = [
                    {**row, "premise": row["premise"].replace("premise", "text")}
                    for row in LAB.dev_rows], LAB.dev_rows
                self.addCleanup(setattr, LAB, "dev_rows", saved)
            with self.subTest(name):
                self.stops(campaign.run("P4"), "model_configuration")
                self.assertNotIn(("load", LAB.runner.MODELS[0]), LAB.world.events)

    def test_loading_failure(self):
        LAB.world.load_error = OSError(SECRET)
        console = self.stops(self.campaign().run("P4"), "model_configuration")
        self.assertNotIn(SECRET, console)

    def test_local_tokenizer_file_changed(self):
        path = next(LAB.hub.rglob("tokenizer.json"))
        raw = path.read_bytes()
        path.write_bytes(raw + b"x")
        try:
            self.fails("p1_artifact_identity")
        finally:
            path.write_bytes(raw)

    def test_changed_weights(self):
        """The weights of a model are compared before it is loaded."""
        model = LAB.runner.MODELS[1]
        path = next((LAB.hub / f"models--invented--{model}").rglob("model.safetensors"))
        raw = path.read_bytes()
        campaign = self.campaign()
        for change in (lambda: path.write_bytes(raw[:-1] + b"x"),
                       lambda: path.rename(path.with_name("other.safetensors"))):
            change()
            try:
                self.stops(campaign.resume("P4"), "model_configuration")
            finally:
                path.with_name("other.safetensors").unlink(missing_ok=True)
                path.write_bytes(raw)
            self.assertNotIn(("load", model), LAB.world.events)
        self.assertEqual(len(campaign.records()), 12)
        self.passes(campaign.resume("P4"))

    def test_local_folder_with_the_name_of_a_model(self):
        previous = os.getcwd()
        (self.folder / "invented" / LAB.runner.MODELS[2]).mkdir(parents=True)
        os.chdir(self.folder)
        try:
            self.fails("p1_artifact_identity")
        finally:
            os.chdir(previous)

    def test_existing_manifest_is_never_replaced(self):
        campaign = self.finished()
        self.passes(campaign.run("P6"))
        before = campaign.snapshot()
        self.stops(campaign.run("P6"), "segment_closure")
        self.assertEqual(campaign.snapshot(), before)
        self.stops(campaign.resume("P5"), "phase_barrier")

    def test_failed_manifest_write(self):
        campaign = self.finished()

        def failing(path, data, code):
            raise LAB.runner.WriteStop(code)
        with patch.object(LAB.runner, "write_new", failing):
            self.stops(campaign.run("P6"), "segment_closure")
        self.passes(campaign.run("P6"))


class Repository(Case):
    """Identity of the committed files."""
    reuse_git = False

    def altered(self, path, raw, code, commit=False):
        target = LAB.root / path
        original = target.read_bytes()
        head = LAB.git("rev-parse", "HEAD").decode().strip()
        target.write_bytes(raw(original))
        try:
            if commit:
                LAB.git("commit", "-qam", "changed")
            campaign = self.campaign()
            answer = campaign.run("P4")
            self.stops(answer, code)
            return campaign
        finally:
            target.write_bytes(original)
            if commit:
                LAB.git("reset", "-q", "--soft", head)
                LAB.git("add", "-A")

    def test_changed_authorities(self):
        r = LAB.runner
        for path in (r.PC5, r.RUNNER, r.R23, r.BASELINE, r.TABLE, r.ENVIRONMENT,
                     r.PAYLOAD_SCHEMA, r.CHECK_REPORT, r.SYNTHETIC_REPORT):
            for commit in (False, True):
                with self.subTest(path=path, commit=commit):
                    if path == r.PC5 and commit:
                        continue
                    campaign = self.altered(path, lambda raw: raw + b"\n", "pc5_identity",
                                            commit)
                    self.assertEqual(campaign.segments(), [])

    def test_every_other_artifact_is_verified_by_p1(self):
        r = LAB.runner
        direct = {r.PC5, r.RUNNER, r.R23, r.BASELINE, r.TABLE, r.ENVIRONMENT,
                  r.PAYLOAD_SCHEMA, r.CHECK_REPORT, r.SYNTHETIC_REPORT}
        campaign = self.finished()
        payload = json.loads((campaign.root / r.PAYLOADS / "segment_0001"
                              / "P1.json").read_bytes())
        covered = [item["path"] for item in payload["details"]["identities"]]
        self.assertEqual(sorted(covered), sorted(set(LAB.files) - {r.PC5}))
        chosen = [path for path in covered if path not in direct]
        sources = {item["source"]["path"] for name in (r.TABLE, r.HISTORICAL_TABLE)
                   for item in json.loads((LAB.root / name).read_bytes())[
                       "configuration_bindings"]}
        for path in sorted(sources | set(chosen[::6]) | {r.DEVELOPMENT_INPUT, r.AMENDMENT}):
            with self.subTest(path):
                self.altered(path, lambda raw: raw + b"\n", "p1_artifact_identity")

    def test_pc5_structure(self):
        r = LAB.runner

        def edit(change):
            def apply(raw):
                value = json.loads(raw)
                change(value)
                return dump(value)
            return apply

        def remove(name):
            return lambda value: value["artifacts"].remove(next(
                item for item in value["artifacts"] if item["path"] == name))

        def kind(name, new):
            return lambda value: next(item for item in value["artifacts"]
                                      if item["path"] == name).update(kind=new)
        cases = {**{"missing " + name: remove(name) for name in LAB.runner.REQUIRED_KINDS},
                 "missing amendment": remove(r.AMENDMENT),
                 "wrong kind": kind(r.J17, "reference"), "unknown kind": kind(r.J17, "x"),
                 "duplicate": lambda value: value["artifacts"].append(value["artifacts"][0]),
                 "alias": lambda value: value["artifacts"].append({
                     **value["artifacts"][0], "path": value["artifacts"][0]["path"].upper()}),
                 "extra key": lambda value: value.update(x=1),
                 "boolean version": lambda value: value.update(schema_version=True)}
        for name, change in cases.items():
            with self.subTest(name):
                self.altered(r.PC5, edit(change), "pc5_identity", commit=True)

    def test_rehearsal_reports_must_belong_to_this_runner(self):
        r = LAB.runner
        ctx = types.SimpleNamespace(runner_sha256=LAB.files[r.RUNNER])
        good = {r.CHECK_REPORT: json.loads(LAB.check_report), r.SYNTHETIC_REPORT: LAB.synthetic}

        def verify(**changed):
            reports = {**good, **changed}
            ctx.project = types.SimpleNamespace(
                expected=LAB.files.get, read=lambda path, digest: dump(reports[path]))
            r.verify_rehearsal(ctx)
        verify()
        other, older = ({"sha256": {**LAB.synthetic["sha256"], path: "a" * 64}}
                        for path in (r.RUNNER, r.TESTS))
        for path, values in ((r.CHECK_REPORT, {"status": "failed"}),
                             (r.CHECK_REPORT, {"runner_sha256": "a" * 64}),
                             (r.SYNTHETIC_REPORT, {"status": "FAIL"}),
                             (r.SYNTHETIC_REPORT, {"selection": ["Gates"]}),
                             (r.SYNTHETIC_REPORT, {"tests_run": 0}),
                             (r.SYNTHETIC_REPORT, {"subtests_run": 0}),
                             (r.SYNTHETIC_REPORT, older),
                             (r.SYNTHETIC_REPORT, other), (r.SYNTHETIC_REPORT, {"sha256": 1})):
            with self.subTest(path=path, values=values), \
                    self.assertRaises(r.Stop) as raised:
                verify(**{path: {**good[path], **values}})
            self.assertEqual(raised.exception.code, "pc5_identity")

    def test_historical_sources_are_compared_in_full(self):
        """R1 section 7: one different value in a source is a STOP."""
        ctx = types.SimpleNamespace(environment=LAB.world.environment, table=LAB.table)
        documents = {}

        def document(path, code=None):
            if path not in documents:
                documents[path] = json.loads((LAB.root / path).read_bytes())
            return documents[path]
        ctx.document = document
        LAB.runner.verify_history(ctx)
        history = document(LAB.runner.HISTORICAL_TABLE)
        for item in history["runtime_bindings"]:
            source = documents[item["source"]["path"]]
            pointer = item["source"]["json_pointer"]
            place(source, pointer, [item["expected"]])
            with self.subTest(source=item["source"]["path"], pointer=pointer), \
                    self.assertRaises(LAB.runner.Stop):
                LAB.runner.verify_history(ctx)
            place(source, pointer, item["expected"])
        for item in history["configuration_bindings"]:
            for name in ("source", "cross_check_source"):
                source = documents[item[name]["path"]]
                pointer = item[name]["json_pointer"] + "/effective_attention_implementation"
                place(source, pointer, "other")
                with self.subTest(source=item[name]["path"]), \
                        self.assertRaises(LAB.runner.Stop):
                    LAB.runner.verify_history(ctx)
                place(source, pointer, item["expected"]["effective_attention_implementation"])
        LAB.runner.verify_history(ctx)


class Console(Case):
    """Amendment section 10, item 14: nothing typed or read is repeated."""

    def test_real_streams(self):
        roots = ("--project-root", self.folder / SECRET)
        phase = (*roots, "--campaign-root", self.folder / SECRET, "--pc5", SECRET,
                 "--p0-report-sha256", SECRET)
        runner, loader = HERE / "c1_test_runner_v1.py", HERE / "c1_llm_load_check_v1.py"
        for script, arguments in (
                (runner, (SECRET,)), (runner, ("--x=" + SECRET,)),
                (runner, ("P4", *phase, "--uninterrupted", "--x=" + SECRET)),
                (runner, ("P4", *phase, "--uninterrupted=" + SECRET)),
                (runner, ("P4", *phase, "--uninterrupted")),
                (runner, ("P4", *phase, "--resume", SECRET, "--resume-reason", SECRET)),
                (loader, ("--x=" + SECRET,)),
                (loader, (*roots, "--output", SECRET))):
            with self.subTest(script=script.name, arguments=arguments):
                done = subprocess.run([sys.executable, "-I", "-B", script, *arguments],
                                      capture_output=True, cwd=self.folder)
                shown = done.stdout + done.stderr
                self.assertEqual(done.returncode, 2, shown)
                self.assertIn(b"STOP: ", shown)
                self.assertNotIn(SECRET.encode(), shown)

    def test_library_messages_in_a_real_console(self):
        """Python writes to a Windows console in a special way that fails on a file."""
        program = """
import logging, runpy, sys, warnings
raw = type(sys.stderr.buffer.raw).__name__
module = runpy.run_path(sys.argv[1], run_name="runner_probe")
output, original = module["Output"](), (sys.stdout, sys.stderr)
with open(sys.argv[2], "wb", buffering=0) as target:
    output.redirect(target.fileno())
    print(raw, "stdout \\u00e8")
    print("stderr", file=sys.stderr, flush=True)
    logging.warning("logging")
    warnings.warn("warning")
    output.say("console")
    output.restore()
    assert (sys.stdout, sys.stderr) == original
    logging.warning("later")
    print("later", flush=True)
"""
        script, target = self.folder / "probe.py", self.folder / "messages.txt"
        script.write_text(program, encoding="utf-8")
        hidden = subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW, wShowWindow=0)
        done = subprocess.run(
            [sys.executable, "-I", "-B", script, HERE / "c1_test_runner_v1.py", target],
            creationflags=subprocess.CREATE_NEW_CONSOLE, startupinfo=hidden, timeout=60)
        shown = target.read_text(encoding="utf-8")
        self.assertEqual(done.returncode, 0, shown)
        for text in ("_WindowsConsoleIO stdout \u00e8", "stderr", "WARNING:root:logging",
                     "UserWarning: warning"):
            self.assertIn(text, shown)
        for text in ("console\n", "later", "Logging error"):
            self.assertNotIn(text, shown)

    def test_final_message_after_an_interrupted_restore(self):
        program = """
import os, runpy, sys
output = runpy.run_path(sys.argv[1], run_name="runner_probe")["Output"]()
for name in ("dup2", "close"):
    real = getattr(os, name)
    def interrupted(*arguments):
        real(*arguments)
        setattr(os, name, real)
        raise KeyboardInterrupt
    with open(os.devnull, "wb") as target:
        output.redirect(target.fileno())
        setattr(os, name, interrupted)
        try:
            output.restore()
        except KeyboardInterrupt:
            output.say("final " + name)
        output.restore()
        print("printed", flush=True)
"""
        script = self.folder / "probe.py"
        script.write_text(program, encoding="utf-8")
        done = subprocess.run([sys.executable, "-I", "-B", script, HERE / "c1_test_runner_v1.py"],
                              capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (
            0, "final dup2\nprinted\nfinal close\nprinted\n", ""))

    def test_campaign_interrupted_while_the_console_is_restored(self):
        for name in ("dup2", "close"):
            copies, interruptions = [], []
            real, real_dup = getattr(os, name), os.dup

            def duplicate(descriptor):
                copies.append(real_dup(descriptor))
                return copies[-1]

            def interrupted(*arguments):
                real(*arguments)
                if arguments[0] in copies and not interruptions:
                    interruptions.append(arguments)
                    raise KeyboardInterrupt
            campaign = self.campaign()
            with self.subTest(name):
                with patch.object(os, "dup", duplicate), patch.object(os, name, interrupted):
                    code, console = campaign.run("P4")
                self.assertEqual((code, console.split("\n")[-1], len(interruptions)),
                                 (130, "P4 INTERRUPTED", 1))
                self.passes(campaign.resume("P4"))

    def test_only_fixed_words_follow_a_stop_code(self):
        r = LAB.runner
        for words, shown in (
                (r.TABLE, True), (f"{r.MODELS[0]} H-base 7", True), ("segment_0002 P1", True),
                (7, True), (None, False), (f"protocol/{SECRET}.txt", False),
                (f"{r.MODELS[0]} {SECRET}", False)):
            def stop(*arguments):
                raise r.Stop("pc5_identity", words)
            with self.subTest(words), patch.object(r, "execute", stop):
                self.assertEqual(self.campaign().run("P4"), (
                    2, "P4 STOP: pc5_identity" + (f" [{words}]" if shown else "")))


class LoadCheck(Case):
    """The separate load-only script."""

    def run_check(self):
        script = load("load_check", SOURCES["c1_llm_load_check_v1.py"],
                      HERE / "c1_llm_load_check_v1.py")
        console = []
        output = LAB.runner.Output()
        output.say = console.append
        target = self.folder / "load.json"
        with patch.dict(sys.modules, fake_transformers()):
            code = script.run(LAB.runner, SOURCES["c1_test_runner_v1.py"], LAB.root, target,
                              output)
        return code, json.loads(target.read_bytes()), "\n".join(console)

    def test_passed(self):
        code, report, console = self.run_check()
        self.assertEqual((code, report["status"], LAB.world.generations), (0, "passed", 0))
        self.assertEqual([item["model_id"] for item in report["models"]], LAB.runner.MODELS)
        for item in report["models"]:
            self.assertEqual(item["unusual_types"], [
                {"location": "/bitsandbytes_config/quant_method",
                 "type": "transformers.utils.quantization_config.QuantizationMethod"},
                {"location": "/model_runtime/pytorch",
                 "type": "torch.torch_version.TorchVersion"}])
        self.assertNotIn(SECRET, console)

    def test_opens_no_prompt_or_development_file(self):
        """It passes even when every such file is absent."""
        hidden = ["data", "results/c1_schema_v2_dev", "protocol/invented_template.txt",
                  LAB.runner.PROMPT_MANIFEST]
        for number, path in enumerate(hidden):
            (LAB.root / path).rename(self.folder / f"hidden{number}")
        try:
            code, _, console = self.run_check()
        finally:
            for number, path in enumerate(hidden):
                (self.folder / f"hidden{number}").rename(LAB.root / path)
        self.assertEqual(code, 0, console)

    def test_other_type_or_value_is_reported(self):
        for path, value, unusual in (("/effective_generation_config/eos_token_id", (1,), 1),
                                     ("/effective_generation_config/max_new_tokens", 1, 0)):
            def change(backend):
                place(backend, path, value)
                return backend
            LAB.world.reset()
            LAB.world.metadata = change
            code, report, _ = self.run_check()
            (self.folder / "load.json").unlink()
            with self.subTest(path):
                self.assertEqual((code, report["status"]), (2, "failed"))
                self.assertEqual(len(report["models"][0]["unusual_types_after_correction"]),
                                 unusual)


class RealParserRunner(unittest.TestCase):
    def test_loading_has_no_side_effect(self):
        """R1 section 7: no main, no sys.path change, no output."""
        before = list(sys.path)
        module = LAB.runner.load_module("r23_probe", STUDY["c1_j13_runner_v4.py"], "r23_probe")
        self.assertEqual(sys.path, before)
        for name in ("verify_frozen_state", "verify_j16_final_freeze", "import_runtime",
                     "load_dev_rows", "prompt_template_text", "load_tokenizer_and_config",
                     "effective_eos_ids", "verify_bos_guardrail", "render_user_prompt",
                     "tokenize_rendered", "load_model", "runtime_metadata",
                     "load_frozen_prompt_audit_hashes"):
            self.assertTrue(callable(getattr(module, name)), name)


class Recorder(unittest.TextTestResult):
    subtests = 0

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        self.subtests += 1


def read_study(root):
    fresh = load("fresh_runner", SOURCES["c1_test_runner_v1.py"], "fresh_runner")
    for path in (fresh.J17, fresh.R23, fresh.AMENDMENT, fresh.P0_CONTRACT, fresh.TABLE,
                 fresh.PAYLOAD_SCHEMA, fresh.WIRE,
                 fresh.HISTORICAL_TABLE, fresh.ENVIRONMENT, VECTORS, TRUTH):
        STUDY[path] = (root / path).read_bytes()
        if path in fresh.FIXED_SHA256 and sha(STUDY[path]) != fresh.FIXED_SHA256[path]:
            raise SystemExit("STOP: frozen_artifact_identity " + path)
    identities = {path: sha(raw) for path, raw in STUDY.items()}
    STUDY["r23_module"] = load("real_r23", STUDY[fresh.R23], "real_r23")
    STUDY["truth"] = STUDY["r23_module"].load_truth_table(root / TRUTH)[1]
    return identities


def main():
    global LAB
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--report", type=Path)
    parser.add_argument("names", nargs="*")
    arguments = parser.parse_args()
    identities = read_study(arguments.project_root)
    this = sys.modules["__main__"]
    loader = unittest.defaultTestLoader
    suite = (loader.loadTestsFromNames(arguments.names, this) if arguments.names
             else loader.loadTestsFromModule(this))
    total = suite.countTestCases()
    folder = tempfile.mkdtemp(prefix="c1_runner_")
    try:
        LAB = Lab(folder)
        result = unittest.TextTestRunner(resultclass=Recorder, verbosity=1).run(suite)
    finally:
        def writable(function, path, error):
            os.chmod(path, 0o700)
            function(path)
        shutil.rmtree(folder, onexc=writable)
    passed = result.wasSuccessful() and not result.skipped and result.testsRun == total
    totals = {"tests_run": result.testsRun, "subtests_run": result.subtests}
    if not arguments.names:    # the totals that the runner requires in this report
        passed = passed and totals == LAB.runner.SYNTHETIC_TOTALS
    report = {
        "scope": "invented data and fake models; not a campaign result",
        "status": "PASS" if passed else "FAIL", "selection": arguments.names or "all",
        **totals,
        "sha256": {**{name: sha(raw) for name, raw in SOURCES.items()},
                   Path(__file__).name: sha(Path(__file__).read_bytes()), **identities},
        "runtime": {"python": sys.version, "numpy": np.__version__,
                    "torch": str(torch.__version__), "platform": platform.platform()},
    }
    if arguments.report:
        with open(arguments.report, "xb") as handle:
            handle.write((json.dumps(report, sort_keys=True, indent=2) + "\n").encode())
    print(report["status"], result.testsRun, "tests,", result.subtests, "subtests")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
