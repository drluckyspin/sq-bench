# Can a better rule or a tiny model help sq find headers?

Yes. A 44 KB model makes 61% fewer mistakes than `sq` v0.60.1 on files that nothing here was made with. Three
small changes to the rule make 12% fewer. Neither needs a network call or an LLM, and nothing in `sq` itself
has been changed.

<!-- markdownlint-disable-next-line MD033 -->
<img src="../docs/images/header-experiments.png" height="400" alt="Share of wrong answers, for sq v0.60.1, better rules, the shape model and the trees model. GitTables: 8.1%, 7.1%, 4.5%, 3.2%. Data.gov: 0.89%, 0.67%, 0.56%, 0.49%. Wiki: 1.29%, 1.29%, 0.17%, 0.10%.">

GitTables is the fairest test: 4,253 CSV files from GitHub. Files that `sq` can't read, and files that start
with a title, are left out. The scores are in [results/tables.md](results/tables.md), which `make run-header-training`
writes. It doesn't write two kinds of numbers below: how long a model takes, and how many Data.gov copies it fixes
and breaks. Those were measured once.

## What to do in sq

1. **Change the rule in three places.** It's a small change, and it doesn't make any dataset clearly worse:
   - Read `23,045`, `$5` and `12%` as numbers.
   - Read consecutive years, such as `2001 | 2002 | 2003`, as names if the columns below aren't years.
   - Accept a blank first name over a column of row numbers. R and pandas write files like that.
