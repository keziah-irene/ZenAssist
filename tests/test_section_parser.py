"""Tests for app/section_parser.py: numbered sections with document metadata attached."""

import logging
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))  # so loader.py and app/ import from any working directory

from app.section_parser import (
    category_from_doc_id,
    document_to_sections,
    parse_policy_sections,
)
from loader import load_policy_document

POLICY_DIR = PROJECT_ROOT / "data" / "policies"


def write_policy(
    path: Path,
    body: str = "## 1. Rule\n1.1 Synthetic rule.",
    doc_id: str = "POL-TEST-001",
    extra: str = "",
) -> Path:
    """Write a synthetic policy markdown file with front matter."""
    path.write_text(
        f'---\ndoc_id: {doc_id}\ntitle: Test Policy\nowner: Test Team\nversion: "1.0"\n'
        f"{extra}---\n{body}",
        encoding="utf-8",
    )
    return path


# ---------- Real policy documents ----------


def test_all_policies_parse_into_sections() -> None:
    sections = parse_policy_sections(POLICY_DIR)

    assert len({s.doc_id for s in sections}) == 12
    assert len({s.section_id for s in sections}) == len(sections)  # IDs are unique
    assert {s.category for s in sections} == {"FIN", "HR", "IT", "SEC"}


def test_real_section_has_metadata_and_complete_text() -> None:
    sections = {s.section_id: s for s in parse_policy_sections(POLICY_DIR)}

    section = sections["POL-FIN-001#3.1"]
    assert section.model_dump() == {
        "section_id": "POL-FIN-001#3.1",
        "doc_id": "POL-FIN-001",
        "title": "Travel and Expense Policy",
        "owner": "Finance Operations",
        "version": "2.1",
        "category": "FIN",
        "source_file": "POL-FIN-001.md",
        "section": "3.1",
        "heading": "3. Accommodation and Claims",
        "text": "Expense claims must be submitted within 15 days of returning from travel. "
        "Receipts are required for any expense above Rs 500.",
    }


# ---------- Category ----------


@pytest.mark.parametrize(
    ("doc_id", "expected"),
    [("POL-HR-001", "HR"), ("POL-SEC-001", "SEC"), ("HR-001", None), ("POL-hr-001", None)],
)
def test_category_from_doc_id(doc_id: str, expected: str | None) -> None:
    assert category_from_doc_id(doc_id) == expected


def test_front_matter_category_overrides_doc_id(tmp_path: Path) -> None:
    path = write_policy(tmp_path / "a.md", doc_id="POL-HR-001", extra="category: People\n")

    assert document_to_sections(load_policy_document(path))[0].category == "People"


@pytest.mark.parametrize("raw_category", ["", "   ", '""'])
def test_blank_front_matter_category_falls_back_to_doc_id(
    tmp_path: Path, raw_category: str
) -> None:
    path = write_policy(tmp_path / "a.md", doc_id="POL-HR-001", extra=f"category: {raw_category}\n")

    assert document_to_sections(load_policy_document(path))[0].category == "HR"


def test_non_text_json_category_falls_back_to_doc_id(tmp_path: Path) -> None:
    path = tmp_path / "a.json"
    path.write_text(
        '{"doc_id": "POL-IT-009", "title": "T", "owner": "O", "version": 1, "category": 5, '
        '"content": "## 1. Rule\\n1.1 Text."}',
        encoding="utf-8",
    )

    assert document_to_sections(load_policy_document(path))[0].category == "IT"


# ---------- Missing or malformed metadata ----------


def test_malformed_doc_id_is_skipped_with_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    write_policy(tmp_path / "good.md", doc_id="POL-OK-001")
    write_policy(tmp_path / "bad.md", doc_id="HR-1", extra="category: HR\n")

    with caplog.at_level(logging.WARNING):
        sections = parse_policy_sections(tmp_path)

    assert [s.doc_id for s in sections] == ["POL-OK-001"]
    assert "Skipped bad.md: Malformed doc_id 'HR-1'" in caplog.text


def test_missing_required_metadata_is_skipped_by_loader(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_policy(tmp_path / "good.md", doc_id="POL-OK-001")
    (tmp_path / "bad.md").write_text("---\ndoc_id: POL-BAD-001\n---\n## 1. R\n1.1 T.", "utf-8")
    (tmp_path / "policy.xlsx").write_text("placeholder", encoding="utf-8")

    sections = parse_policy_sections(tmp_path)

    assert [s.doc_id for s in sections] == ["POL-OK-001"]
    err = capsys.readouterr().err
    assert "Skipped bad.md: Missing title, owner, version" in err
    assert "Skipped policy.xlsx: Unsupported extension '.xlsx'" in err


def test_document_without_numbered_sections_is_skipped(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    write_policy(tmp_path / "a.md", body="## 1. Rule\nPlain text, no clause numbers.")

    with caplog.at_level(logging.WARNING):
        assert parse_policy_sections(tmp_path) == []

    assert "Skipped a.md: No numbered sections" in caplog.text
    assert "1 line(s) outside numbered sections" in caplog.text


# ---------- Section structure ----------


def test_duplicate_section_number_keeps_first(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = write_policy(tmp_path / "a.md", body="## 1. Rule\n1.1 First.\n1.1 Second.")

    with caplog.at_level(logging.WARNING):
        sections = document_to_sections(load_policy_document(path))

    assert [(s.section, s.text) for s in sections] == [("1.1", "First.")]
    assert "duplicate section 1.1 ignored" in caplog.text


def test_non_sequential_sections_and_heading_without_number(tmp_path: Path) -> None:
    path = write_policy(
        tmp_path / "a.md", body="## 4. Later\n4.2 B.\n4.1 A.\n## Notes\n7.1 Unheaded number."
    )

    sections = document_to_sections(load_policy_document(path))

    assert [(s.section, s.heading) for s in sections] == [
        ("4.2", "4. Later"),
        ("4.1", "4. Later"),
        ("7.1", "Notes"),
    ]


def test_body_without_headings_has_no_heading(tmp_path: Path) -> None:
    path = write_policy(tmp_path / "a.md", body="1.1 Only clause\nwrapped.")

    sections = document_to_sections(load_policy_document(path))

    assert [(s.section, s.heading, s.text) for s in sections] == [
        ("1.1", None, "Only clause wrapped.")
    ]
