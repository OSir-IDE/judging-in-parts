"""C1 NLI baseline checks: synthetic tests (specification section 10).

Run: python -I -B c1_nli_baseline_checks_tests_v1.py --project-root <study>
     [--report <new report.json>]

Rows are invented; tokenizer and model are fakes. PyTorch is used on the CPU
only for tensors, softmax and random state. The study is read only for R23, the
R1 table v2 and the frozen invented pairs. No model, GPU, RefNLI file or gold
label is opened. These tests do not replace the operator's PC2 run.
"""
import sys
if not sys.flags.isolated:
    sys.stdout.write("STOP: isolated_python_required\n")
    raise SystemExit(2)
sys.dont_write_bytecode = True

import argparse
import contextlib
import copy
import hashlib
import io
import json
import logging
import math
import os
import platform
import random
import shutil
import subprocess
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import torch

NAME = "c1_nli_baseline_checks_v1"
MODULE_PATH = Path(__file__).resolve().parent / (NAME + ".py")
MODULE_BYTES = MODULE_PATH.read_bytes()
STUDY = {}
LABELS = ["entailment", "neutral", "contradiction"]
SECRET = "INVENTEDTEXT"
FAKE_R23 = '''
def runtime_metadata(torch):
    return dict(torch.fake_runtime)
'''


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def load_module(path=MODULE_PATH):
    module = types.ModuleType(NAME)
    module.__file__ = str(path)
    exec(compile(MODULE_BYTES, str(path), "exec"), module.__dict__)
    return module


# --- Fakes -----------------------------------------------------------------

class DebertaV2Tokenizer:
    def __init__(self):
        self.is_fast = True
        self.model_max_length = 512
        self.calls = []

    def __call__(self, premise, hypothesis, **options):
        self.calls.append((premise, hypothesis, options))
        ids = [1, *map(ord, premise), 2, *map(ord, hypothesis), 2]
        return {"input_ids": ids, "token_type_ids": [0] * len(ids),
                "attention_mask": [1] * len(ids)}


def fake_config():
    return types.SimpleNamespace(
        model_type="deberta-v2", num_labels=3, id2label=dict(enumerate(LABELS)),
        label2id={"contradiction": 2, "entailment": 0, "neutral": 1},
        max_position_embeddings=512, _attn_implementation="eager")


def parameter(numel, dtype=torch.float32, device="cuda:0"):
    return types.SimpleNamespace(dtype=dtype, device=device, numel=lambda: numel)


class DebertaV2ForSequenceClassification:
    def __init__(self):
        self.config = fake_config()
        self.training = True
        self.items = [parameter(6), parameter(4)]
        self.calls = []
        self.logits = lambda ids, call: [float(sum(ids) % 7), float(sum(ids) % 5), 0.5]
        self.dtype = torch.float32
        self.eval_works = True

    def eval(self):
        self.training = not self.eval_works

    def parameters(self):
        return iter(self.items)

    def __call__(self, **batch):
        ids = batch["input_ids"][0].tolist()
        self.calls.append({"ids": ids, "names": set(batch),
                           "shape": tuple(batch["input_ids"].shape),
                           "inference": torch.is_inference_mode_enabled(),
                           "draw": (random.random(), float(np.random.random()),
                                    float(torch.rand(1)))})
        values = self.logits(ids, len(self.calls))
        return types.SimpleNamespace(logits=torch.tensor([values], dtype=self.dtype))


class FakeTorch(types.ModuleType):
    """CPU PyTorch with invented CUDA answers."""

    def __init__(self, runtime):
        super().__init__("torch")
        self.fake_runtime = runtime
        self.cuda_seeds = []
        self.devices = []
        self.autocast = False
        self.backends = types.SimpleNamespace(
            cuda=types.SimpleNamespace(matmul=types.SimpleNamespace(allow_tf32=True)),
            cudnn=types.SimpleNamespace(allow_tf32=True))
        self.cuda = types.SimpleNamespace(
            manual_seed_all=self.cuda_seeds.append,
            get_device_name=lambda index: runtime["gpu"],
            is_bf16_supported=lambda: True)

    def __getattr__(self, name):
        return getattr(torch, name)

    def is_autocast_enabled(self, device):
        assert device == "cuda"
        return self.autocast

    def manual_seed(self, seed):
        # torch.manual_seed looks up torch.cuda in sys.modules, which is this fake.
        torch.default_generator.manual_seed(seed)

    def tensor(self, values, dtype, device):
        self.devices.append(device)
        return torch.tensor(values, dtype=dtype)


