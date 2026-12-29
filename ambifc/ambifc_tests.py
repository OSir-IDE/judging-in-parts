"""Tests of the AmbiFC scripts on invented rows. No model is loaded.

Usage: python -B ambifc_tests.py                 fast tests with an invented tokenizer
       python -B ambifc_tests.py --tokenizers    also the four real tokenizers from the local cache, without weights
"""
import contextlib
import io
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

import ambifc_analyse
import ambifc_common as c
import ambifc_run
import ambifc_sample

REAL = "--tokenizers" in sys.argv
RAW = {gold: raw for raw, gold in c.GOLD.items()}
SECRET = "Zanzibar"


def row(number, label, page, **changes):
    value = {"claim": f"{SECRET} claim {number}", "claim_id": number, "wiki_page": f"p{page}",
             "wiki_passage": f"p{page}:0:{number}", "entity": f"Page {page}", "section": "",
             "labels": {"passage": RAW.get(label, label)},
             "sentences": {"0": f"{SECRET} first {number}.", "1": "", "10": "last.", "2": "second."}}
    return value | changes


class FakeFrozen(c.Frozen):
    """Real prompts and parser, invented tokenizer (one token per character)."""
    limit = 10 ** 6

    def prompt(self, model, condition, value):
        text = self.r.substitute_prompt(self.templates[condition], value)
        return c.sha256(text.encode()), [ord(x) for x in text], len(text) <= self.limit

    def load(self, model):
        self.model = model
        return model, None, {}

    def decode(self, model, condition, generated):
        text = "".join(map(chr, generated))
        return ({"raw_generated_text": text, "finish_reason": "eos"},
                self.r.parse_output(condition, text, self.state.truth_lookup))


def answer(condition, label):
    if condition == "H-matched":
        return json.dumps({"assessment": "Short.", "label": label})
    relation = {"entailment": "supports", "contradiction": "contradicts"}.get(label, "neither")
    return json.dumps({"reference_status": "determinate", "relation_if_reference_is_determinate": relation,
                       "relevant_under_some_plausible_resolution": "not_applicable", "label": label})


FAKE_TORCH = types.SimpleNamespace(cuda=types.SimpleNamespace(
    reset_peak_memory_stats=lambda: None, max_memory_reserved=lambda: 2 ** 30, empty_cache=lambda: None,
    get_device_properties=lambda _: types.SimpleNamespace(total_memory=2 ** 33)))


class Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frozen = FakeFrozen()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.campaign = self.folder / "campaign"

    def files(self, size=8):
        number, sets = 0, {}
        for name, start in (("test.certain.jsonl", 0), ("dev.certain.jsonl", 100), (c.FORMAT_SOURCE, 1000)):
            rows = []
            for label in c.CLASSES:
                for page in range(start, start + (25 if start == 1000 else size)):
                    for _ in range(2):
                        number += 1
                        rows.append(row(number, label, page))
            sets[name] = rows
            (self.folder / name).write_bytes(("\n".join(map(json.dumps, rows)) + "\n").encode())
        return {name: c.file_sha256(self.folder / name) for name in c.SOURCES}

    def sample(self, per_class=10):
        sources = self.files()
        with contextlib.redirect_stdout(io.StringIO()) as output:
            ambifc_sample.run(self.folder, self.frozen, sources, per_class)
        self.assertNotIn(SECRET, output.getvalue())

    def generator(self, choose, fail_after=None):
        """`choose(condition, row_id, gold)` gives the text; the gold is only known to this invented model."""
        calls = []
        lookup = {}
        for mode in ("test", "format"):
            for value in c.read_jsonl((self.campaign / f"{mode}_inputs.jsonl").read_bytes()):
                for condition in c.CONDITIONS:
                    lookup[tuple(self.frozen.prompt("", condition, value)[1])] = (mode, condition, value["row_id"])
        gold = [g["gold"] for g in json.loads((self.campaign / "test_gold.json").read_text())]

        def generate(_torch, _model, _config, ids):
            if fail_after is not None and len(calls) == fail_after:
                raise KeyboardInterrupt
            calls.append(1)
            if tuple(ids) not in lookup:                     # the memory check
                return [1]
            mode, condition, number = lookup[tuple(ids)]
            return list(map(ord, choose(condition, number, gold[number] if mode == "test" else "neutral")))
        generate.calls = calls
        return generate

    def go(self, mode, generate):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            report = ambifc_run.run(mode, self.folder, self.frozen, FAKE_TORCH, generate)
        self.assertNotIn(SECRET, output.getvalue())
        return report

    # Sampling

    def test_premise(self):
        self.assertEqual(c.premise(row(1, "neutral", 5)),
                         f"Wikipedia page: Page 5.\n{SECRET} first 1. second. last.")
        self.assertIn("Page 5. Section: Life.\n", c.premise(row(1, "neutral", 5, section="Life")))

    def test_eligible(self):
        rows = [row(1, "neutral", 1), row(1, "neutral", 1), row(2, "strange", 1), row(3, "neutral", 1, claim=" "),
                row(4, "neutral", 1, sentences={"0": " "}), row(5, "entailment", 2)]
        self.assertEqual({r["claim_id"] for r in c.eligible(rows)}, {"1", "5"})
        self.assertEqual(c.eligible(rows), c.eligible(rows[::-1]))

    def test_draw(self):
        rows = c.eligible([row(n, "neutral", n // 3) for n in range(30)])
        chosen, too_long = c.draw(rows, 5, lambda r: r is not rows[0])
        self.assertEqual(len({r["page"] for r in chosen}), 5)
        self.assertEqual(too_long, 1)
        self.assertNotIn(rows[0], chosen)
        with self.assertRaises(c.Stop):
            c.draw(rows, 11, lambda r: True)

    def test_sample(self):
        self.sample()
        gold = json.loads((self.campaign / "test_gold.json").read_text())
        for label in c.CLASSES:
            pages = [g["page"] for g in gold if g["gold"] == label]
            self.assertEqual((len(pages), len(set(pages))), (10, 10))
        self.assertNotIn("gold", (self.campaign / "test_inputs.jsonl").read_text())
        with self.assertRaises(c.Stop):                      # drawn only once
            ambifc_sample.run(self.folder, self.frozen, {}, 10)

    def test_format_rows_avoid_test_and_dev_pages(self):
        sources = self.files()
        path = self.folder / c.FORMAT_SOURCE
        shared = [row(5000 + n, "neutral", n % 8) for n in range(200)]      # pages 0-7 are in the test file
        path.write_bytes(path.read_bytes() + ("\n".join(map(json.dumps, shared)) + "\n").encode())
        with contextlib.redirect_stdout(io.StringIO()):
            ambifc_sample.run(self.folder, self.frozen, sources, 10)
        rows = c.read_jsonl((self.campaign / "format_inputs.jsonl").read_bytes())
        self.assertEqual(len(rows), c.FORMAT_ROWS)
        for value in rows:
            self.assertGreaterEqual(int(value["premise"].split("Page ")[1].split(".")[0]), 1000)
        manifest = json.loads((self.campaign / "sample_manifest.json").read_text())
        self.assertEqual(manifest["train_rows_excluded_shared_page"], 200)

    def test_changed_source_stops(self):
        sources = self.files()
        (self.folder / "dev.certain.jsonl").write_bytes(b"{}\n")
        with self.assertRaises(c.Stop):
            ambifc_sample.run(self.folder, self.frozen, sources, 10)

    # Execution

    def test_test_needs_format_check(self):
        self.sample()
        with self.assertRaises(c.Stop):
            self.go("test", self.generator(lambda *_: ""))

    def test_format_threshold(self):
        for invalid, passed in ((1, True), (2, False)):
            with self.subTest(invalid=invalid):
                self.setUp()
                self.sample()
                report = self.go("format", self.generator(
                    lambda k, n, _: "broken" if k == "D-matched" and n < invalid else answer(k, "neutral")))
                self.assertEqual(report["passed"], passed)
                if not passed:
                    with self.assertRaises(c.Stop):
                        self.go("test", self.generator(lambda *_: ""))

    def complete(self, choose):
        self.sample()
        self.go("format", self.generator(lambda k, *_: answer(k, "neutral")))
        self.go("test", self.generator(choose))

    def test_resume_after_interruption(self):
        choose = lambda k, n, gold: answer(k, gold)
        self.sample()
        self.go("format", self.generator(lambda k, *_: answer(k, "neutral")))
        with self.assertRaises(KeyboardInterrupt):
            self.go("test", self.generator(choose, 75))
        path = self.campaign / "test_outputs.jsonl"
        with open(path, "ab") as handle:
            handle.write(b'{"model": "half')                 # a line cut by a power loss
        generate = self.generator(choose)
        self.go("test", generate)
        self.assertEqual(len(generate.calls), 240 - 75)
        self.assertEqual(len(path.read_bytes().splitlines()), 241)
        with self.assertRaises(c.Stop):                      # one run only
            self.go("test", generate)

    def test_changed_output_stops(self):
        self.sample()
        self.go("format", self.generator(lambda k, *_: answer(k, "neutral")))
        with self.assertRaises(KeyboardInterrupt):
            self.go("test", self.generator(lambda k, n, g: answer(k, "neutral"), 5))
        path = self.campaign / "test_outputs.jsonl"
        lines = path.read_text().split("\n")
        saved = json.loads(lines[1])
        saved["parse"]["label"] = "entailment"
        lines[1] = json.dumps(saved)
        path.write_text("\n".join(lines), newline="\n")
        with self.assertRaises(c.Stop):
            self.go("test", self.generator(lambda *_: ""))

    # Analysis

    def test_whole_analysis(self):
        # H: always right. D: neutral rows answered "ambiguous", one entailment row in two invalid.
        def choose(condition, number, gold):
            if condition == "H-matched":
                return answer(condition, gold)
            if gold == "neutral":
                return answer(condition, "ambiguous")
            return "broken" if gold == "entailment" and number % 2 else answer(condition, gold)
        self.complete(choose)
        with contextlib.redirect_stdout(io.StringIO()) as output:
            result = ambifc_analyse.run(self.folder, self.frozen, replicates=2000)
        self.assertNotIn(SECRET, output.getvalue())
        gold = json.loads((self.campaign / "test_gold.json").read_text())
        broken = sum(g["gold"] == "entailment" and g["row_id"] % 2 for g in gold)
        entry = result["models"][c.MODELS[0]]
        self.assertAlmostEqual(entry["primary"]["accuracy_H"], 1)
        self.assertAlmostEqual(entry["primary"]["difference"], -(10 + broken) / 30)
        self.assertAlmostEqual(entry["sensitivity"]["difference"], -broken / 30)
        self.assertEqual(entry["primary"]["reading"], "D-matched less accurate")
        counts = entry["descriptive"]
        self.assertEqual(counts["correct_only_H"], 10 + broken)
        self.assertEqual(counts["d_rule_invalid"], broken)
        self.assertEqual(counts["D-matched"]["answers_by_class"]["neutral"]["ambiguous"], 10)
        self.assertEqual(sum(sum(v.values()) for v in counts["D-matched"]["answers_by_class"].values()), 30)
        with self.assertRaises(c.Stop):                      # one analysis only
            ambifc_analyse.run(self.folder, self.frozen)

    def test_equal_answers_give_no_difference(self):
        self.complete(lambda k, n, g: answer(k, "neutral"))
        with contextlib.redirect_stdout(io.StringIO()):
            result = ambifc_analyse.run(self.folder, self.frozen, replicates=500)
        for entry in result["models"].values():
            self.assertEqual(entry["primary"]["interval"], [0, 0])
            self.assertEqual(entry["primary"]["reading"], "no difference established")

    def test_bootstrap_against_direct_resampling(self):
        rng = np.random.default_rng(1)
        gold = np.repeat(c.CLASSES, 60)
        pages = np.concatenate([rng.permutation(90)[:60] for _ in c.CLASSES])
        scores = (rng.random((180, 1)) < 0.6).astype(float)
        fast = ambifc_analyse.bootstrap(gold, pages, scores, 20000)[:, 0]
        rows_of = {p: np.flatnonzero(pages == p) for p in set(pages)}
        names, slow = np.array(sorted(rows_of)), []
        for _ in range(4000):
            index = np.concatenate([rows_of[p] for p in rng.choice(names, len(names))])
            slow.append(np.mean([scores[index][gold[index] == k].mean() for k in c.CLASSES]))
        self.assertAlmostEqual(fast.mean(), np.mean(slow), delta=0.004)
        self.assertAlmostEqual(fast.std(), np.std(slow), delta=0.003)

    def test_reading(self):
        self.assertEqual(ambifc_analyse.reading([-0.2, -0.1]), "D-matched less accurate")
        self.assertEqual(ambifc_analyse.reading([0.1, 0.2]), "D-matched more accurate")
        self.assertEqual(ambifc_analyse.reading([-0.1, 0]), "no difference established")

    def test_errors_do_not_print_texts(self):
        def fail():
            raise ValueError(SECRET)
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(c.main_guard(fail), 2)
        self.assertNotIn(SECRET, output.getvalue())

    @unittest.skipUnless(REAL, "needs the local tokenizers")
    def test_real_tokenizers(self):
        frozen = c.Frozen()
        value = {"row_id": 0, "hypothesis": "The mayor resigned in May.",
                 "premise": "Wikipedia page: Invented Town.\n" + "The mayor resigned in May. " * 200}
        for model in c.MODELS:
            for condition in c.CONDITIONS:
                _, ids, fit = frozen.prompt(model, condition, value)
                self.assertTrue(fit)
                self.assertGreater(len(ids), 1000)
                tokenizer, _, eos = frozen.tokenizer(model)
                text = answer(condition, "neutral")
                generated = tokenizer(text, add_special_tokens=False)["input_ids"] + [eos[-1]]
                _, parsed = frozen.decode(model, condition, generated)
                self.assertEqual((parsed["label"], parsed["schema_compliant"]), ("neutral", True))


if __name__ == "__main__":
    sys.argv = [a for a in sys.argv if a != "--tokenizers"]
    unittest.main()
