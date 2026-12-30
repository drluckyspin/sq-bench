"""Run every candidate on every dataset, and write the results.

    python experiments/evaluate.py run      # run the candidates. Needs `train.py` first.
    python experiments/evaluate.py unread   # GitTables files that candidates disagree on and nobody has read
    python experiments/evaluate.py report   # write results/results.json and results/tables.md

GitTables doesn't say which files have a header, so people (or an AI) have to read them. That's done for a
random 300, and for every file that the candidates disagree on. `unread` doesn't show who said what.
"""
import csv
import gzip
import itertools
import json
import sys
from collections import Counter

import embeddings
import numpy as np
from train import CANDIDATES, DATA, HERE, run_headerlab

LABELS = HERE / "samples/gittables-labels.csv"
RESULTS = HERE / "results"
RANDOM = 300
RULES = ["sq", "repeat-fill", "repeat-words", "commas", "money", "years", "index", "rules"]
MODELS = list(CANDIDATES)
DATASETS = {
    "wiki": [],
    # Every Wiki file starts with the columns label and description, which would be too easy.
    "wiki-hidden": ["-hide", "label,description"],
    "gittables": [],
}
BOOTSTRAPS = 10000


def run():
    for name, flags in DATASETS.items():
        run_dataset(name, flags)


def run_dataset(name, flags):
    in_go = [m for m in MODELS if not m.startswith("minilm")]
    paths = ",".join(str(HERE / "models" / (m + ".json")) for m in in_go)
    top = ["-top"] if name == "gittables" else []   # MiniLM is too slow for all of Wiki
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
    print("%s: ran %d candidates on %d copies" % (name, len(RULES) + len(MODELS), len(rows)), flush=True)


def answers(name):
    with open(DATA / (name + "-answers.jsonl")) as fh:
        return [json.loads(line) for line in fh]


def read_labels():
    if not LABELS.exists():
        return {}
    with open(LABELS, newline="") as fh:
        return {r["id"]: r["label"] for r in csv.DictReader(fh)}


def usable_files():
    """GitTables files, in their random order, that sq can read, and that don't start with a title."""
    bad = {r["id"] for r in answers("gittables") if r.get("error") or r.get("title")}
    return [r for r in answers("gittables") if r["copy"] == "header" and r["id"] not in bad]


def to_read(files):
    ids = [r["id"] for r in files[:RANDOM]]
    ids += [r["id"] for r in files[RANDOM:] if len({r["answers"][c] for c in RULES + MODELS}) > 1]
    return ids


def unread():
    labels = read_labels()
    ids = [i for i in to_read(usable_files()) if i not in labels]
    show(ids)
    print("%d files to read. Add them to %s as header, data or unclear." % (len(ids), LABELS.name))


def show(ids):
    wanted = set(ids)
    text = {}
    with gzip.open(DATA / "gittables.jsonl.gz", "rt", encoding="utf-8") as fh:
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
        sys.exit("ERROR: %d files haven't been read. Run `evaluate.py unread`." % len(missing))
    names = RULES + MODELS
    cut = {r["id"]: r for r in answers("gittables") if r["copy"] == "data"}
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
    best = names.index("rules")
    fewer = 1 - draws / draws[:, [best]]
    copies = Counter(labels[r["id"]] for r in random300)
    missed = np.array([[r["id"] in differs and labels[r["id"]] == "header" and wrong(r, n) for n in names]
                       for r in files]).sum(0)
    return dict(
        files=len(files), unclear=len(unclear), differ=len(differs),
        random={k: copies[k] for k in ("header", "data")},
        shared_errors_in_random=int(shared.sum()),
        shared_errors_estimate=round(shared.mean() * len(files), 1),
        candidates={n: dict(
            stripped_read_as_header=int(stripped[:, i].sum()),
            headers_missed=int(missed[i]), data_read_as_header=int(native[:, i].sum() - missed[i]),
            errors_estimate=round(total[i], 1), percent_wrong=round(100 * total[i] / (2 * len(files)), 2),
            wrong_in_random=int(sum(wrong(r, n) for r in random300)),
            fewer_errors_than_rules=[round(100 * v, 1) for v in
                                     (1 - total[i] / total[best], *np.percentile(fewer[:, i], [2.5, 97.5]))],
        ) for i, n in enumerate(names)})


def report():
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
    g = out["gittables"]
    lines += ["## GitTables", "",
              "%s files, each as it is and without its first three rows. Candidates disagree on %s of the "
              "files as they are, and each of those was read."
              % (format(g["files"], ","), format(g["differ"], ",")),
              "",
              "| Candidate | Headers missed | Data read as header | Same, first rows removed "
              "| Wrong | Fewer errors than `rules` (95% interval) |", "|---|---|---|---|---|---|"]
    for n, c in g["candidates"].items():
        lines.append("| %s | %d | %d | %d | %.2f%% | %.0f%% (%.0f to %.0f) |" % (
            n, c["headers_missed"], c["data_read_as_header"], c["stripped_read_as_header"],
            c["percent_wrong"], *c["fewer_errors_than_rules"]))
    lines += ["",
              "\"Wrong\" adds an estimate of the mistakes that all candidates share: %d in the random %d "
              "files that were read, so about %.0f in all."
              % (g["shared_errors_in_random"], sum(g["random"].values()), g["shared_errors_estimate"]), ""]
    return "\n".join(lines)


if __name__ == "__main__":
    commands = dict(run=run, unread=unread, report=report)
    if len(sys.argv) < 2 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    commands[sys.argv[1]]()
