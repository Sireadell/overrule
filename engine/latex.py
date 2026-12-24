"""Reads maths as people write it (LaTeX or plain typing) into the calculator tree.

A hand-written reader with a fixed list of known commands. Where handwriting
habits leave two honest readings, such as 1/2x or 3\\frac12, `readings`
returns both, and the comparison only calls something wrong if every reading
is wrong.
"""
import re

from .mathlang import CONSTS, Unsupported, check_limits, number

MAX_LEN = 1500
FUNC = {"sin", "cos", "tan", "sec", "csc", "cot", "sinh", "cosh", "tanh", "sech", "csch", "coth", "ln", "log", "exp",
        "arcsin", "arccos", "arctan", "arccot", "arcsec", "arccsc", "asin", "acos", "atan", "arcsinh", "arccosh",
        "arctanh", "asinh", "acosh", "atanh", "abs", "sqrt", "cbrt", "det"}
TREE_NAME = {"arcsin": "asin", "arccos": "acos", "arctan": "atan", "arccot": "acot", "arcsec": "asec",
             "arccsc": "acsc", "arcsinh": "asinh", "arccosh": "acosh", "arctanh": "atanh", "abs": "Abs"}
INVERSE = {"sin": "asin", "cos": "acos", "tan": "atan", "sec": "asec", "csc": "acsc", "cot": "acot",
           "sinh": "asinh", "cosh": "acosh", "tanh": "atanh", "sech": "asech", "csch": "acsch", "coth": "acoth"}
GREEK = set("alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta kappa lambda mu nu xi rho sigma tau "
            "phi varphi chi psi omega Gamma Delta Theta Lambda Sigma Phi Psi Omega ell".split())
RELS = {"=": "=", r"\approx": "~", r"\simeq": "~", r"\doteq": "~", "<": "<", ">": ">", r"\lt": "<", r"\gt": ">",
        r"\le": "<=", r"\leq": "<=", r"\ge": ">=", r"\geq": ">=", r"\leqslant": "<=", r"\geqslant": ">=",
        r"\neq": "!=", r"\ne": "!=", "<=": "<=", ">=": ">=", "!=": "!="}
DROP = re.compile(
    r"\\(?:displaystyle|textstyle|ds|limits|nolimits|strut|quad|qquad|left(?!arrow)|right(?!arrow)|[bB]igg?[lrm]?"
    r"|bigl|bigr|mathrm|mathit|mathsf|operatorname\*?|boxed|primeskip)(?![A-Za-z])|\\[,;:! ]|\\hskip\s*-?[\d.]+\s*pt")
WORDS = sorted(FUNC | {"pi", "infinity", "infty", "theta", "alpha", "beta", "gamma", "lambda", "omega", "phi", "rho",
                       "sigma", "mu", "delta", "oo"}, key=len, reverse=True)
TOKEN = re.compile(r"\s*(?:(\d+(?:\.\d+)?|\.\d+)|(\\[A-Za-z]+|\\[{}|%$#&])|([A-Za-z])|(<=|>=|!=|\*\*|[-+*/^_=<>(){}\[\]|,!'~]))")


def tidy(s):
    if len(s) > MAX_LEN:
        raise Unsupported("too long")
    for a, b in {"\u2212": "-", "\u2013": "-", "\u00d7": r"\cdot ", "\u00b7": r"\cdot ", "\u22c5": r"\cdot ",
                 "\u00f7": "/", "\u03c0": r"\pi ", "\u221e": r"\infty ", "\u2264": r"\le ", "\u2265": r"\ge ",
                 "\u2248": r"\approx ", "\u2260": r"\ne ", "\u03b8": r"\theta ", "\u00b0": r"^\circ ",
                 "\u00b1": r"\pm ", "\u2032": "'", "\u2019": "'", "\u27e8": r"\langle ", "\u27e9": r"\rangle ",
                 "\u00b2": "^2", "\u00b3": "^3", "\u00bd": r"\frac{1}{2}", "\u00a0": " ", "\u2009": " ",
                 "\u222a": r"\cup ", "\u221a": r"\sqrt "}.items():
        s = s.replace(a, b)
    s = re.sub(r"\\la(?![A-Za-z])", r"\\langle ", s)
    s = re.sub(r"\\ra(?![A-Za-z])", r"\\rangle ", s)
    s = re.sub(r"\\([dt])frac(?![A-Za-z])", r"\\frac ", s)
    s = re.sub(r"\\lz\s*\{([^{}]*)\}\s*\{([^{}]*)\}", r"\\frac{d\1}{d\2}", s)
    s = re.sub(r"\\(?:mathbf|hat|vec|boldsymbol)\s*(?:\{\s*\\?([ijk])(?:math)?\s*\}|\\?([ijk])(?:math)?)(?![A-Za-z])",
               lambda m: " \\unit" + (m[1] or m[2]) + " ", s)
    s = re.sub(r"\\(?:vec|mathbf|overrightarrow|bf|boldsymbol)(?![A-Za-z])", " ", s)
    s = re.sub(r"\\abs\s*(?=\{)", r"\\abs", s)
    s = re.sub(r"(\d)\s*,\s?(?=\d{3}(?!\d))(?<=\d,)", r"\1", s) if re.fullmatch(r"[^,(\[{]*\d{1,3}(,\d{3})+[^,]*", s) else s
    s = re.sub(r"(?<=\d)\{,\}(?=\d{3})", "", s)
    return DROP.sub(" ", s)


