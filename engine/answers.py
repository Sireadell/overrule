"""Reads a printed answer and says whether it equals ours: equal, different or unknown.

"different" can end with a book being called wrong, so it is only returned
when every honest reading of the printed answer is clearly off. Anything we
could not read in full comes back as unknown.
"""
import itertools
import random
import re

import mpmath as mp

from . import latex, mathlang, numeric
from .mathlang import Unsupported, symbols_in, walk
from .numeric import Undefined

E, D, U = "equal", "different", "unknown"
WORDS = {"converges": "converges", "convergent": "converges", "converge": "converges", "diverges": "diverges",
         "divergent": "diverges", "diverge": "diverges", "dne": "dne", "undefined": "dne", "yes": "yes", "true": "true",
         "false": "false", "nosolution": "none", "allreals": "allreals"}
FILLER = set("""the a an is are of to be answer answers final value values equal equals area volume length work total
 sum both each integral integrals line double has have it its so then therefore thus hence we get which for this that
 solution solutions result sale price cost distance time speed velocity surface gives given by with approx approximately
 about roughly around ans as in simplified form series sequence limit point center radius slope
 will take takes was were there she he they his her their can after original perimeter height width mean median""".split())
SCALE = re.compile(r"hundred|thousand|million|billion|dozen|\bpairs?\b|\btens?\b|\bhalf\b|\bk\b", re.I)
UNITS = {}


def _u(names, dim, f):
    for n in names.split():
        UNITS[n] = (dim, f)


_u("m meter meters metre metres", {"L": 1}, 1)
_u("cm centimeter centimeters centimetres", {"L": 1}, .01)
_u("mm millimeter millimeters", {"L": 1}, .001)
_u("km kilometer kilometers", {"L": 1}, 1000)
_u("ft foot feet", {"L": 1}, .3048)
_u("inch inches", {"L": 1}, .0254)
_u("yd yard yards", {"L": 1}, .9144)
_u("mi mile miles", {"L": 1}, 1609.344)
_u("lb lbs pound pounds lbf", {"F": 1}, 4.4482216)
_u("n newton newtons", {"F": 1}, 1)
_u("j joule joules", {"F": 1, "L": 1}, 1)
_u("kj", {"F": 1, "L": 1}, 1000)
_u("kg kilogram kilograms", {"M": 1}, 1)
_u("g gram grams", {"M": 1}, .001)
_u("s sec second seconds", {"T": 1}, 1)
_u("min minute minutes", {"T": 1}, 60)
_u("h hr hrs hour hours", {"T": 1}, 3600)
_u("day days", {"T": 1}, 86400)
_u("week weeks wk wks", {"T": 1}, 604800)
_u("month months", {"month": 1}, 1)  # not a fixed number of days, so never turned into them
_u("year years yr", {"T": 1}, 31557600)
_u("mph", {"L": 1, "T": -1}, .44704)
_u("deg degree degrees", {"angle": 1}, 1)
_u("rad radian radians", {}, 1)
_u("percent", {"pct": 1}, 1)
_u("dollar dollars usd", {"money": 1}, 1)
_u("cent cents", {"money": 1}, .01)
_u("l liter liters litre litres", {"L": 3}, .001)
_u("ml", {"L": 3}, 1e-6)
_u("gal gallon gallons", {"L": 3}, .003785411784)
_u("w watt watts", {"F": 1, "L": 1, "T": -1}, 1)
_u("unit units", {}, 1)
ONE_LETTER = {"m", "n", "j", "g", "s", "h", "l", "w"}
UNIT_PAT = "|".join(sorted((re.escape(u) for u in UNITS), key=len, reverse=True)) + "|in"
CONSTANT = re.compile(r"[CcKkA](_?\d)?\Z")
WHOLE = {"n", "k", "m", "N", "i", "j"}


# ---------- units ----------

def read_unit(s):
    """'ft lb', 'cm^2', 'm/s', 'square feet' -> (dims, factor) or None if not understood."""
    s = re.sub(r"\\(?:text|mathrm|textrm|mbox|,|;| )|[{}$~]", " ", s or "").strip().strip(".").lower()
    if not s:
        return None
    s = s.replace("\u00b2", "^2").replace("\u00b3", "^3").replace("\\cdot", " ").replace("*", " ").replace("-", " ").replace("\u00b7", " ")
    s = re.sub(r"\bsq(uare)?\.?\s+(\w+)", r"\2^2", s)
    s = re.sub(r"\bcubic\s+(\w+)", r"\1^3", s)
    s = s.replace("%", " percent ").replace("\\circ", " deg ").replace("\u00b0", " deg ").replace("$", " dollar ")
    dims, factor, sign = {}, 1.0, 1
    for m in re.finditer(r"([a-z]+)(?:\s*\^\s*(-?\d))?|(/)|(\S)", s):
        if m[3] or m[1] == "per":
            sign = -1
            continue
        w = "inch" if m[1] == "in" else m[1]
        if w not in UNITS:
            return None
        p = sign * int(m[2] or 1)
        for k, v in UNITS[w][0].items():
            dims[k] = dims.get(k, 0) + v * p
        factor *= UNITS[w][1] ** p
    return {k: v for k, v in dims.items() if v}, factor


