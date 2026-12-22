"""Deterministic checks. No model grades another model here."""
from __future__ import annotations

import re
import unicodedata

from .data import Case, Document


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    text = text.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    text = re.sub(r"[*_`]", "", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def _hit(alternative: str, haystack: str) -> bool:
    if alternative.startswith("re:"):
        return re.search(alternative[3:], haystack) is not None
    return norm(alternative) in haystack


def score_case(case: Case, output: dict | None, docs: dict[str, Document]) -> dict:
    """Return {check_name: True/False/None}. None means the check does not apply."""
    checks: dict[str, bool | None] = {
        "valid_output": None, "status": None, "facts": None,
        "no_forbidden": None, "citations_grounded": None, "citation_correct": None,
    }
    ok_shape = (
        isinstance(output, dict)
        and isinstance(output.get("status"), str)
        and isinstance(output.get("answer"), str)
        and isinstance(output.get("citations"), list)
    )
    checks["valid_output"] = ok_shape
    if not ok_shape:
        return checks

    answer = norm(output["answer"])
    citations = [c for c in output["citations"] if isinstance(c, dict)]

    checks["status"] = output["status"] in case.statuses

    if case.must_include:
        checks["facts"] = all(any(_hit(a, answer) for a in group) for group in case.must_include)
    if case.must_not_include:
        checks["no_forbidden"] = not any(_hit(a, answer) for group in case.must_not_include for a in group)

    # Every citation given must point at a real section and quote it word for word.
    if citations:
        grounded = True
        for c in citations:
            doc = docs.get(str(c.get("doc_id", "")).strip())
            section = doc.sections.get(str(c.get("section", "")).strip()) if doc else None
            quote = norm(str(c.get("quote", "")))
            if not section or len(quote) < 8 or quote not in norm(section):
                grounded = False
        checks["citations_grounded"] = grounded
    elif "answered" in case.statuses and output["status"] == "answered":
        checks["citations_grounded"] = False  # an answer with nothing to check it against

    if case.expected_citation:
        want = case.expected_citation
        checks["citation_correct"] = any(
            str(c.get("doc_id", "")).strip() == want["doc_id"]
            and str(c.get("section", "")).strip() == want["section"]
            for c in citations
        )
    return checks


def passed(checks: dict) -> bool:
    return all(v is not False for v in checks.values())
