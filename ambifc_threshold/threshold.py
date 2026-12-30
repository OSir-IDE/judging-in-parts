"""EXPLORATORY analysis (post hoc, 2026-12-30): threshold or discrimination? Uses only saved outputs of the two AmbiFC tests.

It was decided after seeing the results of all three tests, so it describes and suggests; it does not confirm. The rules below were written
before the measures were computed on real data, but the answer counts by class were already known.

  Decision studied: does the model assert a relation (entailment or contradiction) or not?
    hits         = share of true-relation pairs on which it asserts one, even if it picks the wrong one
    false alarms = share of neutral pairs on which it asserts one
  Main reading: "ambiguous" asserts no relation, like neutral.
  Second reading: does the model leave neutral? "ambiguous" counts as leaving it.
  An invalid answer is always an error. For z scores, rates are (n + 0.5) / (N + 1), which avoids 0% and 100%.

  Discrimination  d' = z(hits) - z(false alarms)           higher = separates the two kinds of pair better
  Threshold       c  = -(z(hits) + z(false alarms)) / 2    lower  = asserts relations more readily
  Intervals are 95%, not adjusted for multiple comparisons, from resampling Wikipedia pages. "not established" does not mean "equal".

  d' assumes two normal distributions with equal spread, which one point per condition cannot test. The reading on discrimination is "robust"
  only if it is the same with two other spreads (slopes 0.75 and 1.33) and with a measure without normal distributions (hits minus false alarms).

Usage: python -B threshold.py [AmbiFC data folder]
Needs the outputs of both AmbiFC tests and does not change them. Prints aggregates only, never texts or single rows. If results/results.json
exists, the new values are compared with it; otherwise it is written.
"""
import json
import sys
from pathlib import Path
from statistics import NormalDist

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "ambifc"))
import ambifc_common as c  # noqa: E402

H, Q, D = "H-matched", "Q-text", "D-matched"
TESTS = {"second_test": ("campaign", "ambifc", (H, D), {"D-H": (D, H)}),
         "third_test": ("fields/campaign", "ambifc_fields", (H, Q, D), {"D-H": (D, H), "Q-H": (Q, H), "D-Q": (D, Q)})}
READINGS = {"asserts_relation": False, "leaves_neutral": True}
ANSWERS = (*c.CLASSES, "ambiguous", "invalid")
RELATIONS = ("entailment", "contradiction")
SLOPES = (0.75, 1.33)
MEASURES = ("discrimination", "threshold", "slope_0.75", "slope_1.33", "hits_minus_false_alarms")
REPLICATES, SEED = 20_000, 20261230
_z = np.vectorize(NormalDist().inv_cdf, otypes=[float])


def load(folder, sub, public, conditions):
    """Classes, pages and answers; checks that they are those behind the published results."""
    campaign = folder / sub
    published = json.loads((REPO / public / "results/results.json").read_text(encoding="utf-8"))
    manifest = json.loads((REPO / public / "results/sample_manifest.json").read_text(encoding="utf-8"))
    outputs, gold_file = campaign / "test_outputs.jsonl", campaign / "test_gold.json"
    c.require(outputs.is_file() and gold_file.is_file(), f"test files missing in {sub}")
    c.require(c.file_sha256(outputs) == published["outputs_sha256"], "the outputs are not the published ones")
    c.require(c.file_sha256(gold_file) == manifest["test_gold_sha256"], "the gold labels are not those of the sample")
    rows = json.loads(gold_file.read_text(encoding="utf-8"))
    gold, pages, given = np.array([r["gold"] for r in rows]), [r["page"] for r in rows], {}
    for r in c.read_jsonl(outputs.read_bytes())[1:]:
        p = r["parse"]
        given.setdefault((r["model"], r["condition"]), {})[r["row_id"]] = p["label"] if p["prediction_valid"] else "invalid"
    c.require(set(given) == {(m, k) for m in c.MODELS for k in conditions}
              and all(sorted(v) == list(range(len(rows))) for v in given.values()), "missing outputs")
    answers = {k: np.array([v[i] for i in range(len(rows))]) for k, v in given.items()}
    for (m, k), x in answers.items():
        want = (published["models"][m]["descriptive"][k]["answers_by_class"] if "models" in published
                else published["answers_by_class"][m][k])
        c.require(all(int((x[gold == g] == a).sum()) == want[g][a] for g in c.CLASSES for a in ANSWERS),
                  "the counts do not match the published ones")
    return gold, pages, answers


def asserted(answers, related, leaves_neutral):
    """1 where the answer counts as positive. An invalid answer is an error in both classes."""
    yes = answers != "neutral" if leaves_neutral else np.isin(answers, RELATIONS)
    return np.where(answers == "invalid", ~related, yes).astype(float)


def measures(hits, n_related, alarms, n_neutral):
    """The five MEASURES, in order, from counts."""
    zh, zf = _z((hits + 0.5) / (n_related + 1)), _z((alarms + 0.5) / (n_neutral + 1))
    return np.stack([zh - zf, -(zh + zf) / 2, *(zh - b * zf for b in SLOPES), hits / n_related - alarms / n_neutral])


def reading(low, high):
    return "lower" if high < -1e-12 else "higher" if low > 1e-12 else "not established"


