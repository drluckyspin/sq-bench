# Rerun with sq master (fd6fa77e)

Same files, scoring and machine as [`results/`](../results/NOTES.md); only the sq binary changed.
It is `v0.59.0-147-gfd6fa77e`, built from source with the Linux release flags. That commit adds
[#2498](https://github.com/neilotoole/sq/pull/2498), which detects a header when every column is
text. It does not have the hang fix, [#2502](https://github.com/neilotoole/sq/pull/2502).

DuckDB and Python were not rerun. Their rows are copied from the first run.

## Result

| Dataset | sq | Missed headers (FN) | Data read as header (FP) | Errors | Acc (strict) |
|---|---|---|---|---|---|
| Wiki | v0.59.0 | 16,573 (39.02%) | 81 (0.19%) | 17 | 80.37% |
| Wiki | master | 809 (1.90%) | 288 (0.68%) | 0 | 98.71% |
| Data.gov | v0.59.0 | 1,188 (14.16%) | 31 (0.37%) | 204 | 91.64% |
| Data.gov | master | 186 (2.22%) | 66 (0.78%) | 197 | 97.36% |

No header that v0.59.0 found is missed by master.

## New false positives

- 190 Wiki and 33 Data.gov copies that v0.59.0 got right are now read as having a header. Nearly
  all are all-text files whose first row looks like names.
- 17 Wiki and 2 Data.gov copies failed in v0.59.0 with the `UNIQUE constraint` error. They now load,
  and are read as having a header.

## Remaining misses

- **Wiki, all 809:** the header has a name that is also a value in its column, so sq takes the row
  for data. The first such column is `molecular function` (528) or `biological process` (281).
- **Data.gov, 186:** the most common cause is a blank cell in the first row (55). Others include
  dates or years as column names, and cells over 100 characters. Some of these files have title rows
  and no real header, so the label is doubtful.

Replaying the repeated-value check with other settings, on every copy that sq could read:

| Repeated-value check | Wiki FN | Wiki FP | Data.gov FN | Data.gov FP |
|---|---|---|---|---|
| Any column (current) | 809 | 288 | 184 | 65 |
| At least two columns | 163 | 873 | 179 | 82 |
| Off | 0 | 11,279 | 175 | 107 |

With the current setting, the replay gave the same answer as the real run on every copy. It leaves
out 127 Data.gov copies that a strict parse of the first 256 records could not use, which is why the
Data.gov numbers are slightly lower than above.

## Errors

All 197 are on Data.gov: 176 CSV parse errors and 21 timeouts. The timeouts are the hang on a
newline in a column name. On master at `8b6ef1c0`, which has #2502, all 21 load. If nothing else
changed, Data.gov would then have 72 false positives (0.85%), 186 misses (2.21%), 176 errors and
97.45% strict accuracy. Only those 197 copies were run on `8b6ef1c0`, not the whole benchmark.
