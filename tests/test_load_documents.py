"""Load policy documents with load_documents() and validate each one with Document.

Run as a script:  python tests/test_load_documents.py
Run with pytest:  pytest tests/test_load_documents.py
"""

import sys
from pathlib import Path
from typing import Any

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
