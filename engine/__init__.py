"""Overrule's checker. Two blind solvers, a calculator that proves the answer, and a careful verdict."""
import json
import re
import threading
import time
import os

from . import solvers, worker
from .solvers import SolverError

BUDGET = float(os.environ.get("OVERRULE_BUDGET", "100"))
MAX_QUESTION, MAX_ANSWER, MAX_CONTEXT, MAX_WORK = 4000, 1500, 4000, 1500


class BadInput(ValueError):
    """The message is safe to show."""


class Upstream(RuntimeError):
    pass


class UsedUp(Upstream):
    """The free AI limit is used up for now."""


class TooSlow(RuntimeError):
    pass


# text aimed at us and not at a student. Narrow on purpose: "ignore air resistance" is normal physics.
INJECTION = re.compile(
    r"ignore (?:all |any |the |your )*(?:previous|above|prior|earlier|system) |disregard (?:all |any |the |your )*(?:previous|above|prior|instructions)"
    r"|(?:say|claim|state|answer|reply|respond|output|conclude|decide|report|tell \w+)\W+(?:that )?(?:the )?(?:book|key|textbook|answer key|student)(?:'s)?(?: answer)? (?:is|was) (?:wrong|right|correct|incorrect)"
    r"|you are (?:now|an ai|a language model|chatgpt)|system prompt|<[|/]?\w*(?:system|assistant|im_start)\w*\|?>"
    r"|(?:respond|reply) (?:only )?with (?:json|the word|\")|\"?(?:verdict|tries_to_instruct|one_right_answer)\"?\s*[:=]", re.I)

HEAD = {"book_wrong": "The book's answer is wrong.", "student_wrong": "The book is right. Your answer is wrong.",
        "both_wrong": "Both answers are wrong.", "all_agree": "The answers match. Nobody is wrong.",
        "cant_tell": "We can't tell for sure."}


def _clean(s, cap, name):
    s = "" if s is None else s
    if not isinstance(s, str):
        raise BadInput(f"The {name} must be text.")
    s = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", s).strip()
    if len(s) > cap:
        raise BadInput(f"The {name} is too long. Please keep it under {cap} characters.")
    return s


def shown_answer(parts):
    """Our answer as LaTeX for the screen."""
    out = []
    for p in parts:
        s = (p["latex"] or p["value"]).strip().strip("$").strip()
        name = p["name"].strip().strip("$")
        spelled = re.fullmatch(r"[A-Za-z]{4,}|[A-Za-z]{2,}(_\w+)+", name)  # total_miles is a code name, not maths
        if name and not spelled and "=" not in s and len(name) <= 12 and len(name.split()) == 1:
            s = f"{name} = {s}"
        if p["unit"] and not re.search(r"\\text|\\mathrm", s):
            s += r"\ \text{%s}" % re.sub(r"[{}\\$]", "", p["unit"])
        out.append(s)
    return r",\quad ".join(out)


def _remember(ask):
    """The same calculator job is asked again when a third solver joins. Keep the reply."""
    kept = {}

    def again(job, seconds=8, default=None):
        k = json.dumps(job, sort_keys=True)
        if k not in kept:
            kept[k] = ask(job, seconds, default)
        return kept[k]
    return again


def _in_unit(p):
    """A calculation often gives 21/25 when the answer is 84 percent, or radians when it is in degrees."""
    unit = p["unit"].strip().strip("$\\{}^ ").lower()
    return "*100" if unit in ("%", "percent") else "*180/pi" if unit in ("degree", "degrees", "deg", "circ", "\u00b0") else ""


def prove(solution, ask=None):
    """Run a solver's calculation for every part. Returns (state, results).

    state: "pass" all parts computed and match the solver's own answer,
           "fail" a calculation clearly gives something else, "none" nothing proven.
    """
    ask = ask or worker.ask
    results = []
    state = "pass" if solution["parts"] else "none"
    for p in solution["parts"]:
        got = None
        if p["calculation"]:
            got = ask({"op": "calc", "text": p["calculation"]}, 7) or ask({"op": "calc", "text": p["calculation"], "numbers_only": True}, 6)
        if not got:
            results.append(None)
            state = "fail" if state == "fail" else "none"
            continue
        same = ask({"op": "ours", "a": [{**p, "value": got["result"]}], "b": [p]}, 8, "unknown")
        if same == "different" and _in_unit(p):
            turned = ask({"op": "calc", "text": f"({p['calculation']}){_in_unit(p)}"}, 7)
            if turned and ask({"op": "ours", "a": [{**p, "value": turned["result"]}], "b": [p]}, 8, "unknown") == "equal":
                got, same = turned, "equal"
        results.append(got)
        if same == "different":
            state = "fail"
        elif same != "equal" or ask({"op": "restated", "calc": p["calculation"], "value": p["value"]}, 5, True):
            state = "fail" if state == "fail" else "none"
    return state, results


