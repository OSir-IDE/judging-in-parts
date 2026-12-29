"""Generate the model outputs (protocol section 5). Prints progress and aggregate format counts, never texts or labels.

Usage: python -B ambifc_run.py format|test [data folder]
  format  20 train rows, plus a memory check on invented text as long as the longest test prompt
  test    the single test run; the same command continues it after an interruption
"""
import gc
import json
import os
import sys
import time

import ambifc_common as c

MAX_INVALID_SHARE = 0.05


class Lock:
    """Only one process may write the outputs."""

    def __init__(self, path):
        self.handle = open(path, "a+b")

    def __enter__(self):
        import msvcrt
        try:
            self.handle.seek(0)
            msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise c.Stop("another run is already active") from None

    def __exit__(self, *_):
        self.handle.close()


def generate(torch, model, config, ids):
    """The generation call of the RefNLI test, for one prompt."""
    prompt = torch.tensor([ids], dtype=torch.long, device="cuda:0")
    with torch.inference_mode():
        output = model.generate(input_ids=prompt, attention_mask=torch.ones_like(prompt), generation_config=config)
    return [int(token) for token in output[0, prompt.shape[1]:].tolist()]


def rebuild(frozen, model, condition, row, generated):
    """The complete record of one output, computed from the input and the generated tokens."""
    prompt_sha256, ids, fit = frozen.prompt(model, condition, row)
    c.require(fit, "a prompt does not fit the context")
    decoded, parsed = frozen.decode(model, condition, generated)
    return {"model": model, "condition": condition, "row_id": row["row_id"], "prompt_sha256": prompt_sha256,
            "prompt_tokens": len(ids), "generated": generated, "text": decoded["raw_generated_text"],
            "finish_reason": decoded["finish_reason"], "parse": parsed}


def read_outputs(path, header, repair=False):
    """Records of an output file. With `repair`, drop an incomplete last line left by an interruption."""
    raw = path.read_bytes()
    complete = raw[:raw.rfind(b"\n") + 1]
    if raw != complete:
        c.require(repair, "the output file is incomplete")
        with open(path, "r+b") as handle:
            handle.truncate(len(complete))
    lines = c.read_jsonl(complete)
    if not lines:
        return None
    c.require(lines[0] == header, "the output file belongs to other inputs or other code")
    return lines[1:]


def make_header(mode, campaign):
    return {"mode": mode, "inputs_sha256": c.file_sha256(campaign / f"{mode}_inputs.jsonl"),
            "manifest_sha256": c.file_sha256(campaign / "sample_manifest.json"),
            "run_sha256": c.file_sha256(__file__), "common_sha256": c.file_sha256(c.__file__),
            "runner_sha256": c.RUNNER_SHA256}


def load_inputs(mode, campaign):
    c.require((campaign / "sample_manifest.json").is_file(), "draw the sample first")
    manifest = json.loads((campaign / "sample_manifest.json").read_text(encoding="utf-8"))
    raw = (campaign / f"{mode}_inputs.jsonl").read_bytes()
    c.require(c.sha256(raw) == manifest[f"{mode}_inputs_sha256"], "the inputs changed after sampling")
    rows = c.read_jsonl(raw)
    c.require([row["row_id"] for row in rows] == list(range(manifest[f"{mode}_rows"])), "unexpected rows")
    return manifest, rows


def format_table(records, rows):
    table = []
    for model in c.MODELS:
        for condition in c.CONDITIONS:
            part = [r for r in records if (r["model"], r["condition"]) == (model, condition)]
            invalid = sum(not r["parse"]["prediction_valid"] for r in part)
            table.append({"model": model, "condition": condition, "rows": len(part), "invalid": invalid,
                          "hit_token_limit": sum(r["finish_reason"] == "max_new_tokens" for r in part),
                          "max_output_tokens": max(len(r["generated"]) for r in part),
                          "max_prompt_tokens": max(r["prompt_tokens"] for r in part),
                          "passed": len(part) == len(rows) and invalid <= MAX_INVALID_SHARE * len(rows)})
    return table


def show(table):
    for t in table:
        print(f"  {t['model']:<25} {t['condition']:<10} invalid {t['invalid']}/{t['rows']}"
              f"  at token limit {t['hit_token_limit']}  longest output {t['max_output_tokens']} tokens")