# ---------- reading ----------

def _blank(**k):
    return {"label": None, "segs": [], "ops": [], "unit": None, "word": None, "loose": False, "approx": False, **k}


def read(text, numeric_answer=False):
    """Printed text -> (parts, notes). A part keeps its raw pieces; they are parsed when compared."""
    s = (text or "").strip()
    if not s:
        raise Unsupported("empty")
    if len(s) > latex.MAX_LEN:
        raise Unsupported("too long")
    notes = []
    s = s.replace("\u2212", "-").replace("\\$", " dollar ")
    s = re.sub(r"\\[,;:!]", " ", s)
    s = re.sub(r"\\la(?![A-Za-z])", r"\\langle ", s)
    s = re.sub(r"\\ra(?![A-Za-z])", r"\\rangle ", s)
    s = re.sub(r"\\\(|\\\)|\\\[|\\\]", "$", s).replace("$$", "$")
    # {x | x > 2} says the same as x > 2
    s = re.sub(r"(?:\\left\s*)?\\\{\s*([A-Za-z])\s*(?:\\(?:mid|vert)(?![A-Za-z])|\\?(?:middle)?\||:)\s*(\1[^{}|]*|[^{}|]*\1[^{}|]*)(?:\\right\s*)?\\\}", r" \2 ", s)
    if s.count("$") % 2:  # a lone dollar sign is money
        s = re.sub(r"\$\s*([\d.,]*\d)", r"\1 dollar", s).replace("$", " ")
    elif re.fullmatch(r"\s*\$?\d[\d.,]*\s*(to|and|-)\s*\$\d[\d.,]*\s*", s):
        raise Unsupported("range")
    # remarks in brackets, such as (One parametrization is ...)
    def aside(m):
        body = re.sub(r"\$[^$]*\$", " ", m[0])
        if len(re.findall(r"(?<!\\)\b[A-Za-z]{3,}", body)) >= 3:
            notes.append("aside")
            return " "
        return m[0]
    s = re.sub(r"\((?=[A-Z][a-z]+ )[^()]*(?:\([^()]*(?:\([^()]*\)[^()]*)*\)[^()]*)*\)\s*\.?", aside, s)
    s = re.sub(r"\((?:part|[a-hA-H]|i{1,3}|iv|v)\)(?=\s*(?:[$\\A-Z]|-?\d|\())", " ; ", s)
    s = re.sub(r"\$\s+\$", " ; ", s) if s.count("$") >= 4 else s
    s = re.sub(r"\b(?:At|When|when|at)\s+\$?\s*\(?[a-zA-Z]\s*=\s*[^,;$]*\$?\s*,?", " ; ", s)
    s = re.sub(r"\\(?:text|textrm|mbox|textbf|mathrm)\s*\{([^{}]*)\}", r" \1 ", s)
    s = s.replace("$", " ").replace("\n", " ; ").replace("\\%", "%")
    s = re.sub(r"\\\\", " ; ", s)
    parts = []
    for chunk in s.split(";"):
        parts += _chunk(chunk, numeric_answer)
    if not parts:
        raise Unsupported("nothing to read")
    return parts, notes


