import { h, str, list, getJSON, prose, answer, mark, plural, count, alertBox, workLines } from "./common.js";
import { preparePhoto, size } from "./photo.js";
import { send } from "./api.js";
import { renderResult } from "./result.js";

const $ = (id) => document.getElementById(id);
const VIEWS = ["home", "work", "confirm", "result"];
const FIELDS = ["question", "context", "book_answer", "student_answer", "student_work"];
const blank = () => ({ question: "", context: "", book_answer: "", student_answer: "", student_work: "" });

const state = { input: blank(), photos: [], unreadable: [], result: null, sample: null, error: null, fromPhoto: false };
let samples = [];
let running = null;

/* ---------- moving between screens (Back works) ---------- */

function show(view, { push = true, hash = view } = {}) {
  for (const v of VIEWS) $(`view-${v}`).hidden = v !== view;
  if (push) history.pushState({ view }, "", view === "home" ? location.pathname : `#${hash}`);
  document.title = { home: "Overrule: is it you or the answer key?", work: "Overrule: working", confirm: "Overrule: check the question", result: "Overrule: result" }[view];
  window.scrollTo(0, 0);
}

function route() {
  if (running) { const r = running; running = null; r.moved = true; r.abort(); }
  const name = location.hash.slice(1);
  if (name.startsWith("example-")) {
    const s = samples.find((x) => `example-${x.id}` === decodeURIComponent(name));
    if (s) return openSample(s, false);
  }
  if (name === "confirm" && (state.input.question || state.fromPhoto || state.photos.length)) return showConfirm(false);
  if (name === "type") return showConfirm(false);
  if (name === "examples") { show("home", { push: false }); return document.querySelector(".samples").scrollIntoView(); }
  if (name === "result" && state.result) return showResult(false);
  show("home", { push: false });
}
window.addEventListener("popstate", route);

function goHome() {
  state.photos.forEach((p) => URL.revokeObjectURL(p.url));
  Object.assign(state, { input: blank(), photos: [], unreadable: [], result: null, sample: null, error: null, fromPhoto: false });
  show("home");
  $("main").focus({ preventScroll: true });
}

/* ---------- working screen: only stages we can really see ---------- */

function working(title, stages, photoUrl) {
  const ctl = new AbortController();
  running = ctl;
  const items = stages.map((s) => h("li", { class: "stage" }, h("span", { class: "stage-mark" }), h("span", { class: "stage-text" }, s)));
  const clock = h("span", { class: "clock", "aria-hidden": "true" });
  const slow = h("p", { class: "slow", role: "status" });
  const head = h("h1", { tabindex: "-1" }, title);
  $("view-work").replaceChildren(h("div", { class: "wrap work" },
    h("div", {}, head,
      h("ol", { class: "stages", role: "status" }, items), slow,
      h("button", { type: "button", class: "btn btn-plain", onclick: () => ctl.abort() }, "Stop")),
    photoUrl && h("img", { src: photoUrl, alt: "The photo you chose", class: "work-photo" })));
  show("work", { push: false });
  head.focus({ preventScroll: true });
  const t0 = Date.now();
  let at = 0;
  const paint = () => items.forEach((li, i) => {
    li.className = `stage ${i < at ? "done" : i === at ? "now" : ""}`;
    const m = li.querySelector(".stage-mark");
    m.replaceChildren(i < at ? mark("tick") : document.createTextNode(""));
    if (i === at) li.append(clock);
  });
  paint();
  const timer = setInterval(() => {
    const s = Math.round((Date.now() - t0) / 1000);
    clock.textContent = `${s} s`;
    if (s === 15) slow.textContent = "Still going. Long questions take a while.";
    if (s === 45) slow.textContent = "This is slower than it should be. You can stop and try again without losing anything.";
  }, 1000);
  return {
    signal: ctl.signal,
    get moved() { return ctl.moved === true; },
    step(n, text) { at = n; if (text && items[n - 1]) items[n - 1].querySelector(".stage-text").textContent = text; paint(); },
    done() { clearInterval(timer); if (running === ctl) running = null; },
  };
}

