import { plain, h, str, list, prose, answer, mark, proofBlock, copyButton, link } from "./common.js";

const KNOWN = ["book_wrong", "student_wrong", "both_wrong", "all_agree", "cant_tell"];

function verdictWords(v, hasStudent, matched) {
  return {
    book_wrong: ["The book is wrong", matched ? "You had it right. Our working matches your answer." : "Our working doesn't match the printed answer.", ["cross"]],
    student_wrong: ["The book is right", "The slip is in your answer. Our working matches the printed one.", ["tick"]],
    both_wrong: ["You're both wrong", "Our working gives a different answer from yours and from the book's.", ["cross", "cross"]],
    all_agree: hasStudent
      ? ["You're both right", "Your answer and the book's are the same thing. They may only be written differently.", ["tick", "tick"]]
      : ["The book is right", "Our working gives the printed answer.", ["tick"]],
    cant_tell: ["Can't tell", "We won't blame you or the book without proof, and this time we don't have it.", ["ask"]],
  }[v];
}

const CMP = {
  equal: ["tick", "Matches our working"],
  different: ["cross", "Doesn't match our working"],
  unknown: ["ask", "We couldn't compare it"],
};

function cell(who, value, cmp, struck) {
  const [m, note] = CMP[cmp] || CMP.unknown;
  return h("div", { class: `cell cell-${m}` },
    h("h3", {}, who),
    h("div", { class: "ans" }, struck ? h("span", { class: "struck" }, answer(value)) : answer(value)),
    h("p", { class: "cell-note" }, mark(m), h("span", {}, note)));
}

const AGREES = {
  book: ["tick", "Same as the book"],
  student: ["tick", "Same as you"],
  both: ["tick", "Same as you and the book"],
  neither: ["cross", "Different from both"],
};
const NAMES = { "Solver A": "First solver", "Solver B": "Second solver", "Solver C": "Third solver", Calculator: "Calculator" };

function checksBlock(r, hasStudent) {
  const checks = list(r.checks).filter((c) => c && typeof c === "object");
  if (!checks.length) return null;
  const same = r.verdict !== "cant_tell" && checks.length > 1 && checks.every((c) => str(c.answer) && c.agrees_with && c.agrees_with === checks[0].agrees_with);
  const rows = checks.map((c) => {
    const steps = list(c.steps).map(str).filter(Boolean);
    let [m, words] = AGREES[c.agrees_with] || ["ask", "Not compared"];
    if (c.agrees_with === "neither" && !hasStudent) words = "Different from the book";
    if (c.agrees_with === "both" && !hasStudent) words = "Same as the book";
    if (!str(c.answer)) [m, words] = ["ask", "Gave no answer"];
    return h("li", { class: "check" },
      h("div", { class: "check-row" },
        h("span", { class: "check-name" }, NAMES[c.name] || str(c.name) || "Check"),
        h("span", { class: "check-ans" }, str(c.answer) ? answer(c.answer) : null),
        h("span", { class: "check-verdict" }, mark(m), words,
          c.confident === false && str(c.answer) && h("span", { class: "unsure" }, " (it wasn't sure)"))),
      steps.length > 0 && h("details", {},
        h("summary", {}, `See the working, ${steps.length} ${steps.length === 1 ? "step" : "steps"}`),
        h("ol", { class: "steps" }, steps.map((s) => h("li", {}, prose(s))))));
  });
  return h("section", { class: "part checks" },
    h("h2", {}, same ? "The checks agree with each other" : "What each check came back with"),
    h("p", { class: "section-note" }, "The solvers worked separately and never saw the book's answer", hasStudent ? " or yours." : "."),
    h("ul", {}, rows));
}

function nextSteps(r, input, actions) {
  const got = list(r.checks).filter((c) => c && /^Solver/.test(c.name || ""));
  const answers = got.map((c) => str(c.answer)).filter(Boolean);
  const tips = [];
  if (!str(input.context)) tips.push("Add anything the question leans on: an earlier part, a diagram's measurements, or the instruction at the top of the exercise.");
  tips.push("Compare the typed question with the page. One lost minus sign or power is enough to stop us.");
  tips.push("If it has parts (a), (b) and (c), check one part at a time.");
  const note = () => [
    "Could you help me with this question? My answer and the book's don't settle it.", "",
    `Question: ${plain(input.question)}`,
    str(input.context) && `Also given: ${plain(input.context)}`,
    `Book's answer: ${plain(input.book_answer)}`,
    str(input.student_answer) && `My answer: ${plain(input.student_answer)}`,
    ...answers.map((a, i) => `Separate working ${i + 1} gave: ${plain(a)}`),
  ].filter((x) => x !== false && x !== undefined && x !== null).join("\n");
  return h("section", { class: "part next" },
    h("h2", {}, "What to try next"),
    h("ul", { class: "tips" }, tips.map((t) => h("li", {}, t))),
    h("div", { class: "row" },
      h("button", { type: "button", class: "btn btn-main", onclick: actions.edit }, "Fix the question and try again"),
      copyButton("Copy a note for your teacher", note)));
}

