# The model that sq uses

The [experiments](README.md) found that `sq`'s header rule with three changes and a small model, `trees`, makes 61%
fewer errors on GitTables than the rule alone. Two problems turned up while adding that to `sq`:

- **It learned from the number of rows.** The copy of a file without a header is always three rows shorter than
  the file. On small files, that alone gives some of the answer away. With both copies cut to the same length,
  `trees` gets 142 of the GitTables answers that were read wrong, not 121. `sq` gets 535 wrong.
- **It fails on very small tables**, because it hardly saw any. Over a single row of data, it misses 47% of the
  GitTables headers and `sq` misses 21%, if every file has a header.

So [train_sq.py](train_sq.py) trains another model of the same size, [models/sq.json](models/sq.json):

- Both copies of every file are cut to the same length: 2, 3, 4, 6, 11, 21, 51 and 256 rows.
- The number of rows isn't a feature any more.
- It gets a list of 1,000 words that column names often have, such as "name" and "id". They come from the Data.gov
  headers. When the model is measured on a publisher, the words come from the other publishers.
- It also learns from copies of the files with every word replaced by a made-up one, in Latin letters, Arabic
  letters or Chinese characters. Together, those count for about a third as much as the real files. Without them it
  relied on its list of words, which are English, and missed many more headers in other languages.
- The rules decide on their own when they are hardly ever wrong: a blank name over row numbers, names that are
  consecutive years, and, if every column is text, a date, email address, URL, null marker or number with an
  exponent in the first row.
- It says header if that's at least as likely as not. That threshold wasn't tuned.

## The test

This was written and pushed before the new files were drawn. The files come from 13 GitTables topics that nothing
here has used, with archives of 60 to 250 MB. Those 13 archives are in `data/headerlab/gittables/`, stored with Git
LFS, and each was checked against Zenodo's MD5. After a clone, `git lfs pull` gets the zips. The list is in random
order, and the test uses the first 2,500, because every file where the two disagree has to be read:

```bash
lab experiments/gittables.py draw-larger sq-model-1 experiments/samples/sq-model.csv
```

The model was changed once after the list was drawn, but before anything ran on it: that's when it learned from
made-up words, and when its threshold went from a tuned 0.65 to 0.5.

[test_sq.py](test_sq.py) compares `sq`'s rule (the same in v0.60.1 and v0.61.0) with the model once. Each file is
tested as it is and without its first three rows. The files where the two disagree and the first 150 get read, without
seeing who said what. The model goes into `sq` only if both of these are true:

1. On whole files, it makes at least 40% fewer errors than `sq`, and the 95% interval for that is above zero.
2. On files cut to 2, 3 and 6 rows, it makes fewer errors than `sq` at each length.

And it has to be said in the pull request if one of these isn't true:

3. Of the headers that `sq` finds because a name doesn't fit the numbers below it, the model misses at most 1%.
4. If all words in the new files are replaced by made-up ones, it makes fewer errors than `sq` on whole files, in each
   of the three scripts. This was added together with the change to the model.

## Results

It passes. The model gets 75 answers wrong on whole files, and `sq` gets 337. That's on 2,471 files, each with and
without its first three rows.

| Files cut to | sq  | Model | Fewer errors (95% interval) |
| ------------ | --- | ----- | --------------------------- |
| 2 rows       | 418 | 167   | 60% (55 to 65)              |
| 3 rows       | 377 | 118   | 69% (64 to 74)              |
| 6 rows       | 347 | 99    | 72% (66 to 77)              |
| Whole        | 337 | 75    | 78% (73 to 82)              |

**The real difference is smaller, about 60%.** Files where both agree weren't read, so the mistakes that they share
aren't in the table. The first 150 files were all read. On those, `sq` makes 20 errors and the model 7. That's 65%
fewer, but with so few files it could be anything from 38% to 86%. Both got the same 6 files wrong. If that holds for
the rest too, there are about 90 more errors for both, and the model makes 62% fewer.

| Whole files                    | sq            | Model        |
| ------------------------------ | ------------- | ------------ |
| Headers missed                 | 147 of 2,007  | 38           |
| Data read as a header          | 65 of 464     | 10           |
| The same, first 3 rows removed | 125 of 2,471  | 27           |

- It fixes 181 files as they are, and breaks 17 that `sq` got right.
- Of the 1,521 headers over a column that they don't fit, such as a name over numbers, it misses 5 (0.3%).
- With made-up words, the errors on whole files go from 339 to 83 in Latin letters, from 342 to 101 in Arabic
  letters, and from 375 to 127 in Chinese characters. A few dates, such as "March 1st" and "10:00 EST", have
  their words replaced too, so neither `sq` nor the model reads those as dates.
- The model takes 0.55 ms on average for a Data.gov file and 0.28 ms for a GitTables file.

`sq` also has [measurements of its own](https://github.com/neilotoole/sq/blob/master/drivers/csv/README.md) on the CSV
files of [fivethirtyeight](https://github.com/fivethirtyeight/data) and
[Rdatasets](https://github.com/vincentarelbundock/Rdatasets), which all have a header. Here only that row is removed
for the other copy. Of 4,170 files, `sq` misses 20 headers and reads data as a header 22 times. The model misses 5 and
does it 11 times. With only the text columns of each file, `sq` gets 412 of 5,746 wrong, and the model 100.

On the benchmark's Wiki files, which the model hasn't seen either, `sq` gets 1,098 of 84,944 answers wrong (1.29%) and
the model 52 (0.06%): 1 header missed instead of 809, and 51 times data read as a header instead of 289.

One rule in `sq` was added after the test, and isn't in the code here: names that are all percentages, such as `25%`
and `50%`, over columns of plain numbers are a header. It keeps an Excel test in `sq` passing. It changed none of the
576,765 answers on Data.gov, Wiki and both GitTables lists.

## Run it

To test the committed model:

```bash
make headerlab_deps headerlab_build
alias lab=".venv-headerlab/bin/python"
lab experiments/gittables.py fetch experiments/samples/sq-model.csv
lab experiments/test_sq.py run experiments/samples/sq-model.csv
lab experiments/test_sq.py report experiments/samples/sq-model.csv  # writes sq-model-results.json
```

`fetch` uses the archives that are in Git LFS. If you don't have them, it downloads them from Zenodo.

To train it again, run `make run-header-training` first, and then:

```bash
lab experiments/train_sq.py
```

This overwrites `models/sq.json` and `results/sq-crossval.json`. Data.gov files change and disappear, so on
newly downloaded ones the model can differ from the one in `sq`.

This list has been used now. To test a change to the model, draw new files, and pass this list so that
none of its files are drawn again:

```bash
lab experiments/gittables.py draw-larger my-seed new.csv experiments/samples/sq-model.csv
```

## What to keep in mind

An AI read the 389 files, twice and separately. The two agreed on every file, but they were the same model, so they
can make the same mistakes. No person has checked the labels.
