"""Scores the saved answers and writes public/data/benchmark.json.

    python -m evals.score

Counts only questions both checkers answered, so the two columns are about the same questions. With nothing saved it
writes n = 0, which the page shows as "not measured yet".
"""
import datetime
import json
from collections import Counter

from scan import ask
from scan.books import ROOT

from . import plan
from .build import DATA

OUT = ROOT / "public" / "data" / "benchmark.json"
NAMES = {True: {"wrong": "caught", "right": "missed", "unsure": "cant_tell_planted"},
         False: {"wrong": "false_blame", "right": "passed", "unsure": "cant_tell_clean"}}


def count(ids, truth, said):
    c = Counter(NAMES[truth[i]["planted"]][said[i]["said"]] for i in ids)
    return {k: c[k] for k in ("caught", "missed", "cant_tell_planted", "false_blame", "passed", "cant_tell_clean")}


def score(rows, truth, ours, base, real):
    both = [x["id"] for x in rows if x["id"] in ours and x["id"] in base]
    ids = [i for i in both if i not in real]
    planted = sum(truth[i]["planted"] for i in ids)
    d = {"n": len(ids), "planted": planted, "clean": len(ids) - planted, **count(ids, truth, ours)}
    d["baseline"] = {"name": plan.BASELINE_NAME, **count(ids, truth, base)}
    found = [i for i in both if i in real]
    d["real_book_errors"] = {"n": len(found), "ours_caught": sum(ours[i]["said"] == "wrong" for i in found),
                             "baseline_caught": sum(base[i]["said"] == "wrong" for i in found),
                             "items": [{"id": i, "why": real[i]} for i in found]}
    return d


def notes(d, wanted, ours):
    b, r = d["baseline"], d["real_book_errors"]
    marks = sorted({x["engine"] for x in ours.values()})
    n = ["We changed one number in %d of the %d answer keys with a script (seed %d). Neither checker was told which." % (d["planted"], d["n"], plan.SEED),
         "The questions come from three open textbooks: ORCCA, APEX Calculus and Discrete Mathematics: An Open Introduction. "
         "Questions that need a figure were left out, and so were open-ended ones and keys longer than %d characters." % plan.MAX_KEY,
         "The single AI is %s with thinking set to %s. It saw the question and the key together and was asked once. We chose it and wrote its "
         "instructions before the first benchmark call." % (plan.BASELINE_MODEL, plan.BASELINE_THINKING),
         "Wrong keys we failed to flag: %d called right and %d can't tell, out of %d. The single AI: %d and %d."
         % (d["missed"], d["cant_tell_planted"], d["planted"], b["missed"], b["cant_tell_planted"]),
         "Keys we left alone but called wrong: %d for us, %d for the single AI, out of %d." % (d["false_blame"], b["false_blame"], d["clean"])]
    if r["n"]:
        n.append("%d of the keys we left alone turned out to be real mistakes in the book. We counted them apart: we flagged %d, the single AI %d."
                 % (r["n"], r["ours_caught"], r["baseline_caught"]))
    else:
        n.append("None of the keys we left alone has turned out to be a real mistake in the book. We only read the source again where a checker disagreed with the key.")
    if d["n"] + r["n"] < wanted:
        n.append("We planned %d questions and have answers from both checkers for %d. The others were cut short, mostly by the free AI limits. "
                 "Questions our first two solvers disagree on need a third, so they are more likely to be among the missing." % (wanted, d["n"] + r["n"]))
    if len(marks) > 1:
        n.append("Our checker changed during the run (%s)." % ", ".join(marks))
    return n + plan.CHANGES + ["With this few questions, a gap of one or two answers means little."]


def main():
    rows = json.loads((DATA / "set.json").read_text(encoding="utf-8"))
    truth = json.loads((DATA / "truth.json").read_text(encoding="utf-8"))
    ours, base = ask.load(DATA / "ours.jsonl"), ask.load(DATA / "baseline.jsonl")
    d = score(rows, truth, ours, base, plan.REAL_BOOK_ERRORS)
    if d["n"] == 0:
        d["notes"] = []
    else:
        d["notes"] = notes(d, len(rows), {i: ours[i] for i in ours if i in base})
    d = {"date": datetime.date.today().isoformat(), **d}
    OUT.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in d.items() if k != "notes"}, indent=1))
    for i, x in ((x["id"], x) for x in rows):
        for who, s in (("ours", ours), ("single AI", base)):
            if i in s and NAMES[truth[i]["planted"]][s[i]["said"]] in ("missed", "false_blame"):
                print("look:", who, NAMES[truth[i]["planted"]][s[i]["said"]], i, "| shown", x["key"], "| printed", truth[i]["printed"],
                      "| answered", s[i].get("our_answer") or s[i].get("my_answer"))


if __name__ == "__main__":
    main()
