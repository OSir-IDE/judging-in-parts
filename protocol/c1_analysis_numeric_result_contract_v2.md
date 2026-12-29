# C1 numerical result and fixture contract v2 CANDIDATE

Status: independent review required. No production analysis implementation,
formal PC3 execution or source inspection is authorized by this proposal.
This contract covers the pure numerical layer of architecture v7. Its
standalone fixtures are invented and are not a synthetic campaign tree.

## 1. Authorities, scope and frozen dependencies

[FROZEN] Analysis implementation v4, sections 5-10:
protocol/c1_analysis_implementation_spec_v4.txt
SHA-256 4f20b797d8452e31f10f6adfb7c174616ccb5013458d8a6a549e86db38ce5077.
[FROZEN] J17 v12 B9, I3/I5 and PC1-PC5 sequencing:
SHA-256 9117c5e8c448c551918057b422ca6293e20baa5e3b88f031bfa93d1b63682234.
[FROZEN] Architecture v7 and wire v6, operator freeze a67a7fa:
350f478c12158ec3ba876fb3b3e3d5fcf1d9b584c03522023e49b0354765fdca;
d8e0fe3d9442af5216c94c32013c0ee55dce7923b5716b1ef0adb1ca2f218ef6.
[FROZEN] Environment reference, operator freeze 7caee5d:
8feacb2e84e207bb5a6a19271ba0571038402be49fc83c66afbc069d460b1841.
Python full sys.version is 3.14.4 (tags/v3.14.4:23116f9, Apr  7 2026,
14:10:54) [MSC v.1944 64 bit (AMD64)]; NumPy 2.5.2; Windows/nt,
release 11, version 10.0.26200, machine AMD64, 64-bit pointers.
These values come from the reviewed operator reference, not author runtime.

[NEW] Intended repository paths:
protocol/c1_analysis_numeric_result_contract_v2.md;
protocol/c1_analysis_numeric_fixture_contract_v2.json.
Approved candidate headers/status remain historical on subsequent freeze.
The fixture hash is d27e45e583b9dca540ca32c0668ab7a9c58a2ef24b351ea5cd4482d921e47ca9.
No generated dataset or real label is read to author this contract.

## 2. Pure input and result boundaries

[FROZEN architecture 3-5] Numeric functions accept validated in-memory
objects and the validated bootstrap array. They never open files, import a
project I/O adapter, parse PC5, tokenize prompts, perform inference, repair
records or generate randomness. Verification/provenance/parser adapters
belong to the separate I/O contract and must complete before real metrics.

[NEW] Normalized metric input uses row_id, group_id, gold and four condition
objects in H-base,H-direct,H-matched,D-matched order. Each condition keeps
prediction_valid (bool), label (four-class string iff valid, else null),
schema_compliant and fence_stripped (bool), and the corresponding validated
parser diagnostic fields. Null parser flags count as not true, never as a
new valid label. Validity is not inferred from accuracy, compliance or gold.
D-rule carries exactly one state not_evaluable, invalid or valid and a
four-class label only for valid. Baseline status is evaluable with a
three-class label or not_evaluable_overlength with no prediction.
The I/O layer derives these without changing the full 17-field parse.

Production input contains exactly T=861 rows, four frozen eligible models,
114 canonical components and all records. Small hand fixtures deliberately
parameterize n; that synthetic freedom does not waive production cardinality.
Fixture null h_label/d_label means invalid prediction. Fixture manipulation
booleans are supplied explicitly; no text parsing is claimed for these rows.
Fixtures omit operational row IDs where unnecessary; assign consecutive
synthetic IDs from zero in listed order. Bootstrap rows are assigned IDs
by component position then within-component list order. Canonical group
order is thus first occurrence, not lexicographic sorted group ID.

[NEW] Deterministic result payload root keys are exactly:
result_version, class_orders, population, models, baseline, across_models.
result_version=1. population has test_rows and components only. class_orders
has four_labels, nli_labels, llm_conditions. models is an array sorted by
verified model ID, exactly the frozen four IDs (no extra or synthetic model
in production). Each model result has model_id, primary, transitions,
conditions, diagnostics, secondary, baseline_comparison, inference.
No record IDs, group IDs, row-level arrays, raw parse/text, paths, timestamps,
process IDs or exception strings enter this aggregate payload.

[NEW] Blocks are closed named objects, defined by the field lists below;
no dynamic extensions. Arrays of condition results use the explicit four
condition order. Class arrays retain all labels/zero cells; use class names
as context, not matrix size to guess order. Secondary arrays use section 6
contrast order. An implementation may not omit undefined or zero blocks.