def lex(s):
    s = tidy(s)
    out, i = [], 0
    while i < len(s):
        if s[i].isspace():
            i += 1
            continue
        if s[i].isalpha():  # typed words such as sin, sqrt, pi
            for w in WORDS:
                if s.startswith(w, i) and not (w in ("pi", "mu", "rho", "phi", "oo", "beta") and s[i + len(w):i + len(w) + 1].isalpha()):
                    out.append("\\" + {"infinity": "infty", "oo": "infty"}.get(w, w))
                    i += len(w)
                    break
            else:
                out.append(s[i])
                i += 1
            continue
        m = TOKEN.match(s, i)
        if not m:
            raise Unsupported("symbol")
        t = m[1] or m[2] or m[3] or m[4]
        out.append("^" if t == "**" else t)
        i = m.end()
    if len(out) > 700:
        raise Unsupported("too long")
    return out


class Reader:
    def __init__(self, toks, tight=False, mixed=False, log10=False):
        self.t, self.i, self.depth = toks, 0, 0
        self.tight, self.mixed, self.log10 = tight, mixed, log10
        self.abs_open = 0
        self.saw = set()  # which ambiguities were met

    def peek(self, k=0):
        return self.t[self.i + k] if self.i + k < len(self.t) else None

    def take(self, want=None):
        v = self.peek()
        if v is None or (want is not None and v != want):
            raise Unsupported("expected")
        self.i += 1
        return v

    # expr := term (+|- term)*
    def expr(self):
        self.depth += 1
        if self.depth > 40:
            raise Unsupported("depth")
        left = self.term()
        while self.peek() in ("+", "-"):
            op = self.take()
            left = ("add" if op == "+" else "sub", left, self.term())
        self.depth -= 1
        return left

    def term(self):
        if self.peek() in ("-", "+"):
            op = self.take()
            v = self.term()
            return ("neg", v) if op == "-" else v
        left = self.power()
        while True:
            p = self.peek()
            if p in ("*", r"\cdot", r"\times"):
                self.take()
                left = ("mul", left, self.signed())
            elif p in ("/", r"\div"):
                self.take()
                right = self.signed()
                if self.starts():
                    self.saw.add("tight")
                    if self.tight:
                        while self.starts():
                            right = ("mul", right, self.power())
                left = ("div", left, right)
            elif self.starts():
                prev, tok = left, self.peek()
                if prev[0] == "num" and re.match(r"\d", tok):
                    raise Unsupported("two numbers side by side")
                right = self.power()
                if (prev[0] == "num" and prev[1].isdigit() and right[0] == "div" and right[1][0] == right[2][0] == "num"
                        and tok == r"\frac"):
                    self.saw.add("mixed")
                    if self.mixed:
                        left = ("add", prev, right)
                        continue
                left = ("mul", left, right)
            else:
                return left

    def signed(self):
        if self.peek() in ("-", "+"):
            return ("neg", self.signed()) if self.take() == "-" else self.signed()
        return self.power()

    def starts(self):
        p = self.peek()
        if p is None:
            return False
        if p == "|" or p == r"\|":
            return self.abs_open == 0
        return (p[0].isalnum() or p[0] == "." or p in ("(", "{", "[", r"\langle", r"\frac", r"\sqrt", r"\pi", r"\infty",
                r"\int", r"\oint", r"\sum", r"\binom", r"\lvert", r"\unit" + p[-1])
                or (p[0] == "\\" and (p[1:] in FUNC or p[1:] in GREEK)))

    def power(self):
        base = self.atom()
        while True:
            p = self.peek()
            if p == "!":
                self.take()
                base = ("call", "factorial", [base])
            elif p == "'":
                primes = 0
                while self.peek() == "'":
                    self.take()
                    primes += 1
                if base[0] != "sym":
                    raise Unsupported("prime")
                base = ("sym", base[1] + "p" * primes)
            elif p == "^":
                self.take()
                if self.peek() == r"\circ" or (self.peek() == "{" and self.peek(1) == r"\circ" and self.peek(2) == "}"):
                    self.i += 1 if self.peek() == r"\circ" else 3
                    base = ("mul", base, ("div", ("const", "pi"), ("num", "180")))
                    self.saw.add("degrees")
                    continue
                base = ("pow", base, self.script())
            else:
                return base

    def script(self):
        """An exponent or limit: a group, or one symbol."""
        if self.peek() in ("{", "("):
            return self.atom()
        if self.peek() == "-":
            self.take()
            return ("neg", self.script())
        t = self.peek()
        if t is None:
            raise Unsupported("script")
        if t[0] == "\\" and t[1:] in FUNC or t in (r"\frac", r"\sqrt"):
            return self.atom()
        self.take()
        if re.match(r"[\d.]", t):
            return number(t)
        if t == r"\infty":
            return ("const", "oo")
        if t == r"\pi":
            return ("const", "pi")
        if t in ("e",):
            return ("const", "E")
        if t.isalpha():
            return ("sym", t)
        if t[0] == "\\" and t[1:] in GREEK:
            return ("sym", _greek(t[1:]))
        raise Unsupported("script")

    def group(self):
        self.take("{")
        v = self.expr()
        self.take("}")
        return v

    def arg(self):
        """A \\frac style argument: {group} or a single digit or symbol."""
        if self.peek() == "{":
            return self.group()
        t = self.peek()
        if t and t[0].isdigit():
            # \frac12 means 1 over 2
            if len(t) > 1 and "." not in t:
                self.t[self.i:self.i + 1] = [t[0], t[1:]]
            return number(self.take())
        return self.script()

    def seq(self, close):
        items = [self.expr()]
        while self.peek() == ",":
            self.take()
            items.append(self.expr())
        self.take(close)
        return items

    def atom(self):
        t = self.take()
        if re.match(r"\.?\d", t):
            return number(t)
        if t in ("(", "[", "{"):
            saved, self.abs_open = self.abs_open, 0
            items = self.seq({"(": ")", "[": "]", "{": "}"}[t])
            self.abs_open = saved
            return items[0] if len(items) == 1 else ("tuple", items)
        if t == r"\langle" or t == "<":
            return ("tuple", self.seq(r"\rangle" if t == r"\langle" else ">"))
        if t in ("|", r"\lvert"):
            self.abs_open += 1
            v = self.expr()
            self.take("|" if t == "|" else r"\rvert")
            self.abs_open -= 1
            return ("call", "Abs", [v])
        if t == r"\frac":
            a = self.arg()
            return ("div", a, self.arg())
        if t == r"\binom":
            a = self.arg()
            return ("call", "binomial", [a, self.arg()])
        if t == r"\sqrt":
            n = None
            if self.peek() == "[":
                self.take()
                n = self.expr()
                self.take("]")
            v = self.atom() if self.peek() == "(" else self.arg()
            return ("call", "root", [v, n]) if n else ("call", "sqrt", [v])
        if t == r"\pi":
            return ("const", "pi")
        if t == r"\infty":
            return ("const", "oo")
        if t.startswith(r"\unit"):
            return ("sym", "unit_" + t[-1])
        if t in (r"\int", r"\oint"):
            return self.integral()
        if t == r"\sum":
            return self.total()
        if t[0] == "\\" and t[1:] in FUNC:
            return self.function(t[1:])
        if t[0] == "\\" and t[1:] in GREEK:
            return self.subscript(_greek(t[1:]))
        if t == "e":
            return ("const", "E")
        if t.isalpha():
            if t == "d" and self.peek() and (self.peek().isalpha() or self.peek()[1:] in GREEK) and self.peek() != "d":
                n = self.take()
                return ("sym", "d" + (n if n.isalpha() else _greek(n[1:])))
            return self.subscript(t)
        raise Unsupported(t)

    def subscript(self, name):
        if self.peek() != "_":
            return ("sym", name)
        self.take()
        if self.peek() == "{":
            self.take()
            parts = []
            while self.peek() not in ("}", None):
                parts.append(self.take())
            self.take("}")
        else:
            parts = [self.take()]
        tail = "".join(parts)
        if not re.fullmatch(r"[A-Za-z0-9]{1,6}", tail):
            raise Unsupported("subscript")
        return ("sym", f"{name}_{tail}")

    def function(self, name):
        power = None
        base = None
        if name == "log" and self.peek() == "_":
            self.take()
            base = self.script()
        if self.peek() == "^":
            self.take()
            power = self.script()
        if self.peek() in ("(", "{", "[", "|"):
            a = self.atom()
            if a[0] == "tuple":
                raise Unsupported("arguments")
        else:
            a = self.power()
            while self.starts() and not (self.peek()[0] == "\\" and self.peek()[1:] in FUNC) and self.peek() not in ("(", "|"):
                if re.fullmatch(r"d", self.peek()) and self.peek(1) and self.peek(1).isalpha():
                    break  # the dx of an integral
                a = ("mul", a, self.power())
            if self.peek() == "/" and a[0] != "tuple":
                nxt = self.peek(1) or ""
                if nxt[:1].isdigit() or nxt == r"\pi":
                    # \sin x/2 could be sin(x/2) or (sin x)/2
                    self.saw.add("tight")
                    if self.tight:
                        self.take()
                        a = ("div", a, self.power())
        if power == ("neg", ("num", "1")) and name in INVERSE:
            name, power = INVERSE[name], None
        name = TREE_NAME.get(name, name)
        if name == "log":
            if base is None:
                self.saw.add("log10")
                base = ("num", "10") if self.log10 else None
            v = ("call", "log", [a, base]) if base else ("call", "ln", [a])
        else:
            v = ("call", name, [a])
        return ("pow", v, power) if power else v

    def integral(self):
        lo = hi = None
        for _ in range(2):
            if self.peek() == "_":
                self.take()
                lo = self.script()
            elif self.peek() == "^":
                self.take()
                hi = self.script()
        if lo is None or hi is None:
            raise Unsupported("integral without limits")
        body = self.expr()
        body, var = _strip_differential(body)
        if var is None:
            raise Unsupported("integral")
        return ("integral", body, var, lo, hi)

    def total(self):
        self.take("_")
        self.take("{")
        v = self.take()
        self.take("=")
        lo = self.expr()
        self.take("}")
        self.take("^")
        hi = self.script()
        if not v.isalpha():
            raise Unsupported("sum")
        return ("call", "Sum", [self.term(), ("tuple", [("sym", v), lo, hi])])


