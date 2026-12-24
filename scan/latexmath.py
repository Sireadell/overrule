"""Read the maths typed in a textbook's source and work out its value.

A small hand-written reader. It never runs anything found in a book: text
becomes a tree of known operations, and only that tree is evaluated. Anything
it does not recognise raises Unsupported, and the caller skips it.
"""
import cmath
import math
import re


class Unsupported(Exception):
    pass


# Shorthand the books define. #1, #2 are the arguments.
MACROS = {
    # decoration only: keep the content
    "highlight": (1, "{#1}"), "firsthighlight": (1, "{#1}"), "secondhighlight": (1, "{#1}"),
    "unhighlight": (1, "{#1}"), "lowlight": (1, "{#1}"), "attention": (1, "{#1}"),
    "nextoperation": (1, "{#1}"), "substitute": (1, "(#1)"), "pinover": (2, "{#1}"),
    "cancelhighlight": (1, "{#1}"), "secondcancelhighlight": (1, "{#1}"),
    "thirdcancelhighlight": (1, "{#1}"), "cancel": (1, "{#1}"), "bcancel": (1, "{#1}"),
    "xcancel": (1, "{#1}"), "boxed": (1, "{#1}"), "overbrace": (1, "{#1}"),
    "underbrace": (1, "{#1}"), "mathbf": (1, "{#1}"), "mathit": (1, "{#1}"),
    "addright": (1, "+{#1}"), "addleft": (1, "{#1}+"), "subtractright": (1, "-{#1}"),
    "divideunder": (2, r"\frac{#1}{#2}"), "divideright": (1, r"\div{#1}"),
    "negate": (1, "-({#1})"), "abs": (1, r"\left|#1\right|"),
    "lz": (2, r"\frac{d#1}{d#2}"), "lzo": (1, r"\frac{d}{d#1}"),
    "lzoo": (2, r"\frac{d}{d#1}\left(#2\right)"),
    "la": (0, r"\langle "), "ra": (0, r"\rangle "), "dfrac": (0, r"\frac "),
    "tfrac": (0, r"\frac "), "dx": (0, r"\Delta x"), "dy": (0, r"\Delta y"),
    "point": (2, "(#1,#2)"), "thet": (0, r"\theta "),
    "fp": (0, "f'"), "fpp": (0, "f''"), "Fp": (0, "F'"), "yp": (0, "y'"), "gp": (0, "g'"),
}
DROP = r"\\(?:displaystyle|textstyle|ds|limits|hskip\s*-?[\d.]+\s*pt|strut|,|;|!|:| |phantom\{[^{}]*\}|primeskip|big[lrm]?|Big[lrm]?|bigg[lrm]?|Bigg[lrm]?|left(?!arrow)|right(?!arrow))(?![A-Za-z])"
FUNCS = {"sin", "cos", "tan", "sec", "csc", "cot", "ln", "arcsin", "arccos", "arctan",
         "sinh", "cosh", "tanh", "sech", "csch", "coth", "exp"}
GREEK = {"theta", "alpha", "beta", "gamma", "phi", "varphi", "rho", "lambda", "mu", "sigma", "omega", "tau"}
SEPS = {r"\quad", r"\qquad", r"\text:and", r"\text:or"}
RELS = {"=": "=", r"\approx": "~", "<": "<", ">": ">", r"\lt": "<", r"\gt": ">",
        r"\le": "<=", r"\leq": "<=", r"\ge": ">=", r"\geq": ">=", r"\ne": "!=", r"\neq": "!="}
OPAQUE = set("fghFGHPQRpqDLMNTVACWIKJSBEUrsv")


def _group(s, i):
    """Return (content, end) for the argument starting at or after i."""
    while i < len(s) and s[i].isspace():
        i += 1
    if i >= len(s):
        raise Unsupported("missing argument")
    if s[i] == "{":
        d = 0
        for j in range(i, len(s)):
            if s[j] == "\\":
                continue
            if s[j] == "{" and s[j - 1] != "\\":
                d += 1
            elif s[j] == "}" and s[j - 1] != "\\":
                d -= 1
                if d == 0:
                    return s[i + 1:j], j + 1
        raise Unsupported("unbalanced braces")
    if s[i] == "\\":
        m = re.match(r"\\(?:[A-Za-z]+|.)", s[i:])
        return m[0], i + len(m[0])
    return s[i], i + 1