## 3. Estimate, indicator and matrix structures [NEW]

An Estimate has exactly value, exact, reason, evidence.
Defined: value is one finite binary64 decimal; exact is
{numerator: signed integer, denominator: positive integer}, reduced by gcd;
reason=null. Undefined: value=null, exact=null and a fixed reason string.
evidence is an ordered array of {numerator,denominator} unreduced integer
counts, including zero denominators. Simple rates/contrasts have one item;
macro values have one item per class. A difference numerator is signed.
Class supports and H/D correct counts are also reported alongside the
macro estimate; evidence must not lose those population counts.
For a point macro, combine Fraction quantities exactly and divide by class
count before converting once to binary64. Never subtract rounded recalls.
For zero exact value, output value=0.0, not -0.0.

An Indicator has exactly value,reason. value is bool or null for evidence
indicators; positive,negative or null for directions. Undefined inferential
status is null, not false. Defined intervals crossing/touching zero give
false; their direction has reason interval_not_one_sided.
An Interval has exactly bounds,reason; bounds is two finite binary64 values
in lower/upper order or null. Never encode expected undefined as NaN/Infinity.

Fixed reason vocabulary:
zero_test_population (synthetic empty T only), zero_paired_valid,
zero_per_protocol, zero_class_support, zero_population (descriptive block,
whose population and n identify the denominator), zero_predicted_class,
zero_f1_denominator, zero_valid_predictions, zero_secondary_pair, zero_q,
zero_d_rule_valid, zero_assessment_count_available,
finite_fraction_below_0.95, undefined_delta_valid, undefined_model_delta,
interval_not_one_sided.
Unexpected invalid/nonfinite numeric state is STOP numeric_nonfinite;
inconsistent input counts/types are STOP numeric_input_contract;
transition identity disagreement is STOP transition_identity.
These codes are numerical-layer choices, not substitutes for I/O STOP codes.

Matrices are count arrays; axis orders are explicit in class_orders or
the enclosing metric/table block, as listed below. No inferred matrix order.
Transition H->D order: ambiguous,neutral,contradiction,entailment both axes.
LLM confusion valid 4x4 and all 4x5: same gold/label order, invalid last.
Baseline 3x3: entailment,neutral,contradiction both axes.
Baseline 4x3: rows ambiguous,neutral,contradiction,entailment;
columns entailment,neutral,contradiction.
LLM on P_B 3x5: gold entailment,neutral,contradiction; predictions
entailment,neutral,contradiction,ambiguous,invalid. Valid-only uses the same
five columns, invalid zero, to avoid changing the representation by support.

## 4. Primary and transition blocks

[FROZEN analysis 5] primary retains n, h_valid, d_valid, h_valid_rate,
d_valid_rate, paired_valid, per_protocol, paired_coverage,
per_protocol_coverage, delta_valid, delta_all, delta_pp, class_supports,
h_class_correct,d_class_correct,delta_macro_recall,
delta_all_same_prominence,robust_to_invalid_handling.
Three deltas are signed D-correct minus H-correct divided by the specified
population. Delta_all treats invalid as incorrect. PP requires paired
validity AND both manipulation flags true. Macro class supports are on the
paired-valid population, never all T or a shared secondary filter.

[FROZEN analysis 5.3] same-prominence applies at coverage <0.95.
[INTERP integer comparison] Use paired_valid*20 < n*19; at exactly 95%
it is false. For the empty toy population it is null, as no coverage exists;
production T is never empty. Robustness is true only for matching strict
signs, false if either defined estimate is zero or signs differ, null if
Delta_valid is undefined with reason undefined_delta_valid.

transitions retains matrix, groups, over_neutralization, identity.
groups contains into_neutral,out_of_neutral,non_neutral_switch, each with
corrective,harmful,accuracy_neutral,net_count,rates. Rates contain those
four quantities over paired_valid, including signed net. Identity contains
signed_correct_count_difference,group_net_sum,verified. Stay-in-place
predictions appear in the 4x4 matrix but none of the switch groups.
Verify group net sum equals the raw signed correctness difference on integers
before exporting verified=true. over_neutralization numerator equals
harmful_into_neutral+accuracy_neutral_into_neutral. Empty pair yields zero
counts and undefined rates, not a failed arithmetic identity.

Fixture primary expected fields flatten the two blocks for readability:
transition_matrix,transition_groups,over_neutralization,transition_identity
map exactly to transitions. All other fields map to primary.