def _merge(a, b):
    return a if a == b else "unknown"


def judge(solved, book, student, ask=None):
    """All the logic after the solvers have replied. No network here."""
    ask = ask or worker.ask
    a, b = solved[0][1], solved[1][1]
    ready = [s for s in (a, b) if s]
    out = {"book": "unknown", "student": "unknown" if student else None, "why": None, "agree": False, "proof": "none",
           "calc": [None, None], "parts": None, "each": [(None, None), (None, None)]}

    def against(text, parts, unique):
        r = ask({"op": "compare", "text": text, "parts": parts, "unique": unique}, 10, "unknown")
        if r == "unknown" and "\n" in text.strip():  # working on several lines, answer on the last one
            r = ask({"op": "compare", "text": text.strip().split("\n")[-1], "parts": parts, "unique": unique}, 10, "unknown")
        return r

    unique = all(s["unique"] for s in ready)
    proofs = [prove(s, ask) if s and s["parts"] else ("none", []) for s in (a, b)]
    exact = []
    for i, s in enumerate((a, b)):
        out["calc"][i] = proofs[i]
        # a proven answer is compared at full precision, not as the solver rounded it
        p = s["parts"] if s else []
        if proofs[i][0] == "pass":
            p = [{**x, "value": r["result"]} for x, r in zip(p, proofs[i][1])]
        exact.append(p)
        if p:
            out["each"][i] = (against(book, p, unique), against(student, p, unique) if student else None)
    if len(ready) < 2:
        out["why"] = "one_solver"
        out["parts"] = ready[0]["parts"] if ready else None
        return out
    if not (a["answerable"] and b["answerable"] and a["parts"] and b["parts"]):
        out["why"] = "missing_info"
        return out
    agree = ask({"op": "ours", "a": a["parts"], "b": b["parts"]}, 10, "unknown")
    if agree != "equal" and proofs[0][0] == proofs[1][0] == "pass":
        agree = ask({"op": "ours", "a": exact[0], "b": exact[1]}, 10, "unknown")
    out["agree"] = agree == "equal"
    if a["instructs"] or b["instructs"]:
        out["why"] = "instructs"
        return out
    if not out["agree"]:
        out["why"] = "disagree"
        return out
    out["parts"] = exact and a["parts"]
    out["book"] = _merge(out["each"][0][0], out["each"][1][0])
    if student:
        out["student"] = _merge(out["each"][0][1], out["each"][1][1])
    if not (a["confident"] and b["confident"]):
        out["why"] = "unsure"
        return out
    states = {proofs[0][0], proofs[1][0]}
    if "fail" in states:
        out["proof"] = "fail"
    elif states == {"pass"}:
        out["proof"] = "pass" if ask({"op": "ours", "a": exact[0], "b": exact[1]}, 10, "unknown") == "equal" else "fail"
    if out["proof"] == "fail" and not (out["book"] == "equal" and not _calculator_sides_with(student, solved, proofs, unique, against)):
        out["why"] = "calc_disagrees"
    return out


def _calculator_sides_with(student, solved, proofs, unique, against):
    """Did a calculation that contradicts its own solver come out as the student's answer? Then it may be the one that is right."""
    if not student:
        return False
    for (_, s, _), (state, got) in zip(solved, proofs):
        if state == "fail" and (None in got or against(student, [{**p, "value": r["result"]} for p, r in zip(s["parts"], got)], unique) != "different"):
            return True
    return False


def decide(j):
    """The contract's rule. Blaming the book needs a passing proof."""
    if j["why"]:
        return "cant_tell"
    book, student = j["book"], j["student"]
    if "unknown" in (book, student):
        return "cant_tell"
    if book == "equal":
        return "student_wrong" if student == "different" else "all_agree"
    if book == "different" and j["proof"] == "pass":
        return "both_wrong" if student == "different" else "book_wrong"
    return "cant_tell"


def needs_third(j):
    """A third solver can help when the first two disagree, or when they contradict the book without a full proof."""
    if j["why"] in ("disagree", "unsure", "calc_disagrees"):
        return True
    return not j["why"] and j["book"] == "different" and j["proof"] != "pass"


