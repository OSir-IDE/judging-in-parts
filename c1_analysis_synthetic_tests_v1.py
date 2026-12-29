"""C1 analysis: complete synthetic tests, for the PC3 report.

Run: python -I -B c1_analysis_synthetic_tests_v1.py --project-root <study>
     [--report <new report.json>] [test classes or tests]

Groups T01-T10 cover the numerical module. Groups T11-T16 run the real entry on
invented campaigns, produced in a temporary folder by the frozen test runner with
the fake models of its own tests (completion specification section 9).

All rows and labels are invented. The study repository is read only for frozen
contracts, tables, the parser and the bootstrap index matrix, which is resampling
metadata. No model, GPU, RefNLI text, prediction or gold label is used.

Expected values come from the frozen fixture contract, from the invented design or
from the reference code in this file. The hashes of invented files replace the
expected ones in memory; the production programs have no option for this.
Only a complete selection with the approved totals can give the status PASS.
"""
import sys
if not sys.flags.isolated:
    sys.stdout.write("STOP: isolated_python_required\n")
    raise SystemExit(2)
sys.dont_write_bytecode = True

import argparse
import ast
import contextlib
import copy
import hashlib
import io
import json
import os
import random
import re
import shutil
import signal
import subprocess
import tempfile
import types
import unittest
import warnings
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

import numpy as np

MODULE_NAME = "c1_analysis_numeric_v1"
HERE = Path(__file__).resolve().parent
MODULE_PATH = HERE / (MODULE_NAME + ".py")
NUMERIC_SHA256 = "d3eb4d457e121bf17a226013b08767ea9f36083c65495e445049c30f27981100"
ENTRY = "c1_analysis_v1.py"
TRUTH = "protocol/d_rule_truth_table_v1.csv"
J11 = "protocol/j11_primary_model_set_backend_policy_v2.json"
P0_REPORT = "materialization/p0_materialization_report.json"
PAYLOADS = "materialization/runner_gate_reports"
COMMITTED_MANIFEST = "audit/c1_test_output_manifest_v1.json"
# Frozen programs that produce the invented campaigns.
RUNNER_FILES = {
    "c1_test_runner_v1.py":
        "68693111443f752a5066d7cd6b9dfad476c3aadd77eaa6086feeb9c104b5ab40",
    "c1_test_runner_tests_v1.py":
        "fb0bae4d0c21d330f5b1d56b3edd294f1903776f95e708d10e8a2b7b90cf9a99",
    "c1_nli_baseline_checks_v1.py":
        "3001e134129b2fb27488ef09bd8f8a84729d35712affa2a32fac38662171f429",
    "c1_llm_load_check_v1.py":
        "5b1daf4e2936f0f510cf772dd1dc16cfc28dfb57f1d863b3972471b241f85999",
}
APPROVED_TOTALS = {"tests_run": 82, "subtests_run": 1605}    # the approved suite
FROZEN = {
    "contract": ("protocol/c1_analysis_numeric_result_contract_v2.md",
                 "5ed91bbb7bdae9da37e2a4e7e997e708dbb40bc4cc2e08790f47caeeb42b0e76"),
    "fixture": ("protocol/c1_analysis_numeric_fixture_contract_v2.json",
                "d27e45e583b9dca540ca32c0668ab7a9c58a2ef24b351ea5cd4482d921e47ca9"),
    "schema": ("protocol/c1_analysis_numeric_result_schema_v1.json",
               "51147b96fc081c51ca7a07bb2160b454b70e9794b9b2e6d0682760cd42bcf485"),
    "golden": ("protocol/c1_analysis_numeric_golden_payload_v1.json",
               "edb584c8f744f858d3be94beb2a6554fd961c0a346199a0f464273423edf481a"),
    "matrix": ("protocol/j10_bootstrap_component_indices_v1.npy",
               "ed81d1d4b2a55055ac7d44c978a241deb9f1f38cbc846fba745c31b293bd6918"),
}
RAW = {}
FIX = SCHEMA = GOLDEN = MATRIX = NUM = None
PROJECT = IO = LAB = None
TRUTH_ROWS = []
STUDY_IDENTITIES = {}
LABELS = ["ambiguous", "neutral", "contradiction", "entailment"]
SEEDS_RUN = []


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load_runner_tests():
    """The invented study and fake models of the runner tests, from verified bytes."""
    for name, expected in RUNNER_FILES.items():
        if sha((HERE / name).read_bytes()) != expected:
            raise SystemExit("STOP: runner_file_identity " + name)
    name = "c1_test_runner_tests_v1"
    module = types.ModuleType(name)
    module.__file__ = str(HERE / (name + ".py"))
    sys.modules[name] = module
    exec(compile((HERE / (name + ".py")).read_bytes(), module.__file__, "exec",
                 dont_inherit=True), module.__dict__)
    return module


RUNNER_TESTS = load_runner_tests()


def load_everything(project_root):
    global FIX, SCHEMA, GOLDEN, MATRIX, NUM, PROJECT, IO
    PROJECT = project_root
    for name, (relative, expected) in FROZEN.items():
        RAW[name] = (project_root / relative).read_bytes()
        if sha(RAW[name]) != expected:
            raise SystemExit("STOP: frozen_artifact_identity " + name)
    FIX = json.loads(RAW["fixture"])
    SCHEMA = json.loads(RAW["schema"])
    GOLDEN = json.loads(RAW["golden"])
    MATRIX = np.load(io.BytesIO(RAW["matrix"]), allow_pickle=False)
    RAW["module"] = MODULE_PATH.read_bytes()
    NUM = types.ModuleType(MODULE_NAME)
    NUM.__file__ = str(MODULE_PATH)
    sys.modules[MODULE_NAME] = NUM
    exec(compile(RAW["module"], str(MODULE_PATH), "exec"), NUM.__dict__)
    RAW["entry"] = (HERE / ENTRY).read_bytes()
    RAW["io"] = (HERE / "c1_analysis_io_v1.py").read_bytes()
    IO = types.ModuleType("io_under_test")
    IO.__file__, IO.numeric = str(HERE / "c1_analysis_io_v1.py"), NUM
    sys.modules["io_under_test"] = IO
    exec(compile(RAW["io"], IO.__file__, "exec", dont_inherit=True), IO.__dict__)
    RAW["truth"] = (project_root / TRUTH).read_bytes()
    if sha(RAW["truth"]) != IO.FIXED_SHA256[TRUTH]:
        raise SystemExit("STOP: frozen_artifact_identity truth")
    TRUTH_ROWS.extend(truth_rows())
    STUDY_IDENTITIES.update(RUNNER_TESTS.read_study(project_root))


# --- Reference code, independent of the module under test ------------------

def schema_errors(value, schema, path="$"):
    """Minimal checker for exactly the JSON Schema keywords used by the file."""
    known = {"$defs", "$id", "$schema", "$ref", "title", "description", "additionalProperties",
             "properties", "required", "type", "enum", "const", "oneOf", "items", "prefixItems",
             "minItems", "maxItems", "minimum", "maximum", "minLength"}
    if set(schema) - known:
        return [path + ": unsupported keyword " + str(sorted(set(schema) - known))]
    if "$ref" in schema:
        return schema_errors(value, SCHEMA["$defs"][schema["$ref"].rsplit("/", 1)[1]], path)
    errors = []
    number = type(value) in (int, float)
    is_type = {"object": type(value) is dict, "array": type(value) is list,
               "string": type(value) is str, "integer": type(value) is int, "number": number,
               "boolean": type(value) is bool, "null": value is None}
    if "type" in schema:
        kinds = schema["type"] if type(schema["type"]) is list else [schema["type"]]
        if not any(is_type[kind] for kind in kinds):
            return [path + ": type"]
    same = lambda a, b: type(a) is type(b) and a == b
    if "const" in schema and not same(value, schema["const"]):
        errors.append(path + ": const")
    if "enum" in schema and not any(same(value, option) for option in schema["enum"]):
        errors.append(path + ": enum")
    if "oneOf" in schema:
        passing = sum(not schema_errors(value, option, path) for option in schema["oneOf"])
        if passing != 1:
            errors.append(path + ": oneOf")
    if number and value < schema.get("minimum", value):
        errors.append(path + ": minimum")
    if number and value > schema.get("maximum", value):
        errors.append(path + ": maximum")
    if type(value) is str and len(value) < schema.get("minLength", 0):
        errors.append(path + ": minLength")
    if type(value) is list:
        if not schema.get("minItems", 0) <= len(value) <= schema.get("maxItems", len(value)):
            errors.append(path + ": length")
        prefix = schema.get("prefixItems", [])
        for i, item in enumerate(value):
            rule = prefix[i] if i < len(prefix) else schema.get("items")
            if rule is False:
                errors.append(path + ": extra item")
            elif rule is not None:
                errors += schema_errors(item, rule, path + "[%d]" % i)
    if type(value) is dict:
        properties = schema.get("properties", {})
        errors += [path + ": missing " + key for key in schema.get("required", [])
                   if key not in value]
        for key, item in value.items():
            if key in properties:
                errors += schema_errors(item, properties[key], path + "." + key)
            elif schema.get("additionalProperties") is False:
                errors.append(path + ": extra " + key)
    return errors


def generate_dataset(seed):
    """Frozen generator: seven draws per row, in the contract order."""
    if seed == 0:
        return []
    rng = random.Random(seed)
    rows = []
    for _ in range(1 + (seed % 861)):
        gold = rng.randrange(4)
        h = rng.randrange(4)
        d = rng.randrange(4)
        h_valid = rng.randrange(5) != 0
        d_valid = rng.randrange(5) != 0
        h_manipulation = rng.randrange(4) != 0
        d_manipulation = rng.randrange(4) != 0
        rows.append({"gold": LABELS[gold],
                     "h_label": LABELS[h] if h_valid else None,
                     "d_label": LABELS[d] if d_valid else None,
                     "h_manipulation": h_manipulation, "d_manipulation": d_manipulation})
    return rows


def transition_oracle(rows):
    groups = {name: {"corrective": 0, "harmful": 0, "accuracy_neutral": 0}
              for name in ("into_neutral", "out_of_neutral", "non_neutral_switch")}
    matrix = [[0] * 4 for _ in range(4)]
    paired = difference = 0
    for row in rows:
        h, d, gold = row["h_label"], row["d_label"], row["gold"]
        if h is None or d is None:
            continue
        paired += 1
        matrix[LABELS.index(h)][LABELS.index(d)] += 1
        step = int(d == gold) - int(h == gold)
        difference += step
        if h == d:
            continue
        name = ("into_neutral" if d == "neutral" else
                "out_of_neutral" if h == "neutral" else "non_neutral_switch")
        groups[name][{1: "corrective", -1: "harmful", 0: "accuracy_neutral"}[step]] += 1
    return paired, difference, groups, matrix


def naive_replicate(component_rows, positions):
    """Expands rows by multiplicity and recounts everything from scratch."""
    expanded = [row for position in positions for row in component_rows[position]]
    paired = [r for r in expanded if r["h_label"] is not None and r["d_label"] is not None]
    protocol = [r for r in paired if r["h_manipulation"] and r["d_manipulation"]]

    def difference(rows):
        return (sum(r["d_label"] == r["gold"] for r in rows)
                - sum(r["h_label"] == r["gold"] for r in rows))

    supports, h_class, d_class = [], [], []
    for label in LABELS:
        members = [r for r in paired if r["gold"] == label]
        supports.append(len(members))
        h_class.append(sum(r["h_label"] == label for r in members))
        d_class.append(sum(r["d_label"] == label for r in members))
    ratio = lambda a, b: None if b == 0 else float(a) / float(b)
    macro = None
    if all(supports):
        total = 0.0
        for d, h, s in zip(d_class, h_class, supports):
            total = total + float(d - h) / float(s)
        macro = total / 4.0
    return {
        "n": len(expanded), "paired_valid": len(paired), "per_protocol": len(protocol),
        "class_supports": supports, "h_class_correct": h_class, "d_class_correct": d_class,
        "sums": (difference(paired), difference(expanded), difference(protocol)),
        "values": {"delta_valid": ratio(difference(paired), len(paired)),
                   "delta_all": ratio(difference(expanded), len(expanded)),
                   "delta_pp": ratio(difference(protocol), len(protocol)),
                   "delta_macro_recall": macro},
    }


def exact_pair(value):
    return None if value is None else {"numerator": value.numerator,
                                       "denominator": value.denominator}


def naive_exacts(naive):
    """Reduced fractions rebuilt from the independent integer counts."""
    ratio = lambda a, b: None if b == 0 else Fraction(a, b)
    paired, everything, protocol = naive["sums"]
    macro = None
    if all(naive["class_supports"]):
        macro = sum((Fraction(d - h, s) for d, h, s in zip(
            naive["d_class_correct"], naive["h_class_correct"], naive["class_supports"])),
            Fraction(0)) / 4
    return {"delta_valid": exact_pair(ratio(paired, naive["paired_valid"])),
            "delta_all": exact_pair(ratio(everything, naive["n"])),
            "delta_pp": exact_pair(ratio(protocol, naive["per_protocol"])),
            "delta_macro_recall": exact_pair(macro)}


def verify_fixture_row(matrix, case):
    """Contract section 13; runs after the full-matrix identity checks."""
    row = matrix[case["matrix_row_id"]]
    raw = row.astype("<u2").tobytes()
    if (len(raw) != case["matrix_row_bytes"] or sha(raw) != case["matrix_row_sha256"]
            or row.tolist() != case["indices"]):
        raise NUM.NumericStop("bootstrap_fixture_matrix_row")


def ratio_estimate(numerator, denominator):
    value = Fraction(numerator, denominator)
    return {"value": numerator / denominator, "reason": None,
            "exact": {"numerator": value.numerator, "denominator": value.denominator},
            "evidence": [{"numerator": numerator, "denominator": denominator}]}


# --- Invented inputs --------------------------------------------------------

def normalized_row(row_id, group_id, gold, labels, d_rule=None, sentence_count=2,
                   branch="determinate", compliant=True, h_flag=True, d_flag=True):
    state, rule_label = d_rule if d_rule else ("valid", gold)
    inactive = {"determinate": "relevant_under_some_plausible_resolution",
                "indeterminate": "relation_if_reference_is_determinate"}
    conditions = [{"condition": name, "prediction_valid": label is not None, "label": label,
                   "schema_compliant": label is not None, "fence_stripped": False}
                  for name, label in zip(("H-base", "H-direct", "H-matched", "D-matched"), labels)]
    conditions[2].update({
        "h_manipulation_applied": h_flag, "assessment_sentence_count": sentence_count,
        "assessment_within_two_sentences":
            None if sentence_count is None else sentence_count <= 2})
    conditions[3].update({
        "d_manipulation_applied": d_flag,
        "inactive_field_compliance": None if state == "not_evaluable" else {
            "reference_status": branch, "inactive_field": inactive[branch],
            "compliant": compliant}})
    return {"row_id": row_id, "group_id": group_id, "gold": gold, "conditions": conditions,
            "d_rule": {"state": state, "label": rule_label}}


def production_inputs():
    """861 invented rows, 114 groups, four models, deterministic by arithmetic."""
    rng = random.Random(20260001)
    shared = [(3 * i + 1, "g%03d" % ((i * 37) % 114), LABELS[rng.randrange(4)])
              for i in range(861)]
    models = []
    for m in range(4):
        rows = []
        for row_id, group, gold in shared:
            labels = []
            for condition in range(4):
                roll = rng.randrange(100)
                labels.append(None if roll < 4 else gold if roll < 55 + 5 * m + 4 * condition
                              else LABELS[rng.randrange(4)])
            state = ("valid", "valid", "valid", "invalid", "not_evaluable")[rng.randrange(5)]
            rows.append(normalized_row(
                row_id, group, gold, labels,
                (state, LABELS[rng.randrange(4)] if state == "valid" else None),
                (None, 0, 1, 2, 3, 5)[rng.randrange(6)],
                ("determinate", "indeterminate")[rng.randrange(2)], rng.randrange(3) != 0,
                (True, True, True, False, None)[rng.randrange(5)], rng.randrange(6) != 0))
        models.append({"model_id": "synthetic/model-%d" % (4 - m), "rows": rows})
    baseline = []
    for row_id, _, _ in shared:
        overlength = rng.randrange(40) == 0
        baseline.append({
            "row_id": row_id,
            "status": "not_evaluable_overlength" if overlength else "evaluable",
            "label": None if overlength else ("entailment", "neutral", "contradiction")[
                rng.randrange(3)]})
    return models, baseline, [model["model_id"] for model in models]


def constant_replicates(value=0.0):
    return {name: (np.full(50000, value), np.ones(50000, dtype=bool))
            for name in ("delta_valid", "delta_all", "delta_pp", "delta_macro_recall")}


class Case(unittest.TestCase):
    maxDiff = None

    def assertStrict(self, actual, expected):
        """Exact types and values, through a canonical JSON text."""
        dump = lambda x: json.dumps(x, sort_keys=True, indent=1, allow_nan=False)
        self.assertEqual(dump(actual), dump(expected))

    def assertStop(self, code, function, *args, **kwargs):
        with self.assertRaises(NUM.NumericStop) as caught:
            function(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)


