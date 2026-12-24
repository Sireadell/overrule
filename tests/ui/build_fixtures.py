"""TEST ONLY. Writes invented fixtures that follow the contract's JSON shapes.

Nothing here is a real result, a real book or a real mistake. None of it may be
copied into public/data.
"""
import json
from pathlib import Path

OUT = Path(__file__).parent / "fixtures"
EVIL = '<img src=x onerror="window.__pwned=1"><script>window.__pwned=1</script>'


def check(name, answer, agrees, steps=(), confident=True):
    return {"name": name, "model": "test-model", "answer": answer, "confident": confident,
            "steps": list(steps), "agrees_with": agrees}


def result(verdict, ours, agrees, book, student, **kw):
    r = {
        "verdict": verdict, "headline": "TEST ONLY", "reason": "", "our_answer": ours,
        "checks": [
            check("Solver A", ours, agrees, [r"Factor: $x^2-5x+6=(x-2)(x-3)$", r"So $x=2$ or $x=3$"]),
            check("Solver B", ours, agrees, [r"The discriminant is \(25-24=1\)", r"x = \frac{5 \pm 1}{2}"]),
            check("Calculator", ours, agrees),
        ],
        "comparisons": {"book": book, "student": student},
        "proof": {"expression": "solve(x**2 - 5*x + 6, x)", "result": "[2, 3]",
                  "python": "from sympy import *\nx = symbols('x', real=True)\nresult = solve(x**2 - 5*x + 6, x)\nprint(result)"},
        "first_wrong_step": None, "ms": 5100}
    r.update(kw)
    return r


QUAD = r"Solve $x^2 - 5x + 6 = 0$."
cases = {
    "book": ("Two roots", QUAD, "x = -2, -3", "x = 2, 3",
             result("book_wrong", "x = 2, 3", "student", "different", "equal",
                    reason=r"Putting $x=-2$ into the equation gives $4+10+6=20$, which isn't $0$.")),
    "student": ("A power rule slip", r"Differentiate $f(x)=\frac{x^3}{3}+\sqrt{x}$.", r"x^2+\frac{1}{2\sqrt{x}}", r"x^2+\frac{1}{\sqrt{x}}",
                result("student_wrong", r"x^2+\frac{1}{2\sqrt{x}}", "book", "equal", "different",
                       reason=r"The derivative of $\sqrt{x}$ is $\frac{1}{2\sqrt{x}}$. Your answer is missing the 2.",
                       first_wrong_step=r"You wrote $\frac{d}{dx}\sqrt{x}=\frac{1}{\sqrt{x}}$. The power $\frac12$ comes down in front.")),
    "both": ("Two different slips", r"Evaluate $\int_0^2 3x^2\,dx$.", "6", "12",
             result("both_wrong", "8", "neither", "different", "different", reason=r"$[x^3]_0^2 = 8-0 = 8$.")),
    "agree": ("Same thing, written differently", r"Simplify $\frac{2}{\sqrt{2}}$.", r"\sqrt{2}", r"\frac{2\sqrt{2}}{2}",
              result("all_agree", r"\sqrt{2}", "both", "equal", "equal", reason=r"Cancel the 2s and both are $\sqrt{2}$.")),
    "unsure": ("A question with a missing diagram", "Find the area of the shaded region.", r"12\pi", r"9\pi",
               result("cant_tell", None, None, "unknown", "unknown",
                      reason="The two solvers got different answers, so neither one counts. The question refers to a diagram we can't see.",
                      proof=None,
                      checks=[check("Solver A", r"9\pi", "student", ["Take the radius as 3"], False),
                              check("Solver B", r"16\pi - 4", "neither", ["Take the radius as 4"], False),
                              check("Calculator", None, None, [], False)])),
    "nostudent": ("Checking only the book", QUAD, "x = 2, 3", "",
                  result("all_agree", "x = 2, 3", "book", "equal", None)),
}
samples = [{"id": k, "title": t, "subject": "Test subject", "question": q, "context": "", "book_answer": b,
            "student_answer": s, "source": {"title": "TEST ONLY Book", "url": "https://example.com/book", "license": "CC BY 4.0"},
            "result": r} for k, (t, q, b, s, r) in cases.items()]

