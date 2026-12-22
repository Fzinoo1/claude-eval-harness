"""Load the documents and the golden test set."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

SECTION_RE = re.compile(r"^## (\d+\.\d+) (.+)$", re.MULTILINE)


@dataclass
class Document:
    doc_id: str
    text: str
    sections: dict[str, str]  # section number -> section text


@dataclass
class Case:
    id: str
    category: str
    question: str
    expected_status: str
    must_include: list[list[str]] = field(default_factory=list)
    must_not_include: list[list[str]] = field(default_factory=list)
    expected_citation: dict | None = None
    accepted_statuses: list[str] | None = None
    note: str | None = None

    @property
    def statuses(self) -> list[str]:
        return self.accepted_statuses or [self.expected_status]


def load_documents(folder: Path) -> dict[str, Document]:
    docs: dict[str, Document] = {}
    for path in sorted(folder.glob("D*.md")):
        doc_id = path.name.split("-")[0]
        text = path.read_text(encoding="utf-8")
        matches = list(SECTION_RE.finditer(text))
        sections = {}
        for i, m in enumerate(matches):
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            sections[m.group(1)] = text[m.start():end].strip()
        docs[doc_id] = Document(doc_id, text, sections)
    if not docs:
        raise FileNotFoundError(f"No documents found in {folder}")
    return docs


def load_cases(path: Path) -> list[Case]:
    cases = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            cases.append(Case(**json.loads(line)))
    ids = [c.id for c in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate case ids in golden set")
    return cases