def _chunk(c, numeric_answer):
    p0 = _blank()
    c = re.sub(r"\bdoes not exist\b", " dne ", c, flags=re.I)
    c = re.sub(r"\bno (?:real )?solutions?\b", " nosolution ", c, flags=re.I)
    c = re.sub(r"\ball real numbers\b|\\mathbb\s*\{?R\}?", " allreals ", c, flags=re.I)
    if re.search(r"\bapprox\b|\bapproximately\b|\babout\b|\broughly\b|\\approx|\u2248", c, re.I):
        p0["approx"] = True
    c = re.sub(r"(?<![\\A-Za-z])approx\.", " ", c)
    # units follow a finished number or bracket
    one = UNIT_PAT if numeric_answer else "|".join(u for u in UNIT_PAT.split("|") if u not in ONE_LETTER)
    unit_re = re.compile(
        r"(?<=[\d)}\]\s.])\s*((?:\^\s*\{?\\circ\}?\s*(?:C|F)?|\\circ|\u00b0\s*(?:C|F)?|%|(?:(?:sq(?:uare)?|cubic)\.?\s+)?(?:" + one
        + r")(?![A-Za-z(]))(?:\s*\^\s*\{?\d\}?|[\u00b2\u00b3])?(?:\s*(?:/|per|\\cdot|\*|-|\s)\s*(?:"
        + UNIT_PAT + r")(?![A-Za-z(])(?:\s*\^\s*\{?\d\}?)?)*)\s*\.?\s*(?=$|,|and\b|or\b)", re.I)
    units = []
    def grab(m):
        got = m[1]
        if re.search(r"circ|\u00b0", got) and re.search(r"[CF]\s*$", got):
            units.append(({"temp" + got.strip()[-1]: 1}, 1.0))
            return " "
        u = read_unit(got.replace("^{\\circ}", "\\circ").replace("^\\circ", "\\circ").replace("^ \\circ", "\\circ"))
        if u is None:
            return m[0]
        units.append(u)
        return " "
    c = unit_re.sub(grab, c)
    if units:
        p0["unit"] = units[0]
        if any(u != units[0] for u in units):
            p0["loose"] = True
    math_words = set(latex.WORDS) | {"dollar"}
    def word(m):
        w, low = m[0], m[0].lower()
        if low in ("and", "or"):
            return " \x01 "
        if low in WORDS:
            p0["word"] = WORDS[low]
            return " "
        if low in ("div", "curl", "grad"):
            return m[0]
        if low in FILLER and len(w) > 1:
            return " "
        if low in math_words or re.fullmatch("(?:%s)+[a-z]?" % "|".join(latex.WORDS), low):
            return m[0]
        if len(w) == 2 and low not in ("of", "is", "to", "no", "if", "we", "it", "on", "up", "so", "us"):
            return m[0]
        p0["loose"] = True
        return " "
    c = re.sub(r"(?<![\\A-Za-z])[A-Za-z]{2,}", word, c)
    c = c.strip().rstrip(".").strip()
    out = []
    pieces = []
    for piece in c.split("\x01"):
        pieces += latex.split_top(piece, [","])[0] if not re.fullmatch(r"\s*-?\d{1,3}(,\d{3})+(\.\d+)?\s*", piece) else [piece]
    queue = [x.strip().rstrip(".").strip() for x in pieces]
    for st in queue:
        if not st:
            continue
        inner = re.fullmatch(r"\\(?:left\s*)?\\?\{(.*)\\(?:right\s*)?\\?\}", st, re.S)
        if inner is None and re.fullmatch(r"\\left\s*\\\{.*\\right\s*\\\}|\\\{.*\\\}|\{[^{}]*,[^{}]*\}", st, re.S):
            inner = re.fullmatch(r"(?:\\left\s*)?\\?\{(.*?)(?:\\right\s*)?\\?\}", st, re.S)
        if inner:
            if re.search(r"\||\\mid|:", inner[1]):
                out.append({**p0, "loose": True, "segs": [st]})
                continue
            queue.extend(x.strip() for x in latex.split_top(inner[1], [","])[0])
            continue
        if r"\pm" in st:
            if st.count(r"\pm") > 1:
                out.append({**p0, "loose": True, "segs": [st]})
                continue
            queue.extend([st.replace(r"\pm", "+"), st.replace(r"\pm", "-")])
            continue
        segs, ops = latex.split_top(st, latex.REL_SEPS)
        segs = [x.strip() for x in segs]
        if len(segs) > 1 and not segs[0]:
            segs, ops = segs[1:], ops[1:]
        ops = [latex.RELS[o] for o in ops]
        part = {**p0, "segs": segs, "ops": ops}
        if ops and all(o in ("=", "~") for o in ops) and _is_label(segs[0]):
            part["label"] = norm_label(segs[0])
            part["lhs"] = segs[0]
            part["segs"], part["ops"] = segs[1:], ops[1:]
        part["approx"] = part["approx"] or "~" in ops
        out.append(part)
    if not out and (p0["word"] or p0["loose"]):
        out.append(p0)
    return out


def _is_label(s):
    s = latex.tidy(s).strip()
    return bool(re.fullmatch(
        r"\{?\\?[A-Za-z]+\}?'*(_\{?\w+\}?)?(\^\{-1\})?\s*(\(\s*\\?[A-Za-z0-9]+(\s*,\s*[A-Za-z0-9]+)*\s*\))?"
        r"|\\frac\s*\{\s*(d|\\partial)[^{}]*\}\s*\{\s*(d|\\partial)[^{}]*\}|d\^?\d?[A-Za-z]/d[A-Za-z](\^\d)?"
        r"|\\?(divv?|curl|nabla|grad)(\s*\\?(cdot|times))?\s*[A-Za-z](\([^()]*\))?", s)) and s not in ("e", r"\pi")


def norm_label(s):
    s = re.sub(r"\\(vec|mathbf|left|right|ds|displaystyle|bf|operatorname)(?![A-Za-z])|[\s{}$]", "", s or "")
    s = re.sub(r"\([^()]*\)$", "", s).replace("\\partial", "d").lower()
    m = re.fullmatch(r"\\frac(d\^?\d?[a-z])(d[a-z](\^\d)?)", s)
    if m:
        s = m[1] + "/" + m[2]
    s = s.replace("\\", "")
    if re.match(r"div|divergence|nablacdot", s):
        return "div"
    if re.match(r"curl|nablatimes", s):
        return "curl"
    if re.match(r"grad|nabla", s):
        return "grad"
    return s.replace("_", "")


# ---------- our side ----------

def ours(parts):
    """Solver parts [{name, value, unit}] -> comparable parts with trees."""
    out = []
    for p in parts:
        raw = str(p.get("value") or "").strip()
        q = _blank(label=norm_label(p.get("name") or "") or None, unit=read_unit(p.get("unit") or ""), unit_text=p.get("unit"))
        low = re.sub(r"[^a-z]", "", raw.lower())
        low = {"doesnotexist": "dne", "nosolution": "nosolution", "allrealnumbers": "allreals", "no": "no"}.get(low, low)
        if low in WORDS or low == "no":
            q["word"] = WORDS.get(low, low)
            q["tree"] = None
            out.append(q)
            continue
        t = mathlang.parse(raw)
        if t[0] == "rel" and t[1] == "=" and t[2][0] == "sym" and t[2][1] not in symbols_in(t[3]):
            q["label"], t = norm_label(t[2][1]), t[3]
        if t[0] in ("set", "list", "or") and len(t[1]) and not all(c[0] in ("tuple", "list") for c in t[1]) or t[0] == "set":
            for c in t[1]:
                lab = q["label"]
                if c[0] == "rel" and c[1] == "=" and c[2][0] == "sym":
                    lab, c = norm_label(c[2][1]), c[3]
                out.append({**q, "label": lab, "tree": c, "many": True})
            continue
        q["tree"] = ("tuple", t[1]) if t[0] == "list" else t
        out.append(q)
    if not out:
        raise Unsupported("no answer")
    return out


