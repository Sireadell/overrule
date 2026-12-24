"""Where the book sources live, and which files are really part of each book."""
import os
from pathlib import Path
from lxml import etree

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / "work" / "scan"
XI = "{http://www.w3.org/2001/XInclude}include"

BOOKS = {
    "orcca": dict(title="ORCCA: Open Resources for Community College Algebra", licence="CC BY 4.0",
                  url="https://github.com/PCCMathSAC/orcca", root="src/orcca.ptx",
                  commit="466b462bf1c20ca264f7b4e6280adffbcad0918f",
                  # In the source repository, but switched off in the current 3rd edition build.
                  extra=["src/chapter-%s.ptx" % c for c in (
                      "exponents-and-polynomials", "radical-expressions-and-equations", "solving-quadratic-equations",
                      "quantities-in-the-physical-world", "topics-in-graphing", "factoring", "functions",
                      "rational-functions-and-equations", "graphs-and-equations")]),
    "apex": dict(title="APEX Calculus", licence="CC BY-NC 4.0",
                 url="https://github.com/APEXCalculus/APEXCalculusPTX", root="ptx/apex.ptx",
                 folder="APEXCalculusPTX",
                 commit="34a586965b0f50e36942d78fd688881a171eef90"),
    "discrete": dict(title="Discrete Mathematics: An Open Introduction, 4th edition", licence="CC BY-NC-SA 4.0",
                     url="https://github.com/oscarlevin/discrete-book", root="source/dmoi.ptx",
                     folder="discrete-book",
                     commit="1a2005c6797bec10289f09e706f81c6c4b809a52"),
}


def books_dir():
    d = os.environ.get("OVERRULE_BOOKS")
    if not d:
        raise SystemExit("Set OVERRULE_BOOKS to the folder holding the cloned book sources (see scan/SOURCES.md).")
    return Path(d)


def load(path):
    # No network, no outside entities: the files are untrusted data.
    p = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, remove_comments=True,
                        remove_pis=True, huge_tree=True, recover=False)
    return etree.parse(str(path), p).getroot()


def files(book, extra=True):
    """Every source file reached from the book's root file, in reading order.
    With extra, also chapters kept in the repository but left out of the current build."""
    b = BOOKS[book]
    base = (books_dir() / b.get("folder", book)).resolve()
    seen, out = set(), []

    def walk(p):
        p = p.resolve()
        if p in seen or not p.exists() or base not in p.parents:
            return
        seen.add(p)
        try:
            r = load(p)
        except etree.XMLSyntaxError as e:
            print("skipped, not valid XML:", p.name, e)
            return
        out.append((str(p.relative_to(base)).replace("\\", "/"), r))
        for i in r.iter(XI):
            if i.get("parse") != "text" and i.get("href"):
                walk(p.parent / i.get("href"))
    walk(base / b["root"])
    for x in b.get("extra", []) if extra else []:
        walk(base / x)
    return out


def blob(book, path, line=None):
    """Link to the exact file version we read."""
    b = BOOKS[book]
    return "%s/blob/%s/%s%s" % (b["url"], b["commit"], path, "#L%d" % line if line else "")
