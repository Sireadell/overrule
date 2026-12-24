"""Every published mistake must still be proved by its own short program."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parent.parent / "public" / "data" / "findings.json"
D = json.loads(DATA.read_text(encoding="utf-8"))
ALLOWED = {"sympy", "mpmath", "math", "fractions"}


@pytest.mark.parametrize("f", D["findings"], ids=lambda f: f["id"])
def test_proof_runs(f):
    code = f["proof"]["python"]
    assert set(re.findall(r"^(?:from|import) (\w+)", code, re.M)) <= ALLOWED
    p = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stderr
    assert p.stdout.strip() == f["proof"]["result"]


def test_page_fields():
    titles = {b["title"] for b in D["books"]}
    ids = [f["id"] for f in D["findings"]]
    assert len(ids) == len(set(ids))
    assert D["scanned"] == sum(b["scanned"] for b in D["books"])
    for f in D["findings"]:
        assert f["book"] in titles
        assert f["printed"] != f["correct"]
        assert f["status"] == "found" and f["report_url"] is None
        assert re.search(r"/blob/[0-9a-f]{40}/.+#L\d+$", f["url"])
    assert "\u2014" not in DATA.read_text(encoding="utf-8")


# The right value for each entry, typed in separately from the proof as a second guard.
RIGHT = {
    "orcca-percent-24": "7.2", "orcca-order-of-operations": "-1/2", "orcca-table-x2": "(1, 1)",
    "orcca-linear-equation": "1/2\nwith 3: 1/10", "orcca-cube-root-equation": "-11", "orcca-table-3x2": "(-1, -3)",
    "orcca-table-x2-minus-3": "[6, 1, -2, -2, 1, 6]", "orcca-table-line": "[(-3, -8), (0, -3), (6, 7)]",
    "orcca-table-heading": "-6", "orcca-table-co2": "(58, 312)", "apex-surface-area": "3/2",
    "apex-double-polar": "0.173287 = ln(2)/4 = 0.173287", "apex-total-distance": "17/2", "apex-sling": "75.4",
    "apex-solid-mass": "34/5 - 15*pi/16 = 3.855", "apex-triple-fraction": "65536/315", "apex-fluid-force-depth": "4.006",
}


def test_results_match_the_correction():
    assert {f["id"]: f["proof"]["result"] for f in D["findings"]} == RIGHT
