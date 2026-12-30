"""Train the model that sq uses, on files cut to every length from 2 rows to 256.

    python experiments/train_sq.py

`trees` in train.py learned from files as they are, which taught it two things that don't hold elsewhere.
The copy without a header is always three rows shorter than the file, so it learned that few rows mean no
header. And it hardly saw any small files. Over a single row of data, it misses half of the headers.

So here both copies of a file are cut to the same length, and count at every length that both of them have.
The model also gets a list of words that column names often have, taken from the same files.

This writes models/sq.json, which sq embeds as it is, and results/sq-crossval.json.
"""
import csv
import gzip
import io
import json
import re
from collections import Counter, defaultdict

import numpy as np
from sklearn.model_selection import GroupKFold
from train import DATA, FOLDS, HERE, Trees, run_headerlab, write_check_sample

LENGTHS = [2, 3, 4, 6, 11, 21, 51, 256]
LIMITS = ["-limits", ",".join(map(str, LENGTHS))]
DECIDES = {"types", "mixed", "clear", "repeat", "open"}   # sqStages in headerlab/rules.go
KEEP = ["years", "index", "data"]
FEATURES, NAME_FEATURES = 43, 4
# Of the thresholds from 0.3 to 0.9, this one has the fewest errors on Data.gov and on the first sample of
# GitTables together, each as a share of the errors that sq v0.60.1 makes there.
THRESHOLD = 0.65
MAX_NAMES, MIN_PUBLISHERS = 1000, 5

LETTERS = re.compile(r"[^\W\d_]+")
CAMEL = re.compile(r"[^\W\d_]*?[a-zß-ÿ](?=[A-Z])|[^\W\d_]+")


def words(cells):
    return {w.lower() for c in cells for run in LETTERS.findall(c.strip()[:100]) for w in CAMEL.findall(run)}


def read_words(dataset="datagov"):
    """[(publisher, words in the header, words in the three rows below)]"""
    out = []
    with gzip.open(DATA / (dataset + ".jsonl.gz"), "rt", encoding="utf-8") as fh:
        for sample in map(json.loads, fh):
            rows = []
            try:
                for row in csv.reader(io.StringIO(sample["text"], newline="")):
                    rows += [row] if row else []
                    if len(rows) == 4:
                        break
            except csv.Error:
                pass
            if len(rows) > 1:
                out.append((sample["group"], words(rows[0]), words(c for r in rows[1:] for c in r[:40])))
    return out


def name_words(samples, skip=()):
    """The words that most publishers have in their column names, and that at most as many have below them."""
    names, values = defaultdict(set), defaultdict(set)
    for group, header, below in samples:
        if group not in skip:
            for w in header:
                names[w].add(group)
            for w in below:
                values[w].add(group)
    score = {w: len(g) ** 2 / (len(g) + len(values[w])) for w, g in names.items()
             if len(w) > 1 and len(g) >= max(MIN_PUBLISHERS, len(values[w]))}
    return sorted(score, key=lambda w: (-score[w], w))[:MAX_NAMES]


def pairs(rows):
    """Which rows are of a file whose two copies both have all the rows that they were cut to."""
    titles = {r["id"] for r in rows if r.get("title")}
    full = Counter((r["id"], r["view"], r["limit"]) for r in rows
                   if not r.get("error") and r["rows"] == r["limit"] and r["id"] not in titles)
    return np.array([full[r["id"], r["view"], r["limit"]] == 2 and r["rows"] == r["limit"] for r in rows])


def by_length(cases, answers, truth):
    """{view: {length: [headers, headers missed, data, data read as headers]}}"""
    out = {v: {n: [0, 0, 0, 0] for n in LENGTHS} for v in ("all", "text")}
    for r, a, t in zip(cases, answers, truth, strict=True):
        c = out[r["view"]][r["limit"]]
        c[0 if t else 2] += 1
        c[1 if t else 3] += bool(a) != bool(t)
    return out


def total(counts):
    return sum(c[1] + c[3] for view in counts.values() for c in view.values())


def main():
    samples = read_words()
    groups = np.array([g for g, _, _ in samples])
    folds = [set(groups[test]) for _, test in
             GroupKFold(FOLDS, shuffle=True, random_state=1).split(samples, groups=groups)]
    # A model is measured on publishers that it knows nothing about, so its words can't come from them either.
    lists = [name_words(samples, skip=fold) for fold in folds] + [name_words(samples)]
    paths = [DATA / ("sq-names-%d.txt" % i) for i in range(len(lists))]
    for path, names in zip(paths, lists, strict=True):
        path.write_text("\n".join(names) + "\n")

    rows = run_headerlab("datagov", DATA / "sq-train.jsonl", *LIMITS, "-always", "-features", "sq,names",
                         "-names", ",".join(map(str, paths)))
    rows = [r for r in rows if not r.get("error") and r["base"] != "short"]
    width = FEATURES + NAME_FEATURES * len(lists)
    table = np.memmap(DATA / "sq-train.f32", np.float32, "r").reshape(len(rows), width)
    use = pairs(rows)
    cases = [r for r, u in zip(rows, use, strict=True) if u]
    x = np.array(table[use])
    truth = np.array([r["copy"] == "header" for r in cases])
    fold_of = np.array([next((i for i, f in enumerate(folds) if r["group"] in f), 0) for r in cases])
    files = defaultdict(set)
    for r in cases:
        files[r["group"]].add(r["id"])
    weight = np.array([len(files[r["group"]]) ** -0.5 for r in cases])   # as in train.py
    asks = np.array([r["new"] in DECIDES for r in cases])

    def fit(which, names):
        columns = [*range(FEATURES), *(FEATURES + NAME_FEATURES * names + i for i in range(NAME_FEATURES))]
        model = Trees().fit(x[which][:, columns], truth[which], weight[which] / weight[which].mean())
        return model, columns

    p = np.array([float(r["new"] in ("years", "index")) for r in cases])
    for i in range(FOLDS):
        model, columns = fit(asks & (fold_of != i), i)
        test = asks & (fold_of == i)
        p[test] = model.predict(x[test][:, columns])
    counts = {"sq": by_length(cases, [r["answers"]["sq"] for r in cases], truth),
              "model": by_length(cases, p >= THRESHOLD, truth)}
    for name, c in counts.items():
        print("%-6s %6d errors on Data.gov" % (name, total(c)))

    final, columns = fit(asks, FOLDS)
    path = HERE / "models/sq.json"
    path.write_text(json.dumps(dict(
        name="sq-model", features=["sq", "names"], threshold=THRESHOLD, always=True, keep=KEEP, names=lists[-1],
        **final.export()), separators=(",", ":")) + "\n")
    (HERE / "results/sq-crossval.json").write_text(json.dumps(
        dict(threshold=THRESHOLD, bytes=path.stat().st_size, words=len(lists[-1]), by_length=counts)) + "\n")

    write_check_sample()
    keys = [(r["id"], r["view"], r["copy"], r["limit"]) for r, a in zip(cases, asks, strict=True) if a]
    want = dict(zip(keys, final.predict(x[asks][:, columns]), strict=True))
    got = run_headerlab("datagov-check", DATA / "check.jsonl", *LIMITS, "-models", path)
    off = [abs(want[k] - r["scores"]["sq-model"]) for r in got if r.get("scores")
           and (k := (r["id"], r["view"], r["copy"], r["limit"])) in want]
    if not off or max(off) > 1e-3:
        raise SystemExit("ERROR: headerlab's scores differ from those in training")
    print("headerlab gives the same scores on %d copies, within %.1g" % (len(off), max(off)))


if __name__ == "__main__":
    main()
