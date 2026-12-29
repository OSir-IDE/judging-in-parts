"""Draw the AmbiFC test sample and the format-check rows (protocol section 2). Runs no model; prints only counts.

Usage: python -B ambifc_sample.py [data folder]
Writes <data folder>/campaign/: test_inputs.jsonl, test_gold.json, format_inputs.jsonl, sample_manifest.json.
"""
import json
import sys

import ambifc_common as c


def inputs(rows):
    return "".join(json.dumps({"row_id": number, "hypothesis": row["hypothesis"], "premise": row["premise"]},
                              ensure_ascii=False) + "\n" for number, row in enumerate(rows))


def run(folder, frozen, sources=None, per_class=c.PER_CLASS):
    sources = c.SOURCES if sources is None else sources
    campaign = folder / "campaign"
    c.require(not campaign.exists(), "the campaign folder already exists: the sample is drawn only once")
    rows, hashes = [], {}
    for name in (*sources, c.FORMAT_SOURCE):
        c.require((folder / name).is_file(), f"missing file: {name}")
        raw = (folder / name).read_bytes()
        hashes[name] = c.sha256(raw)
        c.require(sources.get(name, hashes[name]) == hashes[name], f"unexpected content: {name}")
        if name in sources:
            rows += c.read_jsonl(raw)
        else:
            format_pool = c.eligible(c.read_jsonl(raw))
    pool = c.eligible(rows)

    longest = {model: 0 for model in c.MODELS}

    def fits(row):
        found = {model: [frozen.prompt(model, condition, {"row_id": -1, **row}) for condition in c.CONDITIONS]
                 for model in c.MODELS}
        if not all(fit for results in found.values() for _, _, fit in results):
            return False
        for model, results in found.items():
            longest[model] = max(longest[model], *(len(ids) for _, ids, _ in results))
        return True

    chosen, too_long = [], {}
    for label in c.CLASSES:
        part, too_long[label] = c.draw([row for row in pool if row["gold"] == label], per_class, fits)
        chosen += part
    chosen.sort(key=lambda row: row["order"])          # classes are mixed in the run order
    test_longest = dict(longest)
    pages = {row["page"] for row in pool}
    # Amendment 1: some pages of train also occur in test or dev. Format rows never come from them.
    separate = [row for row in format_pool if row["page"] not in pages]
    format_rows, _ = c.draw(separate, c.FORMAT_ROWS, fits)

    campaign.mkdir()
    test_text, format_text = inputs(chosen), inputs(format_rows)
    gold = c.pretty([{"row_id": number, "gold": row["gold"], "page": row["page"], "claim_id": row["claim_id"],
                      "wiki_passage": row["wiki_passage"]} for number, row in enumerate(chosen)])
    c.write_new(campaign / "test_inputs.jsonl", test_text)
    c.write_new(campaign / "test_gold.json", gold)
    c.write_new(campaign / "format_inputs.jsonl", format_text)
    manifest = {
        "source_sha256": hashes, "script_sha256": c.file_sha256(__file__),
        "common_sha256": c.file_sha256(c.__file__), "salt": c.SALT, "rows_per_class": per_class,
        "test_rows": len(chosen), "format_rows": len(format_rows),
        "distinct_pages": len({row["page"] for row in chosen}), "rows_not_fitting": too_long,
        "train_rows_excluded_shared_page": len(format_pool) - len(separate),
        "longest_test_prompt_tokens": test_longest,
        "test_inputs_sha256": c.sha256(test_text.encode()), "test_gold_sha256": c.sha256(gold.encode()),
        "format_inputs_sha256": c.sha256(format_text.encode())}
    c.write_new(campaign / "sample_manifest.json", c.pretty(manifest))
    print("Sample drawn.")
    print(c.pretty(manifest))


if __name__ == "__main__":
    sys.exit(c.main_guard(lambda: run(c.ask_folder(sys.argv[1] if len(sys.argv) > 1 else None), c.Frozen())))