evil = json.loads(json.dumps(samples[0]))
evil.update(id="evil", title=EVIL, subject=EVIL, question=EVIL + r" $\href{javascript:window.__pwned=1}{x}$ $\includegraphics{x}$ $\frac{1$",
            context=EVIL, book_answer=EVIL, student_answer=EVIL)
evil["source"] = {"title": EVIL, "url": "javascript:window.__pwned=1", "license": EVIL}
evil["image"] = "https://example.com/tracker.png"
evil["result"].update(reason=EVIL, first_wrong_step=EVIL, our_answer=EVIL)
evil["result"]["checks"][0].update(name=EVIL, answer=EVIL, steps=[EVIL])
evil["result"]["proof"].update(expression=EVIL, result=EVIL, python=EVIL)

LONG = r"\frac{x^{10}+3x^9-7x^8+12x^7-41x^6+8x^5-13x^4+2x^3-x^2+19x-6}{(x-1)(x+2)(x-3)(x+4)(x-5)(x+6)(x-7)}"
wide = json.loads(json.dumps(samples[1]))
wide.update(id="wide", title="Long maths", question=f"Simplify ${LONG}$ and state every value it leaves out.", book_answer=LONG, student_answer=LONG + "+1")
wide["result"].update(our_answer=LONG, reason=f"Compare ${LONG}$ with yours.")
wide["result"]["checks"][0]["answer"] = LONG
wide["result"]["proof"]["python"] = "print('" + "a" * 300 + "')"


def finding(i, book, loc, q, a, b, status, url=None):
    return {"id": i, "book": book, "location": loc, "url": "https://example.com/book", "question": q, "printed": a, "correct": b,
            "proof": samples[0]["result"]["proof"], "status": status, "report_url": url}


findings = {"scanned": 240, "books": [
    {"title": "TEST ONLY Algebra", "license": "CC BY 4.0", "url": "https://example.com/a", "scanned": 180},
    {"title": "TEST ONLY Calculus", "license": "CC BY-NC-SA 4.0", "url": "https://example.com/b", "scanned": 60}],
    "findings": [
        finding("t1", "TEST ONLY Algebra", "Section 2.3, question 14", QUAD, "x = -2, -3", "x = 2, 3", "accepted", "https://example.com/r/1"),
        finding("t2", "TEST ONLY Algebra", "Section 5.1, question 8", r"Simplify $\frac{2}{\sqrt{2}}$.", r"2\sqrt{2}", r"\sqrt{2}", "reported"),
        finding("t3", "TEST ONLY Calculus", "Section 1.2, question 31", r"Evaluate $\int_0^2 3x^2\,dx$.", "6", "8", "found")]}
bench = {"date": "2026-01-01", "n": 60, "planted": 30, "caught": 24, "missed": 2, "cant_tell_planted": 4,
         "clean": 30, "false_blame": 1, "passed": 25, "cant_tell_clean": 4,
         "baseline": {"name": "TEST ONLY one AI", "n": 60, "planted": 30, "caught": 22, "missed": 8, "cant_tell_planted": 0,
                      "clean": 30, "false_blame": 5, "passed": 25, "cant_tell_clean": 0},
         "notes": ["TEST ONLY. These numbers are invented."]}
read = {"question": QUAD, "context": "", "book_answer": "", "student_answer": "x = 2, 3",
        "unreadable": ["The book's answer is cut off at the edge"]}

if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name, data in {"samples": samples, "samples_hostile": [evil, wide], "findings": findings, "benchmark": bench, "read": read}.items():
        (OUT / f"{name}.TEST_ONLY.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
