// Shared helpers. Everything that comes from the API or a data file is untrusted:
// it only ever reaches the page through textContent or KaTeX with trust off.

export function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "value") el.value = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

export const str = (v) => (typeof v === "string" ? v.trim() : typeof v === "number" ? String(v) : "");
export const list = (v) => (Array.isArray(v) ? v : []);
export const count = (v) => (Number.isFinite(v) && v >= 0 ? Math.floor(v) : 0);
export const plural = (n, one, many = one + "s") => `${n.toLocaleString("en")} ${n === 1 ? one : many}`;

export function safeUrl(u) {
  try {
    const url = new URL(str(u));
    return url.protocol === "https:" || url.protocol === "http:" ? url.href : null;
  } catch { return null; }
}

export function link(href, text) {
  const url = safeUrl(href);
  return url ? h("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, text) : h("span", {}, text);
}

export async function getJSON(path) {
  const r = await fetch(path, { cache: "no-cache" });
  if (!r.ok) throw new Error("missing");
  return r.json();
}

/* ---------- maths ---------- */

const KATEX = { throwOnError: true, trust: false, strict: "ignore", maxSize: 20, maxExpand: 200 };
const DELIMS = /(\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)|\$(?!\s)[^$\n]*?[^\s$]\$(?!\d))/;
const FUNCS = /^(sin|cos|tan|sec|csc|cot|log|exp|lim|max|min|det|arcsin|arccos|arctan|sinh|cosh|tanh)$/;

function words(s) {
  const bare = s.replace(/\\(text|mathrm|operatorname|textbf|mathbf)\s*\{[^}]*\}/g, " ").replace(/\\[a-zA-Z]+/g, " ");
  return (bare.match(/[A-Za-z]{3,}/g) || []).filter((w) => !FUNCS.test(w));
}

// Maths from a stranger's link could hide part of a question with white text, comments or overlaps.
// There we typeset only commands that can't hide anything, and show the rest as typed.
const HONEST = new Set(("frac dfrac tfrac sqrt left right middle text mathrm textbf textit mathbf mathit mathbb mathcal boldsymbol operatorname "
  + "cdot times div pm mp ast star circ bullet le leq ge geq lt gt ne neq approx equiv sim simeq cong propto infty to gets mapsto rightarrow leftarrow Rightarrow Leftarrow leftrightarrow Leftrightarrow longrightarrow implies iff "
  + "alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi pi rho sigma tau upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega "
  + "sin cos tan sec csc cot arcsin arccos arctan sinh cosh tanh coth log ln exp lim max min sup inf det dim ker gcd deg arg mod bmod pmod "
  + "int iint iiint oint sum prod partial nabla prime ell degree angle triangle parallel perp vec hat bar overline underline dot ddot overset underset overrightarrow "
  + "cup cap in notin ni subset subseteq supset supseteq emptyset varnothing setminus forall exists neg lnot land lor wedge vee oplus otimes therefore because "
  + "binom dbinom tbinom choose begin end quad qquad ldots cdots dots dotsc dotsb vdots ddots mid nmid vert Vert lvert rvert lVert rVert langle rangle lfloor rfloor lceil rceil lbrace rbrace "
  + "big Big bigg Bigg bigl bigr Bigl Bigr biggl biggr Biggl Biggr displaystyle textstyle limits nolimits boxed").split(" "));
let strict = false;
export function strictMaths() { strict = true; }

