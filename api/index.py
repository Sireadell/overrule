"""The web side of Overrule: read a photo, check an answer, report health."""
import json
import os
import sys
import threading
import time
from collections import deque

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.exceptions import RequestValidationError  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402
from starlette.concurrency import run_in_threadpool  # noqa: E402
from starlette.exceptions import HTTPException  # noqa: E402

import engine  # noqa: E402
from engine import solvers  # noqa: E402

app = FastAPI(title="Overrule", docs_url=None, redoc_url=None, openapi_url=None)

MAX_PHOTO = 4 * 1024 * 1024
MAX_FORM = MAX_PHOTO + 64 * 1024
MAX_JSON = 64 * 1024
PER_MINUTE = int(os.environ.get("OVERRULE_PER_MINUTE", "6"))
PER_DAY = int(os.environ.get("OVERRULE_PER_DAY", "60"))
STATUS = {"bad_input": 400, "rate_limited": 429, "upstream": 502, "timeout": 504}


class Problem(Exception):
    def __init__(self, code, message, status=None):
        self.code, self.message, self.status = code, message, status or STATUS[code]


@app.exception_handler(Problem)
async def _problem(_, e):
    head = {"Retry-After": "60"} if e.code == "rate_limited" else None
    return JSONResponse({"error": {"code": e.code, "message": e.message}}, e.status, headers=head)


@app.exception_handler(RequestValidationError)
async def _invalid(*_):
    return JSONResponse({"error": {"code": "bad_input", "message": "Something in that request is missing or not right."}}, 400)


@app.exception_handler(HTTPException)
async def _http(_, e):
    msg = "We could not find that page." if e.status_code == 404 else "We could not handle that request."
    return JSONResponse({"error": {"code": "bad_input", "message": msg}}, e.status_code)


@app.exception_handler(Exception)
async def _crash(*_):
    return JSONResponse({"error": {"code": "upstream", "message": "Something went wrong on our side. Please try again."}}, 502)


# ---------- fair use ----------

_seen, _lock = {}, threading.Lock()


def visitor(request):
    # this header can be faked, except where the platform in front of us sets it
    if os.environ.get("VERCEL"):
        ip = request.headers.get("x-real-ip") or request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        if ip:
            return ip
    return request.client.host if request.client else "unknown"


def allow(who, now=None):
    now = time.time() if now is None else now
    with _lock:
        if len(_seen) > 5000:
            for k in [k for k, q in _seen.items() if not q or q[-1] < now - 86400] or list(_seen)[:1000]:
                del _seen[k]
        q = _seen.setdefault(who, deque())
        while q and q[0] < now - 86400:
            q.popleft()
        if len(q) >= PER_DAY or sum(t > now - 60 for t in q) >= PER_MINUTE:
            return False
        q.append(now)
        return True


def guard(request):
    if not allow(visitor(request)):
        raise Problem("rate_limited", "That's a lot of checks in a short time. Please wait a minute and try again.")


async def body(request, cap, message):
    size = request.headers.get("content-length", "")
    if size.isdigit() and int(size) > cap:
        raise Problem("bad_input", message)
    got = bytearray()
    async for chunk in request.stream():
        got += chunk
        if len(got) > cap:
            raise Problem("bad_input", message)
    return bytes(got)


async def run(f, *args):
    try:
        return await run_in_threadpool(f, *args)
    except engine.BadInput as e:
        raise Problem("bad_input", str(e))
    except engine.TooSlow:
        raise Problem("timeout", "This one took too long. Please try again.")
    except engine.UsedUp:
        raise Problem("rate_limited", "Our free AI limit is used up for now, so we could not check this one. The saved examples still work. Please try again later.")
    except engine.Upstream:
        raise Problem("upstream", "We could not get an answer just now. Please try again in a minute.")


def picture_type(b):
    if b[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "image/webp"
    return None


# ---------- endpoints ----------

@app.get("/api/health")
def health():
    a = solvers.has_key(solvers.GEMINI)
    return {"ok": True, "solvers": {"a": a, "b": solvers.has_key(solvers.OSS)}}


@app.post("/api/read")
async def read(request: Request):
    guard(request)
    big = "That photo is too big. Please use one under 4 MB."
    raw = await body(request, MAX_FORM, big)
    sent = False

    async def replay():
        nonlocal sent
        if sent:
            return {"type": "http.disconnect"}
        sent = True
        return {"type": "http.request", "body": raw, "more_body": False}

    try:
        form = await Request(request.scope, replay).form(max_files=1, max_fields=5)
        photo = form.get("photo")
        data = await photo.read()
    except Exception:
        raise Problem("bad_input", "Please add a photo.")
    if len(data) > MAX_PHOTO:
        raise Problem("bad_input", big)
    mime = picture_type(data)
    if not mime:
        raise Problem("bad_input", "Please use a JPG, PNG or WebP photo.")
    return await run(engine.read_photo, data, mime)


@app.post("/api/check")
async def check(request: Request):
    guard(request)
    raw = await body(request, MAX_JSON, "That is too much text. Please send one question at a time.")
    try:
        d = json.loads(raw)
        if not isinstance(d, dict):
            raise ValueError
    except (ValueError, RecursionError):
        raise Problem("bad_input", "We could not read that request.")
    return await run(engine.check, d.get("question"), d.get("book_answer"), d.get("student_answer"), d.get("context") or "",
                     None, None, d.get("student_work"))


# the hosting platform serves public/ itself, so this is only for running on your own machine
if not os.environ.get("VERCEL") and os.path.isdir(os.path.join(ROOT, "public")):
    from fastapi.staticfiles import StaticFiles
    app.mount("/", StaticFiles(directory=os.path.join(ROOT, "public"), html=True))