def _const(t):
    return not symbols_in(t)


# ---------- comparing ----------

def compare(text, parts, unique=True):
    """The printed `text` against our solver `parts`."""
    try:
        mine = ours(parts)
        plain = all(p["tree"] is None or _const(p["tree"]) for p in mine)
        theirs, notes = read(_without_our_units(text, parts), plain)
    except (Unsupported, RecursionError):
        return U
    r = _match(theirs, mine)
    return U if r == D and not unique else r


def _without_our_units(text, parts):
    """"25 students" against 25 with the unit "students": the shared word says nothing new, so take it out."""
    for p in parts:
        unit = str(p.get("unit") or "").strip()
        if not re.fullmatch(r"[A-Za-z]{3,20}", unit) or SCALE.search(unit) or read_unit(unit):
            continue
        stem = re.escape(re.sub(r"(?:es|s)$", "", unit, flags=re.I))
        text = re.sub(r"(?<=\d)(\s*\$?\s*)" + stem + r"(?:es|s)?(?![A-Za-z])", r"\1", str(text), flags=re.I)
    return text


def compare_ours(a, b):
    """One solver's parts against the other's."""
    try:
        a, b = ours(a), ours(b)
    except (Unsupported, RecursionError):
        return U
    if len(a) == len(b) and all(x["tree"] == y["tree"] and x["unit"] == y["unit"] and x["label"] == y["label"] for x, y in zip(a, b)):
        return E  # the very same formula, even where it cannot be sampled
    return _match(a, b)


def _match(ks, os):
    # "1, 1, 2, 3" printed, one tuple on our side
    if len(os) == 1 and os[0]["tree"] and os[0]["tree"][0] == "tuple" and len(ks) == len(os[0]["tree"][1]) > 1 \
            and all(len(k["segs"]) == 1 for k in ks):
        os = [{**os[0], "tree": t, "label": None} for t in os[0]["tree"][1]]
        ks = [{**k, "label": None} for k in ks]
    if len(ks) == 1 and "tree" not in ks[0] and len(os) > 1 and len(ks[0]["segs"]) == 1 and re.match(r"\s*(\\langle|\()", ks[0]["segs"][0]):
        try:
            t = latex.readings(ks[0]["segs"][0])
        except Unsupported:
            return U
        if len(t) == 1 and t[0][0] == "tuple" and len(t[0][1]) == len(os):
            ks = [_blank(tree=x) for x in t[0][1]]
    if len(ks) == 1 and "tree" in ks[0] and ks[0]["tree"] and ks[0]["tree"][0] == "tuple" and len(ks[0]["tree"][1]) == len(os) > 1:
        ks = [{**ks[0], "tree": t, "label": None} for t in ks[0]["tree"][1]]
    if len(os) == 1 and all("tree" in k for k in ks) and os[0]["tree"] and os[0]["tree"][0] == "tuple" and len(os[0]["tree"][1]) == len(ks) > 1:
        os = [{**os[0], "tree": t, "label": None} for t in os[0]["tree"][1]]
        ks = [{**k, "label": None} for k in ks]
    if len(ks) == len(os) == 1:
        r = _pair(ks[0], os[0])
        if r == D and ks[0]["label"] and os[0]["label"] and ks[0]["label"] != os[0]["label"] \
                and _shortname(ks[0]["label"]) and _shortname(os[0]["label"]):
            return U
        return r
    kl, ol = [k["label"] for k in ks], [o["label"] for o in os]
    if all(ol) and len(set(ol)) == len(ol) and all(kl.count(x) == 1 for x in ol):
        return _join([_pair(ks[kl.index(o["label"])], o) for o in os])
    if len(ks) != len(os) or len(ks) > 8:
        return U
    grid = [[_pair(k, o) for o in os] for k in ks]
    straight = [grid[i][i] for i in range(len(ks))]
    if all(r == E for r in straight):
        return E
    if len(ks) <= 6:
        perms = list(itertools.permutations(range(len(ks))))
        many = all(o.get("many") for o in os) or len(set(kl)) == 1
        if any(all(grid[i][j] == E for i, j in enumerate(p)) for p in perms):
            return E if many else U
        # a wrong part is only certain when the others line up around it
        if D in straight and U not in straight and E in straight:
            return D
        if many and all(U not in row for row in grid):
            return D
    return U


def _shortname(s):
    return len(s) <= 2 or "/" in s or s in ("div", "curl", "grad")


def _join(rs):
    return D if D in rs else E if all(r == E for r in rs) else U


