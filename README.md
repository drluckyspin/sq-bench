# sq CSV header-detection benchmark

Measures how well [`sq`](https://sq.io), DuckDB and Python's `csv.Sniffer` can tell whether the
first row of a CSV file is a header. It repeats the experiment from van Renen et al., *Improving
Data Preparation for CSV Files with LLMs* (VLDB 2026 workshop QDB'26, Table 1), and adds `sq`.

![Results for sq v0.60.1. Wiki accuracy: sq 98.71%, Python Sniffer 92.03%, DuckDB 79.55%. Data.gov accuracy: sq 97.45%, Python Sniffer 94.78%, DuckDB 93.20%.](docs/images/header-detection.png)

The full numbers are in [`results-v0.60.1/`](results-v0.60.1/NOTES.md).

[`experiments/`](experiments/README.md) tests what would make `sq` better at this: changes to its rule, and
models small enough to ship inside it.

## Run it

You need macOS or Linux, `make` and [uv](https://docs.astral.sh/uv/) (`brew install uv`).

```bash
git clone https://github.com/drluckyspin/sq-bench && cd sq-bench
make deps      # install Python and the packages in .venv, and sq in bin/
make check     # is everything installed? This changes nothing.
make quick     # about 500 files per dataset. Do this before a full run.
make compare NEW=runs/v0.60.1-quick   # did you get the published answers?
make run       # everything. Takes a few hours and about 30 GB of disk.
```

The report is `runs/<sq version>/REPORT.md`. If a run stops, run the same command again to resume.
To follow one from another terminal, use `tail -f runs/*/run.log`.

`make help` lists every target.

## Settings

[`config/bench.env`](config/bench.env) lists every setting with its default. To change one, set it
on the command line, or in `.env`. `make check-env` creates `.env` from [`.env.example`](.env.example),
or adds the settings that yours is missing and keeps the old file as `.env.bak.<time>`:

```bash
make run DATASETS=wiki JOBS=4             # one command
make quick SQ_BIN=../sq/dist/sq           # test your own build of sq
make quick SQ_VERSION=0.59.0              # test another release
```

The command line wins over `config/quick.env` (used by `make quick`), then `.env`, then
`config/bench.env`. A misspelled name in an env file is an error. `make config` shows each value and
where it came from.

`make score`, `make snapshot` and `make compare` use the full run. For a quick one, add
`BENCH_PROFILE=quick`.

Only one run at a time can use a data or results directory. To run two at once, give the second its own:
`make quick BENCH_DATA=data-2 BENCH_RESULTS=runs/second`.

## What it measures

Every CSV is tested twice:

- as it is, where the right answer is "has a header"
- with its first 3 records removed, where the right answer is "no header"

This is the paper's method. Each tool's answer is scored as TP, FP, TN or FN. A tool that fails on a
file is counted as an error, and the file isn't dropped.

The paper's own detector can't be run, because its code isn't released. The report shows its
published numbers.

## What's repeatable

| Input | How it's fixed |
|---|---|
| `sq` | A release version, checked against the release's checksums. It runs with an empty config, so your own settings can't affect it. |
| DuckDB and other packages | Exact versions and hashes, in `uv.lock`. |
| Python | An exact version, in `.python-version`, which uv installs. `csv.Sniffer` is part of Python, so its answers can depend on the version. |
| Wiki (WikiDBs-10k, 42,472 tables) | One file on Zenodo, checked by SHA-256. This is the same data as the paper's. |
| Data.gov | [`samples/datagov-2026-12.csv`](samples/datagov-2026-12.csv) lists our random sample of 10,000 files, 8,506 of them usable, with a SHA-256 for each. The paper didn't publish its sample. |

Data.gov files change and disappear: within a day of being pinned, 44 of the 515 in `make quick` had
changed and 15 couldn't be downloaded. The run reports how many no longer match, and `make compare`
leaves out the ones that changed. `DATAGOV_SAMPLE=fresh` draws a new sample instead.

Each run records its versions and settings in `versions.json`; after a resume, those are the settings of
the last part. Resuming with a different `sq`, DuckDB, Python, `SQ_TIMEOUT` or `DATAGOV_SAMPLE` is
refused, because it would mix their answers. So is a lower `WIKI_LIMIT` or `DATAGOV_N`, which would drop
files from the report. Timings depend on the machine and
aren't repeatable.

## Published results

- [`results-v0.60.1/`](results-v0.60.1/NOTES.md): `sq` v0.60.1, the latest.
- [`results-v0.60.0/`](results-v0.60.0/NOTES.md): `sq` v0.60.0, with the same answers.
- [`results-master-fd6fa77e/`](results-master-fd6fa77e/NOTES.md): `sq` master from just before v0.60.0,
  with an analysis of the remaining mistakes.
- [`results/`](results/NOTES.md): `sq` v0.59.0, and the original run of DuckDB and Python. `make compare`
  uses its DuckDB and Python answers, since the later runs tested only `sq`.

To publish a new run, use `make snapshot`, which copies it to `results-<sq version>/`.

## Working on it

`make ci` runs the linter, the unit tests, and a self-test of the real tools on tiny files. To change a
dependency, edit `pyproject.toml` and run `make lock`. The code in `experiments/` has its own tests, which
need Go: `make headerlab-test`.

[`docs/landing-in-sq.md`](docs/landing-in-sq.md) proposes how to move this into the `sq` repo.
