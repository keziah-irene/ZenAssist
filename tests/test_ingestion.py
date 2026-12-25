"""Tests for full-document loading and section parsing in loader.py (Day 10 ingestion)."""

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))  # so loader.py and app/ import from any working directory

from app.models import PolicyDocument
from loader import (
    load_documents,
    load_policy_document,
    load_policy_documents,
    parse_sections,
)

POLICY_DIR = PROJECT_ROOT / "data" / "policies"


def write_markdown(path: Path, body: str, doc_id: str = "POL-TEST-001") -> Path:
    """Write a synthetic policy markdown file with front matter."""
    path.write_text(
        f'---\ndoc_id: {doc_id}\ntitle: Test Policy\nowner: Test Team\nversion: "1.0"\n---\n{body}',
        encoding="utf-8",
    )
    return path


# ---------- Real policy documents ----------


def test_all_policies_load_as_policy_documents(capsys: pytest.CaptureFixture[str]) -> None:
    documents = load_policy_documents(POLICY_DIR)

    assert [doc.doc_id for doc in documents] == [r["doc_id"] for r in load_documents(POLICY_DIR)]
    assert all(doc.type == "md" and doc.sections for doc in documents)
    assert all(doc.char_count == len(doc.body) for doc in documents)
    assert "Skipped policy.xlsx: Unsupported extension '.xlsx'" in capsys.readouterr().err


def test_real_policy_keeps_body_and_wrapped_clause() -> None:
    document = load_policy_document(POLICY_DIR / "POL-FIN-001.md")

    assert document.body.startswith("## 2. Booking")
    assert [s.number for s in document.sections] == ["2", "3", "4", "5"]  # starts at 2
    claims = document.sections[1]
    assert claims.title == "Accommodation and Claims"
    assert [c.number for c in claims.clauses] == ["3.1", "3.2"]
    assert claims.clauses[0].text == (
        "Expense claims must be submitted within 15 days of returning from travel. "
        "Receipts are required for any expense above Rs 500."
    )


def test_single_section_policy() -> None:
    document = load_policy_document(POLICY_DIR / "POL-IT-002.md")

    assert len(document.sections) == 1
    assert document.sections[0].title == "Passwords and Authentication"
    assert [c.number for c in document.sections[0].clauses] == ["1.1", "1.2", "1.3", "1.4"]


# ---------- parse_sections ----------


def test_non_sequential_section_numbers_are_kept() -> None:
    sections = parse_sections("## 5. Late\n5.1 Text.\n## 2. Early\n2.1 Text.")

    assert [(s.number, s.title) for s in sections] == [("5", "Late"), ("2", "Early")]


def test_wrapped_lines_join_and_trailing_spaces_are_dropped() -> None:
    sections = parse_sections("## 1. Rule\n1.1 First part \nsecond part\n  third part.\n1.2 Next.")

    assert [(c.number, c.text) for c in sections[0].clauses] == [
        ("1.1", "First part second part third part."),
        ("1.2", "Next."),
    ]
    assert sections[0].text == "1.1 First part second part third part.\n1.2 Next."


def test_wrapped_line_starting_with_other_sections_number_is_not_a_clause() -> None:
    sections = parse_sections("## 3. Leave\n3.1 Leave accrues at\n1.5 days per month.")

    assert [(c.number, c.text) for c in sections[0].clauses] == [
        ("3.1", "Leave accrues at 1.5 days per month.")
    ]


def test_body_without_headings_is_one_unnumbered_section() -> None:
    sections = parse_sections("Plain policy text\nwrapped here.")

    assert len(sections) == 1
    assert sections[0].number is None and sections[0].title is None
    assert sections[0].text == "Plain policy text wrapped here."


def test_text_before_first_heading_becomes_its_own_section() -> None:
    sections = parse_sections("Intro text.\n\n## 1. Rule\n1.1 Text.")

    assert [(s.number, s.text) for s in sections] == [(None, "Intro text."), ("1", "1.1 Text.")]


def test_heading_without_number_and_empty_section() -> None:
    sections = parse_sections("## Overview\n## 2025 Update\n")

    assert [(s.number, s.title, s.text) for s in sections] == [
        (None, "Overview", ""),
        (None, "2025 Update", ""),
    ]


def test_empty_body_has_no_sections() -> None:
    assert parse_sections("") == []
    assert parse_sections("\n  \n") == []


# ---------- load_policy_document / load_policy_documents ----------


def test_json_document_gets_type_json(tmp_path: Path) -> None:
    path = tmp_path / "POL-TEST-002.json"
    path.write_text(
        '{"doc_id": "POL-TEST-002", "title": "T", "owner": "O", "version": 2, '
        '"content": "## 1. Rule\\n1.1 Synthetic rule."}',
        encoding="utf-8",
    )

    document = load_policy_document(path)

    assert isinstance(document, PolicyDocument)
    assert (document.type, document.version) == ("json", "2")
    assert document.sections[0].clauses[0].number == "1.1"


def test_bad_and_unsupported_files_are_skipped(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_markdown(tmp_path / "b.md", "## 1. Rule\n1.1 Text.", doc_id="POL-B-002")
    write_markdown(tmp_path / "a.md", "## 1. Rule\n1.1 Text.", doc_id="POL-A-001")
    (tmp_path / "policy.xlsx").write_text("placeholder", encoding="utf-8")
    (tmp_path / "bad.md").write_text("---\ntitle: T\n---\nbody", encoding="utf-8")

    documents = load_policy_documents(tmp_path)

    assert [doc.doc_id for doc in documents] == ["POL-A-001", "POL-B-002"]
    err = capsys.readouterr().err
    assert "Skipped policy.xlsx: Unsupported extension '.xlsx'" in err
    assert "Skipped bad.md: Missing doc_id, owner, version" in err


def test_metadata_records_are_unchanged(tmp_path: Path) -> None:
    """load_documents() still returns the old metadata dicts (no body, sections or type)."""
    write_markdown(tmp_path / "a.md", "## 1. Rule\n1.1 Text.")

    assert set(load_documents(tmp_path)[0]) == {
        "doc_id", "title", "owner", "version", "source_file", "char_count"
    }
