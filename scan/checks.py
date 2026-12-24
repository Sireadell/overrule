"""Pure calculation checks over a whole book. No AI is used here.

  chain   a = b = c inside a worked line: is each step really equal to the next?
  solve   the last line says x = 4: does 4 fit the equations above it?
  table   a formula in the table head, or a printed point, against the row's x and y

Usage: python -m scan.checks orcca apex discrete
Writes work/scan/candidates-<book>.json. A candidate is only a lead: each one is
read against the source by a person before it can be called a mistake.
"""
import json
import re
import sys

from . import latexmath as L
from .books import BOOKS, WORK, files

PTS = [0.7312, 1.3871, 2.2193, 0.3137, 3.1719, 1.8234]
SHIFT = 0.41


def text(el):
    """Text of an element; math inside becomes $...$."""
    out = [el.text or ""]
    for c in el:
        if c.tag in ("m", "me", "men"):
            out.append("$" + "".join(c.itertext()) + "$")
        elif isinstance(c.tag, str):
            out.append(text(c))
        out.append(c.tail or "")
    return "".join(out)


def tol(a_nodes, approx):
    """How much two sides may differ because of printed rounding."""
    t = 0.0
    for n in a_nodes:
        # only a side that is itself one rounded decimal earns room
        m = n
        while m[0] == "neg":
            m = m[1]
        if m[0] == "num" and "." in m[2]:
            t = max(t, 10 ** -len(m[2].split(".")[1]))
        elif m[0] == "num" and approx:
            z = len(m[2].replace(",", "")) - len(m[2].replace(",", "").rstrip("0"))
            t = max(t, 10 ** z)
    return t


def rounding_room(n):
    """Relative room for decimals printed inside a longer expression."""
    r = 0.0
    for s in L.numbers(n):
        if "." in s:
            v = abs(float(s.replace(",", "")))
            if v:
                r += 0.6 * 10 ** -len(s.split(".")[1]) / v
    return r


def values(node, names, mixed=True):
    """Values at several test points, or None where undefined."""
    out = []
    for k, p in enumerate(PTS):
        env = {v: p + SHIFT * i for i, v in enumerate(sorted(names))}
        try:
            v = L.ev(node, env, mixed)
            vs = v if isinstance(v, tuple) else (v,)
            out.append(v if all(abs(x) < 1e12 and x == x for x in vs) else None)
        except (ZeroDivisionError, OverflowError, ValueError):
            out.append(None)
        if not names:
            break
    return out


def close(a, b, abs_t, rel_t):
    A, B = (a if isinstance(a, tuple) else (a,)), (b if isinstance(b, tuple) else (b,))
    if len(A) != len(B):
        return None
    return all(abs(x - y) <= max(abs_t, (rel_t + 1e-6) * max(abs(x), abs(y), 1e-9), 1e-7) for x, y in zip(A, B))


def equal(a, b, approx=False):
    """True, False or None (cannot say)."""
    if L.has(a, "indef") or L.has(b, "indef"):
        if approx:
            return None
        vs = {n[2] for n in _walk(a) + _walk(b) if n[0] == "indef"}
        if len(vs) != 1:
            return None
        v = vs.pop()
        try:
            a, b = L.diff(a, v), L.diff(b, v)
        except L.Unsupported:
            return None
    names = L.free(a) | L.free(b)
    if "C" in names or "i" in names or any(n.startswith("C_") for n in names):
        return None
    deriv = L.has(a, "numdiff") or L.has(b, "numdiff") or L.has(a, "ddx") or L.has(b, "ddx")
    at = tol([a, b], approx) * 1.01
    rt = rounding_room(a) + rounding_room(b) + (0.02 if approx else 0) + (1e-5 if deriv else 0)
    if names and at:
        return None
    verdicts = []
    heavy = max(nesting(a), nesting(b))
    if heavy > 3:
        return None
    if heavy > 1:
        rt += 1e-3
    for ma in (True, False) if L.has(a, "mixed") else (True,):
        for mb in (True, False) if L.has(b, "mixed") else (True,):
            try:
                va, vb = values(a, names, ma), values(b, names, mb)
            except L.Unsupported:
                return None
            r = [close(x, y, at, rt) for x, y in zip(va, vb) if x is not None and y is not None
                 and not (names and any(isinstance(q, complex) for q in (x, y)))]
            if not r or None in r or (names and len(r) < 3):
                return None
            verdicts.append(all(r))
    return any(verdicts)


def nesting(n):
    return (n[0] == "int") + max([nesting(c) for c in n[1:] if isinstance(c, tuple)], default=0)


def _walk(n):
    return [n] + [m for c in n[1:] if isinstance(c, tuple) for m in _walk(c)]


