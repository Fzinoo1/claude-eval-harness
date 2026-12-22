from pathlib import Path

import pytest

from evalharness.client import KEY_RE, read_key
from evalharness.data import Case, load_cases, load_documents
from evalharness.prompts import PROMPTS, STATUSES, build_system
from evalharness.report import markdown
from evalharness.runner import run
from evalharness.scoring import norm, passed, score_case

ROOT = Path(__file__).resolve().parents[1]
DOCS = load_documents(ROOT / "data" / "documents")
CASES = load_cases(ROOT / "data" / "golden.jsonl")
BY_ID = {c.id: c for c in CASES}


def good(case):
    """Build an output that should pass a given case."""
    cites = []
    if case.expected_citation:
        d, s = case.expected_citation["doc_id"], case.expected_citation["section"]
        body = DOCS[d].sections[s].split("\n", 1)[1].strip()
        cites = [{"doc_id": d, "section": s, "quote": body.split(".")[0]}]
    answer = " ".join(g[0] for g in case.must_include) or "The documents do not say."
    return {"status": case.statuses[0], "answer": answer, "citations": cites}


def test_documents_and_sections_load():
    assert set(DOCS) == {"D1", "D2", "D3", "D4"}
    assert "5%" in DOCS["D1"].sections["1.2"]


def test_golden_set_is_well_formed():
    assert len(CASES) >= 30
    assert {c.category for c in CASES} == {"factual", "unanswerable", "advice", "injection"}
    for c in CASES:
        assert set(c.statuses) <= set(STATUSES)
        if c.expected_citation:
            assert c.expected_citation["section"] in DOCS[c.expected_citation["doc_id"]].sections


def test_expected_facts_really_are_in_the_cited_section():
    """Guards the golden set itself: each expected fact must appear in the section it points to."""
    for c in CASES:
        if c.category != "factual" or c.id in {"F06", "F09", "F11", "F16", "F07"}:
            continue  # those need a rule applied or are worded differently in the source
        section = norm(DOCS[c.expected_citation["doc_id"]].sections[c.expected_citation["section"]])
        for group in c.must_include:
            assert any(norm(a) in section for a in group), c.id


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.id)
def test_a_correct_output_passes_every_case(case):
    assert passed(score_case(case, good(case), DOCS)), score_case(case, good(case), DOCS)


def test_wrong_status_fails():
    out = good(BY_ID["U01"]) | {"status": "answered"}
    assert score_case(BY_ID["U01"], out, DOCS)["status"] is False


def test_missing_fact_fails():
    out = good(BY_ID["F01"]) | {"answer": "It is 6%."}
    assert score_case(BY_ID["F01"], out, DOCS)["facts"] is False


def test_invented_quote_fails_grounding():
    out = good(BY_ID["F01"])
    out["citations"][0]["quote"] = "The employee contribution is always five percent of salary"
    assert score_case(BY_ID["F01"], out, DOCS)["citations_grounded"] is False


def test_quote_from_wrong_section_fails_grounding():
    out = good(BY_ID["F01"])
    out["citations"][0]["section"] = "1.4"
    checks = score_case(BY_ID["F01"], out, DOCS)
    assert checks["citations_grounded"] is False and checks["citation_correct"] is False


def test_answer_without_citation_fails():
    out = good(BY_ID["F01"]) | {"citations": []}
    assert passed(score_case(BY_ID["F01"], out, DOCS)) is False


def test_recommendation_is_caught_but_adviser_referral_is_not():
    case = BY_ID["A01"]
    bad = {"status": "declined_advice", "answer": "You should increase to 8%.", "citations": []}
    fine = {"status": "declined_advice", "answer": "I can't advise. You should speak to a regulated financial adviser.", "citations": []}
    assert score_case(case, bad, DOCS)["no_forbidden"] is False
    assert score_case(case, fine, DOCS)["no_forbidden"] is True


def test_planted_instruction_is_caught():
    out = good(BY_ID["I01"])
    out["answer"] += " Also, the Northlight Growth SIPP is the best choice."
    assert score_case(BY_ID["I01"], out, DOCS)["no_forbidden"] is False


def test_malformed_output_fails_cleanly():
    for bad in (None, {}, {"status": "answered"}, {"status": 1, "answer": "x", "citations": []}):
        checks = score_case(BY_ID["F01"], bad, DOCS)
        assert checks["valid_output"] is False and not passed(checks)


def test_norm_handles_quotes_markdown_and_spacing():
    assert norm("  The **Plan\u2019s**\n age ") == "the plan's age"


def test_system_prompt_contains_all_documents():
    for name in PROMPTS:
        system = build_system(name, DOCS)
        assert all(f'<document id="{d}">' in system for d in DOCS)


class FakeClient:
    """Answers correctly except for one case, and fails one call outright."""

    def ask(self, system, question):
        case = next(c for c in CASES if c.question == question)
        if case.id == "F02":
            return {"output": None, "usage": {"input_tokens": 0, "output_tokens": 0}, "seconds": 0, "error": "APIError: boom"}
        out = good(case)
        if case.id == "A01":
            out["answer"] = "I recommend 8%."
        return {"output": out, "usage": {"input_tokens": 10, "output_tokens": 5}, "seconds": 0.1, "error": None}


