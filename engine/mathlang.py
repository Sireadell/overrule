"""The calculator's own small language.

Text becomes a tree of plain tuples, the tree is checked against a whitelist
and size limits, and only then is it turned into SymPy objects. Nothing here
calls eval, exec, sympify or parse_expr, because those can run code.

Tree nodes:
  ("num", "3.50")  ("sym", "x")  ("const", "pi")  ("neg", a)
  ("add"|"sub"|"mul"|"div"|"pow", a, b)  ("call", name, [args])
  ("tuple"|"set"|"list", [items])  ("rel", op, a, b)  ("and"|"or"|"union", [items])
  ("interval", lo, hi, lo_closed, hi_closed)  ("integral", f, var, lo, hi)
  ("call", "subs", [f, var, a]) is f with var replaced by a, written f.subs(var, a)
"""
import ast
import keyword
import math
import re

MAX_TEXT = 1500
MAX_NODES = 400
MAX_DEPTH = 45
MAX_DIGITS = 40
MAX_POWER_DIGITS = 2000
MAX_FACTORIAL = 300


class Unsupported(Exception):
    """The text uses something outside the whitelist or over a limit."""


CONSTS = {"pi": "pi", "Pi": "pi", "PI": "pi", "E": "E", "e": "E", "oo": "oo", "inf": "oo", "infinity": "oo", "I": "I"}
# name -> (fewest args, most args)
FUNCS = {n: (1, 1) for n in (
    "sin cos tan sec csc cot asin acos atan acot asec acsc sinh cosh tanh sech csch coth "
    "asinh acosh atanh acoth asech acsch exp ln sqrt cbrt Abs factorial floor ceiling erf det norm").split()}
FUNCS.update({"log": (1, 2), "root": (2, 2), "binomial": (2, 2), "atan2": (2, 2), "Min": (1, 8), "Max": (1, 8),
              "integrate": (2, 4), "diff": (2, 4), "limit": (3, 4), "Sum": (2, 2), "Product": (2, 2),
              "solve": (2, 2), "cross": (2, 2), "dot": (2, 2), "gcd": (2, 2), "lcm": (2, 2)})
SAME_VALUE = {"factor", "expand", "simplify", "together", "cancel", "apart", "Integer", "N"}  # these only change how it looks
ALIASES = {"arcsin": "asin", "arccos": "acos", "arctan": "atan", "arccot": "acot", "arcsec": "asec", "arccsc": "acsc",
           "arcsinh": "asinh", "arccosh": "acosh", "arctanh": "atanh", "abs": "Abs", "ceil": "ceiling",
           "summation": "Sum", "product": "Product", "Integral": "integrate", "Derivative": "diff", "Limit": "limit",
           "Sqrt": "sqrt", "min": "Min", "max": "Max", "C": "binomial"}
NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,15}\Z")
_BIN = {ast.Add: "add", ast.Sub: "sub", ast.Mult: "mul", ast.Div: "div", ast.Pow: "pow"}
_REL = {ast.Eq: "=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.NotEq: "!="}


def parse(text):
    """Read calculator syntax (Python-like) into a tree."""
    if not isinstance(text, str) or not text.strip():
        raise Unsupported("empty")
    if len(text) > MAX_TEXT:
        raise Unsupported("too long")
    src = text.strip().replace("^", "**").replace("\u2212", "-").replace("\u03c0", "pi").replace("\u221e", "oo")
    # a lone "=" is an equation, not an assignment
    src = re.sub(r"(?<![<>=!])=(?!=)", "==", src)
    src = re.sub(r"(?<![\w.)\]])lambda(?!\w)", "lamda", src)
    src = _side_by_side(src)
    if "\n" in src or _nesting(src) > MAX_DEPTH:
        raise Unsupported("shape")
    try:
        body = ast.parse(src, mode="eval").body
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        raise Unsupported("syntax")
    tree = _conv(body, src, 0)
    check_limits(tree)
    return tree


def _side_by_side(src):
    """(m-10)(m+4), 2(m+4) and 3x mean "times".

    Left unread, because the meaning is unclear: anything after a "/", and a power such as e**2x.
    1.0e+5 and 2e-5 are plain numbers, not "times e".
    """
    head, slash, tail = src.partition("/")
    head = re.sub(r"\)\s*\(", ")*(", head)
    number_then = r"(\*\*\s*|\^\s*)?(?<![\w.])(\d+(?:\.\d+)?)\s*(?=\(|(?![eE][+-]\d)[a-zA-Z](?!\w))"
    head = re.sub(number_then, lambda m: m[0] if m[1] else m[2] + "*", head)
    return head + slash + tail


def _nesting(s):
    d = m = 0
    for ch in s:
        d += ch in "([{"
        d -= ch in ")]}"
        m = max(m, d)
    return max(m, len(re.findall(r"[-+~]{%d,}" % MAX_DEPTH, s)) * (MAX_DEPTH + 1))


def _conv(n, src, depth):
    if depth > 200:
        raise Unsupported("depth")
    go = lambda x: _conv(x, src, depth + 1)
    if isinstance(n, ast.Constant):
        if type(n.value) in (int, float):
            raw = ast.get_source_segment(src, n) or repr(n.value)
            return number(raw)
        raise Unsupported("constant")
    if isinstance(n, ast.Name):
        if n.id in CONSTS:
            return ("const", CONSTS[n.id])
        if not NAME.match(n.id) or n.id in FUNCS:
            raise Unsupported("name")
        return ("sym", n.id)
    if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
        v = go(n.operand)
        return ("neg", v) if isinstance(n.op, ast.USub) else v
    if isinstance(n, ast.BinOp):
        if type(n.op) not in _BIN:
            raise Unsupported("operator")
        return (_BIN[type(n.op)], go(n.left), go(n.right))
    if isinstance(n, ast.Tuple):
        return ("tuple", [go(x) for x in n.elts])
    if isinstance(n, ast.List):
        return ("list", [go(x) for x in n.elts])
    if isinstance(n, ast.Set):
        return ("set", [go(x) for x in n.elts])
    if isinstance(n, ast.BoolOp):
        return ("and" if isinstance(n.op, ast.And) else "or", [go(x) for x in n.values])
    if isinstance(n, ast.Compare):
        items, left = [], go(n.left)
        for op, right in zip(n.ops, n.comparators):
            if type(op) not in _REL:
                raise Unsupported("relation")
            r = go(right)
            items.append(("rel", _REL[type(op)], left, r))
            left = r
        return items[0] if len(items) == 1 else ("and", items)
    if isinstance(n, ast.Call):
        if isinstance(n.func, ast.Attribute) and not n.keywords:
            # only two written forms, both read by us: f.subs(x, 2) and f.doit()
            if n.func.attr == "subs" and len(n.args) == 2 and isinstance(n.args[0], ast.Name):
                f, v, at = go(n.func.value), go(n.args[0]), go(n.args[1])
                if v[0] != "sym":
                    raise Unsupported("variable")
                return ("call", "subs", [f, v, at])
            if n.func.attr in ("doit", "simplify", "evalf") and not n.args:
                return go(n.func.value)
            raise Unsupported("call")
        if not isinstance(n.func, ast.Name) or n.keywords:
            raise Unsupported("call")
        name = n.func.id
        if name in SAME_VALUE and len(n.args) == 1:
            return go(n.args[0])
        if name == "Rational" and len(n.args) == 2:
            return ("div", go(n.args[0]), go(n.args[1]))
        if name == "Eq" and len(n.args) == 2:
            return ("rel", "=", go(n.args[0]), go(n.args[1]))
        if name == "Interval" and 2 <= len(n.args) <= 4:
            flags = []
            for f in n.args[2:]:
                if not (isinstance(f, ast.Constant) and type(f.value) in (bool, int)):
                    raise Unsupported("interval")
                flags.append(bool(f.value))
            flags += [False] * (2 - len(flags))
            return ("interval", go(n.args[0]), go(n.args[1]), not flags[0], not flags[1])
        if name in ("Union", "And", "Or"):
            return (name.lower(), [go(a) for a in n.args])
        if name in ("vector", "Matrix", "Vector", "Tuple"):
            args = [go(a) for a in n.args]
            if len(args) == 1 and args[0][0] in ("list", "tuple"):
                args = args[0][1]
            return ("tuple", args)
        name = ALIASES.get(name, name)
        if name not in FUNCS:
            raise Unsupported("function")
        args = n.args
        # direction of a limit may come as '+' or '-'
        if name == "limit" and len(args) == 4:
            d = args[3]
            if not (isinstance(d, ast.Constant) and d.value in ("+", "-")):
                raise Unsupported("limit")
            return ("call", "limit", [go(a) for a in args[:3]] + [("dir", d.value)])
        lo, hi = FUNCS[name]
        if not lo <= len(args) <= hi:
            raise Unsupported("arguments")
        return ("call", name, [go(a) for a in args])
    raise Unsupported(type(n).__name__)


def number(raw):
    raw = raw.replace("_", "")
    m = re.fullmatch(r"(\d*\.?\d*)(?:[eE]([+-]?\d+))?", raw)
    if not m or not re.search(r"\d", m[1]) or len(raw) > MAX_DIGITS or (m[2] and abs(int(m[2])) > 300):
        raise Unsupported("number")
    return ("num", raw)


def children(t):
    k = t[0]
    if k in ("num", "sym", "const", "dir"):
        return []
    if k == "call":
        return t[2]
    if k in ("tuple", "set", "list", "and", "or", "union"):
        return t[1]
    if k == "rel":
        return [t[2], t[3]]
    if k == "interval":
        return [t[1], t[2]]
    if k == "integral":
        return [t[1], t[3], t[4]]
    return list(t[1:])


def walk(t):
    stack = [t]
    while stack:
        n = stack.pop()
        yield n
        stack.extend(children(n))


def check_limits(tree):
    count, stack = 0, [(tree, 0)]
    while stack:
        n, d = stack.pop()
        count += 1
        if count > MAX_NODES or d > MAX_DEPTH:
            raise Unsupported("too big")
        stack.extend((c, d + 1) for c in children(n))
    # stacked powers are how a short text becomes an enormous number
    def tower(n):
        inner = max([tower(c) for c in children(n)] or [0])
        return inner + (n[0] == "pow")
    if tower(tree) > 6:
        raise Unsupported("powers")


def symbols_in(tree):
    bound = set()
    names = set()
    for n in walk(tree):
        if n[0] == "sym":
            names.add(n[1])
        if n[0] == "integral":
            bound.add(n[2])
        if n[0] == "call" and n[1] in ("integrate", "Sum", "Product"):
            for a in n[2][1:]:
                if a[0] == "tuple" and len(a[1]) == 3 and a[1][0][0] == "sym":
                    bound.add(a[1][0][1])
        if n[0] == "call" and n[1] in ("limit", "solve", "subs") and n[2][1][0] == "sym":
            bound.add(n[2][1][1])
        if n[0] == "call" and n[1] == "solve" and n[2][1][0] in ("tuple", "list"):
            bound |= {a[1] for a in n[2][1][1] if a[0] == "sym"}
    return names - bound


def decimals(tree):
    """Significant digits of every decimal number in the tree."""
    out = []
    for n in walk(tree):
        if n[0] == "num" and "." in n[1]:
            digits = re.sub(r"[eE].*", "", n[1]).replace(".", "").lstrip("0")
            out.append(max(1, len(digits)))
    return out


# ---------- tree -> SymPy ----------

def build(tree):
    import sympy as sp

    def var(n):
        if n[0] != "sym":
            raise Unsupported("variable")
        return sp.Symbol(n[1], real=True)

    def power(a, b):
        if b.is_number and a.is_number:
            try:
                bv, av = abs(complex(b.evalf(15))), abs(complex(a.evalf(15)))
            except (TypeError, ValueError, OverflowError):
                raise Unsupported("power")
            size = bv * abs(math.log10(av)) if av > 0 else 0
            if size > MAX_POWER_DIGITS or bv > 1e5:
                raise Unsupported("power")
        elif b.is_number and b.is_finite and abs(complex(b.evalf(15))) > 1000:
            raise Unsupported("power")
        return sp.Pow(a, b)

    def go(n):
        k = n[0]
        if k == "num":
            return sp.Rational(n[1])
        if k == "sym":
            return sp.Symbol(n[1], real=True)
        if k == "const":
            return {"pi": sp.pi, "E": sp.E, "oo": sp.oo, "I": sp.I}[n[1]]
        if k == "neg":
            return vec1(go(n[1]), lambda v: -v)
        if k in ("add", "sub", "mul", "div", "pow"):
            a, b = go(n[1]), go(n[2])
            if isinstance(a, sp.Tuple) or isinstance(b, sp.Tuple):
                return vec2(k, a, b)
            if k == "add":
                return a + b
            if k == "sub":
                return a - b
            if k == "mul":
                return a * b
            if k == "div":
                if b == 0:
                    raise Unsupported("division by zero")
                return a / b
            return power(a, b)
        if k in ("tuple", "list"):
            return sp.Tuple(*[go(x) for x in n[1]])
        if k == "integral":
            v = sp.Symbol(n[2], real=True)
            return sp.Integral(go(n[1]), (v, go(n[3]), go(n[4])))
        if k == "call":
            return call(n[1], n[2])
        raise Unsupported(k)

    def vec1(v, f):
        return sp.Tuple(*[vec1(x, f) for x in v]) if isinstance(v, sp.Tuple) else f(v)

    def vec2(k, a, b):
        ta, tb = isinstance(a, sp.Tuple), isinstance(b, sp.Tuple)
        if ta and tb and k in ("add", "sub") and len(a) == len(b):
            return sp.Tuple(*[x + y if k == "add" else x - y for x, y in zip(a, b)])
        if k == "mul" and ta != tb:
            v, s = (a, b) if ta else (b, a)
            return vec1(v, lambda x: x * s)
        if k == "div" and ta and not tb and b != 0:
            return vec1(a, lambda x: x / b)
        raise Unsupported("vector")

    def rng(a):
        if a[0] != "tuple" or len(a[1]) != 3:
            raise Unsupported("range")
        return (var(a[1][0]), go(a[1][1]), go(a[1][2]))

    def system(eqs, names):
        """Several equations at once. A tuple in the order of the names, or a tuple of those."""
        if eqs[0] not in ("tuple", "list") or not 2 <= len(eqs[1]) <= 4 or not 2 <= len(names[1]) <= 4:
            raise Unsupported("system")
        if any(e[0] != "rel" or e[1] != "=" for e in eqs[1]):
            raise Unsupported("system")
        vs = [var(n) for n in names[1]]
        found = sp.solve([go(e[2]) - go(e[3]) for e in eqs[1]], vs, dict=True)
        if any(set(f) != set(vs) or any(x.free_symbols & set(vs) for x in f.values()) for f in found):
            raise Unsupported("system")
        return sp.Tuple(*[sp.Tuple(*[f[v] for v in vs]) for f in found])

    def inequality(e, v):
        """3*x + 2 > 5, or both halves of -3 < 2*x + 1 <= 5, as a set of numbers."""
        if e[0] == "and":
            return sp.Intersection(*[inequality(x, v) for x in e[1]])
        if e[0] != "rel" or e[1] not in ("<", "<=", ">", ">="):
            raise Unsupported("inequality")
        a, b = go(e[2]), go(e[3])
        r = {"<": sp.Lt, "<=": sp.Le, ">": sp.Gt, ">=": sp.Ge}[e[1]](a, b)
        if (a - b).free_symbols != {v}:
            raise Unsupported("inequality")
        if r in (sp.true, sp.false):
            return sp.S.Reals if r == sp.true else sp.S.EmptySet
        return sp.solve_univariate_inequality(r, v, relational=False)

    def call(name, args):
        if name == "integrate":
            f = go(args[0])
            if isinstance(f, sp.Tuple):
                raise Unsupported("vector")
            return sp.Integral(f, *[rng(a) if a[0] == "tuple" else var(a) for a in args[1:]])
        if name == "diff":
            f, rest, vs = go(args[0]), args[1:], []
            for a in rest:
                if a[0] == "num" and vs and a[1].isdigit() and 0 < int(a[1]) <= 6:
                    vs += [vs[-1]] * (int(a[1]) - 1)
                else:
                    vs.append(var(a))
            return vec1(f, lambda x: sp.diff(x, *vs))
        if name == "limit":
            d = args[3][1] if len(args) == 4 else "+-"
            to = go(args[2])
            if to in (sp.oo, -sp.oo):
                d = "-" if to == sp.oo else "+"
            return sp.Limit(go(args[0]), var(args[1]), to, dir=d)
        if name in ("Sum", "Product"):
            return getattr(sp, name)(go(args[0]), rng(args[1]))
        if name == "subs":
            f, v, at = go(args[0]), var(args[1]), go(args[2])
            if isinstance(at, sp.Tuple) or not at.is_finite:
                raise Unsupported("value")
            return vec1(f, lambda x: x.doit().subs(v, at))
        if name == "solve" and args[1][0] in ("tuple", "list"):
            return system(args[0], args[1])
        if name == "solve":
            v = var(args[1])
            e = args[0]
            if e[0] == "and" or (e[0] == "rel" and e[1] != "="):
                return inequality(e, v)
            e = go(e[2]) - go(e[3]) if e[0] == "rel" and e[1] == "=" else go(e)
            return sp.Tuple(*sp.solve(e, v))
        vals = [go(a) for a in args]
        if name in ("gcd", "lcm"):
            if any(isinstance(v, sp.Tuple) or not v.is_Integer for v in vals):
                raise Unsupported("whole numbers")
            return getattr(sp, name)(*vals)
        if name in ("cross", "dot"):
            a, b = vals
            if not (isinstance(a, sp.Tuple) and isinstance(b, sp.Tuple) and len(a) == len(b)):
                raise Unsupported("vector")
            if name == "dot":
                return sum(x * y for x, y in zip(a, b))
            if len(a) != 3:
                raise Unsupported("vector")
            return sp.Tuple(a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
        if name == "norm":
            if not isinstance(vals[0], sp.Tuple):
                return sp.Abs(vals[0])
            return sp.sqrt(sum(x**2 for x in vals[0]))
        if name == "det":
            return sp.Matrix([list(r) for r in vals[0]]).det()
        if any(isinstance(v, sp.Tuple) for v in vals):
            raise Unsupported("vector")
        if name == "cbrt":
            return sp.real_root(vals[0], 3) if vals[0].is_number else sp.Pow(vals[0], sp.Rational(1, 3))
        if name == "root":
            return power(vals[0], 1 / vals[1])
        if name in ("factorial", "binomial"):
            if vals[0].is_number and not (vals[0].is_integer and abs(vals[0]) <= MAX_FACTORIAL):
                raise Unsupported("factorial")
        if name == "exp":
            return power(sp.E, vals[0])
        if name == "ln":
            name = "log"
        return getattr(sp, name)(*vals)

    return go(tree)


# ---------- tree -> a script anyone can run ----------

_TAKEN = {"S", "N", "I", "E", "O", "Q", "C", "pi", "oo", "result"} | set(keyword.kwlist)


def _safe(name):
    return name + "_" if name in _TAKEN and name != "C" else name


def to_source(t):
    """Write the tree back as SymPy source. Built only from whitelisted nodes."""
    k = t[0]
    s = to_source
    if k == "num":
        return f"Rational('{t[1]}')" if not t[1].isdigit() else t[1]
    if k == "sym":
        return _safe(t[1])
    if k == "const":
        return t[1]
    if k == "neg":
        return f"-({s(t[1])})" if t[1][0] in ("add", "sub", "neg") else f"-{s(t[1])}"
    if k in ("add", "sub", "mul", "div", "pow"):
        op, level = {"add": (" + ", 1), "sub": (" - ", 1), "mul": ("*", 2), "div": ("/", 2), "pow": ("**", 3)}[k]
        rank = {"add": 1, "sub": 1, "mul": 2, "div": 2, "neg": 1, "pow": 3}
        a, b = s(t[1]), s(t[2])
        if t[1][0] == "num" and t[1][1].isdigit() and k in ("div", "pow"):
            a = f"Integer({a})"
        elif rank.get(t[1][0], 9) < level or (k == "pow" and t[1][0] == "pow"):
            a = f"({a})"
        if rank.get(t[2][0], 9) < level or (k in ("sub", "div") and rank.get(t[2][0], 9) == level):
            b = f"({b})"
        return a + op + b
    if k in ("tuple", "list", "set"):
        return "(" + ", ".join(map(s, t[1])) + ("," if len(t[1]) == 1 else "") + ")"
    if k == "rel" and t[1] == "=":
        return f"Eq({s(t[2])}, {s(t[3])})"
    if k == "rel" and t[1] in ("<", "<=", ">", ">="):
        return f"{s(t[2])} {t[1]} {s(t[3])}"
    if k == "integral":
        return f"integrate({s(t[1])}, ({_safe(t[2])}, {s(t[3])}, {s(t[4])}))"
    if k == "dir":
        return f"'{t[1]}'"
    if k == "call":
        if t[1] == "solve" and t[2][0][0] in ("rel", "and") and t[2][0][1] != "=":
            halves = t[2][0][1] if t[2][0][0] == "and" else [t[2][0]]
            sets = [f"solve_univariate_inequality({s(h)}, {s(t[2][1])}, relational=False)" for h in halves]
            return sets[0] + "".join(f".intersect({x})" for x in sets[1:])
        name, args = t[1], [s(a) for a in t[2]]
        if name == "subs":
            return f"({args[0]}).subs({args[1]}, {args[2]})"
        if name == "limit" and len(args) == 3 and t[2][2] not in (("const", "oo"), ("neg", ("const", "oo"))):
            args.append("'+-'")
        if name == "cross":
            return f"tuple(Matrix({args[0]}).cross(Matrix({args[1]})))"
        if name == "dot":
            return f"Matrix({args[0]}).dot(Matrix({args[1]}))"
        if name == "norm":
            return f"Matrix({args[0]}).norm()"
        if name == "det":
            return f"Matrix({args[0]}).det()"
        if name == "Sum":
            name = "summation"
        if name == "Product":
            name = "product"
        return f"{name}({', '.join(args)})"
    raise Unsupported(k)


def to_script(tree):
    names = sorted(symbols_in(tree) | {n[1] for n in walk(tree) if n[0] == "sym"} |
                   {n[2] for n in walk(tree) if n[0] == "integral"})
    lines = ["from sympy import *"]
    if names:
        safe = [_safe(n) for n in names]
        lines.append(f"{', '.join(safe)} = symbols('{' '.join(names)}', real=True)")
    lines.append(f"result = {to_source(tree)}")
    lines.append("print(result)")
    if tree[0] not in ("tuple", "list", "set") and not (tree[0] == "call" and tree[1] in ("solve", "cross")):
        lines.append("print(N(result))")
    return "\n".join(lines)
