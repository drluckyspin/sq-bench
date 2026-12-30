# Rerun with sq v0.60.1

Same files and scoring as [`results-v0.60.0/`](../results-v0.60.0/NOTES.md). Only the `sq` binary changed: it's
the published linux-amd64 release, with its checksum verified. DuckDB and Python were not rerun.

**Every answer is the same as with v0.60.0**, on all 101,956 copies.

| Dataset | Missed headers (FN) | Data read as header (FP) | Errors | Acc (strict) |
|---|---|---|---|---|
| Wiki | 809 (1.90%) | 288 (0.68%) | 0 | 98.71% |
| Data.gov | 186 (2.21%) | 72 (0.85%) | 176 | 97.45% |

- **Errors:** the same 176 CSV parse errors as before, on Data.gov. There are no timeouts.
- **Speed:** ignore the median times in `REPORT.md`. Other work was using the CPUs during the run.

[`experiments/`](../experiments/README.md) looks at how to get rid of the remaining mistakes.