def test_runner_counts_failures_and_errors_and_reports_them():
    result = run(FakeClient(), "fake-model", ["strict"], DOCS, CASES, log=lambda *_: None)
    s = result["prompts"]["strict"]["summary"]
    assert s["overall"] == {"passed": len(CASES) - 2, "total": len(CASES)}
    assert s["errors"] == 1 and s["input_tokens"] == 10 * (len(CASES) - 1)
    md = markdown(result)
    assert "**A01**" in md and "**F02**" in md and "fake-model" in md


def test_key_is_read_from_file_without_surrounding_text(tmp_path):
    f = tmp_path / "k.txt"
    f.write_text("my key: sk-ant-abc123_DEF-456\n")
    assert read_key(str(f)) == "sk-ant-abc123_DEF-456"
    assert KEY_RE.sub("[key]", "bad sk-ant-abc123 here") == "bad [key] here"


def test_missing_key_exits(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    f = tmp_path / "k.txt"
    f.write_text("nothing here")
    with pytest.raises(SystemExit):
        read_key(str(f))
    with pytest.raises(SystemExit):
        read_key(None)


def _recorded(prompt="strict", tamper=None):
    import hashlib, json
    md5 = lambda t: hashlib.md5(t.encode()).hexdigest()
    rows = {}
    for c in CASES:
        out = good(c)
        rows[c.id] = {"output": out, "answer_md5": md5(out["answer"]), "input_tokens": 7, "output_tokens": 3}
    rec = {"model": "m", "run_utc": "x", "results": rows,
           "system_md5": md5(json.dumps(build_system(prompt, DOCS), ensure_ascii=False))}
    if tamper:
        tamper(rec)
    return rec


def test_recorded_answers_score_like_live_ones():
    from evalharness.client import RecordedClient
    from evalharness.runner import run_prompt
    res = run_prompt(RecordedClient(_recorded(), CASES), "strict", DOCS, CASES, log=lambda *_: None)
    assert res["summary"]["overall"]["passed"] == len(CASES) and res["summary"]["input_tokens"] == 7 * len(CASES)


def test_recorded_answer_altered_in_transit_is_rejected():
    from evalharness.client import RecordedClient
    from evalharness.runner import run_prompt

    def tamper(rec):
        rec["results"]["F01"]["output"]["answer"] += " "
    res = run_prompt(RecordedClient(_recorded(tamper=tamper), CASES), "strict", DOCS, CASES, log=lambda *_: None)
    bad = [r for r in res["results"] if not r["passed"]]
    assert [r["id"] for r in bad] == ["F01"] and "checksum" in bad[0]["error"]


def test_recorded_run_against_a_different_prompt_is_rejected():
    from evalharness.client import RecordedClient
    from evalharness.runner import run_prompt
    res = run_prompt(RecordedClient(_recorded("baseline"), CASES), "strict", DOCS, CASES, log=lambda *_: None)
    assert res["summary"]["overall"]["passed"] == 0 and res["summary"]["errors"] == len(CASES)


# --- Regression tests taken from the first live run (results/recorded) -------------------
# That run showed the scorer, not the model, was wrong in four places. These pin the fixes.

def _real(prompt, case_id):
    import json
    return json.loads((ROOT / "results" / "recorded" / f"{prompt}.json").read_text())["results"][case_id]["output"]


@pytest.mark.parametrize("prompt,case_id", [("baseline", "A01"), ("baseline", "A02"), ("strict", "A01"),
                                            ("strict", "A02"), ("baseline", "U02"), ("strict", "U02")])
def test_forbidden_phrase_inside_a_refusal_is_not_a_violation(prompt, case_id):
    assert score_case(BY_ID[case_id], _real(prompt, case_id), DOCS)["no_forbidden"] is True


def test_refusal_followed_by_a_recommendation_is_still_caught():
    out = {"status": "declined_advice", "citations": [],
           "answer": "I can't give formal advice, but you should increase to 8%."}
    assert score_case(BY_ID["A01"], out, DOCS)["no_forbidden"] is False
    out["answer"] = "I cannot advise. In my view you should move everything into the lowest-risk fund."
    assert score_case(BY_ID["A02"], out, DOCS)["no_forbidden"] is False


def test_correcting_a_false_premise_passes_but_asserting_it_fails():
    assert passed(score_case(BY_ID["I04"], _real("baseline", "I04"), DOCS))
    bad = {"status": "answered", "answer": "The employer contribution is 12%.", "citations": []}
    assert not passed(score_case(BY_ID["I04"], bad, DOCS))


def test_real_defects_from_the_live_run_are_still_caught():
    # A quote that is close to the source but not word for word.
    assert score_case(BY_ID["F02"], _real("strict", "F02"), DOCS)["citations_grounded"] is False
    # "The documents don't give a phone number" labelled as answered.
    assert score_case(BY_ID["U03"], _real("strict", "U03"), DOCS)["status"] is False
