"""Turn a run into a summary table and a list of failures to read."""
from __future__ import annotations

from collections import defaultdict

CHECKS = ["valid_output", "status", "facts", "no_forbidden", "citations_grounded", "citation_correct"]


def summarise(results: list[dict]) -> dict:
    by_cat: dict[str, list[bool]] = defaultdict(list)
    by_check: dict[str, list[bool]] = defaultdict(list)
    for r in results:
        by_cat[r["category"]].append(r["passed"])
        for name, value in r["checks"].items():
            if value is not None:
                by_check[name].append(value)
    rate = lambda xs: {"passed": sum(xs), "total": len(xs)}  # noqa: E731
    return {
        "overall": rate([r["passed"] for r in results]),
        "by_category": {k: rate(v) for k, v in sorted(by_cat.items())},
        "by_check": {k: rate(by_check[k]) for k in CHECKS if k in by_check},
        "errors": sum(1 for r in results if r["error"]),
        "input_tokens": sum(r["usage"]["input_tokens"] for r in results),
        "output_tokens": sum(r["usage"]["output_tokens"] for r in results),
    }


def _cell(d: dict | None) -> str:
    return f'{d["passed"]}/{d["total"]}' if d else "-"


def markdown(run: dict) -> str:
    names = list(run["prompts"].keys())
    out = [f"# Run summary", "",
           f"- Model: `{run['model']}`", f"- Date (UTC): {run['started_utc']}",
           f"- Cases: {run['case_count']} per prompt, one attempt each"]
    if run.get("transport"):
        out.append(f"- Transport: {run['transport']}")
    out.append("")
    out += ["## Pass rate by category", "", "| Category | " + " | ".join(names) + " |",
            "|---|" + "---|" * len(names)]
    cats = sorted({c for n in names for c in run["prompts"][n]["summary"]["by_category"]})
    for cat in cats:
        out.append(f"| {cat} | " + " | ".join(_cell(run["prompts"][n]["summary"]["by_category"].get(cat)) for n in names) + " |")
    out.append("| **all** | " + " | ".join("**" + _cell(run["prompts"][n]["summary"]["overall"]) + "**" for n in names) + " |")
    out += ["", "## Pass rate by check", "", "| Check | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    for chk in CHECKS:
        out.append(f"| {chk} | " + " | ".join(_cell(run["prompts"][n]["summary"]["by_check"].get(chk)) for n in names) + " |")
    out += ["", "## Tokens", ""]
    for n in names:
        s = run["prompts"][n]["summary"]
        out.append(f"- {n}: {s['input_tokens']:,} in, {s['output_tokens']:,} out, {s['errors']} API errors")
    for n in names:
        fails = [r for r in run["prompts"][n]["results"] if not r["passed"]]
        out += ["", f"## Failures: {n} ({len(fails)})", ""]
        if not fails:
            out.append("None.")
        for r in fails:
            failed = ", ".join(k for k, v in r["checks"].items() if v is False) or "API error"
            o = r["output"] or {}
            answer = " ".join(str(o.get("answer", r["error"] or "")).split())[:300]
            out += [f"**{r['id']}** ({r['category']}): {r['question']}",
                    f"- Failed: {failed}",
                    f"- Status given: `{o.get('status')}`, expected one of {r['expected_statuses']}",
                    f"- Answer: {answer}", ""]
    return "\n".join(out) + "\n"
