// A proof page keeps everything after the # in its own address, so nothing is stored anywhere.
// Whatever comes back out of a link is untrusted: size-limited, cleaned, and only ever shown as text.
import { str, list, studentSaid } from "./common.js";

const VERSION = "v1.";
const MAX_LINK = 16000;
// short key in the link: [name, longest allowed]. The first five match what the checker accepts.
const PARTS = {
  q: ["question", 4000], c: ["context", 4000], b: ["book_answer", 1500], s: ["student_answer", 1500], k: ["student_work", 1500],
  v: ["verdict", 20], o: ["our_answer", 1500], w: ["first_wrong_step", 1500],
  e: ["expression", 4000], r: ["result", 1500], p: ["python", 6000], f: ["from", 400],
};
const NEEDED = ["question", "book_answer", "our_answer", "expression", "result"];
const VERDICTS = ["book_wrong", "student_wrong", "both_wrong", "all_agree"];

// Characters nobody can see could make the question on screen differ from the one we check.
const visible = (s) => s.replace(/\r\n?/g, "\n").replace(/(?!\n|\t)[\p{Cc}\p{Cf}]/gu, "").replace(/[\t\p{Zs}\u115f\u1160\u2800\u3164\uffa0]+/gu, " ").trim();

/* ---------- is this code only a calculation? ---------- */

const CALLS = new Set(("sin cos tan sec csc cot asin acos atan acot asec acsc sinh cosh tanh sech csch coth asinh acosh atanh acoth asech acsch "
  + "exp ln log sqrt cbrt root Abs factorial floor ceiling erf binomial atan2 Min Max integrate diff limit summation product solve "
  + "gcd lcm solve_univariate_inequality Eq Integer Matrix tuple").split(" "));
const VALUES = ["pi", "E", "oo", "I"];

function onlyMaths(expr, names) {
  // Each inequality ends in this one setting, and only inequalities may be joined with .intersect.
  if ((expr.match(/\brelational\b/g) || []).length !== (expr.match(/\bsolve_univariate_inequality\(/g) || []).length) return false;
  const s = expr.replace(/\bRational\('\d*\.?\d+(?:[eE][-+]?\d+)?'\)/g, "1").replace(/, '(?:\+-|\+|-)'\)/g, ")").replace(/\)\.(?:norm|det)\(\)/g, ")").replace(/\)\.(?:cross|dot)\(/g, ")*(")
    .replace(/, relational=False\)\.intersect\((?=solve_univariate_inequality\()/g, ")*(").replace(/, relational=False\)/g, ")")
    .replace(/\)\.subs\((?=[A-Za-z]\w*, )/g, ")*(");
  if (!/^(?:\d+(?:\.\d+)?(?![\w.])|[A-Za-z]\w*(?!\w)|[<>]=?|[-+*/(), ])+$/.test(s)) return false;
  for (const m of s.matchAll(/([A-Za-z]\w*)( *\()?/g)) {
    if (m[2] ? !CALLS.has(m[1]) : !names.includes(m[1]) && !VALUES.includes(m[1])) return false;
  }
  return true;
}

// People are told to run this code, so a link may only carry the exact kind of script our calculator writes.
export function isPlainCalculation(code) {
  const blocks = str(code).replace(/\r/g, "").split("\n\n");
  return blocks.every((block) => {
    const m = block.match(/^from sympy import \*\n(?:([A-Za-z]\w*(?:, [A-Za-z]\w*)*) = symbols\('[A-Za-z]\w*(?: [A-Za-z]\w*)*', real=True\)\n)?result = ([^\n]+)\nprint\(result\)(?:\nprint\(N\(result\)\))?$/);
    if (!m) return false;
    const names = m[1] ? m[1].split(", ") : [];
    return !names.some((n) => CALLS.has(n) || ["print", "N", "Rational", "symbols"].includes(n)) && onlyMaths(m[2], names);
  });
}

/* ---------- reading and writing links ---------- */

// Returns the cleaned contents, or null when the link is cut short, too big or not one of ours.
export function openLink(hash) {
  const raw = str(hash).replace(/^#/, "");
  if (!raw.startsWith(VERSION) || raw.length > MAX_LINK || !/^[\w-]+$/.test(raw.slice(VERSION.length))) return null;
  let got;
  try {
    const bytes = Uint8Array.from(atob(raw.slice(VERSION.length).replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
    got = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
  } catch { return null; }
  if (!got || typeof got !== "object" || Array.isArray(got)) return null;
  const out = {};
  for (const [key, [name, cap]] of Object.entries(PARTS)) {
    const v = Object.hasOwn(got, key) ? got[key] : "";
    if (typeof v !== "string" || v.length > cap) return null;
    out[name] = visible(v);
  }
  if (!VERDICTS.includes(out.verdict) || NEEDED.some((n) => !out[n])) return null;
  out.student_answer = studentSaid(out);
  if (!out.student_answer && ["student_wrong", "both_wrong"].includes(out.verdict)) return null;
  if (out.python && !isPlainCalculation(out.python)) return null;
  return out;
}

function pack(values) {
  const short = {};
  for (const [key, [name]] of Object.entries(PARTS)) if (values[name]) short[key] = values[name];
  let bin = "";
  for (const b of new TextEncoder().encode(JSON.stringify(short))) bin += String.fromCharCode(b);
  return VERSION + btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

// The calculator worked the answer out and it passed.
export function hasProof(r) {
  const p = r && r.proof;
  if (!p || typeof p !== "object" || !str(p.expression) || !str(p.result)) return false;
  return !list(r.checks).some((c) => c && c.name === "Calculator" && c.confident === false);
}

export function provesBookWrong(r) {
  return hasProof(r) && ["book_wrong", "both_wrong"].includes(r.verdict) && !!r.comparisons && r.comparisons.book === "different";
}

// The full address of the proof page, or null when there is no proof or it won't fit.
export function proofLink(r, input, from = "") {
  if (!hasProof(r)) return null;
  const values = {
    question: str(input.question), context: str(input.context), book_answer: str(input.book_answer), student_answer: studentSaid(input), student_work: str(input.student_work),
    verdict: r.verdict, our_answer: str(r.our_answer), first_wrong_step: str(r.first_wrong_step),
    expression: str(r.proof.expression), result: str(r.proof.result), python: str(r.proof.python), from: str(from).slice(0, 400),
  };
  if (!isPlainCalculation(values.python)) values.python = "";
  for (const drop of [null, "python", "first_wrong_step"]) {
    if (drop) values[drop] = "";
    const hash = pack(values);
    if (openLink(hash)) return new URL(`proof.html#${hash}`, location.href).href;
  }
  return null;
}