class FakeTransformers(types.ModuleType):
    def __init__(self):
        super().__init__("transformers")
        self.tokenizer = DebertaV2Tokenizer()
        self.config = fake_config()
        self.model = DebertaV2ForSequenceClassification()
        self.info = {"missing_keys": set(), "mismatched_keys": set(), "error_msgs": [],
                     "unexpected_keys": {"z.position_ids", "a.position_ids"}}
        self.loads = []
        self.error = None
        self.during_load = lambda: None
        self.AutoTokenizer = types.SimpleNamespace(from_pretrained=self._tokenizer)
        self.AutoConfig = types.SimpleNamespace(from_pretrained=self._config)
        self.AutoModelForSequenceClassification = types.SimpleNamespace(
            from_pretrained=self._model)

    def _tokenizer(self, path, **options):
        self.loads.append(("tokenizer", path, options))
        return self.tokenizer

    def _config(self, path, **options):
        self.loads.append(("config", path, options))
        return self.config

    def _model(self, path, **options):
        self.loads.append(("model", path, options))
        self.during_load()
        if self.error:
            raise self.error
        return self.model, self.info

    def loaded(self, kind):
        return any(entry[0] == kind for entry in self.loads)


def jsonl(rows):
    return b"".join(json.dumps(row, ensure_ascii=False).encode() + b"\n" for row in rows)


class Campaign:
    """Invented project, snapshot and libraries for a complete PC2 run."""

    def __init__(self, folder):
        self.root = folder / "project"
        self.root.mkdir()
        self.program = self.root / (NAME + ".py")
        self.program.write_bytes(MODULE_BYTES)
        self.output = folder / "out"
        self.module = load_module(self.program)
        table = json.loads(STUDY["table"])
        runtime = {item["field"]: item["expected"] for item in table["active_runtime"]}
        runtime["pytorch"] = torch.torch_version.TorchVersion(runtime["pytorch"])
        self.torch = FakeTorch(runtime)
        self.transformers = FakeTransformers()
        self.environment = {item["field"]: item["expected"]
                            for item in table["active_environment"]["bindings"]}
        # Descending identifiers in the file; U+2028 must not split a line.
        self.rows = [{"row_id": 1000 - 3 * i, "premise": SECRET + "\u2028" + "p" * (i % 9),
                      "hypothesis": SECRET + "h" * (i % 4), "source": "invented"}
                     for i in range(282)]
        sizes = [3 + len(row["premise"]) + len(row["hypothesis"]) for row in self.rows]
        self.lengths = {"lengths": {"min": min(sizes), "max": max(sizes),
                                    "rows_over_512": 0}}
        self.sources = {
            "protocol/j17_test_execution_spec_v12.txt": b"invented",
            self.module.TABLE: STUDY["table"],
            self.module.R23: FAKE_R23.encode(),
            self.module.DEV_INPUT: jsonl(self.rows),
            self.module.LENGTHS: json.dumps(self.lengths).encode(),
            self.module.PAIRS: STUDY["pairs"],
        }
        self.cache = folder / "hub"
        self.snapshot = (self.cache / ("models--" + self.module.REPO_ID.replace("/", "--"))
                         / "snapshots" / self.module.REVISION)
        self.snapshot.mkdir(parents=True)
        self.module.SNAPSHOT_FILES = {}
        for name in ("config.json", "model.safetensors"):
            (self.snapshot / name).write_bytes(name.encode())
            self.module.SNAPSHOT_FILES[name] = sha(name.encode())
        # Measured in the header of the pinned model.safetensors.
        assert self.module.PARAMETERS == 435064835
        self.module.PARAMETERS = 10
        self.offline = True
        self.head = "0" * 40
        self.real_git = False
        self.console = ""
        self.write_sources()

    def write_sources(self):
        for relative, raw in self.sources.items():
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        self.module.SOURCES = {name: sha(raw) for name, raw in self.sources.items()}

    def run(self, output=None, isolated=True):
        hub = types.ModuleType("huggingface_hub")
        offline = self.offline

        class Constants:
            HF_HUB_CACHE = str(self.cache)

            @property
            def HF_HUB_OFFLINE(self):
                return offline and os.environ.get("HF_HUB_OFFLINE") == "1"
        hub.constants = Constants()
        modules = {"torch": self.torch, "transformers": self.transformers,
                   "huggingface_hub": hub}
        patches = [patch.dict(sys.modules, modules),
                   patch.object(self.module, "observe_environment",
                                lambda numpy: dict(self.environment))]
        if not self.real_git:
            patches.append(patch.object(self.module, "verify_project",
                                        lambda root, own: self.head))
        if not isolated:
            patches.append(patch.object(self.module, "sys", types.SimpleNamespace(
                flags=types.SimpleNamespace(isolated=0))))
        stream = io.StringIO()
        with contextlib.ExitStack() as stack:
            for item in patches:
                stack.enter_context(item)
            for name in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE"):
                previous = os.environ.pop(name, None)
                if previous is not None:
                    stack.callback(os.environ.__setitem__, name, previous)
                stack.callback(os.environ.pop, name, None)
            stack.enter_context(contextlib.redirect_stdout(stream))
            stack.enter_context(contextlib.redirect_stderr(stream))
            code = self.module.main(["--project-root", str(self.root), "--output-dir",
                                     str(output or self.output)])
        self.console = stream.getvalue()
        return code

    def reports(self):
        return tuple(json.loads((self.output / name).read_bytes())
                     for name in (self.module.ENCODING_FILE, self.module.REPORT_FILE))


