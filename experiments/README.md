# Can a better rule or a tiny model help sq find headers?

These experiments try changes to `sq`'s header rule, and models small enough to ship inside `sq`. They need no
network calls and no LLM, and they change nothing in `sq` itself.

## How it's tested

**Data.gov** trains the models. Every score on it is for publishers that the model wasn't trained on: the
publishers are split into 8 groups, and each group is scored by a model trained on the other 7.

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

A model is worth shipping only if all of these are true. If none is, the advice is to change the rules only.

- It makes at least 25% fewer errors on GitTables than the best rules, and the 95% interval for that is above zero.
- It doesn't read more data rows as headers than `sq` does today, on any of the datasets.
- It's plain Go, adds at most 10 MB, and takes at most 5 ms per file.

If several pass, the simplest wins, unless a larger one makes at least 25% fewer errors than that one too.