def expand(s):
    s = re.sub(r"\\begin\{(aligned|alignedat|split)\}(\[[a-z]\])?(\{\d+\})?|\\end\{(aligned|alignedat|split)\}", " ", s)
    s = re.sub(r"\\(?:multiplyright)(?:\[([^\]]*)\])?", lambda m: r"\mulR{%s}" % (r"\cdot" if m[1] is None else m[1]), s)
    s = re.sub(r"\\(?:multiplyleft)(?:\[([^\]]*)\])?", lambda m: r"\mulL{%s}" % (r"\cdot" if m[1] is None else m[1]), s)
    macros = dict(MACROS, mulR=(2, "#1{#2}"), mulL=(2, "{#2}#1"))
    for _ in range(200):
        for m in re.finditer(r"\\([A-Za-z]+)", s):
            if m[1] in macros:
                n, body = macros[m[1]]
                i, args = m.end(), []
                for _k in range(n):
                    a, i = _group(s, i)
                    args.append(a)
                for k, a in enumerate(args):
                    body = body.replace("#%d" % (k + 1), a)
                s = s[:m.start()] + body + (" " if n == 0 else "") + s[i:]
                break
        else:
            break
    s = re.sub(r"\\(?:color|definecolor)\{[^{}]*\}(\{RGB\}\{[^{}]*\})?", " ", s)
    s = re.sub(DROP, " ", s)
    s = s.replace("{,}", "").replace("\\amp", "&").replace("\\%", "%").replace("\\$", "$")
    s = s.replace(r"\lvert", "|").replace(r"\rvert", "|").replace(r"\vert", "|")
    s = s.replace(r"\lparen", "(").replace(r"\rparen", ")").replace("~", " ")
    return s


TOK = re.compile(r"\s*(\\[A-Za-z]+|\\\\|\\.|\d{1,3}(?:,\d{3})+(?!\d)(?:\.\d+)?|\d+\.\d+|\.\d+|\d+|.)", re.S)


def tokens(s):
    out, i = [], 0
    s = s.strip()
    while i < len(s):
        m = TOK.match(s, i)
        if not m:
            break
        t = m[1]
        if t in (r"\text", r"\textrm", r"\mathrm", r"\operatorname", r"\mbox"):
            a, j = _group(s, m.end())
            a = a.strip()
            out.append("\\" + a if a in FUNCS else "\\text:" + a)
            i = j
            continue
        if not t.isspace():
            out.append(t)
        i = m.end()
    return out


def split_rel(toks):
    """Split at top-level relations -> (segments, relations)."""
    segs, rels, d, cur = [], [], 0, []
    for t in toks:
        if t in "([{" and len(t) == 1 or t in (r"\{", r"\langle"):
            d += 1
        elif t in ")]}" and len(t) == 1 or t in (r"\}", r"\rangle"):
            d -= 1
        if d == 0 and t in RELS:
            segs.append(cur)
            rels.append(RELS[t])
            cur = []
        elif t != "&":
            cur.append(t)
    segs.append(cur)
    return segs, rels