class Base(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="c1_nli_")).resolve()
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)
        state = (random.getstate(), np.random.get_state(), torch.get_rng_state())
        self.addCleanup(lambda: (random.setstate(state[0]), np.random.set_state(state[1]),
                                 torch.set_rng_state(state[2])))
        self.count = 0

    def campaign(self):
        self.count += 1
        folder = self.folder / str(self.count)
        folder.mkdir()
        return Campaign(folder)

    def assert_stop(self, campaign, code, *, tokenizer=None, model=None, inference=None,
                    **options):
        self.assertEqual(campaign.run(**options), 2, campaign.console)
        self.assertRegex(campaign.console, rf"\ASTOP: {code}( \[[^\n]*\])*\n\Z")
        self.assertNotIn(SECRET, campaign.console)
        self.assertFalse(campaign.output.exists())
        if tokenizer is not None:
            self.assertEqual(campaign.transformers.loaded("tokenizer"), tokenizer)
        if model is not None:
            self.assertEqual(campaign.transformers.loaded("model"), model)
        if inference is not None:
            self.assertEqual(bool(campaign.transformers.model.calls), inference)

    def stops(self, code, function, *arguments):
        with self.assertRaises(Exception) as caught:
            function(*arguments)
        self.assertEqual(getattr(caught.exception, "code", None), code,
                         repr(caught.exception))


# --- Tests -----------------------------------------------------------------