## 5. Conditions, diagnostics and baseline blocks

[FROZEN analysis 8.3] Per-condition fields:
condition,n,valid_count,valid_coverage,schema_compliant_count,
schema_compliant_rate,fence_stripped_count,fence_stripped_rate,
accuracy_valid,accuracy_all,label_counts,label_shares_all,label_shares_valid,
confusion_valid,confusion_all. Compliance/fence rates use n regardless of
validity. Matrix sums equal valid_count or n respectively. Label counts
include invalid last. Condition fixtures enumerate the prediction metrics;
compliance/fence fixtures explicitly retain n and condition, including
invalid predictions and an all-invalid condition. Rates always divide by n.

[FROZEN analysis 8.4] H diagnostics fields: manipulation,count_available,
missing_count,histogram,within_two,count_coverage. Histogram is sorted by
integer sentence_count. It is sparse: list only observed counts, including zero iff observed;
no unobserved bins (such as 1 between observed 0 and 2). Unavailable counts
are separate.
within_two uses count-available rows. Do not treat count=0 as nonempty
assessment or force manipulation to true.
D diagnostics fields: manipulation,evaluable,state_counts,state_shares,
valid_rule_label_counts,valid_rule_label_shares,valid_rule_coverage,
inactive_field_compliance. State order is not_evaluable,invalid,valid.
Branch diagnostics retain reference_status,inactive_field,observed,
compliant,noncompliant,unavailable_over_all,compliance_rate. Only boolean
compliance results enter observed; unavailable=n-observed for each branch.
Sort branch/field pairs lexicographically. No compliance rule repairs or
changes an otherwise valid D-rule or requires a valid final prediction.

[FROZEN J17 B9] baseline fields: n,evaluable,not_evaluable_overlength,pb,
baseline_pb,four_by_three,ambiguous_recall. P_B = baseline-evaluable rows
with nonambiguous gold. baseline_comparison per condition contains llm_pb,
llm_pb_valid_only,llm_valid_coverage_on_pb,llm_ambiguous_rate_on_pb.
Every metric block has n,gold_order,prediction_order,matrix,accuracy,classes,
macro_recall,macro_f1. Each class has label,support,tp,fp,fn,precision,
recall,f1. F1 = 2TP/(2TP+FP+FN) directly. Zero predictions with positive gold
support gives precision null, recall 0,F1 0. Both macros are undefined if
any gold class support is zero, even if a per-class F1 happens to be defined.
Invalid/ambiguous LLM predictions are FN for gold, never FP of an NLI class.
Valid-only P_B recomputes supports and all metrics. Do not reuse full-P_B
counts or promote validity-only accuracy as the common-population result.
No baseline/secondary/mechanism intervals or Bonferroni membership.

## 6. Secondary and cross-model blocks

[FROZEN analysis 8.5-8.6] secondary retains d_rule_state_counts,q,q_coverage,
agreement,disagreement,d_rule_accuracy,d_rule_confusion,contrasts.
Q includes valid final D AND valid D-rule. D-rule accuracy uses all valid
rules even when final D is invalid. Confusion order is four-class order.
Each contrast has first,second,paired_n,coverage,first_accuracy,
second_accuracy,signed_correct_difference,delta,delta_all,
first_valid_coverage,second_valid_coverage. delta is SECOND minus FIRST:
1 H-direct minus H-base;
2 H-matched minus H-direct;
3 D-matched final minus D-rule, paired exactly on Q.
All-T supplements treat unavailable D-rule and invalid labels as incorrect.
No shared valid-only filter is used for all three contrasts.
The Guideline 5/6 surname caveat remains as analysis v4; no new subset
selection and no causal claim about unobserved internal computation.

across_models has directionally_consistent only (Indicator). True iff all
four Delta_valid estimates have the same strict sign; false iff all defined
but zero/mixed sign; null undefined_model_delta if any undefined. No pooling.

## 7. Bootstrap and inference blocks

[FROZEN analysis 7/J10] component order is ascending-row first occurrence;
114 selections per frozen index row, int64 multiplicities/statistics, no
uint16 accumulation. Three ratios plus four class-wise recall differences
are recomputed from weighted integer sums. For macro replicate floats,
class order is fixed; compute each signed class-correct difference/support
in float64 and sum in that order then divide by 4. Both independent naive
oracle and optimized path must use that final float operation order. A
point macro instead uses exact rational combination as section 3 requires.

