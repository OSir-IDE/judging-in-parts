"""Tests of fields.py on invented rows. No model is loaded.

Usage: python -B fields_tests.py                 fast tests with an invented tokenizer
       python -B fields_tests.py --tokenizers    also the four real tokenizers from the local cache, without weights
"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

REAL = "--tokenizers" in sys.argv
sys.argv = [a for a in sys.argv if a != "--tokenizers"]

import fields as f  # noqa: E402
from ambifc_tests import FAKE_TORCH, SECRET, FakeFrozen, answer, row  # noqa: E402

c, r = f.c, f.r
SIZES = {"neutral": 12, "contradiction": 4, "entailment": 4}


class Fake(f.Frozen, FakeFrozen):
    """Real prompts and parser, invented tokenizer (one token per character)."""
    prompt, load = FakeFrozen.prompt, FakeFrozen.load

    def decode(self, model, condition, generated):
        return FakeFrozen.decode(self, model, f.H if condition == f.Q else condition, generated)


def say(condition, label):
    return answer(f.H if condition == f.Q else condition, label)


class Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frozen = Fake()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.campaign = self.folder / "fields" / "campaign"

    def quiet(self, function, *args, **kwargs):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            result = function(*args, **kwargs)
        self.assertNotIn(SECRET, output.getvalue())
        return result

    def sample(self):
        """60 pages, each with one row per class. Pages 0-9 were used by the first test, page 10 by its format check."""
        rows = [row(3 * page + k, label, page) for page in range(60) for k, label in enumerate(c.CLASSES)]
        sources = {}
        for number, name in enumerate(f.SOURCES):
            (self.folder / name).write_bytes(("\n".join(map(json.dumps, rows[number::3])) + "\n").encode())
            sources[name] = c.file_sha256(self.folder / name)
        first = self.folder / "campaign"
        first.mkdir()
        (first / "test_gold.json").write_text(json.dumps([{"page": f"p{page}"} for page in range(10)]))
        used = next(x for x in c.eligible(rows) if x["page"] == "p10")
        (first / "format_inputs.jsonl").write_text(json.dumps({k: used[k] for k in ("hypothesis", "premise")}) + "\n")
        manifest = {"test_gold_sha256": c.file_sha256(first / "test_gold.json"),
                    "format_inputs_sha256": c.file_sha256(first / "format_inputs.jsonl")}
        self.quiet(f.sample, self.folder, self.frozen, sources, SIZES, manifest)
        return sources, manifest

    def generator(self, choose, fail_after=None):
        lookup, calls = {}, []
        for mode in ("test", "format"):
            for value in c.read_jsonl((self.campaign / f"{mode}_inputs.jsonl").read_bytes()):
                for condition in f.CONDITIONS:
                    lookup[tuple(self.frozen.prompt("", condition, value)[1])] = (mode, condition, value["row_id"])
        gold = [g["gold"] for g in json.loads((self.campaign / "test_gold.json").read_text())]

        def generate(_torch, _model, _config, ids):
            if len(calls) == fail_after:
                raise KeyboardInterrupt
            calls.append(1)
            if tuple(ids) not in lookup:                     # the memory check
                return [1]
            mode, condition, number = lookup[tuple(ids)]
            return list(map(ord, choose(condition, number, gold[number] if mode == "test" else "neutral")))
        generate.calls = calls
        return generate

    def go(self, mode, generate):
        return self.quiet(r.run, mode, self.folder / "fields", self.frozen, FAKE_TORCH, generate)

    def test_prompt(self):
        old, new, structured = (self.frozen.templates[k] for k in f.CONDITIONS)
        self.assertEqual(len({old, new, structured}), 3)
        start = old.index("Before assigning the final label")
        self.assertEqual(new[:start], old[:start])
        end = old[old.index("Premise:\n{premise}"):]
        self.assertTrue(new.endswith(end))
        self.assertIn("answer the questions that apply", new)
        for name in ("reference_status", "relation_if_reference", "not_applicable"):
            self.assertNotIn(name, new)
        self.assertEqual((new.count("{premise}"), new.count("{hypothesis}")), (1, 1))

    def test_sample(self):
        sources, manifest = self.sample()
        gold = json.loads((self.campaign / "test_gold.json").read_text())
        for label, size in SIZES.items():
            pages = [g["page"] for g in gold if g["gold"] == label]
            self.assertEqual((len(pages), len(set(pages))), (size, size))
        pages = {g["page"] for g in gold}
        self.assertFalse(pages & {f"p{n}" for n in range(11)})
        for value in c.read_jsonl((self.campaign / "format_inputs.jsonl").read_bytes()):
            page = "p" + value["premise"].split("Page ")[1].split(".")[0]
            self.assertNotIn(page, pages | {f"p{n}" for n in range(11)})
        self.assertNotIn("gold", (self.campaign / "test_inputs.jsonl").read_text())
        with self.assertRaises(c.Stop):                      # drawn only once
            self.quiet(f.sample, self.folder, self.frozen, sources, SIZES, manifest)

    def test_changed_first_campaign_stops(self):
        with self.assertRaises(c.Stop):
            self.sample_with_changed_first_campaign()

    def sample_with_changed_first_campaign(self):
        sources, manifest = self.sample()
        self.campaign.rename(self.folder / "old")
        self.quiet(f.sample, self.folder, self.frozen, sources, SIZES, manifest | {"test_gold_sha256": "0"})

    def test_whole_experiment(self):
        """Invented effects: questions lose 3 of 12 neutral rows to entailment, fields 3 more to ambiguous."""
        self.sample()
        f.same_code(self.folder)
        with self.assertRaises(c.Stop):                      # the format check comes first
            self.go("test", self.generator(lambda *_: ""))
        self.go("format", self.generator(lambda k, *_: say(k, "neutral")))
        gold = json.loads((self.campaign / "test_gold.json").read_text())
        neutral = [g["row_id"] for g in gold if g["gold"] == "neutral"]

        def choose(condition, number, label):
            if condition != f.H and number in neutral[:3]:
                return say(condition, "entailment")
            if condition == f.D and number in neutral[3:6]:
                return say(condition, "ambiguous")
            return say(condition, label)
        with self.assertRaises(KeyboardInterrupt):
            self.go("test", self.generator(choose, 100))
        generate = self.generator(choose)
        self.go("test", generate)
        self.assertEqual(len(generate.calls), 20 * 3 * 4 - 100)
        result = self.quiet(f.analyse, self.folder, self.frozen, 4000)
        for model in c.MODELS:
            strict, loose, other = (result[k][model] for k in (
                "neutral_recall", "neutral_recall_ambiguous_as_neutral", "other_classes_recall"))
            self.assertAlmostEqual(strict["questions"]["difference"], -0.25)
            self.assertAlmostEqual(strict["fields"]["difference"], -0.25)
            self.assertAlmostEqual(strict["full"]["difference"], -0.5)
            self.assertAlmostEqual(loose["fields"]["difference"], 0)
            self.assertEqual(loose["fields"]["reading"], "not established")
            self.assertAlmostEqual(strict["fields"]["level"], 0.99375)
            self.assertAlmostEqual(strict["full"]["level"], 0.95)
            self.assertAlmostEqual(loose["questions"]["level"], 0.99375)
            self.assertAlmostEqual(other["questions"]["level"], 0.95)
            self.assertEqual(other["recall"], dict.fromkeys(f.CONDITIONS, 1.0))
        with self.assertRaises(c.Stop):                      # one analysis only
            self.quiet(f.analyse, self.folder, self.frozen)

    def test_common_explanation(self):
        def part(readings):
            return {m: {"questions": {"reading": x}, "fields": {"reading": "above zero"}} for m, x in zip(c.MODELS, readings)}
        self.assertEqual(f.common(part(["below zero"] * 3 + ["not established"])), ["questions"])
        self.assertEqual(f.common(part(["below zero"] * 2 + ["not established"] * 2)), [])

    def test_bootstrap_against_direct_resampling(self):
        rng = np.random.default_rng(1)
        pages = rng.integers(0, 60, 150).tolist()
        values = (rng.random((150, 1)) < 0.6).astype(float)
        fast = f.bootstrap(values, pages, 20000)[:, 0]
        rows_of = {p: np.flatnonzero(np.array(pages) == p) for p in set(pages)}
        names = sorted(rows_of)
        slow = [values[np.concatenate([rows_of[p] for p in rng.choice(names, len(names))])].mean() for _ in range(5000)]
        self.assertAlmostEqual(fast.mean(), np.mean(slow), delta=0.004)
        self.assertAlmostEqual(fast.std(), np.std(slow), delta=0.003)

    def test_changed_code_stops(self):
        self.sample()
        path = self.campaign / "sample_manifest.json"
        path.write_text(path.read_text().replace('"fields.py": "', '"fields.py": "0'))
        with self.assertRaises(c.Stop):
            f.same_code(self.folder)

    @unittest.skipUnless(REAL, "needs the local tokenizers")
    def test_real_tokenizers(self):
        frozen = f.Frozen()
        value = {"row_id": 0, "hypothesis": "The mayor resigned in May.",
                 "premise": "Wikipedia page: Invented Town.\n" + "The mayor resigned in May. " * 200}
        for model in c.MODELS:
            for condition in f.CONDITIONS:
                _, ids, fit = frozen.prompt(model, condition, value)
                self.assertTrue(fit)
                tokenizer, _, eos = frozen.tokenizer(model)
                generated = tokenizer(say(condition, "neutral"), add_special_tokens=False)["input_ids"] + [eos[-1]]
                _, parsed = frozen.decode(model, condition, generated)
                self.assertEqual((parsed["label"], parsed["schema_compliant"]), ("neutral", True))


if __name__ == "__main__":
    unittest.main()