class T01Purity(Case):
    def test_imports_and_names(self):
        tree = ast.parse(RAW["module"])
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported |= {alias.name for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                self.assertEqual(node.level, 0)
                imported.add(node.module)
        self.assertEqual(imported, {"__future__", "fractions", "json", "math", "numpy"})
        names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        attributes = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
        self.assertFalse(names & {"open", "eval", "exec", "compile", "__import__", "print",
                                  "input", "globals", "getattr"})
        self.assertFalse(attributes & {"random", "load", "save", "fromfile", "tofile", "loadtxt",
                                       "savetxt", "memmap", "genfromtxt", "savez"})

    def test_no_file_or_process_activity(self):
        seen = []
        active = [True]

        def hook(event, args):
            if active[0] and event.split(".")[0] in ("open", "subprocess", "socket", "os"):
                seen.append(event)

        inputs = production_inputs()
        warm = NUM.compute_aggregate(inputs[0], inputs[1], MATRIX, inputs[2])  # lazy imports
        sys.addaudithook(hook)
        try:
            again = NUM.aggregate_bytes(
                NUM.compute_aggregate(inputs[0], inputs[1], MATRIX, inputs[2]))
        finally:
            active[0] = False
        self.assertEqual(seen, [])
        self.assertEqual(again, NUM.aggregate_bytes(warm))


class T02Primary(Case):
    def test_primary_and_transitions(self):
        self.assertEqual(len(FIX["primary_cases"]), 7)
        renamed = {"matrix": "transition_matrix", "groups": "transition_groups",
                   "over_neutralization": "over_neutralization", "identity": "transition_identity"}
        for case in FIX["primary_cases"]:
            with self.subTest(case["case_id"]):
                actual = NUM.primary_block(case["rows"])
                for key, value in NUM.transitions_block(case["rows"]).items():
                    actual[renamed[key]] = value
                self.assertStrict(actual, case["expected"])

    def test_coverage_threshold(self):
        for case in FIX["coverage_threshold_cases"]:
            with self.subTest(case["paired_valid"]):
                self.assertIs(NUM.same_prominence(case["paired_valid"], case["n"]),
                              case["expected_delta_all_same_prominence"])

    def test_robustness(self):
        pair = lambda x: None if x is None else {"numerator": x, "denominator": 1}
        for i, case in enumerate(FIX["robustness_cases"]):
            with self.subTest(i):
                self.assertStrict(NUM.robustness(pair(case["delta_valid_exact"]),
                                                 pair(case["delta_all_exact"])), case["expected"])

    def test_cross_model(self):
        for i, case in enumerate(FIX["cross_model_cases"]):
            with self.subTest(i):
                self.assertStrict(NUM.direction_consistency(case["delta_valid_exact"]),
                                  case["expected"])

    def test_macro_uses_exact_fractions(self):
        # 1/3 + 1/3 + 1/3 + 0: rounding each recall first could miss 1/4.
        result = NUM.macro_estimate([(1, 3), (1, 3), (1, 3), (0, 7)], [3, 3, 3, 7])
        self.assertStrict(result["exact"], {"numerator": 1, "denominator": 4})
        self.assertEqual(result["value"], 0.25)


class T03Conditions(Case):
    def test_condition_tables(self):
        for case in FIX["condition_cases"]:
            for name, expected in case["expected"].items():
                with self.subTest(case["case_id"], condition=name):
                    rows = []
                    for row in case["rows"]:
                        flags = row["condition_flags"][name]
                        rows.append({"gold": row["gold"], "label": row[name],
                                     "prediction_valid": row[name] is not None,
                                     "schema_compliant": flags["schema_compliant"],
                                     "fence_stripped": flags["fence_stripped"]})
                    self.assertStrict(NUM.condition_block(name, rows), expected)

    def test_condition_flags(self):
        for case in FIX["condition_flag_cases"]:
            with self.subTest(case["case_id"]):
                self.assertStrict(NUM.condition_block(case["condition"], case["rows"]),
                                  case["expected"])

    def test_h_and_inactive_diagnostics(self):
        for case in FIX["diagnostic_cases"]:
            with self.subTest(case["case_id"]):
                if "diagnostics" in case["expected"]:
                    before = copy.deepcopy(case["records"])
                    self.assertStrict(NUM.inactive_field_diagnostics(
                        [r["inactive_field_compliance"] for r in case["records"]]),
                        case["expected"]["diagnostics"])
                    self.assertStrict(case["records"], before)
                    self.assertStrict([r["d_rule_label"] for r in case["records"]],
                                      case["expected"]["d_rule_labels_unchanged"])
                else:
                    self.assertStrict(NUM.h_diagnostics(case["records"]), case["expected"])

    def test_inconsistent_diagnostics_stop(self):
        for count, within in ((3, True), (2, False), (None, False), (1, None), (-1, True)):
            self.assertStop("numeric_input_contract", NUM.h_diagnostics,
                            [{"count": count, "within_two": within, "manipulation": False}])
        for evaluable, valid, label in ((False, False, None), (True, None, None),
                                        (True, True, None), (True, False, "neutral")):
            self.assertStop("numeric_input_contract", NUM.d_diagnostics, [{
                "d_rule_evaluable": evaluable, "d_rule_valid": valid, "d_rule_label": label,
                "d_manipulation_applied": False}])

    def test_d_diagnostics(self):
        for case in FIX["d_diagnostic_cases"]:
            with self.subTest(case["case_id"]):
                self.assertStrict(NUM.d_diagnostics(case["records"]), case["expected"])


class T04Baseline(Case):
    def test_baseline(self):
        for case in FIX["baseline_cases"]:
            with self.subTest(case["case_id"]):
                actual = NUM.baseline_block(
                    [{"gold": r["gold"], "baseline": r["baseline"]} for r in case["rows"]])
                comparison = NUM.baseline_comparison_block("H-base", case["rows"])
                self.assertEqual(comparison.pop("condition"), "H-base")
                actual.update(comparison)
                self.assertStrict(actual, case["expected"])


class T05Secondary(Case):
    def test_secondary(self):
        keys = ("gold", "H-base", "H-direct", "H-matched", "D-matched",
                "d_rule_state", "d_rule_label")
        for case in FIX["secondary_cases"]:
            with self.subTest(case["case_id"]):
                self.assertStrict(NUM.secondary_block(
                    [{key: row[key] for key in keys} for row in case["rows"]]), case["expected"])


    def test_noncompliant_inactive_field_keeps_rule(self):
        rows = [normalized_row(0, "g", "neutral", ["neutral"] * 4, ("valid", "neutral"),
                               compliant=False)]
        block = NUM.model_block("synthetic", rows, ["neutral"], constant_replicates())
        diagnostics = block["diagnostics"]["d_matched"]
        branch = diagnostics["inactive_field_compliance"][0]
        self.assertEqual((branch["observed"], branch["compliant"], branch["noncompliant"]),
                         (1, 0, 1))
        self.assertStrict(diagnostics["state_counts"],
                          {"not_evaluable": 0, "invalid": 0, "valid": 1})
        self.assertEqual(diagnostics["valid_rule_label_counts"], [0, 1, 0, 0])
        self.assertEqual(block["secondary"]["q"], 1)
        self.assertStrict(block["secondary"]["agreement"], ratio_estimate(1, 1))
        self.assertStrict(block["secondary"]["d_rule_accuracy"], ratio_estimate(1, 1))


class T06Transitions1000(Case):
    def test_seeds_0_to_999(self):
        self.assertEqual(sys.version, FIX["generator_contract"]["python_version"])
        for seed in range(1000):
            rows = generate_dataset(seed)
            paired, difference, groups, matrix = transition_oracle(rows)
            block = NUM.transitions_block(rows)
            primary = NUM.primary_block(rows)
            counts = {name: {key: block["groups"][name][key] for key in
                             ("corrective", "harmful", "accuracy_neutral")} for name in groups}
            with self.subTest(seed):
                self.assertEqual(counts, groups)
                self.assertEqual(block["matrix"], matrix)
                self.assertEqual(sum(g["corrective"] - g["harmful"] for g in groups.values()),
                                 difference)
                self.assertStrict(block["identity"], {
                    "signed_correct_count_difference": difference, "group_net_sum": difference,
                    "verified": True})
                if paired:
                    self.assertStrict(primary["delta_valid"], ratio_estimate(difference, paired))
                else:
                    self.assertEqual(sum(map(sum, matrix)), 0)
                    self.assertEqual(primary["delta_valid"]["reason"], "zero_paired_valid")
                    self.assertIsNone(primary["delta_valid"]["value"])
            SEEDS_RUN.append(seed)
        self.assertEqual(SEEDS_RUN, list(range(1000)))


class T07Bootstrap(Case):
    def components(self, complementary):
        items = copy.deepcopy(FIX["bootstrap"]["components"])
        if complementary:
            for item in FIX["bootstrap_complementary"]["replace_components"]:
                items[item["position"]]["rows"] = item["rows"]
        return items

    def prepare(self, complementary):
        items = self.components(complementary)
        rows = [row for item in items for row in item["rows"]]
        groups = [item["group_id"] for item in items for _ in item["rows"]]
        order = NUM.canonical_components(list(range(len(rows))), groups)
        return items, rows, groups, order

    def test_canonical_order(self):
        _, _, _, order = self.prepare(False)
        self.assertEqual(order, FIX["bootstrap"]["canonical_group_order"])
        self.assertNotEqual(order, sorted(order))
        self.assertStop("numeric_input_contract", NUM.canonical_components, [1, 0], ["a", "b"])
        self.assertStop("numeric_input_contract", NUM.canonical_components, [1, 1], ["a", "b"])

    def test_frozen_rows_identity(self):
        self.assertEqual((MATRIX.shape, str(MATRIX.dtype)), ((50000, 114), "uint16"))
        checked = []
        for case in FIX["bootstrap"]["replicate_cases"]:
            if "matrix_row_id" in case:
                verify_fixture_row(MATRIX, case)
                checked.append(case["matrix_row_id"])
        self.assertEqual(checked, [0, 1, 2, 3, 4, 10, 100, 1000, 10000, 49999])
        case = FIX["bootstrap"]["replicate_cases"][0]
        for change in ({"matrix_row_sha256": "0" * 64}, {"matrix_row_bytes": 227},
                       {"indices": case["indices"][::-1]}, {"matrix_row_id": 1}):
            self.assertStop("bootstrap_fixture_matrix_row", verify_fixture_row, MATRIX,
                            {**case, **change})

    def check_exacts(self, naive, want):
        for name, exact in naive_exacts(naive).items():
            self.assertStrict(want[name]["exact"], exact)
            self.assertStrict(want[name]["value"], None if exact is None else
                              exact["numerator"] / exact["denominator"])

    def test_wrong_literal_fraction_is_detected(self):
        items = self.components(False)
        case = FIX["bootstrap"]["replicate_cases"][0]
        naive = naive_replicate([item["rows"] for item in items], case["indices"])
        for name in ("delta_valid", "delta_all", "delta_pp", "delta_macro_recall"):
            want = copy.deepcopy(case["expected"])
            self.check_exacts(naive, want)
            want[name]["exact"]["numerator"] = 0
            with self.assertRaises(AssertionError):
                self.check_exacts(naive, want)

    def check_equivalence(self, complementary):
        items, rows, groups, order = self.prepare(complementary)
        cases = FIX["bootstrap"]["replicate_cases"]
        expected = (FIX["bootstrap_complementary"] if complementary
                    else FIX["bootstrap"])["replicate_cases"]
        self.assertEqual([c["case_id"] for c in cases], [c["case_id"] for c in expected])
        index = np.array([case["indices"] for case in cases], dtype=np.uint16)
        stats = NUM.component_statistics(rows, groups, order)
        sums = NUM.bootstrap_statistics(index, stats)
        self.assertEqual(sums.dtype, np.int64)
        values = NUM.replicate_estimands(sums)
        names = list(NUM.STATISTICS)
        for i, case in enumerate(expected):
            with self.subTest(case["case_id"]):
                got = dict(zip(names, sums[i].tolist()))
                naive = naive_replicate([item["rows"] for item in items], cases[i]["indices"])
                want = case["expected"]
                blocks = {"class_supports": "support_", "h_class_correct": "h_correct_",
                          "d_class_correct": "d_correct_"}
                for key in ("n", "paired_valid", "per_protocol"):
                    self.assertEqual((got[key], naive[key]), (want[key], want[key]))
                for key, prefix in blocks.items():
                    self.assertEqual([got[prefix + label] for label in LABELS], want[key])
                    self.assertEqual(naive[key], want[key])
                triples = (("delta_valid", "sum_valid", "paired_valid"),
                           ("delta_all", "sum_all", "n"), ("delta_pp", "sum_pp", "per_protocol"))
                for position, (name, total, size) in enumerate(triples):
                    self.assertEqual(naive["sums"][position], got[total])
                    self.assertEqual(want[name]["evidence"],
                                     [{"numerator": got[total], "denominator": got[size]}])
                self.assertEqual(want["delta_macro_recall"]["evidence"], [
                    {"numerator": d - h, "denominator": s} for d, h, s in
                    zip(naive["d_class_correct"], naive["h_class_correct"],
                        naive["class_supports"])])
                self.check_exacts(naive, want)
                for name, (numbers, defined) in values.items():
                    reference = naive["values"][name]
                    self.assertEqual(bool(defined[i]), reference is not None)
                    self.assertEqual(bool(defined[i]), want[name]["exact"] is not None)
                    if reference is not None:
                        self.assertEqual(float(numbers[i]), reference)  # exact, no tolerance

    def test_equivalence_base(self):
        self.check_equivalence(False)

    def test_equivalence_complementary(self):
        self.check_equivalence(True)

    def test_batch_size_invariance(self):
        _, rows, groups, order = self.prepare(True)
        stats = NUM.component_statistics(rows, groups, order)
        reference = NUM.bootstrap_statistics(MATRIX[:1003], stats, 1003)
        for size in (1, 7, 1000, 5000):
            self.assertTrue(np.array_equal(
                NUM.bootstrap_statistics(MATRIX[:1003], stats, size), reference))

    def test_no_uint16_overflow(self):
        row = {"gold": "neutral", "h_label": "entailment", "d_label": "neutral",
               "h_manipulation": True, "d_manipulation": True}
        rows, groups = [row] * 748, ["big"] * 748
        for i in range(113):
            rows.append(row)
            groups.append("g%d" % i)
        order = NUM.canonical_components(list(range(861)), groups)
        stats = NUM.component_statistics(rows, groups, order)
        sums = NUM.bootstrap_statistics(np.zeros((1, 114), dtype=np.uint16), stats)
        self.assertEqual(int(sums[0, 0]), 748 * 114)  # 85272 > 65535
        self.assertEqual(int(sums[0, NUM.STATISTICS.index("sum_all")]), 748 * 114)

    def test_bad_matrices(self):
        check = NUM.require_index_matrix
        good = MATRIX[:3].copy()
        check(good, 3, 114)
        bad = good.copy()
        bad[1, 5] = 114
        for matrix in (bad, good.astype(np.int64), good[:, :113], good[:2], good.tolist()):
            self.assertStop("numeric_input_contract", check, matrix, 3, 114)


class T08Intervals(Case):
    def test_interval_cases(self):
        self.assertEqual(len(FIX["interval_cases"]), 10)
        for case in FIX["interval_cases"]:
            with self.subTest(case["case_id"]):
                recipe = case["recipe"]
                defined = np.ones(50000, dtype=bool)
                if "finite_prefix" in recipe:
                    values = np.full(50000, recipe["finite_value"], dtype=np.float64)
                    defined[recipe["finite_prefix"]:] = False
                else:
                    values = np.repeat(np.array(recipe["values"], dtype=np.float64),
                                       recipe["repeat_each"])
                block = NUM.estimand_inference(values, defined, True)
                if "unadjusted_bounds" in case["expected"]:
                    # The contract lists this one case in an abbreviated form.
                    self.assertStrict({
                        "finite_count": block["finite_count"],
                        "unadjusted_bounds": block["unadjusted"]["bounds"],
                        "bonferroni_bounds": block["bonferroni"]["bounds"],
                        "nominal_evidence": block["nominal_evidence"]["value"],
                        "familywise_confirmed": block["familywise_confirmed"]["value"],
                    }, case["expected"])
                else:
                    self.assertStrict(block, case["expected"])
                self.assertStrict(NUM.estimand_inference(values, defined, False), {
                    key: block[key] for key in ("finite_count", "finite_fraction", "unadjusted")})

    def test_interpolation(self):
        case = FIX["quantile_interpolation_case"]
        values = np.concatenate([np.full(run["count"], run["value"], dtype=np.float64)
                                 for run in case["recipe"]["sorted_runs"]])
        block = NUM.estimand_inference(values, np.ones(50000, dtype=bool), True)
        bounds = block["unadjusted"]["bounds"] + block["bonferroni"]["bounds"]
        self.assertEqual(bounds, case["expected_bounds"])
        self.assertEqual(bounds, [float(np.quantile(values, q, method="linear"))
                                  for q in case["q"]])
        self.assertStrict(
            [block["nominal_evidence"]["value"], block["familywise_confirmed"]["value"],
             block["nominal_direction"]["value"], block["adjusted_direction"]["value"],
             block["adjusted_direction"]["reason"]],
            [case["expected_nominal_evidence"], case["expected_familywise_confirmed"],
             case["expected_unadjusted_direction"], case["expected_adjusted_direction"],
             case["expected_adjusted_direction_reason"]])

    def test_undefined_slots_never_enter(self):
        values = np.linspace(-0.5, 0.7, 50000)
        defined = np.ones(50000, dtype=bool)
        defined[::25] = False
        polluted = values.copy()
        polluted[~defined] = np.nan
        block = NUM.estimand_inference(polluted, defined, True)
        self.assertEqual(block["finite_count"], 48000)
        self.assertEqual(block["unadjusted"]["bounds"], [
            float(np.quantile(values[defined], q, method="linear")) for q in (0.025, 0.975)])

    def test_nonfinite_defined_value(self):
        for bad in (float("nan"), float("inf")):
            values = np.zeros(50000)
            values[7] = bad
            self.assertStop("numeric_nonfinite", NUM.estimand_inference, values,
                            np.ones(50000, dtype=bool), True)


class T09Payload(Case):
    def golden_payload(self):
        case = FIX["assembled_payload_case"]
        rows = []
        for i, row in enumerate(case["rows"]):
            labels = [row[name] for name in ("H-base", "H-direct", "H-matched", "D-matched")]
            rows.append(normalized_row(
                i, "synthetic_component", row["gold"], labels,
                (row["d_rule_state"], row["d_rule_label"]),
                case["h_diagnostics_recipe"]["sentence_count_each"],
                case["d_diagnostics_recipe"]["inactive_branch_by_row"][i],
                row["inactive_field_compliant"]))
        baseline = [row["baseline"] for row in case["baseline_rows"]]
        models = [NUM.model_block(name, rows, baseline, constant_replicates())
                  for name in reversed(case["model_ids"])]
        return NUM.assemble_payload(4, 1, models, NUM.baseline_block(
            [{"gold": row["gold"], "baseline": row["baseline"]}
             for row in case["baseline_rows"]]))

    def test_golden_bytes(self):
        payload = self.golden_payload()
        self.assertStrict(payload, GOLDEN)
        self.assertEqual(NUM.aggregate_bytes(payload), RAW["golden"])
        self.assertEqual(schema_errors(payload, SCHEMA), [])

    def test_serialization_cases(self):
        kinds = {"nonfinite_nan": float("nan"), "nonfinite_infinity": float("inf")}
        for case in FIX["serialization_cases"]:
            with self.subTest(case["case_id"]):
                if "expected_stop" in case:
                    self.assertStop(case["expected_stop"], NUM.serialize,
                                    {"a": [kinds[case["case_id"]]]})
                else:
                    self.assertEqual(NUM.serialize([case["input"]]), b"[\n  0.0\n]\n")
        self.assertStop("numeric_input_contract", NUM.serialize, {"a": np.float64(1.0)})
        self.assertStop("numeric_input_contract", NUM.serialize, {"a": (1, 2)})
        self.assertStop("numeric_input_contract", NUM.serialize, {1: "a"})

    @staticmethod
    def coherent_looking_defects():
        """Locally consistent blocks refuted only by counts in another block."""
        quarter, zero, one = (ratio_estimate(k, 4) for k in (1, 0, 4))

        def moved_transition(m):
            m["transitions"]["matrix"][0][0] = 0
            m["transitions"]["matrix"][1][1] = 2

        def lost_correct_pair(m):
            m["primary"]["h_class_correct"][0] = m["primary"]["d_class_correct"][0] = 0

        def moved_support(m):
            primary = m["primary"]
            primary["class_supports"] = [0, 2, 1, 1]
            primary["h_class_correct"] = [0, 2, 1, 1]
            primary["d_class_correct"] = [0, 2, 1, 1]
            primary["delta_macro_recall"] = {
                "value": None, "exact": None, "reason": "zero_class_support",
                "evidence": [{"numerator": 0, "denominator": d} for d in (0, 2, 1, 1)]}

        def contrast(m):
            m["secondary"]["contrasts"][0].update(first_accuracy=zero, second_accuracy=zero)

        def invalid_on_pb(m):
            block = NUM.baseline_comparison_block("H-base", [
                {"gold": label, "baseline": label, "llm": None}
                for label in ("entailment", "neutral", "contradiction")])
            m["baseline_comparison"][0] = block

        def all_pairs_not_finite(m):
            for name in ("delta_valid", "delta_pp", "delta_macro_recall"):
                finite(name, 49999)(m)

        def finite(name, count):
            def apply(m):
                m["inference"]["estimands"][name].update(
                    finite_count=count, finite_fraction=ratio_estimate(count, 50000))
            return apply

        return {
            "transition margins": moved_transition,
            "paired correct counts": lost_correct_pair,
            "paired support by gold": moved_support,
            "per-protocol numerator": lambda m: m["primary"].update(delta_pp=quarter),
            "H manipulation": lambda m: m["diagnostics"]["h_matched"].update(manipulation=zero),
            "D manipulation": lambda m: m["diagnostics"]["d_matched"].update(manipulation=zero),
            "contrast accuracy": contrast,
            "agreement": lambda m: m["secondary"].update(agreement=zero, disagreement=one),
            "invalid on P_B": invalid_on_pb,
            "finite Delta_all": finite("delta_all", 49999),
            "finite Delta_valid below PP": finite("delta_valid", 49999),
            "finite PP with equal populations": finite("delta_pp", 49999),
            "finite macro with one component": finite("delta_macro_recall", 49999),
            "finite Delta_valid with all rows paired": all_pairs_not_finite,
        }

    def test_validation_accepts_correct_random_payloads(self):
        """Small and degenerate populations sit exactly on the count limits."""
        rng = random.Random(20260002)
        label = lambda p: None if rng.random() < p else LABELS[rng.randrange(4)]
        for trial in range(60):
            n = 1 + trial % 12
            size = 1 if trial % 5 == 0 else rng.randrange(1, n + 1)
            missing = (0.0, 0.2, 0.6, 1.0)[trial % 4]
            groups = ["g%d" % (i if i < size else rng.randrange(size)) for i in range(n)]
            golds = [LABELS[rng.randrange(4)] for _ in range(n)]
            baseline = [None if rng.random() < missing / 2 else
                        ("entailment", "neutral", "contradiction")[rng.randrange(3)]
                        for _ in range(n)]
            order = NUM.canonical_components(list(range(n)), groups)
            index = np.random.default_rng(trial).integers(
                0, size, (50000, size)).astype(np.uint16)
            blocks = []
            for m in range(4):
                rows = []
                for i in range(n):
                    state = ("valid", "valid", "invalid", "not_evaluable")[rng.randrange(4)]
                    rows.append(normalized_row(
                        i, groups[i], golds[i], [label(missing) for _ in range(4)],
                        (state, LABELS[rng.randrange(4)] if state == "valid" else None),
                        (None, 0, 2, 4)[rng.randrange(4)],
                        ("determinate", "indeterminate")[rng.randrange(2)],
                        rng.random() < 0.5, rng.random() > missing, rng.random() > missing))
                pairs = [{"gold": r["gold"], "h_label": r["conditions"][2]["label"],
                          "d_label": r["conditions"][3]["label"],
                          "h_manipulation": r["conditions"][2]["h_manipulation_applied"],
                          "d_manipulation": r["conditions"][3]["d_manipulation_applied"]}
                         for r in rows]
                stats = NUM.component_statistics(pairs, groups, order)
                blocks.append(NUM.model_block("m%d" % m, rows, baseline, NUM.replicate_estimands(
                    NUM.bootstrap_statistics(index, stats))))
            payload = NUM.assemble_payload(n, size, blocks, NUM.baseline_block(
                [{"gold": g, "baseline": b} for g, b in zip(golds, baseline)]))
            with self.subTest(trial):
                NUM.validate_payload(payload)
                self.assertEqual(schema_errors(payload, SCHEMA), [])

    def test_validation_rejects_each_defect(self):
        def edit(path, value):
            def apply(payload):
                target = payload
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = value
            return apply

        model = ("models", 0)
        primary = model + ("primary",)
        valid = model + ("inference", "estimands", "delta_valid")
        defects = {
            "false instead of null reason": edit(primary + ("delta_valid", "reason"), False),
            "integer value": edit(primary + ("delta_valid", "value"), 0),
            "wrong value": edit(primary + ("delta_all", "value"), 0.5),
            "wrong exact": edit(primary + ("delta_all", "exact", "denominator"), 2),
            "wrong evidence": edit(primary + ("delta_pp", "evidence", 0, "denominator"), 3),
            "null prominence": edit(primary + ("delta_all_same_prominence",), None),
            "null robustness": edit(primary + ("robust_to_invalid_handling", "value"), None),
            "support": edit(primary + ("class_supports", 0), 2),
            "transition cell": edit(model + ("transitions", "matrix", 0, 0), 2),
            "group count": edit(
                model + ("transitions", "groups", "into_neutral", "harmful"), 1),
            "condition order": lambda p: p["models"][0]["conditions"].reverse(),
            "confusion cell": edit(model + ("conditions", 0, "confusion_all", 0, 0), 2),
            "label share": edit(model + ("conditions", 1, "label_shares_all", 0, "value"), 0.3),
            "missing zero bin rule": edit(
                model + ("diagnostics", "h_matched", "histogram", 0, "count"), 0),
            "branch order": lambda p: p["models"][0]["diagnostics"]["d_matched"][
                "inactive_field_compliance"].reverse(),
            "D-rule state": edit(
                model + ("secondary", "d_rule_state_counts", "valid"), 3),
            "contrast orientation": edit(
                model + ("secondary", "contrasts", 0, "first"), "H-direct"),
            "Q": edit(model + ("secondary", "q"), 3),
            "comparison matrix": edit(
                model + ("baseline_comparison", 0, "llm_pb", "matrix", 0, 0), 0),
            "baseline table": edit(("baseline", "four_by_three", "matrix", 0, 0), 2),
            "indicator null": edit(valid + ("nominal_evidence", "value"), None),
            "direction": edit(valid + ("nominal_direction", "value"), "positive"),
            "interval order": edit(valid + ("unadjusted", "bounds"), [0.1, 0.0]),
            "interval integers": edit(valid + ("unadjusted", "bounds"), [0, 0]),
            "finite count": edit(valid + ("finite_count",), 47499),
            "replicates": edit(model + ("inference", "b"), 49999),
            "extra root key": edit(("note",), "x"),
            "extra nested key": edit(primary + ("note",), 1),
            "missing key": lambda p: p["models"][0]["primary"].pop("delta_pp"),
            "missing model": lambda p: p["models"].pop(),
            "model order": lambda p: p["models"].reverse(),
            "duplicate model": edit(("models", 1, "model_id"), GOLDEN["models"][0]["model_id"]),
            "class order": lambda p: p["class_orders"]["four_labels"].reverse(),
            "population": edit(("population", "test_rows"), 5),
            "cross-model null": edit(
                ("across_models", "directionally_consistent", "value"), None),
        }
        for name, apply in defects.items():
            with self.subTest(name):
                payload = copy.deepcopy(GOLDEN)
                apply(payload)
                self.assertStop("numeric_input_contract", NUM.validate_payload, payload)
        for name, apply in self.coherent_looking_defects().items():
            with self.subTest(name):
                payload = copy.deepcopy(GOLDEN)
                apply(payload["models"][0])
                self.assertStop("numeric_input_contract", NUM.validate_payload, payload)
        payload = copy.deepcopy(GOLDEN)
        payload["models"][0]["transitions"]["identity"]["group_net_sum"] = 1
        self.assertStop("transition_identity", NUM.validate_payload, payload)
        payload = copy.deepcopy(GOLDEN)
        payload["models"][0]["primary"]["delta_all"]["value"] = float("nan")
        self.assertStop("numeric_nonfinite", NUM.validate_payload, payload)
        NUM.validate_payload(copy.deepcopy(GOLDEN))


class T10ProductionSize(Case):
    @classmethod
    def setUpClass(cls):
        cls.models, cls.baseline, cls.ids = production_inputs()
        cls.payload = NUM.compute_aggregate(cls.models, cls.baseline, MATRIX, cls.ids)

    def test_schema_order_and_determinism(self):
        self.assertEqual(schema_errors(self.payload, SCHEMA), [])
        self.assertEqual([m["model_id"] for m in self.payload["models"]], sorted(self.ids))
        first = NUM.aggregate_bytes(self.payload)
        models, baseline, ids = production_inputs()
        second = NUM.aggregate_bytes(NUM.compute_aggregate(models, baseline, MATRIX, ids))
        self.assertEqual(first, second)
        self.assertTrue(first.endswith(b"}\n") and not first.endswith(b"\n\n"))

    def test_production_entry_validates_payload(self):
        def refuse(payload):
            raise NUM.NumericStop("synthetic_trap")

        with patch.object(NUM, "validate_payload", refuse):
            self.assertStop("synthetic_trap", NUM.compute_aggregate,
                            self.models, self.baseline, MATRIX, self.ids)

    def test_input_unchanged(self):
        self.assertEqual(production_inputs(), (self.models, self.baseline, self.ids))

    def test_intervals_against_direct_gathering(self):
        """Sum the 114 selected components directly, without multiplicities."""
        for model in self.models:
            groups, table = [], []
            for row in model["rows"]:
                if row["group_id"] not in groups:
                    groups.append(row["group_id"])
                    table.append([0] * 14)
                line = table[groups.index(row["group_id"])]
                h, d = row["conditions"][2], row["conditions"][3]
                difference = (d["label"] == row["gold"]) - (h["label"] == row["gold"])
                line[0] += 1
                line[1] += difference
                if h["prediction_valid"] and d["prediction_valid"]:
                    line[2] += 1
                    line[3] += difference
                    line[6 + LABELS.index(row["gold"])] += 1
                    line[10 + LABELS.index(row["gold"])] += difference
                    if h["h_manipulation_applied"] and d["d_manipulation_applied"]:
                        line[4] += 1
                        line[5] += difference
            total = np.array(table, dtype=np.int64)[MATRIX.astype(np.int64)].sum(axis=1)
            replicates = {"delta_all": total[:, 1] / total[:, 0],
                          "delta_valid": total[:, 3] / total[:, 2],
                          "delta_pp": total[:, 5] / total[:, 4]}
            shares = [total[:, 10 + c] / total[:, 6 + c] for c in range(4)]
            replicates["delta_macro_recall"] = (
                (shares[0] + shares[1]) + shares[2] + shares[3]) / 4.0
            block = next(m for m in self.payload["models"]
                         if m["model_id"] == model["model_id"])["inference"]["estimands"]
            for name, values in replicates.items():
                with self.subTest(model["model_id"], estimand=name):
                    self.assertEqual(block[name]["finite_count"], 50000)
                    self.assertEqual(block[name]["unadjusted"]["bounds"], [
                        float(np.quantile(values, q, method="linear")) for q in (0.025, 0.975)])
            self.assertEqual(block["delta_valid"]["bonferroni"]["bounds"], [
                float(np.quantile(replicates["delta_valid"], q, method="linear"))
                for q in (0.00625, 0.99375)])

    def test_null_flags_count_as_not_true(self):
        for model in self.models:
            expected = sum(
                r["conditions"][2]["prediction_valid"] and r["conditions"][3]["prediction_valid"]
                and r["conditions"][2]["h_manipulation_applied"] is True
                and r["conditions"][3]["d_manipulation_applied"] is True for r in model["rows"])
            block = next(m for m in self.payload["models"] if m["model_id"] == model["model_id"])
            self.assertEqual(block["primary"]["per_protocol"], expected)

    def test_input_defects_stop(self):
        def row(models, baseline, ids):
            return models[1]["rows"][10]

        def drop_row(m, b, i):
            m[1]["rows"].pop()

        def swap_rows(m, b, i):
            for model in m:
                model["rows"][3], model["rows"][4] = model["rows"][4], model["rows"][3]
            b[3], b[4] = b[4], b[3]

        def missing_plus_extra(m, b, i):
            m[2]["rows"][-1]["row_id"] += 1

        def merge_groups(m, b, i):
            for model in m:
                for item in model["rows"]:
                    if item["group_id"] == "g005":
                        item["group_id"] = "g006"

        defects = {
            "860 rows": drop_row,
            "boolean row ID in a later model": lambda m, b, i: m[1]["rows"][0].update(
                row_id=True),
            "float row ID in a later model": lambda m, b, i: m[1]["rows"][0].update(row_id=1.0),
            "rows out of order": swap_rows,
            "one missing and one extra row": missing_plus_extra,
            "113 components": merge_groups,
            "gold differs between models": lambda m, b, i: row(m, b, i).update(
                gold=LABELS[(LABELS.index(row(m, b, i)["gold"]) + 1) % 4]),
            "gold vocabulary": lambda m, b, i: row(m, b, i).update(gold="Neutral"),
            "valid without label": lambda m, b, i: row(m, b, i)["conditions"][0].update(
                prediction_valid=True, label=None),
            "invalid with label": lambda m, b, i: row(m, b, i)["conditions"][0].update(
                prediction_valid=False, label="neutral"),
            "integer flag": lambda m, b, i: row(m, b, i)["conditions"][0].update(
                schema_compliant=1),
            "null fence flag": lambda m, b, i: row(m, b, i)["conditions"][0].update(
                fence_stripped=None),
            "condition order": lambda m, b, i: row(m, b, i)["conditions"].reverse(),
            "within-two contradicts count": lambda m, b, i: row(m, b, i)["conditions"][2].update(
                assessment_sentence_count=3, assessment_within_two_sentences=True),
            "D-rule invalid with label": lambda m, b, i: row(m, b, i).update(
                d_rule={"state": "invalid", "label": "neutral"}),
            "mismatched inactive branch": lambda m, b, i: row(m, b, i)["conditions"][3].update(
                inactive_field_compliance={
                    "reference_status": "determinate", "compliant": True,
                    "inactive_field": "relation_if_reference_is_determinate"}),
            "extra row key": lambda m, b, i: row(m, b, i).update(text="x"),
            "baseline row missing": lambda m, b, i: b.pop(),
            "baseline wrong status": lambda m, b, i: b[0].update(status="ok"),
            "baseline ambiguous label": lambda m, b, i: b[0].update(
                status="evaluable", label="ambiguous"),
            "baseline overlength with label": lambda m, b, i: b[0].update(
                status="not_evaluable_overlength", label="neutral"),
            "three models": lambda m, b, i: m.pop(),
            "unexpected model": lambda m, b, i: m[0].update(model_id="synthetic/other"),
            "duplicate model": lambda m, b, i: m[0].update(model_id=m[1]["model_id"]),
        }
        for name, apply in defects.items():
            with self.subTest(name):
                models, baseline, ids = copy.deepcopy((self.models, self.baseline, self.ids))
                apply(models, baseline, ids)
                self.assertStop("numeric_input_contract", NUM.compute_aggregate,
                                models, baseline, MATRIX, ids)
        self.assertStop("numeric_input_contract", NUM.compute_aggregate, self.models,
                        self.baseline, MATRIX[:49999], self.ids)


# ===========================================================================
# I/O, parser, integrity and gold groups (completion specification section 9)
# ===========================================================================

SECRET = "INVENTEDTEXT"
WORDS = {"H-base": 1, "H-direct": 1, "H-matched": 2, "D-matched": 4}    # JSON members
OPENED = []
WATCHING = [False]


def watch_opened_files(event, arguments):
    if WATCHING[0] and event == "open":
        OPENED.append(str(arguments[0]))


def file_identity(path):
    """The same for every name of one file."""
    try:
        status = os.stat(path)
    except (OSError, ValueError):
        return None
    return status.st_dev, status.st_ino


def load_source(name, raw, path):
    module = types.ModuleType(name)
    module.__file__ = str(path)
    sys.modules[name] = module
    exec(compile(raw, str(path), "exec", dont_inherit=True), module.__dict__)
    return module


def truth_rows():
    header, *lines = RAW["truth"].decode("ascii").splitlines()
    names = header.split(",")
    return [dict(zip(names, line.split(","))) for line in lines]


def invented_reply(model_id, condition, number):
    """(generated text, ends with EOS, expected parse) written without the parser."""
    rng = random.Random(f"{model_id}|{condition}|{number}")
    label, roll = LABELS[rng.randrange(4)], rng.randrange(18)
    expected = {"prediction_valid": True, "label": label, "schema_compliant": True,
                "fence_stripped": False}
    rule = {"state": "not_evaluable", "label": None}
    members = []
    if condition == "H-matched":
        count = rng.randrange(4)
        members = [("assessment", " ".join(["Invented."] * count))]
        expected.update(h_manipulation_applied=count > 0, assessment_sentence_count=count,
                        assessment_within_two_sentences=count <= 2)
    if condition == "D-matched":
        row = TRUTH_ROWS[rng.randrange(24)]
        members = [(name, row[name]) for name in (
            "reference_status", "relation_if_reference_is_determinate",
            "relevant_under_some_plausible_resolution")]
        rule = ({"state": "valid", "label": row["d_rule"]} if row["d_rule_valid"] == "true"
                else {"state": "invalid", "label": None})
        expected.update(d_manipulation_applied=True, inactive_field_compliance={
            "reference_status": row["reference_status"],
            "inactive_field": row["inactive_field"],
            "compliant": row["inactive_field_compliant"] == "true"})
    flag = {"H-matched": "h_manipulation_applied",
            "D-matched": "d_manipulation_applied"}.get(condition)

    def not_applied():
        if flag:
            expected[flag] = False

    def no_intermediate():
        not_applied()
        if condition == "H-matched":
            expected.update(assessment_sentence_count=None,
                            assessment_within_two_sentences=None)
        if condition == "D-matched":
            expected.update(inactive_field_compliance=None)
            rule.update(state="not_evaluable", label=None)

    def invalid():
        expected.update(prediction_valid=False, label=None, schema_compliant=False)

    members.append(("label", label))
    fence, ends = False, roll != 7
    if roll == 0:    # not JSON
        invalid()
        no_intermediate()
        limit = number % 2 == 0
        return ("x" * 256 if limit else SECRET + " not json"), not limit, expected, rule
    if roll == 1:    # duplicated label
        members.append(("label", label))
        invalid()
        not_applied()
    elif roll == 2:
        fence = expected["fence_stripped"] = True
    elif roll == 3 and flag:    # decision before the intermediate fields
        members.insert(0, members.pop())
        expected["schema_compliant"] = False
        not_applied()
    elif roll == 4:
        members.append(("note", "x"))
        expected["schema_compliant"] = False
    elif roll == 5:    # no alias or case repair
        members[-1] = ("label", label.capitalize())
        invalid()
    elif roll == 6 and flag:    # first intermediate field missing
        members.pop(0)
        expected["schema_compliant"] = False
        no_intermediate()
    text = "{" + ", ".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in members) + "}"
    return (f"```json\n{text}\n```" if fence else text), ends, expected, rule


