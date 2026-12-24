"""Runs extracted exercises through engine.check, a few at a time.

    python -m scan.run orcca --cap 10 --pause 20

Needs work/scan/items-<book>.json from scan.extract. Results go to work/scan/results-<book>.jsonl as they
arrive, so stopping and starting again costs nothing. A "book_wrong" here is only a lead: a person must read the
source and work it out before it can enter findings.json.
"""
import argparse
import json
from collections import Counter

from . import ask
from .books import WORK


def main():
    p = argparse.ArgumentParser()
    p.add_argument("book")
    p.add_argument("--cap", type=int, default=10)
    p.add_argument("--pause", type=float, default=20)
    a = p.parse_args()
    items = json.loads((WORK / ("items-%s.json" % a.book)).read_text(encoding="utf-8"))["items"]
    out, mark = WORK / ("results-%s.jsonl" % a.book), ask.engine_mark()

    def one(x):
        r = ask.ask(x["question"], x["key"], None, x["context"])
        return {"verdict": r["verdict"], "engine": mark, "src": x["src"], "line": x["line"], "question": x["question"],
                "context": x["context"], "key": x["key"], "result": r}
    ask.go(items, out, one, a.cap, a.pause)
    rows = ask.load(out)
    print("%s: %d of %d done %s" % (a.book, len(rows), len(items), dict(Counter(r["verdict"] for r in rows.values()))))
    for r in rows.values():
        if r["verdict"] == "book_wrong":
            print("  read this one:", r["id"], r["src"], r["line"], "| key", r["key"], "| ours", r["result"]["our_answer"])


if __name__ == "__main__":
    main()
