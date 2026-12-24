"""One command, no keys needed: python check.py prints PASS or FAIL.

The tests are dealt out to a few pytest runs that work side by side.
"""
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENV = dict(os.environ, GEMINI_API_KEY="", GROQ_API_KEY="", ADAPTION_API_KEY="", PYTHONIOENCODING="utf-8")
PYTEST = [sys.executable, "-m", "pytest", "-q"]
WORKERS = max(2, min(6, (os.cpu_count() or 2) // 2))


def run(args):
    done = subprocess.run(PYTEST + args, cwd=ROOT, env=ENV, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return done.returncode, done.stdout + done.stderr


def run_group(tests):
    # The names go in a file because a long list does not fit on a Windows command line.
    with tempfile.TemporaryDirectory() as folder:
        listing = Path(folder) / "tests.txt"
        listing.write_text("\n".join(tests), encoding="utf-8")
        return run([f"@{listing}"])


def main():
    code, out = run(["--collect-only", "tests"])
    tests = [line.strip() for line in out.splitlines() if "::" in line]
    if code or not tests:
        print(out)
        return 1
    groups = [tests[i::WORKERS] for i in range(WORKERS) if tests[i::WORKERS]]
    ran, failed = 0, False
    with ThreadPoolExecutor(len(groups)) as pool:
        for code, out in pool.map(run_group, groups):
            # A browser closing early can print a server warning after pytest's summary, so look for the summary itself.
            done = [line for line in out.splitlines() if re.search(r"\d+ (?:passed|failed|skipped|error).* in [\d.]+s", line)]
            last = done[-1] if done else "no output"
            print(out if code else last)
            failed |= code != 0
            ran += sum(int(n) for n in re.findall(r"(\d+) (?:passed|failed|skipped|error)", last))
    if ran != len(tests):
        print(f"{len(tests)} tests were found but {ran} were run")
        failed = True
    return int(failed)


if __name__ == "__main__":
    result = main()
    print("FAIL" if result else "PASS")
    sys.exit(result)
