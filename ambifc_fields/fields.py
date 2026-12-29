"""Questions or fields? Last experiment of the study, on unused AmbiFC pages. See PROTOCOL.md.

Usage: python -B fields.py sample|format|test|analyse [AmbiFC data folder]
Reads the campaign of the first AmbiFC test to exclude its pages. Writes only to <data folder>/fields/campaign/.
Prints counts and aggregates, never texts.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ambifc"))

import numpy as np  # noqa: E402

import ambifc_common as c  # noqa: E402
import ambifc_run as r  # noqa: E402
import ambifc_sample as s  # noqa: E402

CODE = {"ambifc_common.py": "46272022da3920282a4f1ade99b0c53f8d1d142a23cc80da59318de53d727c24",
        "ambifc_run.py": "83f30e885118e0fe559a3040d5b095678445ef53fa2c74c9acdfcd61c734a8e8", "ambifc_sample.py": "090cd1d76e4d733bccf81150ec1e1670446b580e22b6a738077d7595b073ef96"}
SOURCES = {**c.SOURCES, "train.certain.jsonl": "8c12dba3a8ddb332cbfbce3e0e31a2296e44bbab09ab1c8ec3214c08c686a078"}
FIRST_TEST = c.ROOT / "ambifc/results/sample_manifest.json"
H, Q, D = CONDITIONS = ("H-matched", "Q-text", "D-matched")
SIZES = {"neutral": 900, "contradiction": 150, "entailment": 150}
SALT = "judging-in-parts-ambifc-fields-v1"
CONTRASTS = {"questions": (Q, H), "fields": (D, Q), "full": (D, H)}
PRIMARY = ("questions", "fields")
REPLICATES, SEED = 50_000, 20260928


class Frozen(c.Frozen):
    """The frozen RefNLI components, plus the Q-text prompt."""

    def __init__(self):
        c.CONDITIONS = (H, D)                          # conditions with a frozen template
        super().__init__()
        old = (c.ROOT / "protocol/h_matched_instruction_v1.txt").read_text(encoding="utf-8").strip()
        new = (HERE / "q_text_instruction.txt").read_text(encoding="utf-8").strip()
        c.require(self.templates[H].count(old) == 1, "unexpected H-matched template")
        self.templates[Q] = self.templates[H].replace(old, new)
        c.CONDITIONS, c.SALT = CONDITIONS, SALT        # used by the shared sampling and run code

    def decode(self, model_id, condition, generated):
        return super().decode(model_id, H if condition == Q else condition, generated)    # same output format


def identity():
    """Hashes of the code and prompt; they must not change between sampling and analysis."""
    folder = HERE.parent / "ambifc"
    c.require(all(c.file_sha256(folder / name) == value for name, value in CODE.items()), "the shared code changed")
    return {name: c.file_sha256(HERE / name) for name in ("fields.py", "q_text_instruction.txt")}


def sample(folder, frozen, sources=None, sizes=None, first_manifest=None):
    sources, sizes = SOURCES if sources is None else sources, SIZES if sizes is None else sizes
    campaign = folder / "fields" / "campaign"
    c.require(not campaign.exists(), "the campaign folder already exists: the sample is drawn only once")
    rows = []
    for name, expected in sources.items():
        c.require((folder / name).is_file(), f"missing file: {name}")
        raw = (folder / name).read_bytes()
        c.require(c.sha256(raw) == expected, f"unexpected content: {name}")
        rows += c.read_jsonl(raw)
    pool = c.eligible(rows)

    first = first_manifest or json.loads(FIRST_TEST.read_text(encoding="utf-8"))
    raw = {name: (folder / "campaign" / file).read_bytes()
           for name, file in (("test_gold", "test_gold.json"), ("format_inputs", "format_inputs.jsonl"))}
    c.require(all(c.sha256(value) == first[f"{name}_sha256"] for name, value in raw.items()), "the first campaign changed")
    texts = {(row["hypothesis"], row["premise"]) for row in c.read_jsonl(raw["format_inputs"])}
    format_pages = {row["page"] for row in pool if (row["hypothesis"], row["premise"]) in texts}
    c.require(len(format_pages) == len(texts), "pages of the first format check not found")
    used = {row["page"] for row in json.loads(raw["test_gold"])} | format_pages
    free = [row for row in pool if row["page"] not in used]
    available = {label: len({row["page"] for row in free if row["gold"] == label}) for label in sizes}
    print("Unused pages per class:", available)

    longest = {model: 0 for model in c.MODELS}

    def fits(row):
        found = {model: [frozen.prompt(model, condition, {"row_id": -1, **row}) for condition in CONDITIONS]
                 for model in c.MODELS}
        if not all(fit for results in found.values() for _, _, fit in results):
            return False
        for model, results in found.items():
            longest[model] = max(longest[model], *(len(ids) for _, ids, _ in results))
        return True

    chosen, too_long = [], {}
    for label, size in sizes.items():
        part, too_long[label] = c.draw([row for row in free if row["gold"] == label], size, fits)
        chosen += part
    chosen.sort(key=lambda row: row["order"])
    test_longest, pages = dict(longest), {row["page"] for row in chosen}
    format_rows, _ = c.draw([row for row in free if row["page"] not in pages], c.FORMAT_ROWS, fits)

    test_text, format_text = s.inputs(chosen), s.inputs(format_rows)
    gold = c.pretty([{"row_id": number, "gold": row["gold"], "page": row["page"], "claim_id": row["claim_id"],
                      "wiki_passage": row["wiki_passage"]} for number, row in enumerate(chosen)])
    manifest = {"source_sha256": sources, "identity": identity(), "shared_code_sha256": CODE, "salt": SALT,
                "rows_per_class": sizes, "unused_pages_per_class": available, "pages_excluded": len(used),
                "test_rows": len(chosen), "format_rows": len(format_rows), "distinct_pages": len(pages),
                "rows_not_fitting": too_long, "longest_test_prompt_tokens": test_longest,
                "test_inputs_sha256": c.sha256(test_text.encode()), "test_gold_sha256": c.sha256(gold.encode()),
                "format_inputs_sha256": c.sha256(format_text.encode())}
    campaign.mkdir(parents=True)
    for name, text in (("test_inputs.jsonl", test_text), ("test_gold.json", gold), ("format_inputs.jsonl", format_text),
                       ("sample_manifest.json", c.pretty(manifest))):
        c.write_new(campaign / name, text)
    print("Sample drawn.\n" + c.pretty(manifest))


def same_code(folder):
    path = folder / "fields" / "campaign" / "sample_manifest.json"
    c.require(path.is_file(), "draw the sample first")
    c.require(json.loads(path.read_text(encoding="utf-8"))["identity"] == identity(), "the code or prompt changed after sampling")


# --- Analysis (protocol section 4) ------------------------------------------

def bootstrap(values, pages, replicates, batch=1000):
    """Replicates of the column means of `values` (rows x columns), resampling pages."""
    names = {page: number for number, page in enumerate(sorted(set(pages)))}
    index = np.array([names[page] for page in pages])
    size = np.bincount(index).astype(float)
    total = np.zeros((len(names), values.shape[1]))
    np.add.at(total, index, values)
    rng, parts = np.random.Generator(np.random.PCG64(SEED)), []
    for start in range(0, replicates, batch):
        weights = rng.multinomial(len(names), np.full(len(names), 1 / len(names)),
                                  size=min(batch, replicates - start)).astype(float)
        parts.append((weights @ total) / (weights @ size)[:, None])
    return np.concatenate(parts)


def reading(bounds):
    return "below zero" if bounds[1] < -1e-12 else "above zero" if bounds[0] > 1e-12 else "not established"


def estimate(labels, gold, pages, classes, as_neutral, replicates):
    """All three differences in recall over `classes`, for each model."""
    keep = np.isin(gold, classes)
    order = [(model, condition) for model in c.MODELS for condition in CONDITIONS]
    columns = []
    for key in order:
        given = labels[key][keep]
        columns.append((np.where(given == "ambiguous", "neutral", given) if as_neutral else given) == gold[keep])
    values = np.stack(columns, axis=1).astype(float)
    drawn, result = bootstrap(values, [p for p, k in zip(pages, keep) if k], replicates), {}
    for model in c.MODELS:
        entry = result[model] = {"recall": {k: float(values[:, order.index((model, k))].mean()) for k in CONDITIONS}}
        for name, (a, b) in CONTRASTS.items():
            i, j = order.index((model, a)), order.index((model, b))
            primary = tuple(classes) == ("neutral",) and name in PRIMARY
            tail = 0.05 / (2 * (len(PRIMARY) * len(c.MODELS) if primary else 1))
            bounds = [float(x) for x in np.quantile(drawn[:, i] - drawn[:, j], [tail, 1 - tail], method="linear")]
            entry[name] = {"difference": float(values[:, i].mean() - values[:, j].mean()), "level": 1 - 2 * tail,
                           "interval": bounds, "reading": reading(bounds)}
    return result


def common(part):
    return [name for name in PRIMARY if sum(part[m][name]["reading"] == "below zero" for m in c.MODELS) >= 3]


def analyse(folder, frozen, replicates=REPLICATES):
    work = folder / "fields"
    campaign = work / "campaign"
    c.require((campaign / "test_report.json").is_file(), "the test run is not complete")
    c.require(not (campaign / "results.json").exists(), "the analysis was already run: see results.json")
    manifest, rows = r.load_inputs("test", campaign)
    report = json.loads((campaign / "test_report.json").read_text(encoding="utf-8"))
    outputs = campaign / "test_outputs.jsonl"
    c.require(c.file_sha256(outputs) == report["outputs_sha256"], "the outputs changed after the run")
    records = r.read_outputs(outputs, r.make_header("test", campaign))
    plan = [(model, condition, row) for model in c.MODELS for condition in CONDITIONS for row in rows]
    c.require([(x["model"], x["condition"], x["row_id"]) for x in records]
              == [(m, k, row["row_id"]) for m, k, row in plan], "missing or unexpected outputs")
    for record, (model, condition, row) in zip(records, plan):
        c.require(r.rebuild(frozen, model, condition, row, record["generated"]) == record, "a saved row changed")
    raw = (campaign / "test_gold.json").read_bytes()
    c.require(c.sha256(raw) == manifest["test_gold_sha256"], "the gold labels changed after sampling")
    gold_rows = json.loads(raw)
    c.require([g["row_id"] for g in gold_rows] == list(range(len(rows))), "unexpected gold rows")

    gold, pages = np.array([g["gold"] for g in gold_rows]), [g["page"] for g in gold_rows]
    given, short = {}, {}
    for x in records:                                  # records are in row order
        key, p = (x["model"], x["condition"]), x["parse"]
        given.setdefault(key, []).append(p["label"] if p["prediction_valid"] else "invalid")
        short.setdefault(key, []).append(bool(p["assessment_within_two_sentences"]))
    labels = {key: np.array(value) for key, value in given.items()}
    other = ("contradiction", "entailment")
    result = {"rows": len(rows), "rows_per_class": manifest["rows_per_class"], "replicates": replicates, "seed": SEED,
              "neutral_recall": estimate(labels, gold, pages, ("neutral",), False, replicates),
              "neutral_recall_ambiguous_as_neutral": estimate(labels, gold, pages, ("neutral",), True, replicates),
              "other_classes_recall": estimate(labels, gold, pages, other, False, replicates),
              "answers_by_class": {m: {k: {g: {a: int((labels[m, k][gold == g] == a).sum()) for a in
                                               (*c.CLASSES, "ambiguous", "invalid")} for g in c.CLASSES}
                                       for k in CONDITIONS} for m in c.MODELS},
              "assessment_within_two_sentences": {m: {k: float(np.mean(short[m, k])) for k in (H, Q)} for m in c.MODELS}}
    result |= {"common_explanation": common(result["neutral_recall"]),
               "common_explanation_ambiguous_as_neutral": common(result["neutral_recall_ambiguous_as_neutral"]),
               "outputs_sha256": report["outputs_sha256"], "identity": identity(),
               "manifest_sha256": c.file_sha256(campaign / "sample_manifest.json")}
    c.write_new(campaign / "results.json", c.pretty(result))
    show(result)
    return result


def show(result):
    for key, title in (("neutral_recall", "PRIMARY: neutral recall"),
                       ("neutral_recall_ambiguous_as_neutral", "SENSITIVITY: neutral recall, ambiguous read as neutral"),
                       ("other_classes_recall", "SECONDARY: average recall of contradiction and entailment")):
        print(f"\n{title}\n{'model':<26}{'H':>7}{'Q':>7}{'D':>7}")
        for model, e in result[key].items():
            print(f"{model:<26}" + "".join(f"{e['recall'][k]:>7.1%}" for k in CONDITIONS))
            for name in CONTRASTS:
                x = e[name]
                print(f"    {name:<10}{100 * x['difference']:+6.1f}  [{100 * x['interval'][0]:+.1f},"
                      f" {100 * x['interval'][1]:+.1f}]".ljust(42) + f"{100 * x['level']:.3f}%  {x['reading']}")
    print("\nCommon explanation (3 of 4 models):", result["common_explanation"] or "none",
          "| with ambiguous as neutral:", result["common_explanation_ambiguous_as_neutral"] or "none")


def main():
    c.require(len(sys.argv) in (2, 3) and sys.argv[1] in ("sample", "format", "test", "analyse"),
              "usage: fields.py sample|format|test|analyse")
    step, folder = sys.argv[1], c.ask_folder(sys.argv[2] if len(sys.argv) == 3 else None)
    identity()
    if step != "sample":
        same_code(folder)
    frozen = Frozen()
    if step == "sample":
        sample(folder, frozen)
    elif step == "analyse":
        analyse(folder, frozen)
    else:
        _, torch, _, _ = frozen.r.import_runtime(frozen.state)
        r.run(step, folder / "fields", frozen, torch)


if __name__ == "__main__":
    sys.exit(c.main_guard(main))