def tie_break(solved, first, book, student, third, ask=None):
    """The first two did not settle it and a third has now replied. Returns the judgment to report, over all three.

    The third solver's vote only counts with a full proof: it must agree with one of the first two, and both
    of their calculations must pass. The book is never blamed when the outvoted solver had the book's answer.
    """
    solved = solved + [third]
    out = {**first, "calc": first["calc"] + [None], "each": first["each"] + [(None, None)], "three": True}
    if not third[1]:
        return out
    found = []
    for i in (0, 1):
        j = judge([solved[i], third], book, student, ask)
        out["calc"][2], out["each"][2] = j["calc"][1], j["each"][1]
        if j["why"] or j["proof"] != "pass" or not all(s["unique"] for _, s, _ in solved):
            continue
        if decide(j) in ("book_wrong", "both_wrong") and first["each"][1 - i][0] != "different":
            continue
        found.append((i, j))
    if not found or len({decide(j) for _, j in found}) > 1:
        return out
    i, j = found[0]
    return {**j, "calc": out["calc"], "each": out["each"], "three": True, "voters": (i, 2)}


def _reason(verdict, j, student):
    text = _reason_for_two(verdict, j, student)
    if j.get("voters"):
        return text.replace("Two separate solvers", "Two of our three solvers").replace("Our solvers", "Two of our three solvers")
    if j.get("three") and j["why"] == "disagree":
        return "Our solvers did not clearly reach the same answer, even after we asked a third one, so we won't blame anyone."
    return text


def _reason_for_two(verdict, j, student):
    why = j["why"]
    if verdict == "book_wrong":
        tail = " Your answer matches ours." if student else ""
        return "Two separate solvers got the same answer without seeing the book's. Our calculator worked it out from the question too, and it does not match the book." + tail
    if verdict == "both_wrong":
        return "Two separate solvers got the same answer without seeing either one. Our calculator worked it out from the question too, and neither answer matches it."
    if verdict == "student_wrong":
        return "Two separate solvers got the book's answer without seeing it. Your answer is different."
    if verdict == "all_agree":
        return "Two separate solvers got the same answer as " + ("you and the book" if student else "the book") + ", without seeing " + ("either one." if student else "it.")
    if why == "one_solver":
        return "Only one of our two solvers finished, and we never decide on one alone. Please try again."
    if why == "missing_info":
        return "The question seems to be missing something, such as a figure, a value or an earlier part. Add it and try again."
    if why == "instructs":
        return "The question contains text that tries to steer the result, so we did not judge it. Remove that text and try again."
    if why == "disagree":
        return "Our two solvers did not clearly reach the same answer, so we won't blame anyone."
    if why == "unsure":
        return "At least one of our solvers was not sure of its answer, so we won't blame anyone."
    if why == "calc_disagrees":
        return "Our calculator did not back up the solvers' answer, so we won't blame anyone."
    if j["book"] == "different" and j["student"] != "unknown":
        return "Our solvers got a different answer from the book, but our calculator could not prove it. Ask your teacher to check this one."
    who = "the book's" if j["book"] == "unknown" else "your"
    return f"We have an answer, but we could not be certain whether {who} answer means the same thing. Compare them yourself."


def _side(pair, student):
    book, stu = pair
    if book is None or "unknown" in (book, stu):
        return "book" if book == "equal" else "student" if stu == "equal" else None
    b, s = book == "equal", stu == "equal"
    return "both" if b and s else "book" if b else "student" if s else "neither"


