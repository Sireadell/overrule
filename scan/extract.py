"""Pulls exercises with a typed answer out of the book sources.

    python -m scan.extract [orcca apex discrete]

Writes work/scan/items-<book>.json. Each item keeps the shared instructions of its group, its own
introduction, earlier parts of the same exercise, and units. Losing those made the checker unsure in
our first trial. Everything we leave out is counted by reason.
"""
import json
import re
import sys
from collections import Counter

from .books import BOOKS, WORK, files

UNITS = {"foot": "ft", "inch": "in", "pound": "lb", "poundforce": "lb", "meter": "m", "gram": "g", "second": "s",
         "hour": "h", "minute": "min", "newton": "N", "joule": "J", "liter": "L", "mile": "mi", "yard": "yd",
         "degreeFahrenheit": "degrees F", "degreeCelsius": "degrees C", "degree": "degrees"}
PREFIX = {"kilo": "k", "centi": "c", "milli": "m"}
# Plain rewrites of the books' own shorthand. Only what a reader (or our solvers) would not know.
MACROS = [
    (r"\\hskip\s*-?[\d.]+\s*pt|\\primeskip|\\ds(?![A-Za-z])|\\displaystyle|\\strut", " "),
    (r"\\amp(?![A-Za-z])", " "), (r"\\lt(?![A-Za-z])", "<"), (r"\\gt(?![A-Za-z])", ">"),
    (r"\\la(?![A-Za-z])", r"\\langle "), (r"\\ra(?![A-Za-z])", r"\\rangle "),
    (r"\\vrp(?![A-Za-z])", r"\\vec r'"), (r"\\vrt(?![A-Za-z])", r"\\vec r(t)"),
    (r"\\thet(?![A-Za-z])", r"\\theta "), (r"\\fpp(?![A-Za-z])", "f''"), (r"\\fp(?![A-Za-z])", "f'"),
    (r"\\yp(?![A-Za-z])", "y'"), (r"\\gp(?![A-Za-z])", "g'"), (r"\\Fp(?![A-Za-z])", "F'"),
    (r"\\dx(?![A-Za-z])", r"\\Delta x"), (r"\\dy(?![A-Za-z])", r"\\Delta y"), (r"\\ddz(?![A-Za-z])", r"\\Delta z"),
]
WRAP = {"highlight": "%s", "firsthighlight": "%s", "secondhighlight": "%s", "unhighlight": "%s", "substitute": "%s",
        "lowlight": "%s", "nextoperation": "%s", "abs": r"\left|%s\right|", "norm": r"\|%s\|",
        "snorm": r"\|%s\|", "vnorm": r"\|\vec %s\|", "inflim": None, "infser": None}
TWO = {"lz": r"\frac{d%s}{d%s}", "plz": r"\frac{\partial %s}{\partial %s}", "lzoo": r"\frac{d}{d%s}\left(%s\right)",
       "point": r"\left(%s,%s\right)", "dotp": r"\vec %s\cdot\vec %s", "lzon": r"\frac{d^{%s}}{d%s^{n}}"}
KNOWN = set("""frac dfrac tfrac sqrt left right langle rangle vec cdot times div pm mp infty int iint iiint oint sum prod lim
limits to sin cos tan sec csc cot ln log exp arcsin arccos arctan sinh cosh tanh coth sech csch text mathrm mathbb mathbf
approx neq ne le leq ge geq in cup cap cdots ldots dots quad qquad pi theta alpha beta gamma delta Delta phi varphi rho
lambda mu sigma omega tau epsilon partial nabla circ prime lvert rvert lVert rVert binom begin end land lor neg wedge vee
rightarrow leftarrow Rightarrow Leftrightarrow leftrightarrow imp iff forall exists subseteq subset setminus emptyset
overline underline hat bar mid equiv pmod bmod lfloor rfloor lceil rceil big Big bigg Bigg bigl bigr Bigl Bigr textstyle
max min gcd ell deg colon because therefore square R N Z Q C st isom not notin operatorname
longrightarrow Longrightarrow mapsto uparrow downarrow lbrace rbrace rm vdots ddots det perp parallel vert Vert""".split())


