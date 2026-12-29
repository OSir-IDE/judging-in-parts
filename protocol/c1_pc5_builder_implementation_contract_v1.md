# PC5 builder implementation contract v1 — CANDIDATE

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
