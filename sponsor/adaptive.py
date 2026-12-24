"""Sends our checked questions to Adaption's Adaptive Data and compares the quality score before and after.

    python -m sponsor.adaptive                      dry run: builds the file, prints the plan, sends nothing
    python -m sponsor.adaptive --live               uploads, asks for the credit estimate, stops there
    python -m sponsor.adaptive --live --max-credits 5   also runs, if the estimate is 5 credits or less

--live needs `pip install "adaption>=0.9.0"` and ADAPTION_API_KEY in the environment or .env.
Rows come from mistakes we confirmed against the source, the benchmark keys and saved book-scan results.
The benchmark questions are in this file, so a checker trained on it must be tested on other questions.
"""
import argparse
import json
import os
import time

from scan import ask
from scan.books import ROOT, WORK

OUT = ROOT / "work" / "sponsor"
COLUMNS = {"prompt": "prompt", "completion": "completion"}
PROMPT = "Is this answer key right? Work the question out first.\nQuestion: %s\nKey: %s"
# Rows from books under a non-commercial licence stay out unless asked for.
OPEN = ("orcca",)

# The text on our mistakes page explains what went wrong, which would give the answer away. These ask the plain question.
# A mistake without a line here is not sent.
ASK = {
    "orcca-table-x2": "What is the point on $y=x^2$ at $x=1$?",
    "orcca-order-of-operations": r"Simplify $\left(20-4^2\right)\div(4-6)^3$.",
    "orcca-percent-24": "What is 30% of 24.00 dollars?",
    "orcca-linear-equation": "Solve $16x-2(3x-1)=7$.",
    "orcca-cube-root-equation": r"Solve $3=\sqrt[3]{5-2x}$.",
    "orcca-table-3x2": "What is the point on $y=-3x^2$ at $x=-1$?",
    "orcca-table-x2-minus-3": "Find $y=x^2-3$ at $x=-3,-2,-1,1,2,3$.",
    "orcca-table-line": r"At which points does $y=\frac{5}{3}x-3$ reach $y=-8$, $y=-3$ and $y=7$?",
    "apex-surface-area": "Find the area of the plane $z=2x+2y+2$ over the triangle with corners $(0,0)$, $(1,0)$ and $(0,1)$.",
    "apex-double-polar": r"Integrate $\frac{x-y}{x+y}$ over the part of the unit disc with $0\le\theta\le\frac{\pi}{4}$.",
    "apex-total-distance": "A ball moves with velocity $v(t)=-32t+20$ feet per second. How far does it travel in total from $t=0$ to $t=1$?",
    "apex-sling": "A 3 ft sling turns 4 times a second. How fast does the stone leave it, to one decimal place?",
    "apex-solid-mass": "Find the mass of the solid inside $x^2+y^2=1$, between $z=0$ and $z=-y$, with density $10+x^2+5y-5z$.",
    "apex-triple-fraction": "Find the mass of the solid bounded by $z=0$, $z=2y$ and $y=4-x^2$, with density $y^2$.",
    "apex-fluid-force-depth": "A 2 ft by 2 ft plate hangs upright in water that weighs $62.4$ pounds per cubic foot. How deep is its center when the force on one side is 1000 pounds?",
}


def row(rid, question, key, verdict, answer, context=""):
    q = (context + "\n" + question).strip()
    said = {"right": "The key is right.", "wrong": "The key is wrong."}[verdict]
    return {"id": rid, "prompt": PROMPT % (q, key), "completion": "%s Our answer: %s" % (said, answer)}


def rows(all_books=False, root=ROOT, work=WORK):
    """Rows whose verdict we can stand behind: hand-confirmed findings, and benchmark keys whose truth we know."""
    keep, out = (lambda i: all_books or i.startswith(OPEN)), []
    found = json.loads((root / "public" / "data" / "findings.json").read_text(encoding="utf-8"))
    for f in found["findings"]:
        if keep(f["id"]) and f["id"] in ASK:
            out.append(row("finding-" + f["id"], ASK[f["id"]], f["printed"], "wrong", f["correct"]))
    data = root / "evals" / "data"
    if (data / "set.json").exists():
        truth = json.loads((data / "truth.json").read_text(encoding="utf-8"))
        for x in json.loads((data / "set.json").read_text(encoding="utf-8")):
            if keep(x["id"]):
                t = truth[x["id"]]
                out.append(row("bench-" + x["id"], x["question"], x["key"], "wrong" if t["planted"] else "right", t["printed"], x["context"]))
    for p in sorted(work.glob("results-*.jsonl")):
        for r in ask.load(p).values():
            if keep(r["id"]) and r["verdict"] == "all_agree":
                out.append(row("scan-" + r["id"], r["question"], r["key"], "right", r["key"], r["context"]))
    seen, uniq = set(), []
    for r in out:
        if r["prompt"] not in seen:
            seen.add(r["prompt"])
            uniq.append(r)
    return uniq


