"""One careful way to run engine.check, shared by the book scan, the benchmark and the samples.

A free limit or a lost connection is an outage, never a result. We wait, retry, and stop after a few in a row.
"""
import hashlib
import json
import time

from .books import ROOT


class Outage(Exception):
    pass


def engine_mark():
    """Which engine gave these results: its cache version and a short hash of its files."""
    from engine import solvers
    h = hashlib.sha256()
    for p in sorted((ROOT / "engine").glob("*.py")):
        h.update(p.read_bytes().replace(b"\r\n", b"\n"))
    return "v%s-%s" % (solvers.VERSION, h.hexdigest()[:10])


def ask(question, book_answer, student_answer=None, context="", tries=3, wait=45, check=None, sleep=time.sleep):
    import engine
    check = check or engine.check
    for n in range(tries):
        if n:
            sleep(wait * n)
        try:
            r = check(question, book_answer, student_answer, context)
        except (engine.Upstream, engine.TooSlow):
            continue
        if r["reason"].startswith("Only one of our two solvers finished"):
            continue
        return r
    raise Outage("no complete answer after %d tries" % tries)


def load(path):
    """Saved rows by id. A line cut off by a crash is dropped and asked again."""
    rows = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                x = json.loads(line)
            except ValueError:
                continue
            rows[x["id"]] = x
    return rows


def save(path, row):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def go(todo, path, one, cap, pause, sleep=time.sleep, stop_after=3):
    """Run `one` on each item not yet saved, at most `cap` of them. Returns how many were added."""
    have, added, bad = load(path), 0, 0
    for x in todo:
        if x["id"] in have:
            continue
        if added >= cap:
            break
        try:
            row = one(x)
        except Outage as e:
            bad += 1
            print(x["id"], "outage:", e, flush=True)
            if bad >= stop_after:
                print("stopped after %d outages in a row, run again later" % bad, flush=True)
                break
            continue
        bad = 0
        save(path, {"id": x["id"], **row})
        added += 1
        print(x["id"], row.get("verdict"), flush=True)
        sleep(pause)
    return added
