# AGENTS.md

Guidance for AI coding agents and human contributors working in this repo. [`README.md`](README.md) says what the
benchmark is, why it exists and how to run it. Read it first; this file holds only what you need to change the code
safely.

## What this repo is

A Python benchmark of CSV header detection in `sq`, DuckDB and Python's `csv.Sniffer`. It repeats Table 1 of van Renen
et al. (QDB'26) and adds `sq`. People use its published numbers to compare tools, so an answer that changes by accident
is the worst bug you can introduce.

This repo is public. Don't commit or post private names, internal URLs or local paths.

## Rules that protect the results

- **Don't change the method.** The 3 removed records, the scoring definitions, the seed and the rule for reading `sq`'s
  answer are constants in `bench/config.py` and `bench/detectors.py`, not settings, because changing one makes every
  published result incomparable. Ask first.
- **Never edit published results by hand.** `results/`, `results-*/` and `samples/` are records of real runs. Add a new
  run with `make snapshot` instead. Correcting a `NOTES.md` is fine.
- **`results/` is also an input.** `make compare` reads its DuckDB and Python answers, because later runs tested only
  `sq`. Updating DuckDB or Python means rerunning all three tools and changing `bench/compare.py`.
- **`PAPER_TABLE1` in `bench/config.py` is quoted from the paper.** Change it only to fix a transcription error.
- **Count tool failures, never drop them.** A file that a tool can't read goes in the `Err` column. Don't filter files
  because of how a tool behaves on them.
- **Keep `sq` isolated.** It runs with an empty `SQ_CONFIG` and no `SQ_*` variables, because a personal `ingest.header`
  setting would override detection.
- **Don't invent numbers.** Every figure in a document comes from a file in `results*/`, the paper, or a command you
  ran.

## Commands

```bash
make deps       # install Python, the packages in .venv, and sq in bin/
make check      # report what's missing. It never installs or changes anything.
make lint       # ruff
make test       # unit tests: no network, no sq
make selftest   # the answers of sq on tiny files, and that DuckDB and csv.Sniffer run
make ci         # deps, lint, test and selftest. Run this before you say you're done.
make test-header-training   # the Go tests of experiments/. Needs Go.
make run-quick      # about 500 files per dataset: 4 GB, and minutes once downloaded
make compare NEW=runs/v0.60.1-quick   # do the answers still match the published ones?
```

- After changing anything in `bench/` that could affect an answer, run `make run-quick` and then
  `make compare BENCH_PROFILE=quick`. It should print `SAME`.
- Don't start `make run-full` without asking. It takes hours and 30 GB.
- Don't run `make clean-all` without asking. It deletes the downloads in `data/`, `runs/` and `bin/`, which can take
  hours to replace.
- Use `make` or `uv run --no-sync`, not the system Python. The Python version affects `csv.Sniffer`.

## Code map

| File                     | What it does                                                                            |
| ------------------------ | --------------------------------------------------------------------------------------- |
| `bench/__main__.py`      | Command line, step order, locks, `run.log`, `snapshot`                                  |
| `bench/config.py`        | Reads settings, and holds the method's constants and the paper's numbers                |
| `bench/fetch_sq.py`      | Finds `SQ_BIN`, or downloads a release and checks its checksum                          |
| `bench/fetch_wiki.py`    | Downloads WikiDBs-10k from Zenodo and writes `data/wiki/manifest.csv`                   |
| `bench/fetch_datagov.py` | Downloads the pinned Data.gov sample, or draws a new one                                |
| `bench/make_pairs.py`    | Writes the copy with 3 records removed, and `pairs.csv`                                 |
| `bench/detectors.py`     | One function per tool. Each returns `(has_header, error)`.                              |
| `bench/run_detect.py`    | Runs the tools in parallel, resumes, and refuses to mix versions                        |
| `bench/score.py`         | Writes `REPORT.md` and `summary.json`                                                   |
| `bench/compare.py`       | Compares two runs file by file                                                          |
| `bench/selftest.py`      | Checks the answers of `sq` on tiny files, and that DuckDB and `csv.Sniffer` run         |
| `experiments/`           | Tries changes to the header rule in `sq`, and small models. Read its `README.md` first. |
| `Makefile`               | Benchmark targets                                                                       |
| `Common.make`            | Help, checks, dependencies and development targets                                      |

## Conventions

### Settings

- `config/bench.env` holds every setting and its pinned default, and defines which names are allowed. To add one, add it
  there with a comment, then read it with `setting()`, `number()` or `choices()`.
- `.env.example` is only for settings that depend on the machine. A test checks that its values equal the defaults.
- If a new setting can change an answer, add it to `ANSWER_SETTINGS` and to `versions()` in `bench/run_detect.py`, so
  that a run can't be resumed with a different value.

### Makefiles

- A target prints a separator, a title and a blank line, then indents what it does: `log_indent` for a log line, and
  `$(call indented,command)` for a command's output, which `scripts/colorize.bash` colors.
- A target ends with a `log_success` line that says how it went. Put a blank line before it if there was output.
- A target that runs tests prints a line per test, and then how many ran.
- `test_targets_have_the_same_layout` checks the first and last lines. When you improve the output of one target, do the
  same for the others.
- A target for users has a hyphenated name and a `.PHONY: name ## Description` line, which `make help` prints. A helper
  has an underscore and no description.
- `make check` and the `check_*` helpers only report, and say which command to run. Installing belongs in `make deps`.
- Recipes must work with GNU make 3.81 and bash 3.2, the versions on macOS.

### Shell scripts

The files in `scripts/` are shared with other projects and copied in, so fix a bug where they're maintained, not only
here. Ask the maintainer how. When you copy in a new version, keep the SQ BENCH banner in `log.bash` and the version in
each header. `checkenv.bash` needs `backup.bash` beside it. `colorize.bash` is this repo's own, so fix it here.

### Python

- In `bench/`, use only the standard library, `duckdb` and `requests`. Packages for `experiments/` go in the
  `experiments` group, which `make run-header-training` installs in `.venv-headerlab`. Pin a new dependency exactly in
  `pyproject.toml`, then run `make lock`.
- Lines are at most 110 characters. `ruff` checks this.
- Exit with `sys.exit("ERROR: ...")` and say what to do next.
- Unit tests go in `tests/test_bench.py` and use no network. Add one with every bug fix.

### Documentation

- When a change makes the README wrong, fix it in the same pull request.
- Write short, plain sentences, with sentence-case headings and no em dashes. Describe how things work now, not how they
  changed.
- Use one name for each error: "missed header" (FN) and "data read as header" (FP).
- Nothing in the repo generates `docs/images/header-detection.png`. If the published numbers change, ask for a new
  image, and update its alt text in the README.
- `docs/HANDOFF.md` and `results/SUMMARY_FOR_TODD.md` are historical. Leave them as they are.

## Git

- Work on a branch and open a pull request against `main`.
- Commit only when asked. Stage files by name, and never commit `.env`, `data/`, `runs/` or `bin/`. The one exception is
  the 13 GitTables archives in `data/headerlab/gittables/`, which are stored with Git LFS.
- CI runs `make deps`, `make check`, `make ci` and `make test-header-training` on Linux and macOS.
