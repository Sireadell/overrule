"""Browser tests for the Overrule screens. No keys and no network needed.

Run: python -m pytest tests/ui -q
Add OVERRULE_SHOTS=1 to save screenshots to work/shots.
Every reply here is a TEST ONLY fixture served by the browser's request hook.
"""
import base64
import functools
import http.server
import io
import json
import os
import re
import threading
from pathlib import Path

import pytest

sync = pytest.importorskip("playwright.sync_api")
expect = sync.expect
ROOT = Path(__file__).resolve().parents[2]
FIX = Path(__file__).parent / "fixtures"
SHOTS = ROOT / "work" / "shots" if os.environ.get("OVERRULE_SHOTS") else None
LET_GO = threading.Event()
WIDTHS = {390: 844, 768: 1024, 1280: 800}


def fx(name):
    return json.loads((FIX / f"{name}.TEST_ONLY.json").read_text(encoding="utf-8"))


class Quiet(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript", ".woff2": "font/woff2"}

    def log_message(self, *a):
        pass

    def do_POST(self):
        """Takes the upload, then never answers: a slow solver on a real connection."""
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        LET_GO.wait(20)
        self.close_connection = True


@pytest.fixture(scope="session")
def site():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT / "public")))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}/"
    LET_GO.set()
    srv.shutdown()


@pytest.fixture(scope="session")
def browser():
    with sync.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def open_page(browser, site):
    made = []

    def make(path="", width=390, data=None, api=None, touch=False, **ctx):
        c = browser.new_context(viewport={"width": width, "height": WIDTHS.get(width, 800)}, has_touch=touch, is_mobile=touch,
                                reduced_motion="reduce", permissions=["clipboard-read", "clipboard-write"], **ctx)
        page = c.new_page()
        page.problems = []
        page.on("pageerror", lambda e: page.problems.append(str(e)))
        page.on("console", lambda m: page.problems.append(m.text) if m.type == "error" and "Failed to load resource" not in m.text else None)
        given = {"samples": fx("samples"), "findings": fx("findings"), "benchmark": fx("benchmark"), **(data or {})}

        def data_route(route):
            v = given.get(route.request.url.split("/")[-1].split(".")[0])
            if v is None:
                route.fulfill(status=404, body="no")
            else:
                route.fulfill(status=200, content_type="application/json", body=json.dumps(v))

        page.route("**/data/*.json", data_route)
        page.route("**/api/**", api or (lambda r: pytest.fail("the page called the API: " + r.request.url)))
        page.goto(site + path)
        made.append((c, page))
        return page

    yield make
    for c, page in made:
        problems = page.problems
        c.close()
        assert not problems, problems


def reply(status, body):
    return lambda route: route.fulfill(status=status, content_type="application/json", body=json.dumps(body))


def no_sideways(page):
    w = page.evaluate("[document.documentElement.scrollWidth, innerWidth]")
    assert w[0] <= w[1], f"page is {w[0]} wide in a {w[1]} window"


def shot(page, name):
    if SHOTS:
        SHOTS.mkdir(parents=True, exist_ok=True)
        page.evaluate("document.fonts.ready")
        page.screenshot(path=str(SHOTS / f"{name}.png"), full_page=True)