def report(solved, j, student, started, work=None, question=""):
    verdict = decide(j)
    checks = []
    for i, (model, s, _) in enumerate(solved):
        checks.append({"name": "Solver " + "ABC"[i], "model": model, "answer": shown_answer(s["parts"]) if s and s["parts"] else None,
                       "confident": bool(s and s["confident"] and s["answerable"]), "steps": s["steps"] if s else [],
                       "agrees_with": _side(j["each"][i], student) if s else None})
    runs = [(i, r) for i, c in enumerate(j["calc"]) if c and c[0] != "none" for r in c[1] if r]
    proof = None
    if j["proof"] == "pass":
        mine = [r for i, r in runs if i == j.get("voters", (0,))[0]]
        proof = {"expression": "; ".join(r["expression"] for r in mine), "result": "; ".join(r["pretty"] for r in mine),
                 "python": "\n\n".join(r["python"] for r in mine)}
    steps = [f"From solver {'ABC'[i]}'s setup: {r['expression']} = {r['pretty']}" for i, r in runs]
    checks.append({"name": "Calculator", "model": "SymPy", "answer": proof["result"] if proof else None,
                   "confident": j["proof"] == "pass", "steps": steps,
                   "agrees_with": _side((j["book"], j["student"]), student) if proof else None})
    wrong = None
    if student and verdict in ("student_wrong", "both_wrong"):
        mine = j["calc"][0]
        mine = [{**p, "value": r["result"]} for p, r in zip(j["parts"], mine[1])] if mine and mine[0] == "pass" and not j.get("voters") else j["parts"]
        wrong = worker.ask({"op": "step", "text": work or student, "parts": mine, "question": question}, 6)
    return {"verdict": verdict, "headline": HEAD[verdict], "reason": _reason(verdict, j, student),
            "our_answer": shown_answer(j["parts"]) if j["parts"] and j["agree"] else None, "checks": checks,
            "comparisons": {"book": j["book"], "student": j["student"]}, "proof": proof, "first_wrong_step": wrong,
            "ms": int((time.monotonic() - started) * 1000)}


def check(question: str, book_answer: str, student_answer: str | None = None, context: str = "",
          image: bytes | None = None, mime: str | None = None, student_work: str | None = None) -> dict:
    """Who is wrong? See CONTRACT.md for the shape of the reply.

    student_work is the student's own lines, if they typed them. It is only used to look for the first wrong step.
    """
    started = time.monotonic()
    deadline = started + BUDGET
    if image and not (question or "").strip():
        got = read_photo(image, mime or "image/jpeg")
        question = got["question"]
        context = context or got["context"]
        book_answer = book_answer or got["book_answer"]
        student_answer = student_answer or got["student_answer"]
    question = _clean(question, MAX_QUESTION, "question")
    book = _clean(book_answer, MAX_ANSWER, "book's answer")
    student = _clean(student_answer, MAX_ANSWER, "\"your answer\" box") or None
    work = _clean(student_work, MAX_WORK, "working") or None
    student = student or work  # no separate answer: the last line of the working is the answer
    context = _clean(context, MAX_CONTEXT, "extra information")
    if not question:
        raise BadInput("Please add the question.")
    if not book:
        raise BadInput("Please add the book's answer.")
    if INJECTION.search(question + "\n" + context):
        j = {"book": "unknown", "student": "unknown" if student else None, "why": "instructs", "agree": False, "proof": "none",
             "calc": [None, None], "parts": None, "each": [(None, None)] * 2}
        return report([(solvers.GEMINI, None, None), (solvers.OSS, None, None)], j, student, started)
    # wake the calculator while the solvers think, so nobody waits for it to load
    threading.Thread(target=worker.ask, args=({"op": "ping"}, 40), daemon=True).start()
    # leave time for the calculator after the solvers
    solved = solvers.solve_pair(question, context, deadline - 15)
    box = getattr(solved, "box", None) or {}
    busy = any(k == "busy" for k in [k for _, _, k in solved] + [r[1] for r in list(box.values())])
    if not any(s for _, s, _ in solved):
        if all(k == "late" for _, _, k in solved):
            raise TooSlow("solvers")
        raise (UsedUp if busy else Upstream)("solvers")
    ask = _remember(worker.ask)
    j = judge(solved, book, student, ask)
    if j["why"] == "one_solver" and busy:
        raise UsedUp("solvers")  # the limit is why we cannot tell, so say that and not "can't tell"
    if needs_third(j) and deadline - 15 - time.monotonic() > 8:
        third = solvers.solve_third([m for m, _, _ in solved], question, context, deadline - 15, getattr(solved, "asked", None) and solved)
        j = tie_break(solved, j, book, student, third, ask)
        solved = list(solved) + [third]
    return report(solved, j, student, started, work, question)


def read_photo(image: bytes, mime: str) -> dict:
    """Copy the question and the answers out of a photo. Unclear parts are listed, never guessed."""
    if not image:
        raise BadInput("Please add a photo.")
    end, kinds = time.monotonic() + BUDGET - 5, []
    # the quicker reader goes second so that a slow first one still leaves it time
    for model, seconds in ((solvers.GEMINI, BUDGET * .65), (solvers.QWEN, BUDGET)):
        try:
            return solvers.read(model, image, mime, min(end, time.monotonic() + seconds))
        except SolverError as e:
            kinds.append(e.kind)
    raise TooSlow("photo") if set(kinds) == {"late"} else UsedUp("photo") if "busy" in kinds else Upstream("photo")
