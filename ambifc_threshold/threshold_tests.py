"""Checks of threshold.py on invented answers with a known truth. Reads no real outputs."""
import json
import tempfile
from pathlib import Path

import numpy as np

import threshold as t

c = t.c
CONDITIONS = (t.H, t.Q, t.D)
CONTRASTS = t.TESTS["third_test"][3]


def invented(rng, parameters, related=300, neutral=900, ambiguous=0.0):
    """parameters[condition] = (d', c). The conditions share part of the score of each pair."""
    gold = np.array(["entailment"] * (related // 2) + ["contradiction"] * (related - related // 2) + ["neutral"] * neutral)
    true, n, answers = gold != "neutral", related + neutral, {}
    for m in c.MODELS:
        base = rng.normal(size=n)
        for k, (d, cut) in parameters.items():
            x = np.sqrt(.6) * base + np.sqrt(.4) * rng.normal(size=n) + np.where(true, d / 2, -d / 2)
            r = np.where(x > cut, np.where(true, gold, "entailment"), "neutral").astype("<U13")
            r[(r == "neutral") & (rng.random(n) < ambiguous)] = "ambiguous"
            answers[m, k] = r
    return gold, [f"p{i}" for i in range(n)], answers


def check_measures():
    v = t.measures(np.array(840.), 1000, np.array(160.), 1000)
    assert abs(v[0] - 1.99) < .02 and abs(v[1]) < 1e-9 and abs(v[4] - .68) < 1e-9
    x, yes, no = np.array(["entailment", "neutral", "ambiguous", "invalid"]), np.ones(4, bool), np.zeros(4, bool)
    assert t.asserted(x, yes, False).tolist() == [1, 0, 0, 0] and t.asserted(x, no, False).tolist() == [1, 0, 0, 1]
    assert t.asserted(x, yes, True).tolist() == [1, 0, 1, 0] and t.asserted(x, no, True).tolist() == [1, 0, 1, 1]


def check_known_truth(rng):
    same = (2.0, .5)
    for name, last, want in (("threshold only", (2.0, .1), ("not established", "lower")),
                             ("discrimination only", (1.4, .5), ("lower", "not established")),
                             ("no effect", same, ("not established", "not established"))):
        right = 0
        for _ in range(25):
            e = t.analyse(*invented(rng, {t.H: same, t.Q: same, t.D: last}), CONDITIONS, CONTRASTS, False, replicates=1000)
            right += sum((v["discrimination"]["reading"], v["threshold"]["reading"]) == want
                         for v in (e[m]["contrasts"]["D-H"] for m in c.MODELS))
        print(f"  {name}: expected reading in {right}/100")
        assert right >= 80


def check_files(rng):
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        t.REPO, data = folder / "repo", folder / "data"
        for sub, public, conditions, contrasts in t.TESTS.values():
            gold, pages, answers = invented(rng, {k: (2, .3) for k in conditions}, 60, 60, .1)
            answers[c.MODELS[0], t.D][0] = "invalid"
            campaign, results = data / sub, t.REPO / public / "results"
            campaign.mkdir(parents=True)
            results.mkdir(parents=True)
            (campaign / "test_gold.json").write_text(json.dumps(
                [{"row_id": i, "gold": g, "page": p} for i, (g, p) in enumerate(zip(gold.tolist(), pages))]))
            lines = [{"header": 1}] + [{"model": m, "condition": k, "row_id": i, "generated": "SECRET", "parse":
                                        {"label": None if a == "invalid" else a, "prediction_valid": a != "invalid"}}
                                       for (m, k), r in answers.items() for i, a in enumerate(r.tolist())]
            (campaign / "test_outputs.jsonl").write_text("\n".join(map(json.dumps, lines)), newline="\n")
            counts = {m: {k: {g: {a: int((answers[m, k][gold == g] == a).sum()) for a in t.ANSWERS} for g in c.CLASSES}
                          for k in conditions} for m in c.MODELS}
            published = {"outputs_sha256": c.file_sha256(campaign / "test_outputs.jsonl")}
            published |= ({"models": {m: {"descriptive": {k: {"answers_by_class": counts[m][k]} for k in conditions}} for m in counts}}
                          if public == "ambifc" else {"answers_by_class": counts})
            (results / "results.json").write_text(json.dumps(published))
            (results / "sample_manifest.json").write_text(json.dumps({"test_gold_sha256": c.file_sha256(campaign / "test_gold.json")}))
            loaded = t.load(data, sub, public, conditions)
            first = t.analyse(*loaded, conditions, contrasts, False, 1000)
            assert "SECRET" not in json.dumps(first) and t.same(first, t.analyse(*loaded, conditions, contrasts, False, 1000))
            with open(campaign / "test_outputs.jsonl", "a") as handle:
                handle.write("\n")
            try:
                t.load(data, sub, public, conditions)
            except c.Stop:
                continue
            raise AssertionError("a changed file was accepted")


if __name__ == "__main__":
    generator = np.random.default_rng(1)
    for check, arguments in ((check_measures, ()), (check_known_truth, (generator,)), (check_files, (generator,))):
        check(*arguments)
        print("OK", check.__name__)
