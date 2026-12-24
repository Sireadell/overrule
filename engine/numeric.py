"""Works a tree out as a plain number with mpmath. No code generation, no eval."""
import re

import mpmath as mp

from .mathlang import MAX_FACTORIAL, Unsupported

mp.mp.dps = 25
_ONE = {"sin": mp.sin, "cos": mp.cos, "tan": mp.tan, "sec": mp.sec, "csc": mp.csc, "cot": mp.cot, "asin": mp.asin,
        "acos": mp.acos, "atan": mp.atan, "acot": mp.acot, "asec": mp.asec, "acsc": mp.acsc, "sinh": mp.sinh,
        "cosh": mp.cosh, "tanh": mp.tanh, "sech": mp.sech, "csch": mp.csch, "coth": mp.coth, "asinh": mp.asinh,
        "acosh": mp.acosh, "atanh": mp.atanh, "acoth": mp.acoth, "asech": mp.asech, "acsch": mp.acsch,
        "exp": mp.exp, "ln": mp.log, "sqrt": mp.sqrt, "Abs": abs, "floor": mp.floor, "ceiling": mp.ceil, "erf": mp.erf}


class Undefined(Exception):
    """No value at this point."""


def value(t, env):
    """A number, or a nested list of numbers for vectors."""
    try:
        return _v(t, env)
    except (ZeroDivisionError, OverflowError, ValueError, mp.mp.NoConvergence, TypeError):
        raise Undefined


def _num(x):
    if isinstance(x, list):
        raise Unsupported("vector")
    return x


def _v(t, env):
    k = t[0]
    go = lambda x: _v(x, env)
    if k == "num":
        return mp.mpf(t[1])
    if k == "const":
        return {"pi": mp.pi, "E": mp.e, "oo": mp.inf, "I": mp.j}[t[1]] * 1
    if k == "sym":
        if t[1] not in env:
            raise Unsupported("free symbol")
        return env[t[1]]
    if k == "neg":
        a = go(t[1])
        return [_neg(x) for x in a] if isinstance(a, list) else -a
    if k in ("add", "sub", "mul", "div", "pow"):
        return _bin(k, go(t[1]), go(t[2]))
    if k in ("tuple", "list"):
        return [go(x) for x in t[1]]
    if k == "integral":
        return _quad(t[1], t[2], _num(go(t[3])), _num(go(t[4])), env)
    if k != "call":
        raise Unsupported(k)
    name, args = t[1], t[2]
    if name == "integrate":
        f = args[0]
        for r in args[1:]:
            if r[0] != "tuple" or len(r[1]) != 3 or r[1][0][0] != "sym":
                raise Unsupported("indefinite")
        # the first range is the innermost
        ranges = args[1:]
        if len(ranges) > 2:
            raise Unsupported("triple")
        def level(i, e):
            r = ranges[i][1]
            lo, hi, v = _num(_v(r[1], e)), _num(_v(r[2], e)), r[0][1]
            inner = (lambda x: _num(_v(f, {**e, v: x}))) if i == 0 else (lambda x: level(i - 1, {**e, v: x}))
            return _q(inner, lo, hi, 5 if len(ranges) > 1 else 7)
        return level(len(ranges) - 1, env)
    if name in ("Sum", "Product"):
        r = args[1]
        if r[0] != "tuple" or len(r[1]) != 3:
            raise Unsupported("range")
        v, lo, hi = r[1][0][1], go(r[1][1]), go(r[1][2])
        f = lambda n: _num(_v(args[0], {**env, v: n}))
        if mp.isinf(hi):
            if name == "Product":
                raise Unsupported("product")
            return mp.nsum(f, [int(lo), mp.inf])
        if hi - lo > 2000:
            raise Unsupported("long sum")
        vals = [f(mp.mpf(n)) for n in range(int(lo), int(hi) + 1)]
        return mp.fsum(vals) if name == "Sum" else mp.fprod(vals)
    if name in ("diff", "limit", "solve"):
        raise Unsupported(name)
    vals = [go(a) for a in args]
    if name in ("dot", "cross", "norm", "det"):
        if name == "norm":
            return mp.sqrt(sum(x * x for x in vals[0])) if isinstance(vals[0], list) else abs(vals[0])
        if name == "det":
            return mp.det(mp.matrix(vals[0]))
        a, b = vals
        if name == "dot":
            if len(a) != len(b):
                raise Unsupported("sizes")
            return mp.fsum(x * y for x, y in zip(a, b))
        if len(a) != 3 or len(b) != 3:
            raise Unsupported("sizes")
        return [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]]
    vals = [_num(v) for v in vals]
    if name in _ONE:
        return _ONE[name](vals[0])
    if name == "log":
        return mp.log(vals[0]) / (mp.log(vals[1]) if len(vals) > 1 else 1)
    if name in ("cbrt", "root"):
        n = vals[1] if name == "root" else 3
        x = vals[0]
        if mp.im(x) == 0 and mp.re(x) < 0 and n == int(n) and int(n) % 2:
            return -mp.root(-x, int(n))
        return mp.power(x, mp.mpf(1) / n)
    if name == "factorial":
        if abs(vals[0]) > MAX_FACTORIAL:
            raise Unsupported("factorial")
        return mp.factorial(vals[0])
    if name == "binomial":
        return mp.binomial(*vals)
    if name == "atan2":
        return mp.atan2(*vals)
    if name in ("Min", "Max"):
        return (min if name == "Min" else max)(vals)
    raise Unsupported(name)


def _neg(x):
    return [_neg(y) for y in x] if isinstance(x, list) else -x


def _bin(k, a, b):
    la, lb = isinstance(a, list), isinstance(b, list)
    if la or lb:
        if la and lb and k in ("add", "sub") and len(a) == len(b):
            return [_bin(k, x, y) for x, y in zip(a, b)]
        if k == "mul" and la != lb:
            v, s = (a, b) if la else (b, a)
            return [_bin("mul", x, s) for x in v]
        if k == "div" and la and not lb:
            return [_bin("div", x, b) for x in a]
        raise Unsupported("vector")
    if k == "add":
        return a + b
    if k == "sub":
        return a - b
    if k == "mul":
        return a * b
    if k == "div":
        return a / b
    if abs(b) > 100000 and not mp.isinf(b):
        raise Unsupported("power")
    # odd roots of negative numbers are real in school maths
    return mp.power(a, b)


def _q(f, lo, hi, degree=7):
    val, err = mp.quad(f, [lo, (lo + hi) / 2, hi] if not (mp.isinf(lo) or mp.isinf(hi)) else [lo, hi], error=True,
                       maxdegree=degree)
    if err > 1e-8 * (1 + abs(val)):
        raise Unsupported("integral did not settle")
    return val


def _quad(f, var, lo, hi, env):
    return _q(lambda x: _num(_v(f, {**env, var: x})), lo, hi)


def show(x, digits=10):
    if isinstance(x, list):
        return "(" + ", ".join(show(v, digits) for v in x) + ")"
    if mp.im(x) == 0:
        x = mp.re(x)
    s = mp.nstr(x, digits)
    return re.sub(r"\.0$", "", s)
