# Proposal: moving this benchmark into the sq repo

Status: draft, for discussion with Neil. Nothing here has been done in `neilotoole/sq` yet.

## Summary

Rewrite the part that tests `sq` as a small Go tool, `tools/headerbench`, and check its result
against a committed baseline. Don't copy the Python harness across. Keep `sq-bench` as the record of
the paper comparison, and as the place that hosts the test data.

The reason is speed. The current harness starts `sq` about 102,000 times, which took 59 minutes on 4
cores. Calling the header rule directly from Go gave the same answers in 35 seconds, which is fast
enough to run in CI.

## Does calling the rule directly give the same answers?

Yes. I tried it on `sq` master (`9a0c427`), with a throwaway test in `drivers/csv`. It read the first
256 records of every file, as `sq` does, and called `detectHeaderRow`. I compared the answers with
the published v0.60.0 results:

| Dataset | Copies | Same answer | Header missed | Data read as header | Time, 4 cores |
|---|---|---|---|---|---|
| Wiki | 84,944 | 84,944 | 809, same as published | 288, same as published | 21 s |
| Data.gov | 17,012 | 16,932 | 186, same as published | 72, same as published | 14 s |

The other 80 Data.gov copies are files that `sq` can't load because of a CSV error after the first
256 records. The rule never sees that part of the file.

**What this misses:** it doesn't load the files. This benchmark also found two loading bugs, a hang
([#2502](https://github.com/neilotoole/sq/pull/2502)) and a failure on blank column names
([#2298](https://github.com/neilotoole/sq/pull/2298)), and the fast check would have found neither.
So the tool also needs a slow mode that runs a real `sq` binary, for use before a release.

## Where each part goes

| Part | Where in `sq` | Why there |
|---|---|---|
| The tool | `tools/headerbench/`, with its own `go.mod` | `tools/jsonschemer` is already a first-party program set up this way. |
| Expected counts | `tools/headerbench/baseline.json` | A change in accuracy then shows up in the PR's diff. |
| Results and method | `drivers/csv/README.md` | It already cites this paper and describes the rule. Its own test covers only 34 all-text files. This one has 16,980. |
| `make headerbench` | `Makefile` | Same pattern as `make fuzz`. |
| CI job | `.github/workflows/headerbench.yml`, described in `docs/CI.md` | Same pattern as `fuzz.yml`: weekly and on demand. |
| Test data | A release asset on `sq-bench`, cached by CI | Too big for git. See below. |

`headerbench` needs the CSV driver's own reader, which isn't exported. The driver would need one small
exported function that takes a reader and returns whether there's a header, and ingest should call it
too, so that the two can't drift apart.

DuckDB can be tested from Go, because `sq` already bundles DuckDB 2.0.1, the version used here.
Python's `csv.Sniffer` needs only `python3` and no packages, so it can be optional.

### Test data

Only the first 260 records of each file are needed. Trimmed and compressed with `xz`, that's:

| Dataset | Now | Trimmed | License |
|---|---|---|---|
| Wiki | 2.0 GB | 63 MB | CC BY 4.0, so we can republish it with credit |
| Data.gov | 13 GB | 214 MB | Set by each publisher, so check before republishing |

The trimmed files also fix the main repeatability problem, which is that Data.gov files change: 44 of
515 did so within a day of being pinned. But DuckDB reads up to 20,480 rows, so its answers on trimmed files could differ from the published ones.

### What stays behind

The Python harness, the `results*/` directories and the hand-off notes stay in `sq-bench`. The `sq`
repo has no Python today, so bringing the harness over would add a second language to lint, pin and
update.

## Options considered

| Option | For | Against |
|---|---|---|
| **Go tool in `tools/` (recommended)** | Fast enough for CI. No Python. Tests the code in the PR. | Needs a rewrite and a small change to the CSV driver. |
| Copy the Python harness to `scripts/` | Least work. | Adds Python to the repo. Too slow for CI, so it would go stale. |
| Leave it here and link to it | No work in `sq`. | Nobody finds out that a change made detection worse. |

## Steps

1. **`sq-bench`: publish the trimmed Wiki data** as a release, with a checksum.
2. **`sq`, PR 1, docs only:** update the numbers in `drivers/csv/README.md` and link here. This is
   useful even if nothing else happens.
3. **`sq`, PR 2:** the exported function, `tools/headerbench`, the Wiki baseline and
   `make headerbench`.
4. **`sq`, PR 3:** the weekly CI job. It fails if the counts differ from the baseline. A PR that
   changes the rule updates the baseline, so reviewers see the effect.
5. **`sq-bench`:** archive it, with a link to the new home.

Starting with Wiki alone avoids the Data.gov license question. Data.gov can be added later.

[`experiments/`](../experiments/README.md) tested what would make the rule itself better. Its first advice,
three small rule changes, would be a good first use of the tool: the PR's diff would show the effect.
[`sq` #2566](https://github.com/neilotoole/sq/pull/2566) proposes those, and a small model.

## Questions for Neil

1. Is `tools/headerbench` the right place, or would you rather have a test in `drivers/csv`?
2. Should the check also run on PRs that touch the header rule or the CSV driver? It would add a 63 MB
   cached download and about 20 seconds, plus build time.
3. Should the data be hosted on `sq-bench`, or under your account?
