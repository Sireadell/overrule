"""Runs the blind set. It never opens truth.json.

    python -m evals.run ours
    python -m evals.run baseline

Every answer is saved as it arrives in evals/data/<who>.jsonl. Run again to carry on.
A question the free limits cut short is not saved, so it is asked again on the next run.
"""
import argparse
import json
import time

from engine import solvers
from scan import ask

from . import plan
from .build import DATA


def ours(x):
    r = ask.ask(x["question"], x["key"], None, x["context"])
    said = {"all_agree": "right", "book_wrong": "wrong", "both_wrong": "wrong"}.get(r["verdict"], "unsure")
    return {"said": said, "verdict": r["verdict"], "engine": ask.engine_mark(), "our_answer": r["our_answer"],
            "comparison": r["comparisons"]["book"], "proof": bool(r["proof"]), "reason": r["reason"], "ms": r["ms"]}


SHAPE = {"type": "OBJECT", "properties": {"work": {"type": "STRING"}, "my_answer": {"type": "STRING"},
                                          "verdict": {"type": "STRING", "enum": ["right", "wrong", "unsure"]}},
         "required": ["work", "my_answer", "verdict"], "propertyOrdering": ["work", "my_answer", "verdict"]}


def baseline(x, tries=3, wait=45):
    user = json.dumps({"context": x["context"], "question": x["question"], "key": x["key"]}, ensure_ascii=False)
    url, body = solvers._request(plan.BASELINE_MODEL, plan.BASELINE_PROMPT, user, None, None, SHAPE)
    body["generationConfig"]["thinkingConfig"]["thinkingLevel"] = plan.BASELINE_THINKING
    for n in range(tries):
        if n:
            time.sleep(wait * n)
        t = time.monotonic()
        try:
            status, _, data = solvers.post(url, {"x-goog-api-key": solvers.os.environ.get("GEMINI_API_KEY", "")}, body, 170)
        except solvers.httpx.HTTPError:
            continue
        if status != 200:
            continue
        try:
            d = solvers.first_object(solvers._reply_text(plan.BASELINE_MODEL, data))
        except solvers.SolverError:
            continue
        said = str(d.get("verdict", "")).strip().lower()
        if said in ("right", "wrong", "unsure"):
            return {"said": said, "verdict": said, "my_answer": str(d.get("my_answer", ""))[:300], "ms": int((time.monotonic() - t) * 1000)}
    raise ask.Outage("no usable reply after %d tries" % tries)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("who", choices=["ours", "baseline"])
    p.add_argument("--cap", type=int, default=40)
    p.add_argument("--pause", type=float, default=45)
    a = p.parse_args()
    rows = json.loads((DATA / "set.json").read_text(encoding="utf-8"))
    ask.go(rows, DATA / (a.who + ".jsonl"), ours if a.who == "ours" else baseline, a.cap, a.pause, stop_after=6)
    print("%d of %d saved" % (len(ask.load(DATA / (a.who + ".jsonl"))), len(rows)))


if __name__ == "__main__":
    main()
