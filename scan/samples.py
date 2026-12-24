"""Fills public/data/samples.json with real saved results from engine.check.

    python -m scan.samples --cap 8

The questions and the student answers are typed here. The results never are: a sample enters the file only after a real
run, and only if the verdict is the one it is meant to show.
"""
import argparse
import json

from engine import worker

from . import ask
from .books import BOOKS, ROOT, WORK, blob

OUT = ROOT / "public" / "data" / "samples.json"
OURS = "The student answer is an example we wrote."


def book(b, path, line, note=""):
    # The credit line is the only place the result page has for "who wrote this", so the label goes after the licence.
    return {"title": BOOKS[b]["title"], "url": blob(b, path, line), "license": " ".join(x for x in (BOOKS[b]["licence"] + ".", note, OURS) if x)}


WORKED = "The mistake is in the worked solution. The book's answer box has the right value."
STORY = {"title": "Parenting the Core, a parent's blog, October 2014", "url": "https://parentingthecore.com/2014/10/10/pearsons-apology/",
         "license": "re-created in our own words. The parent reported that the answer key said 78."}

# id, title, subject, question, book answer, student answer, source, verdict it should show
ROWS = [
    ("fourth-grade-546", "The fourth grader who was right", "Grade 4 maths, re-creation",
     "A runner goes 3 miles every day for 26 weeks. How many miles is that in total?",
     "78", "546", STORY, "book_wrong"),
    ("orcca-divide", "A lost division sign", "Order of operations",
     r"Simplify $\left(20-4^2\right)\div(4-6)^3$.", "-32", "-1/2",
     book("orcca", "src/section-order-of-operations.ptx", 583, WORKED), "book_wrong"),
    ("orcca-percent", "30% of 24 dollars", "Percentages",
     "What is 30% of 24.00 dollars? Answer in dollars.", "8", "7.20",
     book("orcca", "src/section-percentages.ptx", 169, WORKED), "book_wrong"),
    ("orcca-solve", "Find the step that slips", "Linear equations", "Solve for $x$ in $5-2x=5x-9$.", "2", "-2", "orcca-0009", "student_wrong"),
    ("orcca-slope", "Both right", "Slope of a line", "A line passes through the points $(-18,14)$ and $(18,-16)$. Find this line's slope.",
     "-5/6", "-30/36", "orcca-0014", "all_agree"),
    ("apex-plate", "The book and the student both slip", "Fluid force",
     "A 2 ft by 2 ft square plate hangs upright in water weighing 62.4 pounds per cubic foot. The force on one side is 1000 pounds. "
     "How deep is the center of the plate, in feet?",
     "4.1", "8.013",
     book("apex", "ptx/sec_fluid_force.ptx", 1641, "The question is in our own words."), "both_wrong"),
    ("missing-figure", "The question needs its picture", "Geometry",
     "Find the area of the shaded region in the figure.", "12", "10",
     {"title": "an example we wrote", "url": "", "license": "with the figure left out on purpose"}, "cant_tell"),
]


# Working we wrote for a student who loses a minus sign. The first wrong step is found by the checker, not typed here.
WORKING = {"orcca-solve": "5 - 2x = 5x - 9\n-2x - 5x = -9 - 5\n-7x = 14\nx = -2"}
SOLVED = {"orcca-solve": [{"name": "x", "calculation": "", "value": "2", "unit": "", "latex": ""}]}


def with_working(x):
    """Add the example's working and the first wrong step our own code finds in it. Uses no AI."""
    work = WORKING.get(x["id"])
    if not work:
        return x
    parts = SOLVED[x["id"]]
    if parts[0]["value"] != x["result"]["proof"]["result"]:
        raise SystemExit("the saved proof of %s has changed" % x["id"])
    step = worker.ask({"op": "step", "text": work, "parts": parts, "question": x["question"]}, 20)
    if not step:
        raise SystemExit("no wrong step found in the working of %s" % x["id"])
    return {**x, "student_work": work, "result": {**x["result"], "first_wrong_step": step}}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--cap", type=int, default=8)
    p.add_argument("--pause", type=float, default=15)
    a = p.parse_args()
    items = {x["id"]: x for x in json.loads((WORK / "items-orcca.json").read_text(encoding="utf-8"))["items"]}
    todo = []
    for i, title, subject, q, key, student, src, want in ROWS:
        if isinstance(src, str):
            src = book("orcca", items[src]["src"], items[src]["line"])
        todo.append({"id": i, "title": title, "subject": subject, "question": q, "context": "", "book_answer": key,
                     "student_answer": student, "source": src, "want": want})
    out, mark = WORK / "samples.jsonl", ask.engine_mark()

    def one(x):
        r = ask.ask(x["question"], x["book_answer"], x["student_answer"], "")
        return {"verdict": r["verdict"], "engine": mark, "asked": [x["question"], x["book_answer"], x["student_answer"]], "result": r}
    ask.go(todo, out, one, a.cap, a.pause)
    have, done = ask.load(out), []
    for x in todo:
        r = have.get(x["id"])
        if not r or r["asked"] != [x["question"], x["book_answer"], x["student_answer"]]:
            print("not run:", x["id"])
        elif r["verdict"] != x["want"]:
            print("left out:", x["id"], "wanted", x["want"], "got", r["verdict"], "|", r["result"]["reason"])
        else:
            done.append(with_working({**{k: v for k, v in x.items() if k != "want"}, "result": r["result"]}))
    OUT.write_text(json.dumps(done, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(len(done), "samples written")


if __name__ == "__main__":
    main()