def photo(w=1200, h=800, noise=False, orientation=None):
    Image = pytest.importorskip("PIL.Image")
    im = Image.frombytes("RGB", (w, h), os.urandom(w * h * 3)) if noise else Image.new("RGB", (w, h), "white")
    if not noise:
        im.paste((200, 0, 0), (0, 0, w // 2, h // 2))
    exif = Image.Exif()
    if orientation:
        exif[274] = orientation
    b = io.BytesIO()
    im.save(b, "JPEG", quality=97, exif=exif)
    return {"name": "page.jpg", "mimeType": "image/jpeg", "buffer": b.getvalue()}


def type_question(page):
    page.get_by_role("button", name="Type it instead").click()
    page.locator("#f-question").fill("Solve x^2 - 5x + 6 = 0")
    page.locator("#f-book_answer").fill("x = -2, -3")
    page.locator("#f-student_answer").fill("x = 2, 3")


VERDICTS = {
    "book": "The book is wrong", "student": "The book is right", "both": "You're both wrong",
    "agree": "You're both right", "unsure": "Can't tell", "nostudent": "The book is right",
}


@pytest.mark.parametrize("width", WIDTHS)
def test_home(open_page, width):
    page = open_page(width=width)
    expect(page.locator(".sample")).to_have_count(6)
    expect(page.get_by_role("heading", level=1)).to_have_text("Who's wrong, you or the book?")
    no_sideways(page)
    shot(page, f"home-{width}")


@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("case", VERDICTS)
def test_sample_opens_saved_verdict_without_the_api(open_page, width, case):
    page = open_page(width=width)
    title = next(s["title"] for s in fx("samples") if s["id"] == case)
    page.locator(".sample", has_text=title).click()
    h = page.get_by_role("heading", level=1)
    expect(h).to_have_text(VERDICTS[case])
    expect(h).to_be_focused()
    expect(page.get_by_text("Saved result.")).to_be_visible()
    assert page.locator(".verdict-marks .pen").count() >= 1
    page.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")
    no_sideways(page)
    shot(page, f"result-{case}-{width}")


def test_verdict_and_answers_fit_on_the_first_phone_screen(open_page):
    page = open_page("#example-book")
    expect(page.get_by_role("heading", level=1)).to_have_text("The book is wrong")
    box = page.locator(".cell").first.bounding_box()
    assert box["y"] + box["height"] < 844


def test_cant_tell_helps(open_page):
    page = open_page("#example-unsure")
    expect(page.get_by_role("heading", name="What to try next")).to_be_visible()
    expect(page.get_by_text("Send a correction report")).to_have_count(0)
    expect(page.get_by_role("button", name="Copy the link")).to_have_count(0)
    page.get_by_role("button", name="Copy a note for your teacher").click()
    expect(page.get_by_text("Copied")).to_be_visible()
    assert "shaded region" in page.evaluate("navigator.clipboard.readText()")
    page.get_by_role("button", name="Fix the question and try again").click()
    expect(page.locator("#f-question")).to_have_value("Find the area of the shaded region.")


def test_correction_note_needs_a_reread(open_page):
    page = open_page("#example-book")
    page.evaluate("navigator.clipboard.writeText('before')")
    page.get_by_label("Where in the book").fill("Section 9, question 1")
    page.get_by_role("button", name="Copy the report").click()
    expect(page.get_by_text("tick the box first")).to_be_visible()
    assert page.evaluate("navigator.clipboard.readText()") == "before"
    page.get_by_label("I've reread the question").check()
    page.get_by_role("button", name="Copy the report").click()
    expect(page.locator(".note .copied")).to_have_text("Copied")
    text = page.evaluate("navigator.clipboard.readText()")
    assert "Section 9, question 1" in text and "Printed answer: x = -2, -3" in text


def test_typed_functions_and_note_text(open_page):
    page = open_page()
    got = page.evaluate("""async () => {
      const m = await import("/js/common.js");
      const ops = (s) => [...m.answer(s).querySelectorAll(".katex-html .mop")].map((e) => e.textContent);
      const out = (s) => m.answer(s).querySelector(".katex-html").textContent;
      return [ops("2x sin(x) + x^2 cos(x)"), ops("2xsin(x) + x^2"), out("12pi"), ops("asin(x)"),
              m.plain("Solve $x^2 = 4$."), m.plain("x = \\\\{3, 4\\\\}"), m.plain("It costs $5 or $6")];
    }""")
    assert got == [["sin", "cos"], ["sin"], "12\u03c0", [], "Solve x^2 = 4.", "x = {3, 4}", "It costs $5 or $6"]


def test_proof_copy(open_page):
    page = open_page("#example-book")
    page.get_by_role("button", name="Copy the proof").click()
    expect(page.locator(".proof .copied")).to_have_text("Copied")
    assert page.evaluate("navigator.clipboard.readText()").replace("\r", "").startswith("from sympy import")


@pytest.mark.parametrize("width", WIDTHS)
def test_photo_read_confirm_check(open_page, width):
    sent = {}

    def api(route):
        if route.request.url.endswith("/read"):
            return reply(200, fx("read"))(route)
        sent.update(route.request.post_data_json)
        return reply(200, fx("samples")[0]["result"])(route)

    page = open_page(width=width, api=api)
    page.locator("#upload").set_input_files(photo())
    expect(page.get_by_role("heading", level=1)).to_have_text("Did we read it right?")
    expect(page.locator(".unread")).to_contain_text("cut off at the edge")
    expect(page.locator("#f-book_answer")).to_be_focused()
    no_sideways(page)
    shot(page, f"confirm-{width}")
    page.get_by_role("button", name="Find out who's wrong").click()
    expect(page.locator("#e-book_answer")).to_have_text("Type the answer printed in the book.")
    assert not sent
    page.locator("#f-book_answer").fill("x = -2, -3")
    page.get_by_role("button", name="Find out who's wrong").click()
    expect(page.get_by_role("heading", level=1)).to_have_text("The book is wrong")
    expect(page.get_by_text("Saved result.")).to_have_count(0)
    assert sent == {"question": fx("read")["question"], "book_answer": "x = -2, -3", "student_answer": "x = 2, 3"}


def upload_and_measure(open_page, file):
    got = {}

    def api(route):
        body = route.request.post_data_buffer
        got["jpeg"] = body[body.index(b"\xff\xd8"):body.rindex(b"\xff\xd9") + 2]
        reply(200, fx("read"))(route)

    page = open_page(api=api)
    page.locator("#upload").set_input_files(file)
    expect(page.get_by_role("heading", level=1)).to_have_text("Did we read it right?", timeout=40000)
    from PIL import Image
    return got["jpeg"], Image.open(io.BytesIO(got["jpeg"]))


def test_big_photo_is_shrunk_under_the_limit(open_page):
    big = photo(4000, 3000, noise=True)
    assert len(big["buffer"]) > 8_000_000
    data, _ = upload_and_measure(open_page, big)
    assert len(data) < 4 * 1024 * 1024


def test_sideways_phone_photo_is_stood_up(open_page):
    # Orientation 6: the red corner is stored top left and belongs top right.
    _, im = upload_and_measure(open_page, photo(1200, 800, orientation=6))
    assert im.width < im.height
    r, g, b = im.convert("RGB").getpixel((im.width - 60, 60))
    assert r > 150 and g < 80 and b < 80


def test_turn_photo(open_page):
    page = open_page(api=reply(200, fx("read")))
    page.locator("#upload").set_input_files(photo())
    page.get_by_role("button", name="Turn it and read again").click()
    img = page.locator(".photos img")
    expect(img).to_have_count(1)
    for _ in range(50):
        size = page.evaluate("(() => { const i = document.querySelector('.photos img'); return i ? [i.naturalWidth, i.naturalHeight] : [0, 0] })()")
        if size[1] > size[0]:
            break
        page.wait_for_timeout(100)
    assert size[1] > size[0], size


def test_not_a_photo(open_page):
    page = open_page()
    page.locator("#upload").set_input_files({"name": "a.pdf", "mimeType": "application/pdf", "buffer": b"%PDF"})
    expect(page.locator("#photo-error")).to_contain_text("isn't a photo")
    page.locator("#upload").set_input_files({"name": "a.heic", "mimeType": "image/heic", "buffer": b"nope"})
    expect(page.locator("#photo-error")).to_contain_text("screenshot")


@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("status,code,words", [
    (400, "bad_input", "The question is empty."), (429, "rate_limited", "The saved examples still open"),
    (502, "upstream", "there is no verdict"), (504, "timeout", "We stopped waiting")])
def test_errors_keep_the_question(open_page, width, status, code, words):
    page = open_page(width=width, api=reply(status, {"error": {"code": code, "message": "The question is empty."}}))
    type_question(page)
    page.get_by_role("button", name="Find out who's wrong").click()
    expect(page.get_by_role("alert").filter(has_text=words)).to_be_visible()
    expect(page.locator("#f-question")).to_have_value("Solve x^2 - 5x + 6 = 0")
    no_sideways(page)
    shot(page, f"error-{code}-{width}")


@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("kind", ["html", "dead", "junk"])
def test_broken_server(open_page, width, kind):
    api = {"html": lambda r: r.fulfill(status=404, content_type="text/html", body="<h1>no</h1>"),
           "dead": lambda r: r.abort(), "junk": lambda r: r.fulfill(status=200, body="<html>")}[kind]
    page = open_page(width=width, api=api)
    type_question(page)
    page.get_by_role("button", name="Find out who's wrong").click()
    expect(page.locator(".alert")).to_contain_text("Open a saved example instead")
    no_sideways(page)
    shot(page, f"error-{kind}-{width}")


@pytest.mark.parametrize("width", WIDTHS)
def test_slow_check_shows_time_and_can_stop(open_page, width):
    page = open_page(width=width, api=lambda r: r.continue_())
    type_question(page)
    page.get_by_role("button", name="Find out who's wrong").click()
    expect(page.locator(".stage.now")).to_contain_text("The solvers")
    expect(page.locator(".clock")).to_have_text("2 s", timeout=5000)
    no_sideways(page)
    shot(page, f"working-{width}")
    page.get_by_role("button", name="Stop").click()
    expect(page.locator("#f-question")).to_have_value("Solve x^2 - 5x + 6 = 0")


def test_back_button(open_page):
    page = open_page(api=lambda r: r.continue_())
    page.locator(".sample").first.click()
    page.go_back()
    expect(page.locator("#view-home")).to_be_visible()
    type_question(page)
    page.get_by_role("button", name="Find out who's wrong").click()
    expect(page.locator("#view-work")).to_be_visible()
    page.go_back()
    expect(page.locator("#view-home")).to_be_visible()
    expect(page.locator("#view-confirm")).to_be_hidden()


def test_keyboard_only(open_page):
    page = open_page(width=1280)
    expect(page.locator(".sample")).to_have_count(6)
    page.keyboard.press("Tab")
    expect(page.locator(".skip")).to_be_focused()
    for _ in range(20):
        page.keyboard.press("Tab")
        if page.evaluate("document.activeElement.className") == "sample":
            break
    page.keyboard.press("Enter")
    expect(page.locator("#verdict")).to_be_focused()


@pytest.mark.parametrize("width", WIDTHS)
def test_hostile_text_stays_text_and_long_maths_fits(open_page, width):
    page = open_page(width=width, data={"samples": fx("samples_hostile"), "findings": None})
    asked = []
    page.on("request", lambda r: asked.append(r.url))
    no_sideways(page)
    for i in (0, 1):
        page.locator(".sample").nth(i).click()
        expect(page.locator("#verdict")).to_be_visible()
        page.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")
        no_sideways(page)
        assert page.locator("main script, main img[src='x'], a[href^=javascript]").count() == 0
        shot(page, f"stress-{i}-{width}")
        page.go_back()
    assert page.evaluate("window.__pwned") is None
    assert not [u for u in asked if "example.com" in u]


@pytest.mark.parametrize("width", WIDTHS)
def test_findings(open_page, width):
    page = open_page("findings.html", width=width)
    expect(page.locator(".erratum")).to_have_count(3)
    expect(page.locator(".tally")).to_have_text("240 printed results checked in 2 books, 3 mistakes found")
    for words in ("The author agreed", "Sent to the author", "Not sent to the author yet"):
        expect(page.get_by_text(words, exact=True)).to_be_visible()
    page.locator("summary").first.click()
    expect(page.get_by_role("button", name="Copy the proof").first).to_be_visible()
    no_sideways(page)
    shot(page, f"findings-{width}")


@pytest.mark.parametrize("width", WIDTHS)
def test_accuracy_shows_the_bad_numbers(open_page, width):
    page = open_page("accuracy.html", width=width)
    expect(page.locator(".acc-key")).to_have_text("It blamed 1 of 30 correct keys by mistake, and it caught 24 of the 30 we broke.")
    expect(page.locator(".legend").first).to_contain_text("2 missed")
    expect(page.locator(".legend").last).to_contain_text("1 wrongly blamed")
    assert page.locator(".squares .sq").count() == 60
    expect(page.get_by_role("table")).to_contain_text("Broken keys missed")
    no_sideways(page)
    shot(page, f"accuracy-{width}")


@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("empty", [None, "zero"])
def test_empty_states(open_page, width, empty):
    z = {"findings": {"scanned": 0, "books": [], "findings": []}, "benchmark": {"n": 0}, "samples": []} if empty else {"findings": None, "benchmark": None, "samples": None}
    for path, words in (("", "examples aren't ready"), ("findings.html", "empty for now"), ("accuracy.html", "No results yet")):
        page = open_page(path, width=width, data=z)
        expect(page.locator(".empty").first).to_contain_text(words)
        no_sideways(page)
        if empty:
            shot(page, f"empty-{path.split('.')[0] or 'home'}-{width}")


def test_phone_offers_the_camera(open_page):
    page = open_page(touch=True)
    expect(page.locator("label.only-touch")).to_be_visible()
    if SHOTS:  # a full-page capture drops touch emulation and hides the button
        page.screenshot(path=str(SHOTS / "home-touch-390.png"))


# ---------- proof pages and the correction report ----------

def pack(d):
    return "v1." + base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")


SCRIPT = "from sympy import *\nresult = 3*26*7\nprint(result)\nprint(N(result))"
CLAIM = {"q": "3 miles a day for 26 weeks. How many miles?", "b": "78", "s": "546", "v": "book_wrong",
         "o": "546", "e": "3*26*7", "r": "546", "p": SCRIPT}


def reworked(**kw):
    return {**json.loads(json.dumps(fx("samples")[0]["result"])), **kw}


@pytest.mark.parametrize("width", WIDTHS)
def test_result_to_proof_page_to_live_check(open_page, width):
    page = open_page("#example-book", width=width)
    page.get_by_role("button", name="Copy the link").click()
    expect(page.locator(".share .copied")).to_have_text("Copied")
    url = page.evaluate("navigator.clipboard.readText()")
    assert "/proof.html#v1." in url and page.locator(".share a").get_attribute("href") == url
    sent = {}

    def api(route):
        sent.update(route.request.post_data_json)
        reply(200, fx("samples")[0]["result"])(route)

    page = open_page("proof.html#" + url.split("#")[1], width=width, api=api)
    expect(page.get_by_role("heading", level=1)).to_have_text("This link says the book is wrong")
    expect(page.locator(".claim")).to_contain_text("anyone can edit a link")
    expect(page.locator(".cell")).to_have_count(3)
    expect(page.locator(".proof pre")).to_contain_text("result = solve(x**2 - 5*x + 6, x)")
    expect(page.locator(".verdict")).to_have_count(0)
    expect(page.get_by_text("Send a correction report")).to_have_count(0)
    no_sideways(page)
    assert page.evaluate(CONTRAST) == []
    shot(page, f"proof-{width}")
    page.get_by_role("button", name="Check it again now").click()
    expect(page.locator("#verdict")).to_have_text("The book is wrong")
    expect(page.locator(".saved")).to_contain_text("same verdict as the link")
    expect(page.get_by_text("You wrote")).to_have_count(0)
    expect(page.get_by_text("Send a correction report")).to_be_visible()
    s = fx("samples")[0]
    assert sent == {"question": s["question"], "book_answer": s["book_answer"], "student_answer": s["student_answer"]}
    no_sideways(page)
    assert page.evaluate(CONTRAST) == []
    shot(page, f"proof-checked-{width}")


@pytest.mark.parametrize("live,words", [("student_wrong", "that isn't what we got"), ("cant_tell", "couldn't back that up")])
def test_forged_link_loses_to_the_live_check(open_page, live, words):
    r = reworked(verdict=live, our_answer="78", comparisons={"book": "equal", "student": "different"})
    if live == "cant_tell":
        r.update(proof=None, our_answer=None)
    page = open_page("proof.html#" + pack(CLAIM), api=reply(200, r))
    page.get_by_role("button", name="Check it again now").click()
    expect(page.locator("#verdict")).to_have_text({"student_wrong": "The book is right", "cant_tell": "Can't tell"}[live])
    expect(page.locator(".saved")).to_contain_text(words)
    expect(page.get_by_text("Send a correction report")).to_have_count(0)
    shot(page, f"proof-forged-{live}-390")
    if live == "cant_tell":
        page.get_by_role("button", name="Fix the question and try again").click()
        expect(page.locator("#f-question")).to_have_value(CLAIM["q"])


@pytest.mark.parametrize("bad", [
    "", "#", "#v1.", "#v1.%%%", "#v2.abcd", "#v1." + "A" * 20000, "#v1.eyJ", "#v1." + "_" * 40,
    "#" + pack([1]), "#" + pack({**CLAIM, "v": "cant_tell"}), "#" + pack({**CLAIM, "v": "constructor"}), "#" + pack({**CLAIM, "q": 5}),
    "#" + pack({**CLAIM, "q": "a" * 4001}), "#" + pack({**CLAIM, "e": ""}), "#" + pack({**CLAIM, "v": "both_wrong", "s": ""}),
    "#" + pack({**CLAIM, "p": "import os\nos.system('calc')"}),
    "#" + pack({**CLAIM, "p": SCRIPT + "\n__import__('os').system('calc')"}),
    "#" + pack({**CLAIM, "p": SCRIPT.replace("3*26*7", "open('x')")}),
    "#" + pack({**CLAIM, "p": SCRIPT.replace("3*26*7", "eval(3)")}),
    "#" + pack({**CLAIM, "p": SCRIPT.replace("3*26*7", "(3).__class__")}),
    "#" + pack({**CLAIM, "p": SCRIPT.replace("3*26*7", "a" * 3000 + "'")}),
])
def test_broken_and_dangerous_links_do_not_open(open_page, bad):
    page = open_page("proof.html" + bad)
    expect(page.get_by_role("heading", level=1)).to_have_text("This link doesn't open")
    expect(page.locator("pre")).to_have_count(0)


@pytest.mark.parametrize("width", [390, 1280])
def test_hostile_link_stays_text(open_page, width):
    evil = fx("samples_hostile")[0]["question"]
    page = open_page("proof.html#" + pack({**CLAIM, "q": evil, "c": evil, "b": evil, "s": evil, "o": evil, "w": evil, "e": evil, "r": evil, "f": evil}), width=width)
    expect(page.get_by_role("heading", level=1)).to_have_text("This link says the book is wrong")
    page.wait_for_timeout(200)
    assert page.locator("main script, main img, main a[href^=javascript]").count() == 0
    assert page.evaluate("window.__pwned") is None
    no_sideways(page)


@pytest.mark.parametrize("hidden", [
    r"$2+2 \phantom{base 3}$", r"$2+2 \color{white}{base 3}$", "$2+2 % base 3$", r"$2+2\ \ \ \ \ base 3$", r"$2+2 \\[-2em] base 3$"])
def test_link_cannot_hide_part_of_the_question(open_page, hidden):
    page = open_page("proof.html#" + pack({**CLAIM, "q": "Work out " + hidden}))
    expect(page.locator(".q-text .math-raw")).to_contain_text("base 3")


def test_invisible_characters_are_dropped_before_checking(open_page):
    sent = {}

    def api(route):
        sent.update(route.request.post_data_json)
        reply(429, {"error": {"code": "rate_limited", "message": "x"}})(route)

    page = open_page("proof.html#" + pack({**CLAIM, "q": "2\u200b+\u202e2" + "\u00a0" * 50 + "in base 3\U000e0041"}), api=api)
    page.get_by_role("button", name="Check it again now").click()
    expect(page.locator(".alert")).to_be_visible()
    assert sent["question"] == "2+2 in base 3"


@pytest.mark.parametrize("width", [390, 1280])
def test_limit_reached_points_to_examples(open_page, width):
    busy = reply(429, {"error": {"code": "rate_limited", "message": "x"}})
    page = open_page("proof.html#" + pack(CLAIM), width=width, api=busy)
    page.get_by_role("button", name="Check it again now").click()
    expect(page.get_by_role("alert")).to_contain_text("We've hit the free limit")
    expect(page.get_by_role("heading", level=1)).to_have_text("This link says the book is wrong")
    no_sideways(page)
    shot(page, f"proof-limit-{width}")
    page.get_by_role("link", name="Open a saved example instead").click()
    expect(page.locator(".sample").first).to_be_in_viewport()

    page = open_page(width=width, api=busy)
    type_question(page)
    page.get_by_role("button", name="Find out who's wrong").click()
    page.get_by_role("link", name="Open a saved example instead").click()
    expect(page.locator(".sample").first).to_be_in_viewport()
    page.go_back()
    expect(page.locator("#f-question")).to_have_value("Solve x^2 - 5x + 6 = 0")

    page = open_page(width=width, api=busy)
    page.locator("#upload").set_input_files(photo())
    expect(page.get_by_role("alert").filter(has_text="We've hit the free limit")).to_be_visible()


def test_report_for_teacher_or_authors(open_page):
    page = open_page("#example-both")
    note = page.locator("#note-text")
    assert "My answer: 12 (this one is wrong too)" in note.input_value() and "/proof.html#v1." in note.input_value()
    page.get_by_label("The book's authors").check()
    assert "My answer" not in note.input_value() and "Printed answer: 6" in note.input_value()
    shot(page, "report-both-390")


@pytest.mark.parametrize("change", [
    {"proof": None}, {"verdict": "student_wrong"}, {"comparisons": {"book": "unknown", "student": "equal"}},
    {"checks": [{"name": "Calculator", "answer": None, "confident": False, "steps": []}]}])
def test_no_report_without_a_passing_proof(open_page, change):
    s = {**fx("samples")[0], "result": reworked(**change)}
    page = open_page("#example-book", data={"samples": [s]})
    expect(page.locator("#verdict")).to_be_visible()
    expect(page.get_by_text("Send a correction report")).to_have_count(0)


def test_first_wrong_step_travels(open_page):
    page = open_page("#example-student")
    expect(page.get_by_role("heading", name="Where it first goes wrong")).to_be_visible()
    url = page.locator(".share a").get_attribute("href")
    page = open_page("proof.html#" + url.split("#")[1])
    expect(page.locator(".slip")).to_contain_text("You wrote")


@pytest.mark.parametrize("expr", [
    "(3).subs(3, 4)", "(3).subs('x', 4)", "(x).subs(x, open(3))", "(x).evalf(2)", "(x).subs", "x.subs(x, 2)", "(x).subs(x, 2).func(3)", "(x).subs(os, 2)",
    "(x).intersect(x)", "solve_univariate_inequality(x > 2, x)", "solve_univariate_inequality(x > 2, x, relational=True)", "sin(x, relational=False)",
    "solve_univariate_inequality(x > 2, x, relational=False).intersect(open(3))", "solve_univariate_inequality(x > 2, x, relational=False).intersect(x)",
    "solve_univariate_inequality(x > 2, x, relational=False).subs", "solve_univariate_inequality(x > 2, x, domain=x)", "gcd", "gcd(12, y)", "relational", "x = 3", "x == 3", "lambdify(x, x)", "sympify(3)"])
def test_other_code_is_refused(open_page, expr):
    code = f"from sympy import *\nx = symbols('x', real=True)\nresult = {expr}\nprint(result)"
    page = open_page()
    run = "async (c) => (await import('/js/share.js')).isPlainCalculation(c)"
    assert page.evaluate(run, code.replace(expr, "(x).subs(x, 2)")) is True
    assert page.evaluate(run, code) is False


@pytest.mark.parametrize("width", [390, 1280])
def test_working_is_sent_shown_and_shared(open_page, width):
    sent = []

    def api(route):
        sent.append(route.request.post_data_json)
        reply(200, reworked(verdict="student_wrong", our_answer="6", comparisons={"book": "equal", "student": "different"}, first_wrong_step="3x = 32"))(route)

    work = "3x + 7 = 25\n3x = 32\nx = 32/3"
    page = open_page(width=width, api=api)
    page.get_by_role("button", name="Type it instead").click()
    page.locator("#f-question").fill("Solve 3x + 7 = 25")
    page.locator("#f-book_answer").fill("6")
    page.get_by_label("Your working").fill(work)
    no_sideways(page)
    shot(page, f"form-working-{width}")
    page.get_by_role("button", name="Find out who's wrong").click()
    expect(page.locator(".slip")).to_contain_text("3x = 32")
    expect(page.locator(".part > .steps li")).to_have_count(3)
    expect(page.locator(".cell", has_text="You wrote")).to_contain_text("32/3")
    assert sent[0] == {"question": "Solve 3x + 7 = 25", "book_answer": "6", "student_work": work}
    no_sideways(page)
    shot(page, f"result-working-{width}")
    url = page.locator(".share a").get_attribute("href")
    page.get_by_role("button", name="Edit this one and check again").click()
    expect(page.locator("#f-student_work")).to_have_value(work)
    expect(page.locator("#f-student_answer")).to_have_value("")

    page = open_page("proof.html#" + url.split("#")[1], width=width, api=api)
    expect(page.locator(".slip")).to_contain_text("3x = 32")
    expect(page.locator(".part > .steps li")).to_have_count(3)
    no_sideways(page)
    shot(page, f"proof-working-{width}")
    page.get_by_role("button", name="Check it again now").click()
    expect(page.locator(".slip")).to_contain_text("3x = 32")
    assert sent[1]["student_work"] == work and sent[1]["student_answer"] == "x = 32/3"


@pytest.mark.parametrize("width", WIDTHS)
def test_home_puzzle_matches_the_published_mistake(open_page, width):
    real = json.loads((ROOT / "public" / "data" / "findings.json").read_text(encoding="utf-8"))
    entry = next(f for f in real["findings"] if f["id"] == "orcca-percent-24")
    assert entry["printed"] == "$x=8$" and entry["correct"] == "$x=7.2$" and "answer box in the book accepts 7.20" in entry["question"]
    page = open_page(width=width, data={"findings": real})
    # the check form still comes first
    assert page.locator("#type-it").bounding_box()["y"] < page.locator(".puzzle").bounding_box()["y"]
    if width == 390:
        assert page.locator("#upload-label").bounding_box()["y"] < 844
    expect(page.locator(".puzzle-answer")).to_be_hidden()
    page.get_by_text("Show me who's wrong").click()
    expect(page.locator(".puzzle details")).to_contain_text("The book's own answer box accepts 7.20")
    no_sideways(page)
    assert page.evaluate(CONTRAST) == []
    shot(page, f"puzzle-{width}")
    page.get_by_role("link", name="See this mistake and its line in the book").click()
    expect(page.locator("#orcca-percent-24")).to_be_in_viewport()


REAL = json.loads((ROOT / "public" / "data" / "samples.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("width", [390, 1280])
def test_every_real_example_with_a_proof_makes_a_full_link(open_page, width):
    page = open_page(width=width, data={"samples": REAL})
    proven = [s for s in REAL if s["result"].get("proof")]
    assert proven
    for s in proven:
        page.goto(page.url.split("#")[0] + "#example-" + s["id"])
        page.reload()
        url = page.locator(".share a").get_attribute("href")
        shared = open_page("proof.html#" + url.split("#")[1], width=width)
        expect(shared.locator(".proof pre")).to_have_text(s["result"]["proof"]["python"])
        no_sideways(shared)
        shot(shared, f"proof-real-{s['id']}-{width}")
        if s is proven[0]:
            shot(page, f"result-real-{s['id']}-{width}")


def test_scripts_our_calculator_writes_are_accepted(open_page):
    mathlang = pytest.importorskip("engine.mathlang")
    texts = ["40*(1 - 15/100)", "solve(Eq(3*x + 7, 25), x)", "integrate(2*x, (x, 0, 3))", "diff(x**3 - 4*x, x)", "limit(sin(x)/x, x, 0)",
             "limit(1/x, x, 0, '+')", "Sum(1/n**2, (n, 1, oo))", "cross((1,2,3),(4,5,6))", "dot((1,2),(3,4))", "norm((3,4))", "det(((1,2),(3,4)))",
             "sqrt(2)*pi + E", "N*S/2.5", "(1, 2)", "log(8, 2)", "binomial(5, 2)", "Max(1, 2)", "abs(-3)",
             "diff(x**3, x).subs(x, 2)", "(x**2 + y).subs(x, 2).subs(y, 1/2)", "gcd(12, 18)", "lcm(4, 6)", "solve(3*x + 2 > 5, x)", "solve(-3 < 2*x + 1 <= 5, x)",
             "solve(x**2 >= 4, x)", "solve((Eq(x + y, 3), Eq(x - y, 1)), (x, y))", "Rational(1, 2) + 1", "(x + 1).subs(x, -2)"]
    scripts = {t: mathlang.to_script(mathlang.parse(t)) for t in texts}
    page = open_page()
    got = page.evaluate("async (s) => { const m = await import('/js/share.js'); return Object.entries(s).filter(([, c]) => !m.isPlainCalculation(c)) }", scripts)
    assert got == []


CONTRAST = r"""() => {
  const rgb = s => { const m = s.match(/[\d.]+/g).map(Number); return m.length < 4 ? [...m, 1] : m; };
  const lum = c => c.slice(0, 3).map(v => (v /= 255) <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4)
    .reduce((t, v, i) => t + v * [.2126, .7152, .0722][i], 0);
  const low = [], walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    const el = walk.currentNode.parentElement;
    if (!walk.currentNode.data.trim() || !el.checkVisibility() || el.closest(".katex-mathml, script, style, button:disabled")) continue;
    let b = el, bg;
    while (b && (bg = rgb(getComputedStyle(b).backgroundColor))[3] < 1) b = b.parentElement;
    if (!b) bg = [255, 255, 255, 1];
    const cs = getComputedStyle(el), x = lum(rgb(cs.color)), y = lum(bg);
    const ratio = (Math.max(x, y) + .05) / (Math.min(x, y) + .05);
    if (ratio < 4.5) low.push(ratio.toFixed(2) + " " + walk.currentNode.data.trim().slice(0, 40));
    if (parseFloat(cs.fontSize) < 13 && !el.closest(".katex")) low.push(cs.fontSize + " " + walk.currentNode.data.trim().slice(0, 40));
  }
  return low;
}"""


@pytest.mark.parametrize("where", ["", "findings.html", "accuracy.html", *VERDICTS])
def test_text_is_dark_and_big_enough(open_page, where):
    page = open_page("" if where in VERDICTS else where)
    if where in VERDICTS:
        page.locator(".sample").nth(list(VERDICTS).index(where)).click()
        expect(page.get_by_role("heading", level=1)).to_contain_text(VERDICTS[where])
    else:
        page.wait_for_load_state("networkidle")
    assert page.evaluate(CONTRAST) == []


def test_no_test_data_in_public():
    files = [p for p in (ROOT / "public").rglob("*") if p.is_file() and "vendor" not in p.parts]
    assert not [p for p in files if "TEST_ONLY" in p.name]
    assert not [p for p in files if re.search(rb"TEST[ _]ONLY", p.read_bytes())]


def test_page_copy_follows_house_rules():
    text = "".join(p.read_text(encoding="utf-8") for p in (ROOT / "public").glob("*.html"))
    text += "".join(p.read_text(encoding="utf-8") for p in (ROOT / "public" / "js").glob("*.js"))
    assert not re.search("[\u2013\u2014]", text)
    assert "innerHTML" not in text