def _pair(k, o):
    if "tree" in k:  # solver against solver
        if k["word"] or o["word"]:
            return E if k["word"] == o["word"] else U
        return _with_units(k, o, lambda f: _trees([k["tree"]], o["tree"], False, f, k["label"], o["label"], own=True))
    if k["loose"]:
        return U
    if o["word"]:
        if k["word"]:
            opposite = {k["word"], o["word"]} in ({"converges", "diverges"}, {"yes", "no"}, {"true", "false"})
            return E if k["word"] == o["word"] else D if opposite else U
        return U
    if k["word"] and (k["word"] != "converges" or not k["segs"]):
        return E if k["word"] == "diverges" and o["tree"] in (("const", "oo"), ("neg", ("const", "oo"))) else U
    if not k["segs"]:
        return U
    ot = o["tree"]
    if ot[0] in ("interval", "union", "and", "or") or (ot[0] == "rel" and ot[1] != "="):
        return _intervals(k, ot)
    if any(op not in ("=", "~") for op in k["ops"]):
        return U
    try:
        trees = [latex.readings(s) for s in k["segs"]]
    except Unsupported:
        return U
    # is the printed line an equation in x and y, or a chain of equal values?
    if ot[0] == "rel":
        if k["label"] and len(trees) == 1:
            left = [("sym", k["label"])]
        elif len(trees) == 2:
            left, trees = trees[0], trees[1:]
        else:
            return U
        alts = [("rel", "=", a, b) for a in left for b in trees[0]]
        return _any([_relations(a, ot) for a in alts])
    if len(trees) == 2 and o["label"] and not k["label"] and any(o["label"] in symbols_in(t) for s in trees for t in s):
        mine = ("rel", "=", ("sym", o["label"]), ot)
        return _any([_relations(("rel", "=", a, b), mine) for a in trees[0] for b in trees[1]])
    out = []
    for i, alts in enumerate(trees):
        last_only = k["approx"] and (i == len(trees) - 1 or len(trees) == 1)
        unit_k = k if i == len(trees) - 1 else {**k, "unit": k["unit"]}
        out.append(_with_units(unit_k, o, lambda f, a=alts, ap=last_only: _trees(a, ot, ap, f, k["label"], o["label"])))
    return _join(out)


def _any(rs):
    return E if E in rs else D if rs and all(r == D for r in rs) else U


_SCALES = {"L": (1, .01, .001, 1000, .3048, .0254, .9144, 1609.344), "F": (1, 1000, 4.4482216), "M": (1, .001, .45359237),
           "T": (1, 60, 3600, 86400, 604800, 31557600), "money": (1, .01), "month": (1, 12)}


def _rates(dim):
    """Every factor that changes this kind of unit into another of the same kind, such as 12 for feet to inches."""
    out = {1.0}
    for k, p in dict(dim).items():
        s = _SCALES.get(k, (1,))
        out = {round_sig(o * (a / b) ** p) for o in out for a in s for b in s}
        if len(out) > 1500:
            break
    if dict(dim) in ({"F": 1, "L": 1}, {"F": 1, "L": -2}):
        out |= {f * m for f in list(out)[:600] for m in (1000, .001)}
    return out - {1.0}


def round_sig(x):
    return float(f"{x:.13g}")


def _with_units(k, o, test):
    ku, ou = k["unit"], o["unit"]
    if ku and ou and ku[0] == ou[0]:
        return test(ku[1] / ou[1])
    r = test(1)
    if r == D and not ou and SCALE.search(str(o.get("unit_text") or "")):
        return U  # our "5 thousand dollars" and a printed 5000 may well be the same
    if ku and ou:
        return U  # different kinds of unit
    if ku or ou:
        u = ku or ou
        if "angle" in u[0] or "pct" in u[0]:
            f = float(mp.pi / 180) if "angle" in u[0] else .01
            r2 = test(f if ku else 1 / f)
            return E if E in (r, r2) else D if r == r2 == D else U
        if r == D and any(test(f) != D for f in _rates(u[0])):
            return U
    return r


def _spread(t, approx, whole_ok=False):
    """How far a printed number may honestly sit from the true value."""
    n = t[1] if t[0] == "neg" else t
    if n[0] == "num" and "e" not in n[1].lower():
        if "." in n[1]:
            return mp.mpf(10) ** -len(n[1].split(".")[1]) / 2
        zeros = len(n[1]) - len(n[1].rstrip("0")) if n[1].strip("0") else 0
        if approx:
            return mp.mpf(10) ** zeros / 2
        return mp.mpf(1) / 2 if whole_ok else mp.mpf(0)
    return None


