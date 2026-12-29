# Downstream P0 reader contract v1 — CANDIDATE

This additive PC1 contract cites frozen P0 specification v4 section 2a,
J17 P1/P2 and the frozen analysis implementation specification. It changes
none of their frozen bytes. Review and freeze before coding their readers.

The runner's P1 materialization-report reader follows
`protocol/c1_p0_materialization_report_schema_v1.json`: exact keys/types,
fixed values, identity expectations and output identity. It compares actual
file SHA-256, byte count and LF record count with the report; P2 continues
all frozen test-input schema/population checks. Never accept a partial or
failed P0 attempt from existence of a report alone.

Every consumer of the projected JSONL, including test runner and analysis,
defines records solely by byte LF (0x0A), requiring final LF. Decode each
record as strict UTF-8 and then parse JSON. Do not use `str.splitlines()`
or Unicode line separators to identify records. U+2028, U+2029 and U+0085
inside JSON strings remain data. This rule applies to projected JSONL,
not to original dataset ingestion, whose R30 newline behavior is unchanged.

PC5 direct consumers follow P0 v4 section 2a. Citing the shared interface
does not add a PC5 parsing step to analysis when it is not a direct consumer.