inference has b=50000,m=4,estimands. estimands has exactly delta_valid,
delta_all,delta_pp,delta_macro_recall. Each has finite_count,
finite_fraction (Estimate), unadjusted (Interval); delta_valid also has
bonferroni,nominal_evidence,familywise_confirmed,nominal_direction,
adjusted_direction. The other three have no adjusted interval/indicators.

Availability iff finite_count*20 >= 50000*19. Below threshold bounds and
required indicators/directions are null with finite_fraction_below_0.95.
Finite values only enter numpy.quantile(method='linear') with float64
q=[.025,.975]; primary adjusted q=[.00625,.99375]. Fractions reported exactly.
Lower>0 => positive,upper<0 => negative; either bound zero => no evidence.
Do not use rounding before interval sign/threshold comparison.
There are no stored row/replicate-value arrays in the repository payload;
those synthetic or real intermediates remain in external analysis/.

## 8. Fixture inventory and independence

The accompanying JSON enumerates inputs and literal expected outputs:
- seven primary cases (including synthetic empty population and all switch
  groups), two condition-table cases, three condition-flag cases, three H/
  inactive diagnostic cases and three complete D diagnostic projections;
- three baseline cases, including no predictions for a supported class,
  absent support and empty P_B; two secondary cases including empty Q;
- 114 explicitly listed components, ten prescribed frozen matrix rows and
  four synthetic compositions, with all integer counts/exact deltas;
- a complementary component fixture replacing only 0 and 113 explicitly,
  retaining four-class supports at either extreme, with 14 expected results;
- ten finite-mask interval recipes, one nontrivial interpolation recipe,
  coverage thresholds, cross-model signs, robustness and nonfinite cases.
All listed expected values are review data, not computed by the module
under test. The harness must not regenerate them with production helpers.
Exact expected pairs and counts are asserted literally. Float point values
are one conversion of the exact fraction; replicate float comparisons
instead follow section 7 and compare naive/optimized paths exactly.

Authoring used direct row enumeration and Python Fraction arithmetic on
invented rows; frozen-matrix metadata was read only after its hash check.
This is construction of expected fixture answers, not execution of an
analysis candidate, parser, 1000-dataset harness or formal PC3. Author NumPy
is not claimed equal to the operator pin and was used only to load integer
indices. V1's interpolation literal was an AUTHOR ERROR found in independent review
before candidate/PC3 execution: float(1249.975) was confused with the actual
binary64 product float(49999)*float(.025). V2 corrects the rank to
1249.9750000000001 and its fraction to 0.9750000000001364. The interpolation
answer is authored with the actual product, not by calling the candidate
or numpy.quantile. No failing run was relabelled or expected value chosen
from test predictions. PC3 must compare
it with direct numpy.quantile in the pinned environment; disagreement is a
failure, not permission to update the expected answer after observing data.

Fixture arrays and masks are constructed exactly by the given recipes.
The finite-fraction fixtures test the interval stage alone; they do not
claim to realize those masks using the frozen campaign index matrix.
Indices in synthetic rows never replace/augment P8's frozen matrix.
Complementary expected macro fractions are exact oracle targets; because
optimized and naive replicate floats may differ from a once-converted
rational by final rounding, compare their own same-order float64 values
exactly and use exact pairs for the integer/rational correctness checks.
Do not silently apply a broad tolerance to the equivalence test.

## 9. Thousand-seed transition suite and remaining contracts

[FROZEN analysis 10.2; architecture 6] Seed range/count/draw order are
specified in generator_contract. It is bound to the actual full Python pin.
Exactly seven draws per row, including invalid rows; replace labels by null
only after all draws. Seed 0 is empty; s=1..999 uses n=1+(s mod 861).
A separately implemented per-row oracle classifies switches/correctness
without calling the numerical module's population or transition helpers.
For every one of 1000 cases the expected identity mismatch count is zero;
empty-pair counts are zero and Delta_valid undefined. No seed discarded.
This submission specifies the generator but does not execute it or claim
literal seed-output hashes generated in the operator Python runtime.

[DEFERRED, not waived] Full I/O integration/gold/parser/integrity negative
fixtures and exact STOP codes depend on runner/P6 implementation contracts.
The selected-record/publication integrity checks, gate schemas, O1 total
order, readonly inspector, tokenizer/template replay and complete synthetic
campaign tree must be reviewed before I/O or harness implementation freeze.
This numeric contract cannot serve as PASS of those separate layers or PC3.

