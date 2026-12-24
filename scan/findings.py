"""Writes public/data/findings.json from the mistakes we confirmed against the source.

    python -m scan.findings

Each entry was read in the book's own source and worked out separately before it was added here.
The script runs every proof and saves what the proof really printed.
"""
import json
import subprocess
import sys

from .books import BOOKS, ROOT, WORK, blob

OUT = ROOT / "public" / "data" / "findings.json"
OLD = " This page is in the book's source and its 2nd edition, but not in the current 3rd edition."

# The home page shows the first one, so it is a mistake in the current edition with no right answer printed beside it.
# id, book, file, line, place, question, printed, correct, expression, python
ROWS = [
    ("orcca-table-x2", "orcca", "src/section-graphing-equations.ptx", 899, "Graphing equations, table for y = x^2",
     "In the table of points for $y=x^2$, the row for $x=1$ works out $y=1$ and then prints the wrong point.",
     "$(0,1)$", "$(1,1)$", "(1, 1^2)", "x = 1\nprint((x, x**2))"),
    ("orcca-order-of-operations", "orcca", "src/section-order-of-operations.ptx", 583, "Order of operations, worked solution",
     r"Work out $\left(20-4^2\right)\div(4-6)^3$. The worked solution drops the division sign and multiplies instead. The answer box in the book has the right value.",
     "$-32$", r"$-\frac{1}{2}$", "(20 - 4^2) / (4 - 6)^3",
     "from fractions import Fraction\nprint(Fraction(20 - 4**2, (4 - 6)**3))"),
    ("orcca-percent-24", "orcca", "src/section-percentages.ptx", 169, "Percentages, worked solution, 30% of $24.00",
     "What is 30% of 24.00 dollars? The answer box in the book accepts 7.20, but the worked solution under it ends at $x=8$.",
     "$x=8$", "$x=7.2$", "0.30*24", "from fractions import Fraction\nprint(float(Fraction(30, 100) * 24))"),
    ("orcca-linear-equation", "orcca", "src/review-solving-quadratic-equations.ptx", 482, "Review of solving quadratic equations, answer to a linear equation",
     "Solve $16x-2(3x-1)=7$. The book contradicts itself here: the exercise and the working say $=7$, but the sentence above the working says $=3$. "
     r"The working also turns $-2(-1)$ into $+3$ when it is $+2$. With $7$ the answer is $\frac{1}{2}$, with $3$ it is $\frac{1}{10}$, so $\frac{2}{5}$ is wrong either way." + OLD, r"$x=\frac{2}{5}$", r"$x=\frac{1}{2}$", "solve 16x - 2(3x - 1) = 7",
     "from sympy import symbols, solve\nx = symbols('x')\nprint(solve(16*x - 2*(3*x - 1) - 7, x)[0])\nprint('with 3:', solve(16*x - 2*(3*x - 1) - 3, x)[0])"),
    ("orcca-cube-root-equation", "orcca", "src/review-graphs-and-equations.ptx", 1613, "Review of graphs and equations, answer to a cube root equation",
     r"Solve $3=\sqrt[3]{5-2x}$. Partway through, the book's solution swaps $5-2x$ for $6x-5$. Its answer is right for $6x-5$ and wrong for the $5-2x$ it was asked about. Cubing both sides of the stated equation gives $27=5-2x$." + OLD, r"$x=\frac{16}{3}$", "$x=-11$", "solve 27 = 5 - 2x",
     "from sympy import symbols, solve\nx = symbols('x')\nprint(solve(5 - 2*x - 27, x)[0])"),
    ("orcca-table-3x2", "orcca", "src/section-overview-of-graphing.ptx", 2007, "Overview of graphing, table for y = -3x^2",
     "In the table for $y=-3x^2$, the row for $x=-1$ works out $y=-3$ and then prints the wrong point. The same table is repeated in the review section." + OLD,
     "$(-1,3)$", "$(-1,-3)$", "(-1, -3*(-1)^2)", "x = -1\nprint((x, -3 * x**2))"),
    ("orcca-table-x2-minus-3", "orcca", "src/section-key-features-of-quadratic-graphs.ptx", 1748, "Key features of quadratic graphs, table for y = x^2 - 3",
     "The table for $y=x^2-3$ at $x=-3,-2,-1,1,2,3$ has all six of these values wrong." + OLD,
     "$4,-1,-4,-4,-1,4$", "$6,1,-2,-2,1,6$", "x^2 - 3 at x = -3, -2, -1, 1, 2, 3",
     "print([x**2 - 3 for x in (-3, -2, -1, 1, 2, 3)])"),
    ("orcca-table-line", "orcca", "src/review-graphs-and-equations.ptx", 70, "Review of graphs and equations, table for y = (5/3)x - 3",
     r"The table for $y=\frac{5}{3}x-3$ prints three points that are not on the line." + OLD,
     "$(1,-8),\\ (2,-3),\\ (4,7)$", "$(-3,-8),\\ (0,-3),\\ (6,7)$", "x that gives y = -8, -3 and 7",
     "from fractions import Fraction\nprint([(int((y + 3) / Fraction(5, 3)), y) for y in (-8, -3, 7)])"),
    ("orcca-table-heading", "orcca", "src/section-overview-of-graphing.ptx", 2051, "Overview of graphing, heading of the table for y = -x^2 - 2x - 3",
     "The values in this table belong to $y=-x^2-2x-3$, but its heading names a different equation. At $x=1$ the table says $-6$, and $-3x^2$ would give $-3$. The same table is repeated in the review section." + OLD,
     "$y=-3x^2$", "$y=-x^2-2x-3$", "-x^2 - 2x - 3 at x = 1", "x = 1\nprint(-x**2 - 2*x - 3)"),
    ("orcca-table-co2", "orcca", "src/section-overview-of-graphing.ptx", 848, "Overview of graphing, carbon dioxide table",
     "One row of a table pairs $x=58$ with $312$ and then prints the point without its 8." + OLD,
     "$(5,312)$", "$(58,312)$", "(58, 312)", "row = {'x': 58, 'y': 312}\nprint((row['x'], row['y']))"),
    ("apex-surface-area", "apex", "ptx/sec_surface_area.ptx", 1305, "Surface area, ex-surface-area-compute-2",
     "Find the area of the plane $z=2x+2y+2$ over the triangle with corners $(0,0)$, $(1,0)$ and $(0,1)$.",
     "$18$", r"$\frac{3}{2}$", "integral of sqrt(1 + 2^2 + 2^2) over the triangle",
     "from sympy import symbols, integrate, sqrt\nx, y = symbols('x y')\nprint(integrate(sqrt(1 + 2**2 + 2**2), (y, 0, 1 - x), (x, 0, 1)))"),
    ("apex-double-polar", "apex", "ptx/sec_double_int_polar.ptx", 1196, "Double integrals in polar coordinates, ex-double-int-polar-setup-8",
     r"Integrate $\frac{x-y}{x+y}$ over the part of the unit disc with $0\le\theta\le\frac{\pi}{4}$.",
     r"$\ln 2$", r"$\frac{1}{4}\ln 2$", "integral of (cos t - sin t)/(cos t + sin t) * r, r from 0 to 1, t from 0 to pi/4",
     "from mpmath import quad, cos, sin, pi, log\nv = quad(lambda t: (cos(t) - sin(t)) / (cos(t) + sin(t)) / 2, [0, pi / 4])\nprint(round(float(v), 6), '= ln(2)/4 =', round(float(log(2) / 4), 6))"),
    ("apex-total-distance", "apex", "ptx/sec_FTC.ptx", 803, "The Fundamental Theorem of Calculus, total distance",
     "A ball moves with velocity $v(t)=-32t+20$ feet per second. How far does it travel in total from $t=0$ to $t=1$? It turns round at $t=\\frac{5}{8}$.",
     r"$9\text{ ft}$", r"$8.5\text{ ft}$", "integral of |-32t + 20| from 0 to 1",
     "from sympy import symbols, integrate, Rational\nt = symbols('t')\nturn = Rational(5, 8)\nprint(integrate(-32*t + 20, (t, 0, turn)) - integrate(-32*t + 20, (t, turn, 1)))"),
    ("apex-sling", "apex", "ptx/sec_vvf_motion.ptx", 2379, "Motion along a curve, ex-vector-motion-projectile-2b",
     "A 3 ft sling turns 4 times a second. How fast does the stone leave it? The exact form $24\\pi$ in the book is right, its decimal is not.",
     r"$51.4\text{ ft/s}$", r"$75.4\text{ ft/s}$", "2*pi*3*4", "from math import pi\nprint(round(2 * pi * 3 * 4, 1))"),
    ("apex-solid-mass", "apex", "ptx/sec_triple_int.ptx", 3383, "Triple integration, mass of a solid, worked example",
     "Find the mass of the solid inside $x^2+y^2=1$, between $z=0$ and $z=-y$, with density $10+x^2+5y-5z$. The decimal in the book, 3.855, is right. The exact form beside it is not.",
     r"$\frac{64}{5}-\frac{15\pi}{16}$", r"$\frac{34}{5}-\frac{15\pi}{16}$", "integral of the density over the solid",
     "from sympy import symbols, integrate, sin, cos, pi, N\nr, t, z = symbols('r t z')\nd = 10 + (r*cos(t))**2 + 5*r*sin(t) - 5*z\nm = integrate(integrate(integrate(d*r, (z, 0, -r*sin(t))), (r, 0, 1)), (t, pi, 2*pi))\nprint(m, '=', N(m, 4))"),
    ("apex-triple-fraction", "apex", "ptx/sec_triple_int.ptx", 4974, "Triple integration, ex-triple-int-center-mass-4",
     "Find the mass of the solid bounded by $z=0$, $z=2y$ and $y=4-x^2$, with density $y^2$. The decimal in the book, 208.05, is right. The fraction beside it is not.",
     r"$\frac{65{,}536}{15}$", r"$\frac{65{,}536}{315}$", "integral of y^2 over the solid",
     "from sympy import symbols, integrate\nx, y, z = symbols('x y z')\nprint(integrate(y**2, (z, 0, 2*y), (y, 0, 4 - x**2), (x, -2, 2)))"),
    ("apex-fluid-force-depth", "apex", "ptx/sec_fluid_force.ptx", 1641, "Fluid forces, ex-fluid-force-depth-2",
     "A 2 ft by 2 ft plate hangs upright in water that weighs $62.4$ pounds per cubic foot. How deep is its center when the force on one side is 1000 pounds? The circular plate in the exercise before it is keyed correctly at 5.1 ft.",
     r"$4.1\text{ ft}$", r"$4.006\text{ ft}$", "1000 / (62.4 * 4)", "print(round(1000 / (62.4 * 4), 3))"),
]


