"""Runs calculator work in a separate process that can be killed when it takes too long.

A thread cannot be stopped from outside and signals do not work on Windows, so a
helper process is the one approach that behaves the same on Windows and Linux.
Messages are JSON, one per line. Nothing in here evaluates text as code.
"""
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEMORY = 1500 * 1024 * 1024


# ---------- the work itself ----------

def calculate(text, numbers_only=False):
    """Run one calculation written in the calculator language, exactly if possible."""
    import mpmath as mp
    import sympy as sp

    from . import mathlang, numeric

    tree = mathlang.parse(text)
    mathlang.check_limits(tree)
    walked = list(mathlang.walk(tree))
    calls = [n for n in walked if n[0] == "call"]
    steps = sum(n[0] in ("add", "sub", "mul", "div", "pow", "call", "integral") for n in walked)
    if steps == 0:
        raise mathlang.Unsupported("nothing to calculate")
    out = None
    exact = True
    try:
        if numbers_only:
            raise mathlang.Unsupported("numbers only")
        r = mathlang.build(tree)
        r = r.doit() if hasattr(r, "doit") else sp.sympify(r)
        bad = (sp.Integral, sp.Limit, sp.Sum, sp.Product, sp.Derivative)
        if r.has(*bad) or r.has(sp.nan, sp.zoo) or r.has(sp.Piecewise):
            raise mathlang.Unsupported("no closed form")
        if not isinstance(r, sp.Tuple) and len(str(r)) < 400:
            short = sp.simplify(r)
            if len(str(short)) <= len(str(r)):
                r = short
        if tree[0] == "call" and tree[1] == "solve":
            if not len(r):
                raise mathlang.Unsupported("no solution found")
            out = str(r[0]) if len(r) == 1 else "{" + ", ".join(str(x) for x in r) + "}"
        else:
            out = str(r)
        mathlang.parse(out)
    except (mathlang.Unsupported, NotImplementedError, TypeError, ValueError, AttributeError, ZeroDivisionError, RecursionError):
        if any(c[1] in ("solve", "limit", "diff") for c in calls):
            raise mathlang.Unsupported("could not run")
        v = numeric.value(tree, {})
        exact = False
        show = lambda x: "(" + ", ".join(show(y) for y in x) + ")" if isinstance(x, list) else mp.nstr(x, 14)
        out = show(v)
        mathlang.parse(out)
    if tree[0] == "call" and tree[1] == "integrate" and any(a[0] == "sym" for a in tree[2][1:]) and "C" not in mathlang.symbols_in(tree):
        out += " + C"
    pretty = out
    if exact:
        try:
            if not isinstance(r, sp.Tuple) and r.is_number and not r.is_Integer and r.is_real:
                pretty = f"{out} (about {mp.nstr(mp.mpf(str(sp.N(r, 15))), 6)})"
        except Exception:
            pretty = out
    return {"result": out, "pretty": pretty, "expression": re.sub(r"(?:Integer|Rational)\('?([\d.]+)'?\)", r"\1", mathlang.to_source(tree)), "python": mathlang.to_script(tree), "exact": exact}


def is_restated(calc, value):
    """True when the 'calculation' is only the answer written out again."""
    from . import mathlang
    try:
        return mathlang.parse(calc) == mathlang.parse(value)
    except mathlang.Unsupported:
        return True


def first_bad_step(text):
    """The first 'a = b' in the student's own lines where the two sides are clearly not equal."""
    from . import answers, latex, mathlang
    from .mathlang import Unsupported
    for line in (text or "").replace("\\\\", "\n").split("\n"):
        try:
            parts, _ = answers.read(line, True)
        except Unsupported:
            continue
        if len(parts) != 1 or parts[0]["loose"]:
            continue
        segs = parts[0]["segs"]
        for a, b in zip(segs, segs[1:]):
            try:
                ta, tb = latex.readings(a), latex.readings(b)
            except Unsupported:
                continue
            # only plain arithmetic: "3x + 7 = 25" is an equation to solve, not a slip
            if any(mathlang.symbols_in(t) for t in ta + tb):
                continue
            if answers._any([answers._trees(tb, t, parts[0]["approx"], 1, None, None) for t in ta]) == answers.D:
                return f"{a} = {b}"
    return None


def handle(job):
    from . import answers
    op = job["op"]
    if op == "calc":
        return calculate(job["text"], job.get("numbers_only", False))
    if op == "restated":
        return is_restated(job["calc"], job["value"])
    if op == "compare":
        return answers.compare(job["text"], job["parts"], job.get("unique", True))
    if op == "ours":
        return answers.compare_ours(job["a"], job["b"])
    if op == "step":
        return first_bad_step(job["text"])
    if op == "sleep":  # used by the tests
        time.sleep(job["s"])
        return True
    if op == "ping":
        import sympy  # noqa: F401  (loads it once, so the first real job is quick)
        return True
    raise ValueError("op")


def main():
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    except Exception:
        pass
    out = sys.stdout
    sys.stdout = sys.stderr
    for line in sys.stdin:
        try:
            reply = {"ok": True, "value": handle(json.loads(line))}
        except BaseException as e:
            if isinstance(e, KeyboardInterrupt):
                return
            reply = {"ok": False, "error": type(e).__name__}
        out.write(json.dumps(reply) + "\n")
        out.flush()


# ---------- the side that asks ----------

class Late(Exception):
    pass


class Failed(Exception):
    pass


class Helper:
    def __init__(self):
        self.lock = threading.Lock()
        self.p = None

    def _start(self):
        flags = {"creationflags": 0x08000000} if os.name == "nt" else {}
        # the helper has no use for our keys, so it does not get them
        env = {k: v for k, v in os.environ.items() if not k.upper().endswith(("_KEY", "_TOKEN", "_SECRET"))}
        env["PYTHONPATH"] = os.pathsep.join([ROOT] + [x for x in sys.path if x])
        self.p = subprocess.Popen([sys.executable, "-c", "from engine.worker import main; main()"], cwd=ROOT, env=env,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  text=True, encoding="utf8", **flags)
        self.q = queue.Queue()

        def pump(p, q):
            for line in p.stdout:
                q.put(line)
            q.put(None)
        threading.Thread(target=pump, args=(self.p, self.q), daemon=True).start()

    def stop(self):
        if self.p:
            try:
                self.p.kill()
                self.p.wait(5)
            except Exception:
                pass
            self.p = None

    def ask(self, job, seconds):
        with self.lock:
            if self.p is None or self.p.poll() is not None:
                self._start()
                self._send({"op": "ping"}, 40)
            return self._send(job, seconds)

    def _send(self, job, seconds):
        try:
            self.p.stdin.write(json.dumps(job) + "\n")
            self.p.stdin.flush()
            line = self.q.get(timeout=max(.05, seconds))
        except queue.Empty:
            self.stop()
            raise Late("too slow")
        except OSError:
            self.stop()
            raise Failed("helper stopped")
        if line is None:
            self.stop()
            raise Failed("helper stopped")
        r = json.loads(line)
        if not r["ok"]:
            raise Failed(r["error"])
        return r["value"]


helper = Helper()


def ask(job, seconds=8, default=None):
    """The answer, or `default` when the work failed or ran out of time."""
    try:
        return helper.ask(job, seconds)
    except (Late, Failed, OSError, ValueError):
        return default


if __name__ == "__main__":
    main()
