import { h, str, list, count, plural, getJSON, mark } from "./common.js";

const MAX_SQUARES = 400;

function squares(groups) {
  const total = groups.reduce((a, g) => a + g.n, 0);
  const label = groups.map((g) => `${g.n} ${g.name}`).join(", ");
  const body = total <= MAX_SQUARES
    ? h("div", { class: "squares", role: "img", "aria-label": label }, groups.flatMap((g) => Array.from({ length: g.n }, () => h("i", { class: `sq sq-${g.kind}` }, mark(g.mark)))))
    : h("div", { class: "bars", role: "img", "aria-label": label }, groups.filter((g) => g.n).map((g) => { const i = h("i", { class: `sq-${g.kind}` }); i.style.flexGrow = g.n; return i; }));
  return h("div", {}, body, h("ul", { class: "legend" }, groups.map((g) => h("li", {},
    h("span", { class: `sq sq-${g.kind}` }, mark(g.mark)), h("b", {}, g.n.toLocaleString("en")), " ", g.name))));
}

const broken = (d) => [
  { n: count(d.caught), name: "caught", kind: "good", mark: "tick" },
  { n: count(d.cant_tell_planted), name: "can't tell", kind: "ask", mark: "ask" },
  { n: count(d.missed), name: "missed", kind: "bad", mark: "cross" },
];
const clean = (d) => [
  { n: count(d.passed), name: "passed", kind: "good", mark: "tick" },
  { n: count(d.cant_tell_clean), name: "can't tell", kind: "ask", mark: "ask" },
  { n: count(d.false_blame), name: "wrongly blamed", kind: "bad", mark: "cross" },
];

function render(d) {
  const box = document.getElementById("accuracy");
  if (!d || !count(d.n)) {
    box.replaceChildren(h("section", { class: "acc-body" }, h("div", { class: "wrap" }, h("div", { class: "empty" },
      h("h2", {}, "No results yet"),
      h("p", {}, "The full test is still running, so there is no score to show yet. When it's done, this page will show the misses and the wrong accusations next to the catches."),
      h("p", {}, h("a", { href: "index.html" }, "Try it on a question"))))));
    return;
  }
  const planted = count(d.planted), ok = count(d.clean), blamed = count(d.false_blame), caught = count(d.caught), missed = count(d.missed);
  const base = d.baseline && typeof d.baseline === "object" && (count(d.baseline.planted) || count(d.baseline.clean) || count(d.baseline.caught) || count(d.baseline.passed)) ? d.baseline : null;
  const notes = list(d.notes).map(str).filter(Boolean);
  const row = (name, get) => h("tr", {}, h("th", { scope: "row" }, name), h("td", {}, get(d)), h("td", {}, get(base)));
  box.replaceChildren(
    h("section", { class: "acc-body" }, h("div", { class: "wrap" },
      h("p", { class: "acc-key" }, "It blamed ", h("b", {}, blamed.toLocaleString("en")), ` of ${plural(ok, "correct key")} by mistake, and it caught `, h("b", {}, caught.toLocaleString("en")), ` of the ${planted.toLocaleString("en")} we broke.`),
      h("div", { class: "acc-two" },
        h("div", {}, h("h2", {}, `${plural(planted, "key")} we broke`), h("p", { class: "section-note" }, missed ? `One square is one question. It let ${plural(missed, "wrong key")} through as right.` : "One square is one question. A good checker catches these."), squares(broken(d))),
        h("div", {}, h("h2", {}, `${plural(ok, "key")} we left alone`), h("p", { class: "section-note" }, "Blaming one of these is the worst thing Overrule can do."), squares(clean(d)))))),
    base && h("section", { class: "acc-base" }, h("div", { class: "wrap" },
      h("h2", {}, "Against asking one AI"),
      h("p", { class: "section-note" }, "Same questions, same keys."),
      h("div", { class: "table-wrap", tabindex: "0", role: "region", "aria-label": "Comparison table" }, h("table", {},
        h("thead", {}, h("tr", {}, h("th", { scope: "col" }, ""), h("th", { scope: "col" }, "Overrule"), h("th", { scope: "col" }, str(base.name) || "One AI, asked once"))),
        h("tbody", {},
          row("Correct keys wrongly blamed", (x) => count(x.false_blame)),
          row("Broken keys caught", (x) => count(x.caught)),
          row("Broken keys missed", (x) => count(x.missed)),
          row("Said it couldn't tell", (x) => count(x.cant_tell_planted) + count(x.cant_tell_clean))))))),
    h("section", { class: "acc-notes" }, h("div", { class: "wrap" },
      h("h2", {}, "About this test"),
      h("p", {}, plural(count(d.n), "question"), str(d.date) && `, last run ${str(d.date)}`, "."),
      notes.length > 0 && h("ul", {}, notes.map((n) => h("li", {}, n)))))
  );
}

getJSON("data/benchmark.json").then(render, () => render(null));