def run(code):
    p = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120)
    if p.returncode:
        raise SystemExit("proof failed:\n%s\n%s" % (code, p.stderr[-600:]))
    return p.stdout.strip()


def counts():
    out = {}
    for b in BOOKS:
        f = WORK / ("candidates-%s.json" % b)
        out[b] = sum(json.loads(f.read_text(encoding="utf-8"))["tested"].values())
    return out


def main():
    found = []
    for i, book, path, line, place, q, printed, correct, expr, code in ROWS:
        found.append({"id": i, "book": BOOKS[book]["title"], "location": place, "url": blob(book, path, line),
                      "question": q, "printed": printed, "correct": correct,
                      "proof": {"expression": expr, "result": run(code), "python": code},
                      "status": "found", "report_url": None})
    n = counts()
    data = {"scanned": sum(n.values()),
            "scanned_note": "The count is of printed calculations, solutions and table rows that a program could recompute, "
                            "not of whole exercises. Our own code flagged %s of them, and each one was then checked against the book's source." % "FLAGGED",
            "books": [{"title": BOOKS[b]["title"], "license": BOOKS[b]["licence"], "url": BOOKS[b]["url"], "scanned": n[b]} for b in BOOKS],
            "findings": found}
    flagged = sum(len(json.loads((WORK / ("candidates-%s.json" % b)).read_text(encoding="utf-8"))["candidates"]) for b in BOOKS)
    data["scanned_note"] = data["scanned_note"].replace("FLAGGED", str(flagged))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(len(found), "findings,", data["scanned"], "calculations checked", n)


if __name__ == "__main__":
    main()