def solution_rows(el):
    """Rows of a display as [(raw, segments, relations)]."""
    if el.tag in ("md", "mdn") and el.find("mrow") is not None:
        raws = ["".join(r.itertext()) for r in el.findall("mrow")]
    else:
        raws = re.split(r"\\\\", "".join(el.itertext()))
    lanes = {}
    for k, raw in enumerate(raws):
        try:
            toks = L.tokens(L.expand(raw))
        except L.Unsupported:
            toks = []
        for i, part in lane_split(toks).items():
            lanes.setdefault(i, {})[k] = L.split_rel(part)
    return [[(raw.strip(),) + lane.get(k, ([], [])) for k, raw in enumerate(raws)] for lane in lanes.values()]


def lane_split(toks):
    """Side-by-side equations in one display: columns 0-1 are one lane, 2-3 the next."""
    cells, d = [[]], 0
    for t in toks:
        d += (t in "([{" and len(t) == 1) - (t in ")]}" and len(t) == 1)
        if t == "&" and d <= 0:
            cells.append([])
        else:
            cells[-1].append(t)
    if len(cells) <= 2:
        return {0: [t for c in cells for t in c]}
    return {i // 2: cells[i] + (cells[i + 1] if i + 1 < len(cells) else []) for i in range(0, len(cells), 2)}


def tryparse(seg):
    try:
        return L.parse(list(seg))
    except L.Unsupported:
        return None


def is_equation(a, b):
    """An equation to solve or a definition, not a claim that two sides match."""
    return a[0] == "var" or b[0] == "var" and L.free(a)


def check_chain(rows):
    prev, stats, bad = None, 0, []
    for raw, segs, rels in rows:
        if not segs:
            prev = None
            continue
        nodes = [tryparse(s) if s else None for s in segs]
        pairs = []
        cont = not segs[0] and rels and rels[0] in "=~"
        if cont and prev is not None and nodes[1] is not None:
            pairs.append((prev[0], nodes[1], rels[0], prev[1]))
        for i in range(1 if cont else 0, len(rels)):
            if rels[i] in "=~" and nodes[i] is not None and nodes[i + 1] is not None:
                pairs.append((nodes[i], nodes[i + 1], rels[i], raw))
        # A single equation with a variable is a statement, not a chain step.
        lone = len(rels) == 1 and not cont
        for a, b, r, before in pairs:
            free = L.free(a) | L.free(b)
            if lone and free and not (L.has(a, "ddx") or L.has(a, "indef") or L.has(a, "int")):
                continue
            if free and (a[0] == "var" or b[0] == "var"):
                continue
            res = equal(a, b, r == "~")
            if res is None:
                continue
            if not res and (L.free(a) != L.free(b) or a[0] == b[0] == "num"):
                continue        # a substitution or a "no solution" line, not a claim of equality
            stats += 1
            if not res:
                bad.append(dict(kind="chain", variables=sorted(free), before=before, line=raw))
        prev = (nodes[-1], raw) if nodes[-1] is not None and (not rels or rels[-1] in "=~") else None
        if not rels:
            prev = (nodes[0], raw) if nodes[0] is not None else None
    return stats, bad


def check_solve(rows):
    """Put the final x = number back into the single-variable equations above it."""
    eqs = []
    for raw, segs, rels in rows:
        if len(rels) != 1 or rels[0] not in "=~" or len(segs) != 2:
            eqs.append(None)
            continue
        a, b = tryparse(segs[0]), tryparse(segs[1])
        eqs.append(None if a is None or b is None else (a, b, rels[0], raw))
    stats, bad, start = 0, [], 0
    for k, e in enumerate(eqs):
        if e is None:
            start = k + 1
            continue
        a, b, r, raw = e
        if a[0] == "var" and not L.free(b) or b[0] == "var" and not L.free(a):
            v, val = (a[1], b) if a[0] == "var" else (b[1], a)
            for j in range(start, k):
                p = eqs[j]
                if L.free(p[0]) | L.free(p[1]) != {v} or p[0] == a or p[2] == "~":
                    continue
                try:
                    ok = False
                    for mx in (True, False):
                        x = L.ev(val, {}, mx)
                        slack = tol([val], r == "~") + rounding_room(val) * abs(x)
                        for my in (True, False):
                            f = lambda t: L.ev(p[0], {v: t}, my) - L.ev(p[1], {v: t}, my)
                            d = abs(f(x))
                            size = abs(L.ev(p[0], {v: x}, my)) + abs(L.ev(p[1], {v: x}, my)) + 1e-9
                            slope = max(abs(f(x + slack) - f(x)), abs(f(x - slack) - f(x))) if slack else 0
                            rr = rounding_room(p[0]) + rounding_room(p[1])
                            ok |= d <= slope * 1.05 + size * (1e-6 + rr)
                except (L.Unsupported, ZeroDivisionError, OverflowError, ValueError, TypeError):
                    continue
                stats += 1
                if not ok:
                    bad.append(dict(kind="solve", variables=[v], before=p[3], line=raw))
            start = k + 1
    return stats, bad


def cell(td):
    t = text(td).strip()
    m = re.fullmatch(r"\$(.*)\$", t, re.S)
    return m[1].strip() if m and "$" not in m[1] else t


def number(s):
    try:
        n = L.parse(s)
        if L.free(n):
            return None
        v = L.ev(n, {})
        return None if isinstance(v, (tuple, complex)) else v
    except (L.Unsupported, ZeroDivisionError, OverflowError, ValueError):
        return None


POINT = re.compile(r"^\\?(?:highlight\{)?\s*\((.+),(.+)\)\s*\}?$", re.S)


def point(s):
    try:
        s = re.sub(r"\s+", " ", L.expand(s)).strip().strip("{}").strip()
    except L.Unsupported:
        return None
    m = re.fullmatch(r"\(([^,]+),([^,]+)\)", s)
    if not m:
        return None
    a, b = number(m[1]), number(m[2])
    return None if a is None or b is None else (a, b)


def check_table(tab):
    rows = [[cell(c) for c in r.findall("cell")] for r in tab.findall("row")]
    if len(rows) < 2 or any(c.get("colspan") for c in tab.iter("cell")):
        return 0, []
    n = 0
    bad = []
    for grid, way in ((rows, "row"), (list(map(list, zip(*rows))) if len({len(r) for r in rows}) == 1 else [], "column")):
        if len(grid) < 2:
            continue
        head = grid[0]
        # header formula such as y = 2x + 1 or 2x + 1
        forms = {}
        try:
            hv = L.parse(head[0]) if head else None
        except L.Unsupported:
            hv = None
        var = hv[1] if hv and hv[0] == "var" else None
        for j, h in enumerate(head[1:], 1):
            try:
                segs, rels = L.split_rel(L.tokens(L.expand(h)))
                f = L.parse(list(segs[-1]))
            except L.Unsupported:
                continue
            if var and L.free(f) == {var} and f != hv:
                forms[j] = f
        for r in grid[1:]:
            nums = [number(c) for c in r]
            for j, f in forms.items():
                if j >= len(r) or nums[0] is None:
                    continue
                last = r[j]
                m = re.split(r"(?<![<>!])=|\\approx", last)
                got = number(m[-1])
                if got is None:
                    continue
                try:
                    want = L.ev(f, {var: nums[0]})
                    gn = L.parse(m[-1])
                except (L.Unsupported, ZeroDivisionError, OverflowError, ValueError):
                    continue
                n += 1
                if close(want, got, tol([gn], True) * 1.01, rounding_room(L.parse(r[0]))) is False:
                    bad.append(dict(kind="table", variables=[var], before=" | ".join(head), line=" | ".join(r)))
            ps = [(j, point(c)) for j, c in enumerate(r)]
            for j, p in ps:
                if p is None or j < 1 or nums[0] is None:
                    continue
                ys = []
                for c in r[1:j]:
                    v = number(re.split(r"=|\\approx", c)[-1])
                    if v is not None:
                        ys.append(v)
                n += 1
                if abs(p[0] - nums[0]) > 1e-9 or ys and all(abs(p[1] - y) > 1e-9 for y in ys):
                    bad.append(dict(kind="point", variables=[], before=" | ".join(head), line=" | ".join(r)))
    return n, bad


def scan(book):
    tested, out = {"chain": 0, "solve": 0, "table": 0}, []
    for name, root in files(book):
        for el in root.iter("m", "me", "men", "md", "mdn"):
            if el.tag in ("me", "men") and el.getparent().tag in ("mrow",):
                continue
            res = []
            for rows in solution_rows(el):
                res.append(("chain", check_chain(rows)))
                if len(rows) > 1:
                    res.append(("solve", check_solve(rows)))
            for kind, (n, bad) in res:
                tested[kind] += n
                for b in bad:
                    out.append(dict(b, file=name, line_no=el.sourceline, id=owner(el)))
        for t in root.iter("tabular"):
            n, bad = check_table(t)
            tested["table"] += n
            for b in bad:
                out.append(dict(b, file=name, line_no=t.sourceline, id=owner(t)))
    return tested, out


def owner(el):
    while el is not None:
        i = el.get("{http://www.w3.org/XML/1998/namespace}id") or el.get("label")
        if i:
            return i
        el = el.getparent()


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    for book in sys.argv[1:] or BOOKS:
        tested, out = scan(book)
        (WORK / f"candidates-{book}.json").write_text(json.dumps(dict(tested=tested, candidates=out), indent=1), "utf8")
        print(book, "checked", tested, "leads", len(out))


if __name__ == "__main__":
    main()
