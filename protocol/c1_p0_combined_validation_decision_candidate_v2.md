# C1 P0 combined validation decision v2 — CANDIDATE

**Status:** Proposed acceptance; review and commit pending.
No full PC1 completion, production P0 or test-campaign authorization.

## Preserved evidence

1. `audit/c1_p0_pc1_synthetic_validation_candidate_v1.json`
   SHA-256 `751f600bb3d731e9b9b0204135dccf71270071c06aacd70a5e2fe013f9a9eeb1`.
   Operator run following checkpoint `623f7c3`: 31 tests, 30 passed,
   zero failures/errors, one `test_windows_short_name_alias` skip.
   Its status and `suite_pass: false` remain unchanged.
2. `audit/c1_p0_existing_8dot3_validation_v1.json`
   SHA-256 `f042a459087d4a51a0a12c6e70798a9d8e5c1b0b50ce3c76a114488339f00b89`.
   Operator complementary run following checkpoint `c94ab01`:
   `ALIAS_CASE_VERIFIED`, exit 0 reported by operator.
   The reviewed method was fixed before execution.

Both reports are original operator outputs. This review checks their
identity and internal consistency; it does not independently rerun tests.
Neither report may be overwritten, relabelled or silently replaced.
The audit paths above are intended destinations for byte-identical copies;
no local repository copy or commit is claimed by preparing this candidate.

## Matching identities

P0 tool: `5d71ed8005c2e43900a0f6cc642af4cfad60a0af4e3ee4cfd647ebfbe7a1cf85`.
Harness: `9982fc80f8f0769a584ee2f7014b415a736bf266bf788b48c8b657141a91be1e`.
Fixture: `a131b88e847ad0a7d14a5e8e8d4d6e7ddd8674cc4e42a24e94ae31348859b232`.
Complementary script:
`4b936425ddee16fbe1fbde9d7ac2576e58e5323a50db6ed42880b2e0aeb6495d`.
Gitattributes in both reports:
`459da880b2b9f93f8777b7be3453d807609e6bdc5fd2ac8dc0e4affbe7d7107e`.

Both report the same Windows 11 build 26200 platform and exact Python
3.14.4 build string, with isolated Python. The complementary report binds
the original report by its exact SHA-256. No tool bytes changed between runs.

## Complementary coverage and limits

All six candidate slots were available. Real short/long pairs were found
for `program_files`, `program_files_x86` and `project_root`.
Each passed all five primary and five swapcase assertions. The other three
slots had no distinct short form. No supplied value was already shortened.
These are directory-slot observations, not independent statistical samples.

The original materialization success case passed on fabricated sources.
The complementary run verifies the unchanged tool's canonical, same_path
and within functions with real short-name aliases, including ancestor
aliases in child paths, containment checks and case variants.
The negative sibling assertion is a sanity check; positive assertions
provide the discriminating name-resolution evidence.

An end-to-end materialization using a short-name fixture was NOT tested.
The original skipped test remains skipped. The combined result is not
reported as a 31/31 passing suite or as a rerun of the original harness.
No volume settings changed; no locked content or gold was accessed.

## Proposed decision for review

Accept the 30 passed synthetic cases together with the prespecified
function-level complementary alias evidence as sufficient to close the
PC1 synthetic-validation gap for existing 8.3 aliases in the P0 tool's
pathname functions, on the recorded Windows/Python environment.
This conclusion does not validate real-source materialization or any
unexamined production path. Production P0 has not been executed.
Close only the stated function-level gap without changing the tool.
This is a recorded combination of two evidence sources, not a change to
the original result and not a claim of complete end-to-end short-name coverage.

After review PASS, preserve both reports byte-for-byte in audit/ and record
this acceptance in DECISIONS.md before the component validation freeze.
The reviewed code/report identities must be bound in that freeze; no
freeze is established by this candidate alone.

The project_root slot has an existing short-name alias. This demonstrates
an actual alias for the project path; it does not establish the volume's
current short-name creation policy. Source-parent directories and the
campaign parent may also have aliases, but were not examined by this
complementary check. The report excludes neither their aliases nor their
other containment risks.

The NO_ALIAS_AVAILABLE residual-risk branch was not triggered. Its proposed
additional five-role metadata-only procedure is therefore not adopted by
this decision. The basis is direct evidence for the unchanged normalization
and containment functions on real aliases (including aliases in child
paths), not a claim that production aliases cannot exist. Production P0
must still apply every frozen path, containment and source-identity gate;
uncertain containment remains STOP. No source/campaign path is pre-approved.

Under reviewed builder contract v2, both reports are PC5 `reference`
artifacts; the complementary script is `code`, its method `specification`.
They cannot replace the analysis verification report required for PC3.
The full analysis, baseline checks, runner, builder and remaining J17 gates
retain their own implementation/review/validation/freeze requirements.
