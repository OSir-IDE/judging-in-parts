"""Tests of intervals.py on invented data. No dataset or saved output is read."""
import builtins
import contextlib
import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

import intervals as s

sys.path.insert(0, str(s.REPO / "ambifc"))
import ambifc_analyse as published  # noqa: E402

rng = np.random.default_rng(3)
CL4, CL3 = s.ANSWERS[:4], ("entailment", "contradiction", "neutral")


def invented(gold, right, choices):
    return np.where(rng.random(len(gold)) < right, gold, rng.choice(choices, len(gold)))


def refuses(f, *a):
    try:
        f(*a)
    except s.Stop:
        return
    raise AssertionError("change not detected")


# 1. RefNLI: comparison with a direct recalculation, replicate by replicate
n, g = 861, 114
groups = np.concatenate([np.arange(g), rng.integers(0, g, n - g)])
gold = rng.choice(CL4, n, p=[.12, .78, .06, .04])
answers = {(m, c): invented(gold, .7 if c == s.H else .55, s.ANSWERS) for m in s.MODELS for c in (s.H, s.D)}
matrix = rng.integers(0, g, (400, g)).astype(np.uint16)
r = s.ratios(gold, groups, answers, s.refnli_measures, s.refnli_weights(matrix, g))
rows_of = [np.flatnonzero(groups == i) for i in range(g)]
for m in s.MODELS:
    h, d = answers[m, s.H], answers[m, s.D]
    for i in range(0, 400, 40):
        k = np.concatenate([rows_of[j] for j in matrix[i]])
        o, a, b = gold[k], h[k], d[k]
        q = lambda x, e: np.isin(x[o == "neutral"], e).mean()
        amb, rel = (q(b, e) - q(a, e) for e in (["ambiguous"], ["entailment", "contradiction"]))
        u = lambda x: np.where(x == "ambiguous", "neutral", x)
        want = {"neutral": q(b, ["neutral"]) - q(a, ["neutral"]), "ambiguous": amb, "relation": rel, "ambiguous_minus_relation": amb - rel,
                "merged_accuracy": (u(b) == u(o)).mean() - (u(a) == u(o)).mean(), "_accuracy": (b == o).mean() - (a == o).mean()}
        assert all(abs(r[m, x][1][i] - v) < 1e-12 for x, v in want.items())
print("OK RefNLI: equal to the direct recalculation")


def published_refnli():
    return {m: {"conditions": [{"condition": c, "confusion_all": [[int(((gold == a) & (answers[m, c] == b)).sum())
                for b in s.ANSWERS] for a in CL4]} for c in (s.H, s.D)],
                "primary": {"delta_all": {"value": r[m, "_accuracy"][0]}},
                "inference": {"estimands": {"delta_all": {"unadjusted": {"bounds": s.bounds(r[m, "_accuracy"][1])}}}}}
            for m in s.MODELS}


p = published_refnli()
e1 = s.refnli(gold, groups, answers, p, matrix)
p[s.MODELS[2]]["inference"]["estimands"]["delta_all"]["unadjusted"]["bounds"][0] += 1e-6
refuses(s.refnli, gold, groups, answers, p, matrix)
p = published_refnli(); p[s.MODELS[0]]["conditions"][0]["confusion_all"][1][1] += 1
refuses(s.refnli, gold, groups, answers, p, matrix)
# the published result file has the keys the script uses
real = s.read_json(s.REPO / "audit/c1_test_aggregate_results_v1.json")
for m in real["models"]:
    assert len(s.published_interval(m)) == 2 and isinstance(m["primary"]["delta_all"]["value"], float)
    assert [len(m["conditions"][2]["confusion_all"])] + [len(x) for x in m["conditions"][2]["confusion_all"]] == [4, 5, 5, 5, 5]
assert tuple(real["class_orders"]["four_labels"]) == CL4
print("OK RefNLI: different counts or intervals are refused; keys of the published file are right")

# 2. AmbiFC: the published analysis, on invented data, must be reproduced
gold3 = np.array(sorted(CL3 * 300))
page = rng.integers(0, 700, 900)
answers3 = {(m, c): invented(gold3, .75 if c == s.H else .65, s.ANSWERS) for m in s.MODELS for c in (s.H, s.D)}
rows = [{"row_id": i, "gold": str(a), "page": f"p{b:03d}"} for i, (a, b) in enumerate(zip(gold3, page))]
records = [{"model": m, "condition": c, "row_id": i, "generated": "SECRET",
           "parse": {"label": None if x == "invalid" else str(x), "prediction_valid": bool(x != "invalid"),
                     "d_rule_evaluable": False, "d_rule_valid": False}} for (m, c), v in answers3.items() for i, x in enumerate(v)]