class Parser:
    def __init__(self, toks):
        self.t, self.i = [x for x in toks if x != "&"], 0
        while self.t and (self.t[-1] in ".,;"):
            self.t.pop()

    def peek(self, k=0):
        return self.t[self.i + k] if self.i + k < len(self.t) else None

    def next(self):
        t = self.peek()
        if t is None:
            raise Unsupported("ended early")
        self.i += 1
        return t

    def expect(self, x):
        if self.next() != x:
            raise Unsupported("expected " + x)

    def parse(self):
        if not self.t:
            raise Unsupported("empty")
        e = self.expr()
        if self.peek() is not None:
            raise Unsupported("left over " + self.peek())
        return e

    def expr(self):
        t = self.peek()
        if t in "+-" if t else False:
            self.next()
            e = self.term()
            if t == "-":
                e = ("neg", e)
        else:
            e = self.term()
        while True:
            t = self.peek()
            if t in ("+", "-") and t:
                self.next()
                e = ("add" if t == "+" else "sub", e, self.term())
            elif t == "|" and self.peek(1) == "_":
                self.next()
                e = self.evalbar(e)
            else:
                return e

    def evalbar(self, e):
        self.expect("_")
        lo = self.arg()
        if self.peek() != "^":
            raise Unsupported("evaluation at one point")
        self.next()
        return ("evalbar", e, lo, self.arg())

    def starts_factor(self):
        t = self.peek()
        if t is None:
            return False
        if t == "|" and self.peek(1) == "_":
            return False
        return bool(re.match(r"[\dA-Za-z.({$]", t)) and len(t) >= 1 and t not in (".",) or \
            t[0] == "\\" and (t[1:] in FUNCS or t[1:] in GREEK or t in (
                r"\frac", r"\sqrt", r"\pi", r"\int", r"\binom", r"\langle", r"\iint")) or t == "[" or t == "|" and not self.inabs

    inabs = False

    def term(self):
        e = self.unary()
        while True:
            t = self.peek()
            if t in (r"\cdot", r"\times", "*"):
                self.next()
                r = self.unary()
                e = ("cross" if t == r"\times" else "mul", e, r)
            elif t in ("/", r"\div"):
                self.next()
                e = ("div", e, self.unary())
            elif self.starts_factor():
                if e[0] == "num" and e[1] == int(e[1]) and "." not in e[2] and t == r"\frac":
                    f = self.unary()
                    if f[0] == "div" and f[1][0] == "num" and f[2][0] == "num":
                        e = ("mixed", e, f)
                    else:
                        e = ("mul", e, f)
                else:
                    e = ("mul", e, self.unary())
            else:
                return e

    def unary(self):
        if self.peek() == "-":
            self.next()
            return ("neg", self.unary())
        if self.peek() == "+":
            self.next()
            return self.unary()
        return self.power()

    def arg(self):
        t = self.next()
        if t == "{":
            e = self.expr()
            self.expect("}")
            return e
        if re.fullmatch(r"\d{2,}", t):          # x^23 in TeX means x^2 3
            self.t[self.i - 1] = t[1:]
            self.i -= 1
            return ("num", float(t[0]), t[0])
        self.i -= 1
        return self.atom()

    def power(self):
        e = self.atom()
        while True:
            t = self.peek()
            if t == "^":
                self.next()
                if self.peek() == "{" and self.peek(1) in (r"\prime", r"\circ") or self.peek() in (r"\prime", r"\circ"):
                    raise Unsupported("prime or degree")
                e = ("pow", e, self.arg())
            elif t == "!":
                self.next()
                e = ("fact", e)
            elif t == "%":
                self.next()
                e = ("div", e, ("num", 100.0, "100"))
            elif t == "'":
                raise Unsupported("prime")
            elif t and t.startswith("\\text:"):
                raise Unsupported("unit or words")
            else:
                return e

    def funcarg(self):
        if self.peek() in ("(", "[", "{", "|"):
            return self.power()
        e = self.unary()
        while self.starts_factor() and self.peek()[1:] not in FUNCS and self.peek() not in ("(", "[", r"\int"):
            e = ("mul", e, self.power())
        if self.peek() == "/":
            raise Unsupported("ambiguous function argument")
        return e

    def atom(self):
        t = self.next()
        if t == "$":
            t = self.next()
        if re.fullmatch(r"[\d,]*\.?\d+", t):
            return ("num", float(t.replace(",", "")), t)
        if t in ("(", "["):
            save, self.inabs = self.inabs, False
            e = self.expr()
            self.inabs = save
            c = self.next()
            if c not in (")", "]"):
                raise Unsupported("tuple or interval")
            if t == "[" and c == "]" and self.peek() == "_":
                return self.evalbar(e)
            if t == "[" and c != "]" or t == "(" and c != ")":
                raise Unsupported("interval")
            return e
        if t == "{":
            save, self.inabs = self.inabs, False
            e = self.expr()
            self.inabs = save
            self.expect("}")
            return e
        if t == "|":
            if self.inabs:
                raise Unsupported("nested bars")
            self.inabs = True
            e = self.expr()
            self.expect("|")
            self.inabs = False
            return ("abs", e)
        if t == r"\langle":
            parts = [self.expr()]
            while self.peek() == ",":
                self.next()
                parts.append(self.expr())
            self.expect(r"\rangle")
            return ("vec",) + tuple(parts)
        if t == r"\frac":
            save = self.i
            m = "".join(self.t[self.i:self.i + 8])
            d = re.match(r"\{d\}\{d(\\[a-z]+|[a-z])\}", m)
            if d:
                while self.next() != "}":
                    pass
                while self.next() != "}":
                    pass
                v = d[1].lstrip("\\")
                if self.peek() not in ("(", "["):
                    raise Unsupported("derivative without brackets")
                return ("ddx", v, self.atom())
            if self.t[save:save + 2] == ["{", "d"] or r"\partial" in m:
                raise Unsupported("derivative symbol")
            a = self.arg()
            return ("div", a, self.arg())
        if t == r"\sqrt":
            n = ("num", 2.0, "2")
            if self.peek() == "[":
                self.next()
                n = self.expr()
                self.expect("]")
            return ("root", n, self.arg())
        if t == r"\binom":
            a = self.arg()
            return ("binom", a, self.arg())
        if t == r"\pi":
            return ("const", math.pi)
        if t == r"\int":
            return self.integral()
        if t[0] == "\\" and t[1:] in FUNCS:
            f, p = t[1:], None
            if self.peek() == "^":
                self.next()
                p = self.arg()
            e = self.funcarg()
            if p is not None and p == ("neg", ("num", 1.0, "1")):
                if f not in ("sin", "cos", "tan"):
                    raise Unsupported("inverse")
                return ("fn", "arc" + f, e)
            e = ("fn", f, e)
            return e if p is None else ("pow", e, p)
        if t[0] == "\\" and t[1:] in GREEK:
            return self.name(t[1:])
        if re.fullmatch(r"[A-Za-z]", t):
            return self.name(t)
        raise Unsupported(t)

    def name(self, n):
        if self.peek() == "_":
            self.next()
            if self.peek() == "{":
                self.next()
                sub = ""
                while self.peek() != "}":
                    sub += self.next()
                self.next()
            else:
                sub = self.next()
            n += "_" + sub
        elif n == "e":
            return ("const", math.e)
        if n[0] in OPAQUE and self.peek() in ("(", "["):
            raise Unsupported("named function")
        if self.peek() == "'":
            raise Unsupported("prime")
        return ("var", n)

    def integral(self):
        lo = hi = None
        if self.peek() == "_":
            self.next()
            lo = self.arg()
            self.expect("^")
            hi = self.arg()
        # find the matching d<var> at this depth
        d = nest = 0
        for j in range(self.i, len(self.t) - 1):
            t = self.t[j]
            if t in ("(", "[", "{", r"\langle"):
                d += 1
            elif t in (")", "]", "}", r"\rangle"):
                d -= 1
                if d < 0:
                    break
            elif t == r"\int" and d == 0:
                nest += 1
            elif t == "d" and d == 0 and re.fullmatch(r"[a-z]|\\[a-z]+", self.t[j + 1]):
                if nest:
                    nest -= 1
                    continue
                v = self.t[j + 1].lstrip("\\")
                body = self.t[self.i:j]
                self.i = j + 2
                f = Parser(body).parse() if body else ("num", 1.0, "1")
                return ("indef", f, v) if lo is None else ("int", lo, hi, f, v)
        raise Unsupported("integral without a plain d-variable")


