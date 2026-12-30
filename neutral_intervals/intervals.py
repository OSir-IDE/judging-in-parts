"""POST HOC intervals (2026-12-30) for statements of the article that so far rested on counts alone. No model is run.

They were decided after seeing every result, including the point estimates: the intervals show how uncertain the estimates are and confirm no
hypothesis. The measures were fixed before the intervals were computed. All are differences, D-matched minus H-matched:

  RefNLI (861 rows)
    neutral                    share of neutral rows labelled neutral (recall)
    ambiguous                  share of neutral rows labelled ambiguous
    relation                   share of neutral rows labelled entailment or contradiction
    ambiguous_minus_relation   above zero = the net loss goes more to ambiguous than to a relation
    merged_accuracy            accuracy with neutral and ambiguous counted as one class, in the gold labels and in the answers
  AmbiFC, second test (900 rows)
    neutral, ambiguous and relation as above; neutral_or_ambiguous reads ambiguous as neutral

Intervals are 95% percentile intervals, not adjusted for multiple comparisons, with the resampling of the published results (components for
RefNLI, Wikipedia pages for AmbiFC, 50,000 replicates). "not established" does not mean "equal".
Check: the published counts and accuracy intervals must be reproduced, otherwise the script stops.

Usage: python -B intervals.py <RefNLI campaign folder> <AmbiFC data folder>
Needs the saved outputs of both tests, which are not published, and asks for the RefNLI split file. It changes none of them. Prints
aggregates only. If results/results.json exists, the new values are compared with it; otherwise it is written.
"""
import csv
import hashlib
import io
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
MODELS = ("qwen2.5_7b_instruct", "llama3.1_8b_instruct", "gemma2_9b_it", "mistral_7b_instruct_v0.3")
H, D = "H-matched", "D-matched"
SPLIT_SHA256 = "06eaf1493e42f2fa9ff5dd36959ef30842cd3426ccd82e21b633edd9289cbfb2"
MATRIX_SHA256 = "ed81d1d4b2a55055ac7d44c978a241deb9f1f38cbc846fba745c31b293bd6918"
ANSWERS = ("ambiguous", "neutral", "contradiction", "entailment", "invalid")
RELATIONS = ["entailment", "contradiction"]
CLASSES = ("entailment", "contradiction", "neutral")
REPLICATES = 50_000


class Stop(Exception):
    pass


def require(condition, message):
    if not condition:
        raise Stop(message)


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def label(parse):
    return parse["label"] if parse["prediction_valid"] else "invalid"


# --- Loading -----------------------------------------------------------------

def load_refnli(campaign, split):
    """Gold labels, components and H/D answers, identical to those behind the published results."""
    published = read_json(REPO / "audit/c1_test_aggregate_results_v1.json")
    inventory = read_json(REPO / "audit/c1_test_output_manifest_v1.json")["inventory"]
    raw = Path(split).read_bytes()
    require(sha256(raw) == SPLIT_SHA256, "the split file is not the one used in the study")
    table = list(csv.DictReader(io.StringIO(raw.decode("utf-8"), newline="")))
    test = sorted((int(r["row_id"]), r["group_id"], r["label"]) for r in table if r["split"] == "test")
    position = {r[0]: i for i, r in enumerate(test)}
    answers = {(m, c): np.full(len(test), "", dtype="<U13") for m in MODELS for c in (H, D)}
    for item in inventory:
        if not item["path"].endswith("/records.jsonl"):
            continue
        raw = (Path(campaign) / item["path"]).read_bytes()
        require(sha256(raw) == item["sha256"], "the RefNLI outputs are not those of the test")
        for line in raw.split(b"\n"):
            if not line:
                continue
            p = json.loads(line)["payload"]
            if (p["model_id"], p["condition"]) in answers:
                answers[p["model_id"], p["condition"]][position[p["row_id"]]] = label(p["parse"])
    require(all((x != "").all() for x in answers.values()), "missing RefNLI outputs")
    groups = {g: i for i, g in enumerate(dict.fromkeys(r[1] for r in test))}
    return (np.array([r[2] for r in test]), np.array([groups[r[1]] for r in test]), answers,
            {m["model_id"]: m for m in published["models"]})