/* ---------- photos ---------- */

async function readPhoto(file, { add = false, turns = 0, replace = null } = {}) {
  $("photo-error").textContent = "";
  const w = working("Reading your photo", ["Make the photo small enough to send", "Send it", "Read the question and both answers"]);
  try {
    const { blob, before, after } = await preparePhoto(file, turns);
    if (w.signal.aborted) throw new DOMException("Cancelled", "AbortError");
    const url = URL.createObjectURL(blob);
    $("view-work").querySelector(".work").append(h("img", { src: url, alt: "The photo you chose", class: "work-photo" }));
    w.step(1, after < before * 0.95 ? `Shrunk from ${size(before)} to ${size(after)}` : `Photo is ${size(after)}`);
    const form = new FormData();
    form.append("photo", blob, "photo.jpg");
    const got = await send("api/read", form, { signal: w.signal, onSent: () => w.step(2, "Sent") });
    const photo = { file, turns, url };
    if (!add) { state.photos.forEach((p) => p !== replace && URL.revokeObjectURL(p.url)); state.photos = [photo]; state.input = blank(); }
    else state.photos.push(photo);
    for (const f of FIELDS) if (!str(state.input[f])) state.input[f] = str(got[f]);
    state.unreadable = list(got.unreadable).map(str).filter(Boolean);
    Object.assign(state, { fromPhoto: true, sample: null, result: null, error: null });
    showConfirm();
  } catch (e) {
    if (w.moved) return;
    if (e.name === "AbortError") return add || replace ? showConfirm(false) : show("home", { push: false });
    if (e.help) { state.error = e; if (!add && !replace) { state.input = blank(); state.photos = []; } state.fromPhoto = false; showConfirm(); }
    else if (add || replace) { state.error = { title: "That photo didn't open", help: e.message }; showConfirm(false); }
    else { show("home", { push: false }); $("photo-error").textContent = e.message; $("intake").scrollIntoView({ block: "center" }); }
  } finally { w.done(); }
}

/* ---------- confirm ---------- */

const LABELS = {
  question: ["Question", "Copy all of it, including the instruction at the top of the exercise.", true],
  context: ["Anything else it needs", "Earlier parts, given values, what a diagram shows. Leave it empty if there's nothing.", false],
  book_answer: ["The book's answer", "Exactly as printed.", true],
  student_answer: ["Your answer", "Leave it empty to check only the book.", false],
  student_work: ["Your working", "One step on each line. If your answer is wrong, we look for the first line that slips.", false],
};