def run(mode, folder, frozen, torch, generate=generate):
    campaign = folder / "campaign"
    manifest, rows = load_inputs(mode, campaign)
    header = make_header(mode, campaign)
    report_path = campaign / f"{mode}_report.json"
    c.require(not report_path.exists(), f"the {mode} run is already complete")
    if mode == "test":
        c.require((campaign / "format_report.json").is_file(), "run the format check first")
        check = json.loads((campaign / "format_report.json").read_text(encoding="utf-8"))
        same = {key: header[key] for key in ("manifest_sha256", "run_sha256", "common_sha256", "runner_sha256")}
        c.require(check["passed"] and all(check["header"][key] == value for key, value in same.items()),
                  "the format check did not pass with this code and sample")
    with Lock(campaign / "run.lock"):
        path = campaign / f"{mode}_outputs.jsonl"
        records = read_outputs(path, header, repair=True) if path.exists() else None
        with open(path, "ab") as handle:
            def append(value):
                handle.write((json.dumps(value, ensure_ascii=False) + "\n").encode("utf-8"))
                handle.flush()
                os.fsync(handle.fileno())
            if records is None:
                records = []
                append(header)
            plan = [(model, condition, row) for model in c.MODELS for condition in c.CONDITIONS for row in rows]
            c.require([(r["model"], r["condition"], r["row_id"]) for r in records]
                      == [(m, k, row["row_id"]) for m, k, row in plan[:len(records)]], "unexpected saved rows")
            for saved, (model, condition, row) in zip(records, plan):
                c.require(rebuild(frozen, model, condition, row, saved["generated"]) == saved, "a saved row changed")
            if records:
                print(f"Continuing: {len(records)} of {len(plan)} outputs already saved.")
            memory, seconds = {}, {}
            for model_id in c.MODELS:
                pending = [item for item in plan[len(records):] if item[0] == model_id]
                if not pending and mode == "test":
                    continue
                print(f"Checking and loading {model_id}", flush=True)
                model, config, _ = frozen.load(model_id)
                if mode == "format":
                    # Invented text: no test row is shown to a model before the test.
                    filler = [1000] * manifest["longest_test_prompt_tokens"][model_id]
                    torch.cuda.reset_peak_memory_stats()
                    generate(torch, model, config, filler)
                    memory[model_id] = round(torch.cuda.max_memory_reserved() / 2 ** 20)
                start = time.monotonic()
                for done, (_, condition, row) in enumerate(pending, 1):
                    _, ids, _ = frozen.prompt(model_id, condition, row)
                    record = rebuild(frozen, model_id, condition, row, generate(torch, model, config, ids))
                    append(record)
                    records.append(record)
                    if done % 25 == 0 or done == len(pending):
                        speed = (time.monotonic() - start) / done
                        print(f"  {model_id}: {done}/{len(pending)}, about {speed * (len(pending) - done) / 60:.0f}"
                              " min left for this model", flush=True)
                if pending:
                    seconds[model_id] = round((time.monotonic() - start) / len(pending), 2)
                del model
                gc.collect()
                torch.cuda.empty_cache()
        table = format_table(records, rows)
        report = {"header": header, "outputs_sha256": c.file_sha256(path), "outputs": len(records), "table": table}
        if mode == "format":
            total = torch.cuda.get_device_properties(0).total_memory / 2 ** 20
            report |= {"peak_memory_mib": memory, "gpu_memory_mib": round(total), "seconds_per_output": seconds,
                       "memory_fits": all(value < total for value in memory.values())}
            report["passed"] = report["memory_fits"] and all(t["passed"] for t in table)
        c.write_new(report_path, c.pretty(report))
    show(table)
    if mode == "format":
        print("  peak GPU memory (MiB):", memory, "of", report["gpu_memory_mib"])
        if len(seconds) == len(c.MODELS):
            hours = sum(seconds.values()) * manifest["test_rows"] * len(c.CONDITIONS) / 3600
            print(f"  estimated duration of the test: {hours:.1f} hours")
        print("FORMAT CHECK", "PASSED" if report["passed"] else "NOT PASSED: do not run the test")
    else:
        print(f"TEST RUN COMPLETE: {len(records)} outputs. Do not run it again.")
    return report


def main():
    c.require(len(sys.argv) in (2, 3) and sys.argv[1] in ("format", "test"), "usage: ambifc_run.py format|test")
    folder = c.ask_folder(sys.argv[2] if len(sys.argv) == 3 else None)
    frozen = c.Frozen()
    _, torch, _, _ = frozen.r.import_runtime(frozen.state)
    run(sys.argv[1], folder, frozen, torch)


if __name__ == "__main__":
    sys.exit(c.main_guard(main))
