"""C1 numerical analysis module v1 (pure numerical layer).

Implements protocol/c1_analysis_numeric_result_contract_v2.md, which covers
sections 5-10 of the analysis implementation specification v4 and J17 B9.

This module receives validated in-memory objects and the validated bootstrap
index array, and returns aggregate objects or serialized bytes. It opens no
file, starts no process, generates no random number and prints nothing.
Verification of sources, provenance and parsing belongs to the I/O module.

Normalized input (contract section 2)
-------------------------------------
Model: {"model_id": str, "rows": [row, ...]}, rows by ascending row_id.
row: {"row_id": int, "group_id": str, "gold": four-class label,
      "conditions": [H-base, H-direct, H-matched, D-matched],
      "d_rule": {"state": not_evaluable|invalid|valid, "label": label|None}}
condition: {"condition", "prediction_valid", "label", "schema_compliant",
            "fence_stripped"} plus, for H-matched, "h_manipulation_applied",
      "assessment_sentence_count", "assessment_within_two_sentences" and, for
      D-matched, "d_manipulation_applied", "inactive_field_compliance".
Baseline row: {"row_id": int, "status": evaluable|not_evaluable_overlength,
               "label": three-class label|None}
"""
from __future__ import annotations

import json
import math
from fractions import Fraction

import numpy as np

FOUR_LABELS = ("ambiguous", "neutral", "contradiction", "entailment")
NLI_LABELS = ("entailment", "neutral", "contradiction")
CONDITIONS = ("H-base", "H-direct", "H-matched", "D-matched")
LLM_PB_COLUMNS = NLI_LABELS + ("ambiguous", "invalid")
D_RULE_STATES = ("not_evaluable", "invalid", "valid")
D_RULE_KEY = "d_rule_label"
# Lexicographic order of (reference_status, inactive_field).
INACTIVE_BRANCHES = (
    ("determinate", "relevant_under_some_plausible_resolution"),
    ("indeterminate", "relation_if_reference_is_determinate"),
)
# Each contrast is SECOND minus FIRST.
CONTRASTS = (("H-base", "H-direct"), ("H-direct", "H-matched"), (D_RULE_KEY, "D-matched"))
GROUPS = ("into_neutral", "out_of_neutral", "non_neutral_switch")
ESTIMANDS = ("delta_valid", "delta_all", "delta_pp", "delta_macro_recall")

TEST_ROWS = 861
TEST_COMPONENTS = 114
REPLICATES = 50000
MODELS_M = 4
UNADJUSTED_Q = (0.025, 0.975)
BONFERRONI_Q = (0.00625, 0.99375)

STOP_NONFINITE = "numeric_nonfinite"
STOP_INPUT = "numeric_input_contract"
STOP_IDENTITY = "transition_identity"

INTERVAL_UNAVAILABLE = "finite_fraction_below_0.95"
NOT_ONE_SIDED = "interval_not_one_sided"