function showConfirm(push = true) {
  const root = $("view-confirm"), photo = state.fromPhoto && state.photos.length;
  const inputs = {};
  const field = (f) => {
    const [label, hint, need] = LABELS[f];
    const el = h("textarea", { id: `f-${f}`, rows: f === "question" ? "4" : f === "context" ? "2" : f === "student_work" ? "3" : "1", "aria-describedby": `h-${f} e-${f}`, maxlength: f === "student_work" ? "1500" : "4000", spellcheck: "false", "aria-required": need ? "true" : null });
    el.value = state.input[f];
    inputs[f] = el;
    const preview = h("div", { class: "preview" });
    const paint = () => {
      const v = str(el.value);
      preview.replaceChildren();
      if (/[\\^_$]/.test(v)) preview.append(h("span", { class: "preview-label" }, "Reads as "), f === "student_work" ? workLines(v) : f === "question" || f === "context" ? prose(v) : answer(v));
    };
    el.addEventListener("input", () => { state.input[f] = el.value; $(`e-${f}`).textContent = ""; el.removeAttribute("aria-invalid"); paint(); });
    paint();
    const missed = photo && need && !str(state.input[f]);
    return h("div", { class: missed ? "field field-missed" : "field" },
      h("label", { for: `f-${f}` }, label, !need && h("span", { class: "opt" }, " optional")),
      h("p", { class: "hint", id: `h-${f}` }, hint), el, preview,
      h("p", { class: "field-error", id: `e-${f}` }, missed ? "We couldn't find this in the photo. Type it in, or add a photo of the page it's on." : ""));
  };
  const head = h("h1", { tabindex: "-1" }, photo ? "Did we read it right?" : "Type your question");
  const err = state.error;
  const adder = h("label", { class: "btn btn-plain" }, h("input", { type: "file", accept: "image/*", onchange: (e) => e.target.files[0] && readPhoto(e.target.files[0], { add: true }) }), photo ? "Add a photo of another page" : "Use a photo");
  const form = h("form", { novalidate: true, class: "confirm-form" },
    state.unreadable.length > 0 && photo && h("div", { class: "unread" }, mark("ask"), h("div", {},
      h("p", {}, h("b", {}, "Some of the photo was hard to read. Look at these again:")),
      h("ul", {}, state.unreadable.slice(0, 8).map((u) => h("li", {}, prose(u)))))),
    FIELDS.map(field),
    h("p", { class: "small" }, "Plain typing works, like x^2 + 3x = 10. So does LaTeX."),
    h("div", { class: "row" }, h("button", { type: "submit", class: "btn btn-main" }, "Find out who's wrong"), adder));
  form.addEventListener("submit", (e) => {
    e.preventDefault();
    let first = null;
    for (const f of ["question", "book_answer"]) {
      if (str(inputs[f].value)) continue;
      $(`e-${f}`).textContent = f === "question" ? "Type the question first." : "Type the answer printed in the book.";
      inputs[f].setAttribute("aria-invalid", "true");
      first = first || inputs[f];
    }
    if (first) return first.focus();
    runCheck();
  });
  root.replaceChildren(h("div", { class: photo ? "wrap confirm with-photo" : "wrap confirm" },
    h("div", { class: "confirm-head" }, head, h("p", { class: "section-note" }, photo ? "Handwriting trips us up sometimes. Fix anything that's off before we check it." : "We need the question and the book's answer. Add yours to see which of you is right.")),
    err && alertBox(err, "#examples"),
    photo ? h("div", { class: "photos" }, state.photos.map((p) => h("figure", {},
      h("img", { src: p.url, alt: "Your photo of the page" }),
      state.photos.length === 1 && h("button", { type: "button", class: "btn btn-plain btn-small", onclick: () => readPhoto(p.file, { turns: (p.turns + 1) % 4, replace: p }) }, "Turn it and read again")))) : null,
    form));
  state.error = null;
  show("confirm", { push, hash: photo ? "confirm" : "type" });
  const bad = form.querySelector(".field-missed textarea");
  (err ? root.querySelector(".alert") : bad || head).focus?.({ preventScroll: true });
}

/* ---------- check and result ---------- */

async function runCheck() {
  const input = Object.fromEntries(FIELDS.map((f) => [f, str(state.input[f])]));
  const w = working("Working it out", ["Send the question", "The solvers and the calculator work it out, then we compare", "Show you who's wrong"]);
  try {
    const body = { question: input.question, book_answer: input.book_answer };
    if (input.student_answer) body.student_answer = input.student_answer;
    if (input.student_work) body.student_work = input.student_work;
    if (input.context) body.context = input.context;
    const result = await send("api/check", JSON.stringify(body), { signal: w.signal, onSent: () => w.step(1, "Question sent") });
    Object.assign(state, { result, sample: null, shown: input });
    showResult();
  } catch (e) {
    if (w.moved) return;
    if (e.name !== "AbortError") state.error = e.help ? e : { title: "Something went wrong here", help: "There is no verdict. Try again." };
    showConfirm(false);
  } finally { w.done(); }
}

const actions = {
  home: goHome,
  edit() { state.input = { ...blank(), ...state.shown }; state.unreadable = []; if (state.sample) { state.photos = []; state.fromPhoto = false; } showConfirm(); },
};

function showResult(push = true, hash = "result") {
  const title = renderResult($("view-result"), { result: state.result, input: state.shown, sample: state.sample, actions });
  show("result", { push, hash });
  title.focus({ preventScroll: true });
}