class CompleteRun(Base):
    def test_counts_order_seeds_and_files(self):
        c = self.campaign()
        self.assertEqual(c.run(), 0, c.console)
        self.assertEqual(sorted(p.name for p in c.output.iterdir()),
                         sorted([c.module.ENCODING_FILE, c.module.REPORT_FILE]))
        self.assertEqual(c.console.splitlines()[:3], [
            "PASS: technical checks completed",
            *(f"{sha((c.output / name).read_bytes())}  {name}"
              for name in (c.module.ENCODING_FILE, c.module.REPORT_FILE))])
        reference, report = c.reports()

        ordered = sorted(c.rows, key=lambda row: row["row_id"])
        ids = [[1, *map(ord, r["premise"]), 2, *map(ord, r["hypothesis"]), 2]
               for r in ordered]
        calls = c.transformers.model.calls
        self.assertEqual(len(calls), 282 * 2 + 6)
        self.assertEqual([x["ids"] for x in calls[:282]], ids)
        self.assertEqual([x["ids"] for x in calls[282:564]], ids)
        for call in calls:
            self.assertTrue(call["inference"])
            self.assertEqual(call["shape"], (1, len(call["ids"])))
            self.assertEqual(call["names"],
                             {"input_ids", "attention_mask", "token_type_ids"})
        invented = [json.loads(line) for line in STUDY["pairs"].splitlines()]
        self.assertEqual([x["ids"] for x in calls[564:]],
                         [[1, *map(ord, p["premise"]), 2, *map(ord, p["hypothesis"]), 2]
                          for p in invented])
        self.assertEqual(set(c.torch.devices), {"cuda:0"})
        # The three passes start from the same random state in every library.
        self.assertEqual(c.torch.cuda_seeds, [20260928] * 3)
        self.assertEqual(calls[0]["draw"], calls[282]["draw"])
        self.assertEqual(calls[0]["draw"], calls[564]["draw"])
        self.assertNotEqual(calls[0]["draw"], calls[1]["draw"])
        random.seed(20260928)
        self.assertEqual(calls[0]["draw"][0], random.random())

        self.assertEqual([row["row_id"] for row in reference["rows"]],
                         [r["row_id"] for r in ordered[:20]])
        for row, item in zip(reference["rows"], ids):
            text = "[" + ",".join(map(str, item)) + "]"
            self.assertEqual(row, {"row_id": row["row_id"], "input_token_count": len(item),
                                   "encoded_input_sha256": sha(text.encode())})
        raw = (c.output / c.module.ENCODING_FILE).read_bytes()
        self.assertEqual(report["encoding_reference_sha256"], sha(raw))
        self.assertEqual(report["producer_sha256"], sha(MODULE_BYTES))
        self.assertEqual(reference["producer_sha256"], sha(MODULE_BYTES))
        for name, value in ((c.module.ENCODING_FILE, reference),
                            (c.module.REPORT_FILE, report)):
            self.assertEqual((c.output / name).read_bytes(), (json.dumps(
                value, sort_keys=True, indent=2) + "\n").encode())
        self.assertEqual(report["development"], {
            "rows": 282, "passes": 2, "identical_labels": 282,
            "identical_label_percent": 100.0, "max_abs_logit_difference": 0.0,
            "rows_with_identical_logits": 282,
            "min_tokens": c.lengths["lengths"]["min"],
            "max_tokens": c.lengths["lengths"]["max"], "rows_over_512": 0,
            "ties_pass_1": report["development"]["ties_pass_1"],
            "ties_pass_2": report["development"]["ties_pass_1"]})
        self.assertEqual([p["case_id"] for p in report["synthetic_pairs"]],
                         ["SYN-E-01", "SYN-E-02", "SYN-N-01", "SYN-N-02",
                          "SYN-C-01", "SYN-C-02"])

    def test_closed_key_sets(self):
        c = self.campaign()
        self.assertEqual(c.run(), 0, c.console)
        reference, report = c.reports()
        self.assertEqual(set(reference), {
            "report_type", "schema_version", "repo_id", "revision",
            "development_input_sha256", "producer_sha256", "encoding", "rows"})
        self.assertEqual(set(report), {
            "report_type", "schema_version", "status", "project_head", "producer_sha256",
            "started_utc", "finished_utc", "sources", "encoding_reference_sha256",
            "environment", "effective_configuration", "effective_configuration_sha256",
            "development", "synthetic_pairs", "limitations", "gold_accessed",
            "test_accessed"})
        self.assertEqual(set(report["effective_configuration"]), {
            "repo_id", "revision", "snapshot_files", "model_class", "model_type",
            "labels_by_index", "label2id", "max_position_embeddings", "tokenizer_class",
            "tokenizer_is_fast", "tokenizer_model_max_length", "pair_order",
            "add_special_tokens", "truncation", "padding", "max_input_tokens",
            "requested_dtype", "parameter_numel_by_dtype", "parameter_devices",
            "unexpected_weight_keys", "effective_attention_implementation", "batch_size",
            "training_mode", "inference_mode", "autocast_enabled", "runtime"})
        compact = json.dumps(report["effective_configuration"], sort_keys=True,
                             separators=(",", ":")).encode()
        self.assertEqual(report["effective_configuration_sha256"], sha(compact))
        self.assertEqual(report["effective_configuration"]["unexpected_weight_keys"],
                         ["a.position_ids", "z.position_ids"])
        self.assertEqual(len(report["environment"]), 10)

    def test_no_text_or_row_prediction(self):
        c = self.campaign()
        self.assertEqual(c.run(), 0, c.console)
        text = c.console + "".join(p.read_text("utf-8") for p in c.output.iterdir())
        self.assertNotIn(SECRET, text)
        self.assertFalse(set(LABELS) & set(c.console.replace(":", " ").split()))
        reference, report = c.reports()
        self.assertNotIn("predicted_label", json.dumps(
            [reference, {k: v for k, v in report.items() if k != "synthetic_pairs"}]))

    def test_load_options(self):
        c = self.campaign()
        self.assertEqual(c.run(), 0, c.console)
        self.assertEqual([entry[0] for entry in c.transformers.loads],
                         ["tokenizer", "config", "model"])
        for _, path, options in c.transformers.loads:
            self.assertEqual(Path(path), c.snapshot)
            self.assertIs(options["local_files_only"], True)
            self.assertIs(options["trust_remote_code"], False)
        self.assertEqual(c.transformers.loads[2][2], {
            "dtype": torch.float32, "device_map": {"": 0}, "trust_remote_code": False,
            "use_safetensors": True, "local_files_only": True,
            "output_loading_info": True})
        self.assertIs(c.torch.backends.cuda.matmul.allow_tf32, False)
        self.assertIs(c.torch.backends.cudnn.allow_tf32, False)
        for _, _, options in c.transformers.tokenizer.calls:
            self.assertEqual(options, {"add_special_tokens": True, "truncation": False,
                                       "padding": False})


class ImportAndProject(Base):
    def test_import_has_no_side_effect(self):
        code = ("import sys, os, random, types\n"
                "before = (dict(os.environ), random.getstate(), set(sys.modules))\n"
                "raw = open(sys.argv[1], 'rb').read()\n"
                "module = types.ModuleType('m'); module.__file__ = sys.argv[1]\n"
                "exec(compile(raw, 'm', 'exec'), module.__dict__)\n"
                "new = {n.split('.')[0] for n in set(sys.modules) - before[2]}\n"
                "assert not new & {'torch', 'transformers', 'numpy', 'huggingface_hub'}\n"
                "assert (dict(os.environ), random.getstate()) == before[:2]\n")
        result = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(MODULE_PATH)],
                                capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_isolated_python_required(self):
        self.assert_stop(self.campaign(), "isolated_python_required", isolated=False,
                         tokenizer=False)

    def test_program_must_be_committed(self):
        c = self.campaign()
        c.real_git = True
        git = ["git", "-C", str(c.root), "-c", "user.name=t", "-c", "user.email=t@t.invalid",
               "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false"]
        subprocess.run([*git, "init", "-q"], check=True)
        self.assert_stop(c, "project_state", tokenizer=False)
        subprocess.run([*git, "add", c.program.name], check=True)
        subprocess.run([*git, "commit", "-q", "-m", "invented"], check=True)
        head = subprocess.run([*git, "rev-parse", "HEAD"], check=True, capture_output=True,
                              text=True).stdout.strip()
        self.assertEqual(c.run(), 0, c.console)
        self.assertEqual(c.reports()[1]["project_head"], head)
        shutil.rmtree(c.output)
        c.program.write_bytes(MODULE_BYTES + b"\n")
        self.assert_stop(c, "project_state")