class Skip(Exception):
    pass


def group(s, i):
    while i < len(s) and s[i] == " ":
        i += 1
    if i >= len(s):
        raise Skip("odd maths")
    if s[i] != "{":
        m = re.match(r"\\[A-Za-z]+|.", s[i:], re.S)
        return m.group(0), i + m.end()
    d = 0
    for j in range(i, len(s)):
        d += (s[j] == "{" and s[j - 1] != "\\") - (s[j] == "}" and s[j - 1] != "\\")
        if d == 0:
            return s[i + 1:j], j + 1
    raise Skip("odd maths")


def maths(s):
    s = re.sub(r"\s+", " ", s or "").strip()
    for a, b in MACROS:
        s = re.sub(a, b, s)
    for _ in range(40):
        m = re.search(r"\\(%s)(?![A-Za-z])" % "|".join(list(WRAP) + list(TWO)), s)
        if not m:
            break
        n, i = m.group(1), m.end()
        if n in ("inflim", "infser"):
            o = re.match(r"\[([^\]]*)\]", s[i:])
            v = o.group(1) if o else ("n" if n == "inflim" else "1")
            i += o.end() if o else 0
            new = r"\lim_{%s\to\infty}" % v if n == "inflim" else r"\sum_{n=%s}^{\infty}" % v
        elif n in TWO:
            a, i = group(s, i)
            b, i = group(s, i)
            new = TWO[n] % (a, b) if n != "lzon" else r"\frac{d^{%s}}{d%s^{%s}}" % (a, b, a)
        else:
            a, i = group(s, i)
            new = WRAP[n] % a
        s = s[:m.start()] + new + s[i:]
    bad = [c for c in re.findall(r"\\([A-Za-z]+)", s) if c not in KNOWN]
    if bad:
        raise Skip("maths shorthand we do not translate")
    return re.sub(r"\s+", " ", s).strip()


def unit(q):
    mag = "".join(q.find("mag").itertext()).strip() if q.find("mag") is not None else ""
    top, bottom = [], []
    for e in q:
        if e.tag in ("unit", "per"):
            u = PREFIX.get(e.get("prefix"), "") + UNITS.get(e.get("base"), e.get("base") or "")
            (top if e.tag == "unit" else bottom).append(u + ("^" + e.get("exp") if e.get("exp") else ""))
    return (mag + " " + "*".join(top) + ("/" + "/".join(bottom) if bottom else "")).strip()


PICTURE = {"image", "figure", "tabular", "table", "sidebyside", "sbsgroup", "video", "interactive", "program", "listing"}
SILENT = {"title", "idx", "index", "hint", "notation", "feedback", "pg-code", "setup"}


