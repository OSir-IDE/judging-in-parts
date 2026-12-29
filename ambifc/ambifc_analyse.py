"""Prespecified analysis of the AmbiFC test (protocol section 4). Prints and saves aggregates only.

Usage: python -B ambifc_analyse.py [data folder]
"""
import json
import sys

import numpy as np

import ambifc_common as c
from ambifc_run import make_header, read_outputs, load_inputs, rebuild

REPLICATES, SEED, ALPHA = 50_000, 20260928, 0.05
LABELS = ("entailment", "contradiction", "neutral", "ambiguous")


def bootstrap(gold, pages, scores, replicates=REPLICATES, seed=SEED, batch=1000):
    """Replicates of the mean class recall for each column of `scores` (rows x columns, 0/1), resampling pages."""
    names = sorted(set(pages))
    position = {name: number for number, name in enumerate(names)}
    counts = np.zeros((len(names), 3))
    hits = np.zeros((len(names), 3, scores.shape[1]))
    for label, page, values in zip(gold, pages, scores):
        counts[position[page], c.CLASSES.index(label)] += 1
        hits[position[page], c.CLASSES.index(label)] += values
    rng = np.random.Generator(np.random.PCG64(seed))
    chance, parts, total = np.full(len(names), 1 / len(names)), [], 0
    while total < replicates:
        weights = rng.multinomial(len(names), chance, size=batch).astype(float)
        sizes = weights @ counts
        keep = (sizes > 0).all(axis=1)                 # a replicate without some class is drawn again
        sums = np.einsum("rp,pkc->rkc", weights[keep], hits, optimize=True)
        parts.append((sums / sizes[keep][:, :, None]).mean(axis=1))
        total += int(keep.sum())
    return np.concatenate(parts)[:replicates]


def interval(values, comparisons):
    tail = ALPHA / (2 * comparisons)
    low, high = (float(v) for v in np.quantile(values, [tail, 1 - tail], method="linear"))
    return [low, high]


def reading(bounds):
    if bounds[1] < -1e-12:
        return "D-matched less accurate"
    if bounds[0] > 1e-12:
        return "D-matched more accurate"
    return "no difference established"


def analyse(gold_rows, records, replicates=REPLICATES):
    gold = [row["gold"] for row in gold_rows]
    pages = [row["page"] for row in gold_rows]
    truth, n = np.array(gold), len(gold)
    answers, rule = {}, {}
    for record in records:
        key, parsed = (record["model"], record["condition"]), record["parse"]
        answers.setdefault(key, [None] * n)[record["row_id"]] = parsed["label"] if parsed["prediction_valid"] else "invalid"
        if record["condition"] == "D-matched":
            valid = parsed["d_rule_evaluable"] and parsed["d_rule_valid"]
            rule.setdefault(record["model"], [None] * n)[record["row_id"]] = parsed["d_rule"] if valid else "invalid"
    answers = {key: np.array(value) for key, value in answers.items()}

    columns = {}
    for model in c.MODELS:
        for condition in c.CONDITIONS:
            given = answers[model, condition]
            columns[model, condition, "primary"] = given == truth
            columns[model, condition, "sensitivity"] = np.where(given == "ambiguous", "neutral", given) == truth
    order = list(columns)
    replicated = bootstrap(gold, pages, np.stack([columns[key] for key in order], axis=1).astype(float), replicates)

    result = {"rows": n, "rows_per_class": {label: int((truth == label).sum()) for label in c.CLASSES},
              "pages": len(set(pages)), "replicates": replicates, "seed": SEED,
              "interval_level": 1 - ALPHA / len(c.MODELS), "always_one_label_accuracy": 1 / 3, "models": {}}
    for model in c.MODELS:
        entry = result["models"][model] = {}
        for kind in ("primary", "sensitivity"):
            h, d = columns[model, "H-matched", kind], columns[model, "D-matched", kind]
            values = (replicated[:, order.index((model, "D-matched", kind))]
                      - replicated[:, order.index((model, "H-matched", kind))])
            bounds = interval(values, len(c.MODELS))
            entry[kind] = {"accuracy_H": float(h.mean()), "accuracy_D": float(d.mean()),
                           "difference": float(d.mean() - h.mean()), "interval": bounds, "reading": reading(bounds)}
        entry["same_reading"] = entry["primary"]["reading"] == entry["sensitivity"]["reading"]
        h, d = (columns[model, condition, "primary"] for condition in c.CONDITIONS)
        entry["descriptive"] = {
            "correct_in_both": int((h & d).sum()), "correct_only_H": int((h & ~d).sum()),
            "correct_only_D": int((~h & d).sum()), "wrong_in_both": int((~h & ~d).sum()),
            "label_changed": int((answers[model, "H-matched"] != answers[model, "D-matched"]).sum()),
            "d_rule_accuracy": float((np.array(rule[model]) == truth).mean()),
            "d_rule_invalid": int((np.array(rule[model]) == "invalid").sum())}
        for condition in c.CONDITIONS:
            given = answers[model, condition]
            entry["descriptive"][condition] = {
                "recall": {label: float((given[truth == label] == label).mean()) for label in c.CLASSES},
                "answers_by_class": {label: {answer: int((given[truth == label] == answer).sum())
                                             for answer in (*LABELS, "invalid")} for label in c.CLASSES}}
    return result