class Identities(Base):
    def test_each_source(self):
        for relative in load_module().SOURCES:
            for damage in ("changed", "absent"):
                with self.subTest(relative=relative, damage=damage):
                    c = self.campaign()
                    path = c.root / relative
                    path.write_bytes(path.read_bytes() + b" ")
                    if damage == "absent":
                        path.unlink()
                    self.assert_stop(c, "source_identity", tokenizer=False)

    def test_environment_and_runtime(self):
        c = self.campaign()
        for field, value in c.environment.items():
            with self.subTest(field=field):
                d = self.campaign()
                d.environment[field] = value + 1 if type(value) is int else value + "x"
                self.assert_stop(d, "environment_identity", tokenizer=False)
        self.assertEqual(len(c.environment), 9)
        for field, value in c.torch.fake_runtime.items():
            with self.subTest(field=field):
                d = self.campaign()
                d.torch.fake_runtime[field] = (not value if type(value) is bool else
                                               value + 1 if type(value) is int else value + "x")
                self.assert_stop(d, "runtime_identity", tokenizer=False)
        self.assertEqual(len(c.torch.fake_runtime), 14)
        d = self.campaign()
        d.torch.fake_runtime["bf16_supported"] = 1
        self.assert_stop(d, "runtime_identity", tokenizer=False)

    def test_snapshot(self):
        def changed(c):
            (c.snapshot / "config.json").write_bytes(b"x")

        def absent(c):
            (c.snapshot / "config.json").unlink()

        def extra(c):
            (c.snapshot / "adapter_config.json").write_bytes(b"{}")

        def online(c):
            c.offline = False
        for damage in (changed, absent, extra, online):
            with self.subTest(damage=damage.__name__):
                c = self.campaign()
                damage(c)
                self.assert_stop(c, "snapshot_identity", tokenizer=False)
        for damage in (changed, extra):
            with self.subTest(during_load=damage.__name__):
                c = self.campaign()
                c.transformers.during_load = lambda c=c, damage=damage: damage(c)
                self.assert_stop(c, "snapshot_identity", model=True, inference=False)

    def test_baseline_identity(self):
        swapped = {0: "contradiction", 1: "neutral", 2: "entailment"}
        cases = [("config", "id2label", swapped), ("config", "num_labels", 2),
                 ("config", "label2id", {"entailment": 2, "neutral": 1, "contradiction": 0}),
                 ("config", "model_type", "deberta"),
                 ("config", "max_position_embeddings", 1024),
                 ("tokenizer", "model_max_length", 1024), ("tokenizer", "is_fast", False)]
        for owner, field, value in cases:
            with self.subTest(field=field):
                c = self.campaign()
                setattr(getattr(c.transformers, owner), field, value)
                self.assert_stop(c, "baseline_identity", model=False)
        c = self.campaign()
        c.transformers.tokenizer = type("Other", (DebertaV2Tokenizer,), {})()
        self.assert_stop(c, "baseline_identity", model=False)
        # The loaded model's own config is checked as well.
        c = self.campaign()
        c.transformers.model.config.id2label = swapped
        self.assert_stop(c, "baseline_identity", inference=False)

    def test_real_r23_runtime_types(self):
        module = load_module()
        with patch.dict(sys.modules):
            r23 = module.load_r23(STUDY["r23"], "c1_j13_runner_v4.py")
        fake = FakeTorch({"gpu": "invented"})
        fake.version = types.SimpleNamespace(cuda="13.0")
        with patch.object(r23, "nvidia_driver_version", lambda: "1.0"):
            self.assertIsNot(type(r23.runtime_metadata(fake)["pytorch"]), str)
            runtime = module.observe_runtime(r23, fake)
        self.assertIs(type(runtime["pytorch"]), str)
        self.assertEqual(runtime["pytorch"], str(torch.__version__))
        module.require_plain_json(runtime)
        table = json.loads(STUDY["table"])
        self.assertEqual(set(runtime), {x["field"] for x in table["active_runtime"]})

    def test_real_environment_fields(self):
        observed = load_module().observe_environment(np)
        table = json.loads(STUDY["table"])
        self.assertEqual(set(observed),
                         {x["field"] for x in table["active_environment"]["bindings"]})


