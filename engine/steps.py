"""Finds the first line in a student's working that is clearly wrong.

Three things can be checked without guessing:
  40 - 6 = 36            the two sides are different numbers
  3x = 32                our proven value of x does not fit this line, though it fits an earlier one or x is in the question
  2(x + 3) = 2x + 3      the left side equals our answer and the right side does not
If a line that makes a claim cannot be read, a later mistake may not be the first one, so nothing is reported.
"""
import re

from . import answers, latex, mathlang, numeric
from .mathlang import Unsupported, symbols_in
from .numeric import Undefined

CLAIM = re.compile(r"\d.*(?:=|\\approx|<|>|\b(?:is|are|equals?|gives?|gets?|so)\b)|=.*\d|(?:\b(?:is|are|equals?|gives?|gets?|so)\b).*\d", re.I)


def _lines(text):
    out, carry = [], ""
    for raw in (text or "").replace("\\\\", "\n").split("\n"):
        line = re.sub(r"^\s*(?:step\s*\d+\s*[:.)-]\s*|\d+[.)]\s+(?=\S))", "", raw, flags=re.I).strip()
        if not line:
            continue
        line = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", line)
        line = re.sub(r"(?<=\d)\s*[xX\u00d7]\s*(?=\d)", " * ", line)  # 3 x 4 is a times sign
        if line.startswith("=") and carry:
            line = carry + " " + line  # carries on from the line above
        carry = re.split(r"=|\\approx", line)[-1].strip()
        out.append(line)
    return out


def _ours(parts):
    """(name, numbers) for an answer that is one or more values, or (name, tree) for one formula. Else (None, None)."""
    try:
        mine = answers.ours(parts)
    except (Unsupported, RecursionError):
        return None, None
    names = {p["label"] for p in mine}
    if len(names) != 1 or any(p["word"] or p["tree"] is None for p in mine):
        return None, None
    try:
        if not any(symbols_in(p["tree"]) for p in mine):
            vals = [numeric.value(p["tree"], {}) for p in mine]
            return names.pop(), None if any(isinstance(v, list) for v in vals) else vals
    except (Unsupported, Undefined):
        return None, None
    tree = mine[0]["tree"]
    if len(mine) > 1 or tree[0] not in ("add", "sub", "mul", "div", "pow", "neg", "sym", "call") or "C" in symbols_in(tree):
        return None, None
    return names.pop(), tree


def _run_on(a, b, approx):
    """3*7 = 21*26: a common shorthand that carries the 21 on. Untidy, but not a wrong step."""
    m = re.match(r"\s*(-?\d+(?:\.\d+)?)\s*(?:[-+*/]|\\cdot|\\times|\\div)", b)
    if not m:
        return False
    try:
        lead = latex.readings(m[1])
        return any(answers._trees(lead, t, approx, 1, None, None) != answers.D for t in latex.readings(a))
    except Unsupported:
        return False


def _fits(sides, name, value):
    """Does our value make this equation true? "yes", "no" or None when it is too close or cannot be worked out."""
    said = set()
    for a in sides[0]:
        for b in sides[1]:
            rel = ("rel", "=", a, b)
            digits = mathlang.decimals(rel)
            tol = 3 * 10.0 ** (1 - min(digits)) if digits else 1e-9
            try:
                gap, size = answers._res(rel, {name: value})
            except (Unsupported, Undefined):
                return None
            said.add("yes" if abs(gap) <= tol * size else "no" if abs(gap) > 20 * tol * size else None)
    return "yes" if "yes" in said else "no" if said == {"no"} else None


def first_bad_step(text, parts=None, question=""):
    """The first line that is clearly wrong, in the student's own words, or None."""
    lines = _lines(text)
    name, ours = _ours(parts) if parts else (None, None)
    values = ours if isinstance(ours, list) else None
    formula = ours if isinstance(ours, tuple) else None
    # x in the student's lines is only our x when it is a letter the question itself uses
    known = {name} if values and name and re.fullmatch(r"[b-zB-HJ-Z]", name) \
        and re.search(r"(?<![A-Za-z\\])" + name + r"(?![A-Za-z])", question or "") else set()
    for line in lines:
        try:
            read, _ = answers.read(line, True)
            if len(read) != 1 or read[0]["loose"] or read[0]["word"] or any(o not in ("=", "~") for o in read[0]["ops"]):
                raise Unsupported("line")
            p = read[0]
            trees = [latex.readings(s) for s in p["segs"]]
        except (Unsupported, RecursionError):
            if CLAIM.search(line):
                return None
            continue
        names = [set().union(*(symbols_in(t) for t in alts)) for alts in trees]
        for i in range(len(trees) - 1):
            if names[i] or names[i + 1]:
                continue
            same = answers._any([answers._trees(trees[i + 1], t, p["approx"], 1, None, None) for t in trees[i]])
            if same == answers.D and not _run_on(p["segs"][i], p["segs"][i + 1], p["approx"]):
                return f"{p['segs'][i]} = {p['segs'][i + 1]}"
            if same == answers.U:
                return None
        if formula:
            fits = [answers._any([answers._trees([t], formula, p["approx"], 1, None, None) for t in alts]) for alts in trees]
            for one, two in zip(fits, fits[1:]):
                if one == answers.E and two == answers.D:
                    return line
            if any(names) and answers.E not in fits:
                return None  # some other formula, so we cannot tell where a slip started
        if values:
            label = p["label"] if p["label"] and re.fullmatch(r"[a-z]", p["label"]) else None
            used = set().union(*names) | ({label} if label else set())
            if len(used) != 1:
                if used:
                    return None
                continue
            v = used.pop()
            sides = ([[("sym", v)]] if label else []) + trees
            if len(sides) < 2:
                continue
            said = {_fits(pair, v, x) for pair in zip(sides, sides[1:]) for x in values}
            if said == {"yes"}:
                known.add(v)
            elif said == {"no"} and v in known and len(lines) > 1:
                return line
            else:
                return None  # mixed, unclear, or a letter that may stand for something else
    return None