2. **Then add the `trees` model.** It passed the test that was [set in advance](#when-a-model-is-worth-shipping).
   First fix its weak spot, below, and test the fix on new files. **Another model has since replaced `trees`:**
   `trees` learned from the number of rows, so its scores here are a little too good, and it misses many
   headers in very small tables. The new model doesn't keep `sq`'s answer on names over numbers. On new files,
   it misses 0.3% of the headers that `sq` finds because a name doesn't fit the numbers below it.
   [sq-model.md](sq-model.md) has the model and its test.
3. **Don't relax the check for repeated names.** `sq` takes a name that also appears in its column as a sign of
   data. Relaxing that (`repeat-words`) more than halves the mistakes on Wiki, but adds mistakes on GitTables.
   It would have been tuned to one dataset.

On Data.gov, better detection won't change the main benchmark's score much. `trees` would take it from 97.45%
to about 97.85%. Most of the rest is 176 copies that `sq` can't load, and 109 files that start with a title.

## The candidates

| Name | What it is | Size |
|---|---|---|
| `base` | the three rule changes above | code only |
| `shape` | a weighted sum of 39 measures, such as lengths, digits, capitals and repeats. It's asked only when every column is text and the rule can't tell. | 0.4 KB |
| `trees` | 100 small decision trees on the same measures, and on which part of the rule applied. It decides every file. | 44 KB |

`trees` takes 0.3 ms per file on GitTables and 0.5 ms on Data.gov, on top of 0.6 and 1.5 ms for `sq`'s rule. 99%
of files take at most 2.2 ms, and the slowest took 18 ms.

These did worse than `shape`, so they aren't worth their size:

- **Letter patterns** (`letters`, 37 KB).
- **Word vectors** (`vectors`, 7.6 MB), which are the nearest to the paper's method that could ship in `sq`.
- **MiniLM** (`minilm`, 90 MB), a small language model of the kind that the paper uses. It's too big to ship, and
  was only run to see what that would gain.

## What trees still gets wrong

`trees` fixes 280 of the 4,253 GitTables files, and breaks 21 that `sq` gets right today. On Data.gov it fixes 100
copies and breaks 32.

| Kind of file | First row | Second row |
|---|---|---|
| **Weak spot:** short names over numbers, which `sq` gets right | `geo, time, deaths` | `afg, 2008, 57.32` |
| Word lists | `word, lemma` | `90s, 90s` |
| Headers of two rows | `Income statement, Jun 2020, Dec 2019` | `, Interim (6m), Final (12m)` |
| Settings with one entry per row, read as a header | `PillarName, Environment` | `NSDPIndicatorID, ENV 1.3.3` |

The weak spot is 11 of the 21 broken files. The likely fix is to keep `sq`'s answer when a text name sits over
numbers. The model in [sq-model.md](sq-model.md) doesn't do that. On new files, it misses 5 of the 1,521 headers
that `sq` finds because a name doesn't fit the numbers below it.

## How it's tested

**Data.gov** trains the models. Every score on it is for publishers that the model wasn't trained on: the
publishers are split into 8 groups, and each group is scored by a model trained on the other 7. But two settings
of each model, its penalty and its threshold, were picked by those same scores. So its Data.gov scores are a
little better than they would be on new files. That's not so for Wiki and GitTables.

**Wiki** is only for testing. All of its files start with the columns `label` and `description`, which would be
too easy, so there's also a version without those two.

**GitTables** is the real test: 4,323 CSV files from GitHub, from 70 topics. No rule or model was made with
them. Files that look alike are limited, as [gittables.py](gittables.py) explains.

As in the paper, every file is tested twice: as it is, and without its first three rows. Two sorts of file are
left out: those that `sq` can't read, and those that start with a title, such as "Report for 2024", where neither
answer is right.

### The rules for the GitTables test

These were written and committed before any candidate ran on GitTables.

1. Everything about the candidates is fixed first: features, weights, thresholds and rule changes. Nothing
   changes after the run.
2. GitTables doesn't say which files have a header, and many don't. So files are read and labeled `header`,
   `data` or `unclear`, without seeing what any candidate says. `unclear` files are left out.
3. That's done for the first 300 files of the list, which is in random order, and for every other file that
   the candidates disagree on. So differences between candidates are exact. Mistakes that they all share are
   estimated from the 300.
4. The copies without their first three rows have no header, whatever the file is, so nobody needs to read those.

### When a model is worth shipping

All of these have to be true. If no model passes, the advice is to change the rules only.

- It makes at least 25% fewer errors on GitTables than the best rules, and the 95% interval for that is above zero.
- It doesn't read more data rows as headers than `sq` does today, on any of the datasets. On Data.gov the
  threshold is picked to meet this, so only Wiki and GitTables test it.
- It's plain Go, adds at most 10 MB, and takes at most 5 ms per file.

If several pass, the simplest wins, unless a larger one makes at least 25% fewer errors than that one too.

**Result:** `shape` makes 37% fewer errors than the best rules (95% interval 30 to 44), and `trees` 56% (47 to 66).
Both pass the other tests. `trees` makes 30% fewer than `shape` (22 to 40), so it wins, though not by much: that
interval goes below 25%.

## What to keep in mind

- **An AI read the GitTables files.** It read 735, and a model from another company then read 200 of them without
  seeing the first labels. They agreed on 199. No person has checked them. The labels are in
  [samples/gittables-labels.csv](samples/gittables-labels.csv), and 10 are `unclear`.
- **The GitTables list was drawn twice.** The first had hundreds of near-identical files, and the second limits
  those. By then the rule changes had been run on the first list, to find the files that `sq` can't read, but
  nobody had looked at their answers. The models had not been run.
- **The best rules were picked on GitTables**, after the run. That makes the test harder for the models.
- **One set of 42 workbook sheets** is all right or all wrong for each candidate. Without it, `trees` still makes
  56% fewer errors than the best rules, and `shape` 37%.
- **The Data.gov and Wiki files are all assumed to have a header**, as in the paper.

## Run it

You need Go, and the benchmark's data:

```bash
make fetch            # the Wiki and Data.gov files
make run-header-training        # train and test everything. Takes about 10 minutes on 4 cores.
make test-header-training   # only the Go tests
```

`make run-header-training` downloads the GitTables files it needs from Zenodo. It doesn't use the archives that are in Git LFS.

A second run on the same files gave exactly the same models and results. On another kind of machine, the last
digits could differ.

Data.gov files change and disappear, so on newly downloaded ones the models can come out a little different. They
can then disagree on GitTables files that nobody has read. `make run-header-training` stops there with a warning, which says
how many and what to do. It has already saved the new models by then. To keep the published ones, run this, which
leaves `sq.json` alone:

```bash
git restore experiments/results/crossval.json experiments/models ':!experiments/models/sq.json'
```

To finish instead, add a label for each file to [samples/gittables-labels.csv](samples/gittables-labels.csv):

```bash
.venv-headerlab/bin/python experiments/evaluate.py unread   # list the files
.venv-headerlab/bin/python experiments/evaluate.py report   # after labeling them, write the results
```

### Test on new files

After a change to a rule or a model, test it on files that nobody has looked at. A draw from the same topics finds
about 1,300. Use each list for one test, and add the earlier lists to the end of the next `draw`, which leaves their
files out. These commands leave the published list, labels and results alone:

```bash
make headerlab_deps headerlab_build
alias lab=".venv-headerlab/bin/python"
lab experiments/embeddings.py                       # download the word vectors and MiniLM
lab experiments/gittables.py draw my-seed new.csv   # pick files that aren't in the published list
lab experiments/gittables.py fetch new.csv
lab experiments/evaluate.py run new.csv
lab experiments/evaluate.py unread new.csv          # list the files to label, in new-labels.csv
lab experiments/evaluate.py report new.csv          # write new-results.json
```

| Path | What it does |
|---|---|
| [headerlab/](headerlab) | Go. Runs `sq`'s rule, the changes to it, and the models. Its copy of the rule gives the same answer as the `sq` v0.60.1 program on every copy that `sq` can load. |
| [train.py](train.py) | Finds the weights, from features that `headerlab` computes. |
| [evaluate.py](evaluate.py) | Runs every candidate, and writes [results/](results). |
| [gittables.py](gittables.py) | Downloads the GitTables files, and checks each against its SHA-256. |
| [models/](models) | The trained models. |
| [sq-model.md](sq-model.md) | The model for `sq`, and its test. |
| [train_sq.py](train_sq.py) | Trains the model for `sq`. |
| [test_sq.py](test_sq.py) | Tests it against `sq`'s rule on new files. |