class Loading(Base):
    def test_model_load(self):
        for field in ("missing_keys", "mismatched_keys", "error_msgs"):
            with self.subTest(field=field):
                c = self.campaign()
                c.transformers.info[field] = ["classifier.weight"]
                self.assert_stop(c, "model_load", inference=False)
        c = self.campaign()
        c.transformers.error = RuntimeError(SECRET)
        self.assert_stop(c, "model_load", inference=False)
        self.assertIn("[RuntimeError]", c.console)

    def test_library_log_is_silent_during_load(self):
        logger = logging.getLogger("invented_library")
        for error in (RuntimeError(SECRET), None):
            c = self.campaign()
            c.transformers.error = error
            c.transformers.during_load = lambda: logger.critical(SECRET)
            self.assertEqual(c.run(), 2 if error else 0)
            self.assertNotIn(SECRET, c.console)
            self.assertEqual(logging.root.manager.disable, logging.NOTSET)
            if error:
                self.assertEqual(c.console, "STOP: model_load [RuntimeError]\n")

    def test_model_configuration(self):
        def half(c):
            c.transformers.model.items[1] = parameter(4, dtype=torch.float16)

        def cpu(c):
            c.transformers.model.items[1] = parameter(4, device="cpu")

        def second_gpu(c):
            c.transformers.model.items = [parameter(10, device="cuda:1")]

        def count(c):
            c.transformers.model.items.append(parameter(1))

        def training(c):
            c.transformers.model.eval_works = False

        def autocast(c):
            c.torch.autocast = True

        def model_class(c):
            c.transformers.model = type("Other", (DebertaV2ForSequenceClassification,), {})()

        def attention(c):
            c.transformers.model.config._attn_implementation = None
        for damage in (half, cpu, second_gpu, count, training, autocast, model_class,
                       attention):
            with self.subTest(damage=damage.__name__):
                c = self.campaign()
                damage(c)
                self.assert_stop(c, "model_configuration", model=True, inference=False)

    def test_plain_json_types(self):
        module = load_module()
        module.require_plain_json({"a": [1, 1.5, True, None, "x"]})
        for value in ({1: "a"}, (1, 2), {"a": (1,)}, float("nan"), math.inf,
                      np.float64(1.0), np.int64(1), torch.float32,
                      torch.torch_version.TorchVersion("2.0")):
            self.stops("model_configuration", module.require_plain_json, value)


class Encoding(Base):
    def test_e5_hash(self):
        digest = load_module().encoded_input_sha256
        self.assertEqual(digest([1, 25, 300, 2]), sha(b"[1,25,300,2]"))
        self.assertEqual(digest([7]), sha(b"[7]"))

    def test_pair_order(self):
        module, tokenizer = load_module(), DebertaV2Tokenizer()
        encoded = module.encode_pair(tokenizer, "ab", "c")
        self.assertEqual(encoded["input_ids"], [1, 97, 98, 2, 99, 2])
        swapped = module.encode_pair(tokenizer, "c", "ab")
        self.assertNotEqual(module.encoded_input_sha256(encoded["input_ids"]),
                            module.encoded_input_sha256(swapped["input_ids"]))

    def test_bad_tokenizer_output(self):
        good = {"input_ids": [1, 2], "attention_mask": [1, 1]}
        for bad in ({"attention_mask": [1, 1]}, {"input_ids": [1, 2]},
                    {**good, "input_ids": [[1, 2]]}, {**good, "input_ids": []},
                    {**good, "attention_mask": [1]}, {**good, "input_ids": [1, 2.0]},
                    {**good, "input_ids": torch.tensor([1, 2])}):
            self.stops("input_encoding", load_module().encode_pair,
                       lambda *a, **k: bad, "p", "h")

    def test_512_and_513_tokens(self):
        module, model = load_module(), DebertaV2ForSequenceClassification()
        model.eval()
        fake = FakeTorch({"gpu": "invented"})
        tokenizer = DebertaV2Tokenizer()
        limit = module.encode_pair(tokenizer, "a" * 500, "b" * 9)
        over = module.encode_pair(tokenizer, "a" * 500, "b" * 10)
        self.assertEqual((len(limit["input_ids"]), len(over["input_ids"])), (512, 513))
        module.predict(np, fake, model, limit)
        self.assertEqual(len(model.calls), 1)
        self.stops("input_encoding", module.predict, np, fake, model, over)
        self.assertEqual(len(model.calls), 1)

    def test_long_invented_pair_stops_before_loading(self):
        c = self.campaign()
        pairs = [json.loads(line) for line in STUDY["pairs"].splitlines()]
        pairs[3]["premise"] = "a" * 600
        c.sources[c.module.PAIRS] = jsonl(pairs)
        c.write_sources()
        self.assert_stop(c, "input_encoding", model=False)
        self.assertIn("[SYN-N-02]", c.console)

    def test_lengths_must_reproduce_r25(self):
        for field in ("min", "max", "rows_over_512"):
            with self.subTest(field=field):
                c = self.campaign()
                c.lengths["lengths"][field] += 1
                c.sources[c.module.LENGTHS] = json.dumps(c.lengths).encode()
                c.write_sources()
                self.assert_stop(c, "development_encoding", model=False)

    def test_development_rows(self):
        def short(rows): rows.pop()
        def duplicate(rows): rows[0]["row_id"] = rows[1]["row_id"]
        def text_id(rows): rows[0]["row_id"] = "7"
        def boolean_id(rows): rows[0]["row_id"] = True
        def gold(rows): rows[0]["label"] = "neutral"
        for damage in (short, duplicate, text_id, boolean_id, gold):
            with self.subTest(damage=damage.__name__):
                c = self.campaign()
                damage(c.rows)
                c.sources[c.module.DEV_INPUT] = jsonl(c.rows)
                c.write_sources()
                self.assert_stop(c, "development_encoding", model=False)