function hidesNothing(src) {
  const s = src.replace(/\\\\(?!\s*\[)/g, " ");
  return !/(^|[^\\])%/.test(s) && !/\\\\/.test(s) && !/(?:(?:\\[ ,;:!]|\\q?quad|~)\s*){4}/.test(s)
    && [...s.matchAll(/\\([a-zA-Z]+)/g)].every((m) => HONEST.has(m[1])) && !/\\[^a-zA-Z ,;:!{}%#$&|]/.test(s);
}

function tex(src, display = false) {
  const span = h("span", { class: display ? "math math-block" : "math" });
  if (strict && !hidesNothing(src)) {
    span.className = "math-raw";
    span.textContent = src;
    return span;
  }
  try {
    window.katex.render(src, span, { ...KATEX, displayMode: display });
  } catch {
    span.className = "math-raw";
    span.textContent = src;
  }
  return span;
}

// Prose with bare LaTeX in it and no dollar signs: render only the maths runs.
// People type sin(x) and 12 pi. Without a backslash KaTeX would set those as s, i, n.
function named(src) {
  if (src.includes("\\")) return src;
  return src.replace(/(^|[^a-zA-Z])([b-zB-Z]?)(arcsin|arccos|arctan|sinh|cosh|tanh|sin|cos|tan|sec|csc|cot|log|ln|exp|pi|theta)(?![a-zA-Z])/g, "$1$2\\$3 ");
}

// The same text for a note someone will paste into an email: no dollar signs or escaped braces.
export function plain(raw) {
  let s = String(raw ?? "").replace(/\$\$?((?!\s)[^$\n]*?[^\s$])\$\$?(?!\d)/g, "$1");
  s = s.replace(/\\(?:text|mathrm|operatorname)\s*\{([^{}]*)\}/g, "$1").replace(/\\(?:left|right)(?![a-zA-Z])/g, "").replace(/\\(?:[ ,;:]|q?quad(?![a-zA-Z]))/g, " ");
  const wrap = (x) => (/^(?:[\w.]+|\\[a-zA-Z]+)$/.test(x.trim()) ? x.trim() : `(${x.trim()})`);
  for (let i = 0, was = ""; i < 20 && was !== s; i++) {
    was = s;
    s = s.replace(/\\sqrt\s*\{([^{}]*)\}/g, "sqrt($1)").replace(/\\[dt]?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}/g, (_, a, b) => `${wrap(a)}/${wrap(b)}`);
  }
  const signs = { cdot: "*", times: "\u00d7", div: "\u00f7", pi: "pi", pm: "\u00b1", le: "\u2264", leq: "\u2264", ge: "\u2265", geq: "\u2265", ne: "\u2260", neq: "\u2260", infty: "infinity" };
  return s.replace(/\\([a-zA-Z]+)/g, (m, n) => (Object.hasOwn(signs, n) ? signs[n] : m)).replace(/\\([{}%#])/g, "$1").replace(/ {2,}/g, " ");
}

function looseMath(s) {
  const out = [];
  let run = [], depth = 0;
  const flush = () => {
    if (!run.length) return;
    let src = run.join(" "), tail = "";
    const m = src.match(/[.,;:?]+$/);
    if (m) { tail = m[0]; src = src.slice(0, -tail.length); }
    out.push(/[\\^_]/.test(src) ? tex(named(src)) : src, tail + " ");
    run = [];
  };
  for (const t of s.split(/\s+/)) {
    const isWord = /^["'(]?[A-Za-z]{2,}[)"'.,;:?!]*$/.test(t) || /^[aAI]$/.test(t);
    if (depth > 0 || (!isWord && /[\\^_{}=+*/<>|\d-]|^[a-zA-Z][,.;:?]?$/.test(t))) {
      run.push(t);
      depth += (t.match(/\{/g) || []).length - (t.match(/\}/g) || []).length;
      if (/[.,;:?]$/.test(t) && depth <= 0) flush();
    } else { flush(); out.push(t + " "); }
  }
  flush();
  return out;
}

// Mixed text and maths, such as a question or a reason.
export function prose(raw) {
  const s = str(raw), box = document.createDocumentFragment();
  if (!s) return box;
  const parts = s.split(DELIMS);
  if (parts.length === 1) {
    if (!/[\\^_]/.test(s)) box.append(s);
    else if (!words(s).length) box.append(tex(s));
    else box.append(...looseMath(s));
    return box;
  }
  for (const p of parts) {
    if (!p) continue;
    if (p.startsWith("$$") || p.startsWith("\\[")) box.append(tex(p.slice(2, -2), true));
    else if (p.startsWith("\\(")) box.append(tex(p.slice(2, -2)));
    else if (p.length > 2 && p.startsWith("$") && p.endsWith("$")) box.append(tex(p.slice(1, -1)));
    else box.append(p);
  }
  return box;
}

// A lone answer: usually all maths, sometimes a phrase.
export function answer(raw) {
  const s = str(raw);
  if (!s) return h("span", { class: "quiet" }, "No answer");
  if (!DELIMS.test(s) && !words(s).length && !/\*\*|sqrt/.test(s.replace(/\\sqrt/g, ""))) {
    return tex(/\\/.test(s) ? s : named(s).replace(/%/g, "\\%").replace(/#/g, "\\#"));
  }
  const span = h("span", {});
  span.append(prose(s));
  return span;
}

const rows = (s) => str(s).split(/\r?\n/).map((x) => x.trim()).filter(Boolean);

// The checker takes the last line of the working as the answer when none was typed.
export const studentSaid = (input) => str(input.student_answer) || rows(input.student_work).at(-1) || "";

export function workLines(raw) {
  const found = rows(raw);
  return found.length ? h("ol", { class: "steps" }, found.map((s) => h("li", {}, prose(s)))) : null;
}

/* ---------- the marker's pen ---------- */

const PEN = {
  tick: ["M4 15 C7 17 9 20 11 24 C14 15 20 8 28 4"],
  cross: ["M6 6 C13 12 19 19 26 26", "M26 5 C19 12 12 19 5 27"],
  ask: ["M9 10 C9 4 23 3 23 11 C23 17 16 16 16 21", "M16 26.6 L16.1 27"],
  equal: ["M6 12 C13 11 20 11 26 12", "M6 20 C13 19 20 19 26 20"],
};

export function mark(kind) {
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 32 32");
  svg.setAttribute("class", `pen pen-${kind}`);
  svg.setAttribute("aria-hidden", "true");
  for (const d of PEN[kind] || PEN.ask) {
    const p = document.createElementNS(NS, "path");
    p.setAttribute("d", d);
    p.setAttribute("pathLength", "1");
    svg.append(p);
  }
  return svg;
}

// What went wrong, and a way to the saved examples when the checker can't answer.
export function alertBox(err, examples) {
  return h("div", { class: "alert", role: "alert", tabindex: "-1" }, h("b", {}, err.title), h("p", {}, err.help),
    ["rate_limited", "upstream", "timeout", "missing", "offline"].includes(err.code) && h("a", { href: examples }, "Open a saved example instead"));
}

/* ---------- copy and proof ---------- */

export async function copyText(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch { /* older browsers */ }
  const t = h("textarea", { class: "offscreen", "aria-hidden": "true" });
  t.value = text;
  document.body.append(t);
  t.select();
  let ok = false;
  try { ok = document.execCommand("copy"); } catch { ok = false; }
  t.remove();
  return ok;
}

export function copyButton(label, getText, cls = "btn btn-plain") {
  const live = h("span", { class: "copied", role: "status" });
  const b = h("button", { type: "button", class: cls }, label);
  b.addEventListener("click", async () => {
    const text = getText();
    if (text === null) return;
    live.textContent = (await copyText(text)) ? "Copied" : "Couldn't copy. Select the text and copy it by hand.";
    setTimeout(() => { live.textContent = ""; }, 4000);
  });
  return h("span", { class: "copy" }, b, live);
}

export function proofBlock(proof) {
  if (!proof || typeof proof !== "object") return null;
  const code = str(proof.python), expr = str(proof.expression), res = str(proof.result);
  if (!code && !expr) return null;
  return h("div", { class: "proof" },
    expr && h("p", { class: "proof-line" }, h("code", {}, expr), res && h("span", { class: "gives" }, " gives "), res && h("code", {}, res)),
    code && h("pre", { tabindex: "0", "aria-label": "Python proof" }, h("code", {}, code)),
    code && h("div", { class: "proof-actions" },
      copyButton("Copy the proof", () => code),
      link("https://live.sympy.org/", "Open a free page to run it")),
    code && h("p", { class: "small" }, "Paste it there and run it, or use Python with SymPy on your own computer."));
}