def fake_model(ids):
    """Generated IDs of the fake models of the runner tests: one ID per character."""
    prompt = "".join(chr(token - 10) for token in ids[1:])
    model_id, condition = re.match(r"<(.+?)>(.+?)\|", prompt).groups()
    number = int(re.search(SECRET + r" (\d+)", prompt)[1])
    text, ends, _, _ = invented_reply(model_id, condition, number)
    assert len(text) <= 256 and not (ends and len(text) == 256)
    return [ord(letter) + 10 for letter in text] + [2] * ends


def invented_rows(count):
    """Row 3 holds characters that are line boundaries for str.splitlines only."""
    rows = RUNNER_TESTS.invented_rows(
        count, {7: 512 - 3 - len(SECRET) - 2, 8: 512 - 3 - len(SECRET) - 1})
    if count > 3:
        rows[3]["premise"] = "one\u2028two\u0085three"
    return rows


def invented_gold(number):
    return LABELS[random.Random(f"gold {number}").randrange(4)]


def invented_sources(rows, groups=114):
    """Dataset lines and split table of 1143 rows around the given test rows."""
    test = {row["row_id"]: (number, row) for number, row in enumerate(rows)}
    lines, table, dev = [], [], 0
    for row_id in range(1143):
        if row_id in test:
            number, row = test[row_id]
            label, split, group = invented_gold(number), "test", f"g{number * 37 % groups:03d}"
            texts = {name: row[name] for name in ("hypothesis", "premise", "source")}
        else:
            label, split, group = "neutral", "dev", f"d{dev % 38:02d}"
            texts = {"hypothesis": f"dev {row_id}", "premise": "p", "source": "s"}
            dev += 1
        lines.append({**texts, "label": label})
        table.append([str(row_id), group, split, label, texts["source"], "unused"])
    return lines, table