class Predictions(Base):
    def softmax(self, logits):
        top = max(logits)
        weights = [math.exp(value - top) for value in logits]
        return [value / sum(weights) for value in weights]

    def test_labels_and_ties(self):
        build = load_module().build_prediction
        for logits, label, tie in (([3.0, 1.0, 2.0], "entailment", False),
                                   ([1.0, 3.0, 2.0], "neutral", False),
                                   ([1.0, 2.0, 3.0], "contradiction", False),
                                   ([1.0, 1.0, 0.0], "entailment", True),
                                   ([0.0, 1.0, 1.0], "neutral", True),
                                   ([1.0, 1.0, 1.0], "entailment", True),
                                   ([0.0, 0.0, 1.0], "contradiction", False),
                                   ([900.0, -900.0, 0.0], "entailment", False)):
            result = build(np, logits, self.softmax(logits))
            self.assertEqual((result["predicted_label"], result["tie"]), (label, tie))

    def test_nonfinite(self):
        build = load_module().build_prediction
        for bad in (math.nan, math.inf, -math.inf):
            self.stops("nonfinite_value", build, np, [bad, 0.0, 0.0], [1.0, 0.0, 0.0])
            self.stops("nonfinite_value", build, np, [0.0, 0.0, 0.0], [bad, 0.5, 0.5])
            c = self.campaign()
            c.transformers.model.logits = lambda ids, call, bad=bad: [
                bad if call == 300 else 0.0, 0.0, 1.0]
            self.assert_stop(c, "nonfinite_value", inference=True)
            self.assertIn("[208]", c.console)

    def test_probability_tolerance(self):
        build = load_module().build_prediction
        logits = [2.0, 1.0, 0.0]
        good = self.softmax(logits)
        shift = 0.9e-5
        build(np, logits, [good[0] - shift, good[1] + shift, good[2]])
        # The second class differs from its reference value, zero, by exactly 1e-5.
        build(np, [0.0, -1000.0, -1000.0], [0.999995, 0.00001, 0.0])
        for bad in ([good[0] - 1.1e-5, good[1] + 1.1e-5, good[2]],
                    [good[1], good[0], good[2]],
                    [value + 0.5e-5 for value in good]):
            self.stops("prediction_values", build, np, logits, bad)
        self.stops("prediction_values", build, np, [0.0, 900.0, 0.0], [-1e-6, 1.0, 0.0])

    def test_model_output_shape_and_type(self):
        for dtype in (torch.float16, torch.float64):
            c = self.campaign()
            c.transformers.model.dtype = dtype
            c.transformers.model.logits = lambda ids, call: [0.0, 0.0, 1000.0]
            self.assert_stop(c, "prediction_values", inference=True)
        c = self.campaign()
        c.transformers.model.logits = lambda ids, call: [0.0, 1.0]
        self.assert_stop(c, "prediction_values", inference=True)

    def test_differences_between_passes_are_reported(self):
        c = self.campaign()
        # Call 283 is the first row of pass 2, call 284 the second row.
        special = {283: [0.0, 2.0, 0.0], 284: [1.25, 0.0, 0.0]}
        c.transformers.model.logits = lambda ids, call: special.get(call, [1.0, 0.0, 0.0])
        self.assertEqual(c.run(), 0, c.console)
        report = c.reports()[1]
        development = report["development"]
        self.assertEqual(development["identical_labels"], 281)
        self.assertEqual(development["identical_label_percent"], 28100 / 282)
        self.assertEqual(development["rows_with_identical_logits"], 280)
        self.assertEqual(development["max_abs_logit_difference"], 2.0)
        self.assertEqual(report["limitations"], ["label_mismatch_between_passes",
                                                 "unexpected_synthetic_label"])
        self.assertEqual([p["as_expected"] for p in report["synthetic_pairs"]],
                         [True, True, False, False, False, False])

    def test_ties_are_counted_and_expected_pairs_leave_no_limitation(self):
        c = self.campaign()
        pairs = [[1.0, 0.0, 0.0]] * 2 + [[0.0, 1.0, 0.0]] * 2 + [[0.0, 0.0, 1.0]] * 2
        c.transformers.model.logits = lambda ids, call: (
            pairs[call - 565] if call > 564 else
            [1.0, 1.0, 0.0] if call in (1, 2, 283) else [1.0, 0.0, 0.0])
        self.assertEqual(c.run(), 0, c.console)
        report = c.reports()[1]
        self.assertEqual(report["development"]["ties_pass_1"], 2)
        self.assertEqual(report["development"]["ties_pass_2"], 1)
        self.assertEqual(report["limitations"], [])


