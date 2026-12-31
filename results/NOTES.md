# Notes: fixes, deviations and findings

The 3-record removal, scoring definitions and sq header rule are unchanged. No files were
hand-picked, and none were dropped because a tool failed on them.

## Environment

- Ran on a 4-core Linux cloud VM (amd64), **not on Todd's machine**. There was no local sq dev
  build to find there, so only release v0.59.0 was tested. For a dev build:
  `make run-full SQ_BIN=/path/to/sq`.
- `python3-venv` had to be installed from apt first.

## Fixes to the harness

1. **Wiki file list (`fetch_wiki.py`).** The filter let through 84,945 CSVs: every table twice
   (`tables/` and a `tables_with_ids/` variant) plus one index file, `databases-info.csv`. It now
   takes only `tables/`, which gives exactly 42,472, the paper's number.
2. **Data.gov API (`fetch_datagov.py`).** The CKAN API is gone (HTTP 404). Now uses its replacement,
   `https://catalog.data.gov/api/v1/search`. That API cannot filter by format, so the script lists
   the whole catalog (527,303 datasets), keeps the 32,146 with a declared CSV resource, and takes a
   simple random sample of 10,000 with seed 42. The old code took clusters of 10 per result page.
3. **CSV field limit (`fetch_datagov.py`).** Python's default 128 KB field limit was discarding
   valid files with large geometry columns (11 of the first 600). Raised, as `make_pairs.py`
   already did.
4. **5 MB cap (`fetch_datagov.py`).** Trimming at the last newline could cut inside a quoted
   multi-line field. sq reads the whole file, so it was charged with an error the harness caused.
   Capped files are now trimmed to the last complete record (status `ok_truncated_midrecord`).
5. **Long filenames (`make_pairs.py`).** Some Wiki ids exceed the 255-byte filename limit and
   crashed the run. Only those copies get a shortened, hashed filename.

The logs are in [`logs/`](logs). `quick.log` was produced after fixes 1-3 and before 4-5. `full.log`
holds two parts: the first stopped on fix 5, the second resumed and finished. Both predate the
Makefile, which replaced `run.sh`. The raw answers are in `*/detections.jsonl.gz`.

## Deviations from the paper

- Data.gov is a fresh sample from December 2026, not the paper's. The catalog changes daily, so
  seed 42 alone will not reproduce it; the exact ids, URLs and download outcomes are in
  `datagov/fetch_log.csv`.
- Data.gov files are capped at 5 MB.
- Failed downloads, including temporary ones (HTTP 202/5xx, timeouts), were not retried and count
  as broken links.
- As in the paper, every original file is assumed to have a header. Data.gov files that really
  have none, or have several title rows, are therefore mislabelled for all tools.

## Sanity checks

| Check | Paper | This run | Expected range |
|---|---|---|---|
| Wiki, DuckDB FP rate | 40.50% | 40.90% | 25-55% |
| Wiki, DuckDB FN rate | 0.00% | 0.00% | about 0% |
| Wiki, Python FN rate | 9.95% | 14.79% | 5-20% |
| Wiki, Python FP rate | 2.21% | 1.14% | about 2% |
| Highest error rate (sq on Data.gov) | - | 1.20% | under 2% |

The Python Sniffer drift is within range but real. The paper does not give its sample size or Python
version; this harness reads the first 32 KB on Python 3.12.3. The cause was not investigated.

## Where sq goes wrong

sq reports a header only if some column's first cell does not fit the type of the cells below it
(`DetectHeaderRow` in `libsq/driver/ingest.go`). A file whose columns are all text gives no
evidence, so sq says "no header" by design.

- **Wiki:** 16,402 of 16,573 misses are all-string files; sq found the header in 1 of 16,403.
- **Data.gov**, 1,188 misses, by the first 256 records (sq's sample size):

| Misses | File |
|---|---|
| 478 | all-string |
| 358 | the only fully numeric columns use thousands separators (`"2,672"`), which sq treats as text |
| 233 | no fully numeric column |
| 110 | no fully numeric column, and the first row is mostly blank (title rows, so the label is doubtful) |
| 9 | has a plain numeric column (some with padded values or comment lines) |

Repro for the separators: `printf 'name,n\nx,"1,234"\ny,"5,678"\n' | sq inspect -j --ingest.driver csv`
names the columns A, B. Without the commas in the numbers it finds `name`, `n`.

## Two sq v0.59.0 bugs found along the way

Both count in the `Err` column. Both are now fixed on sq master, by
[#2502](https://github.com/neilotoole/sq/pull/2502) (hang) and
[#2298](https://github.com/neilotoole/sq/pull/2298) (blank column name).

1. **Hang** (20 files, all Data.gov, reported as `timeout`). It needs a column name containing a
   newline and a value after the 256-row sample that changes a column's type. The stack dump shows
   an index-out-of-range panic in `antlrz.TokenExtractor.Extract`, called from sqlite3
   `AlterTableColumnKinds`. The deferred `conn.Close()` in `DBWriter.Open` then waits forever on the
   open transaction, so the panic never surfaces. The dump was taken on one file; all 20 have a
   newline in the first record.

   ```
   python3 -c "print('id,\"na\nme\"'); [print(f'{i},x') for i in range(1100)]; print('oops,x')" \
     | sq inspect -j --ingest.driver csv --no-cache
   ```

2. **`UNIQUE constraint failed: data.`** (17 Wiki, 8 Data.gov). A blank header cell over a column
   with repeated values:

   ```
   printf 'id,\n1,x\n2,x\n' | sq inspect -j --ingest.driver csv --no-cache
   ```

The other 176 sq errors on Data.gov are CSV parse errors (stray quotes, wrong number of fields).