def text(el, var=None):
    """Plain words with $maths$. Raises Skip where the words lean on something we cannot carry over."""
    out = [el.text or ""]
    for c in el:
        t = c.tag
        if t in PICTURE:
            raise Skip("needs a figure or table")
        if t in ("m", "me", "men") or (t in ("md", "mdn") and c.find("mrow") is None):
            inner = c.text or ""
            for v in c:
                if v.tag == "fillin":
                    inner += r"\text{____}" + (v.tail or "")
                elif v.tag == "var" and var:
                    inner += var(v, True) + (v.tail or "")
                else:
                    raise Skip("odd maths")
            out.append("$" + maths(inner) + "$")
        elif t in ("md", "mdn"):
            rows = c.findall("mrow")
            if any(len(r) for r in rows):
                raise Skip("odd maths")
            out.append(" ; ".join("$" + maths(r.text) + "$" for r in rows))
        elif t == "quantity":
            out.append(unit(c))
        elif t == "var":
            if not var:
                raise Skip("answer is worked out by the book's own program")
            out.append(var(c, False))
        elif t == "fillin":
            out.append("____")
        elif t == "xref":
            if not (c.text or "").strip():
                raise Skip("points to another part of the book")
            out.append(text(c, var))
        elif t == "q":
            out.append('"' + text(c, var) + '"')
        elif t in ("ol", "ul"):
            raise Skip("several parts in one question")
        elif t == "nbsp":
            out.append(" ")
        elif t == "ndash" or t == "mdash":
            out.append("-")
        elif t == "percent":
            out.append("%")
        elif t in SILENT:
            pass
        elif t in ("p", "em", "term", "url", "c", "alert", "line", "statement", "introduction", "cell", "pubtitle", "foreign", "init", "abbr", "acro"):
            out.append((" " if t == "p" else "") + text(c, var))
        else:
            raise Skip("markup we do not read")
        out.append(c.tail or "")
    return re.sub(r"\s+([.,;?])", r"\1", re.sub(r"\s+", " ", "".join(out))).strip()


ELSEWHERE = re.compile(r"\b(previous|preceding|in Exercises?|same functions?|earlier exercises?|example)\b", re.I)
TASKY = re.compile(r"\b(sketch|graph|plot|draw|explain|prove|show that|verify|describe|why|discuss|figure|table|above|your own words|"
                   r"answers? (?:may|will) vary|give an example|create|construct|compare|using technology)\b", re.I)
NOKEY = re.compile(r"\b(vary|sketch|graph|explain|figure|proof|see|above|omitted|answers may)\b", re.I)
CTOR = r'(?:Compute|Formula|Real|Fraction|Currency|Interval|List|Point|Vector|NumberWithUnits|FormulaUpToConstant|ImplicitEquation|OneOf|Union|Set)'


def typed(pg):
    """Keys written out in full in the exercise's setup code. We read the text, we never run it."""
    got = {}
    for n, v in re.findall(r"(\$\w+)\s*=\s*([^;]+);", pg):
        v = v.strip()
        m = re.fullmatch(CTOR + r'\(\s*"([^"$@]+)"\s*\)', v) or re.fullmatch(r'(?:Real|Compute|Currency|Formula)?\(?\s*(-?[\d.]+)\s*\)?', v)
        f = re.fullmatch(r"Fraction\(\s*(-?\d+)\s*,\s*(-?\d+)\s*\)", v)
        w = re.fullmatch(r'NumberWithUnits\(\s*(?:"([^"$@]+)"|(-?[\d.]+)\s*,\s*[\'"]([^\'"]+)[\'"])\s*\)', v)
        if n in got:
            got[n] = None  # set twice, so we cannot tell which one is used
        elif f:
            got[n] = "%s/%s" % f.groups()
        elif w:
            got[n] = w.group(1) or "%s %s" % (w.group(2), w.group(3))
        elif m:
            got[n] = m.group(1).strip()
        else:
            got[n] = None
    return got


def webwork(w):
    pg = "".join(p.text or "" for p in w.findall("pg-code"))
    if re.search(r"random|shuffle|DropDown|RadioButtons|PopUp|CheckboxList", pg):
        raise Skip("numbers or choices change on every visit")
    keys, st = typed(pg), w.find("statement")
    if st is None:
        raise Skip("no question text")
    blanks = [v for v in st.iter("var") if v.get("width") or v.get("form")]
    if len(blanks) != 1:
        raise Skip("several parts in one question" if blanks else "no typed answer")
    key = keys.get(blanks[0].get("name"))
    if not key:
        raise Skip("answer is worked out by the book's own program")

    def var(v, inmath):
        if v is blanks[0]:
            return r"\text{____}" if inmath else "____"
        k = keys.get(v.get("name"))
        if not k:
            raise Skip("answer is worked out by the book's own program")
        return k
    return re.sub(r"\s*____[.]?$", "", text(st, var)), key