def dataset_bytes(lines):
    return "".join((line if type(line) is str else json.dumps(line)) + "\n"
                   for line in lines).encode("utf-8")


def split_bytes(table, header=("row_id", "group_id", "split", "label", "source",
                               "exact_record_hash")):
    return "".join(",".join(values) + "\r\n" for values in (header, *table)).encode("utf-8")


class AnalysisLab(RUNNER_TESTS.Lab):
    """The invented study of the runner tests, with the analysis files added."""

    def build_files(self):
        self.put(ENTRY, RAW["entry"])
        self.put("c1_analysis_numeric_v1.py", RAW["module"])
        self.put("c1_analysis_io_v1.py", RAW["io"])
        self.put(TRUTH, RAW["truth"])
        self.put(FROZEN["matrix"][0], RAW["matrix"])
        super().build_files()

    def install_fakes(self):
        super().install_fakes()

        def trap():
            raise AssertionError("runner_sha256 was called")
        sys.modules["c1_fakes"].r23.update(
            load_truth_table=RUNNER_TESTS.STUDY["r23_module"].load_truth_table,
            runner_sha256=trap)

    def commit_manifest(self, campaign):
        """P7. Returns the commit."""
        raw = (campaign.root / "closure/output_manifest.json").read_bytes()
        self.put(COMMITTED_MANIFEST, raw)
        return self.commit_paths(COMMITTED_MANIFEST)

    def commit_paths(self, *paths):
        self.git("add", "--", *paths)
        self.git("commit", "-q", "--allow-empty", "-m", "invented P7")
        return self.git("rev-parse", "HEAD").decode().strip()


class Gold:
    """Two invented locked files."""

    def __init__(self, folder, rows, groups=114):
        self.folder = Path(folder)
        self.folder.mkdir()
        self.dataset, self.split = self.folder / "dataset.jsonl", self.folder / "split.csv"
        self.lines, self.table = invented_sources(rows, groups)
        self.write()

    def write(self, dataset=None, split=None):
        self.dataset.write_bytes(dataset_bytes(self.lines) if dataset is None else dataset)
        self.split.write_bytes(split_bytes(self.table) if split is None else split)

    def hashes(self):
        return {"dataset": sha(self.dataset.read_bytes()), "split": sha(self.split.read_bytes())}


def relink(campaign, gates=True):
    """Recompute every hash that binds one campaign file to another."""
    listings = []
    for folder in (item for item in campaign.segments() if item.is_dir()):
        def rewrite(name, change):
            """Keep the bytes when no hash changes."""
            path = folder / name
            try:
                before, value = (json.loads(path.read_bytes()) for _ in range(2))
            except (OSError, ValueError):
                return
            change(value)
            if value != before:
                path.write_bytes(RUNNER_TESTS.dump(value))

        def files(exclude=()):
            return [{"path": path.name, "bytes": path.stat().st_size,
                     "sha256": sha(path.read_bytes())}
                    for path in sorted(folder.iterdir())
                    if path.is_file() and path.name not in exclude]

        def payloads(value):
            for check in value["checks"]:
                path = campaign.root / PAYLOADS / folder.name / (check["gate"] + ".json")
                if path.exists():
                    check["report_sha256"] = sha(path.read_bytes())
        rewrite("segment_metadata.json", lambda value: value.update(earlier_segments=listings))
        if gates:
            rewrite("gate_report.json", payloads)
        rewrite("segment_close.json",
                lambda value: value.update(files=files(("segment_close.json",))))
        listings = listings + [{"segment": folder.name, "files": files()}]
    path = campaign.root / "closure/output_manifest.json"
    manifest = json.loads(path.read_bytes())
    inventory = []
    for item in campaign.root.rglob("*"):
        if item.is_file() and item != path:
            raw = item.read_bytes()
            inventory.append({
                "path": item.relative_to(campaign.root).as_posix(), "sha256": sha(raw),
                "bytes": len(raw),
                "lines": raw.count(b"\n") + (1 if raw and raw[-1:] != b"\n" else 0)})
    manifest["inventory"] = sorted(inventory, key=lambda item: item["path"])
    listed = {item["path"]: item["sha256"] for item in inventory}
    manifest["identities"]["test_input_sha256"] = listed["inputs/refnli_test_inputs.jsonl"]
    path.write_bytes(RUNNER_TESTS.dump(manifest))


def edit_json(path, change):
    value = json.loads(path.read_bytes())
    change(value)
    path.write_bytes(RUNNER_TESTS.dump(value))


class CampaignCase(RUNNER_TESTS.Case):
    """Runs the real entry on campaign folders written by the real runner."""
    maxDiff = 2000

    def setUp(self):
        super().setUp()
        LAB.world.answer = fake_model
        self.patches = 0

    def p8(self, campaign, commit, gold, change=None, options=None, rows=3):
        """(exit code, console, whether a source was opened)."""
        entry = load_source("c1_analysis_entry", RAW["entry"], LAB.root / ENTRY)
        original, hashes = entry.load_modules, gold.hashes()

        def configured(root):
            result = original(root)
            module = result[-1]
            module.FIXED_SHA256 = {path: LAB.files[path] for path in module.FIXED_SHA256}
            module.SOURCE_SHA256 = dict(hashes)
            module.MODELS = {name: (f"invented/{name}", "rev") for name in module.MODELS}
            module.TEST_ROWS = rows
            if rows != 861:
                module.SPLIT_COUNTS = {"dev": (1143 - rows, 38), "test": (rows, rows)}
            if change:
                change(module)
            return result
        entry.load_modules = configured
        console = []

        def say(text):
            console.append(text)
            if self.interrupted_message and text.startswith(self.interrupted_message):
                raise KeyboardInterrupt
        arguments = options or [
            "--campaign-root", str(campaign.root), "--p7-commit", commit,
            "--dataset", str(gold.dataset), "--split", str(gold.split)]
        OPENED.clear()
        WATCHING[0] = True
        try:
            code = entry.main(arguments, say)
        finally:
            WATCHING[0] = False
        sources = {file_identity(path) for path in (gold.dataset, gold.split)}
        return code, "\n".join(console), any(file_identity(path) in sources
                                             for path in OPENED)

    def small(self):
        """Interrupted, stopped, inert and completed segments; three rows."""
        if CampaignCase.prepared is None:
            source = RUNNER_TESTS.Campaign(LAB.folder / "small", invented_rows(3))
            self.interrupted_phases(source, 5, 30)
            CampaignCase.prepared = source
            CampaignCase.gold = Gold(LAB.folder / "small_gold", source.rows, 3)
        return self.campaign(source=CampaignCase.prepared)
    prepared = gold = interrupted_message = None

    def interrupted_phases(self, campaign, first, second):
        """P4 in five launches, P5 in two, then P6."""
        self.interrupt_at(campaign, "P4", first)
        campaign.edit(1, "records.jsonl", lambda raw: raw + b'{"partial')
        (campaign.root / "segments/segment_0002").mkdir()
        LAB.world.bos_ok = lambda model_id, ids: False
        self.stops(campaign.resume("P4"), "model_configuration")
        LAB.world.bos_ok = lambda model_id, ids: True
        self.interrupt_at(campaign, "P4", second, lambda name: campaign.run(
            name, "--resume", "system", "--resume-reason", "invented",
            "--storage-inspection", "clean"))
        self.passes(campaign.run("P4", "--resume", "system", "--resume-reason", "invented",
                                 "--storage-inspection", "clean"))
        self.interrupt_at(campaign, "P5", 2)
        self.passes(campaign.resume("P5"))
        self.passes(campaign.run("P6"))

    def stops_before_gold(self, campaign, expected, commit=None, gold=None, **options):
        before = campaign.snapshot()
        code, console, opened = self.p8(campaign, commit or LAB.commit_manifest(campaign),
                                        gold or CampaignCase.gold, **options)
        self.assertEqual((code, console.split("\n")[-1]), (2, "P8 STOP: " + expected), console)
        self.assertFalse(opened)
        self.assertEqual(campaign.snapshot(), before)


class T11Loader(unittest.TestCase):
    def folder(self):
        folder = Path(tempfile.mkdtemp(dir=LAB.folder))
        for name, raw in ((ENTRY, RAW["entry"]), ("c1_analysis_numeric_v1.py", RAW["module"]),
                          ("c1_analysis_io_v1.py", RAW["io"])):
            (folder / name).write_bytes(raw)
        return folder

    def run_entry(self, folder, *arguments, cwd=None, python=("-I", "-B")):
        done = subprocess.run([sys.executable, *python, folder / ENTRY, *arguments],
                              capture_output=True, cwd=cwd or folder)
        return done.returncode, done.stdout.decode().strip(), done.stderr.decode()

    def complete_options(self, folder):
        for name in ("campaign", "a", "b"):
            (folder.parent / name).mkdir(exist_ok=True)
        return ["--campaign-root", folder.parent / "campaign", "--p7-commit", "0" * 40,
                "--dataset", folder.parent / "a" / SECRET, "--split", folder.parent / "b"]

    def test_literals_match_the_study(self):
        entry = load_source("entry_probe", RAW["entry"], HERE / ENTRY)
        self.assertEqual(entry.MODULES, {"c1_analysis_numeric_v1.py": sha(RAW["module"]),
                                         "c1_analysis_io_v1.py": sha(RAW["io"])})
        self.assertEqual(sha(RAW["module"]), NUMERIC_SHA256)
        for path, digest in IO.FIXED_SHA256.items():
            self.assertEqual(sha((PROJECT / path).read_bytes()), digest, path)
        r23, runner = RUNNER_TESTS.STUDY["r23_module"], LAB.runner
        self.assertEqual(IO.PROMPT_MANIFEST_SHA256, r23.MANIFEST_V4_SHA256)
        self.assertEqual(IO.MAX_NEW_TOKENS, r23.MAX_NEW_TOKENS)
        raw = (PROJECT / J11).read_bytes()
        self.assertEqual(sha(raw), r23.J11_POLICY_SHA256)
        family = json.loads(raw)["primary_model_family"]
        self.assertEqual(list(IO.MODELS), family["order"])
        self.assertEqual(IO.MODELS, {item["id"]: (item["repo_id"], item["revision"])
                                     for item in family["models"]})
        baseline = LAB.baseline
        self.assertEqual((IO.NLI_IDENTITY, IO.MAX_NLI_TOKENS, IO.TOLERANCE),
                         ((baseline.REPO_ID, baseline.REVISION), baseline.MAX_TOKENS,
                          baseline.TOLERANCE))
        contract = json.loads((PROJECT / runner.P0_CONTRACT).read_bytes())
        sources = contract["identity_expectations"]["production_source_sha256"]
        self.assertEqual(IO.SOURCE_SHA256, {name: sources[name] for name in IO.SOURCE_SHA256})
        for name in ("LLM_KEYS", "NLI_KEYS", "GATE_SCHEDULE", "INPUT", "P0_REPORT", "PAYLOADS",
                     "MANIFEST", "METADATA", "GATES", "RECORDS", "CLOSE", "FIELDS", "ENVIRONMENT",
                     "RUNNER", "PC5", "J17", "AMENDMENT", "R23", "NLI_MODEL", "NLI_CONDITION"):
            self.assertEqual(getattr(IO, name), getattr(runner, name), name)
        self.assertEqual((IO.TEST_ROWS, IO.DATASET_ROWS, IO.SPLIT_COUNTS),
                         (861, 1143, {"dev": (282, 38), "test": (861, 114)}))

    def test_imports(self):
        """No project import, no random generation, no inference library."""
        allowed = {
            "entry": {"__future__", "argparse", "hashlib", "signal", "sys", "types",
                      "warnings", "pathlib"},
            "io": {"__future__", "csv", "hashlib", "io", "json", "math", "os", "platform", "re",
                   "shutil", "struct", "subprocess", "sys", "traceback", "types",
                   "collections", "dataclasses", "datetime", "pathlib", "numpy", "winreg"}}
        for name, expected in allowed.items():
            tree, imported = ast.parse(RAW[name]), set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imported |= {alias.name for alias in node.names}
                elif isinstance(node, ast.ImportFrom):
                    imported.add(node.module)
            attributes = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
            with self.subTest(name):
                self.assertEqual(imported, expected)
                self.assertFalse(attributes & {"random", "path_hooks", "meta_path"})
                self.assertNotIn(b"sys.path", RAW[name])

    def test_wrong_hash_executes_neither_module(self):
        for name in ("c1_analysis_numeric_v1.py", "c1_analysis_io_v1.py"):
            folder = self.folder()
            (folder / name).write_bytes((folder / name).read_bytes() + b"\n")
            entry = load_source("entry_probe", RAW["entry"], folder / ENTRY)
            kept = {key: sys.modules.pop(key, None)
                    for key in ("c1_analysis_numeric_v1", "c1_analysis_io_v1")}
            try:
                with self.subTest(name), self.assertRaises(entry.Stop) as caught:
                    entry.load_modules(folder)
                self.assertEqual(caught.exception.code, "program_identity")
                self.assertFalse(set(kept) & set(sys.modules))
            finally:
                sys.modules.update({key: module for key, module in kept.items() if module})
        folder = self.folder()
        (folder / "c1_analysis_io_v1.py").unlink()
        self.assertEqual(self.run_entry(folder, *self.complete_options(folder))[:2],
                         (2, "P8 STOP: program_identity"))

    def test_loaded_modules_and_path(self):
        folder = self.folder()
        for name in ("c1_analysis_synthetic_tests_v1.py", "c1_j13_runner_v4.py", "c1_other.py"):
            (folder / name).write_text("raise RuntimeError('never executed')\n")
        entry = load_source("entry_probe", RAW["entry"], folder / ENTRY)
        path, before = list(sys.path), set(sys.modules)
        sources, numeric, module = entry.load_modules(folder)
        self.assertEqual(sys.path, path)
        self.assertLessEqual({name for name in set(sys.modules) - before
                              if name.startswith("c1_")},
                             {"c1_analysis_numeric_v1", "c1_analysis_io_v1"})
        self.assertIs(module.numeric, numeric)
        self.assertIs(sys.modules["c1_analysis_io_v1"], module)
        self.assertEqual(sources, {"c1_analysis_numeric_v1.py": RAW["module"],
                                   "c1_analysis_io_v1.py": RAW["io"]})
        self.assertEqual(sorted(item.name for item in folder.iterdir() if item.is_dir()), [])

    def test_unexpected_analysis_file(self):
        for name in ("c1_analysis_v2.py", "C1_Analysis_extra.txt", "c1_analysis_folder"):
            folder = self.folder()
            (folder / name).mkdir() if name.endswith("folder") else (folder / name).touch()
            with self.subTest(name):
                self.assertEqual(self.run_entry(folder, *self.complete_options(folder)),
                                 (2, "P8 STOP: program_identity", ""))

    def test_false_modules_in_the_folders(self):
        """The launch reaches the path check, so every import worked."""
        folder, other = self.folder(), Path(tempfile.mkdtemp(dir=LAB.folder))
        for place in (folder, other):
            for name in ("json.py", "numpy.py", "csv.py", "c1_j13_runner_v4.py"):
                (place / name).write_text("import os\nos._exit(77)\n")
        for cwd in (folder, other):
            self.assertEqual(self.run_entry(folder, *self.complete_options(folder), cwd=cwd),
                             (2, "P8 STOP: path_contract", ""))

    def test_command_line(self):
        folder = self.folder()
        good = [str(item) for item in self.complete_options(folder)]
        cases = {"none": [], "missing": good[:-2], "repeated": good + good[:2],
                 "unknown": good + ["--x", SECRET], "extra": good + [SECRET],
                 "abbreviated": ["--campaign", *good[1:]], "no value": good[:-1],
                 "help": ["--help"]}
        for name, arguments in cases.items():
            with self.subTest(name):
                self.assertEqual(self.run_entry(folder, *arguments),
                                 (2, "P8 STOP: arguments_invalid", ""))
        self.assertEqual(self.run_entry(folder, *good, python=("-B",)),
                         (2, "P8 STOP: isolated_python_required", ""))

    def test_real_console(self):
        """Exit code and captured warnings when both streams are a Windows console."""
        program = """
import sys, runpy, warnings
entry = runpy.run_path(sys.argv[1], run_name="entry_probe")
kept = []
def analyse(options, root, own, sources, io, messages, say):
    say(type(sys.stdout.buffer.raw).__name__)
    warnings.warn("invented warning")
    kept.append(messages.pending[:])
entry["main"].__globals__["analyse"] = analyse
options = [text for name in ("campaign-root", "p7-commit", "dataset", "split")
           for text in ("--" + name, "x")]
code = entry["main"](options)
with open(sys.argv[2], "w") as target:
    print(code, type(sys.stdout.buffer.raw).__name__, len(kept), "invented warning" in
          kept[0][0], file=target)
"""
        folder = self.folder()
        script, target = LAB.folder / "console_probe.py", LAB.folder / "console_result.txt"
        script.write_text(program, encoding="utf-8")
        hidden = subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW, wShowWindow=0)
        done = subprocess.run([sys.executable, "-I", "-B", script, folder / ENTRY, target],
                              creationflags=subprocess.CREATE_NEW_CONSOLE, startupinfo=hidden,
                              timeout=60)
        self.assertEqual((done.returncode, target.read_text()),
                         (0, "0 _WindowsConsoleIO 1 True\n"))