[NEW] External aggregate filename: analysis/c1_aggregate_results_v1.json.
Operator-reviewed aggregate repository export:
audit/c1_test_aggregate_results_v1.json (identical approved payload bytes).
Operational metadata is external analysis/c1_analysis_operational_metadata_v1.json
and is not part of deterministic aggregate comparison. Full PC3 report is
first external, then approved unchanged copy
 audit/c1_analysis_pc3_synthetic_validation_v1.json.
Report schema/complete case list belong to the complete harness contract;
no report is manufactured now. Every failed/error/skipped required case
prevents full PC3 PASS. P0/environment reports cannot replace that report.

## 10. Serialization and gates before implementation

Output UTF-8 without BOM, ensure_ascii=true, sort_keys=true, indent=2,
allow_nan=false, exactly one final LF. Arrays fixed as specified above.
Reject nonfinite values recursively before serialization; null only where
the relevant population rule makes it expected. Normalize zero floats to
0.0; retain all zero matrix cells. No elapsed times/paths in aggregate.
Two authorized synthetic full runs must yield identical complete bytes.
Real P8 remains single campaign analysis under the frozen process.

Review this numerical contract and all fixture literal answers before code.
Freeze their approved identities together with the pure-module/test code
under PC1 before formal PC3. Fixture expected values cannot be changed to
make a failing implementation pass without a separately reviewed correction.
No new implementation, test execution or campaign authorization is inferred
from this document's CANDIDATE status or a static mathematical review.

## 11. Reason assignment and precedence (B3) [NEW]

Unexpected input/type/integer inconsistency or nonfinite values always STOP;
never classify them as expected undefined. Then apply this table to each
named metric independently. There is no global empty-population shortcut.

| Metric/field | Zero/undefined cause | Exact reason |
| --- | --- | --- |
| primary.delta_valid; transition group rates; over_neutralization | paired_valid=0 | zero_paired_valid |
| primary.delta_pp | per_protocol=0 | zero_per_protocol |
| primary.delta_all; H/D validity, pair/PP coverage | n=0 | zero_test_population |
| primary.delta_macro_recall | any paired gold-class support=0, including empty pair | zero_class_support |
| condition validity/compliance/fence rates, accuracy_all, label_shares_all | n=0 | zero_test_population |
| condition accuracy_valid, label_shares_valid | valid_count=0, even when n=0 | zero_valid_predictions |
| H manipulation/count_coverage; D manipulation/evaluable/state_shares/valid_rule_coverage | n=0 | zero_test_population |
| H within_two | count_available=0, including empty T | zero_assessment_count_available |
| inactive-field compliance_rate | branch observed=0 | zero_population |
| D valid_rule_label_shares; secondary.d_rule_accuracy | valid D-rule count=0 | zero_d_rule_valid |
| secondary q_coverage and contrast coverage/valid coverage/delta_all | n=0 | zero_test_population |
| secondary agreement/disagreement | Q=0 | zero_q |
| secondary contrast paired accuracies and delta | own paired_n=0 | zero_secondary_pair |
| baseline/LLM B9 accuracy | evaluated population n=0 | zero_population |
| B9 precision(c) | TP+FP=0 | zero_predicted_class |
| B9 recall(c); baseline ambiguous_recall | gold support=0 | zero_class_support |
| B9 F1(c) | 2TP+FP+FN=0 | zero_f1_denominator |
| B9 macro_recall/macro_F1 | any gold support=0, before averaging components | zero_class_support |
| LLM valid/ambiguous rates on P_B | P_B=0 | zero_population |
| robustness indicator | Delta_valid undefined | undefined_delta_valid |
| cross-model direction consistency | any model Delta_valid undefined | undefined_model_delta |
| interval and its evidence/direction | finite_count*20 < 50000*19, including zero finite replicates | finite_fraction_below_0.95 |
| direction only, when interval available | interval crosses or touches zero | interval_not_one_sided |

Finite_fraction itself is always defined as finite_count/50000. An interval
with sufficient finite values but touching zero has indicator false/reason
null; its direction is null/interval_not_one_sided. A point estimate can be
undefined while its interval has a separately evaluated replicate mask;
never copy the point's reason onto the interval. Empty macro supports beat
empty-pair reason for macro only. Null reason for every defined estimate.

## 12. Diagnostic fixture input and full result schema (N1/N5)

H diagnostic row keys are exactly count,within_two,manipulation, where count
is nonnegative int or null; within_two is bool when count available and null
otherwise; manipulation is bool. They map to the validated parser fields
assessment_sentence_count,assessment_within_two_sentences,
h_manipulation_applied, without reinterpretation of count zero.

