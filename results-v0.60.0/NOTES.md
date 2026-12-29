# Rerun with sq v0.60.0

Same files, scoring and machine as [`results/`](../results/NOTES.md); only the sq binary changed. It
is the published linux-amd64 release, with its checksum verified. DuckDB and Python were not rerun.
Their rows are copied from the first run.

| Dataset | sq | Missed headers (FN) | Data read as header (FP) | Errors | Acc (strict) |
|---|---|---|---|---|---|
| Wiki | v0.59.0 | 16,573 (39.02%) | 81 (0.19%) | 17 | 80.37% |
| Wiki | v0.60.0 | 809 (1.90%) | 288 (0.68%) | 0 | 98.71% |
| Data.gov | v0.59.0 | 1,188 (14.16%) | 31 (0.37%) | 204 | 91.64% |
| Data.gov | v0.60.0 | 186 (2.21%) | 72 (0.85%) | 176 | 97.45% |

- **Against the [master build](../results-master-fd6fa77e/NOTES.md):** every answer is the same,
  except that the 21 Data.gov copies that hung now load (15 right, 6 read as having a header). The
  analysis of remaining mistakes there still applies.
- **Errors:** all 176 are CSV parse errors, on Data.gov. There are no timeouts.
- **Speed:** ignore the median times in `REPORT.md` when comparing versions, as the machine was
  busier during this run. On 150 random Wiki copies, run alternately on an idle machine, the medians
  were 94.0 ms for v0.59.0 and 98.5 ms for v0.60.0.

`run.log` is in the old format, from before the logging was improved.