def load_ambifc(folder):
    campaign, public = Path(folder) / "campaign", REPO / "ambifc/results"
    published = read_json(public / "results.json")
    gold_raw, outputs = (campaign / "test_gold.json").read_bytes(), (campaign / "test_outputs.jsonl").read_bytes()
    require(sha256(outputs) == published["outputs_sha256"], "the AmbiFC outputs are not the published ones")
    require(sha256(gold_raw) == read_json(public / "sample_manifest.json")["test_gold_sha256"], "different AmbiFC gold labels")
    rows = json.loads(gold_raw)
    require([r["row_id"] for r in rows] == list(range(len(rows))), "unexpected AmbiFC rows")
    pages = {p: i for i, p in enumerate(sorted({r["page"] for r in rows}))}
    answers = {(m, c): np.full(len(rows), "", dtype="<U13") for m in MODELS for c in (H, D)}
    for line in [x for x in outputs.split(b"\n") if x][1:]:
        r = json.loads(line)
        answers[r["model"], r["condition"]][r["row_id"]] = label(r["parse"])
    require(all((x != "").all() for x in answers.values()), "missing AmbiFC outputs")
    return np.array([r["gold"] for r in rows]), np.array([pages[r["page"]] for r in rows]), answers, published["models"]


# --- Computation -------------------------------------------------------------

def by_group(values, groups):
    total = np.zeros((int(groups.max()) + 1, values.shape[1]))
    np.add.at(total, groups, values)
    return total


def refnli_weights(matrix, n):
    """How often each component is drawn, from the frozen index matrix of the study."""
    require(matrix.shape[1] == n and int(matrix.max()) < n, "unexpected resampling matrix")
    for start in range(0, len(matrix), 5000):
        block = matrix[start:start + 5000].astype(np.int64)
        offsets = np.arange(len(block))[:, None] * n
        yield np.bincount((block + offsets).ravel(), minlength=len(block) * n).reshape(len(block), n).astype(float)


def ambifc_weights(classes, replicates, seed=20260928):
    """As in ambifc_analyse.bootstrap: a replicate without some class is drawn again."""
    n, done, rng = len(classes), 0, np.random.Generator(np.random.PCG64(seed))
    while done < replicates:
        w = rng.multinomial(n, np.full(n, 1 / n), size=1000).astype(float)
        w = w[((w @ classes) > 0).all(axis=1)][:replicates - done]
        done += len(w)
        yield w


def ratios(gold, groups, answers, measures, weights):
    """measures(gold, h, d) -> {name: (value per row, rows in the denominator)}. Returns estimate and replicates per (model, name)."""
    names, num, den = [], [], []
    for m in MODELS:
        for name, (x, base) in measures(gold, answers[m, H], answers[m, D]).items():
            names.append((m, name)); num.append(np.where(base, x, 0.0)); den.append(base.astype(float))
    num, den = by_group(np.stack(num, 1), groups), by_group(np.stack(den, 1), groups)
    estimate, parts = num.sum(0) / den.sum(0), []
    for w in weights:
        below = w @ den
        require((below > 0).all(), "a replicate has no row of the class needed")
        parts.append((w @ num) / below)
    replicates = np.concatenate(parts)
    return {k: (float(estimate[i]), replicates[:, i]) for i, k in enumerate(names)}


def share(h, d, labels):
    return np.isin(d, labels).astype(float) - np.isin(h, labels).astype(float)


def merge(x):
    return np.where(x == "ambiguous", "neutral", x)


def correct(gold, h, d):
    return (d == gold).astype(float) - (h == gold).astype(float)


def refnli_measures(gold, h, d):
    neutral, every = gold == "neutral", np.ones(len(gold), bool)
    relation, ambiguous = share(h, d, RELATIONS), share(h, d, ["ambiguous"])
    return {"neutral": (share(h, d, ["neutral"]), neutral), "ambiguous": (ambiguous, neutral), "relation": (relation, neutral),
            "ambiguous_minus_relation": (ambiguous - relation, neutral),
            "merged_accuracy": (correct(merge(gold), merge(h), merge(d)), every), "_accuracy": (correct(gold, h, d), every)}


def ambifc_measures(gold, h, d):
    neutral = gold == "neutral"
    return {"neutral": (share(h, d, ["neutral"]), neutral), "neutral_or_ambiguous": (share(h, d, ["neutral", "ambiguous"]), neutral),
            "ambiguous": (share(h, d, ["ambiguous"]), neutral), "relation": (share(h, d, RELATIONS), neutral),
            **{f"_{k}": (correct(gold, h, d), gold == k) for k in CLASSES}}


