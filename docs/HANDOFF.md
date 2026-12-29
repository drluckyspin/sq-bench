> [!NOTE]
> This is the original brief, kept for the record. The instructions are out of date: `run.sh` is now
> the Makefile. See the [README](../README.md).

# HANDOFF: run the sq CSV header-detection benchmark

You are a coding agent with shell and filesystem access on Todd's machine. Todd does not have time
to think about this. Your job is to get this harness running end-to-end and hand him a finished
report. Do not ask him questions unless you are truly blocked. Make sensible decisions, write them
down, and keep going.

## 0. Context (read once)

The paper is van Renen et al., *Improving Data Preparation for CSV Files with LLMs*, QDB'26
(VLDB 2026 workshop): https://www.vldb.org/2026/Workshops/VLDB-Workshops-2026/QDB/QDB26_5.pdf

Section 2.4 / Table 1 benchmarks **CSV header detection** (is row 0 column names or data?) for
DuckDB and Python's `csv.Sniffer` on two datasets. Todd co-maintains **sq** (https://sq.io) and
wants sq's header detection measured the same way. The authors released no code for this, so this
harness re-implements their published method.

**Method (do not change):** every CSV is evaluated twice:

- the original file, where truth = has header;
- the file with its first **3** CSV records removed, where truth = no header.

Score TP / FP / TN / FN. FP rate = FP/(FP+TN). FN rate = FN/(FN+TP).

**How sq is measured:** `sq inspect -j --ingest.driver csv --no-cache` is run with the file on
stdin, under an empty temp `SQ_CONFIG`. When sq decides there's no header, it names columns
A, B, C, …, Z, AA, … So has_header = (column names ≠ that generated sequence). This was verified
against sq v0.59.0. Isolating the config matters: a config with `ingest.header` set overrides
detection completely. This was verified too.

## 1. Run it

```bash
cd sq-header-bench
./run.sh --quick 2>&1 | tee quick.log
```

This runs a selftest first. **If the selftest fails, stop and fix it before anything else.**

When the quick run passes the sanity checks in section 3, start the full run. Use `nohup` or
`tmux`, because it takes hours, mostly Data.gov downloads:

```bash
nohup ./run.sh > full.log 2>&1 &
```

Everything is resumable: re-running skips downloads and detections already done.

**Which sq to test.** Check for an obvious local dev build of sq, for example a recently built
`sq` binary in a checkout of `neilotoole/sq` under his home directory. If you find one, run both
the default and `SQ_BIN=/that/path ./run.sh`, and report both. Otherwise the default is fine:
`sq` on PATH, or else release v0.59.0 is downloaded.

## 2. Things that may break, and the allowed fixes

These parts could not be tested end-to-end when the harness was written, because there was no
network access to these hosts. Fix them in place. Keep fixes minimal and log each one in
`results/NOTES.md`.

1. **Zenodo (`bench/fetch_wiki.py`).** It reads https://zenodo.org/api/records/8227452 and
   downloads `wikidbs_10k.zip` (~590 MB, md5-checked).
   - If the API shape differs, fix `pick_file()` or the URL logic.
   - Manual fallback: `pip install zenodo_get && zenodo_get 8227452 -g "wikidbs_10k.zip"
     -o data/wiki/`, then re-run.
   - After extraction, the script lists `*.csv` files, excluding any `item_id` folders.
   - **Check:** the count should be close to 42,472, which is the paper's number and also the
     dataset's table count. If it's around double that, another CSV variant folder is being
     picked up. Exclude it.
2. **Data.gov (`bench/fetch_datagov.py`).** It uses the CKAN API at
   `https://catalog.data.gov/api/3/action/package_search` with `fq=res_format:CSV`.
   - If that endpoint has moved or changed, find the current Data.gov catalog API and adapt
     `sample_packages()`.
   - Keep the sampling **random and seeded** (seed 42).
   - Keep the paper's filters: drop broken links, invalid encodings, non-CSV
     (HTML/JSON/XML/PDF), and files with fewer than 4 records.
   - If Data.gov is unworkable after a real attempt (~30 min), run `./run.sh --skip-datagov`.
     Wiki alone is the fully reproducible half. Say so in the summary.