def _numbers(k, o, tk, to, approx, f, own):
    """Two plain numbers, allowing for rounding."""
    k, o = mp.mpmathify(k), mp.mpmathify(o)
    if mp.isinf(k) or mp.isinf(o):
        return E if k == o else D
    if mp.isnan(k) or mp.isnan(o):
        return U
    k *= f
    d = abs(k - o)
    if d <= mp.mpf(10) ** -10 * max(abs(k), abs(o), mp.mpf(10) ** -6):
        return E
    whole = o == mp.nint(o)
    sk = _spread(tk, approx, not whole)
    if sk is None:
        digits = mathlang.decimals(tk)
        sk = abs(k) * 5 * mp.mpf(10) ** -min(digits) if digits and not own else mp.mpf(0)
    else:
        sk *= abs(f)
    so = _spread(to, False) or mp.mpf(0)
    rounded = sk > 0 or so > 0
    if not rounded:
        return D
    rel = d / max(abs(o), mp.mpf(10) ** -12)
    if d <= (sk + so) * mp.mpf("1.000001"):
        printed_whole = _spread(tk, approx) == 0 and sk > 0 and not own
        return U if printed_whole and rel > .01 else E
    if rel < .007 or d <= sk + 3 * so:
        return U  # rounding part way through can do this
    if abs(k) < abs(o) and k * o > 0 and d < 2 * sk:
        return U  # cut off instead of rounded
    return D


def _flat(v):
    return [y for x in v for y in _flat(x)] if isinstance(v, list) else [v]


def _tree_leaves(t, n):
    return t[1] if t[0] == "tuple" and len(t[1]) == n else [None] * n


def _trees(alts, ot, approx, f, klabel, olabel, own=False):
    try:
        return _any([_one(t, ot, approx, f, klabel, olabel, own) for t in alts])
    except (Unsupported, Undefined, RecursionError):
        return U


def _one(kt, ot, approx, f, klabel, olabel, own):
    if (kt[0] == "rel") != (ot[0] == "rel"):
        if ot[0] == "rel" and klabel:
            return _relations(("rel", "=", ("sym", klabel), kt), ot)
        if kt[0] == "rel" and olabel:
            return _relations(kt, ("rel", "=", ("sym", olabel), ot))
        return U
    if kt[0] == "rel":
        return _relations(kt, ot) if kt[1] == ot[1] == "=" else U
    if kt[0] in ("interval", "union", "and", "or", "set") or ot[0] in ("interval", "union", "and", "or", "set"):
        return E if _to_set(kt) == _to_set(ot) else D
    ks = {s for s in symbols_in(kt) if not s.startswith("unit_")}
    os = {s for s in symbols_in(ot) if not s.startswith("unit_")}
    units = {"unit_i": [mp.mpf(1), mp.mpf(0), mp.mpf(0)], "unit_j": [mp.mpf(0), mp.mpf(1), mp.mpf(0)],
             "unit_k": [mp.mpf(0), mp.mpf(0), mp.mpf(1)]}
    if not ks and not os:
        a, b = numeric.value(kt, units), numeric.value(ot, units)
        if isinstance(a, list) or isinstance(b, list):
            if not (isinstance(a, list) and isinstance(b, list)):
                return U
            a, b = _flat(a), _flat(b)
            while len(a) == 3 and len(b) == 2 and a[2] == 0:
                a = a[:2]
            while len(b) == 3 and len(a) == 2 and b[2] == 0:
                b = b[:2]
            if len(a) != len(b):
                return U
            ta, tb = _tree_leaves(kt, len(a)), _tree_leaves(ot, len(b))
            return _join([_numbers(x, y, p or ("const", "pi"), q or ("const", "pi"), approx, f, own)
                          for x, y, p, q in zip(a, b, ta, tb)])
        if mp.im(a) or mp.im(b):
            return E if abs(a - b) < 1e-12 * (1 + abs(b)) else U
        return _numbers(mp.re(a), mp.re(b), kt, ot, approx, f, own)
    kc, oc = {s for s in ks if CONSTANT.match(s)}, {s for s in os if CONSTANT.match(s)}
    if oc and "C" in oc:
        if not kc:
            # the printed answer left out "+ C". Its slope can still be clearly wrong.
            if ot[0] == "add" and ot[2][0] == "sym" and ot[2][1] in oc and not oc & symbols_in(ot[1]) and len(ks) == 1 and ks == os - oc:
                whole = ("add", kt, ("sym", "C"))
                return D if _families(("sub", ("sym", "y_"), whole), "C", ("sub", ("sym", "y_"), ot), oc.pop(), ks.pop(), "y_") == D else U
            return U
        rest = (ks - kc) | (os - oc)
        if len(oc) == 1 and len(kc) == 1 and len(rest) == 1 and kt[0] != "tuple":
            y = klabel if klabel and klabel == olabel and klabel not in rest else "y_"
            return _families(("sub", ("sym", y), kt), kc.pop(), ("sub", ("sym", y), ot), oc.pop(), rest.pop(), y)
        return U if _sample(kt, ot, ks | os, units, f) != E else E
    if not os and ks or not ks and kt[0] != "num" and kt[0] != "neg" and not _const(kt):
        return U
    if os and ks and not (ks & os):
        return U
    r = _sample(kt, ot, ks | os, units, f)
    if r == D:
        if ks - os and os - ks:
            return U
        if ks - os:
            return U
        if (kt[0] == "tuple" or ot[0] == "tuple") and (ks | os) <= set("tsuvkr"):
            return U  # a curve can be written with many different clocks
        if (ks | os) & WHOLE:
            n = ((ks | os) & WHOLE).pop()
            for shift in ("1", "-1"):
                if _sample(_swap(kt, n, ("add", ("sym", n), ("neg", ("num", "1")) if shift == "-1" else ("num", "1"))), ot,
                           ks | os, units, f) == E:
                    return U  # same list, counted from a different start
    return r


