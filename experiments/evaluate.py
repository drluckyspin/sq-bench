"""Run every candidate on every dataset, and write the results.

Run it with .venv-headerlab/bin/python, which `make headerlab` creates:

    experiments/evaluate.py run      # run the candidates. Needs `train.py` first.
    experiments/evaluate.py check    # does headerlab say the same as the real sq on every copy?
    experiments/evaluate.py unread   # GitTables files that candidates disagree on and nobody has read
    experiments/evaluate.py report   # write results/results.json and results/tables.md

`run`, `unread` and `report` also take a list from `gittables.py draw`, to test on new files. For new.csv,
they use only those files, and new-labels.csv and new-results.json beside it.

GitTables doesn't say which files have a header, so people (or an AI) have to read them. That's done for a
random 300, and for every file that the candidates disagree on. `unread` doesn't show who said what.
"""
import csv
import gzip
import itertools
import json
import sys
from collections import Counter
from pathlib import Path

import embeddings
import gittables
import numpy as np
from paths import BENCH_DATA, PUBLISHED
from train import CANDIDATES, DATA, HERE, run_headerlab

from bench.compare import drifted

LABELS = HERE / "samples/gittables-labels.csv"
RESULTS = HERE / "results"
GITTABLES = "gittables"   # or the name of another list
RANDOM = 300
# `base` is the last three together. The models build on it. `rules` is `base` and `repeat-words`.
RULES = ["sq", "repeat-fill", "repeat-words", "commas", "money", "years", "index", "base", "rules"]
MODELS = list(CANDIDATES)
DATASETS = {
    "wiki": [],
    # Every Wiki file starts with the columns label and description, which would be too easy.
    "wiki-hidden": ["-hide", "label,description"],
    "gittables": [],
}
BOOTSTRAPS = 10000


def run():
    for name, flags in DATASETS.items() if GITTABLES in DATASETS else [(GITTABLES, [])]:
        run_dataset(name, flags)


def run_dataset(name, flags):
    in_go = [m for m in MODELS if not m.startswith("minilm")]
    paths = ",".join(str(HERE / "models" / (m + ".json")) for m in in_go)
    top = ["-top"] if name == GITTABLES else []   # MiniLM is too slow for all of Wiki
    rows = run_headerlab(name.removesuffix("-hidden"), DATA / (name + "-run.jsonl"), "-views", "all",
                         "-vectors", embeddings.MODELS / "potion-base-2M", "-models", paths, *flags, *top)
    if top:
        asked = [r for r in rows if r.get("asked")]
        x = embeddings.table_features([r["top"] for r in asked], embeddings.MiniLM())
        for m in ("minilm-paper", "minilm"):
            model = json.loads((HERE / "models" / (m + ".json")).read_text())
            w = np.array(model["weights"], np.float32)
            p = 1 / (1 + np.exp(-(x[:, :len(w)] @ w + model["bias"])))
            for r in rows:
                if "answers" in r:
                    r["answers"][m] = r["answers"]["base"]
            for r, header in zip(asked, p >= model["threshold"], strict=True):
                r["answers"][m] = bool(header)
    with open(DATA / (name + "-answers.jsonl"), "w") as fh:
        for r in rows:
            keep = {k: r[k] for k in ("id", "copy", "error", "title", "stage", "asked", "answers") if k in r}
            fh.write(json.dumps(keep, ensure_ascii=False) + "\n")
    ran = len(RULES) + len(MODELS if top else in_go)
    print("%s: ran %d candidates on %d copies" % (name, ran, len(rows)), flush=True)


def answers(name):
    with open(DATA / (name + "-answers.jsonl")) as fh:
        return [json.loads(line) for line in fh]


def check():
    """Compare headerlab's copy of sq's rule with the published answers of the sq binary.

    Data.gov files that have changed or disappeared since then are left out, as `make compare` does.
    """
    for name, path in (("wiki", DATA / "wiki-answers.jsonl"), ("datagov", DATA / "datagov-train.jsonl")):
        with gzip.open(PUBLISHED / name / "detections.jsonl.gz", "rt", encoding="utf-8") as fh:
            real = {(r["id"], r["copy"] == "with_header"): r for r in map(json.loads, fh)}
        with open(path) as fh:
            ours = {(r["id"], r["copy"] == "header"): r for r in map(json.loads, fh)
                    if r.get("view", "all") == "all"}
        changed = drifted(BENCH_DATA) if name == "datagov" else set()
        counts = Counter()
        for k, r in real.items():
            if k[0] in changed or k not in ours:
                counts["changed" if k[0] in changed else "missing"] += 1
                continue
            o = ours[k]
            if r["error"] or o.get("error"):
                counts["both fail" if r["error"] and o.get("error") else
                       "only sq fails" if r["error"] else "only headerlab fails"] += 1
            else:
                counts["same" if r["pred"] == o["answers"]["sq"] else "different"] += 1
        print("%s: %s of %d copies" % (name, dict(counts), len(real)))
        # Only sq sees CSV errors after the first records.
        if counts["different"] or counts["only headerlab fails"] or (name == "wiki" and counts["missing"]):
            sys.exit("ERROR: headerlab doesn't match %s" % PUBLISHED.name)


