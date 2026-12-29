"""C1 load-only check of the four LLMs (completion specification section 9).

Launched once by the operator before the test runner is frozen:
  python -I -B c1_llm_load_check_v1.py --project-root <study> --output <new report.json>

Each model is loaded with the frozen R23.load_model and released. No prompt,
development row, test row or generation is used, and none of their files is opened.
The report lists every value of the returned configuration whose type is not an
exact JSON type, and says whether the object equals the frozen evidence after the
two approved conversions.
"""
import os
import sys
from pathlib import Path

RUNNER = "c1_test_runner_v1"


def load_runner():
    import types
    path = Path(__file__).resolve().parent / (RUNNER + ".py")
    raw = path.read_bytes()
    module = types.ModuleType(RUNNER)
    module.__file__ = str(path)
    sys.modules[RUNNER] = module
    exec(compile(raw, str(path), "exec", dont_inherit=True), module.__dict__)
    return module, raw


def unusual_types(value, where=""):
    """Location and type of every value or key that is not an exact JSON type."""
    kind = type(value)
    found = []
    if kind is dict:
        for key, item in value.items():
            if type(key) is not str:
                found.append({"location": where, "type": "key:" + type(key).__qualname__})
            found += unusual_types(item, f"{where}/{key}")
    elif kind is list:
        for index, item in enumerate(value):
            found += unusual_types(item, f"{where}/{index}")
    elif value is not None and kind not in (str, int, float, bool):
        found.append({"location": where, "type": f"{kind.__module__}.{kind.__qualname__}"})
    return found


def check_model(runner, ctx, binding):
    """Load one model, compare its configuration and return a plain summary."""
    model_id, source = binding["model_id"], binding["source"]
    model, generation_config, metadata = ctx.r23.load_model(
        ctx.state, ctx.state.models[model_id])
    del model, generation_config
    runner.release_memory(ctx)
    expected = runner.pointer(ctx.document(source["path"]), source["json_pointer"])
    before = unusual_types(metadata)
    corrected = runner.plain_backend(metadata)
    after = unusual_types(corrected)
    equal, digest = False, None
    if not after:
        digest = runner.sha256(runner.canonical(corrected))
        equal = (runner.same(corrected, expected)
                 and digest == binding["canonical_sha256"])
    return {"model_id": model_id, "unusual_types": before,
            "unusual_types_after_correction": after, "expected_sha256":
            binding["canonical_sha256"], "observed_sha256": digest, "equal": equal}


def loading_state(runner, root, r23):
    """Only the three verified policies that import_runtime and load_model use."""
    policies = {}
    for name, path, expected in (
            ("j8", "protocol/j8_common_backend_policy_v1.json", r23.J8_POLICY_SHA256),
            ("j11", "protocol/j11_primary_model_set_backend_policy_v2.json",
             r23.J11_POLICY_SHA256),
            ("j13_v2", "protocol/j13_preexecution_policy_v2.json", r23.J13_V2_JSON_SHA256)):
        raw = (root / path).read_bytes()
        runner.require(runner.sha256(raw) == expected, "p1_artifact_identity", path)
        policies[name] = runner.strict_json(raw)
    models = {info["id"]: info for info in policies["j11"]["primary_model_family"]["models"]}
    runner.require(list(models) == runner.MODELS, "p1_artifact_identity")
    runner.reject_local_copies(models)
    return r23.FrozenState(root=root, manifest=None, j13=None, models=models,
                           truth_rows=None, truth_lookup=None, **policies)


def open_study(runner, root, output):
    """Code, table, environment and runtime, verified as in the runner."""
    import numpy
    raw = {}
    for name in (runner.R23, runner.BASELINE, runner.TABLE):
        raw[name] = (root / name).read_bytes()
        runner.require(runner.sha256(raw[name]) == runner.FIXED_SHA256[name],
                       "p1_artifact_identity", name)
    r23 = runner.load_module("c1_j13_runner_v4", raw[runner.R23], root / runner.R23)
    baseline = runner.load_module("c1_nli_baseline_checks_v1", raw[runner.BASELINE],
                                  root / runner.BASELINE)
    table = runner.strict_json(raw[runner.TABLE])
    study = type("Study", (), {"root": root, "artifacts": None})()
    ctx = runner.Context(study, output, None, r23, baseline, table, np=numpy)
    ctx.environment = baseline.observe_environment(numpy)
    baseline.verify_environment(ctx.environment, table)
    baseline.set_offline()
    ctx.authorities = {item["source"]["path"]: item["source"]["sha256"]
                       for item in table["configuration_bindings"]}
    ctx.state = loading_state(runner, root, r23)
    runtime = runner.load_runtime(ctx)
    return ctx, runtime


def run(runner, raw, root, target, output):
    runner.require(root.is_absolute() and target.is_absolute() and not target.exists()
                   and target.parent.is_dir() and not runner.within(target, root),
                   "path_contract")
    started = runner.utc_now()
    with runner.discarded_streams(output):
        ctx, runtime = open_study(runner, root, output)
        models = []
        for binding in ctx.table["configuration_bindings"]:
            output.say(f"loading {binding['model_id']}")
            models.append(check_model(runner, ctx, binding))
            output.say(f"  equal to the frozen evidence: {models[-1]['equal']}")
    passed = len(models) == 4 and all(item["equal"] for item in models)
    report = runner.pretty({
        "report_type": "c1_llm_load_check", "schema_version": 1,
        "status": "passed" if passed else "failed", "started_utc": started,
        "finished_utc": runner.utc_now(), "script_sha256":
        runner.sha256(Path(__file__).read_bytes()), "runner_sha256": runner.sha256(raw),
        "environment": ctx.environment, "runtime": runtime, "models": models,
        "generation_performed": False, "test_input_read": False, "gold_accessed": False})
    runner.write_new(target, report, "gate_report_persistence")
    output.say(f"LOAD CHECK {'PASSED' if passed else 'FAILED'}")
    output.say(f"{runner.sha256(report)}  report")
    return 0 if passed else 2


def main(argv=None):
    runner, raw = load_runner()
    parser = runner.SafeParser(prog="c1_llm_load_check_v1.py", allow_abbrev=False)
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args(argv)
    output = runner.Output()
    for name in [name for name in os.environ if name.upper().startswith("GIT_")]:
        del os.environ[name]
    try:
        runner.require(sys.flags.isolated == 1, "isolated_python_required")
        return run(runner, raw, arguments.project_root, arguments.output, output)
    except runner.Stop as stop:
        output.say(f"LOAD CHECK STOP: {runner.stop_text(stop)}")
        return 2
    except KeyboardInterrupt:
        output.say("LOAD CHECK INTERRUPTED")
        return 130
    except Exception as exc:
        output.say(f"LOAD CHECK ERROR: unexpected [{type(exc).__name__}]")
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
