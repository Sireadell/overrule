"""Writes checked answer-key rows by code, for training a small checker. No AI is used.

    python -m sponsor.generate

Each question is built from random numbers, its answer is computed exactly, and the answer is then checked a second
way (put back into the equation, worked numerically, or recounted) before the row is kept. Half the rows show a key
with a planted mistake of the kind people make. None of the 40 test questions are in here: the run stops if one is.
Writes sponsor/train.jsonl.
"""
import json
import random
import re
from fractions import Fraction as F

import sympy as sp

from scan.books import ROOT

from .adaptive import row

SEED = 20261225
PER_KIND = 100
x = sp.Symbol("x")
NAMES = ["Ada", "Bola", "Chen", "Dayo", "Emeka", "Farah", "Gita", "Hassan", "Ife", "Juan", "Kemi", "Liu", "Musa", "Nia"]


def tex(v):
    return "$%s$" % sp.latex(sp.sympify(v))


def num(v):
    """A fraction or whole number as LaTeX."""
    return tex(sp.Rational(v.numerator, v.denominator))


def money(v):
    return "%.2f dollars" % v


def near(a, b):
    return abs(float(a) - float(b)) < 1e-6 * max(1, abs(float(b)))


def nz(r, lo, hi):
    return r.choice([n for n in range(lo, hi + 1) if n])


# Each maker returns (question, right answer, [mistaken answers], passed the second check).
# Answers are comparable Python or SymPy values plus a printer.

def order_of_operations(r):
    a, b, c, d = r.randint(5, 60), r.randint(2, 7), r.randint(1, 12), r.randint(1, 12)
    while c == d:
        d = r.randint(1, 12)
    good = F(a - b * b, (c - d) ** 3)
    bad = [F((a - b * b) * (c - d) ** 3), F(a + b * b, (c - d) ** 3), -good, F(a - 2 * b, (c - d) ** 3)]
    q = r"Simplify $\left(%d-%d^2\right)\div(%d-%d)^3$." % (a, b, c, d)
    ok = near(good, (a - b ** 2) / float((c - d) ** 3))
    return q, good, bad, ok, num


def linear_equation(r):
    a, b, c, s = nz(r, -12, 12), nz(r, -9, 9), nz(r, -12, 12), nz(r, -9, 9)
    while a == c:
        c = nz(r, -12, 12)
    e = a * s + b - c * s
    good = F(s)
    bad = [F(-s), F(e + b, a - c), F(e - b, a + c) if a + c else F(s + 1), F(s + r.choice([1, 2, -1]))]
    q = "Solve %s." % ("$%s = %s$" % (sp.latex(a * x + b), sp.latex(c * x + e)))
    return q, good, bad, a * s + b == c * s + e, num


def brackets_equation(r):
    a, b, c, s = nz(r, 2, 9), nz(r, -8, 8), nz(r, 2, 6), nz(r, -9, 9)
    d = a * (s + b) - c * s
    while a == c:
        c = r.randint(2, 9)
        d = a * (s + b) - c * s
    good = F(s)
    bad = [F(d - b, a - c), F(-s), F(d + a * b, a - c), F(s + 1)]
    q = r"Solve $%d\left(%s\right) = %s$." % (a, sp.latex(x + b), sp.latex(c * x + d))
    return q, good, bad, a * (s + b) == c * s + d, num


def fraction_sum(r):
    a, b, c, d = r.randint(1, 11), r.randint(2, 12), r.randint(1, 11), r.randint(2, 12)
    while b == d:
        d = r.randint(2, 12)
    sign = r.choice([1, -1])
    good = F(a, b) + sign * F(c, d)
    bad = [F(a + sign * c, b + d), F(a, b) - sign * F(c, d), F(a * c, b * d), good + F(1, b * d)]
    q = r"Work out $\frac{%d}{%d} %s \frac{%d}{%d}$." % (a, b, "+" if sign == 1 else "-", c, d)
    ok = good * b * d == a * d + sign * c * b
    return q, good, bad, ok, num


def discount_reverse(r):
    p, rate = r.randint(4, 60) * 5, r.choice([10, 15, 20, 25, 30, 40, 60])
    paid = F(p * (100 - rate), 100)
    good = F(p)
    bad = [paid * F(100 + rate, 100), paid + rate, paid * F(rate, 100), F(p + 10)]
    q = "After a %d%% discount, an item costs %s. What was the original price?" % (rate, money(paid))
    return q, good, bad, good - good * F(rate, 100) == paid, lambda v: money(v)