def bounds(values, tail=0.025):
    return [float(v) for v in np.quantile(values, [tail, 1 - tail], method="linear")]


def reading(b):
    return "lower" if b[1] < -1e-12 else "higher" if b[0] > 1e-12 else "not established"


def summarise(computed):
    result = {m: {} for m in MODELS}
    for (m, name), (estimate, replicates) in computed.items():
        if not name.startswith("_"):
            b = bounds(replicates)
            result[m][name] = {"difference": estimate, "interval": b, "reading": reading(b)}
    return result


def close(a, b, tolerance=1e-9):
    return np.allclose(np.array(a, float), np.array(b, float), rtol=0, atol=tolerance)


def published_interval(model):
    return model["inference"]["estimands"]["delta_all"]["unadjusted"]["bounds"]


def refnli(gold, groups, answers, published, matrix):
    for m in MODELS:
        for c in published[m]["conditions"]:
            if c["condition"] in (H, D):
                x = answers[m, c["condition"]]
                counts = [[int(((gold == g) & (x == a)).sum()) for a in ANSWERS] for g in ANSWERS[:4]]
                require(counts == c["confusion_all"], "the RefNLI counts do not match the published ones")
    computed = ratios(gold, groups, answers, refnli_measures, refnli_weights(matrix, int(groups.max()) + 1))
    for m in MODELS:
        estimate, replicates = computed[m, "_accuracy"]
        require(close(estimate, published[m]["primary"]["delta_all"]["value"])
                and close(bounds(replicates), published_interval(published[m])), "the published RefNLI interval is not reproduced")
    return summarise(computed)


def ambifc(gold, groups, answers, published, replicates=REPLICATES):
    for m in MODELS:
        for c in (H, D):
            want = published[m]["descriptive"][c]["answers_by_class"]
            require(all(int(((gold == g) & (answers[m, c] == a)).sum()) == n for g, v in want.items() for a, n in v.items()),
                    "the AmbiFC counts do not match the published ones")
    classes = by_group(np.stack([gold == k for k in CLASSES], 1).astype(float), groups)
    computed = ratios(gold, groups, answers, ambifc_measures, ambifc_weights(classes, replicates))
    for m in MODELS:
        mean = sum(computed[m, f"_{k}"][1] for k in CLASSES) / 3
        require(close(bounds(mean, 0.05 / 8), published[m]["primary"]["interval"]), "the published AmbiFC interval is not reproduced")
    return summarise(computed)


def same(a, b):
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return isinstance(b, list) and len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return close(a, b) if isinstance(a, float) else a == b


def show(title, result):
    print(f"\n{title}\nD-matched minus H-matched, percentage points, unadjusted 95%")
    for m, items in result.items():
        print(m)
        for name, v in items.items():
            a, b = v["interval"]
            print(f"   {name:<25}{100 * v['difference']:>+7.1f}   [{100 * a:+.1f}, {100 * b:+.1f}]".ljust(58) + v["reading"])


def main():
    require(len(sys.argv) == 3, "usage: intervals.py <RefNLI campaign folder> <AmbiFC data folder>")
    split = input("Path of the RefNLI split CSV: ").strip().strip('"')
    require(Path(split).is_file(), "split file not found")
    raw = (REPO / "protocol/j10_bootstrap_component_indices_v1.npy").read_bytes()
    require(sha256(raw) == MATRIX_SHA256, "different resampling matrix")
    result = {"post_hoc": True, "contrast": "D-matched minus H-matched", "interval_level": 0.95, "replicates": REPLICATES,
              "refnli": refnli(*load_refnli(sys.argv[1], split), np.load(io.BytesIO(raw), allow_pickle=False)),
              "ambifc_second_test": ambifc(*load_ambifc(sys.argv[2]))}
    print("\nPOST HOC. Published counts and accuracy intervals reproduced.")
    show("RefNLI", result["refnli"])
    show("AmbiFC, second test", result["ambifc_second_test"])
    path = HERE / "results/results.json"
    if path.is_file():
        print("\nSame as the published results:", "yes" if same(result, read_json(path)) else "NO")
    else:
        path.parent.mkdir(exist_ok=True)
        with open(path, "x", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(result, indent=2) + "\n")
        print("\nWritten: results/results.json (aggregates only)")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Stop as stop:
        sys.exit(f"STOP: {stop}")
    except Exception as error:      # never paths or file content in the message
        sys.exit(f"UNEXPECTED ERROR: {type(error).__name__}")
