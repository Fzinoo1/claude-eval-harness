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
