# C1 R1 type correction v1

Status: DRAFT for operator approval. Repository path:
`protocol/c1_test_runner_r1_type_correction_v1.md`. It authorizes no execution.

## 1. Problem

R1 contract v2 section 4 requires every value of the post-load configuration to
have an exact built-in type. It also forbids repairing a value that has another
type, and says that such a failure must be reported. The historical evidence is
JSON, which does not preserve in-memory types.

With the frozen library versions, frozen runner v4 (R23) returns two values that
can never satisfy this rule:

| Location in the object returned by `R23.load_model` | Type in memory | Text in the evidence |
| --- | --- | --- |
| `/model_runtime/pytorch` | `torch.torch_version.TorchVersion` | `2.14.0+cu130` |
| `/bitsandbytes_config/quant_method` | `transformers.utils.quantization_config.QuantizationMethod` | `bitsandbytes` |

Both types are subclasses of `str`. P4 would therefore stop with
`model_configuration` for every model, even when the configuration is correct.
The first value also appears as `/pytorch` in the runtime dictionary of P1, where
it would cause `p1_runtime_identity`.

The first case was found while preparing the baseline checks and confirmed by
independent review. The second was found on 2026-12-26 by building the frozen
quantization configuration on its own, without loading a model.

## 2. Correction

Before the exact-type check, and nowhere else, the test runner applies these two
conversions to a copy of the observed object:

1. `/model_runtime/pytorch`, and `/pytorch` in P1: if the type is exactly
   `TorchVersion`, use `str(value)`.
2. `/bitsandbytes_config/quant_method`: if the type is exactly
   `QuantizationMethod`, use `value.value`.

A value that already is an exact `str` is unchanged. Every other type at these
locations, and every non-built-in type anywhere else, is still a STOP. After the
conversion the key set, types, values and canonical hash must equal the evidence.

## 3. What does not change

R23, R1 contract v2, table v2, their sources, expected values and hashes keep
their bytes. No model, precision, quantization or generation setting changes. The
text compared is the same; only its Python type is made explicit. The baseline
keeps the conversion defined in its own frozen specification.

This document supersedes only the prohibition of conversion in R1 contract v2
section 4, for the locations above. PC5 lists it as a `specification`.

## 4. Verification

- Synthetic tests: both conversions; rejection of another `str` subclass at the
  same locations, of either type at another location, and of a changed text.
- Load-only check before the runner is frozen: section 9 of
  `protocol/c1_test_runner_completion_spec_v1.md`. It must show that no third
  value has the same problem. If one is found, work stops for a new decision.