class T12Parser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        """The real R23 file, through the production adapter."""
        class Study:
            root = PROJECT

            def read(self, path, code, expected):
                raw = (PROJECT / path).read_bytes()
                assert sha(raw) == expected
                return raw
        cls.path = list(sys.path)
        cls.parse = staticmethod(IO.load_parser(Study()))
        cls.module = sys.modules["c1_j13_runner_v4"]

    def test_no_side_effect_and_trap(self):
        self.assertEqual(sys.path, self.path)
        self.assertNotEqual(self.module.__name__, "__main__")

        def trap(*arguments, **options):
            raise AssertionError("forbidden runner function")
        names = ("runner_sha256", "main", "load_dev_rows", "verify_frozen_state", "load_model",
                 "import_runtime")
        with contextlib.ExitStack() as stack:
            for name in names:
                stack.enter_context(patch.object(self.module, name, trap))
            parsed = self.parse("H-base", '{"label": "neutral"}')
        self.assertEqual((len(parsed), parsed["label"]), (17, "neutral"))

    def test_expected_fields(self):
        states = set()
        for model_id in IO.MODELS:
            for condition in NUM.CONDITIONS:
                for number in range(300):
                    text, _, expected, rule = invented_reply(model_id, condition, number)
                    parsed = self.parse(condition, text)
                    with self.subTest(condition, text=text) if any(
                            parsed[k] != v for k, v in expected.items()) else \
                            contextlib.nullcontext():
                        self.assertEqual({key: parsed[key] for key in expected}, expected)
                        if condition == "D-matched":
                            self.assertEqual(IO.d_rule(parsed), rule)
                            states.add((rule["state"], rule["label"]))
        self.assertEqual(len(states), 6)

    def test_each_saved_field_is_compared(self):
        text = invented_reply("m", "D-matched", 1)[0]
        parsed = self.parse("D-matched", text)

        def records(saved):
            return IO.Records([{"model_id": "m", "condition": "D-matched",
                                "raw_generated_text": text, "parse": saved}])
        self.assertEqual(IO.check_parses(records(copy.deepcopy(parsed)), self.parse), [parsed])
        variants = {name: {**parsed, name: "altered"} for name in parsed}
        self.assertEqual(len(variants), 17)
        variants["missing"] = {k: v for k, v in parsed.items() if k != "d_rule"}
        variants["extra"] = {**parsed, "note": None}
        variants["type"] = {**parsed, "fence_stripped": int(parsed["fence_stripped"])}
        variants["nested"] = copy.deepcopy(parsed)
        variants["nested"]["inactive_field_compliance"]["compliant"] ^= True
        for name, saved in variants.items():
            with self.subTest(name), self.assertRaises(IO.Stop) as caught:
                IO.check_parses(records(saved), self.parse)
            self.assertEqual(caught.exception.code, "parse_mismatch")


def expected_models(rows):
    """Numerical input written from the invented design, without reading any record."""
    models = []
    for model_id in LAB.runner.MODELS:
        items = []
        for number, row in enumerate(rows):
            replies = [invented_reply(model_id, name, number) for name in NUM.CONDITIONS]
            items.append({
                "row_id": row["row_id"], "group_id": f"g{number * 37 % 114:03d}",
                "gold": invented_gold(number), "d_rule": replies[3][3],
                "conditions": [{"condition": name, **reply[2]}
                               for name, reply in zip(NUM.CONDITIONS, replies)]})
        models.append({"model_id": model_id, "rows": items})
    baseline = []
    for number, row in enumerate(rows):
        n = row["row_id"]
        logits = [n % 3, 1, n % 2]
        long = number == 8
        baseline.append({
            "row_id": n, "status": "not_evaluable_overlength" if long else "evaluable",
            "label": None if long else ("entailment", "neutral", "contradiction")[
                logits.index(max(logits))]})
    return models, baseline


