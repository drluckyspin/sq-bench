# SQ CSV header-detection benchmark

A CSV file doesn't say whether its first row holds column names or data, so every tool that loads one has to guess. This
repo measures how often [`sq`](https://sq.io), DuckDB and Python's `csv.Sniffer` guess right, on about 51,000 real
files.

[Why](#why-this-repo-exists) · [Results](#results) · [Quick start](#quick-start) · [How it works](#how-it-works) ·
[Test your own build](#test-your-own-build-of-sq) · [Settings](#settings) · [Repeatability](#whats-repeatable) ·
[Limits](#what-the-numbers-dont-tell-you) · [Contributing](#working-on-it)

## Why this repo exists

A wrong guess gives you wrong results without an error. If a tool misses the header, your columns are named `A` and `B`,
and a query for `city` finds nothing. If it reads data as a header, the first row disappears from your results.

Files where every column is text are the hardest, because the names look just like the values. `sq` used to assume those
files had no header: on the Wiki files below, v0.59.0 missed 16,402 of 16,403. `sq` v0.60.0 has a
[new rule](https://sq.io/docs/detect#header-row) for them, and we wanted to know two things: does it work, and how many
headerless files does it now get wrong?

[Van Renen et al.][paper] had already measured DuckDB and Python on this problem, but not `sq`, and we found no
published code. So this repo rebuilds their experiment and adds `sq`. We work on `sq`, which is a good reason not to
take our word for it: the tools, the data and the settings are pinned, and two commands check our answers on your
machine.

## Results

<!-- markdownlint-disable-next-line MD033 -->
<img src="docs/images/header-detection.png" height="480" alt="Results for sq v0.60.1. Wiki accuracy: sq 98.71%, Python Sniffer 92.03%, DuckDB 79.55%. Data.gov accuracy: sq 97.45%, Python Sniffer 94.78%, DuckDB 93.20%.">

- `sq` v0.60.1 is the most accurate of the three tools on both datasets. Its answers are the same as v0.60.0's.
- The new rule has a cost. On Wiki, `sq` went from missing 39.02% of headers to 1.90%, but it now reads data as a header
  in 0.68% of headerless files, up from 0.19%.
- DuckDB almost never misses a header, because it assumes there is one when every column is text. That's also why it
  reads data as a header in 40.90% of the headerless Wiki files.
- The paper's own detector still beats all three, going by its published numbers. When simple checks can't settle a
  file, it compares text embeddings and then asks an LLM.

[`results-v0.60.1/`](results-v0.60.1/NOTES.md) has the full numbers. The
[notes on the build before v0.60.0](results-master-fd6fa77e/NOTES.md#remaining-misses) explain the headers that `sq`
still misses.

[`experiments/`](experiments/README.md) tests what would make `sq` better at this: changes to its rule, and models small
enough to ship inside it.

The benchmark also turned up two bugs in how `sq` v0.59.0 loaded files: a hang when a column name contained a line
break, and an error on some blank column names. Both are fixed in v0.60.0
([#2502](https://github.com/neilotoole/sq/pull/2502), [#2298](https://github.com/neilotoole/sq/pull/2298)).

## Quick start

You need macOS or Linux, `make` and [uv](https://docs.astral.sh/uv/) (`brew install uv`).

```bash
git clone https://github.com/drluckyspin/sq-bench && cd sq-bench
make deps      # install Python and the packages in .venv, and sq in bin/
make check     # is everything installed? This changes nothing.
make run-quick     # about 500 files per dataset
make compare NEW=runs/v0.60.1-quick   # did you get the published answers?
```

`make run-quick` needs about 4 GB of disk. Once the files are downloaded, it takes about 2 minutes on an Apple silicon
Mac. `make compare` ends with `SAME` if every answer matches ours.

To test every file, use `make run-full`. It takes a few hours and about 30 GB of disk.

The report is `runs/<sq version>/REPORT.md`, or `runs/<sq version>-quick/REPORT.md` for a quick run. If a run stops, run
the same command again to resume. To follow one from another terminal, use `tail -f runs/*/run.log`.

`make help` lists every target.

### Git LFS

The repo keeps 13 GitTables archives (2.1 GB) in [Git LFS](https://git-lfs.com). The benchmark doesn't use them. They're
for [the test of a model for `sq`](experiments/sq-model.md), and for new tests like it.

If you have Git LFS, `git clone` downloads them too, and they take about 4 GB of disk, because Git keeps its own copy.
To leave them out, clone with:

```bash
GIT_LFS_SKIP_SMUDGE=1 git clone https://github.com/drluckyspin/sq-bench
```

To get them later, run `git lfs install` and then `git lfs pull`. Without them, you have a small pointer file in place
of each archive, and the experiments download an archive from Zenodo when they need it.

## How it works

Every file is tested twice: as it is, and with its first 3 records removed. The first copy has a header and the second
doesn't, so there's always a known right answer. This is the paper's method.

```mermaid
flowchart LR
    csv["CSV file"] --> with["Copy as it is<br>right answer: header"]
    csv --> without["First 3 records removed<br>right answer: no header"]
    with --> tools["sq, DuckDB and<br>csv.Sniffer"]
    without --> tools
    tools --> answers["detections.jsonl<br>one answer per copy and tool"]
    answers --> report["REPORT.md"]
```

### An example

Take a small file, `people.csv`:

```csv
name,city
alice,Paris
bob,Oslo
carol,Rome
```

You can tell that `name,city` is a header because you know what the words mean. A tool that compares types sees four
rows of text. We gave each tool this file, and then the same file without its header. (The benchmark removes 3 records,
but that would leave only one row here.)

| Tool                 | `people.csv`      | Without its header |
| -------------------- | ----------------- | ------------------ |
| `sq` v0.60.1         | Header (right)    | Header (wrong)     |
| `sq` v0.59.0         | No header (wrong) | No header (right)  |
| DuckDB 2.0.1         | Header (right)    | Header (wrong)     |
| Python `csv.Sniffer` | No header (wrong) | Header (wrong)     |

No tool gets both right, which is why the benchmark needs thousands of files and always tests both copies.

### How each tool is asked

| Tool                 | What runs                                                            | It found a header if                        |
| -------------------- | -------------------------------------------------------------------- | ------------------------------------------- |
| `sq`                 | `sq inspect -j --ingest.driver csv --no-cache`, with an empty config | the columns aren't just named `A`, `B`, `C` |
| DuckDB               | `SELECT HasHeader FROM sniff_csv(...)`                               | `HasHeader` is true                         |
| Python `csv.Sniffer` | `csv.Sniffer().has_header(...)` on the first 32 KB                   | it returns `True`                           |

The code is in [`bench/detectors.py`](bench/detectors.py).

### How answers are scored

| In the image        | In `REPORT.md` | Meaning                                                               |
| ------------------- | -------------- | --------------------------------------------------------------------- |
| Missed header       | FN rate        | The share of copies with a header where the tool said "no header"     |
| Data read as header | FP rate        | The share of copies without a header where the tool said "header"     |
| Accuracy            | Acc (strict)   | The share of all copies the tool got right. An error counts as wrong. |

A file that a tool can't read counts as an error for that tool. It's never dropped, and it's left out of the two error
rates.

## Test your own build of `sq`

To see what a change to `sq` does to header detection, point `SQ_BIN` at your build:

```bash
make run-quick SQ_BIN=../sq/dist/sq
make compare SQ_BIN=../sq/dist/sq BENCH_PROFILE=quick
```

`make compare` checks your build's answers against the published v0.60.1 ones. For each tool and dataset, it lists the
first 10 answers that changed, as `published -> yours`, and counts the rest. It exits with an error if any changed, so
for a change that you meant to make, read the list rather than the exit code.

In the list, 1 means the tool said "header", 0 means "no header", and anything else is an error, such as `timeout`. So a
`with_header` copy that goes from 0 to 1 got better, and so did a `no_header` copy that goes from 1 to 0.

If you rebuild `sq` and test again, delete the earlier directory in `runs/` first. The benchmark won't mix answers from
two builds in one report.

To test another release, use its version number:

```bash
make run-quick SQ_VERSION=0.59.0
```

## Settings

[`config/bench.env`](config/bench.env) lists every setting with its default. These are the ones you're most likely to
change:

| Setting      | Default            | What it does                                             |
| ------------ | ------------------ | -------------------------------------------------------- |
| `SQ_VERSION` | `0.60.1`           | The `sq` release to test                                 |
| `SQ_BIN`     | blank              | Tests this binary instead of a release                   |
| `DATASETS`   | `wiki datagov`     | Which files to test                                      |
| `METHODS`    | `sq duckdb python` | Which tools to test                                      |
| `JOBS`       | blank              | How many files to test at once. Blank means one per CPU. |
| `BENCH_DATA` | `data`             | Where downloads go                                       |

Set one on the command line for a single run:

```bash
make run-full DATASETS=wiki JOBS=4
```

To keep a setting, put it in `.env`. `make check-env` creates `.env` from [`.env.example`](.env.example), or adds the
settings that yours is missing and keeps the old file as `.env.bak.<time>`.

The command line wins over `config/quick.env` (used by `make run-quick`), then `.env`, then `config/bench.env`. A
misspelled name in an env file is an error. `make config` shows each value and where it came from.

`make score`, `make snapshot` and `make compare` use the full run. For a quick one, add `BENCH_PROFILE=quick`.

Only one run at a time can use a data or results directory. To run two at once, give the second its own:

```bash
make run-quick BENCH_DATA=data-2 BENCH_RESULTS=runs/second
```

## What's repeatable

| Input                             | How it's fixed                                                                                                                                                                            |
| --------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `sq`                              | A release version, checked against the release's checksums. It runs with an empty config, so your own settings can't affect it.                                                           |
| DuckDB and other packages         | Exact versions and hashes, in `uv.lock`.                                                                                                                                                  |
| Python                            | An exact version, in `.python-version`, which uv installs. `csv.Sniffer` is part of Python, so its answers can depend on the version.                                                     |
| Wiki (WikiDBs-10k, 42,472 tables) | One file on [Zenodo](https://zenodo.org/records/8227452), checked by SHA-256. This is the same data as the paper's.                                                                       |
| Data.gov                          | [`samples/datagov-2026-12.csv`](samples/datagov-2026-12.csv) lists our random sample of 10,000 files, 8,506 of them usable, with a SHA-256 for each. The paper didn't publish its sample. |

Data.gov files change and disappear. Within a day of being pinned, 44 of the 515 in `make run-quick` had changed and 15
couldn't be downloaded. The run reports how many no longer match, and `make compare` leaves out the ones that changed.
`DATAGOV_SAMPLE=fresh` draws a new sample instead.

Each run records its versions and settings in `versions.json`. After a resume, those are the settings of the last part.
You can't resume with a different `sq`, DuckDB, Python, `SQ_TIMEOUT` or `DATAGOV_SAMPLE`, because that would mix their
answers. You also can't lower `WIKI_LIMIT` or `DATAGOV_N`, which would drop files from the report.

## What the numbers don't tell you

- Half of the copies have no header, by design, so accuracy isn't the chance that a tool reads your files correctly. If
  nearly all of your files have a header, the missed-header rate matters more to you.
- Like the paper, we assume that every original file has a header. Some Data.gov files have title rows or no header at
  all, and those count against every tool.
- The paper's detector wasn't run here, because its code isn't released. The report quotes the published numbers. The
  Wiki files are the same as ours, but the Data.gov sample is different.
- The times don't show which tool is fastest. The time for `sq` includes starting a new process for each file, while
  DuckDB and Python run inside the benchmark.
- The benchmark checks only the header, not whether the rest of the file loaded correctly. It also cuts Data.gov files
  at 5 MB.

## Published results

| Directory                                                      | What was tested                                                                                                       |
| -------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------- |
| [`results-v0.60.1/`](results-v0.60.1/NOTES.md)                 | `sq` v0.60.1, the pinned release. v0.61.0 has the same header rule.                                                   |
| [`results-v0.60.0/`](results-v0.60.0/NOTES.md)                 | `sq` v0.60.0, with the same answers                                                                                   |
| [`results-master-fd6fa77e/`](results-master-fd6fa77e/NOTES.md) | `sq` master from just before v0.60.0, with an analysis of the remaining mistakes                                      |
| [`results/`](results/NOTES.md)                                 | `sq` v0.59.0, DuckDB 2.0.1 and Python 3.12.3. Later runs tested only `sq`, and reuse these DuckDB and Python answers. |

To publish a new run, use `make snapshot`, which copies it to `results-<sq version>/`. Then add a `NOTES.md` that says
what was tested and what changed.

## Working on it

`make ci` runs the linter, the unit tests, and a self-test of `sq`, DuckDB and `csv.Sniffer` on tiny files. GitHub runs
the same checks on Linux and macOS for every pull request.

| Path                     | What's there                                                                                                                                      |
| ------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| `bench/`                 | The benchmark, in Python. `python -m bench` is what the Makefile calls.                                                                           |
| `config/`                | The pinned settings, and the smaller limits that `make run-quick` uses                                                                            |
| `experiments/`           | Ways to improve the header rule in `sq`, in Go and Python                                                                                         |
| `samples/`               | The pinned list of Data.gov files                                                                                                                 |
| `scripts/`               | Shell helpers for logging, coloring output and checking `.env`                                                                                    |
| `tests/`                 | Unit tests, which need no network and no `sq`                                                                                                     |
| `results*/`              | Published runs                                                                                                                                    |
| `data/`, `runs/`, `bin/` | Downloads, your own runs and `sq` binaries. Git ignores them, except the GitTables archives in `data/headerlab/gittables/`, which are in Git LFS. |

To change a dependency, edit `pyproject.toml` and run `make lock`. The code in `experiments/` has its own tests, which
need Go: `make test-header-training`. If you use a coding agent, [`AGENTS.md`](AGENTS.md) has the rules it should
follow.

[`docs/landing-in-sq.md`](docs/landing-in-sq.md) proposes moving a faster version of this check into the `sq` repo, so
that CI can catch a change that makes detection worse.

## Credits

The method, and the numbers quoted for the paper, are from Alexander van Renen, Moritz Rengert, Macallyster Edmondson
and Andreas Kipf, [_Improving Data Preparation for CSV Files with LLMs_][paper] (QDB workshop at VLDB 2026), section 2
and Table 1.

The Wiki files are [WikiDBs-10k](https://zenodo.org/records/8227452), licensed under CC BY 4.0. The Data.gov files come
from the publishers listed in the [US government's open data catalog](https://catalog.data.gov).

## License

The code is under the [MIT License](LICENSE). The CSV files that the benchmark downloads keep their publishers' own
licenses.

[paper]: https://www.vldb.org/2026/Workshops/VLDB-Workshops-2026/QDB/QDB26_5.pdf