def _greek(n):
    return {"varphi": "phi", "vartheta": "theta", "varepsilon": "epsilon", "lambda": "lamda"}.get(n, n)


def _strip_differential(t):
    """f*dx -> (f, 'x'). Looks along the product chain only."""
    if t[0] == "sym" and re.fullmatch(r"d[A-Za-z]\w*", t[1]):
        return ("num", "1"), t[1][1:]
    if t[0] == "mul":
        for a, b in ((1, 2), (2, 1)):
            f, v = _strip_differential(t[a])
            if v:
                return (f if f == ("num", "1") and False else ("mul", f, t[b]) if f != ("num", "1") else t[b]), v
    if t[0] == "div":
        f, v = _strip_differential(t[1])
        if v:
            return ("div", f, t[2]), v
    if t[0] == "neg":
        f, v = _strip_differential(t[1])
        if v:
            return ("neg", f), v
    return t, None


def readings(text):
    """Every honest reading of one expression, as trees. Raises Unsupported."""
    out, combos, i = [], [(False, False, False)], 0
    toks = lex(text)
    if not toks:
        raise Unsupported("empty")
    while i < len(combos):
        tight, mixed, log10 = combos[i]
        i += 1
        r = Reader(list(toks), tight, mixed, log10)
        try:
            tree = r.expr()
        except IndexError:
            raise Unsupported("end")
        if r.i != len(r.t):
            raise Unsupported("left over")
        check_limits(tree)
        if tree not in out:
            out.append(tree)
        if i == 1:
            flags = [f for f in ("tight", "mixed", "log10") if f in r.saw]
            for bits in range(1, 2 ** len(flags)):
                on = {f for k, f in enumerate(flags) if bits >> k & 1}
                combos.append(("tight" in on, "mixed" in on, "log10" in on))
    return out


def split_top(s, seps):
    """Split a LaTeX string at separators that are not inside brackets."""
    parts, ops, depth, last, i = [], [], 0, 0, 0
    opens = ("\\langle", "\\{", "\\la ")
    closes = ("\\rangle", "\\}", "\\ra ")
    while i < len(s):
        if s.startswith(opens, i):
            depth += 1
            i += 2
            continue
        if s.startswith(closes, i):
            depth -= 1
            i += 2
            continue
        if s[i] in "([{":
            depth += 1
        elif s[i] in ")]}":
            depth -= 1
        elif depth <= 0:
            for sep in seps:
                if s.startswith(sep, i) and not (sep[0] == "\\" and s[i + len(sep):i + len(sep) + 1].isalpha()):
                    parts.append(s[last:i])
                    ops.append(sep)
                    i += len(sep)
                    last = i
                    break
            else:
                i += 1
            continue
        i += 1
    parts.append(s[last:])
    return parts, ops


REL_SEPS = sorted(RELS, key=len, reverse=True)