class T13CompleteCampaign(CampaignCase):
    """14,637 records, 1,143 source rows, 114 groups and the real constants of size."""
    reuse_git = False

    @classmethod
    def setUpClass(cls):
        cls.rows = invented_rows(861)
        cls.gold_files = Gold(LAB.folder / "full_gold", cls.rows)
        cls.expected = expected_models(cls.rows)
        cls.results = {}

    def full(self, name, phases):
        self.use_rows(861)
        campaign = self.campaign(self.rows)
        with patch.object(LAB.runner.os, "fsync"):
            phases(campaign)
        inputs = campaign.snapshot()
        commit = LAB.commit_manifest(campaign)
        code, console, opened = self.p8(campaign, commit, self.gold_files, rows=861)
        self.assertEqual((code, opened), (0, True), console)
        after = campaign.snapshot()
        self.assertEqual({k: v for k, v in after.items() if not k.startswith("analysis")}, inputs)
        self.assertEqual({k for k in after if k.startswith("analysis")}, {
            "analysis", *(str(Path("analysis") / item) for item in (
                "errors.log", IO.AGGREGATE, IO.OPERATIONAL_METADATA))})
        self.check_console(console)
        raw = (campaign.root / "analysis" / IO.AGGREGATE).read_bytes()
        self.results[name] = raw
        for other in self.results.values():
            self.assertEqual(raw, other)
        self.assertEqual((campaign.root / "analysis/errors.log").read_bytes(), b"")
        return campaign, commit, raw

    def check_console(self, console):
        self.assertNotIn(SECRET, console)
        for label in LABELS:
            self.assertNotIn(label, console)
        self.assertNotIn(str(LAB.folder), console)

    def test_uninterrupted(self):
        def phases(campaign):
            for name in ("P4", "P5", "P6"):
                self.passes(campaign.run(name))
        campaign, commit, raw = self.full("uninterrupted", phases)
        models, baseline = self.expected
        self.assertEqual(raw, NUM.aggregate_bytes(NUM.compute_aggregate(
            models, baseline, MATRIX, [item["model_id"] for item in models])))
        self.check_reference(json.loads(raw))
        self.check_metadata(campaign, commit, raw)

        # A second run on the same files, in another folder, gives the same bytes.
        copied = self.campaign(source=campaign)
        code, console, opened = self.p8(copied, commit, self.gold_files, rows=861)
        self.assertEqual((code, console.split("\n")[-1], opened),
                         (2, "P8 STOP: analysis_exists", False))
        shutil.rmtree(copied.root / "analysis")
        self.assertEqual(self.p8(copied, commit, self.gold_files, rows=861)[0], 0)
        self.assertEqual((copied.root / "analysis" / IO.AGGREGATE).read_bytes(), raw)

    def test_interrupted(self):
        """Resumed work, an incomplete line, inert and stopped segments: same results."""
        campaign, _, _ = self.full(
            "interrupted", lambda item: self.interrupted_phases(item, 2000, 9000))
        found = campaign.manifest()["aggregates"]
        self.assertEqual(found["segments"], {"total": 7, "completed": 2, "stopped": 1,
                                             "abrupt": 4, "inert": 2})
        self.assertEqual((found["exposed_segments"], found["possibly_recomputed_keys"],
                          found["incomplete_tails"]), (3, 3, 1))

    def check_reference(self, payload):
        """Point results against the separate row-by-row code of this file."""
        blocks = {item["model_id"]: item for item in payload["models"]}
        for model in self.expected[0]:
            block = blocks[model["model_id"]]
            rows = [{"gold": row["gold"], "h_label": row["conditions"][2]["label"],
                     "d_label": row["conditions"][3]["label"],
                     "h_manipulation": row["conditions"][2]["h_manipulation_applied"],
                     "d_manipulation": row["conditions"][3]["d_manipulation_applied"]}
                    for row in model["rows"]]
            naive = naive_replicate([rows], [0])
            for name, exact in naive_exacts(naive).items():
                self.assertEqual(block["primary"][name]["exact"], exact)
            self.assertEqual((block["primary"]["n"], block["primary"]["paired_valid"],
                              block["primary"]["per_protocol"]),
                             (861, naive["paired_valid"], naive["per_protocol"]))
            self.assertEqual(block["transitions"]["matrix"], transition_oracle(rows)[3])
            for position, found in enumerate(block["conditions"]):
                cells = [(row["gold"], row["conditions"][position]) for row in model["rows"]]
                correct = sum(gold == cell["label"] for gold, cell in cells)
                self.assertEqual(found["accuracy_all"], ratio_estimate(correct, 861))
                self.assertEqual(found["valid_count"],
                                 sum(cell["prediction_valid"] for _, cell in cells))
        self.assertEqual((payload["baseline"]["evaluable"],
                          payload["baseline"]["not_evaluable_overlength"]), (860, 1))

    def check_metadata(self, campaign, commit, raw):
        path = campaign.root / "analysis" / IO.OPERATIONAL_METADATA
        value = json.loads(path.read_bytes())
        self.assertEqual(path.read_bytes(), RUNNER_TESTS.dump(value))
        for name in ("started_at", "finished_at"):
            self.assertRegex(value.pop(name), r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertRegex(value.pop("windows_full_build"), r"^\d+\.\d+$")
        hashes, listed = self.gold_files.hashes(), LAB.files
        self.assertEqual(value, {
            "report_type": "c1_analysis_operational_metadata", "report_version": 1,
            "status": "completed", "p7_commit": commit,
            "output_manifest_sha256": sha((campaign.root / IO.MANIFEST).read_bytes()),
            "program_sha256": {name: listed[name] for name in (
                ENTRY, "c1_analysis_numeric_v1.py", "c1_analysis_io_v1.py", IO.R23)},
            "input_sha256": {"test_input": sha((campaign.root / IO.INPUT).read_bytes()),
                             "bootstrap_matrix": listed[IO.MATRIX],
                             "d_rule_table": listed[IO.TRUTH_TABLE]},
            "gold_provenance": {"dataset_sha256": hashes["dataset"],
                                "split_sha256": hashes["split"], "rows_compared": 861,
                                "labels_equal": True},
            "environment": {"reference_sha256": listed[IO.ENVIRONMENT],
                            "runtime": IO.observe_environment()},
            "aggregate_sha256": sha(raw)})


# --- One altered invariant for each case -----------------------------------
# In the small campaign: 1 interrupted with a partial line, 2 empty, 3 stopped,
# 4 interrupted, 5 completed P4, 6 interrupted P5, 7 completed P5.

def in_file(path, change):
    def apply(campaign):
        edit_json(campaign.root / path, change)
    return apply


def in_metadata(number, **values):
    return in_file(f"segments/segment_{number:04d}/segment_metadata.json",
                   lambda value: value.update(values))


def in_lines(number, change):
    """Change the list of complete lines of one record file."""
    def apply(campaign):
        path = campaign.segment(number) / "records.jsonl"
        *lines, tail = path.read_bytes().split(b"\n")
        path.write_bytes(b"\n".join([*change(lines), tail]))
    return apply


def in_record(number, change, index=0):
    def altered(lines):
        value = json.loads(lines[index])
        change(value)
        lines[index] = RUNNER_TESTS.line(value)[:-1]
        return lines
    return in_lines(number, altered)


def in_payload(number, index=0, **values):
    return in_record(number, lambda value: value["payload"].update(values), index)


def in_logits(change):
    """Same numbers, another JSON type."""
    def apply(value):
        value["payload"]["logits"] = [change(item) for item in value["payload"]["logits"]]
    return in_record(7, apply)


def in_manifest(change):
    return in_file("closure/output_manifest.json", change)


def in_inputs(change):
    def apply(campaign):
        path = campaign.root / "inputs/refnli_test_inputs.jsonl"
        path.write_bytes(change(path.read_bytes()))
    return apply


def remove(path):
    return lambda campaign: (campaign.root / path).unlink()


def add(path, raw=b""):
    def apply(campaign):
        target = campaign.root / path
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(raw)
    return apply


def append(path, raw):
    def apply(campaign):
        target = campaign.root / path
        target.write_bytes(target.read_bytes() + raw)
    return apply


def swap(lines):
    lines[0], lines[1] = lines[1], lines[0]
    return lines


def first_payload(campaign, number):
    raw = (campaign.segment(number) / "records.jsonl").read_bytes()
    return json.loads(raw.split(b"\n")[0])["payload"]


def altered_parse(campaign):
    parse = first_payload(campaign, 5)["parse"]
    parse["fence_stripped"] = not parse["fence_stripped"]
    in_payload(5, parse=parse)(campaign)


def move_record(campaign):
    """The first record of a segment is written at the end of the previous one."""
    source, target = (campaign.segment(n) / "records.jsonl" for n in (7, 5))
    line, rest = source.read_bytes().split(b"\n", 1)
    target.write_bytes(target.read_bytes() + line + b"\n")
    source.write_bytes(rest)


def failed_gate(campaign):
    return json.loads((campaign.segment(3) / "gate_report.json").read_bytes())[
        "checks"][-1]["gate"]


def first_start(campaign):
    """An empty first segment, then a P4 launch that declares no interruption."""
    shutil.rmtree(campaign.segment(1))
    campaign.segment(1).mkdir()
    shutil.rmtree(campaign.segment(2))
    shutil.copytree(campaign.segment(3), campaign.segment(2))
    in_metadata(2, segment=2, interruption_kind=None, resume_reason=None)(campaign)


def completed_close(campaign):
    """Segment 4 stopped before the end of P4. Its file list is filled by relink."""
    for name in ("errors.log", "records.jsonl"):
        assert (campaign.segment(4) / name).exists()
    (campaign.segment(4) / "segment_close.json").write_bytes(RUNNER_TESTS.dump({
        "wire_version": 2, "segment": 4, "status": "completed", "stop_code": None,
        "files": []}))


SEGMENT = "segments/segment_%04d/"
GATE_FOLDER = "materialization/runner_gate_reports/segment_%04d/"


def relinked_cases():
    """name: (expected STOP, change). All links are recomputed afterwards."""
    meta, gate = SEGMENT + "segment_metadata.json", SEGMENT + "gate_report.json"
    close, records = SEGMENT + "segment_close.json", SEGMENT + "records.jsonl"
    cases = {
        "segment with an unknown file": ("segment_history", add(SEGMENT % 5 + "extra.txt")),
        "folder inside a segment": ("segment_history", add(SEGMENT % 5 + "x/extra.txt")),
        "file beside the segments": ("segment_history", add("segments/extra.txt")),
        "wrong segment number": ("segment_history", in_metadata(5, segment=4)),
        "boolean wire version": ("segment_history", in_metadata(5, wire_version=True)),
        "unknown metadata key": ("segment_history", in_metadata(5, extra=1)),
        "unknown phase": ("segment_history", in_metadata(5, phase="P3")),
        "unknown interruption kind": ("segment_history",
                                      in_metadata(5, interruption_kind="other")),
        "interruption without reason": ("segment_history", in_metadata(5, resume_reason=None)),
        "metadata not canonical": ("segment_history", append(meta % 7, b"\n")),
        "duplicate metadata key": ("segment_history", lambda c: (c.root / (meta % 7)).write_bytes(
            (c.root / (meta % 7)).read_bytes().replace(b'{', b'{\n  "phase": "P5",', 1))),
        "records without metadata": ("segment_history", remove(meta % 4)),
        "P4 after P5": ("segment_history", in_metadata(7, phase="P4")),
        "P4 not completed": ("segment_history", remove(close % 5)),
        "P5 not completed": ("segment_history", remove(close % 7)),
        "completed with a stop code": ("segment_history", in_file(
            close % 5, lambda value: value.update(stop_code="path_contract"))),
        "close without error log": ("segment_history", remove(SEGMENT % 5 + "errors.log")),
        "records without gate report": ("producer_evidence", remove(gate % 4)),
        "failed gate with records": ("producer_evidence", in_file(
            gate % 4, lambda value: (value.update(status="stopped"),
                                     value["checks"][2].update(status="failed",
                                                               reason="p3_rendered_hash")))),
        "missing gate": ("producer_evidence", in_file(
            gate % 4, lambda value: value["checks"].pop())),
        "gate of another segment": ("producer_evidence", in_file(
            GATE_FOLDER % 4 + "P1.json", lambda value: value.update(segment=3))),
        "gate payload failed": ("producer_evidence", in_file(
            GATE_FOLDER % 4 + "P2.json", lambda value: value.update(status="failed"))),
        "gate payload missing": ("producer_evidence", remove(GATE_FOLDER % 4 + "P3.json")),
        "gate payload missing, no rows": ("producer_evidence",
                                          remove(GATE_FOLDER % 3 + "P3.json")),
        "post-load report missing": ("producer_evidence", remove(
            GATE_FOLDER % 5 + "model_mistral_7b_instruct_v0.3.json")),
        "baseline post-load report missing": ("producer_evidence", remove(
            GATE_FOLDER % 7 + "model_nli_baseline.json")),
        "phase of the last segment": ("segment_history", lambda c: shutil.copytree(
            c.segment(2), c.root / "segments/segment_0008")),
        "folder with another name": ("segment_history",
                                     lambda c: (c.root / "segments/other").mkdir()),
        "blank interruption reason": ("segment_history", in_metadata(
            5, interruption_kind="process", resume_reason=" ")),
        "first launch with a reason": ("segment_history", in_metadata(1, resume_reason="x")),
        "phase started again after its end": ("segment_history", lambda c: (
            shutil.copytree(c.segment(7), c.segment(8)),
            in_metadata(8, segment=8, interruption_kind=None, resume_reason=None)(c))),
        "reason without interruption": ("segment_history",
                                        in_metadata(5, interruption_kind=None)),
        "start time not a string": ("segment_history", in_metadata(5, started_at=1)),
        "gates in another order": ("producer_evidence", in_file(
            gate % 4, lambda value: value["checks"].reverse())),
        "gate report without failure": ("producer_evidence", in_file(
            gate % 3, lambda value: value.update(checks=[]))),
        "gate report with other status": ("producer_evidence", in_file(
            gate % 3, lambda value: value.update(status="other"))),
        "gate failure not last": ("producer_evidence", in_file(
            gate % 3, lambda value: value["checks"][0].update(status="failed"))),
        "gate failed without a reason": ("producer_evidence", lambda c: (
            remove(GATE_FOLDER % 3 + failed_gate(c) + ".json")(c), in_file(
                gate % 3, lambda value: value["checks"][-1].update(
                    report_sha256=None, reason=None))(c))),
        "resumed phase without declaration": ("segment_history", in_metadata(
            5, interruption_kind=None, resume_reason=None)),
        "system interruption without inspection": ("segment_history", in_metadata(
            5, interruption_kind="system", resume_reason="invented reason without the inspection")),
        "inspection without details": ("segment_history", in_metadata(
            5, interruption_kind="unknown", resume_reason="storage inspection: clean;  ")),
        "serious incident declared again as process": ("segment_history", lambda c: (
            in_metadata(3, interruption_kind="system",
                        resume_reason="storage inspection: clean; invented")(c),
            in_metadata(4, interruption_kind="process", resume_reason="invented")(c))),
        "first phase start after an empty segment": ("segment_history", first_start),
        "loaded configuration not in P1": ("producer_evidence", in_file(
            GATE_FOLDER % 5 + "model_mistral_7b_instruct_v0.3.json", lambda value: value.update(
                expected_sha256="0" * 64, observed_sha256="0" * 64))),
        "loaded configuration without source": ("producer_evidence", in_file(
            GATE_FOLDER % 5 + "model_mistral_7b_instruct_v0.3.json",
            lambda value: value.update(source=None))),
        "baseline configuration not in P1": ("producer_evidence", in_file(
            GATE_FOLDER % 7 + "model_nli_baseline.json", lambda value: value.update(
                expected_sha256="0" * 64, observed_sha256="0" * 64))),
        "P1 without configurations": ("producer_evidence", in_file(
            GATE_FOLDER % 5 + "P1.json",
            lambda value: value["details"].update(configuration_checks=[]))),
        "P1 with unequal configuration": ("producer_evidence", in_file(
            GATE_FOLDER % 5 + "P1.json", lambda value: [item.update(
                equal=False) for item in value["details"]["configuration_checks"]])),
        "gate passed without report": ("producer_evidence", lambda c: (
            remove(GATE_FOLDER % 4 + "P1.json")(c), in_file(
                gate % 4, lambda value: value["checks"][0].update(report_sha256=None))(c))),
        "gate passed with a reason": ("producer_evidence", lambda c: (
            in_file(gate % 4, lambda value: value["checks"][0].update(reason="x"))(c),
            in_file(GATE_FOLDER % 4 + "P1.json", lambda value: value.update(reason="x"))(c))),
        "completed close on unfinished work": ("log_sequence", completed_close),
        "post-load without hashes": ("producer_evidence", in_file(
            GATE_FOLDER % 5 + "model_mistral_7b_instruct_v0.3.json",
            lambda value: value.update(expected_sha256="x", observed_sha256="x"))),
        "over the token limit": ("log_identity", in_payload(
            5, generated_token_ids_raw=[7] * 257, generated_token_count=257, terminal_eos=False,
            terminal_eos_token_id=None, finish_reason="other", hit_max_new_tokens=False)),
        "end of sequence without tokens": ("log_identity", in_payload(
            5, generated_token_ids_raw=[], generated_token_count=0, terminal_eos=True,
            terminal_eos_token_id=None, finish_reason="eos", hit_max_new_tokens=False)),
        "partial line in a closed segment": ("log_format", append(records % 5, b"{")),
        "malformed line": ("log_format", in_lines(5, lambda x: [b"{", *x[1:]])),
        "empty line": ("log_format", in_lines(5, lambda x: [b"", *x])),
        "line not canonical": ("log_format", in_lines(
            5, lambda x: [x[0].replace(b":", b": ", 1), *x[1:]])),
        "line ending in CR": ("log_format", in_lines(5, lambda x: [x[0] + b"\r", *x[1:]])),
        "infinite number": ("log_format", in_lines(
            7, lambda x: [x[0].replace(b'"logits":[', b'"logits":[1e999,'), *x[1:]])),
        "envelope key": ("log_format", in_record(5, lambda value: value.update(extra=1))),
        "envelope version": ("log_format", in_record(
            5, lambda value: value.update(wire_version=1))),
        "payload key": ("log_format", in_payload(5, extra=1)),
        "payload key missing": ("log_format", in_record(
            5, lambda value: value["payload"].pop("source"))),
        "duplicated record": ("log_sequence", in_lines(5, lambda x: [x[0], *x])),
        "missing record": ("log_sequence", in_lines(5, lambda x: x[1:])),
        "missing last record": ("log_sequence", in_lines(5, lambda x: x[:-1])),
        "missing baseline record": ("log_sequence", in_lines(7, lambda x: x[:-1])),
        "additional record": ("log_sequence", in_lines(7, lambda x: [*x, x[-1]])),
        "exchanged records": ("log_sequence", in_lines(5, swap)),
        "same number of rows, other row": ("log_sequence", in_record(
            5, lambda value: (value["key"].update(row_id=900),
                              value["payload"].update(row_id=900)))),
        "other condition": ("log_sequence", in_record(
            5, lambda value: value["key"].update(condition="H-direct"), 1)),
        "record in the wrong phase": ("log_sequence", move_record),
        "record kind": ("log_identity", in_record(
            5, lambda value: value.update(kind="nli_record"))),
        "record segment": ("log_identity", in_record(5, lambda value: value.update(segment=4))),
        "end of sequence denied": ("log_identity", lambda c: in_record(
            5, lambda value: value["payload"].update(
                terminal_eos=not value["payload"]["terminal_eos"]))(c)),
        "other terminal token": ("log_identity", in_payload(5, terminal_eos_token_id=3)),
        "limit flag": ("log_identity", in_record(5, lambda value: value["payload"].update(
            hit_max_new_tokens=not value["payload"]["hit_max_new_tokens"]))),
        "token count": ("log_identity", in_payload(5, generated_token_count=0)),
        "parse": ("parse_mismatch", altered_parse),
        "text": ("parse_mismatch", in_payload(5, raw_generated_text="altered")),
        "boolean logits": ("baseline_values", in_logits(
            lambda value: True if value == 1.0 else value)),
        "integer logits": ("baseline_values", in_logits(int)),
        "two logits": ("baseline_values", in_payload(7, logits=[1.0, 1.0])),
        "null logits": ("baseline_values", in_payload(7, logits=None)),
        "baseline tie": ("baseline_values", in_payload(7, tie=None)),
        "baseline label": ("baseline_values", in_payload(7, predicted_label="ambiguous")),
        "baseline status": ("baseline_values", in_payload(
            7, status="not_evaluable_overlength")),
        "evaluable over the limit": ("baseline_values", in_payload(7, input_token_count=513)),
        "input without final LF": ("input_contract", in_inputs(lambda raw: raw[:-1])),
        "input with an empty line": ("input_contract", in_inputs(lambda raw: raw + b"\n")),
        "input row missing": ("input_contract", in_inputs(
            lambda raw: raw[raw.index(b"\n") + 1:])),
        "input rows exchanged": ("input_contract", in_inputs(
            lambda raw: b"".join(swap(raw.splitlines(keepends=True))))),
        "input row repeated": ("input_contract", in_inputs(
            lambda raw: raw.splitlines(keepends=True)[0] * 3)),
        "input with a label field": ("input_contract", in_inputs(
            lambda raw: raw.replace(b'"source":', b'"label":', 1))),
        "input text not a string": ("input_contract", in_inputs(
            lambda raw: raw.replace(b'"invented"', b"1", 1))),
        "input with BOM": ("input_contract", in_inputs(lambda raw: b"\xef\xbb\xbf" + raw)),
        "input row number too high": ("input_contract", in_inputs(
            lambda raw: raw.replace(b'"row_id":7', b'"row_id":1143'))),
    }
    for name, value in (("wire_version", 2), ("segment", 3), ("phase", "P5"), ("checks", {}),
                        ("extra", 1)):
        cases["gate report " + name] = ("producer_evidence", in_file(
            gate % 4, lambda item, name=name, value=value: item.update({name: value})))
    for number, name, value in ((5, "wire_version", 1), (5, "segment", 4), (5, "extra", 1),
                                (5, "status", "other"), (3, "stop_code", None),
                                (3, "stop_code", 1)):
        cases[f"close {name} {value}"] = ("segment_history", in_file(
            close % number, lambda item, name=name, value=value: item.update({name: value})))
    cases["completed without gates"] = ("segment_history", in_file(
        close % 3, lambda value: value.update(status="completed", stop_code=None)))
    cases["gate check key"] = ("producer_evidence", in_file(
        gate % 4, lambda value: value["checks"][0].update(extra=1)))
    for name in ("runner_sha256", "parser_runner_sha256", "j17_sha256", "amendment_sha256",
                 "pc5_sha256", "environment_sha256"):
        cases["metadata " + name] = ("producer_evidence", in_metadata(5, **{name: "0" * 64}))
    for name, value in (("equal", False), ("equal", 1), ("model_id", "gemma2_9b_it"),
                        ("segment", 4), ("phase", "P5"), ("runner_sha256", "0" * 64),
                        ("pc5_sha256", "0" * 64), ("observed_sha256", "0" * 64),
                        ("report_version", 2), ("extra", 1)):
        cases[f"post-load {name} {value!r:.5}"] = ("producer_evidence", in_file(
            GATE_FOLDER % 5 + "model_mistral_7b_instruct_v0.3.json",
            lambda item, name=name, value=value: item.update({name: value})))
    for name, value in (("protocol_manifest_sha256", "0" * 64), ("runner_sha256", "0" * 64),
                        ("schema_version", 1), ("model_id", "qwen2.5_7b_instruct"),
                        ("repo_id", "other"), ("revision", "other"), ("row_id", 900),
                        ("condition", "other"), ("source", "other"),
                        ("finish_reason", "stop")):
        cases["LLM " + name] = ("log_identity", in_payload(5, **{name: value}))
    for name, value in (("runner_sha256", "0" * 64), ("model_id", "other"),
                        ("repo_id", "other"), ("revision", "other"), ("row_id", 900),
                        ("condition", "other")):
        cases["baseline " + name] = ("log_identity", in_payload(7, **{name: value}))
    for name, value in (("rendered_prompt_sha256", "x"), ("input_token_count", 0),
                        ("input_token_count", True), ("generated_token_ids_raw", [1.0]),
                        ("generated_token_ids_raw", None), ("raw_generated_text", None),
                        ("parse", None)):
        cases[f"LLM type {name} {value!r}"] = ("log_format", in_payload(5, **{name: value}))
    for name, value in (("encoded_input_sha256", None), ("input_token_count", 1.0)):
        cases["baseline type " + name] = ("log_format", in_payload(7, **{name: value}))
    for name in ("exposed_segments", "possibly_recomputed_keys", "incomplete_tails",
                 "final_records_verified"):
        cases["count " + name] = ("aggregate_mismatch", in_manifest(
            lambda value, name=name: value["aggregates"].update(
                {name: value["aggregates"][name] + 1})))
    for group, name in (("segments", "total"), ("segments", "completed"),
                        ("segments", "stopped"), ("segments", "abrupt"), ("segments", "inert"),
                        ("interruption_kinds", "process"), ("interruption_kinds", "system"),
                        ("interruption_kinds", "unknown"), ("baseline", "rows"),
                        ("baseline", "evaluable"), ("baseline", "not_evaluable_overlength"),
                        ("baseline", "ties")):
        def raised(value, group=group, name=name):
            value["aggregates"][group][name] += 1
        cases[f"count {group} {name}"] = ("aggregate_mismatch", in_manifest(raised))
    for name in ("rows", "valid_predictions", "max_token_hits"):
        def cell(value, name=name):
            value["aggregates"]["llm_cells"][7][name] += 1
        cases["count cell " + name] = ("aggregate_mismatch", in_manifest(cell))
    for name in ("eos", "max_new_tokens", "other"):
        def reason(value, name=name):
            value["aggregates"]["llm_cells"][7]["finish_reasons"][name] += 1
        cases["count finish " + name] = ("aggregate_mismatch", in_manifest(reason))
    cases["count key missing"] = ("aggregate_mismatch", in_manifest(
        lambda value: value["aggregates"].pop("incomplete_tails")))
    return cases


def unlinked_cases():
    """Changes that break a link or the manifest itself."""
    def references(change):
        return in_manifest(lambda value: change(value["identities"]["references"]))

    def environment(items):
        return next(item for item in items if item["path"] == IO.ENVIRONMENT)

    def inventory(name, value):
        return in_manifest(lambda item: item["inventory"][3].update({name: value}))
    cases = {
        "additional file": ("inventory_mismatch", add("materialization/extra.txt")),
        "file missing": ("inventory_mismatch", remove(SEGMENT % 5 + "errors.log")),
        "altered byte": ("inventory_mismatch", append(P0_REPORT, b" ")),
        "additional folder": ("inventory_mismatch",
                              lambda c: (c.root / "other").mkdir()),
        "listed hash": ("inventory_mismatch", inventory("sha256", "0" * 64)),
        "listed size": ("inventory_mismatch", inventory("bytes", 1)),
        "listed lines": ("inventory_mismatch", inventory("lines", 0)),
        "file not listed": ("inventory_mismatch", in_manifest(
            lambda value: value["inventory"].pop())),
        "file listed twice": ("manifest_contract", in_manifest(
            lambda value: value["inventory"].insert(0, value["inventory"][0]))),
        "manifest version": ("manifest_contract", in_manifest(
            lambda value: value.update(wire_version=1))),
        "manifest type": ("manifest_contract", in_manifest(
            lambda value: value.update(manifest_type="other"))),
        "manifest key": ("manifest_contract", in_manifest(lambda value: value.update(extra=1))),
        "manifest identity missing": ("manifest_contract", in_manifest(
            lambda value: value["identities"].pop("amendment_sha256"))),
        "manifest not canonical": ("manifest_contract",
                                   append("closure/output_manifest.json", b"\n")),
        "references not sorted": ("manifest_contract", references(lambda items: items.reverse())),
        "environment reference missing": ("environment_identity", references(
            lambda items: items.remove(environment(items)))),
        "environment reference twice": ("manifest_contract", references(
            lambda items: items.insert(items.index(environment(items)), environment(items)))),
        "environment reference hash": ("environment_identity", references(
            lambda items: environment(items).update(sha256="0" * 64))),
        "reference key": ("manifest_contract", references(
            lambda items: items[0].update(extra=1))),
        "reference hash not a hash": ("manifest_contract", references(
            lambda items: items[0].update(sha256="x"))),
        "references not a list": ("manifest_contract", in_manifest(
            lambda value: value["identities"].update(references={}))),
        "inventory path not a string": ("manifest_contract", inventory("path", 1)),
        "input hash not a hash": ("manifest_contract", in_manifest(
            lambda value: value["identities"].update(test_input_sha256=None))),
        "P0 report hash": ("input_contract", in_manifest(
            lambda value: value["identities"].update(p0_report_sha256="0" * 64))),
        "input hash": ("input_contract", in_manifest(
            lambda value: value["identities"].update(test_input_sha256="0" * 64))),
    }
    for name in ("runner_sha256", "parser_runner_sha256", "j17_sha256", "amendment_sha256",
                 "pc5_sha256"):
        cases["manifest " + name] = ("manifest_contract", in_manifest(
            lambda value, name=name: value["identities"].update({name: "0" * 64})))
    return cases


class T14Integrity(CampaignCase):
    """Specification v4 section 10.7, as adapted by the amendment."""

    def numeric_control(self, campaign, commit=None):
        """The unaltered small campaign passes every I/O check, then has too few rows."""
        code, console, opened = self.p8(campaign, commit or LAB.commit_manifest(campaign),
                                        CampaignCase.gold)
        self.assertEqual((code, console.split("\n")[-1], opened),
                         (2, "P8 STOP: numeric_input_contract", True), console)
        self.assertEqual({path.name for path in (campaign.root / "analysis").iterdir()},
                         {"errors.log"})

    def test_control(self):
        campaign = self.small()
        self.assertEqual(campaign.manifest()["aggregates"]["segments"], {
            "total": 7, "completed": 2, "stopped": 1, "abrupt": 4, "inert": 2})
        before = campaign.snapshot()
        relink(campaign)
        self.assertEqual(campaign.snapshot(), before)    # the helper changes nothing by itself
        self.numeric_control(campaign)

    def cases(self, cases, linked):
        for name, (expected, change) in cases.items():
            with self.subTest(name):
                campaign = self.small()
                before = campaign.snapshot()
                change(campaign)
                self.assertNotEqual(campaign.snapshot(), before)
                if linked:
                    relink(campaign)
                self.stops_before_gold(campaign, expected)
                shutil.rmtree(campaign.root)

    def test_failed_gate_without_payload(self):
        """The runner may stop before it can write the payload of the failed gate."""
        campaign = self.small()
        report = json.loads((campaign.segment(3) / "gate_report.json").read_bytes())
        failed = report["checks"][-1]
        self.assertEqual(failed["status"], "failed")
        remove(GATE_FOLDER % 3 + failed["gate"] + ".json")(campaign)
        in_file(SEGMENT % 3 + "gate_report.json",
                lambda value: value["checks"][-1].update(report_sha256=None))(campaign)
        relink(campaign)
        self.numeric_control(campaign)

    def test_interruption_after_the_last_row(self):
        """Every row of the phase exists, but the segment has no close: nothing is exposed."""
        self.small()    # prepares the invented gold files
        campaign = self.campaign(source=self.finished())
        campaign.drop_close(2)
        self.passes(campaign.resume("P5"))
        self.passes(campaign.run("P6"))
        found = campaign.manifest()["aggregates"]
        self.assertEqual((found["segments"]["total"], found["segments"]["abrupt"],
                          found["exposed_segments"], found["possibly_recomputed_keys"]),
                         (3, 1, 0, 0))
        self.numeric_control(campaign)

    def test_close_without_final_newline(self):
        """Complete JSON without its LF is an interrupted write, then validly resumed."""
        campaign = self.campaign(source=self.finished())
        self.small()
        path = campaign.segment(2) / "segment_close.json"
        path.write_bytes(path.read_bytes()[:-1])
        self.passes(campaign.resume("P5"))
        self.passes(campaign.run("P6"))
        found = campaign.manifest()["aggregates"]["segments"]
        self.assertEqual((found["total"], found["abrupt"]), (3, 1))
        self.numeric_control(campaign)

    def test_incident_declared_again_after_a_failed_start(self):
        """Segment 3 fails its gates; the next launch repeats the same kind."""
        for kind, reason in (("system", "storage inspection: clean; invented"),
                             ("process", "invented")):
            campaign = self.small()
            for number in (3, 4):
                in_metadata(number, interruption_kind=kind, resume_reason=reason)(campaign)
            found = [json.loads((campaign.segment(n) / "segment_metadata.json").read_bytes())[
                "interruption_kind"] for n in (3, 4, 5, 6, 7)]
            counts = {name: found.count(name) for name in ("process", "system", "unknown")}
            in_manifest(lambda value: value["aggregates"].update(
                interruption_kinds=counts))(campaign)
            relink(campaign)
            with self.subTest(kind):
                self.numeric_control(campaign)

    def altered(self, groups, inside=True):
        self.cases({name: case for name, case in relinked_cases().items()
                    if (case[0] in groups) == inside}, True)

    def test_altered_history(self):
        self.altered({"segment_history", "producer_evidence"})

    def test_altered_records(self):
        self.altered({"log_format", "log_sequence", "log_identity"})

    def test_altered_values_and_counts(self):
        self.altered({"segment_history", "producer_evidence", "log_format", "log_sequence",
                      "log_identity"}, inside=False)

    def test_altered_links(self):
        self.cases(unlinked_cases(), False)

    def test_broken_links_between_segments(self):
        """Only the manifest is recomputed, so each internal link is checked alone."""
        def manifest_only(campaign):
            kept = {path: path.read_bytes() for path in campaign.root.rglob("*.json")
                    if path.name != "output_manifest.json"}
            relink(campaign)
            for path, raw in kept.items():
                path.write_bytes(raw)
            edit_json(campaign.root / IO.MANIFEST, lambda value: value.update(inventory=sorted(
                ({"path": path.relative_to(campaign.root).as_posix(), "bytes": len(raw),
                  "sha256": sha(raw), "lines": raw.count(b"\n") + (
                      1 if raw and raw[-1:] != b"\n" else 0)}
                 for path in campaign.root.rglob("*") if path.is_file()
                 and path.name != "output_manifest.json" for raw in [path.read_bytes()]),
                key=lambda item: item["path"])))
        cases = {
            "earlier error log changed": ("segment_history", append(
                SEGMENT % 1 + "errors.log", b"x")),
            "closed file changed": ("segment_history", append(SEGMENT % 7 + "errors.log", b"x")),
            "predecessor omitted": ("segment_history", in_file(
                SEGMENT % 6 + "segment_metadata.json",
                lambda value: value["earlier_segments"].pop(1))),
            "gate payload changed": ("producer_evidence", in_file(
                GATE_FOLDER % 6 + "P2.json", lambda value: value.update(details=None))),
        }
        for name, (expected, change) in cases.items():
            with self.subTest(name):
                campaign = self.small()
                change(campaign)
                manifest_only(campaign)
                self.stops_before_gold(campaign, expected)

    def test_missing_segments(self):
        campaign = self.small()
        shutil.rmtree(campaign.segment(2))
        relink(campaign)
        self.stops_before_gold(campaign, "segment_history")
        campaign = self.small()
        shutil.rmtree(campaign.segment(7))
        shutil.rmtree(campaign.root / (GATE_FOLDER % 7))
        relink(campaign)
        self.stops_before_gold(campaign, "segment_history")
        shutil.rmtree(campaign.segment(6))
        relink(campaign)
        self.stops_before_gold(campaign, "segment_history")

    def test_links_and_existing_output(self):
        campaign = self.small()
        os.link(campaign.segment(1) / "errors.log", self.folder / "second_name")
        self.stops_before_gold(campaign, "path_contract")
        campaign = self.small()
        target = self.folder / "elsewhere"
        target.mkdir()
        subprocess.run(["cmd", "/c", "mklink", "/J", str(campaign.root / "inputs/link"),
                        str(target)], check=True, capture_output=True)
        self.stops_before_gold(campaign, "path_contract")
        os.rmdir(campaign.root / "inputs/link")
        for name in (IO.MANIFEST, IO.INPUT):    # another name of a gold source
            campaign = self.small()
            commit = LAB.commit_manifest(campaign)
            (campaign.root / name).unlink()
            os.link(CampaignCase.gold.dataset, campaign.root / name)
            self.stops_before_gold(campaign, "path_contract", commit)
            (campaign.root / name).unlink()
        campaign = self.small()
        commit = LAB.commit_manifest(campaign)
        gold = Gold(self.folder / "moved", CampaignCase.prepared.rows, 3)
        gold.dataset = gold.dataset.rename(gold.folder / "output_manifest.json")
        shutil.rmtree(campaign.root / "closure")
        subprocess.run(["cmd", "/c", "mklink", "/J", str(campaign.root / "closure"),
                        str(gold.folder)], check=True, capture_output=True)
        code, console, opened = self.p8(campaign, commit, gold)
        self.assertEqual((code, console, opened), (2, "P8 STOP: path_contract", False))
        os.rmdir(campaign.root / "closure")
        for name in ("analysis", "Analysis"):
            campaign = self.small()
            (campaign.root / name).mkdir()
            self.stops_before_gold(campaign, "analysis_exists")

    def test_committed_manifest(self):
        campaign = self.small()
        commit = LAB.commit_manifest(campaign)
        path = campaign.root / IO.MANIFEST
        original = path.read_bytes()
        path.write_bytes(original.replace(b"\n", b"\r\n"))
        self.stops_before_gold(campaign, "manifest_identity", commit)
        path.unlink()
        self.stops_before_gold(campaign, "manifest_identity", commit)
        path.write_bytes(original)
        # The commit decides, not the working file of the repository.
        (LAB.root / COMMITTED_MANIFEST).write_bytes(b"altered\n")
        self.numeric_control(campaign, commit)
        LAB.put(COMMITTED_MANIFEST, original)
        LAB.git("rm", "-q", "--cached", COMMITTED_MANIFEST)
        LAB.git("commit", "-q", "-m", "removed")
        campaign = self.small()
        head = LAB.git("rev-parse", "HEAD").decode().strip()
        self.stops_before_gold(campaign, "manifest_identity", head)

    def test_commit_argument(self):
        campaign = self.small()
        commit = LAB.commit_manifest(campaign)
        tree = LAB.git("rev-parse", "HEAD^{tree}").decode().strip()
        LAB.git("tag", "-a", "-f", "-m", "invented", "p7", commit)
        tag = LAB.git("rev-parse", "p7").decode().strip()
        self.assertNotEqual(tag, commit)
        detached = LAB.git("commit-tree", tree, "-m", "not in the history").decode().strip()
        for name, value in {"short": commit[:12], "name": "HEAD", "upper case": commit.upper(),
                            "unknown": "1" * 40, "tree": tree, "tag": tag, "detached": detached,
                            "newline": commit + "\n", "option": "--all"}.items():
            with self.subTest(name):
                if value == "--all":
                    code, console, _ = self.p8(campaign, value, CampaignCase.gold, options=[
                        "--campaign-root", str(campaign.root), "--p7-commit=--all",
                        "--dataset", str(CampaignCase.gold.dataset),
                        "--split", str(CampaignCase.gold.split)])
                    self.assertEqual((code, console), (
                        2, "program and options verified\nP8 STOP: p7_commit"))
                else:
                    self.stops_before_gold(campaign, "p7_commit", value)
        LAB.commit_paths(COMMITTED_MANIFEST)
        self.numeric_control(campaign, commit)    # an ancestor of HEAD is accepted

    def test_programs_equal_the_commit(self):
        """Each file in use must be the one that was committed at P7."""
        campaign = self.small()
        for path, expected in ((ENTRY, "program_identity"),
                               ("c1_analysis_numeric_v1.py", "program_identity"),
                               ("c1_analysis_io_v1.py", "program_identity"),
                               (IO.R23, "program_identity"),
                               (IO.TRUTH_TABLE, "program_identity"),
                               (IO.ENVIRONMENT, "environment_identity"),
                               (IO.MATRIX, "bootstrap_matrix"),
                               (IO.RUNNER, "manifest_contract"), (IO.PC5, "manifest_contract")):
            original = (LAB.root / path).read_bytes()
            try:
                (LAB.root / path).write_bytes(original + b"\n")
                LAB.git("add", "--", path)
                older = LAB.commit_manifest(campaign)
            finally:
                (LAB.root / path).write_bytes(original)
                LAB.commit_paths(path)
            with self.subTest(path):
                self.stops_before_gold(campaign, expected, older)
        for path, expected in ((IO.R23, "program_identity"),
                               (IO.TRUTH_TABLE, "program_identity"),
                               (IO.ENVIRONMENT, "environment_identity"),
                               (IO.MATRIX, "bootstrap_matrix")):
            original = (LAB.root / path).read_bytes()
            commit = LAB.commit_manifest(campaign)
            try:
                (LAB.root / path).write_bytes(original + b"\n")
                with self.subTest("working file " + path):
                    self.stops_before_gold(campaign, expected, commit)
            finally:
                (LAB.root / path).write_bytes(original)

    def test_expected_hash_of_programs_and_tables(self):
        """A file altered both in the folder and in the commit is still refused."""
        campaign = self.small()
        for path, expected in ((IO.R23, "program_identity"),
                               (IO.TRUTH_TABLE, "program_identity"),
                               (IO.MATRIX, "bootstrap_matrix"),
                               (IO.ENVIRONMENT, "environment_identity")):
            original = (LAB.root / path).read_bytes()
            try:
                (LAB.root / path).write_bytes(original + b"\n")
                LAB.git("add", "--", path)
                with self.subTest(path):
                    self.stops_before_gold(campaign, expected)
            finally:
                (LAB.root / path).write_bytes(original)
                LAB.commit_paths(path)

    def test_git_outside_the_project(self):
        campaign = self.small()
        commit = LAB.commit_manifest(campaign)
        for found in (None, str(LAB.root / "git.exe")):
            with self.subTest(found), patch.object(shutil, "which", return_value=found):
                self.stops_before_gold(campaign, "p7_commit", commit)
        inner = LAB.root / "protocol"
        with self.assertRaises(IO.Stop) as caught:
            IO.Repository(inner, commit)
        self.assertEqual(caught.exception.code, "p7_commit")

    def test_runtime(self):
        campaign = self.small()
        observed = IO.observe_environment()
        self.assertEqual(len(observed), 9)
        for name, value in observed.items():
            wrong = {**observed, name: 32 if type(value) is int else value + "x"}

            def change(module, wrong=wrong):
                module.observe_environment = lambda: wrong
            with self.subTest(name):
                self.stops_before_gold(campaign, "environment_identity", change=change)

    def test_locations(self):
        campaign, gold = self.small(), CampaignCase.gold
        commit = LAB.commit_manifest(campaign)
        inside = LAB.root / "data" / "x"
        good = {"campaign-root": campaign.root, "p7-commit": commit, "dataset": gold.dataset,
                "split": gold.split}
        file_inside = campaign.root / IO.INPUT
        outside = Path(tempfile.mkdtemp(prefix="c1_outside_"))
        self.addCleanup(shutil.rmtree, outside)
        for name in "ab":
            (outside / name).touch()
        for name, change in {
                "relative campaign": {"campaign-root": os.path.relpath(campaign.root)},
                "absent campaign": {"campaign-root": campaign.root / "none"},
                "campaign inside the project": {"campaign-root": LAB.root / "protocol"},
                "campaign around the project": {
                    "campaign-root": LAB.folder, "dataset": outside / "a", "split": outside / "b"},
                "campaign is a file": {"campaign-root": gold.split},
                "absent source": {"dataset": inside}, "source is a folder": {"split": gold.folder},
                "relative source": {"split": os.path.relpath(gold.split)},
                "source inside the project": {"dataset": LAB.root / IO.R23},
                "source inside the campaign": {"split": file_inside},
                "same source twice": {"split": gold.dataset}}.items():
            options = [str(item) for key, value in {**good, **change}.items()
                       for item in ("--" + key, value)]
            with self.subTest(name):
                self.stops_before_gold(campaign, "path_contract", commit, options=options)

    def test_matrix(self):
        """Wrong shape, type or range even when the hash is the expected one."""
        def answer(array):
            buffer = io.BytesIO()
            np.save(buffer, array)
            return types.SimpleNamespace(read=lambda path, code, expected: buffer.getvalue())
        self.assertTrue((IO.read_matrix(answer(MATRIX)) == MATRIX).all())
        high = MATRIX.copy()
        high[7, 7] = 114
        for name, array in {"shape": MATRIX[:-1], "transposed": MATRIX.T,
                            "type": MATRIX.astype(np.int64), "range": high,
                            "pickle": np.array([None])}.items():
            with self.subTest(name), self.assertRaises(IO.Stop) as caught:
                IO.read_matrix(answer(array))
            self.assertEqual(caught.exception.code, "bootstrap_matrix")

    def test_probability_tolerance(self):
        def stop(logits, probabilities, label="neutral", tie=False):
            try:
                IO.check_baseline(IO.Records([{
                    "model_id": "nli_baseline", "row_id": 1, "input_token_count": 512,
                    "status": "evaluable", "logits": logits, "probabilities": probabilities,
                    "predicted_label": label, "tie": tie}]))
            except IO.Stop as caught:
                return caught.code
        third = 1 / 3
        equal = dict(label="entailment", tie=True)
        self.assertIsNone(stop([1.0] * 3, [third] * 3, **equal))
        self.assertIsNone(stop([1.0] * 3, [third + 9.9e-6, third - 9.9e-6, third], **equal))
        self.assertIsNone(stop([-800.0, 800.0, -800.0], [0.0, 1.0, 0.0]))
        self.assertIsNone(stop([-3e38, 3e38, 0.0], [0.0, 1.0, 0.0]))
        for case in (([-1e308, 1e308, 0.0], [0.0, 1.0, 0.0]),    # infinite difference
                     ([1.0] * 3, [third + 1.01e-5, third - 1.01e-5, third], "entailment", True),
                     ([1.0] * 3, [third + 5e-6] * 3, "entailment", True),
                     ([-800.0, 800.0, -800.0], [-1e-9, 1.0, 0.0]),
                     ([1.0] * 3, [third] * 3, "neutral", True),
                     ([1.0] * 3, [third] * 3, "entailment", False),
                     ([1.0, 2.0, 1.0], [third] * 3)):
            with self.subTest(case):
                self.assertEqual(stop(*case), "baseline_values")
        for status, count, logits in (("not_evaluable_overlength", 512, None),
                                      ("not_evaluable_overlength", 513, [1.0] * 3),
                                      ("evaluable", 513, None)):
            with self.subTest(status, count=count), self.assertRaises(IO.Stop):
                IO.check_baseline(IO.Records([{
                    "model_id": "nli_baseline", "row_id": 1, "input_token_count": count,
                    "status": status, "logits": logits, "probabilities": None,
                    "predicted_label": None, "tie": None}]))


class T15Gold(CampaignCase):
    """Specification v4 sections 3 and 10.7: each defect stops before any metric."""

    def run_case(self, expected, edit=None, dataset=None, split=None, change=None):
        self.small()
        source, self.number = CampaignCase.prepared, getattr(self, "number", 0) + 1
        campaign = self.campaign(source=source)
        gold = Gold(self.folder / f"gold{self.number}", source.rows, 3)
        if edit:
            edit(gold)
        gold.write(dataset(gold) if dataset else None, split(gold) if split else None)
        before = campaign.snapshot()
        code, console, opened = self.p8(campaign, self.commit, gold, change=change)
        self.assertEqual((code, console.split("\n")[-1], opened),
                         (2, "P8 STOP: " + expected, True), console)
        after = campaign.snapshot()
        self.assertEqual(set(after) - set(before), {"analysis", str(Path("analysis/errors.log"))})
        self.assertIn(expected.encode(), after[str(Path("analysis/errors.log"))])
        self.assertEqual({key: after[key] for key in before}, before)

    def setUp(self):
        super().setUp()
        self.commit = LAB.commit_manifest(self.small())

    def test_control(self):
        """Matching sources pass every gold check; the numerical module then stops."""
        self.run_case("numeric_input_contract")
        self.run_case("numeric_input_contract", dataset=lambda gold: dataset_bytes(
            gold.lines).replace(b"\n", b"\r\n"))
        self.run_case("numeric_input_contract", dataset=lambda gold: dataset_bytes(
            gold.lines)[:-1])

    def test_defects(self):
        def line(change, row_id=5):
            def apply(gold):
                value = dict(gold.lines[row_id])
                replaced = change(value)
                gold.lines[row_id] = value if replaced is None else replaced
            return apply

        def cell(column, value, row_id=5):
            return lambda gold: gold.table[row_id].__setitem__(column, value)

        def other(label):
            return LABELS[(LABELS.index(label) + 1) % 4]

        def exchange(gold):
            gold.lines[5], gold.lines[6] = gold.lines[6], gold.lines[5]

        def shift(gold):
            gold.lines.insert(0, gold.lines.pop())

        def exchange_split(gold):
            for column in (1, 2):
                gold.table[5][column], gold.table[900][column] = (
                    gold.table[900][column], gold.table[5][column])
        contract = "gold_source_contract"
        duplicate = '{"hypothesis": "h", "premise": "p", "source": "s", "label": "neutral", ' \
            '"label": "neutral"}'
        cases = {
            "one label in the dataset": ("gold_label_mismatch", line(
                lambda value: value.update(label=other(value["label"])))),
            "one label in the split": ("gold_label_mismatch", lambda gold: gold.table[7]
                                       .__setitem__(3, other(gold.table[7][3]))),
            "label field missing": (contract, line(lambda value: value.pop("label") and None)),
            "label field twice": (contract, line(lambda value: duplicate)),
            "label not a string": (contract, line(lambda value: value.update(label=1))),
            "label null": (contract, line(lambda value: value.update(label=None))),
            "label out of vocabulary": (contract, line(
                lambda value: value.update(label="Neutral"))),
            "split label out of vocabulary": (contract, cell(3, "Neutral")),
            "split label with space": (contract, cell(3, "neutral ")),
            "text missing": (contract, line(lambda value: value.pop("premise") and None)),
            "line not an object": (contract, line(lambda value: "[]")),
            "line not JSON": (contract, line(lambda value: "{")),
            "deeply nested line": (contract, line(lambda value: "[" * 200000)),
            "other text": ("gold_row_text", line(lambda value: value.update(premise="other"))),
            "exchanged lines": ("gold_row_text", exchange),
            "all lines displaced": ("gold_row_text", shift),
            "line missing": (contract, lambda gold: gold.lines.pop()),
            "line added": (contract, lambda gold: gold.lines.append(gold.lines[0])),
            "empty line": (contract, line(lambda value: "", 900)),
            "Unicode line separator": (contract, line(lambda value: '{"a": "x\u2028y"}', 900)),
            "row number repeated": (contract, cell(0, "6")),
            "row number out of range": (contract, cell(0, "1143")),
            "row number with zero": (contract, cell(0, "05")),
            "row missing": (contract, lambda gold: gold.table.pop()),
            "short row": (contract, lambda gold: gold.table[9].pop()),
            "long row": (contract, lambda gold: gold.table[9].append("x")),
            "unknown split": (contract, cell(2, "train")),
            "empty group": (contract, cell(1, "")),
            "group in both splits": (contract, cell(1, "d00")),
            "one group fewer": (contract, lambda gold: gold.table[5].__setitem__(
                1, gold.table[6][1])),
            "test row counted as development": (contract, cell(2, "dev")),
            "same size, one other row": ("gold_row_set", exchange_split),
        }
        for name, (expected, edit) in cases.items():
            with self.subTest(name):
                self.run_case(expected, edit)
        for name, options in {
                "dataset with BOM": dict(dataset=lambda gold: b"\xef\xbb\xbf" + dataset_bytes(
                    gold.lines)),
                "dataset not UTF-8": dict(dataset=lambda gold: dataset_bytes(
                    gold.lines).replace(b"dev 0", b"dev \xff")),
                "split with BOM": dict(split=lambda gold: b"\xef\xbb\xbf" + split_bytes(
                    gold.table)),
                "split header": dict(split=lambda gold: split_bytes(gold.table, (
                    "row_id", "group_id", "split", "gold", "source", "exact_record_hash"))),
                "split empty": dict(split=lambda gold: b""),
                "split quoting": dict(split=lambda gold: split_bytes(gold.table) + b'"x')}.items():
            with self.subTest(name):
                self.run_case(contract, **options)

    def test_source_hashes_precede_parsing(self):
        def never(*arguments):
            raise AssertionError("parsed before both hashes")
        for name in ("dataset", "split"):
            def change(module, name=name):
                module.SOURCE_SHA256[name] = "0" * 64
                module.read_split = module.check_dataset = never
            with self.subTest(name):
                self.run_case("gold_source_identity", change=change)


class T16Boundary(CampaignCase):
    def outcome(self, change):
        """A small campaign whose calculation is replaced by fixed bytes."""
        campaign = self.small()

        def prepared(module):
            module.aggregate = lambda *arguments: b"{}\n"
            change(module)
        code, console, _ = self.p8(campaign, LAB.commit_manifest(campaign), CampaignCase.gold,
                                   change=prepared)
        folder = self.folder = campaign.root / "analysis"
        names = {path.name for path in folder.iterdir()} if folder.exists() else None
        log = (folder / "errors.log").read_bytes() if names else b""
        return code, console.split("\n")[-1], names, log, console

    def test_completed(self):
        code, last, names, log, console = self.outcome(lambda module: None)
        self.assertEqual((code, last, log), (
            0, f"aggregate SHA-256: {sha(b'{}' + bytes([10]))}", b""))
        self.assertNotIn("analysis/", console)
        self.assertEqual(names, {"errors.log", IO.AGGREGATE, IO.OPERATIONAL_METADATA})

    def test_warnings_go_to_the_log(self):
        def change(module):
            warnings.warn(SECRET + " early")
            read = module.read_split

            def noisy(*arguments):
                warnings.warn(SECRET + " late")
                return read(*arguments)
            module.read_split = noisy
        code, _, _, log, console = self.outcome(change)
        self.assertEqual(code, 0)
        self.assertNotIn(SECRET, console)
        self.assertLess(log.index(b"INVENTEDTEXT early"), log.index(b"INVENTEDTEXT late"))

    def test_unexpected_error_and_interruption(self):
        for error, code, text in ((ValueError(SECRET), 3, "P8 ERROR: unexpected [ValueError]"),
                                  (KeyboardInterrupt(), 130, "P8 INTERRUPTED")):
            def fail(*arguments, error=error):
                raise error
            for name in ("read_segments", "read_split"):
                with self.subTest(name, code=code):
                    result = self.outcome(lambda module: setattr(module, name, fail))
                    self.assertEqual(result[:2], (code, text))
                    self.assertNotIn(SECRET, result[4])
                    if name == "read_segments":
                        self.assertIsNone(result[2])
                    else:
                        self.assertEqual(result[2], {"errors.log"})
                        self.assertIn(type(error).__name__.encode(), result[3])

    def test_failed_writes(self):
        """No failed output leaves a result, and a file of someone else is preserved."""
        for target in (IO.AGGREGATE, IO.OPERATIONAL_METADATA):
            for fault in ("fsync", "exists", "displaced", "read-back", "interrupted"):
                def change(module):
                    write, publish = module.Output.write, module.Output.publish

                    def faulty(output, name, raw):
                        if name != target or fault in ("exists", "displaced", "interrupted"):
                            return write(output, name, raw)
                        if fault == "fsync":
                            with patch.object(module.os, "fsync", side_effect=OSError(SECRET)):
                                return write(output, name, raw)
                        with patch.object(module.Path, "read_bytes", return_value=b"other"):
                            return write(output, name, raw)

                    def disturbed(output):
                        if fault in ("exists", "displaced"):
                            (output.folder / target).write_bytes(b"other")
                        if fault == "displaced":
                            (output.folder / (target + ".tmp")).unlink()
                        if fault != "interrupted":
                            return publish(output)
                        rename = module.os.rename

                        def interrupt(source, destination):
                            if destination.name == target:
                                raise KeyboardInterrupt
                            rename(source, destination)
                        with patch.object(module.os, "rename", interrupt):
                            publish(output)
                    module.Output.write, module.Output.publish = faulty, disturbed
                with self.subTest(target, fault=fault):
                    code, last, names, log, console = self.outcome(change)
                    self.assertEqual((code, last), (
                        (130, "P8 INTERRUPTED") if fault == "interrupted" else
                        (2, "P8 STOP: output_persistence")))
                    self.assertEqual(names, {"errors.log"} | (
                        {target} if fault in ("exists", "displaced") else set()))
                    if target in names:
                        self.assertEqual((self.folder / target).read_bytes(), b"other")
                    self.assertIn(b"Traceback", log)
                    self.assertNotIn(SECRET, console)

    def test_failure_after_publishing(self):
        """The certificate is withdrawn until the program has ended its last message."""
        def closing(error, closed):
            def change(module):
                close, calls = module.Output.close, []

                def faulty(output):
                    calls.append(output)
                    if len(calls) == 1:
                        output.note("earlier\n")
                    if closed or len(calls) > 1:
                        close(output)
                    if len(calls) == 1:
                        raise error
                module.Output.close = faulty
            return change

        def twice(module):
            unlink = module.Path.unlink

            def interrupted(path, **options):
                removed.append(path.name)
                signal.raise_signal(signal.SIGINT)
                unlink(path, **options)
            patcher = patch.object(module.Path, "unlink", interrupted)
            patcher.start()
            self.addCleanup(patcher.stop)
        stopped = (130, "P8 INTERRUPTED")
        cases = {
            "interrupted before closing the log": (closing(KeyboardInterrupt(), False), stopped),
            "interrupted after closing the log": (closing(KeyboardInterrupt(), True), stopped),
            "log not closed": (closing(OSError(SECRET), False),
                               (3, "P8 ERROR: unexpected [OSError]")),
            "interrupted at the last message": (lambda module: None, stopped),
            "interrupted again while withdrawing": (twice, stopped),
        }
        removed, handler = [], signal.default_int_handler
        self.addCleanup(signal.signal, signal.SIGINT, signal.signal(signal.SIGINT, handler))
        for name, (change, expected) in cases.items():
            with self.subTest(name):
                self.interrupted_message = "P8 COMPLETED" if "log" not in name else None
                code, last, names, log, console = self.outcome(change)
                self.assertEqual((code, last, names), (*expected, {"errors.log"}))
                self.assertEqual(log.count(b"Traceback"), 1)
                self.assertEqual(log.startswith(b"earlier\n"), "log" in name)
                self.assertNotIn(SECRET, console)
                self.assertIs(signal.getsignal(signal.SIGINT), handler)
        self.assertEqual(removed, [IO.OPERATIONAL_METADATA, IO.AGGREGATE])

    def test_files_that_cannot_be_withdrawn(self):
        """They are kept and reported, and the other files are still withdrawn."""
        for method in ("lstat", "unlink"):
            def change(module):
                original = getattr(module.Path, method)

                def refuse(path, **options):
                    if path.name == IO.OPERATIONAL_METADATA:
                        raise PermissionError(SECRET)
                    return original(path, **options)
                patcher = patch.object(module.Path, method, refuse)
                patcher.start()
                self.addCleanup(patcher.stop)
                self.stop_patch = patcher
            self.interrupted_message = "P8 COMPLETED"
            with self.subTest(method):
                try:
                    code, last, names, log, console = self.outcome(change)
                finally:
                    self.stop_patch.stop()
                self.assertEqual((code, last), (2, "P8 STOP: output_persistence"))
                self.assertEqual(names, {"errors.log", IO.OPERATIONAL_METADATA})
                self.assertIn(b"KeyboardInterrupt", log)
                self.assertNotIn(SECRET, console)

    def test_output_folder_cannot_be_created(self):
        for error, expected in ((FileExistsError, "analysis_exists"),
                                (PermissionError, "output_persistence")):
            def change(module):
                def refuse(path):
                    raise error(SECRET)
                patcher = patch.object(module.Path, "mkdir", refuse)
                patcher.start()
                self.addCleanup(patcher.stop)
                self.stop_patch = patcher
            campaign = self.small()
            commit = LAB.commit_manifest(campaign)
            with self.subTest(expected):
                code, console, opened = self.p8(campaign, commit, CampaignCase.gold,
                                                change=change)
                self.stop_patch.stop()
                self.assertEqual((code, console.split("\n")[-1], opened),
                                 (2, "P8 STOP: " + expected, False))


class Recorder(unittest.TextTestResult):
    """Records every test; a failed subtest fails its test."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.outcomes = {}
        self.subtests = 0

    def startTest(self, test):
        super().startTest(test)
        self.outcomes[test.id().split(".", 1)[1]] = "passed"

    def _mark(self, test, outcome):
        self.outcomes[test.id().split(".", 1)[1]] = outcome

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self._mark(test, "failed")

    def addError(self, test, err):
        super().addError(test, err)
        self._mark(test, "error")

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self._mark(test, "skipped")

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        self.subtests += 1
        if err is not None:
            self._mark(test, "failed")


def environment_matches_reference():
    """The nine values of environment reference v2."""
    reference = json.loads((PROJECT / IO.ENVIRONMENT).read_bytes())
    return IO.same(reference["runtime"], IO.observe_environment())


def main():
    global LAB
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--report", type=Path)
    parser.add_argument("names", nargs="*")
    args = parser.parse_args()
    load_everything(args.project_root.resolve())
    this, loader = sys.modules["__main__"], unittest.defaultTestLoader
    suite = (loader.loadTestsFromNames(args.names, this) if args.names
             else loader.loadTestsFromModule(this))
    planned = suite.countTestCases()
    sys.addaudithook(watch_opened_files)
    folder = Path(tempfile.mkdtemp(prefix="c1_analysis_")).resolve()
    try:
        LAB = RUNNER_TESTS.LAB = AnalysisLab(folder)
        result = unittest.TextTestRunner(resultclass=Recorder, verbosity=2).run(suite)
    finally:
        def writable(function, path, error):
            os.chmod(path, 0o700)
            function(path)
        shutil.rmtree(folder, onexc=writable)
    passed = (result.testsRun == planned and result.wasSuccessful() and not result.skipped
              and all(outcome == "passed" for outcome in result.outcomes.values()))
    totals = {"tests_run": result.testsRun, "subtests_run": result.subtests}
    environment = environment_matches_reference()
    status = "FAIL"
    if passed:
        status = ("SELECTION" if args.names else
                  "PASS" if totals == APPROVED_TOTALS and environment else "FAIL")
    identities = {
        ENTRY: sha(RAW["entry"]), MODULE_NAME + ".py": sha(RAW["module"]),
        "c1_analysis_io_v1.py": sha(RAW["io"]), Path(__file__).name: sha(
            Path(__file__).read_bytes()), **RUNNER_FILES, **STUDY_IDENTITIES,
        **{relative: digest for relative, digest in FROZEN.values()}, TRUTH: sha(RAW["truth"]),
        J11: sha((PROJECT / J11).read_bytes())}
    report = {
        "report_type": "c1_analysis_pc3_synthetic_validation", "report_version": 1,
        "scope": "invented data and fake models; not a campaign result",
        "status": status, "selection": args.names or "all", "tests": result.outcomes,
        **totals, "transition_seeds": SEEDS_RUN,
        "bootstrap_replicate_ids": [case["matrix_row_id"] for case in FIX["bootstrap"][
            "replicate_cases"] if "matrix_row_id" in case],
        "sha256": identities, "environment": IO.observe_environment(),
        "environment_equals_reference": environment,
    }
    if args.report:
        with open(args.report, "xb") as handle:
            handle.write((json.dumps(report, sort_keys=True, indent=2) + "\n").encode("ascii"))
    print(status, result.testsRun, "tests,", result.subtests, "subtests")
    return 0 if status in ("PASS", "SELECTION") else 1


if __name__ == "__main__":
    raise SystemExit(main())
