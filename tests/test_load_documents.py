"""Load policy documents with load_documents() and validate each one with Document.

Run as a script:  python tests/test_load_documents.py
Run with pytest:  pytest tests/test_load_documents.py
"""

import sys
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))  # so loader.py and app/ import from any working directory

from app.models import Document  # noqa: E402
from loader import load_documents  # noqa: E402

POLICY_DIR = PROJECT_ROOT / "data" / "policies"


def add_type(record: dict[str, Any]) -> dict[str, Any]:
    """Add Document.type ('md' or 'json'), taken from the source_file extension.

    load_documents() does not output a type field, but Document requires one.
    """
    return {**record, "type": Path(record["source_file"]).suffix.lstrip(".").lower()}


def validate_documents(
    records: list[dict[str, Any]],
) -> tuple[list[Document], list[tuple[str, ValidationError]]]:
    """Validate each record, returning valid Documents and (source_file, error) pairs."""
    documents: list[Document] = []
    errors: list[tuple[str, ValidationError]] = []
    for record in records:
        try:
            documents.append(Document.model_validate(add_type(record)))
        except ValidationError as error:
            errors.append((record.get("source_file", "<unknown>"), error))
    return documents, errors


def format_error(source_file: str, error: ValidationError) -> str:
    """Describe each failing field of a ValidationError on its own line."""
    lines = [f"{source_file}: {error.error_count()} validation error(s)"]
    for detail in error.errors():
        field = ".".join(str(part) for part in detail["loc"]) or "<document>"
        lines.append(f"  - {field}: {detail['msg']} (got {detail.get('input')!r})")
    return "\n".join(lines)


def test_all_policy_documents_are_valid() -> None:
    """Every policy in data/policies loads and passes Document validation."""
    documents, errors = validate_documents(load_documents(POLICY_DIR))
    assert not errors, "\n".join(format_error(name, error) for name, error in errors)
    assert documents, "No policy documents were loaded"


# ---------- Loader tests using temporary files ----------


def write_markdown(path: Path, doc_id: str, body: str = "## 1. Rule\n1.1 Synthetic rule.") -> None:
    """Write a minimal synthetic policy markdown file with front matter."""
    path.write_text(
        f'---\ndoc_id: {doc_id}\ntitle: Test Policy\nowner: Test Team\nversion: "1.0"\n---\n{body}',
        encoding="utf-8",
    )


def test_load_markdown_document_fields(tmp_path: Path) -> None:
    body = "## 1. Leave\n1.1 Employees receive 18 days."
    (tmp_path / "POL-TEST-001.md").write_text(
        f'---\ndoc_id: POL-TEST-001\ntitle: Test Leave Policy\nowner: Test HR\nversion: "3.2"\n---\n{body}',
        encoding="utf-8",
    )

    records = load_documents(tmp_path)

    assert records == [
        {
            "doc_id": "POL-TEST-001",
            "title": "Test Leave Policy",
            "owner": "Test HR",
            "version": "3.2",
            "source_file": "POL-TEST-001.md",
            "char_count": len(body),
        }
    ]


def test_load_json_document_fields(tmp_path: Path) -> None:
    content = "Synthetic JSON policy content."
    (tmp_path / "POL-TEST-002.json").write_text(
        '{"doc_id": "POL-TEST-002", "title": "Test JSON Policy", "owner": "Test IT", '
        f'"version": 1.0, "content": "{content}"}}',
        encoding="utf-8",
    )

    records = load_documents(tmp_path)

    assert len(records) == 1
    assert records[0]["doc_id"] == "POL-TEST-002"
    assert records[0]["version"] == "1.0"  # numeric JSON version is returned as text
    assert records[0]["source_file"] == "POL-TEST-002.json"
    assert records[0]["char_count"] == len(content)


@pytest.mark.parametrize(
    ("file_name", "file_content", "expected_reason"),
    [
        ("empty.md", "", "Empty file"),
        ("notes.txt", "Synthetic notes.", "Unsupported extension '.txt'"),
        ("broken.json", '{"doc_id": "POL-BAD",', "Invalid JSON"),
        ("no_front_matter.md", "Just a body, no header.", "Missing front matter"),
    ],
)
def test_invalid_file_is_skipped_with_reason(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    file_name: str,
    file_content: str,
    expected_reason: str,
) -> None:
    write_markdown(tmp_path / "valid.md", "POL-OK-001")
    (tmp_path / file_name).write_text(file_content, encoding="utf-8")

    records = load_documents(tmp_path)

    assert [record["source_file"] for record in records] == ["valid.md"]
    assert f"Skipped {file_name}: {expected_reason}" in capsys.readouterr().err


def test_documents_sorted_by_doc_id_not_filename(tmp_path: Path) -> None:
    write_markdown(tmp_path / "a.md", "POL-B-002")
    write_markdown(tmp_path / "z.md", "POL-A-001")

    records = load_documents(tmp_path)

    assert [(r["doc_id"], r["source_file"]) for r in records] == [
        ("POL-A-001", "z.md"),
        ("POL-B-002", "a.md"),
    ]


def test_hidden_files_are_ignored_silently(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_markdown(tmp_path / "visible.md", "POL-VIS-001")
    write_markdown(tmp_path / ".hidden.md", "POL-HID-001")

    records = load_documents(tmp_path)

    assert [record["doc_id"] for record in records] == ["POL-VIS-001"]
    assert capsys.readouterr().err == ""


def main() -> None:
    documents, errors = validate_documents(load_documents(POLICY_DIR))

    print(f"Valid documents ({len(documents)}):")
    for document in documents:
        print(f"  {document.model_dump()}")

    if errors:
        print(f"\nValidation errors ({len(errors)}):")
        for source_file, error in errors:
            print(format_error(source_file, error))
        sys.exit(1)


if __name__ == "__main__":
    main()