def parse(toks_or_str):
    toks = tokens(expand(toks_or_str)) if isinstance(toks_or_str, str) else toks_or_str
    try:
        return Parser(toks).parse()
    except (IndexError, TypeError, RecursionError) as e:
        raise Unsupported(str(e))


def free(n):
    k = n[0]
    if k == "var":
        return {n[1]}
    if k in ("num", "const"):
        return set()
    if k == "ddx":
        return free(n[2]) | {n[1]}
    if k == "numdiff":
        return free(n[1]) | {n[2]}
    if k == "int":
        return free(n[1]) | free(n[2]) | (free(n[3]) - {n[4]})
    if k == "evalbar":
        return free(n[2]) | free(n[3]) | (free(n[1]) if len(free(n[1])) > 1 else set())
    out = set()
    for c in n[1:]:
        if isinstance(c, tuple):
            out |= free(c)
    return out


def has(n, kind):
    return n[0] == kind or any(isinstance(c, tuple) and has(c, kind) for c in n[1:])


def numbers(n):
    if n[0] == "num":
        return [n[2]]
    return [x for c in n[1:] if isinstance(c, tuple) for x in numbers(c)]


def diff(n, v):
    k = n[0]
    Z, O = ("num", 0.0, "0"), ("num", 1.0, "1")
    if k in ("num", "const", "mixed"):
        return Z
    if k == "var":
        return O if n[1] == v else Z
    if k == "indef":
        if n[2] != v:
            raise Unsupported("other variable")
        return n[1]
    if v not in free(n) and not has(n, "indef"):
        return Z
    if k in ("add", "sub"):
        return (k, diff(n[1], v), diff(n[2], v))
    if k == "neg":
        return ("neg", diff(n[1], v))
    if k in ("mul", "cross"):
        return ("add", ("mul", diff(n[1], v), n[2]), ("mul", n[1], diff(n[2], v)))
    if has(n, "indef"):
        if k == "div" and not has(n[2], "indef") and v not in free(n[2]):
            return ("div", diff(n[1], v), n[2])
        raise Unsupported("indefinite integral inside another operation")
    return ("numdiff", n, v)