def _swap(t, name, new):
    if t == ("sym", name):
        return new
    if isinstance(t, tuple):
        return tuple(_swap(x, name, new) for x in t)
    if isinstance(t, list):
        return [_swap(x, name, new) for x in t]
    return t


def _sample(kt, ot, names, units, f=1):
    rng = random.Random(7)
    digits = mathlang.decimals(kt) + mathlang.decimals(ot)
    tol = 3 * mp.mpf(10) ** (1 - min(digits)) if digits else mp.mpf(10) ** -12
    if tol > .05:
        tol = mp.mpf(".05")
    same = far = near = 0
    for i in range(60):
        env = dict(units)
        for s in sorted(names):
            env[s] = mp.mpf(rng.randint(1, 9)) if s in WHOLE else mp.mpf(rng.randint(-4000, 4000) if i % 2 else rng.randint(50, 990)) / 997
            if CONSTANT.match(s) and s in "Cc":
                env[s] = mp.mpf(rng.randint(1, 3000)) / 1009
        try:
            a, b = _flat(numeric.value(kt, env)), _flat(numeric.value(ot, env))
        except Undefined:
            continue
        if len(a) == 3 and len(b) == 2 and a[2] == 0:
            a = a[:2]
        if len(a) != len(b):
            return U
        if any(mp.isnan(v) or mp.isinf(v) for v in a + b):
            continue
        if any(abs(mp.im(v)) > 1e-15 for v in a + b):
            continue
        d = max(abs(x * f - y) / max(abs(y), abs(x), mp.mpf(10) ** -8) if max(abs(x), abs(y)) > 1e-9 else mp.mpf(0) for x, y in zip(a, b))
        if d <= tol:
            same += 1
        elif not digits or d > 5 * tol:
            far += 1
        else:
            near += 1
        if same + far + near >= 12:
            break
    total = same + far + near
    if total < 4:
        return U
    if same == total:
        return E
    # equal by chance at a point or two is fine; equal on a whole region is not
    return D if near == 0 and same <= 1 and far >= 4 else U


def _res(rel, env):
    a, b = numeric.value(rel[2], env), numeric.value(rel[3], env)
    if isinstance(a, list) or isinstance(b, list):
        raise Unsupported("vector equation")
    return a - b, abs(a) + abs(b) + mp.mpf(10) ** -6


def _relations(k, o):
    """Do two equations describe the same curve or family?"""
    try:
        return _relations_(k, o)
    except (Unsupported, Undefined, RecursionError):
        return U


def _relations_(k, o):
    ks, os = symbols_in(k), symbols_in(o)
    kc, oc = {s for s in ks if CONSTANT.match(s)}, {s for s in os if CONSTANT.match(s)}
    if "C" in oc or kc - os:
        v = (ks - kc) | (os - oc)
        if len(kc) != 1 or len(oc) != 1 or len(v) != 2:
            return U
        y = "y" if "y" in v else sorted(v)[-1]
        x = (v - {y}).pop()
        return _families(("sub", k[2], k[3]), kc.pop(), ("sub", o[2], o[3]), oc.pop(), x, y)
    if ks != os or not ks:
        return U
    if any(s in ks for s in ("dx", "dy", "dt")):
        return _ratio(k, o, ks)
    y = "y" if "y" in ks else "z" if "z" in ks else sorted(ks)[-1]
    one, two = _on_curve(o, k, ks, y), _on_curve(k, o, ks, y)
    if one == two:
        return one
    return U


def _ratio(k, o, names):
    rng, seen = random.Random(3), []
    for _ in range(12):
        env = {s: mp.mpf(rng.randint(50, 990)) / 997 for s in names}
        try:
            a, b = _res(k, env)[0], _res(o, env)[0]
        except Undefined:
            continue
        if abs(b) > 1e-9:
            seen.append(a / b)
    if len(seen) >= 6 and max(abs(r - seen[0]) for r in seen) < 1e-9 * abs(seen[0]):
        return E
    return U


BRANCHY = {"ln", "log", "asin", "acos", "atan", "asec", "acsc", "acot", "asinh", "acosh", "atanh", "sqrt", "root", "cbrt"}


def _on_curve(src, test, names, y):
    """Take points on `src` and see whether they satisfy `test`."""
    rng = random.Random(11)
    digits = mathlang.decimals(src) + mathlang.decimals(test)
    tol = 3 * mp.mpf(10) ** (1 - min(digits)) if digits else mp.mpf(10) ** -9
    branchy = any(n[0] == "call" and n[1] in BRANCHY for r in (src, test) for n in walk(r))
    for real in (True, False):
        hit = miss = 0
        if not real and branchy:
            return U
        for i in range(30):
            env = {s: mp.mpf(rng.randint(-2000, 2000)) / 997 for s in names if s != y}
            start = mp.mpf(rng.randint(-4000, 4000)) / 997
            if not real:
                start = mp.mpc(start, 1 + rng.random())
            try:
                root = mp.findroot(lambda v: _res(src, {**env, y: v})[0], start, maxsteps=40, tol=1e-18)
                if real and abs(mp.im(root)) > 1e-12:
                    continue
                at = {**env, y: mp.re(root) if real else root}
                r, scale = _res(src, at)
                if abs(r) > 1e-9 * scale:
                    continue
                r, scale = _res(test, at)
            except (Undefined, ValueError, ZeroDivisionError, OverflowError, TypeError):
                continue
            if abs(r) <= tol * scale:
                hit += 1
            elif abs(r) > 20 * tol * scale:
                miss += 1
            if hit + miss >= 10:
                break
        if hit + miss >= 5:
            return E if not miss else D if hit == 0 else U
    return U


