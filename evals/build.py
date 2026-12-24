"""Makes the blind test set.

    python -m evals.build

evals/data/set.json is all the runner sees. evals/data/truth.json says which keys we altered, and only evals/score.py
opens it. Same seed and same extracted exercises give the same files.
"""
import json
import random
import re

from scan.books import BOOKS, ROOT, WORK, blob

from .plan import MAX_KEY, MIX, SEED

DATA = ROOT / "evals" / "data"
OPEN = re.compile(r"\b(any (two|three)|list any|give (an?|any)|compare to)\b", re.I)     # many right answers, or a choice of method
NUMBER = re.compile(r"(?<![\w^_{.])\d+(?![\w.])")


def alter(key, rnd):
    """Change one whole number in the key. Returns None when there is no number that is safe to change."""
    spots = list(NUMBER.finditer(key))
    if not spots:
        return None
    m = rnd.choice(spots)
    n = int(m[0])
    return key[:m.start()] + str(rnd.choice([n + 1, n + 2, n * 2 if n > 1 else n + 3])) + key[m.end():]


def squash(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def main():
    old = json.loads((ROOT / "work" / "trial" / "set.json").read_text(encoding="utf-8"))
    used = {(x["src"], x["label"]) for x in old if x["label"]}
    seen = {squash(x["q"]) for x in old}
    rnd, rows, truth = random.Random(SEED), [], {}
    for book, want in MIX.items():
        pool = [x for x in json.loads((WORK / ("items-%s.json" % book)).read_text(encoding="utf-8"))["items"]
                if len(x["key"]) <= MAX_KEY and NUMBER.search(x["key"])
                and "approx" not in x["key"] and not OPEN.search(x["context"] + " " + x["question"] + " " + x["key"])
                and (x["src"].split("/")[-1], x["label"]) not in used and squash(x["question"]) not in seen]
        print("%s: %d questions could be picked, %d wanted" % (book, len(pool), want))
        rnd.shuffle(pool)
        for n, x in enumerate(pool[:want]):
            planted = n % 2 == 0
            shown = alter(x["key"], rnd) if planted else x["key"]
            rows.append({"id": x["id"], "context": x["context"], "question": x["question"], "key": shown,
                         "source": {"title": BOOKS[book]["title"], "url": blob(book, x["src"], x["line"]), "license": BOOKS[book]["licence"]}})
            truth[x["id"]] = {"planted": planted, "printed": x["key"]}
    rnd.shuffle(rows)
    DATA.mkdir(parents=True, exist_ok=True)
    for name, d in (("set", rows), ("truth", truth)):
        (DATA / (name + ".json")).write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(len(rows), "questions,", sum(t["planted"] for t in truth.values()), "altered")


if __name__ == "__main__":
    main()
