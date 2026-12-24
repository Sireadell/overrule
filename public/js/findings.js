import { h, str, list, count, plural, getJSON, prose, answer, link, safeUrl, proofBlock } from "./common.js";

const STATUS = {
  found: "Not sent to the author yet",
  reported: "Sent to the author",
  accepted: "The author agreed",
};

function entry(f) {
  const where = str(f.location) || "Location not recorded";
  const status = STATUS[f.status] || STATUS.found;
  return h("li", { class: "erratum", id: str(f.id) || null },
    h("div", { class: "err-where" },
      h("h3", {}, safeUrl(f.url) ? link(f.url, where) : where),
      h("p", { class: `err-status s-${STATUS[f.status] ? f.status : "found"}` }, safeUrl(f.report_url) ? link(f.report_url, status) : status)),
    h("div", { class: "err-main" },
      h("p", { class: "err-line" },
        h("span", { class: "err-word" }, "For "), h("span", { class: "struck err-ans" }, answer(f.printed)),
        h("span", { class: "err-word" }, " read "), h("span", { class: "err-ans err-right" }, answer(f.correct))),
      h("div", { class: "err-q" }, prose(f.question)),
      proofBlock(f.proof) && h("details", {}, h("summary", {}, "Show the proof"), proofBlock(f.proof))));
}

function render(data) {
  const all = list(data && data.findings).filter((f) => f && str(f.printed) && str(f.correct));
  const books = list(data && data.books).filter((b) => b && str(b.title));
  const scanned = count(data && data.scanned);
  const box = document.getElementById("findings");
  if (scanned) {
    document.getElementById("counts").append(h("p", { class: "tally" },
      h("b", {}, scanned.toLocaleString("en")), scanned === 1 ? " printed result checked" : " printed results checked", books.length ? ` in ${plural(books.length, "book")}, ` : ", ",
      h("b", {}, all.length.toLocaleString("en")), all.length === 1 ? " mistake found" : " mistakes found"), str(data.scanned_note) && h("p", { class: "small" }, str(data.scanned_note)));
  }
  if (!all.length) {
    box.replaceChildren(h("div", { class: "empty" },
      h("h2", {}, scanned ? "No mistakes to show yet" : "The list is empty for now"),
      h("p", {}, scanned ? "Nothing in the results checked so far has passed our own review." : "We only list a mistake once it has a proof anyone can run, and the first books are still being checked."),
      h("p", {}, h("a", { href: "index.html" }, "Check a question from your own book"))));
    return;
  }
  const names = [...new Set(all.map((f) => str(f.book) || "Other"))];
  box.replaceChildren(...names.map((name) => {
    const b = books.find((x) => str(x.title) === name) || {};
    const mine = all.filter((f) => (str(f.book) || "Other") === name);
    return h("section", { class: "err-book" },
      h("div", { class: "err-book-head" }, h("h2", {}, safeUrl(b.url) ? link(b.url, name) : name),
        h("p", { class: "small" }, [count(b.scanned) ? `${plural(count(b.scanned), "printed result")} checked` : "", str(b.license)].filter(Boolean).join(". "))),
      h("ul", {}, mine.map(entry)));
  }), h("p", { class: "after" }, "A mistake in one answer doesn't make these bad books. They're free, and their authors fix them when somebody writes in."));
  if (location.hash) document.getElementById(decodeURIComponent(location.hash.slice(1)))?.scrollIntoView();
}

getJSON("data/findings.json").then(render, () => render(null));
