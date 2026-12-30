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
  consecutive years, and, if every column is text, a date, email address, URL or null marker in the first row.
- It says header if that's at least as likely as not. That threshold wasn't tuned.

## The test

This was written and pushed before the new files were drawn. The files come from 13 GitTables topics that nothing
here has used, with archives of 60 to 250 MB. The list is in random order, and the test uses the first 2,500, because
every file where the two disagree has to be read:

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