def _slope(F, c, x, y, X, Y):
    """Slope at (X, Y) of the member of the family F(x, y, c) = 0 through that point."""
    g = lambda cv: numeric.value(F, {x: X, y: Y, c: cv})
    for start in (1, -2, 0.3):
        try:
            cv = mp.findroot(g, mp.mpf(start), maxsteps=40, tol=1e-18)
            if abs(mp.im(cv)) > 1e-12:
                continue
            fx = mp.diff(lambda v: numeric.value(F, {x: v, y: Y, c: cv}), X)
            fy = mp.diff(lambda v: numeric.value(F, {x: X, y: v, c: cv}), Y)
            if abs(fy) < 1e-12:
                return None
            s = -fx / fy
            if mp.isnan(s) or mp.isinf(s) or abs(mp.im(s)) > 1e-10:
                return None
            return s
        except (Undefined, ValueError, ZeroDivisionError, OverflowError, TypeError):
            continue
    return None


def _families(Fk, ck, Fo, co, x, y):
    if ck in (x, y) or co in (x, y):
        return U
    rng = random.Random(5)
    digits = mathlang.decimals(Fk) + mathlang.decimals(Fo)
    tol = 3 * mp.mpf(10) ** (1 - min(digits)) if digits else mp.mpf(10) ** -7
    hit = miss = 0
    for i in range(24):
        X = mp.mpf(rng.randint(100, 2500)) / 997
        Y = mp.mpf(rng.randint(-2500, 2500) if i % 2 else rng.randint(100, 900)) / 997
        a, b = _slope(Fk, ck, x, y, X, Y), _slope(Fo, co, x, y, X, Y)
        if a is None or b is None:
            continue
        d = abs(a - b) / max(abs(a), abs(b), mp.mpf(10) ** -6)
        if d < tol:
            hit += 1
        else:
            miss += 1
        if hit + miss >= 8:
            break
    if hit + miss < 4:
        return U
    return E if not miss else D if not hit else U


# ---------- intervals ----------

def _to_set(t):
    """A list of pieces (lo, hi, lo_closed, hi_closed) with ends as rounded numbers."""
    k = t[0]
    num = lambda x: mp.nstr(numeric.value(x, {}), 12)
    if k == "interval":
        lo, hi = num(t[1]), num(t[2])
        return [(lo, hi, t[3] and "inf" not in lo, t[4] and "inf" not in hi)]
    if k in ("union", "or", "set"):
        return sorted(p for c in t[1] for p in _to_set(c))
    if k == "rel" and t[1] in ("<", "<=", ">", ">="):
        a, b, op = t[2], t[3], t[1]
        if a[0] != "sym":
            a, b, op = b, a, op.translate(str.maketrans("<>", "><"))
        if a[0] != "sym" or symbols_in(b):
            raise Unsupported("inequality")
        v = num(b)
        return [("-inf", v, False, op == "<=")] if op[0] == "<" else [(v, "+inf", op == ">=", False)]
    if k == "and" and len(t[1]) == 2:
        a, b = _to_set(t[1][0]), _to_set(t[1][1])
        if len(a) == len(b) == 1:
            low = a[0] if a[0][1] == "+inf" else b[0]
            high = b[0] if low is a[0] else a[0]
            if low[1] == "+inf" and high[0] == "-inf":
                return [(low[0], high[1], low[2], high[3])]
    raise Unsupported("set")


def _intervals(k, ot):
    try:
        mine = _to_set(ot)
        if k["word"] == "allreals":
            theirs = [("-inf", "+inf", False, False)]
        elif k["ops"]:
            segs = [latex.readings(s) for s in k["segs"]]
            if any(len(s) != 1 for s in segs):
                return U
            rels = [("rel", op, segs[i][0], segs[i + 1][0]) for i, op in enumerate(k["ops"])]
            theirs = _to_set(rels[0] if len(rels) == 1 else ("and", rels))
        else:
            raw = k["segs"][0] if len(k["segs"]) == 1 else ""
            theirs = []
            for piece in latex.split_top(raw.replace("U", r"\cup "), [r"\cup"])[0]:
                piece = latex.tidy(piece).strip()
                m = re.fullmatch(r"([(\[])(.*)([)\]])", piece, re.S)
                ends = latex.split_top(m[2], [","])[0] if m else []
                if len(ends) != 2:
                    return U
                a, b = latex.readings(ends[0]), latex.readings(ends[1])
                theirs += _to_set(("interval", a[0], b[0], m[1] == "[", m[3] == "]"))
            theirs.sort()
    except (Unsupported, Undefined):
        return U
    norm = lambda s: [(a.replace("+", ""), b.replace("+", ""), c, d) for a, b, c, d in s]
    return E if norm(theirs) == norm(mine) else D