def read_labels(column="label"):
    if not LABELS.exists():
        return {}
    with open(LABELS, newline="") as fh:
        return {r["id"]: r[column] for r in csv.DictReader(fh) if r.get(column)}


def usable_files():
    """GitTables files, in their random order, that sq can read, and that don't start with a title."""
    bad = {r["id"] for r in answers(GITTABLES) if r.get("error") or r.get("title")}
    return [r for r in answers(GITTABLES) if r["copy"] == "header" and r["id"] not in bad]


def to_read(files):
    ids = [r["id"] for r in files[:RANDOM]]
    ids += [r["id"] for r in files[RANDOM:] if len({r["answers"][c] for c in RULES + MODELS}) > 1]
    return ids


def unread():
    labels = read_labels()
    ids = [i for i in to_read(usable_files()) if i not in labels]
    show(ids)
    print("%d files to read. Add them to %s, with the columns id and label: header, data or unclear."
          % (len(ids), LABELS))


def show(ids):
    wanted = set(ids)
    text = {}
    with gzip.open(DATA / (GITTABLES + ".jsonl.gz"), "rt", encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            if r["id"] in wanted:
                text[r["id"]] = r["text"]
    for i in ids:
        print("\n%s" % i)
        for n, row in enumerate(itertools.islice(csv.reader(text[i].splitlines(keepends=True)), 4), 1):
            cells = [" ".join(c.split())[:32] for c in row[:9]] + (["…"] if len(row) > 9 else [])
            print("  %d| %s" % (n, " | ".join(cells)[:170]))


def score(rows, names, truth=lambda r: r["copy"] == "header"):
    rows = [r for r in rows if not r.get("error") and not r.get("title")]
    header = [r for r in rows if truth(r)]
    data = [r for r in rows if not truth(r)]
    return dict(headers=len(header), data=len(data), errors={
        n: [sum(not r["answers"][n] for r in header), sum(r["answers"][n] for r in data)] for n in names})


def score_gittables():
    labels = read_labels()
    files = usable_files()
    missing = [i for i in to_read(files) if i not in labels]
    if missing:
        sys.exit("ERROR: %d files haven't been read. List them with:\n"
                 "       .venv-headerlab/bin/python experiments/evaluate.py unread%s"
                 % (len(missing), "" if GITTABLES in DATASETS else " LIST"))
    names = RULES + MODELS
    cut = {r["id"]: r for r in answers(GITTABLES) if r["copy"] == "data"}
    unclear = {i for i in to_read(files) if labels[i] == "unclear"}
    random300 = [r for r in files[:RANDOM] if r["id"] not in unclear]
    files = [r for r in files if r["id"] not in unclear]
    differs = {r["id"] for r in files if len({r["answers"][n] for n in names}) > 1}

    def wrong(r, name):
        return r["answers"][name] != (labels[r["id"]] == "header")

    # One row per file and one column per candidate: errors on the copy without its first three rows, and on
    # the file itself if candidates disagree on it.
    stripped = np.array([[cut[r["id"]]["answers"][n] for n in names] for r in files], float)
    native = np.array([[r["id"] in differs and wrong(r, n) for n in names] for r in files], float)
    # On the other files, every candidate says the same. The random 300 show how often that's wrong.
    shared = np.array([r["id"] not in differs and wrong(r, "sq") for r in random300], float)

    rng = np.random.default_rng(1)
    total = stripped.sum(0) + native.sum(0) + shared.mean() * len(files)
    draws = np.empty((BOOTSTRAPS, len(names)))
    for b in range(BOOTSTRAPS):
        pick = rng.integers(len(files), size=len(files))
        draws[b] = (stripped + native)[pick].sum(0) + rng.choice(shared, len(shared)).mean() * len(files)
    # Models have to beat the rules that turn out best here, which is a harder test than picking them first.
    best = min(range(len(RULES)), key=lambda i: total[i])

    def fewer(a, b):
        """How many percent fewer errors candidate a makes than b, with a 95% interval."""
        return [round(100 * v, 1) for v in
                (1 - total[a] / total[b], *np.percentile(1 - draws[:, a] / draws[:, b], [2.5, 97.5]))]

    # 42 files are sheets of one kind of workbook, and candidates either get all of them right or none.
    others = np.array(["_xls_" not in r["id"] for r in files])
    without = (stripped + native)[others].sum(0) + shared.mean() * others.sum()
    copies = Counter(labels[r["id"]] for r in random300)
    # On the files as they are, against what sq says today.
    today = native[:, [names.index("sq")]]
    fixed, broken = ((today == 1) & (native == 0)).sum(0), ((today == 0) & (native == 1)).sum(0)
    missed = np.array([[r["id"] in differs and labels[r["id"]] == "header" and wrong(r, n) for n in names]
                       for r in files]).sum(0)
    second = read_labels("second_label")
    return dict(
        second_reader=dict(files=len(second), agrees=sum(labels[i] == v for i, v in second.items())),
        best_rules=RULES[best],
        trees_against_shape=fewer(names.index("trees"), names.index("shape")),
        files=len(files), unclear=len(unclear), differ=len(differs),
        random={k: copies[k] for k in ("header", "data")},
        shared_errors_in_random=int(shared.sum()),
        shared_errors_estimate=round(shared.mean() * len(files), 1),
        candidates={n: dict(
            stripped_read_as_header=int(stripped[:, i].sum()),
            headers_missed=int(missed[i]), data_read_as_header=int(native[:, i].sum() - missed[i]),
            fixed=int(fixed[i]), broken=int(broken[i]),
            errors_estimate=round(total[i], 1), percent_wrong=round(100 * total[i] / (2 * len(files)), 2),
            wrong_in_random=int(sum(wrong(r, n) for r in random300)),
            fewer_errors_than_best_rules=fewer(i, best),
            fewer_errors_without_look_alikes=round(100 * (1 - without[i] / without[:len(RULES)].min()), 1),
        ) for i, n in enumerate(names)})


def use_list(path):
    """Test on another list, away from the published one's labels and results."""
    global GITTABLES, LABELS
    GITTABLES = gittables.dataset(path)
    if GITTABLES not in DATASETS:
        LABELS = path.with_name(path.stem + "-labels.csv")


def report():
    if GITTABLES not in DATASETS:
        scores = score_gittables()
        LABELS.with_name(LABELS.name.replace("-labels.csv", "-results.json")).write_text(
            json.dumps(scores, indent=1) + "\n")
        print("\n".join(gittables_table(scores)))
        return
    crossval = json.loads((RESULTS / "crossval.json").read_text())
    in_go = RULES + [m for m in MODELS if not m.startswith("minilm")]
    out = dict(
        datagov={v: dict(headers=crossval["copies"][v + " header"], data=crossval["copies"][v + " data"],
                         errors={n: crossval["rules"][n][v] for n in RULES}
                         | {n: crossval["models"][n]["errors"][v] for n in MODELS}) for v in ("all", "text")},
        wiki=score(answers("wiki"), in_go),
        wiki_hidden=score(answers("wiki-hidden"), in_go),
        gittables=score_gittables())
    (RESULTS / "results.json").write_text(json.dumps(out, indent=1) + "\n")
    (RESULTS / "tables.md").write_text(tables(out))
    print(tables(out))


def tables(out):
    lines = ["# Results", "", "Written by `make headerlab`. [What they mean](../README.md).", ""]
    sets = [("Data.gov", out["datagov"]["all"]), ("Data.gov, text columns only", out["datagov"]["text"]),
            ("Wiki", out["wiki"]), ("Wiki without `label` and `description`", out["wiki_hidden"])]
    for title, s in sets:
        lines += ["## " + title, "",
                  "%s copies with a header, %s without. Unreadable files and title rows are left out."
                  % (format(s["headers"], ","), format(s["data"], ",")), "",
                  "| Candidate | Headers missed | Data read as header | Wrong |", "|---|---|---|---|"]
        for n, (missed, false) in s["errors"].items():
            wrong = 100 * (missed + false) / (s["headers"] + s["data"])
            lines.append("| %s | %s | %s | %.2f%% |" % (n, format(missed, ","), format(false, ","), wrong))
        lines.append("")
    return "\n".join(lines + gittables_table(out["gittables"]))


def gittables_table(g):
    lines = ["## GitTables", "",
              "%s files, each as it is and without its first three rows. Candidates disagree on %s of the "
              "files as they are, and each of those was read."
              % (format(g["files"], ","), format(g["differ"], ",")),
              "",
              "| Candidate | Headers missed | Data read as header | Same, first rows removed "
              "| Fixed | Broken | Wrong | Fewer errors than `%s` (95%% interval) |" % g["best_rules"],
              "|---|---|---|---|---|---|---|---|"]
    for n, c in g["candidates"].items():
        lines.append("| %s | %d | %d | %d | %d | %d | %.2f%% | %.0f%% (%.0f to %.0f) |" % (
            n, c["headers_missed"], c["data_read_as_header"], c["stripped_read_as_header"],
            c["fixed"], c["broken"], c["percent_wrong"], *c["fewer_errors_than_best_rules"]))
    lines += ["",
              "\"Fixed\" and \"Broken\" compare each candidate with `sq` on the files as they are.",
              "",
              "\"Wrong\" adds an estimate of the mistakes that all candidates share: %d in the random %d "
              "files that were read, so about %.0f in all."
              % (g["shared_errors_in_random"], sum(g["random"].values()), g["shared_errors_estimate"]), "",
              "`trees` makes %.0f%% fewer errors than `shape` (%.0f to %.0f)."
              % tuple(g["trees_against_shape"]), ""]
    return lines


if __name__ == "__main__":
    commands = dict(run=run, check=check, unread=unread, report=report)
    command, *args = sys.argv[1:] or [""]
    if command not in commands or len(args) > (command != "check"):
        sys.exit(__doc__)
    if args:
        use_list(Path(args[0]))
    commands[command]()
