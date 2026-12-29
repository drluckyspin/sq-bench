# sq CSV header-detection benchmark

Re-runs the header-detection experiment from van Renen et al., *Improving Data Preparation for CSV
Files with LLMs* (VLDB 2026 workshop QDB'26, Table 1), with **sq** added next to DuckDB and
Python's `csv.Sniffer`.

## Run it

```bash
git clone https://github.com/drluckyspin/sq-bench && cd sq-bench
./run.sh --quick     # ~500 files per dataset, about 15-30 min. Check it works.
./run.sh             # full run. Hours, mostly Data.gov downloads. Resumable: just re-run.
```

Then open **`results/REPORT.md`**.

Needs: macOS or Linux, Python 3.9+, `curl`, internet, ~5 GB free disk (set `BENCH_DATA=/elsewhere`
to put data on another disk).

## Which sq gets tested

`SQ_BIN=/path/to/sq ./run.sh` tests that binary (for example your own dev build). Otherwise it uses
`sq` on your PATH, and if there isn't one, downloads release v0.60.0 into `./bin`. The version used
is printed at the top of the report.

sq always runs with an empty, private config, so your personal `ingest.header` setting can't
skew the results.

## What it measures

Every CSV is tested twice:

- as-is, where the correct answer is "has a header";
- with its first 3 records deleted, where the correct answer is "no header".

This is the paper's method. Each tool's guess is scored as TP / FP / TN / FN.

## The two datasets

| Dataset | Reproducible? | Notes |
|---|---|---|
| Wiki (WikiDBs-10k, 42,472 tables) | Yes, exactly | Public on Zenodo. Downloaded automatically. |
| Data.gov | Approximately | The paper's 10k sample isn't published. A fresh, seeded random sample is drawn. Downloads are capped at 5 MB each. |

The paper's own LLM/embedding method can't be run here because its code isn't released. Its
published numbers are shown in the report for reference.

## Useful flags

`--skip-datagov` (Wiki only, fastest full run), `--jobs N`, `--datagov-n N`.

Each step logs its start, duration and progress with timestamps, along with error counts. Timeouts
are logged as they happen. The output is also appended to `run.log` in the results directory:

```bash
tail -f results/run.log
```

## Results so far

- [`results-v0.60.0/`](results-v0.60.0/NOTES.md): sq v0.60.0, the latest results.
- [`results/`](results/NOTES.md): sq v0.59.0.
- [`results-master-fd6fa77e/`](results-master-fd6fa77e/NOTES.md): sq master with the new all-text
  header rule, on the same files.

To score another sq build without overwriting these, set `BENCH_RESULTS` to a new directory.