3. **sq asset names (`run.sh`).** Verified URL pattern:
   `sq-<ver>-{linux,macos}-{amd64,arm64}.tar.gz`. If macOS blocks the binary, run
   `xattr -d com.apple.quarantine bin/sq`.
4. **DuckDB.** `requirements.txt` says `duckdb>=1.1`. The detector uses
   `SELECT HasHeader FROM sniff_csv(?)`. If a newer DuckDB renamed that column, adapt
   `detect_duckdb()`. Don't pin an old version just to match the paper. The version is recorded
   in the report.
5. **Throughput.** sq is one process per file, about 70 ms each. With `--jobs` = cores, the full
   Wiki run (~85k copies) should take under an hour. If it's far slower, check that the `ingest`
   cache is off (`--no-cache` is passed) and that nothing writes huge sq logs.

**Do not:**

- change the 3-record removal, the scoring definitions, or the sq header rule;
- hand-pick files;
- drop files because a tool fails on them. Tool errors are counted in the `Err` column.

## 3. Sanity checks before trusting results

Treat the baselines as a calibration of the harness.

- **Wiki / DuckDB:** the paper reports FP rate ≈ **40.5%** and FN rate ≈ 0%. Expect the same
  pattern: a high FP rate driven by all-string files.
- **Wiki / Python Sniffer:** the paper reports FN rate ≈ **10%** and FP rate ≈ 2%.
- If either baseline is wildly off, suspect the harness before believing it. Look at
  misclassified files and check pair generation. Off means DuckDB FP rate outside roughly
  25-55%, or Python FN rate outside 5-20%. A modest drift can come from newer DuckDB or Python
  versions; note it.
- **Error rates should be small (<2%)** for every tool. If sq errors are high, read the error
  kinds in the report. A common cause is files sq's CSV driver rejects. Report this; don't hide it.

## 4. Deliverables

When the full run finishes:

1. `results/REPORT.md`, generated automatically. Check that it rendered.
2. Write `results/SUMMARY_FOR_TODD.md`: at most about 15 lines of plain prose. Include:
   - the headline FP and FN rates for sq vs DuckDB vs Python on each dataset;
   - one sentence on where sq goes wrong, using the all-string slice and the example files in
     the report;
   - the versions tested and how the run deviated from the paper (fresh Data.gov sample, 5 MB
     cap, anything from NOTES.md);
   - whether the baselines matched the paper (section 3).
3. Zip the outputs for Todd: `results/` plus `quick.log` and `full.log`. Exclude `data/`.
   Name it `sq-header-bench-results.zip` and tell him where it is.

## 5. Map of the code

| File | What it does |
|---|---|
| `run.sh` | Entry point: venv, sq, selftest, fetch, pairs, detect, score |
| `bench/config.py` | Paths, seed, constants, paper's Table 1 numbers |
| `bench/fetch_wiki.py` | Zenodo download, extract, `data/wiki/manifest.csv` |
| `bench/fetch_datagov.py` | Seeded CKAN sample, capped downloads, filters, `data/datagov/manifest.csv` |
| `bench/make_pairs.py` | CSV-aware 3-record strip, `data/<ds>/pairs.csv`, plus `all_string` flag |
| `bench/detectors.py` | sq / DuckDB / Python detectors |
| `bench/run_detect.py` | Parallel, resumable, writes `results/<ds>/detections.jsonl` |
| `bench/score.py` | Confusion tables, paper comparison, all-string slice, sq examples, `REPORT.md` |
| `bench/selftest.py` | Unit checks, fixture checks, end-to-end smoke run in a temp dir |