def analyse(gold, pages, answers, conditions, contrasts, leaves_neutral, replicates=REPLICATES):
    related = gold != "neutral"
    order = [(m, k) for m in c.MODELS for k in conditions]
    x = np.stack([asserted(answers[k], related, leaves_neutral) for k in order], axis=1)
    names = {p: i for i, p in enumerate(sorted(set(pages)))}
    index, n, k = np.array([names[p] for p in pages]), len(names), len(order)
    data = np.concatenate([x * related[:, None], x * ~related[:, None], related[:, None], ~related[:, None]], axis=1).astype(float)
    total = np.zeros((n, data.shape[1]))
    np.add.at(total, index, data)

    def compute(sums):
        return measures(sums[:, :k], sums[:, [2 * k]], sums[:, k:2 * k], sums[:, [2 * k + 1]])

    point = compute(total.sum(axis=0, keepdims=True))[:, 0]
    rng = np.random.Generator(np.random.PCG64(SEED))
    drawn = np.concatenate([compute(rng.multinomial(n, np.full(n, 1 / n), size=1000).astype(float) @ total)
                            for _ in range(replicates // 1000)], axis=1)
    result = {}
    for m in c.MODELS:
        entry = result[m] = {"conditions": {}, "contrasts": {}}
        for cond in conditions:
            j = order.index((m, cond))
            said = np.isin(answers[m, cond], RELATIONS) & related
            entry["conditions"][cond] = {
                "hits": float(x[related, j].mean()), "false_alarms": float(x[~related, j].mean()),
                "d_prime": float(point[0, j]), "c": float(point[1, j]),
                "right_relation": float((answers[m, cond][said] == gold[said]).mean()) if said.any() else None}
        for name, (a, b) in contrasts.items():
            i, j = order.index((m, a)), order.index((m, b))
            r = {}
            for q, measure in enumerate(MEASURES):
                bounds = [float(v) for v in np.quantile(drawn[q][:, i] - drawn[q][:, j], [0.025, 0.975])]
                r[measure] = {"difference": float(point[q, i] - point[q, j]), "interval": bounds, "reading": reading(*bounds)}
            r["robust"] = len({r[q]["reading"] for q in MEASURES if q != "threshold"}) == 1
            entry["contrasts"][name] = r
    return result


def refnli(aggregate):
    """Estimates only, from the published counts: without single answers there are no intervals."""
    result = {}
    for e in aggregate["models"]:
        entry = result[e["model_id"]] = {}
        for k, b in zip(aggregate["class_orders"]["llm_conditions"], e["baseline_comparison"]):
            if k not in (H, D):
                continue
            t = b["llm_pb"]
            m = {g: dict(zip(t["prediction_order"], r)) for g, r in zip(t["gold_order"], t["matrix"])}
            for name, leaves_neutral in READINGS.items():
                def count(gold, related):
                    return sum(n * asserted(np.array([a]), np.array([related]), leaves_neutral)[0] for a, n in m[gold].items())
                hits, alarms = sum(count(g, True) for g in RELATIONS), count("neutral", False)
                n_related, n_neutral = sum(sum(m[g].values()) for g in RELATIONS), sum(m["neutral"].values())
                v = measures(np.array(hits), n_related, np.array(alarms), n_neutral)
                entry.setdefault(name, {})[k] = {"hits": hits / n_related, "false_alarms": alarms / n_neutral,
                                                 "d_prime": float(v[0]), "c": float(v[1])}
    return result


def show(result):
    for m, e in result.items():
        for k, v in e["conditions"].items():
            right = "-" if v["right_relation"] is None else f"{v['right_relation']:.1%}"
            print(f"  {m:<25}{k:<11} hits {v['hits']:.1%}  false alarms {v['false_alarms']:.1%}  d' {v['d_prime']:.2f}"
                  f"  c {v['c']:.2f}  right relation {right}")
    for m, e in result.items():
        for name, v in e["contrasts"].items():
            def text(r):
                return f"{r['difference']:+.2f} [{r['interval'][0]:+.2f}, {r['interval'][1]:+.2f}] {r['reading']}"
            print(f"  {m:<25}{name}  discrimination {text(v['discrimination']):<41} threshold {text(v['threshold']):<41}"
                  f" {'robust' if v['robust'] else 'NOT robust'}")


def same(a, b):
    """Equal structure and texts; numbers equal up to rounding error."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(map(same, a, b))
    if isinstance(a, float) and isinstance(b, float):
        return abs(a - b) < 1e-9
    return a == b


def main():
    c.require(len(sys.argv) <= 2, "usage: threshold.py [AmbiFC data folder]")
    folder = c.ask_folder(sys.argv[1] if len(sys.argv) == 2 else None)
    print("EXPLORATORY, POST HOC. Unadjusted 95% intervals.")
    result = {"exploratory": True, "replicates": REPLICATES, "seed": SEED}
    for test, (sub, public, conditions, contrasts) in TESTS.items():
        data = load(folder, sub, public, conditions)
        result[test] = {}
        for name, leaves_neutral in READINGS.items():
            result[test][name] = analyse(*data, conditions, contrasts, leaves_neutral)
            print(f"\n=== {test}, {name}")
            show(result[test][name])
    result["refnli_estimates_only"] = refnli(json.loads((REPO / "audit/c1_test_aggregate_results_v1.json").read_text(encoding="utf-8")))
    path = HERE / "results/results.json"
    if path.is_file():
        print("\nSame as the published results:", "yes" if same(result, json.loads(path.read_text(encoding="utf-8"))) else "NO")
    else:
        path.parent.mkdir(exist_ok=True)
        c.write_new(path, c.pretty(result))
        print("\nWritten: results/results.json (aggregates only)")


if __name__ == "__main__":
    sys.exit(c.main_guard(main))
