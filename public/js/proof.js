import { h, str, prose, answer, proofBlock, strictMaths, alertBox, plain, workLines } from "./common.js";
import { openLink } from "./share.js";
import { send } from "./api.js";
import { renderResult } from "./result.js";

const root = document.getElementById("proof-page");
let running = null;

const SAYS = {
  book_wrong: "the book is wrong",
  student_wrong: "the book is right",
  both_wrong: "both answers are wrong",
  all_agree: "both answers are right",
  cant_tell: "there isn't enough proof to blame anyone",
};
const says = (v, hasStudent) => (v === "all_agree" && !hasStudent ? "the book is right" : SAYS[v] || SAYS.cant_tell);

function broken() {
  root.replaceChildren(
    h("section", { class: "errata-head" }, h("div", { class: "wrap" },
      h("h1", { tabindex: "-1" }, "This link doesn't open"),
      h("p", { class: "lead" }, "It was cut short or changed on the way. Ask for the whole link again, or check the question yourself."))),
    h("div", { class: "wrap sheet" }, h("div", { class: "row" },
      h("a", { class: "btn btn-main", href: "index.html" }, "Check a question"),
      h("a", { class: "btn btn-plain", href: "index.html#examples" }, "Open a saved example"))));
}

function cell(who, value, note, cls = "") {
  return h("div", { class: `cell ${cls}` }, h("h3", {}, who), h("div", { class: "ans" }, answer(value)), h("p", { class: "cell-note" }, note));
}

function claim(d) {
  const hasStudent = !!d.student_answer;
  const verdictOn = (wrong) => (wrong ? "Wrong, according to this link" : "Right, according to this link");
  const again = h("div", { class: "again" });
  const ready = (err) => again.replaceChildren(...[
    err && alertBox(err, "index.html#examples"),
    h("button", { type: "button", class: "btn btn-main", onclick: () => recheck(d, again, ready) }, err ? "Try again" : "Check it again now"),
    !err && h("p", { class: "small" }, "Overrule works the question out from scratch. It can take a minute."),
  ].filter(Boolean));
  ready();
  const title = h("h1", { tabindex: "-1" }, `This link says ${says(d.verdict, hasStudent)}`);
  root.replaceChildren(
    h("section", { class: "errata-head claim" }, h("div", { class: "wrap" }, title,
      h("p", { class: "lead" }, "This page shows what's in the link, and anyone can edit a link. Check it again here before you rely on it."), again)),
    h("div", { class: "wrap sheet" },
      h("div", { class: "question" },
        h("h2", { class: "q-label" }, "Question"),
        h("div", { class: "q-text" }, prose(d.question)),
        d.context && h("p", { class: "q-context" }, "Given: ", prose(d.context)),
        d.from && h("p", { class: "small" }, `From ${d.from}`)),
      h("section", { class: `answers n${hasStudent ? 3 : 2}`, "aria-label": "The answers side by side" },
        cell("The book says", d.book_answer, verdictOn(["book_wrong", "both_wrong"].includes(d.verdict))),
        hasStudent && cell("The student wrote", d.student_answer, verdictOn(["student_wrong", "both_wrong"].includes(d.verdict))),
        cell("The calculation gives", d.our_answer, "Run it below to see for yourself", "cell-ours")),
      d.first_wrong_step && h("section", { class: "part slip" }, h("h2", {}, "Where it first goes wrong"), h("p", {}, prose(d.first_wrong_step))),
      d.student_work && h("section", { class: "part" }, h("h2", {}, "The student's working"), workLines(d.student_work)),
      h("section", { class: "part proof-part" }, h("h2", {}, "The calculation"), proofBlock(d)),
      h("div", { class: "row end" }, h("a", { class: "btn btn-plain", href: "index.html" }, "Check a question of your own"))));
}

const same = (a, b) => plain(a).replace(/\s/g, "") === plain(b).replace(/\s/g, "");

function compared(d, r, hasStudent) {
  const v = SAYS[r.verdict] ? r.verdict : "cant_tell";
  const text = v === d.verdict ? " We reached the same verdict as the link."
    : v === "cant_tell" ? ` The link says ${says(d.verdict, hasStudent)}, but we couldn't back that up this time.`
      : ` The link says ${says(d.verdict, hasStudent)}, but that isn't what we got. Go by this result.`;
  const other = v !== "cant_tell" && str(r.our_answer) && !same(r.our_answer, d.our_answer);
  return h("p", { class: "saved" }, h("b", {}, "Checked live just now."), text, other && [" The link gave the answer as ", answer(d.our_answer), "."]);
}

async function recheck(d, box, ready) {
  const ctl = new AbortController();
  running = ctl;
  const clock = h("span", { class: "clock", "aria-hidden": "true" }, "0 s");
  const stop = h("button", { type: "button", class: "btn btn-plain", onclick: () => ctl.abort() }, "Stop");
  box.replaceChildren(
    h("div", { class: "stages", role: "status" }, h("div", { class: "stage now" }, h("span", { class: "stage-mark" }), h("span", {}, "Working it out from scratch"), clock)), stop);
  stop.focus({ preventScroll: true });
  const t0 = Date.now();
  const timer = setInterval(() => { clock.textContent = `${Math.round((Date.now() - t0) / 1000)} s`; }, 1000);
  const input = { question: d.question, context: d.context, book_answer: d.book_answer, student_answer: d.student_answer, student_work: d.student_work };
  try {
    const body = Object.fromEntries(Object.entries(input).filter(([, v]) => v));
    const result = await send("api/check", JSON.stringify(body), { signal: ctl.signal });
    if (running !== ctl) return;
    const title = renderResult(root, {
      result, input, other: true, notice: compared(d, result, !!d.student_answer),
      actions: {
        home() { location.href = "index.html"; },
        edit() {
          try { sessionStorage.setItem("overrule-edit", JSON.stringify(input)); } catch { /* the form opens empty */ }
          location.href = "index.html#type";
        },
      },
    });
    window.scrollTo(0, 0);
    title.focus({ preventScroll: true });
  } catch (e) {
    if (running !== ctl) return;
    ready(e.name === "AbortError" ? null : e.help ? e : { title: "Something went wrong here", help: "There is no new verdict. Try again." });
    box.querySelector(".alert, .btn").focus?.({ preventScroll: true });
  } finally {
    clearInterval(timer);
    if (running === ctl) running = null;
  }
}

function open() {
  if (running) { const r = running; running = null; r.abort(); }
  const d = openLink(location.hash);
  if (d) claim(d); else broken();
}

strictMaths();
// The skip link must not replace the address, because the address is the page.
document.getElementById("skip").addEventListener("click", (e) => { e.preventDefault(); document.getElementById("main").focus(); });
window.addEventListener("hashchange", open);
open();
