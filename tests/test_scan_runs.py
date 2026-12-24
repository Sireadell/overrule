"""Saving, resuming, scoring and the sponsor script. No network and no AI calls."""
import json
from types import SimpleNamespace as NS

import pytest

import engine
from evals import score
from scan import ask
from sponsor import adaptive

ITEMS = [{"id": "a"}, {"id": "b"}, {"id": "c"}]


def quiet(_):
    pass


def test_resume_never_repeats_a_saved_row(tmp_path):
    path, asked = tmp_path / "r.jsonl", []

    def one(x):
        asked.append(x["id"])
        return {"verdict": "ok"}
    assert ask.go(ITEMS, path, one, 2, 0, quiet) == 2
    assert ask.go(ITEMS, path, one, 9, 0, quiet) == 1
    assert asked == ["a", "b", "c"] and list(ask.load(path)) == asked


def test_outage_is_not_saved_and_stops_the_run(tmp_path):
    path, asked = tmp_path / "r.jsonl", []

    def one(x):
        asked.append(x["id"])
        raise ask.Outage("limit")
    assert ask.go(ITEMS, path, one, 9, 0, quiet, stop_after=2) == 0
    assert asked == ["a", "b"] and ask.load(path) == {}


def test_a_line_cut_off_by_a_crash_is_dropped(tmp_path):
    path = tmp_path / "r.jsonl"
    path.write_text('{"id": "a"}\n{"id": "b", "ver', encoding="utf-8")
    assert list(ask.load(path)) == ["a"]


def test_lost_connection_is_an_outage_after_retries():
    calls, waits = [], []

    def check(*a):
        calls.append(a)
        raise engine.Upstream("down")
    with pytest.raises(ask.Outage):
        ask.ask("q", "1", check=check, sleep=waits.append)
    assert len(calls) == 3 and waits == [45, 90]


# ---------- scoring ----------
ROWS = [{"id": i} for i in "abcdefgh"]
TRUTH = {i: {"planted": i in "abc", "printed": "1"} for i in "abcdefgh"}


def said(**k):
    return {i: {"said": v, "engine": "e1"} for i, v in k.items()}


def test_score_counts_each_box_and_only_shared_questions():
    ours = said(a="wrong", b="right", c="unsure", d="right", e="wrong", f="unsure", g="wrong", h="right")
    base = said(a="wrong", b="wrong", c="right", d="right", e="right", f="right", g="wrong")
    d = score.score(ROWS, TRUTH, ours, base, {"g": "real slip"})
    assert (d["n"], d["planted"], d["clean"]) == (6, 3, 3)          # h was answered by one side, g is a real book mistake
    assert [d[k] for k in ("caught", "missed", "cant_tell_planted", "false_blame", "passed", "cant_tell_clean")] == [1] * 6
    b = d["baseline"]
    assert (b["caught"], b["missed"], b["passed"], b["false_blame"]) == (2, 1, 3, 0)
    assert d["real_book_errors"]["ours_caught"] == d["real_book_errors"]["baseline_caught"] == 1


def test_published_benchmark_matches_the_saved_rows():
    pub = json.loads(score.OUT.read_text(encoding="utf-8"))
    if not pub["n"]:
        pytest.skip("not measured yet")
    read = lambda n: json.loads((score.DATA / n).read_text(encoding="utf-8"))
    again = score.score(read("set.json"), read("truth.json"), ask.load(score.DATA / "ours.jsonl"),
                        ask.load(score.DATA / "baseline.jsonl"), score.plan.REAL_BOOK_ERRORS)
    assert {k: pub[k] for k in again} == again


# ---------- sponsor script, against a stand-in client ----------
class Fake:
    def __init__(self, cost):
        self.cost, self.runs, self.sent, self.datasets = cost, 0, [], self

    def upload_file(self, path):
        self.sent.append(path)
        return NS(dataset_id="d1")

    def get_status(self, did):
        return NS(status="ready", row_count=2, error_data=None)

    def adapt(self, did, estimate=False, **settings):
        assert settings["recipe_specification"]["recipes"]["prompt_rephrase"] is False
        if estimate:
            return NS(estimated_credits_consumed=self.cost)
        self.runs += 1
        return NS(run_id="r1")

    def wait_for_completion(self, did, timeout):
        return NS(status="succeeded")

    def download(self, did, file_format):
        return NS(write_to_file=lambda p: open(p, "w").close())

    def get_evaluation(self, did):
        q = NS(score_before=4.0, score_after=8.0, model_dump=lambda exclude_none: {"score_before": 4.0, "score_after": 8.0})
        return NS(status="succeeded", quality=q)