def percent_change(r):
    old, rate, up = r.randint(4, 80) * 5, r.choice([5, 8, 12, 15, 20, 35, 45]), r.choice([True, False])
    good = F(old * (100 + (rate if up else -rate)), 100)
    bad = [F(old * rate, 100), F(old * (100 - (rate if up else -rate)), 100), F(old + (rate if up else -rate)), good + 1]
    q = "A price of %s goes %s by %d%%. What is the new price?" % (money(old), "up" if up else "down", rate)
    ok = good - old == (1 if up else -1) * F(rate, 100) * old
    return q, good, bad, ok, lambda v: money(v)


def quadratic(r):
    p, q_ = nz(r, -12, 12), nz(r, -12, 12)
    while p == q_:
        q_ = nz(r, -12, 12)
    good = tuple(sorted((p, q_)))
    eq = x ** 2 - (p + q_) * x + p * q_
    bad = [tuple(sorted((-p, -q_))), tuple(sorted((p, -q_))), tuple(sorted((p + 1, q_))), tuple(sorted((p + q_, p * q_)))]
    show = lambda v: " and ".join("$x=%d$" % n for n in v)
    ok = all(eq.subs(x, n) == 0 for n in good) and len(sp.solve(eq, x)) == 2
    return "Find all solutions of $%s=0$." % sp.latex(eq), good, bad, ok, show


def expand_product(r):
    a, b, c, d = r.randint(1, 5), nz(r, -9, 9), r.randint(1, 5), nz(r, -9, 9)
    good = sp.expand((a * x + b) * (c * x + d))
    bad = [a * c * x ** 2 + b * d, good - 2 * a * d * x, good - 2 * b * d, good + x]
    q = r"Expand $\left(%s\right)\left(%s\right)$." % (sp.latex(a * x + b), sp.latex(c * x + d))
    ok = all(good.subs(x, t) == (a * t + b) * (c * t + d) for t in (2, 7, -3))
    return q, good, bad, ok, tex


def derivative(r):
    a, b, c, n = nz(r, -9, 9), nz(r, -9, 9), nz(r, -9, 9), r.randint(3, 6)
    f = a * x ** n + b * x ** 2 + c * x + r.randint(1, 9)
    good = sp.diff(f, x)
    bad = [good + 1, a * x ** (n - 1) + b * x + c, a * n * x ** n + 2 * b * x ** 2 + c * x, good - 2 * c]
    g = sp.lambdify(x, f)
    ok = all(abs((g(t + 1e-6) - g(t - 1e-6)) / 2e-6 - float(good.subs(x, t))) < 1e-2 for t in (0.3, 1.1))
    return "Differentiate $f(x)=%s$." % sp.latex(f), sp.expand(good), bad, ok, tex


def integral(r):
    a, b, lo, w = r.randint(1, 8), nz(r, -9, 9), r.randint(0, 3), r.randint(1, 4)
    n, hi = r.randint(2, 3), lo + w
    f = a * x ** n + b * x
    big = sp.integrate(f, x)
    good = big.subs(x, hi) - big.subs(x, lo)
    bad = [big.subs(x, hi) + big.subs(x, lo), -good, f.subs(x, hi) - f.subs(x, lo), good + 1]
    g, m = sp.lambdify(x, f), 2000
    h = w / m
    area = h / 3 * sum((1 if i in (0, m) else 4 if i % 2 else 2) * g(lo + i * h) for i in range(m + 1))
    q = r"Evaluate $\int_{%d}^{%d} \left(%s\right) dx$." % (lo, hi, sp.latex(f))
    return q, good, bad, near(area, good), tex


def system(r):
    s, t = nz(r, -8, 8), nz(r, -8, 8)
    a, b, c, d = nz(r, -6, 6), nz(r, -6, 6), nz(r, -6, 6), nz(r, -6, 6)
    while a * d == b * c:
        d = nz(r, -6, 6)
    e, f = a * s + b * t, c * s + d * t
    good = (s, t)
    bad = [(t, s), (-s, t), (s, -t), (s + 1, t - 1)]
    y = sp.Symbol("y")
    q = "Solve the system $%s=%d$ and $%s=%d$." % (sp.latex(a * x + b * y), e, sp.latex(c * x + d * y), f)
    ok = F(e * d - b * f, a * d - b * c) == s and F(a * f - e * c, a * d - b * c) == t
    return q, good, bad, ok, lambda v: "$x=%d$, $y=%d$" % v