def outer(el):
    """Shared instructions of the group, the exercise's own introduction, and earlier parts."""
    parts, child = [], el
    for a in el.iterancestors():
        if a.tag not in ("exercisegroup", "exercise", "task", "webwork", "subexercises", "exercises", "activity", "exploration"):
            break
        if a.tag == "task" or a.tag == "exercise" or a.tag == "activity" or a.tag == "exploration":
            before = []
            for t in a.findall("task"):
                if t is child:
                    break
                if t.find("statement") is not None:
                    before.append(text(t.find("statement")))
            if before:
                parts.insert(0, "Earlier parts: " + " / ".join(before))
        i = a.find("introduction")
        if i is None and child is not el and a.find("statement") is not None:
            i = a.find("statement")
        if i is not None:
            parts.insert(0, text(i))
        child = a
    return " ".join(p for p in parts if p)


def label(el):
    for a in [el] + list(el.iterancestors()):
        l = a.get("label") or a.get("{http://www.w3.org/XML/1998/namespace}id")
        if l and a.tag in ("exercise", "task", "webwork"):
            return l
    return ""


def items(book):
    why, out, seen = Counter(), [], 0
    for path, root in files(book):
        for el in root.iter("exercise", "task"):
            if el.find("task") is not None:
                continue
            seen += 1
            try:
                own = el.find("introduction")
                w = el.find("webwork") if el.find("webwork") is not None else el.find(".//webwork")
                if w is not None and w.find("statement") is not None:
                    q, key = webwork(w)
                    kind = "typed key"
                else:
                    st = el.find("statement")
                    if st is None:
                        raise Skip("no question text")
                    ans = el.findall("answer")
                    sol = el.findall("solution")
                    if len(ans) == 1:
                        kind, k = "answer", ans[0]
                    elif not ans and len(sol) == 1:
                        kind, k = "short solution", sol[0]
                    else:
                        raise Skip("no typed answer")
                    q, key = text(st), text(k)
                ctx = " ".join(x for x in (outer(el), text(own) if own is not None else "") if x)
                if TASKY.search(q) or TASKY.search(ctx.split("Earlier parts:")[0]):
                    raise Skip("asks for a drawing, a proof or an explanation")
                if ELSEWHERE.search(q):
                    raise Skip("points to another part of the book")
                if NOKEY.search(key) or not key:
                    raise Skip("no typed answer")
                if len(key) > 220:
                    raise Skip("answer is a long worked solution")
                if not re.search(r"\d|\\pi|\$", key) and kind != "typed key":
                    raise Skip("answer is words only")
                if len(q) > 1500 or len(ctx) > 1500 or len(q) < 3:
                    raise Skip("question too long or empty")
                out.append(dict(book=book, src=path, line=el.sourceline, label=label(el), kind=kind,
                                context=ctx, question=q, key=key))
            except Skip as e:
                why[str(e)] += 1
    uniq, had = [], set()
    for x in out:
        k = (x["question"], x["context"], x["key"])
        if k not in had:
            had.add(k)
            uniq.append(x)
    why["same exercise printed twice"] += len(out) - len(uniq)
    for n, x in enumerate(uniq):
        x["id"] = "%s-%04d" % (book, n)
    return uniq, seen, why


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    for b in sys.argv[1:] or list(BOOKS):
        got, seen, why = items(b)
        (WORK / ("items-%s.json" % b)).write_text(
            json.dumps({"exercises": seen, "left_out": dict(why.most_common()), "items": got}, indent=1, ensure_ascii=False), encoding="utf-8")
        print("%s: %d exercises and parts read, %d kept %s" % (b, seen, len(got), dict(Counter(x["kind"] for x in got))))
        for k, v in why.most_common():
            print("   left out %5d  %s" % (v, k))


if __name__ == "__main__":
    main()