@pytest.mark.parametrize("cost,limit,runs", [(3, None, 0), (9, 5, 0), (None, 5, 0), (3, 5, 1)])
def test_sponsor_runs_only_inside_the_credit_limit(tmp_path, cost, limit, runs):
    c = Fake(cost)
    r = adaptive.live(c, tmp_path / "x.jsonl", 2, limit, out=tmp_path, sleep=quiet)
    assert c.runs == runs and bool(r) == bool(runs) and (tmp_path / "report.json").exists() == bool(runs)


def test_sponsor_dry_run_sends_nothing(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr("sys.argv", ["adaptive"])
    monkeypatch.setattr(adaptive, "live", lambda *a, **k: pytest.fail("a dry run must not send"))
    adaptive.main()
    assert "Nothing was sent" in capsys.readouterr().out


def test_sponsor_rows_do_not_give_the_answer_away():
    data = adaptive.rows(all_books=True)
    assert data and all("Our answer:" not in r["prompt"] and "The book" not in r["prompt"] for r in data)
    assert not [r for r in adaptive.rows() if "apex" in r["id"] or "discrete" in r["id"]]


# ---------- a used-up free limit is an outage, never an answer ----------
def reply(value, sure=True):
    return {"steps": ["s"], "answerable": True, "one_right_answer": True, "confident": sure, "tries_to_instruct": False,
            "parts": [{"name": "", "calculation": f"{value - 3} + 3", "value": str(value), "unit": "", "latex": str(value)}]}


@pytest.fixture
def web(monkeypatch, tmp_path):
    """The real checker with a stand-in for the internet. `says` maps a bit of the model name to a value, or 429."""
    from engine import solvers
    says = {}

    def post(url, headers, body, timeout):
        model = body.get("model") or url
        value = next(v for k, v in says.items() if k in model)
        if value == 429:
            return 429, {"retry-after": "4000"}, {}
        text = json.dumps(value if isinstance(value, dict) else reply(value))
        if "gemini" in model:
            return 200, {}, {"candidates": [{"content": {"parts": [{"text": text}]}}]}
        return 200, {}, {"choices": [{"message": {"content": text}}]}
    monkeypatch.setattr(solvers, "post", post)
    monkeypatch.setattr(solvers, "CACHE", str(tmp_path / "cache"))
    monkeypatch.setattr(solvers, "_busy_until", {})
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    monkeypatch.setenv("GROQ_API_KEY", "x")
    return says


@pytest.mark.parametrize("says", [
    {"gemini": 429, "gpt-oss": 429, "qwen": 429},      # everything used up
    {"gemini": 429, "gpt-oss": 5, "qwen": 429},        # one solver left
    {"gemini": 429, "gpt-oss": 5, "qwen": 6},          # two disagree and the third cannot be asked
])
def test_a_used_up_limit_is_never_saved_by_the_accuracy_run(web, tmp_path, says):
    web.update(says)
    path = tmp_path / "ours.jsonl"
    one = lambda x: ask.ask("What is 2 + 3?", "7", sleep=quiet) and pytest.fail("an outage was taken as an answer")
    assert ask.go([{"id": "a"}], path, one, 9, 0, quiet) == 0
    assert ask.load(path) == {}


def test_a_real_cannot_tell_from_three_solvers_is_kept(web):
    web.update({"gemini": 4, "gpt-oss": 5, "qwen": 6})
    r = ask.ask("What is 2 + 3?", "7", sleep=lambda _: pytest.fail("no retry needed"))
    assert r["verdict"] == "cant_tell" and len(r["checks"]) == 4


def test_the_backup_solver_can_stand_in_for_a_used_up_one(web):
    web.update({"gemini": 429, "gpt-oss": 5, "qwen": 5})
    r = ask.ask("What is 2 + 3?", "7", sleep=lambda _: pytest.fail("no retry needed"))
    assert r["verdict"] == "book_wrong"


def test_the_single_ai_does_not_save_a_used_up_limit(web, monkeypatch):
    from evals import run
    web.update({"gemini": 429})
    monkeypatch.setattr(run.time, "sleep", quiet)
    with pytest.raises(ask.Outage):
        run.baseline({"context": "", "question": "q", "key": "1"})