function correctionNote(r, input, sample) {
  const src = (sample && sample.source) || {};
  const book = h("input", { type: "text", id: "note-book", autocomplete: "off", value: str(src.title) });
  const place = h("input", { type: "text", id: "note-place", autocomplete: "off", placeholder: "Section 2.3, question 14" });
  const text = h("textarea", { id: "note-text", rows: "14", spellcheck: "true" });
  const ok = h("input", { type: "checkbox", id: "note-ok" });
  const warn = h("p", { class: "field-error", role: "alert" });
  let touched = false;
  const build = () => {
    if (touched) return;
    const code = str(r.proof && r.proof.python);
    text.value = [
      `Subject: Possible wrong answer in ${str(book.value) || "[book]"}, ${str(place.value) || "[section and question]"}`, "",
      "Hello,", "",
      "I think the printed answer to this question is wrong.", "",
      `Question: ${plain(input.question)}`,
      ...(str(input.context) ? [`Also given: ${plain(input.context)}`] : []),
      `Printed answer: ${plain(input.book_answer)}`,
      `Answer I get: ${plain(r.our_answer)}`, "",
      ...(code ? ["You can check it with this Python code (it needs SymPy):", "", code, ""] : []),
      "I used Overrule, which has separate AI solvers and an exact calculator work the question out, and then I reread it myself. If I've misread the question, please tell me.", "",
      "Thank you,", "[your name]",
    ].join("\n");
  };
  book.addEventListener("input", build);
  place.addEventListener("input", build);
  text.addEventListener("input", () => { touched = true; });
  ok.addEventListener("change", () => { if (ok.checked) warn.textContent = ""; });
  build();
  return h("section", { class: "part note" },
    h("h2", {}, "Tell the author"),
    h("p", { class: "section-note" }, sample
      ? "This is one of our examples, so check the book's own list of corrections before you send anything."
      : "Authors of free textbooks do fix these. Read the note first, because it goes out under your name."),
    h("div", { class: "two" },
      h("div", { class: "field" }, h("label", { for: "note-book" }, "Book"), book),
      h("div", { class: "field" }, h("label", { for: "note-place" }, "Where in the book"), place)),
    h("div", { class: "field" }, h("label", { for: "note-text" }, "Your note"), text),
    h("label", { class: "tickline", for: "note-ok" }, ok, h("span", {}, "I've reread the question in the book, and this note is right.")),
    warn,
    copyButton("Copy the note", () => {
      if (!ok.checked) {
        warn.textContent = "Reread the question in the book and tick the box first.";
        ok.focus();
        return null;
      }
      return text.value;
    }, "btn btn-main"));
}

export function renderResult(root, { result, input, sample, actions }) {
  const r = result && typeof result === "object" ? result : {};
  const v = KNOWN.includes(r.verdict) ? r.verdict : "cant_tell";
  const hasStudent = !!str(input.student_answer);
  const cmp = r.comparisons && typeof r.comparisons === "object" ? r.comparisons : {};
  const [big, sub, marks] = verdictWords(v, hasStudent, hasStudent && cmp.student === "equal");
  const settled = v !== "cant_tell";
  const reason = str(r.reason);

  const title = h("h1", { tabindex: "-1", id: "verdict" }, big);
  const src = sample && sample.source;
  root.replaceChildren(
    h("section", { class: `verdict v-${v}`, "aria-labelledby": "verdict" }, h("div", { class: "wrap verdict-in" },
      h("div", { class: "verdict-marks" }, marks.map(mark)),
      h("div", {}, title, h("p", { class: "verdict-sub" }, sub)))),

    h("div", { class: "wrap sheet" },
      sample && h("p", { class: "saved" }, h("b", {}, "Saved result."), " We ran this example earlier. Nothing was checked live just now."),
      h("div", { class: "question" },
        h("h2", { class: "q-label" }, "Question"),
        h("div", { class: "q-text" }, prose(input.question)),
        str(input.context) && h("p", { class: "q-context" }, "Given: ", prose(input.context)),
        sample && /^\/?data\/[\w./-]+\.(png|jpe?g|webp)$/i.test(str(sample.image)) && !str(sample.image).includes("..") && h("img", { class: "q-image", src: str(sample.image).replace(/^\//, ""), alt: "The page this example came from" }),
        src && str(src.title) && h("p", { class: "small" }, "From ", link(src.url, str(src.title)), str(src.license) && `, ${str(src.license)}`)),

      h("section", { class: `answers n${2 + (hasStudent ? 1 : 0)}`, "aria-label": "The answers side by side" },
        cell("The book says", input.book_answer, cmp.book, settled && cmp.book === "different"),
        hasStudent && cell("You wrote", input.student_answer, cmp.student, settled && cmp.student === "different"),
        settled
          ? h("div", { class: "cell cell-ours" }, h("h3", {}, "We got"), h("div", { class: "ans" }, answer(r.our_answer)), h("p", { class: "cell-note" }, mark("equal"), h("span", {}, "Worked out from the question alone")))
          : h("div", { class: "cell cell-open" }, h("h3", {}, "We got"), h("div", { class: "ans ans-none" }, "No answer we'd stand behind"), h("p", { class: "cell-note" }, mark("ask"), h("span", {}, "See what each check said below")))),

      reason && h("section", { class: "part why" }, h("h2", {}, settled ? "Why" : "Why we stopped"), h("p", {}, prose(reason))),
      str(r.first_wrong_step) && h("section", { class: "part slip" }, h("h2", {}, "Where it first goes wrong"), h("p", {}, prose(r.first_wrong_step))),
      !settled && nextSteps(r, input, actions),
      checksBlock({ ...r, verdict: v }, hasStudent),
      r.proof && proofBlock(r.proof) && h("section", { class: "part proof-part" },
        h("h2", {}, settled ? "Don't trust us, run it" : "The calculator's part, if you want to run it"), proofBlock(r.proof)),
      v === "book_wrong" || v === "both_wrong" ? correctionNote(r, input, sample) : null,
      h("div", { class: "row end" },
        h("button", { type: "button", class: settled ? "btn btn-main" : "btn btn-plain", onclick: actions.home }, "Check another question"),
        settled && h("button", { type: "button", class: "btn btn-plain", onclick: actions.edit }, sample ? "Edit this one and check it live" : "Edit this one and check again")))
  );
  return title;
}