def show(result):
    print(f"\n{result['rows']} rows, {result['pages']} pages. Always giving one label scores 33.3%.")
    for kind, title in (("primary", "PRIMARY: ambiguous counts as an error"),
                        ("sensitivity", "SENSITIVITY: ambiguous read as neutral")):
        print(f"\n{title}\n{'model':<26}{'H':>7}{'D':>7}{'D-H':>8}   98.75% interval     reading")
        for model, entry in result["models"].items():
            e = entry[kind]
            print(f"{model:<26}{e['accuracy_H']:>7.1%}{e['accuracy_D']:>7.1%}{100 * e['difference']:>+8.1f}"
                  f"   [{100 * e['interval'][0]:+.1f}, {100 * e['interval'][1]:+.1f}]".ljust(72) + e["reading"])


def main():
    folder = c.ask_folder(sys.argv[1] if len(sys.argv) > 1 else None)
    run(folder, c.Frozen())


def run(folder, frozen, replicates=REPLICATES):
    campaign = folder / "campaign"
    c.require((campaign / "test_report.json").is_file(), "the test run is not complete")
    c.require(not (campaign / "results.json").exists(), "the analysis was already run: see results.json")
    manifest, rows = load_inputs("test", campaign)
    report = json.loads((campaign / "test_report.json").read_text(encoding="utf-8"))
    outputs = campaign / "test_outputs.jsonl"
    c.require(c.file_sha256(outputs) == report["outputs_sha256"], "the outputs changed after the run")
    records = read_outputs(outputs, make_header("test", campaign))
    plan = [(model, condition, row) for model in c.MODELS for condition in c.CONDITIONS for row in rows]
    c.require([(r["model"], r["condition"], r["row_id"]) for r in records]
              == [(m, k, row["row_id"]) for m, k, row in plan], "missing or unexpected outputs")
    for record, (model, condition, row) in zip(records, plan):
        c.require(rebuild(frozen, model, condition, row, record["generated"]) == record, "a saved row changed")
    raw = (campaign / "test_gold.json").read_bytes()
    c.require(c.sha256(raw) == manifest["test_gold_sha256"], "the gold labels changed after sampling")
    gold = json.loads(raw)
    c.require([row["row_id"] for row in gold] == list(range(len(rows))), "unexpected gold rows")
    result = analyse(gold, records, replicates)
    result |= {"outputs_sha256": report["outputs_sha256"], "manifest_sha256": c.file_sha256(campaign / "sample_manifest.json"),
               "analysis_sha256": c.file_sha256(__file__)}
    c.write_new(campaign / "results.json", c.pretty(result))
    show(result)
    return result


if __name__ == "__main__":
    sys.exit(c.main_guard(main))