class Output(Base):
    def test_output_directory(self):
        c = self.campaign()
        existing = c.root.parent / "existing"
        existing.mkdir()
        (existing / "keep").write_bytes(b"x")
        for path in (existing, c.root / "out", c.root.parent / "none" / "out",
                     Path("relative_out")):
            with self.subTest(path=str(path)):
                self.assert_stop(c, "output_directory", output=path, tokenizer=False)
        self.assertEqual([p.name for p in existing.iterdir()], ["keep"])
        self.assertFalse((c.root / "out").exists())

    def test_interrupted_write_leaves_no_report(self):
        c = self.campaign()
        original = c.module.write_new

        def failing(path, data):
            if path.name == c.module.REPORT_FILE:
                raise KeyboardInterrupt
            original(path, data)
        c.module.write_new = failing
        self.assertEqual(c.run(), 2)
        self.assertEqual(c.console, "STOP: unexpected_error [KeyboardInterrupt]\n")
        self.assertEqual([p.name for p in c.output.iterdir()], [c.module.ENCODING_FILE])

    def test_console_failure_after_publication_is_not_a_stop(self):
        for error in (KeyboardInterrupt, OSError):
            for failing in (1, 2):
                with self.subTest(error=error.__name__, failing=failing):
                    c = self.campaign()
                    printed = []

                    def console(*values):
                        printed.append(" ".join(map(str, values)))
                        if len(printed) == failing:
                            raise error
                    c.module.print = console
                    self.assertEqual(c.run(), 0)
                    self.assertFalse([line for line in printed if "STOP" in line])
                    self.assertEqual(c.reports()[1]["status"], "passed")

    def test_write_is_exclusive_and_read_back(self):
        module = load_module()
        path = self.folder / "file"
        module.write_new(path, b"one")
        self.stops("report_write", module.write_new, path, b"two")
        self.assertEqual(path.read_bytes(), b"one")
        def unreadable(self):
            raise OSError(SECRET)
        for number, reader in enumerate((lambda self: b"other", unreadable)):
            path = self.folder / f"unverified{number}"
            with patch.object(Path, "read_bytes", reader):
                self.stops("report_write", module.write_new, path, b"data")
            self.assertFalse(path.exists())
            self.assertTrue(path.with_name(path.name + ".partial").exists())

    def test_library_message_is_not_printed(self):
        c = self.campaign()

        def failing(ids, call):
            raise ValueError(SECRET)
        c.transformers.model.logits = failing
        self.assert_stop(c, "unexpected_error", inference=True)
        self.assertIn("[ValueError]", c.console)


class Recorder(unittest.TextTestResult):
    subtests = 0

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        self.subtests += 1


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    frozen = load_module()
    for name, relative in (("table", frozen.TABLE), ("r23", frozen.R23),
                           ("pairs", frozen.PAIRS)):
        STUDY[name] = (args.project_root / relative).read_bytes()
        if sha(STUDY[name]) != frozen.SOURCES[relative]:
            raise SystemExit("STOP: frozen_artifact_identity " + name)
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules["__main__"])
    total = suite.countTestCases()
    result = unittest.TextTestRunner(resultclass=Recorder, verbosity=1).run(suite)
    passed = result.wasSuccessful() and not result.skipped and result.testsRun == total
    report = {
        "scope": "invented data and fake model; not a PC2 result",
        "status": "PASS" if passed else "FAIL",
        "tests_run": result.testsRun, "subtests_run": result.subtests,
        "sha256": {"module": sha(MODULE_BYTES), "tests": sha(Path(__file__).read_bytes()),
                   **{name: sha(raw) for name, raw in STUDY.items()}},
        "runtime": {"python": sys.version, "numpy": np.__version__,
                    "torch": str(torch.__version__), "platform": platform.platform()},
    }
    if args.report:
        with open(args.report, "xb") as handle:
            handle.write((json.dumps(report, sort_keys=True, indent=2) + "\n").encode())
    print(report["status"], result.testsRun, "tests,", result.subtests, "subtests")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
