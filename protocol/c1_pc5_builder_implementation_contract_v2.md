# PC5 builder implementation contract v2 — CANDIDATE

This contract cites section 2a of the frozen
`protocol/c1_p0_materialization_spec_v4.txt` (SHA-256
`ba55f1c5413a10c1dbb6acb75c779c6acc4cf019dca3581bf3e1e47913b31e38`).
It instantiates the shared interface without modifying J17 or the frozen
analysis specification. It does not add PC5 parsing to analysis.

The proposed builder is `c1_build_pre_campaign_manifest_v1.py`.
No builder code or PC5 campaign manifest is supplied in this package.

## Input and checks

An explicitly reviewed inventory supplies exact repository-relative paths
and kinds. No directory scan chooses artifacts. Include every PC1 code file,
imported project dependency and synthetic-test file; P0, J17 and analysis
specifications; all applicable PC2 reports and NLI encoding references;
PC3 analysis verification and PC4 dry-run reports. Include the mandatory
structural report as reference. Required roles and fixed paths are exactly
those in section 2a. Missing reports cannot be represented by placeholders.

For every artifact, verify tracking at HEAD and equality of its working-file
SHA-256, HEAD-blob SHA-256 and reviewed identity. Reject aliases, escapes,
duplicates, malformed paths and self-reference. Git reads use
`--no-optional-locks`, captured output and no shell. Verify tracked cleanliness.
Report success, code identities and applicability are checked against their
reviewed report contracts; do not invent report-field names during coding.
Those contracts must be available before implementing these checks.

## Output

Produce UTF-8 JSON with exactly `manifest_type`, `schema_version`, `artifacts`.
Use `c1_pre_campaign_manifest`, integer 1, and entries with exactly
`path`, `sha256`, `kind`. Formatting follows P0 section 5.
Exclusive creation preserves any existing candidate. Exclude the manifest's
own hash and commit ID. No locked path, test input, gold, external data or
per-row result enters this inventory. Never open those sources.

Build the final PC5 only after PC2–PC4 succeed. Operator review and commit
establish its identity; the builder does not stage, commit or launch P0.
A later code change requires renewed applicable review/checks and PC5 under
J17 A2. This candidate contract requires review before builder implementation.

## Candidate revision 2: deterministic inventory and placement

Write the candidate under `protocol/c1_pre_campaign_manifest_v1.json`.
The final path is explicit in the reviewed builder contract, never inferred.
Sort `artifacts` lexicographically by its canonical `path` before encoding.
The synthetic Python harness enters as `code`; its JSON fixture contract and
the P0 report schema enter as `specification`. Include this builder contract
and the downstream reader contract as `specification` when frozen for PC1.
Temporary fabricated test reports and placeholders never enter real PC5.

## P0 complementary verification evidence (candidate v2)

The operator's original P0 synthetic report is a `reference` artifact:
`audit/c1_p0_pc1_synthetic_validation_candidate_v1.json`, SHA-256
`751f600bb3d731e9b9b0204135dccf71270071c06aacd70a5e2fe013f9a9eeb1`.
Its bytes and incomplete creation-time status are preserved. It is not an
`analysis_verification_report` and cannot satisfy the PC3 report role.

The complementary script is `code` at
`c1_p0_existing_8dot3_check_candidate_v1.py`. Its prespecified method is
`specification` at `protocol/c1_p0_existing_8dot3_method_candidate_v1.md`.
Its eventual report is `reference` at
`audit/c1_p0_existing_8dot3_validation_v1.json`, with its actual reviewed
hash fixed after execution. This future report does not yet exist.
Include `.gitattributes` as a mandatory `reference`; its reviewed identity
for this environment is SHA-256
`459da880b2b9f93f8777b7be3453d807609e6bdc5fd2ac8dc0e4affbe7d7107e`.
The superseding builder contract is `specification` at
`protocol/c1_pc5_builder_implementation_contract_v2.md`.

Do not treat every reference report as a standalone successful check:
combine the original 30 PASS / 1 skip evidence with the complementary
report under the prespecified method. `ALIAS_CASE_VERIFIED` covers only
the verified pathname functions; it does not turn the original skipped
test into a passed test or assert end-to-end short-name materialization.
A functional-coverage closure still requires explicit recorded review.
`FAILED` blocks closure. `NO_ALIAS_AVAILABLE` does not waive the gap:
it requires a separate reviewed residual-risk decision before acceptance.

All original PC2, PC3 and PC4 roles remain required. Report/schema changes
are not inferred here; fixed paths and actual identities are reviewed
before the PC5 builder is implemented. No frozen P0/J17 bytes change.

This v2 supersedes the builder v1 as the active implementation contract.
PC5 inventories only `protocol/c1_pc5_builder_implementation_contract_v2.md`
as the active builder specification, not v1. V1 remains unchanged in Git
history (and may remain on disk) but is not an active PC5 artifact.