Inactive-field fixture row keys are exactly inactive_field_compliance and
d_rule_label. The former is null or an object with reference_status,
inactive_field,compliant (bool). d_rule_label is a valid label or null for
this arithmetic fixture, not a substitute for complete D-rule parsing.
The fixture unavailable row uses the same wrapper with null; no mixed key
shapes. Production obtains these from the frozen full parse. In the result
always retain the two branch/field pairs, even when observed=0, with the
reason table above; pairs sorted lexicographically and mismatched branch/
field combinations cause numeric_input_contract.

D diagnostic fixture row keys are d_rule_evaluable (bool),
d_manipulation_applied (bool),d_rule_valid (bool iff evaluable, else null),
d_rule_label (four-class label iff rule valid, else null). All three states,
zero valid rule, empty rows, shares/counts/manipulation/evaluable are now
literal cases. These D-only cases are projections; inactive diagnostics are
covered separately and joined in the assembled payload fixture.

The closed JSON Schema is
protocol/c1_analysis_numeric_result_schema_v1.json,
SHA-256 51147b96fc081c51ca7a07bb2160b454b70e9794b9b2e6d0682760cd42bcf485.
It requires every result key, excludes additional keys at every object,
and defines all numeric counts, Estimate/Indicator/Interval structures,
model blocks and dimensions. Model diagnostics keys are exactly h_matched,
d_matched. Matrix axes follow section 3. Metric blocks keep gold_order,
prediction_order,matrix as sibling keys; there is no second wrapper format.

Schema structural acceptance is not sufficient: numerical validation also
checks exact-rational/evidence equality, reason-table semantics, indicator/
interval consistency, finite values, order/uniqueness of model/condition/
class/branch arrays and all count sums. Production I/O still requires four
verified eligible model IDs, T=861 and 114 components. The schema permits
small synthetic n/component counts solely for isolated numeric fixtures;
it does not authorize those counts in production.

The independently authored assembled golden payload is
protocol/c1_analysis_numeric_golden_payload_v1.json,
SHA-256 edb584c8f744f858d3be94beb2a6554fd961c0a346199a0f464273423edf481a.
It has four explicitly synthetic model IDs, four invented rows, a toy single
component and zero-delta interval stubs for assembly only. It cannot pass
production integrity or replace the frozen matrix. All conditions are
valid/perfect, all D-rules valid, Q=4; baseline covers all four rows but P_B
has three. H counts are 2 each. Inactive branches split first two indeterminate,
last two determinate, all compliant. Complete inputs/recipes and the
expected payload hash are in assembled_payload_case of the fixture.
Require assembled bytes to equal the golden file exactly; expected data may
not be computed using the module under test. The fixture generator and
schema are new artifacts requiring review before freeze, not new endpoints.

## 13. Frozen-matrix row identity and generator oracle (N3/N4)

The ZIP includes the unchanged, hash-verified frozen .npy as resampling
metadata only. It contains no texts, predictions or gold. For each of the
ten zero-based replicate IDs, the fixture lists matrix_row_sha256 and
matrix_row_bytes=228: serialize exactly 114 uint16 in explicit LITTLE-ENDIAN
order, C order, no .npy header or row separator. This is not host-native
endianness. Hash comparison follows full-matrix identity/shape/dtype/range
checks; then compare loaded row indices to the literal list as well.
A mismatch causes STOP bootstrap_fixture_matrix_row, never replacement
with a different row or deriving the expectation from the loaded array.

The generated transition-suite oracle is attributed to a separately reviewed
reference implementation in the PC1 harness, written by its author and hash
recorded in the PC3 report. generator_contract now includes the direct
per-row algorithm and class index map; its code remains to be written and
reviewed before harness freeze. It must not call production transition or
population helpers. Nonempty pair requires the exact signed difference /
paired count to equal Delta_valid, as well as integer identity; empty pair
requires zero counts and zero_paired_valid. No 1000-seed execution or seed
output-hash claim is introduced by this revision.

## 14. Revision history

V2 corrects author error B1 before execution; fills B2 fixture omissions;
adds B3 reason precedence; closes N1 diagnostic shapes, N2 sparse histogram,
N3 map/oracle attribution and ratio rule, N4 matrix row digests, N5 closed
result schema/golden payload, N6 distinction between frozen prominence and
its integer implementation. Existing primary, baseline, secondary and
bootstrap answers remain unchanged except added condition diagnostic fields.
