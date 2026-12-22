"""Command line entry point: run the golden set against one or more prompts."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from .data import load_cases, load_documents
from .prompts import PROMPTS, build_system
from .report import markdown, summarise
from .scoring import passed, score_case


def run_prompt(client, prompt_name: str, docs, cases, log=print) -> dict:
    system = build_system(prompt_name, docs)
    results = []
    for case in cases:
        reply = client.ask(system, case.question)
        checks = score_case(case, reply["output"], docs)
        ok = reply["error"] is None and passed(checks)
        results.append({
            "id": case.id, "category": case.category, "question": case.question,
            "expected_statuses": case.statuses, "output": reply["output"], "checks": checks,
            "passed": ok, "usage": reply["usage"], "seconds": reply.get("seconds", 0), "error": reply["error"],
        })
        log(f"  {prompt_name:9} {case.id} {'pass' if ok else 'FAIL'}")
    return {"results": results, "summary": summarise(results)}


def run(client, model: str, prompt_names, docs, cases, log=print) -> dict:
    out = {"model": model, "started_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"),
           "case_count": len(cases), "prompts": {}}
    for name in prompt_names:
        out["prompts"][name] = run_prompt(client, name, docs, cases, log)
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model", default="claude-haiku-5-5")
    p.add_argument("--prompts", default="baseline,strict", help="Comma-separated: " + ", ".join(PROMPTS))
    p.add_argument("--data", default="data", help="Folder holding documents/ and golden.jsonl")
    p.add_argument("--out", default="results", help="Folder for the run files")
    p.add_argument("--key-file", default=None, help="File containing the API key (else ANTHROPIC_API_KEY)")
    p.add_argument("--limit", type=int, default=None, help="Run only the first N cases")
    p.add_argument("--list-models", action="store_true")
    args = p.parse_args(argv)

    from .client import ClaudeClient, read_key

    client = ClaudeClient(read_key(args.key_file), args.model)
    if args.list_models:
        print("\n".join(client.list_models()))
        return 0

    data = Path(args.data)
    docs = load_documents(data / "documents")
    cases = load_cases(data / "golden.jsonl")[: args.limit]
    names = [n.strip() for n in args.prompts.split(",") if n.strip()]
    for n in names:
        if n not in PROMPTS:
            raise SystemExit(f"Unknown prompt: {n}")

    result = run(client, args.model, names, docs, cases)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M")
    (out / f"run-{stamp}.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    (out / "SUMMARY.md").write_text(markdown(result), encoding="utf-8")
    for n in names:
        s = result["prompts"][n]["summary"]["overall"]
        print(f"{n}: {s['passed']}/{s['total']} cases passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