FN = {"sin": cmath.sin, "cos": cmath.cos, "tan": cmath.tan, "ln": cmath.log, "exp": cmath.exp,
      "sec": lambda z: 1 / cmath.cos(z), "csc": lambda z: 1 / cmath.sin(z), "cot": lambda z: 1 / cmath.tan(z),
      "arcsin": cmath.asin, "arccos": cmath.acos, "arctan": cmath.atan, "sinh": cmath.sinh, "cosh": cmath.cosh,
      "tanh": cmath.tanh, "sech": lambda z: 1 / cmath.cosh(z), "csch": lambda z: 1 / cmath.sinh(z),
      "coth": lambda z: 1 / cmath.tanh(z)}


def _gl(n):
    xs = []
    for i in range(1, n + 1):
        x = math.cos(math.pi * (i - .25) / (n + .5))
        for _ in range(50):
            p0, p1 = 1.0, x
            for k in range(2, n + 1):
                p0, p1 = p1, ((2 * k - 1) * x * p1 - (k - 1) * p0) / k
            dp = n * (x * p1 - p0) / (x * x - 1)
            dx = p1 / dp
            x -= dx
            if abs(dx) < 1e-15:
                break
        xs.append((x, 2 / ((1 - x * x) * dp * dp)))
    return xs


GL, GL_SMALL = _gl(24), _gl(10)