function openSample(s, push = true) {
  const input = Object.fromEntries(FIELDS.map((f) => [f, str(s[f])]));
  Object.assign(state, { result: s.result, sample: s, shown: input });
  showResult(push, `example-${encodeURIComponent(s.id)}`);
}

/* ---------- first screen ---------- */

function renderSamples() {
  const box = $("samples");
  if (!samples.length) {
    return box.replaceChildren(h("p", { class: "empty" }, "The examples aren't ready yet. You can still check a question of your own above."));
  }
  box.replaceChildren(h("ul", { class: "sample-list" }, samples.map((s) => h("li", {},
    h("button", { type: "button", class: "sample", onclick: () => openSample(s) },
      h("span", { class: "sample-title" }, str(s.title) || "Example"),
      str(s.subject) && h("span", { class: "sample-subject" }, str(s.subject)),
      h("span", { class: "versus" },
        h("span", {}, h("span", { class: "tiny" }, "Book"), h("span", { class: "vs-ans" }, answer(s.book_answer))),
        str(s.student_answer) && h("span", {}, h("span", { class: "tiny" }, "Student"), h("span", { class: "vs-ans" }, answer(s.student_answer)))),
      h("span", { class: "sample-go" }, "See who's wrong"))))));
}

function renderTeaser(data) {
  const all = list(data && data.findings).filter((f) => f && str(f.printed) && str(f.correct));
  const n = count(data && data.scanned);
  if (!all.length) {
    return $("teaser").replaceChildren(h("p", { class: "empty" }, n ? `${plural(n, "printed result")} checked so far. No mistake has passed our own review yet.` : "The first books are still being checked. Mistakes will be listed here once each one has a proof."));
  }
  const f = all[0];
  $("teaser").replaceChildren(h("div", { class: "slip-card" },
    h("p", { class: "slip-where" }, [str(f.book), str(f.location)].filter(Boolean).join(", ")),
    h("p", { class: "slip-line" }, "For ", h("span", { class: "struck" }, answer(f.printed)), " read ", h("b", {}, answer(f.correct))),
    h("p", { class: "small" }, `${plural(all.length, "mistake")} found${n ? ` in ${plural(n, "printed result")} checked` : ""}`)));
}

function takeFile(file) { if (file) readPhoto(file); }

for (const id of ["camera", "upload"]) {
  $(id).addEventListener("change", (e) => { const f = e.target.files[0]; e.target.value = ""; takeFile(f); });
}
$("type-it").addEventListener("click", () => { Object.assign(state, { input: blank(), photos: [], unreadable: [], fromPhoto: false }); showConfirm(); document.getElementById("f-question").focus(); });
document.addEventListener("paste", (e) => {
  if ($("view-home").hidden) return;
  const f = [...(e.clipboardData?.files || [])].find((x) => x.type.startsWith("image/"));
  if (f) { e.preventDefault(); takeFile(f); }
});
const drop = $("intake");
for (const t of ["dragenter", "dragover"]) drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.add("dropping"); });
for (const t of ["dragleave", "drop"]) drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.remove("dropping"); });
drop.addEventListener("drop", (e) => takeFile(e.dataTransfer.files[0]));

Promise.allSettled([getJSON("data/samples.json"), getJSON("data/findings.json")]).then(([s, f]) => {
  samples = s.status === "fulfilled" ? list(s.value).filter((x) => x && x.id && x.result && str(x.question)) : [];
  renderSamples();
  renderTeaser(f.status === "fulfilled" ? f.value : null);
  try {
    // A question sent over from a proof page to be edited.
    const sent = JSON.parse(sessionStorage.getItem("overrule-edit") || "null");
    sessionStorage.removeItem("overrule-edit");
    if (sent && location.hash === "#type") for (const f of FIELDS) state.input[f] = str(sent[f]);
  } catch { /* no storage, so the form opens empty */ }
  if (location.hash) route();
});