def wait_rows(client, dataset_id, sleep=time.sleep, tries=60):
    for _ in range(tries):
        s = client.datasets.get_status(dataset_id)
        if s.status == "failed":
            raise SystemExit("Upload failed: %s" % (s.error_data.message if s.error_data else "no reason given"))
        if s.row_count is not None:
            return s.row_count
        sleep(2)
    raise SystemExit("The upload was not ready after %d checks." % tries)


def wait_quality(client, dataset_id, sleep=time.sleep, tries=120):
    for _ in range(tries):
        e = client.datasets.get_evaluation(dataset_id)
        if e.status in ("succeeded", "failed", "skipped"):
            return e
        sleep(5)
    return None


def live(client, path, n, max_credits, out=OUT, sleep=time.sleep):
    did = client.datasets.upload_file(str(path)).dataset_id
    print("uploaded as", did, "with", wait_rows(client, did, sleep), "rows")
    settings = {"column_mapping": COLUMNS, "job_specification": {"max_rows": n},
                # Rewording could change the numbers in an exact maths question, so it stays off.
                "recipe_specification": {"recipes": {"deduplication": True, "prompt_rephrase": False, "reasoning_traces": True}}}
    cost = client.datasets.adapt(did, estimate=True, **settings).estimated_credits_consumed
    print("estimated cost:", cost, "credits")
    if max_credits is None:
        print("stopped before the run. Pass --max-credits to allow it.")
        return None
    if cost is None or cost > max_credits:
        print("stopped: the estimate is missing or above your limit of", max_credits)
        return None
    run = client.datasets.adapt(did, **settings)
    print("run", run.run_id)
    done = client.datasets.wait_for_completion(did, timeout=3600)
    if done.status != "succeeded":
        raise SystemExit("The run ended as %s." % done.status)
    client.datasets.download(did, file_format="jsonl").write_to_file(str(out / "adapted.jsonl"))
    e = wait_quality(client, did, sleep)
    q = getattr(e, "quality", None) if e else None
    report = {"dataset_id": did, "run_id": run.run_id, "rows": n, "estimated_credits": cost,
              "evaluation": e.status if e else "not finished", "quality": q.model_dump(exclude_none=True) if q else None}
    (out / "report.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    if q:
        print("quality before %s, after %s (their score, out of 10)" % (q.score_before, q.score_after))
    else:
        print("no quality score came back:", report["evaluation"])
    return report


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--live", action="store_true")
    p.add_argument("--max-credits", type=float)
    p.add_argument("--all-books", action="store_true", help="also send rows from the non-commercial books")
    a = p.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    data, path = rows(a.all_books), OUT / "answer-keys.jsonl"
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in data), encoding="utf-8")
    wrong = sum("The key is wrong." in r["completion"] for r in data)
    print("%d rows written to %s: %d wrong keys, %d right keys" % (len(data), path.relative_to(ROOT), wrong, len(data) - wrong))
    if not a.live:
        print("DRY RUN. Nothing was sent and no quality score exists yet.")
        print("A live run would: upload, estimate credits, run up to %d rows, download, read the quality score before and after." % len(data))
        return
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    if not os.environ.get("ADAPTION_API_KEY"):
        raise SystemExit("ADAPTION_API_KEY is empty. Nothing was sent.")
    try:
        from adaption import Adaption
    except ImportError:
        raise SystemExit('Install it first: pip install "adaption>=0.9.0". Nothing was sent.')
    live(Adaption(), path, len(data), a.max_credits)


if __name__ == "__main__":
    main()
