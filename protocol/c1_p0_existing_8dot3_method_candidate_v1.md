# Existing 8.3 alias complementary method v1 — CANDIDATE

Review and commit script/method before operator execution. This method
supplements, never replaces, the original operator run at checkpoint
623f7c3. It authorizes no production P0, locked reading or model inference.

## Fixed identities and environment

Original report SHA-256:
751f600bb3d731e9b9b0204135dccf71270071c06aacd70a5e2fe013f9a9eeb1.
Tool SHA-256:
5d71ed8005c2e43900a0f6cc642af4cfad60a0af4e3ee4cfd647ebfbe7a1cf85.
Gitattributes SHA-256:
459da880b2b9f93f8777b7be3453d807609e6bdc5fd2ac8dc0e4affbe7d7107e.

Launch with `python -I` on Windows. Required arguments: --project-root,
--baseline-report (original JSON), --report (new output JSON). No defaults,
locked path arguments or source inventory. The root has DECISIONS.md and
protocol/. Exact Windows platform string and sys.version must match the
verified original report. The report and tool snapshots are hashed before
JSON parsing or tool loading. Gitattributes is checked against its original
reported hash. The new report parent must already exist outside the project.
Exclusive creation forbids replacement of any report.

The tool snapshot is compiled into a separate module with __name__ distinct
from __main__. Its CLI is never invoked. Its standard-library imports and
function definitions initialize normally in isolated Python; bytecode caches
are disabled. The three loaded functions are canonical, same_path, within.
The script uses exactly the verified snapshot, not a later disk import.

## Fixed candidates and metadata-only operations

Candidates, in order: ProgramFiles, ProgramFiles(x86), USERPROFILE, TEMP,
LOCALAPPDATA, supplied project root. Environment variables supply actual
locations. No recursion or directory-content enumeration takes place.
Only script/tool bytes, original safe report and .gitattributes contents
are read. DECISIONS.md/protocol presence and directory identities use
metadata only. System folders are not modified.

Missing environment variables and absent directories are recorded by fixed
slot name as unavailable. For every available supplied directory, obtain
its true long form L with GetLongPathNameW, then obtain S by calling
GetShortPathNameW on L. L is the API-resolved long form, never the raw
value of an environment variable. Each API is called twice: first for
required buffer size, then for the returned path. Zero, oversized or
inconsistent results from either API are technical STOP, not evidence
that no alias exists. Limit is 32768 wide characters per API.

Each slot reports environment_value_was_short_form: compare the supplied
absolute path with L after normcase(normpath). The value is boolean for
available slots; null if the environment/directory is unavailable. It
reports an already shortened input form, ignoring case/separator-only
differences. The project-root slot uses the supplied verified root.

A pair is eligible only if normcase(normpath(S)) differs from
normcase(normpath(L)); a difference of letter case or separators alone
cannot establish a real short-form pair. An alias in an ancestor counts.
Slot pairs are not independent samples and duplicate locations may occur.

For every eligible pair, require all five assertions:
1. same_path(S, L) is true;
2. canonical(S) equals canonical(L);
3. within(S/new_output, L) is true;
4. within(L/new_output, S) is true;
5. within(S/x, L/altro) is false.

Assertion 5 is a negative sanity check, not proof of short-name expansion.
Assertions 1-4 provide the positive discriminating evidence. Assertion 5
remains mandatory but does not independently establish alias resolution.

Repeat all five replacing S by its swapcase form. No suffix is created.
Evaluate every available slot, without stopping after a first passing pair.
The report contains slot names, states, booleans and aggregate counts only;
never actual long/short directories or raw API error/exception messages.

## Prespecified results

- ALIAS_CASE_VERIFIED, exit 0: at least one eligible pair and every assertion
  on every pair, including swapcase, is true.
- FAILED, exit 1: at least one assertion is false. Blocker on the tool or
  method assumptions; investigate without changing the method to obtain PASS.
- NO_ALIAS_AVAILABLE, exit 4: no eligible pair among available slots. This
  establishes no machine-wide absence of short names. No automatic waiver.
- Controlled prerequisite/API STOP, exit 2; unexpected exception exit 3;
  Ctrl-C exit 130. No completed result report on these paths. Preserve any
  write remnants; no automatic cleanup, repair or retry.

The report is constructed in memory, written once in binary xb mode,
flushed/fsynced and read back byte-for-byte. No report/volume configuration
is changed. This is function-level evidence only, not an end-to-end run.

## Combination and unresolved fallback

The original report remains unchanged with 30 PASS / 1 skip. A successful
complementary result can close function-level 8.3 coverage only after review
and a recorded combined decision. It does not alter the original suite_pass.
No outcome itself authorizes P0 or completes all PC1 components.

If NO_ALIAS_AVAILABLE occurs, a separate new residual-risk decision and
metadata-only pre-execution procedure must be reviewed before acceptance.
That proposed procedure has FIVE logical path roles: project root, each of
three source parents, and campaign parent. They may share directories.
Do not call them four paths or infer safety from the six general candidates.
Any future API error must remain STOP; missing evidence is not false/no-alias.
Neither the fallback nor production reading is implemented by this script.

PC5 classifications and gitattributes inclusion are in builder contract v2.

## API reference

Microsoft GetShortPathNameW:
https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-getshortpathnamew
The documented zero-on-failure and dynamic-buffer semantics distinguish
API failure from a successful unchanged long-name return.

GetLongPathNameW reference:
https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-getlongpathnamew