official = published.analyse(rows, records, 3000)
pages = np.unique(page, return_inverse=True)[1]
e2 = s.ambifc(gold3, pages, answers3, official["models"], 3000)
for m in s.MODELS:
    assert abs(e2[m]["neutral"]["difference"] - (official["models"][m]["descriptive"][s.D]["recall"]["neutral"]
                                                 - official["models"][m]["descriptive"][s.H]["recall"]["neutral"])) < 1e-12
print("OK AmbiFC: same interval as the published analysis")

# 3. full run with invented files
with tempfile.TemporaryDirectory() as t:
    t = Path(t)
    s.REPO = t / "repo"
    campaign, data = t / "saved", t / "data"
    for x in (s.REPO / "audit", s.REPO / "protocol", s.REPO / "ambifc/results", campaign / "segments/a", data / "campaign"):
        x.mkdir(parents=True)
    log = "".join(json.dumps({"payload": {"model_id": m, "condition": c, "row_id": 2 * i, "raw_generated_text": "SECRET", "parse":
                  {"label": None if x == "invalid" else str(x), "prediction_valid": bool(x != "invalid")}}}) + "\n"
                  for (m, c), v in answers.items() for i, x in enumerate(v)).encode()
    (campaign / "segments/a/records.jsonl").write_bytes(log)
    (s.REPO / "audit/c1_test_output_manifest_v1.json").write_text(json.dumps(
        {"inventory": [{"path": "segments/a/records.jsonl", "sha256": s.sha256(log)}]}))
    head = "row_id,group_id,split,label,source,exact_record_hash\n"
    body = "".join(f"{2 * i},SECRET{groups[i]},test,{gold[i]},x,y\n{2 * i + 1},dev,dev,neutral,x,y\n" for i in range(n))
    (t / "split.csv").write_bytes((head + body).encode())
    s.SPLIT_SHA256 = s.sha256((head + body).encode())
    (s.REPO / "audit/c1_test_aggregate_results_v1.json").write_text(json.dumps(
        {"models": [{"model_id": m, **v} for m, v in published_refnli().items()]}))
    np.save(s.REPO / "protocol/j10_bootstrap_component_indices_v1.npy", matrix)
    s.MATRIX_SHA256 = s.sha256((s.REPO / "protocol/j10_bootstrap_component_indices_v1.npy").read_bytes())
    gold_raw = json.dumps(rows).encode(); outputs = ("{}\n" + "".join(json.dumps(x) + "\n" for x in records)).encode()
    (data / "campaign/test_gold.json").write_bytes(gold_raw); (data / "campaign/test_outputs.jsonl").write_bytes(outputs)
    (s.REPO / "ambifc/results/results.json").write_text(json.dumps({**official, "outputs_sha256": s.sha256(outputs)}))
    (s.REPO / "ambifc/results/sample_manifest.json").write_text(json.dumps({"test_gold_sha256": s.sha256(gold_raw)}))
    original = s.ambifc
    s.ambifc = lambda *a: original(*a, 3000)
    builtins.input = lambda _: f'"{t / "split.csv"}"'
    s.HERE = t
    sys.argv = ["x", str(campaign), str(data)]
    s.main()
    text = (t / "results/results.json").read_text(encoding="utf-8")
    saved = json.loads(text)
    assert "SECRET" not in text and str(t) not in text and saved["refnli"] == e1 and saved["ambifc_second_test"] == e2
    for shift, answer in ((0, "yes"), (1e-6, "NO")):            # a second run compares with the saved values
        saved["refnli"][s.MODELS[0]]["neutral"]["interval"][0] += shift
        (t / "results/results.json").write_text(json.dumps(saved), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()) as out:
            s.main()
        assert out.getvalue().rstrip().endswith("Same as the published results: " + answer)
    (campaign / "segments/a/records.jsonl").write_bytes(log + b"\n")
    refuses(s.load_refnli, campaign, t / "split.csv")
    (data / "campaign/test_outputs.jsonl").write_bytes(outputs + b"\n")
    refuses(s.load_ambifc, data)
p = subprocess.run([sys.executable, "-B", str(Path(__file__).with_name("intervals.py"))], capture_output=True, text=True)
assert p.returncode == 1 and p.stderr.startswith("STOP")
print("\nOK full run, no text or path saved, changed files refused. ALL TESTS PASSED")