def slope(r):
    x1, y1, x2, y2 = r.randint(-9, 9), r.randint(-9, 9), r.randint(-9, 9), r.randint(-9, 9)
    while x1 == x2 or y1 == y2:
        x2, y2 = r.randint(-9, 9), r.randint(-9, 9)
    good = F(y2 - y1, x2 - x1)
    bad = [F(x2 - x1, y2 - y1), -good, F(y2 + y1, x2 - x1), good + 1]
    who = r.choice(NAMES)
    q = "%s draws a line through $(%d,%d)$ and $(%d,%d)$. What is its slope?" % (who, x1, y1, x2, y2)
    return q, good, bad, y1 + good * (x2 - x1) == y2, num


def powers(r):
    a, m, n, k = r.randint(2, 5), r.randint(3, 7), r.randint(2, 4), r.randint(1, 5)
    good = F(a) ** (m + n - k)
    bad = [F(a) ** (m * n - k), F(a) ** (m + n + k), F(a) ** (m - n + k), good * a]
    q = r"Work out $\dfrac{%d^{%d}\cdot %d^{%d}}{%d^{%d}}$." % (a, m, a, n, a, k)
    return q, good, bad, good * a ** k == a ** m * a ** n, num


def speed(r):
    v, h, m = r.randint(3, 16) * 5, r.randint(1, 6), r.choice([0, 15, 30, 45])
    hours = F(h) + F(m, 60)
    good = v * hours
    bad = [v * (F(h) + F(m, 100)), F(v * h), good + v, F(v) / hours]
    who = r.choice(NAMES)
    q = "%s drives at %d km per hour for %d hours and %d minutes. How far is that in km?" % (who, v, h, m)
    return q, good, bad, good == F(v * (h * 60 + m), 60), num


KINDS = [order_of_operations, linear_equation, brackets_equation, fraction_sum, discount_reverse, percent_change,
         quadratic, expand_product, derivative, integral, system, slope, powers, speed]


def different(a, b):
    if isinstance(a, sp.Basic) or isinstance(b, sp.Basic):
        return sp.expand(a - b) != 0
    return a != b


def generated(per_kind=PER_KIND, seed=SEED):
    r, out, seen = random.Random(seed), [], set()
    for make in KINDS:
        kept = 0
        for _ in range(per_kind * 30):
            if kept == per_kind:
                break
            q, good, bad, ok, show = make(r)
            if not ok:
                raise SystemExit("second check failed: %s %s" % (make.__name__, q))
            planted = kept % 2 == 1
            wrong = [b for b in bad if different(b, good)]
            if q in seen or (planted and not wrong):
                continue
            key = r.choice(wrong) if planted else good
            seen.add(q)
            out.append(row("gen-%s-%03d" % (make.__name__, kept), q, show(key), "wrong" if planted else "right", show(good)))
            kept += 1
    return out


def squash(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def main():
    from .adaptive import ASK
    found = json.loads((ROOT / "public" / "data" / "findings.json").read_text(encoding="utf-8"))["findings"]
    real = [row("finding-" + f["id"], ASK[f["id"]], f["printed"], "wrong", f["correct"])
            for f in found if f["id"].startswith("orcca") and f["id"] in ASK]
    rows = real + generated()
    test = [squash(t["question"]) for t in json.loads((ROOT / "evals" / "data" / "set.json").read_text(encoding="utf-8"))]
    for row_ in rows:
        p = squash(row_["prompt"])
        hit = [t for t in test if len(t) > 12 and t in p]
        if hit:
            raise SystemExit("a test question is in the rows: " + row_["id"])
    path = ROOT / "sponsor" / "train.jsonl"
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    wrong = sum("The key is wrong." in r["completion"] for r in rows)
    print("%d rows: %d with a wrong key, %d with a right key" % (len(rows), wrong, len(rows) - wrong))


if __name__ == "__main__":
    main()