def ev(n, env, mixed=True):
    k = n[0]
    if k == "num":
        return n[1]
    if k == "const":
        return n[1]
    if k == "var":
        if n[1] not in env:
            raise Unsupported("free " + n[1])
        return env[n[1]]
    E = lambda m: ev(m, env, mixed)
    if k == "mixed":
        return E(n[1]) + E(n[2]) if mixed else E(n[1]) * E(n[2])
    if k in ("add", "sub"):
        a, b = E(n[1]), E(n[2])
        s = 1 if k == "add" else -1
        if isinstance(a, tuple) and isinstance(b, tuple) and len(a) == len(b):
            return tuple(x + s * y for x, y in zip(a, b))
        if isinstance(a, tuple) or isinstance(b, tuple):
            raise Unsupported("vector plus number")
        return a + s * b
    if k == "neg":
        a = E(n[1])
        return tuple(-x for x in a) if isinstance(a, tuple) else -a
    if k in ("mul", "cross"):
        a, b = E(n[1]), E(n[2])
        if isinstance(a, tuple) and isinstance(b, tuple):
            if len(a) != len(b):
                raise Unsupported("sizes")
            if k == "mul":
                return sum(x * y for x, y in zip(a, b))
            if len(a) != 3:
                raise Unsupported("cross")
            return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
        if isinstance(a, tuple):
            return tuple(x * b for x in a)
        if isinstance(b, tuple):
            return tuple(a * x for x in b)
        return a * b
    if k == "div":
        a, b = E(n[1]), E(n[2])
        if isinstance(b, tuple):
            raise Unsupported("divide by vector")
        return tuple(x / b for x in a) if isinstance(a, tuple) else a / b
    if k == "vec":
        return tuple(E(c) for c in n[1:])
    if k == "abs":
        a = E(n[1])
        return math.sqrt(sum(abs(x) ** 2 for x in a)) if isinstance(a, tuple) else abs(a)
    if k == "int":
        lo, hi = E(n[1]), E(n[2])
        if isinstance(lo, complex) or isinstance(hi, complex) or isinstance(lo, tuple):
            lo, hi = getattr(lo, "real", lo), getattr(hi, "real", hi)
        # nested integrals get a coarser grid so whole books stay quick to scan
        depth = env.get("#depth", 0) + (1 if has(n[3], "int") else 0)
        env = dict(env, **{"#depth": 1}) if depth else env
        tot, parts, grid = 0, 1 if depth else 6, GL_SMALL if depth else GL
        for p in range(parts):
            a, b = lo + (hi - lo) * p / parts, lo + (hi - lo) * (p + 1) / parts
            for x, w in grid:
                tot += w * (b - a) / 2 * ev(n[3], dict(env, **{n[4]: (a + b) / 2 + x * (b - a) / 2}), mixed)
        return tot
    if k == "evalbar":
        fv = free(n[1])
        if len(fv) != 1:
            raise Unsupported("bar with several variables")
        v = fv.pop()
        return ev(n[1], dict(env, **{v: E(n[3])}), mixed) - ev(n[1], dict(env, **{v: E(n[2])}), mixed)
    if k in ("ddx", "numdiff"):
        v, e = (n[1], n[2]) if k == "ddx" else (n[2], n[1])
        if v not in env:
            raise Unsupported("free " + v)
        x, h = env[v], 1e-4
        f = lambda t: ev(e, dict(env, **{v: t}), mixed)
        return (8 * (f(x + h) - f(x - h)) - (f(x + 2 * h) - f(x - 2 * h))) / (12 * h)
    a = E(n[2] if k == "fn" else n[1])
    if isinstance(a, tuple):
        raise Unsupported("function of vector")
    if k == "pow":
        b = E(n[2])
        if isinstance(b, tuple):
            raise Unsupported("vector power")
        if isinstance(a, complex) and abs(a.imag) < 1e-14:
            a = a.real
        if isinstance(a, float) and a < 0 and isinstance(b, float) and b != int(b):
            for q in (3, 5, 7):                       # real odd roots, as school books use them
                if abs(b * q - round(b * q)) < 1e-9:
                    return (-1) ** round(b * q) * abs(a) ** b
            return complex(a) ** b
        if abs(b) > 400:
            raise Unsupported("huge power")
        return a ** b
    if k == "root":
        x = E(n[2])
        if isinstance(x, tuple):
            raise Unsupported("root of vector")
        if isinstance(x, complex) and abs(x.imag) < 1e-14:
            x = x.real
        if isinstance(x, complex):
            return x ** (1 / a)
        if x < 0:
            if a == int(a) and int(a) % 2:
                return -(-x) ** (1 / a)
            return 1j * (-x) ** .5 if a == 2 else complex(x) ** (1 / a)
        return x ** (1 / a)
    if k == "fact":
        if a != int(a) or a < 0 or a > 100:
            raise Unsupported("factorial")
        return float(math.factorial(int(a)))
    if k == "binom":
        b = E(n[2])
        return float(math.comb(int(a), int(b)))
    if k == "fn":
        z = FN[n[1]](a)
        return z.real if abs(z.imag) < 1e-13 else z
    raise Unsupported(k)