class NumericStop(Exception):
    """Controlled STOP. Carries only a fixed code, never row content."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _require(condition, code=STOP_INPUT):
    if not condition:
        raise NumericStop(code)


def _is_int(value):
    return type(value) is int


def _require_keys(obj, keys):
    _require(type(obj) is dict and set(obj) == set(keys))


def _require_label(value, vocabulary):
    _require(type(value) is str and value in vocabulary)


def _require_optional_label(value, vocabulary):
    if value is not None:
        _require_label(value, vocabulary)


def _require_bool(value):
    _require(type(value) is bool)


# ---------------------------------------------------------------------------
# Estimates, indicators and matrices (contract section 3)
# ---------------------------------------------------------------------------

def _pair(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator}


def _defined(fraction, evidence):
    value = float(fraction)
    _require(math.isfinite(value), STOP_NONFINITE)
    return {
        "value": value + 0.0,
        "exact": _pair(fraction.numerator, fraction.denominator),
        "reason": None,
        "evidence": evidence,
    }


def _undefined(reason, evidence):
    return {"value": None, "exact": None, "reason": reason, "evidence": evidence}


def estimate(numerator, denominator, reason):
    """Single ratio of integers; `reason` applies only if the denominator is 0."""
    _require(_is_int(numerator) and _is_int(denominator) and denominator >= 0)
    evidence = [_pair(numerator, denominator)]
    if denominator == 0:
        _require(numerator == 0)
        return _undefined(reason, evidence)
    return _defined(Fraction(numerator, denominator), evidence)


def macro_estimate(pairs, supports):
    """Unweighted mean of class ratios, combined exactly before one conversion."""
    evidence = [_pair(numerator, denominator) for numerator, denominator in pairs]
    if any(support == 0 for support in supports):
        return _undefined("zero_class_support", evidence)
    _require(all(denominator > 0 for _, denominator in pairs))
    total = sum((Fraction(n, d) for n, d in pairs), Fraction(0))
    return _defined(total / len(pairs), evidence)


def _indicator(value, reason=None):
    return {"value": value, "reason": reason}


def _sign(number):
    return (number > 0) - (number < 0)


def _zeros(rows, columns):
    return [[0] * columns for _ in range(rows)]


def _trace(matrix):
    return sum(matrix[i][i] for i in range(len(matrix)))


def _total(matrix):
    return sum(sum(row) for row in matrix)


# ---------------------------------------------------------------------------
# Primary estimands and transitions (contract section 4)
# ---------------------------------------------------------------------------

PAIR_KEYS = ("gold", "h_label", "d_label", "h_manipulation", "d_manipulation")


def _check_pair_row(row):
    _require_keys(row, PAIR_KEYS)
    _require_label(row["gold"], FOUR_LABELS)
    _require_optional_label(row["h_label"], FOUR_LABELS)
    _require_optional_label(row["d_label"], FOUR_LABELS)
    _require_bool(row["h_manipulation"])
    _require_bool(row["d_manipulation"])


# Integer sufficient statistics of a set of rows, in fixed column order.
STATISTICS = (
    ("n", "paired_valid", "per_protocol", "sum_valid", "sum_all", "sum_pp")
    + tuple("support_" + label for label in FOUR_LABELS)
    + tuple("h_correct_" + label for label in FOUR_LABELS)
    + tuple("d_correct_" + label for label in FOUR_LABELS)
)
_COLUMN = {name: position for position, name in enumerate(STATISTICS)}
_SUPPORT = _COLUMN["support_" + FOUR_LABELS[0]]
_H_CORRECT = _COLUMN["h_correct_" + FOUR_LABELS[0]]
_D_CORRECT = _COLUMN["d_correct_" + FOUR_LABELS[0]]


def sufficient_statistics(rows):
    """Sums over H-matched/D-matched rows, as Python integers."""
    stats = [0] * len(STATISTICS)
    for row in rows:
        _check_pair_row(row)
        h_correct = int(row["h_label"] == row["gold"])
        d_correct = int(row["d_label"] == row["gold"])
        difference = d_correct - h_correct
        stats[_COLUMN["n"]] += 1
        stats[_COLUMN["sum_all"]] += difference
        if row["h_label"] is None or row["d_label"] is None:
            continue
        gold = FOUR_LABELS.index(row["gold"])
        stats[_COLUMN["paired_valid"]] += 1
        stats[_COLUMN["sum_valid"]] += difference
        stats[_SUPPORT + gold] += 1
        stats[_H_CORRECT + gold] += h_correct
        stats[_D_CORRECT + gold] += d_correct
        if row["h_manipulation"] and row["d_manipulation"]:
            stats[_COLUMN["per_protocol"]] += 1
            stats[_COLUMN["sum_pp"]] += difference
    return stats


def same_prominence(paired_valid, n):
    """True iff paired-valid coverage < 0.95, decided on integers."""
    if n == 0:
        return None
    return paired_valid * 20 < n * 19


def robustness(delta_valid_exact, delta_all_exact):
    if delta_valid_exact is None:
        return _indicator(None, "undefined_delta_valid")
    _require(delta_all_exact is not None)
    signs = (_sign(delta_valid_exact["numerator"]), _sign(delta_all_exact["numerator"]))
    return _indicator(signs[0] != 0 and signs[0] == signs[1])


def direction_consistency(delta_valid_exacts):
    if any(exact is None for exact in delta_valid_exacts):
        return _indicator(None, "undefined_model_delta")
    signs = {_sign(exact["numerator"]) for exact in delta_valid_exacts}
    return _indicator(signs in ({1}, {-1}))


def primary_block(rows):
    stats = sufficient_statistics(rows)
    n = stats[_COLUMN["n"]]
    paired = stats[_COLUMN["paired_valid"]]
    protocol = stats[_COLUMN["per_protocol"]]
    supports = stats[_SUPPORT:_SUPPORT + 4]
    h_class = stats[_H_CORRECT:_H_CORRECT + 4]
    d_class = stats[_D_CORRECT:_D_CORRECT + 4]
    h_valid = sum(1 for row in rows if row["h_label"] is not None)
    d_valid = sum(1 for row in rows if row["d_label"] is not None)
    delta_valid = estimate(stats[_COLUMN["sum_valid"]], paired, "zero_paired_valid")
    delta_all = estimate(stats[_COLUMN["sum_all"]], n, "zero_test_population")
    return {
        "n": n,
        "h_valid": h_valid,
        "d_valid": d_valid,
        "h_valid_rate": estimate(h_valid, n, "zero_test_population"),
        "d_valid_rate": estimate(d_valid, n, "zero_test_population"),
        "paired_valid": paired,
        "per_protocol": protocol,
        "paired_coverage": estimate(paired, n, "zero_test_population"),
        "per_protocol_coverage": estimate(protocol, n, "zero_test_population"),
        "delta_valid": delta_valid,
        "delta_all": delta_all,
        "delta_pp": estimate(stats[_COLUMN["sum_pp"]], protocol, "zero_per_protocol"),
        "class_supports": supports,
        "h_class_correct": h_class,
        "d_class_correct": d_class,
        "delta_macro_recall": macro_estimate(
            [(d - h, s) for d, h, s in zip(d_class, h_class, supports)], supports),
        "delta_all_same_prominence": same_prominence(paired, n),
        "robust_to_invalid_handling": robustness(delta_valid["exact"], delta_all["exact"]),
    }


def _group_rates(counts, paired):
    return {name: estimate(count, paired, "zero_paired_valid") for name, count in counts.items()}


def transitions_block(rows):
    matrix = _zeros(4, 4)
    counts = {name: {"corrective": 0, "harmful": 0, "accuracy_neutral": 0} for name in GROUPS}
    h_correct = d_correct = 0
    for row in rows:
        _check_pair_row(row)
        h, d, gold = row["h_label"], row["d_label"], row["gold"]
        if h is None or d is None:
            continue
        matrix[FOUR_LABELS.index(h)][FOUR_LABELS.index(d)] += 1
        h_correct += h == gold
        d_correct += d == gold
        if h == d:
            continue
        if d == "neutral":
            group = "into_neutral"
        elif h == "neutral":
            group = "out_of_neutral"
        else:
            group = "non_neutral_switch"
        if d == gold:
            kind = "corrective"
        elif h == gold:
            kind = "harmful"
        else:
            kind = "accuracy_neutral"
        counts[group][kind] += 1
    paired = _total(matrix)
    groups = {}
    for name in GROUPS:
        block = dict(counts[name])
        block["net_count"] = block["corrective"] - block["harmful"]
        block["rates"] = _group_rates(dict(block), paired)
        groups[name] = block
    net_sum = sum(groups[name]["net_count"] for name in GROUPS)
    difference = d_correct - h_correct
    _require(net_sum == difference, STOP_IDENTITY)
    into = groups["into_neutral"]
    return {
        "matrix": matrix,
        "groups": groups,
        "over_neutralization": estimate(
            into["harmful"] + into["accuracy_neutral"], paired, "zero_paired_valid"),
        "identity": {
            "signed_correct_count_difference": difference,
            "group_net_sum": net_sum,
            "verified": True,
        },
    }


# ---------------------------------------------------------------------------
# Conditions, diagnostics and baseline (contract section 5)
# ---------------------------------------------------------------------------

CONDITION_ROW_KEYS = ("gold", "prediction_valid", "label", "schema_compliant", "fence_stripped")


def _condition_from_counts(condition, confusion_all, schema_count, fence_count):
    n = _total(confusion_all)
    confusion_valid = [row[:4] for row in confusion_all]
    valid = _total(confusion_valid)
    correct = _trace(confusion_valid)
    label_counts = [sum(row[column] for row in confusion_all) for column in range(5)]
    return {
        "condition": condition,
        "n": n,
        "valid_count": valid,
        "valid_coverage": estimate(valid, n, "zero_test_population"),
        "schema_compliant_count": schema_count,
        "schema_compliant_rate": estimate(schema_count, n, "zero_test_population"),
        "fence_stripped_count": fence_count,
        "fence_stripped_rate": estimate(fence_count, n, "zero_test_population"),
        "accuracy_valid": estimate(correct, valid, "zero_valid_predictions"),
        "accuracy_all": estimate(correct, n, "zero_test_population"),
        "label_counts": label_counts,
        "label_shares_all": [estimate(c, n, "zero_test_population") for c in label_counts],
        "label_shares_valid": [
            estimate(c, valid, "zero_valid_predictions") for c in label_counts[:4]],
        "confusion_valid": confusion_valid,
        "confusion_all": confusion_all,
    }


def condition_block(condition, rows):
    _require(condition in CONDITIONS)
    confusion = _zeros(4, 5)
    schema_count = fence_count = 0
    for row in rows:
        _require_keys(row, CONDITION_ROW_KEYS)
        _require_label(row["gold"], FOUR_LABELS)
        for flag in ("prediction_valid", "schema_compliant", "fence_stripped"):
            _require_bool(row[flag])
        _require_optional_label(row["label"], FOUR_LABELS)
        _require((row["label"] is not None) == row["prediction_valid"])
        column = FOUR_LABELS.index(row["label"]) if row["prediction_valid"] else 4
        confusion[FOUR_LABELS.index(row["gold"])][column] += 1
        schema_count += row["schema_compliant"]
        fence_count += row["fence_stripped"]
    return _condition_from_counts(condition, confusion, schema_count, fence_count)


def h_diagnostics(records):
    histogram = {}
    manipulation = within = 0
    for record in records:
        _require_keys(record, ("count", "within_two", "manipulation"))
        _require_bool(record["manipulation"])
        manipulation += record["manipulation"]
        count = record["count"]
        if count is None:
            _require(record["within_two"] is None)
            continue
        _require(_is_int(count) and count >= 0)
        _require_bool(record["within_two"])
        _require(record["within_two"] == (count <= 2))
        histogram[count] = histogram.get(count, 0) + 1
        within += record["within_two"]
    n = len(records)
    available = sum(histogram.values())
    return {
        "manipulation": estimate(manipulation, n, "zero_test_population"),
        "count_available": available,
        "missing_count": n - available,
        "histogram": [{"sentence_count": key, "count": histogram[key]} for key in sorted(histogram)],
        "within_two": estimate(within, available, "zero_assessment_count_available"),
        "count_coverage": estimate(available, n, "zero_test_population"),
    }


def _d_rule_state(evaluable, valid):
    _require_bool(evaluable)
    if not evaluable:
        _require(valid is None)
        return "not_evaluable"
    _require_bool(valid)
    return "valid" if valid else "invalid"


def _check_d_rule(state, label):
    _require(type(state) is str and state in D_RULE_STATES)
    if state == "valid":
        _require_label(label, FOUR_LABELS)
    else:
        _require(label is None)


def d_diagnostics(records):
    """D-matched diagnostics, except the separately reported inactive fields."""
    states = dict.fromkeys(D_RULE_STATES, 0)
    labels = [0] * 4
    manipulation = 0
    for record in records:
        _require_keys(record, ("d_rule_evaluable", "d_manipulation_applied",
                               "d_rule_valid", "d_rule_label"))
        _require_bool(record["d_manipulation_applied"])
        state = _d_rule_state(record["d_rule_evaluable"], record["d_rule_valid"])
        _check_d_rule(state, record["d_rule_label"])
        states[state] += 1
        manipulation += record["d_manipulation_applied"]
        if state == "valid":
            labels[FOUR_LABELS.index(record["d_rule_label"])] += 1
    n = len(records)
    return {
        "manipulation": estimate(manipulation, n, "zero_test_population"),
        "evaluable": estimate(states["invalid"] + states["valid"], n, "zero_test_population"),
        "state_counts": states,
        "state_shares": {
            state: estimate(states[state], n, "zero_test_population") for state in D_RULE_STATES},
        "valid_rule_label_counts": labels,
        "valid_rule_label_shares": [
            estimate(count, states["valid"], "zero_d_rule_valid") for count in labels],
        "valid_rule_coverage": estimate(states["valid"], n, "zero_test_population"),
    }


def inactive_field_diagnostics(records):
    counts = {branch: [0, 0] for branch in INACTIVE_BRANCHES}  # noncompliant, compliant
    for record in records:
        if record is None:
            continue
        _require_keys(record, ("reference_status", "inactive_field", "compliant"))
        branch = (record["reference_status"], record["inactive_field"])
        _require(all(type(part) is str for part in branch) and branch in counts)
        _require_bool(record["compliant"])
        counts[branch][record["compliant"]] += 1
    return [{
        "reference_status": branch[0],
        "inactive_field": branch[1],
        "observed": sum(counts[branch]),
        "compliant": counts[branch][1],
        "noncompliant": counts[branch][0],
        "unavailable_over_all": len(records) - sum(counts[branch]),
        "compliance_rate": estimate(counts[branch][1], sum(counts[branch]), "zero_population"),
    } for branch in INACTIVE_BRANCHES]


def _class_metrics(matrix, prediction_order):
    """J17 B9.1 metrics. Gold rows and the first three columns are NLI_LABELS."""
    classes, recalls, f1s, supports = [], [], [], []
    for c, label in enumerate(NLI_LABELS):
        support = sum(matrix[c])
        tp = matrix[c][c]
        fp = sum(matrix[g][c] for g in range(3)) - tp
        fn = support - tp
        supports.append(support)
        recalls.append((tp, support))
        f1s.append((2 * tp, 2 * tp + fp + fn))
        classes.append({
            "label": label, "support": support, "tp": tp, "fp": fp, "fn": fn,
            "precision": estimate(tp, tp + fp, "zero_predicted_class"),
            "recall": estimate(tp, support, "zero_class_support"),
            "f1": estimate(2 * tp, 2 * tp + fp + fn, "zero_f1_denominator"),
        })
    n = _total(matrix)
    return {
        "n": n,
        "gold_order": list(NLI_LABELS),
        "prediction_order": list(prediction_order),
        "matrix": matrix,
        "accuracy": estimate(_trace(matrix), n, "zero_population"),
        "classes": classes,
        "macro_recall": macro_estimate(recalls, supports),
        "macro_f1": macro_estimate(f1s, supports),
    }


def _baseline_from_counts(n, four_by_three):
    evaluable = _total(four_by_three)
    # P_B: the four-class table without gold "ambiguous", in NLI row order.
    matrix = [list(four_by_three[FOUR_LABELS.index(label)]) for label in NLI_LABELS]
    ambiguous = sum(four_by_three[FOUR_LABELS.index("ambiguous")])
    return {
        "n": n,
        "evaluable": evaluable,
        "not_evaluable_overlength": n - evaluable,
        "pb": _total(matrix),
        "baseline_pb": _class_metrics(matrix, NLI_LABELS),
        "four_by_three": {
            "gold_order": list(FOUR_LABELS),
            "prediction_order": list(NLI_LABELS),
            "matrix": four_by_three,
        },
        "ambiguous_recall": estimate(0, ambiguous, "zero_class_support"),
    }


def baseline_block(rows):
    """rows: {"gold", "baseline"}; baseline is None iff not evaluable."""
    four_by_three = _zeros(4, 3)
    for row in rows:
        _require_keys(row, ("gold", "baseline"))
        _require_label(row["gold"], FOUR_LABELS)
        _require_optional_label(row["baseline"], NLI_LABELS)
        if row["baseline"] is not None:
            four_by_three[FOUR_LABELS.index(row["gold"])][
                NLI_LABELS.index(row["baseline"])] += 1
    return _baseline_from_counts(len(rows), four_by_three)


def _comparison_from_matrix(condition, matrix):
    valid_only = [row[:4] + [0] for row in matrix]
    pb = _total(matrix)
    return {
        "condition": condition,
        "llm_pb": _class_metrics(matrix, LLM_PB_COLUMNS),
        "llm_pb_valid_only": _class_metrics(valid_only, LLM_PB_COLUMNS),
        "llm_valid_coverage_on_pb": estimate(_total(valid_only), pb, "zero_population"),
        "llm_ambiguous_rate_on_pb": estimate(
            sum(row[3] for row in matrix), pb, "zero_population"),
    }


def baseline_comparison_block(condition, rows):
    """rows: {"gold", "baseline", "llm"}; only P_B rows are counted."""
    _require(condition in CONDITIONS)
    matrix = _zeros(3, 5)
    for row in rows:
        _require_keys(row, ("gold", "baseline", "llm"))
        _require_label(row["gold"], FOUR_LABELS)
        _require_optional_label(row["baseline"], NLI_LABELS)
        _require_optional_label(row["llm"], FOUR_LABELS)
        if row["baseline"] is None or row["gold"] == "ambiguous":
            continue
        prediction = "invalid" if row["llm"] is None else row["llm"]
        matrix[NLI_LABELS.index(row["gold"])][LLM_PB_COLUMNS.index(prediction)] += 1
    return _comparison_from_matrix(condition, matrix)


# ---------------------------------------------------------------------------
# Secondary block (contract section 6)
# ---------------------------------------------------------------------------

def secondary_block(rows):
    """rows: gold, one label or None per condition, d_rule_state, d_rule_label."""
    states = dict.fromkeys(D_RULE_STATES, 0)
    confusion = _zeros(4, 4)
    q = agreement = 0
    for row in rows:
        _require_keys(row, ("gold", "d_rule_state", D_RULE_KEY) + CONDITIONS)
        _require_label(row["gold"], FOUR_LABELS)
        for condition in CONDITIONS:
            _require_optional_label(row[condition], FOUR_LABELS)
        _check_d_rule(row["d_rule_state"], row[D_RULE_KEY])
        states[row["d_rule_state"]] += 1
        if row["d_rule_state"] == "valid":
            confusion[FOUR_LABELS.index(row["gold"])][FOUR_LABELS.index(row[D_RULE_KEY])] += 1
            if row["D-matched"] is not None:
                q += 1
                agreement += row["D-matched"] == row[D_RULE_KEY]
    n = len(rows)
    contrasts = []
    for first, second in CONTRASTS:
        paired = [r for r in rows if r[first] is not None and r[second] is not None]
        first_correct = sum(r[first] == r["gold"] for r in paired)
        second_correct = sum(r[second] == r["gold"] for r in paired)
        difference = second_correct - first_correct
        all_difference = sum(int(r[second] == r["gold"]) - int(r[first] == r["gold"]) for r in rows)
        size = len(paired)
        contrasts.append({
            "first": first,
            "second": second,
            "paired_n": size,
            "coverage": estimate(size, n, "zero_test_population"),
            "first_accuracy": estimate(first_correct, size, "zero_secondary_pair"),
            "second_accuracy": estimate(second_correct, size, "zero_secondary_pair"),
            "signed_correct_difference": difference,
            "delta": estimate(difference, size, "zero_secondary_pair"),
            "delta_all": estimate(all_difference, n, "zero_test_population"),
            "first_valid_coverage": estimate(
                sum(r[first] is not None for r in rows), n, "zero_test_population"),
            "second_valid_coverage": estimate(
                sum(r[second] is not None for r in rows), n, "zero_test_population"),
        })
    return {
        "d_rule_state_counts": states,
        "q": q,
        "q_coverage": estimate(q, n, "zero_test_population"),
        "agreement": estimate(agreement, q, "zero_q"),
        "disagreement": estimate(q - agreement, q, "zero_q"),
        "d_rule_accuracy": estimate(_trace(confusion), states["valid"], "zero_d_rule_valid"),
        "d_rule_confusion": confusion,
        "contrasts": contrasts,
    }


# ---------------------------------------------------------------------------
# Bootstrap (contract section 7)
# ---------------------------------------------------------------------------

def canonical_components(row_ids, group_ids):
    """Group order by first occurrence over strictly ascending row_id."""
    _require(len(row_ids) == len(group_ids))
    _require(all(_is_int(i) and i >= 0 for i in row_ids))
    _require(all(a < b for a, b in zip(row_ids, row_ids[1:])))
    _require(all(type(g) is str and g for g in group_ids))
    return list(dict.fromkeys(group_ids))


def component_statistics(rows, group_ids, components):
    """int64 matrix, one row of sufficient statistics per canonical component."""
    _require(len(rows) == len(group_ids) and len(set(components)) == len(components))
    members = {group: [] for group in components}
    for row, group in zip(rows, group_ids):
        _require(group in members)
        members[group].append(row)
    _require(all(members.values()))
    return np.array([sufficient_statistics(members[g]) for g in components], dtype=np.int64)


def require_index_matrix(matrix, replicates, components):
    _require(isinstance(matrix, np.ndarray) and matrix.dtype == np.uint16)
    _require(matrix.shape == (replicates, components) and matrix.size > 0)
    _require(int(matrix.max()) < components)


def bootstrap_statistics(matrix, statistics, batch_size=5000):
    """Weighted int64 sums of the component statistics for every replicate."""
    _require(isinstance(statistics, np.ndarray) and statistics.dtype == np.int64)
    _require(statistics.ndim == 2 and statistics.shape[1] == len(STATISTICS))
    components = statistics.shape[0]
    replicates = matrix.shape[0]
    require_index_matrix(matrix, replicates, components)
    _require(_is_int(batch_size) and batch_size > 0)
    result = np.empty((replicates, len(STATISTICS)), dtype=np.int64)
    for start in range(0, replicates, batch_size):
        block = matrix[start:start + batch_size].astype(np.int64)
        size = block.shape[0]
        offsets = np.arange(size, dtype=np.int64)[:, None] * components
        weights = np.bincount((block + offsets).ravel(), minlength=size * components)
        weights = weights.reshape(size, components).astype(np.int64)
        result[start:start + size] = weights @ statistics
    return result


def _replicate_ratio(numerators, denominators):
    defined = denominators > 0
    values = np.zeros(numerators.shape, dtype=np.float64)
    np.divide(numerators.astype(np.float64), denominators.astype(np.float64),
              out=values, where=defined)
    return values, defined


def replicate_estimands(sums):
    """estimand -> (float64 values, defined mask). Undefined slots hold 0.0."""
    def column(name):
        return sums[:, _COLUMN[name]]

    total = np.zeros(sums.shape[0], dtype=np.float64)
    all_defined = np.ones(sums.shape[0], dtype=bool)
    for c in range(4):  # fixed class order, then one division by 4
        values, defined = _replicate_ratio(
            sums[:, _D_CORRECT + c] - sums[:, _H_CORRECT + c], sums[:, _SUPPORT + c])
        total = total + values
        all_defined &= defined
    return {
        "delta_valid": _replicate_ratio(column("sum_valid"), column("paired_valid")),
        "delta_all": _replicate_ratio(column("sum_all"), column("n")),
        "delta_pp": _replicate_ratio(column("sum_pp"), column("per_protocol")),
        "delta_macro_recall": (np.where(all_defined, total / 4.0, 0.0), all_defined),
    }


def _interval(finite_values, available, probabilities):
    if not available:
        return {"bounds": None, "reason": INTERVAL_UNAVAILABLE}
    bounds = np.quantile(finite_values, np.array(probabilities, dtype=np.float64), method="linear")
    lower, upper = (float(bound) + 0.0 for bound in bounds)
    _require(math.isfinite(lower) and math.isfinite(upper), STOP_NONFINITE)
    return {"bounds": [lower, upper], "reason": None}


def _evidence_and_direction(interval):
    if interval["bounds"] is None:
        return _indicator(None, interval["reason"]), _indicator(None, interval["reason"])
    lower, upper = interval["bounds"]
    if lower > 0:
        return _indicator(True), _indicator("positive")
    if upper < 0:
        return _indicator(True), _indicator("negative")
    return _indicator(False), _indicator(None, NOT_ONE_SIDED)


def estimand_inference(values, defined, adjusted):
    """Interval block of one estimand; `adjusted` only for the primary."""
    _require(isinstance(values, np.ndarray) and values.dtype == np.float64)
    _require(isinstance(defined, np.ndarray) and defined.dtype == np.bool_)
    _require(values.shape == defined.shape == (REPLICATES,))
    finite_values = values[defined]
    _require(bool(np.isfinite(finite_values).all()), STOP_NONFINITE)
    finite_count = int(finite_values.size)
    available = finite_count * 20 >= REPLICATES * 19
    unadjusted = _interval(finite_values, available, UNADJUSTED_Q)
    block = {
        "finite_count": finite_count,
        "finite_fraction": estimate(finite_count, REPLICATES, None),
        "unadjusted": unadjusted,
    }
    if adjusted:
        bonferroni = _interval(finite_values, available, BONFERRONI_Q)
        block["bonferroni"] = bonferroni
        block["nominal_evidence"], block["nominal_direction"] = _evidence_and_direction(unadjusted)
        block["familywise_confirmed"], block["adjusted_direction"] = (
            _evidence_and_direction(bonferroni))
    return block


def inference_block(replicates):
    _require_keys(replicates, ESTIMANDS)
    return {
        "b": REPLICATES,
        "m": MODELS_M,
        "estimands": {
            name: estimand_inference(*replicates[name], adjusted=name == "delta_valid")
            for name in ESTIMANDS},
    }


# ---------------------------------------------------------------------------
# Normalized input and assembly (contract section 2)
# ---------------------------------------------------------------------------

_COMMON_CONDITION_KEYS = (
    "condition", "prediction_valid", "label", "schema_compliant", "fence_stripped")
_EXTRA_CONDITION_KEYS = {
    "H-base": (),
    "H-direct": (),
    "H-matched": ("h_manipulation_applied", "assessment_sentence_count",
                  "assessment_within_two_sentences"),
    "D-matched": ("d_manipulation_applied", "inactive_field_compliance"),
}


def _flag(value):
    """A null parser flag counts as not true (contract section 2)."""
    _require(value is None or type(value) is bool)
    return value is True


def _check_model_row(row):
    _require_keys(row, ("row_id", "group_id", "gold", "conditions", "d_rule"))
    _require(_is_int(row["row_id"]) and row["row_id"] >= 0)
    _require(type(row["group_id"]) is str and row["group_id"] != "")
    _require_label(row["gold"], FOUR_LABELS)
    _require(type(row["conditions"]) is list and len(row["conditions"]) == 4)
    for name, item in zip(CONDITIONS, row["conditions"]):
        _require_keys(item, _COMMON_CONDITION_KEYS + _EXTRA_CONDITION_KEYS[name])
        _require(item["condition"] == name)
        _require_bool(item["prediction_valid"])
        _require_optional_label(item["label"], FOUR_LABELS)
        _require((item["label"] is not None) == item["prediction_valid"])
    _require_keys(row["d_rule"], ("state", "label"))
    _check_d_rule(row["d_rule"]["state"], row["d_rule"]["label"])


def _pair_rows(rows):
    return [{
        "gold": row["gold"],
        "h_label": row["conditions"][2]["label"],
        "d_label": row["conditions"][3]["label"],
        "h_manipulation": _flag(row["conditions"][2]["h_manipulation_applied"]),
        "d_manipulation": _flag(row["conditions"][3]["d_manipulation_applied"]),
    } for row in rows]


def _model_diagnostics(rows):
    h_items = [row["conditions"][2] for row in rows]
    d_items = [row["conditions"][3] for row in rows]
    d_matched = d_diagnostics([{
        "d_rule_evaluable": row["d_rule"]["state"] != "not_evaluable",
        "d_rule_valid": {"not_evaluable": None, "invalid": False, "valid": True}[
            row["d_rule"]["state"]],
        "d_rule_label": row["d_rule"]["label"],
        "d_manipulation_applied": _flag(item["d_manipulation_applied"]),
    } for row, item in zip(rows, d_items)])
    d_matched["inactive_field_compliance"] = inactive_field_diagnostics(
        [item["inactive_field_compliance"] for item in d_items])
    return {
        "h_matched": h_diagnostics([{
            "count": item["assessment_sentence_count"],
            "within_two": item["assessment_within_two_sentences"],
            "manipulation": _flag(item["h_manipulation_applied"]),
        } for item in h_items]),
        "d_matched": d_matched,
    }


def baseline_labels(row_ids, baseline_rows):
    """Baseline label or None per row, after an exact row match."""
    _require(len(baseline_rows) == len(row_ids))
    labels = []
    for row_id, row in zip(row_ids, baseline_rows):
        _require_keys(row, ("row_id", "status", "label"))
        _require(_is_int(row["row_id"]) and row["row_id"] == row_id)
        if row["status"] == "evaluable":
            _require_label(row["label"], NLI_LABELS)
        else:
            _require(row["status"] == "not_evaluable_overlength" and row["label"] is None)
        labels.append(row["label"])
    return labels


def model_block(model_id, rows, baseline, replicates):
    """All blocks of one model. `replicates` comes from replicate_estimands."""
    _require(type(model_id) is str and model_id != "")
    _require(len(baseline) == len(rows))
    for row in rows:
        _check_model_row(row)
    pairs = _pair_rows(rows)
    conditions, comparisons = [], []
    for position, name in enumerate(CONDITIONS):
        items = [row["conditions"][position] for row in rows]
        conditions.append(condition_block(name, [
            {"gold": row["gold"], **{key: item[key] for key in CONDITION_ROW_KEYS[1:]}}
            for row, item in zip(rows, items)]))
        comparisons.append(baseline_comparison_block(name, [
            {"gold": row["gold"], "baseline": label, "llm": item["label"]}
            for row, item, label in zip(rows, items, baseline)]))
    secondary_rows = [{
        "gold": row["gold"],
        **{name: row["conditions"][k]["label"] for k, name in enumerate(CONDITIONS)},
        "d_rule_state": row["d_rule"]["state"],
        D_RULE_KEY: row["d_rule"]["label"],
    } for row in rows]
    return {
        "model_id": model_id,
        "primary": primary_block(pairs),
        "transitions": transitions_block(pairs),
        "conditions": conditions,
        "diagnostics": _model_diagnostics(rows),
        "secondary": secondary_block(secondary_rows),
        "baseline_comparison": comparisons,
        "inference": inference_block(replicates),
    }


def assemble_payload(test_rows, components, models, baseline):
    models = sorted(models, key=lambda model: model["model_id"])
    return {
        "result_version": 1,
        "class_orders": {
            "four_labels": list(FOUR_LABELS),
            "nli_labels": list(NLI_LABELS),
            "llm_conditions": list(CONDITIONS),
        },
        "population": {"test_rows": test_rows, "components": components},
        "models": models,
        "baseline": baseline,
        "across_models": {"directionally_consistent": direction_consistency(
            [model["primary"]["delta_valid"]["exact"] for model in models])},
    }


def compute_aggregate(models, baseline_rows, index_matrix, eligible_model_ids):
    """Production entry point: full cardinalities are mandatory here."""
    require_index_matrix(index_matrix, REPLICATES, TEST_COMPONENTS)
    _require(type(models) is list and len(models) == MODELS_M)
    for model in models:
        _require_keys(model, ("model_id", "rows"))
        _require(type(model["model_id"]) is str and type(model["rows"]) is list)
        _require(len(model["rows"]) == TEST_ROWS)
        for row in model["rows"]:
            _check_model_row(row)
    _require(len(set(eligible_model_ids)) == MODELS_M)
    _require(sorted(model["model_id"] for model in models) == sorted(eligible_model_ids))

    reference = [(row["row_id"], row["group_id"], row["gold"]) for row in models[0]["rows"]]
    for model in models[1:]:
        _require([(r["row_id"], r["group_id"], r["gold"]) for r in model["rows"]] == reference)
    row_ids = [item[0] for item in reference]
    group_ids = [item[1] for item in reference]
    components = canonical_components(row_ids, group_ids)
    _require(len(components) == TEST_COMPONENTS)
    baseline = baseline_labels(row_ids, baseline_rows)

    blocks = []
    for model in models:
        statistics = component_statistics(_pair_rows(model["rows"]), group_ids, components)
        replicates = replicate_estimands(bootstrap_statistics(index_matrix, statistics))
        blocks.append(model_block(model["model_id"], model["rows"], baseline, replicates))
    payload = assemble_payload(TEST_ROWS, TEST_COMPONENTS, blocks, baseline_block(
        [{"gold": item[2], "baseline": label} for item, label in zip(reference, baseline)]))
    validate_payload(payload)
    return payload


# ---------------------------------------------------------------------------
# Payload validation (contract section 12) and serialization (section 10)
# ---------------------------------------------------------------------------

def _same(actual, expected):
    """Strict equality: types are compared too, so 0, 0.0 and False differ."""
    if type(actual) is not type(expected):
        return False
    if type(expected) is dict:
        return set(actual) == set(expected) and all(
            _same(actual[key], expected[key]) for key in expected)
    if type(expected) is list:
        return len(actual) == len(expected) and all(map(_same, actual, expected))
    return actual == expected


def _require_same(actual, expected):
    _require(_same(actual, expected))


def _require_count(value):
    _require(_is_int(value) and value >= 0)


def _require_counts(values, length):
    _require(type(values) is list and len(values) == length)
    for value in values:
        _require_count(value)


def _require_matrix(matrix, rows, columns):
    _require(type(matrix) is list and len(matrix) == rows)
    for row in matrix:
        _require_counts(row, columns)


def _evidence_numerator(item, denominator, reason):
    """Self-consistency of one simple Estimate; returns its numerator."""
    _require_keys(item, ("value", "exact", "reason", "evidence"))
    _require(type(item["evidence"]) is list and len(item["evidence"]) == 1)
    _require_keys(item["evidence"][0], ("numerator", "denominator"))
    numerator = item["evidence"][0]["numerator"]
    _require(_is_int(numerator) and abs(numerator) <= denominator)
    _require_same(item, estimate(numerator, denominator, reason))
    return numerator


def _overlap_bounds(total, sizes):
    """Possible size of the intersection of subsets of one set of `total` rows."""
    return max(0, sum(sizes) - (len(sizes) - 1) * total), min(sizes)


def _require_overlap(size, total, sizes):
    lower, upper = _overlap_bounds(total, sizes)
    _require(lower <= size <= upper)


def _require_paired_by_gold(size, golds, first, second):
    """Overlap limits of two valid sets, summed over gold classes."""
    bounds = [_overlap_bounds(g, (a, b)) for g, a, b in zip(golds, first, second)]
    _require(sum(b[0] for b in bounds) <= size <= sum(b[1] for b in bounds))


def _validate_model(model, n, components, baseline):
    _require_keys(model, ("model_id", "primary", "transitions", "conditions", "diagnostics",
                          "secondary", "baseline_comparison", "inference"))
    _require(type(model["model_id"]) is str and model["model_id"] != "")

    # Conditions: every derived field is rebuilt from its counts.
    conditions = model["conditions"]
    _require(type(conditions) is list and len(conditions) == 4)
    golds = None
    correct, valid, valid_by_gold = {}, {}, {}
    for name, block in zip(CONDITIONS, conditions):
        _require(type(block) is dict)
        for key in ("confusion_all", "schema_compliant_count", "fence_stripped_count"):
            _require(key in block)
        _require_matrix(block["confusion_all"], 4, 5)
        for key in ("schema_compliant_count", "fence_stripped_count"):
            _require_count(block[key])
            _require(block[key] <= n)
        _require_same(block, _condition_from_counts(
            name, block["confusion_all"], block["schema_compliant_count"],
            block["fence_stripped_count"]))
        _require(block["n"] == n)
        margins = [sum(row) for row in block["confusion_all"]]
        _require(golds is None or margins == golds)
        golds = margins
        correct[name] = _trace(block["confusion_valid"])
        valid[name] = block["valid_count"]
        valid_by_gold[name] = [sum(row) for row in block["confusion_valid"]]

    # Transitions.
    transitions = model["transitions"]
    _require_keys(transitions, ("matrix", "groups", "over_neutralization", "identity"))
    matrix = transitions["matrix"]
    _require_matrix(matrix, 4, 4)
    paired = _total(matrix)
    h_block, d_block = conditions[2], conditions[3]
    for k in range(4):  # paired predictions are a subset of each side's predictions
        _require(sum(matrix[k]) <= h_block["label_counts"][k])
        _require(sum(row[k] for row in matrix) <= d_block["label_counts"][k])
    neutral = FOUR_LABELS.index("neutral")
    into = sum(row[neutral] for row in matrix) - matrix[neutral][neutral]
    out = sum(matrix[neutral]) - matrix[neutral][neutral]
    sizes = {"into_neutral": into, "out_of_neutral": out,
             "non_neutral_switch": paired - _trace(matrix) - into - out}
    _require_keys(transitions["groups"], GROUPS)
    net_sum = 0
    for name in GROUPS:
        group = transitions["groups"][name]
        _require_keys(group, ("corrective", "harmful", "accuracy_neutral", "net_count", "rates"))
        for key in ("corrective", "harmful", "accuracy_neutral"):
            _require_count(group[key])
        _require(group["corrective"] + group["harmful"] + group["accuracy_neutral"] == sizes[name])
        _require_same(group["net_count"], group["corrective"] - group["harmful"])
        _require_same(group["rates"], _group_rates(
            {key: group[key] for key in group if key != "rates"}, paired))
        net_sum += group["net_count"]
    group = transitions["groups"]["into_neutral"]
    _require_same(transitions["over_neutralization"], estimate(
        group["harmful"] + group["accuracy_neutral"], paired, "zero_paired_valid"))
    _require(_same(transitions["identity"], {
        "signed_correct_count_difference": net_sum, "group_net_sum": net_sum,
        "verified": True}), STOP_IDENTITY)

    # Primary: rebuilt from the condition and transition counts.
    primary = model["primary"]
    _require(type(primary) is dict)
    for key in ("class_supports", "h_class_correct", "d_class_correct"):
        _require(key in primary)
        _require_counts(primary[key], 4)
    _require("per_protocol" in primary and "delta_pp" in primary)
    _require_count(primary["per_protocol"])
    supports, h_class, d_class = (
        primary[key] for key in ("class_supports", "h_class_correct", "d_class_correct"))
    protocol = primary["per_protocol"]
    _require(sum(supports) == paired and protocol <= paired)
    for k in range(4):
        h_valid, d_valid = valid_by_gold["H-matched"][k], valid_by_gold["D-matched"][k]
        _require_overlap(supports[k], golds[k], (h_valid, d_valid))
        # Correct paired rows: correct rows intersected with paired rows.
        _require_overlap(h_class[k], h_valid, (h_block["confusion_all"][k][k], supports[k]))
        _require_overlap(d_class[k], d_valid, (d_block["confusion_all"][k][k], supports[k]))
    _require(sum(d_class) - sum(h_class) == net_sum, STOP_IDENTITY)
    protocol_sum = _evidence_numerator(primary["delta_pp"], protocol, "zero_per_protocol")
    corrective = sum(transitions["groups"][name]["corrective"] for name in GROUPS)
    harmful = sum(transitions["groups"][name]["harmful"] for name in GROUPS)
    _require(-harmful <= protocol_sum <= corrective)
    _require(abs(net_sum - protocol_sum) <= paired - protocol)
    delta_valid = estimate(net_sum, paired, "zero_paired_valid")
    delta_all = estimate(correct["D-matched"] - correct["H-matched"], n, "zero_test_population")
    _require_same(primary, {
        "n": n,
        "h_valid": valid["H-matched"],
        "d_valid": valid["D-matched"],
        "h_valid_rate": estimate(valid["H-matched"], n, "zero_test_population"),
        "d_valid_rate": estimate(valid["D-matched"], n, "zero_test_population"),
        "paired_valid": paired,
        "per_protocol": protocol,
        "paired_coverage": estimate(paired, n, "zero_test_population"),
        "per_protocol_coverage": estimate(protocol, n, "zero_test_population"),
        "delta_valid": delta_valid,
        "delta_all": delta_all,
        "delta_pp": estimate(protocol_sum, protocol, "zero_per_protocol"),
        "class_supports": supports,
        "h_class_correct": h_class,
        "d_class_correct": d_class,
        "delta_macro_recall": macro_estimate(
            [(d - h, s) for d, h, s in zip(d_class, h_class, supports)], supports),
        "delta_all_same_prominence": same_prominence(paired, n),
        "robust_to_invalid_handling": robustness(delta_valid["exact"], delta_all["exact"]),
    })

    # Secondary.
    secondary = model["secondary"]
    _require_keys(secondary, ("d_rule_state_counts", "q", "q_coverage", "agreement",
                              "disagreement", "d_rule_accuracy", "d_rule_confusion", "contrasts"))
    states = secondary["d_rule_state_counts"]
    _require_keys(states, D_RULE_STATES)
    _require_counts([states[state] for state in D_RULE_STATES], 3)
    _require(sum(states.values()) == n)
    confusion = secondary["d_rule_confusion"]
    _require_matrix(confusion, 4, 4)
    _require(_total(confusion) == states["valid"])
    _require(all(sum(row) <= gold for row, gold in zip(confusion, golds)))
    q = secondary["q"]
    _require_count(q)
    _require(q <= min(states["valid"], valid["D-matched"]))
    agreement = _evidence_numerator(secondary["agreement"], q, "zero_q")
    _require(agreement >= 0)
    _require_same(secondary["disagreement"], estimate(q - agreement, q, "zero_q"))
    _require_same(secondary["q_coverage"], estimate(q, n, "zero_test_population"))
    _require_same(secondary["d_rule_accuracy"], estimate(
        _trace(confusion), states["valid"], "zero_d_rule_valid"))
    _require(type(secondary["contrasts"]) is list and len(secondary["contrasts"]) == 3)
    correct[D_RULE_KEY], valid[D_RULE_KEY] = _trace(confusion), states["valid"]
    valid_by_gold[D_RULE_KEY] = [sum(row) for row in confusion]
    for (first, second), item in zip(CONTRASTS, secondary["contrasts"]):
        _require(type(item) is dict and "paired_n" in item)
        _require("first_accuracy" in item and "second_accuracy" in item)
        size = item["paired_n"]
        _require_count(size)
        _require_paired_by_gold(size, golds, valid_by_gold[first], valid_by_gold[second])
        a = _evidence_numerator(item["first_accuracy"], size, "zero_secondary_pair")
        b = _evidence_numerator(item["second_accuracy"], size, "zero_secondary_pair")
        _require_overlap(a, valid[first], (correct[first], size))
        _require_overlap(b, valid[second], (correct[second], size))
        _require_same(item, {
            "first": first,
            "second": second,
            "paired_n": size,
            "coverage": estimate(size, n, "zero_test_population"),
            "first_accuracy": item["first_accuracy"],
            "second_accuracy": item["second_accuracy"],
            "signed_correct_difference": b - a,
            "delta": estimate(b - a, size, "zero_secondary_pair"),
            "delta_all": estimate(correct[second] - correct[first], n, "zero_test_population"),
            "first_valid_coverage": estimate(valid[first], n, "zero_test_population"),
            "second_valid_coverage": estimate(valid[second], n, "zero_test_population"),
        })
    _require(secondary["contrasts"][2]["paired_n"] == q)
    a, b = (secondary["contrasts"][2][key]["evidence"][0]["numerator"]
            for key in ("first_accuracy", "second_accuracy"))
    _require(max(0, a + b - q) <= agreement <= q - abs(a - b))

    # Diagnostics.
    _require_keys(model["diagnostics"], ("h_matched", "d_matched"))
    h_block = model["diagnostics"]["h_matched"]
    _require_keys(h_block, ("manipulation", "count_available", "missing_count", "histogram",
                            "within_two", "count_coverage"))
    _require(type(h_block["histogram"]) is list)
    for item in h_block["histogram"]:
        _require_keys(item, ("sentence_count", "count"))
        _require_count(item["sentence_count"])
        _require(_is_int(item["count"]) and item["count"] > 0)
    bins = [item["sentence_count"] for item in h_block["histogram"]]
    _require(all(a < b for a, b in zip(bins, bins[1:])))
    available = sum(item["count"] for item in h_block["histogram"])
    within = sum(item["count"] for item in h_block["histogram"] if item["sentence_count"] <= 2)
    _require_same(h_block["count_available"], available)
    _require_same(h_block["missing_count"], n - available)
    _require(available <= n)
    _require_same(h_block["within_two"], estimate(
        within, available, "zero_assessment_count_available"))
    _require_same(h_block["count_coverage"], estimate(available, n, "zero_test_population"))
    h_applied = _evidence_numerator(h_block["manipulation"], n, "zero_test_population")
    _require(h_applied >= 0)

    d_block = model["diagnostics"]["d_matched"]
    _require(type(d_block) is dict and "manipulation" in d_block)
    _require("inactive_field_compliance" in d_block)
    d_applied = _evidence_numerator(d_block["manipulation"], n, "zero_test_population")
    _require(d_applied >= 0)
    _require_overlap(protocol, n, (paired, h_applied, d_applied))
    labels = [sum(row[column] for row in confusion) for column in range(4)]
    branches = d_block["inactive_field_compliance"]
    _require(type(branches) is list and len(branches) == 2)
    for branch, item in zip(INACTIVE_BRANCHES, branches):
        _require(type(item) is dict and "compliant" in item and "noncompliant" in item)
        _require_count(item["compliant"])
        _require_count(item["noncompliant"])
        observed = item["compliant"] + item["noncompliant"]
        _require_same(item, {
            "reference_status": branch[0],
            "inactive_field": branch[1],
            "observed": observed,
            "compliant": item["compliant"],
            "noncompliant": item["noncompliant"],
            "unavailable_over_all": n - observed,
            "compliance_rate": estimate(item["compliant"], observed, "zero_population"),
        })
    _require(sum(item["observed"] for item in branches) <= n)
    _require_same(d_block, {
        "manipulation": d_block["manipulation"],
        "evaluable": estimate(states["invalid"] + states["valid"], n, "zero_test_population"),
        "state_counts": states,
        "state_shares": {
            state: estimate(states[state], n, "zero_test_population") for state in D_RULE_STATES},
        "valid_rule_label_counts": labels,
        "valid_rule_label_shares": [
            estimate(count, states["valid"], "zero_d_rule_valid") for count in labels],
        "valid_rule_coverage": estimate(states["valid"], n, "zero_test_population"),
        "inactive_field_compliance": branches,
    })

    # Comparison with the baseline on the common P_B.
    comparisons = model["baseline_comparison"]
    _require(type(comparisons) is list and len(comparisons) == 4)
    pb_supports = [item["support"] for item in baseline["baseline_pb"]["classes"]]
    for name, block, item in zip(CONDITIONS, conditions, comparisons):
        _require(type(item) is dict and type(item.get("llm_pb")) is dict)
        _require("matrix" in item["llm_pb"])
        _require_matrix(item["llm_pb"]["matrix"], 3, 5)
        _require_same(item, _comparison_from_matrix(name, item["llm_pb"]["matrix"]))
        _require([sum(row) for row in item["llm_pb"]["matrix"]] == pb_supports)
        for label, row in zip(NLI_LABELS, item["llm_pb"]["matrix"]):
            all_rows = block["confusion_all"][FOUR_LABELS.index(label)]
            for prediction, count in zip(LLM_PB_COLUMNS, row):
                column = 4 if prediction == "invalid" else FOUR_LABELS.index(prediction)
                _require(count <= all_rows[column])

    # Inference: availability, interval order and indicator consistency.
    inference = model["inference"]
    _require_keys(inference, ("b", "m", "estimands"))
    _require_same(inference["b"], REPLICATES)
    _require_same(inference["m"], MODELS_M)
    _require_keys(inference["estimands"], ESTIMANDS)
    for name in ESTIMANDS:
        block = inference["estimands"][name]
        adjusted = name == "delta_valid"
        _require_keys(block, ("finite_count", "finite_fraction", "unadjusted") + ((
            "bonferroni", "nominal_evidence", "familywise_confirmed", "nominal_direction",
            "adjusted_direction") if adjusted else ()))
        _require_count(block["finite_count"])
        _require(block["finite_count"] <= REPLICATES)
        _require_same(block["finite_fraction"], estimate(block["finite_count"], REPLICATES, None))
        available = block["finite_count"] * 20 >= REPLICATES * 19
        for key in ("unadjusted", "bonferroni") if adjusted else ("unadjusted",):
            _validate_interval(block[key], available)
        if adjusted:
            for key, evidence, direction in (
                    ("unadjusted", "nominal_evidence", "nominal_direction"),
                    ("bonferroni", "familywise_confirmed", "adjusted_direction")):
                expected = _evidence_and_direction(block[key])
                _require_same(block[evidence], expected[0])
                _require_same(block[direction], expected[1])
            if available:
                inner, outer = block["unadjusted"]["bounds"], block["bonferroni"]["bounds"]
                _require(outer[0] <= inner[0] and inner[1] <= outer[1])
    finite = {name: inference["estimands"][name]["finite_count"] for name in ESTIMANDS}
    _require(finite["delta_all"] == (REPLICATES if n else 0))
    _require(max(finite["delta_pp"], finite["delta_macro_recall"]) <= finite["delta_valid"])
    # A population empty in the sample is empty in every replicate.
    _require(paired > 0 or finite["delta_valid"] == 0)
    _require(protocol > 0 or finite["delta_pp"] == 0)
    _require(all(supports) or finite["delta_macro_recall"] == 0)
    # Equal populations are defined in exactly the same replicates.
    _require(protocol != paired or finite["delta_pp"] == finite["delta_valid"])
    # Every replicate meets a population that covers all rows, or any nonempty
    # population when there is a single component.
    if n and (paired == n or components == 1):
        _require(paired == 0 or finite["delta_valid"] == REPLICATES)
    if components == 1:
        _require(protocol == 0 or finite["delta_pp"] == REPLICATES)
        _require(not all(supports) or finite["delta_macro_recall"] == REPLICATES)
    return golds


def _validate_interval(interval, available):
    _require_keys(interval, ("bounds", "reason"))
    if not available:
        _require_same(interval, {"bounds": None, "reason": INTERVAL_UNAVAILABLE})
        return
    bounds = interval["bounds"]
    _require(interval["reason"] is None and type(bounds) is list and len(bounds) == 2)
    _require(all(type(bound) is float for bound in bounds))
    _require(all(math.isfinite(bound) for bound in bounds), STOP_NONFINITE)
    _require(-1.0 <= bounds[0] <= bounds[1] <= 1.0)


def validate_payload(payload):
    """Rebuild every derived field from the reported counts; STOP on mismatch."""
    normalize(payload)  # rejects nonfinite numbers and foreign types first
    _require_keys(payload, ("result_version", "class_orders", "population", "models",
                            "baseline", "across_models"))
    _require_same(payload["result_version"], 1)
    _require_same(payload["class_orders"], {
        "four_labels": list(FOUR_LABELS), "nli_labels": list(NLI_LABELS),
        "llm_conditions": list(CONDITIONS)})
    _require_keys(payload["population"], ("test_rows", "components"))
    n, components = payload["population"]["test_rows"], payload["population"]["components"]
    _require_count(n)
    _require_count(components)
    _require(components <= n and (components > 0) == (n > 0))

    baseline = payload["baseline"]
    _require(type(baseline) is dict and type(baseline.get("four_by_three")) is dict)
    _require("matrix" in baseline["four_by_three"])
    _require_matrix(baseline["four_by_three"]["matrix"], 4, 3)
    _require(_total(baseline["four_by_three"]["matrix"]) <= n)
    _require_same(baseline, _baseline_from_counts(n, baseline["four_by_three"]["matrix"]))

    models = payload["models"]
    _require(type(models) is list and len(models) == MODELS_M)
    golds = [_validate_model(model, n, components, baseline) for model in models]
    _require(all(gold == golds[0] for gold in golds))
    _require(all(sum(row) <= gold for row, gold in
                 zip(baseline["four_by_three"]["matrix"], golds[0])))
    ids = [model["model_id"] for model in models]
    _require(all(a < b for a, b in zip(ids, ids[1:])))
    _require_same(payload["across_models"], {"directionally_consistent": direction_consistency(
        [model["primary"]["delta_valid"]["exact"] for model in models])})


def normalize(value):
    """Copy of a JSON value: nonfinite numbers STOP, negative zero becomes 0.0."""
    kind = type(value)
    if value is None or kind in (bool, int, str):
        return value
    if kind is float:
        _require(math.isfinite(value), STOP_NONFINITE)
        return value + 0.0
    if kind is list:
        return [normalize(item) for item in value]
    _require(kind is dict and all(type(key) is str for key in value))
    return {key: normalize(item) for key, item in value.items()}


def serialize(value):
    """Deterministic UTF-8 JSON bytes with exactly one final LF."""
    text = json.dumps(normalize(value), ensure_ascii=True, sort_keys=True, indent=2,
                      allow_nan=False)
    return (text + "\n").encode("utf-8")


def aggregate_bytes(payload):
    validate_payload(payload)
    return serialize(payload)
