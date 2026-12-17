"""Load policy documents (.md with front matter, .json) and output their metadata as JSON."""

import json
import sys
from pathlib import Path
from typing import Any

SUPPORTED_EXTENSIONS = {".md", ".json"}
FRONT_MATTER_DELIMITER = "---"


def parse_front_matter(text: str) -> tuple[dict[str, str], str]:
    """Split markdown text into front matter fields and body."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != FRONT_MATTER_DELIMITER:
        raise ValueError("Missing front matter")

    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == FRONT_MATTER_DELIMITER:
            fields = _parse_fields(lines[1:index])
            body = "\n".join(lines[index + 1 :])
            return fields, body

    raise ValueError("Unclosed front matter")


def _parse_fields(lines: list[str]) -> dict[str, str]:
    """Parse 'key: value' lines into a dictionary, stripping quotes."""
    fields: dict[str, str] = {}
    for line in lines:
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        fields[key.strip()] = value.strip().strip("\"'")
    return fields


def load_markdown(path: Path) -> dict[str, Any]:
    """Load a markdown policy file with front matter."""
    fields, body = parse_front_matter(path.read_text(encoding="utf-8"))
    return build_record(fields, body, path)


def load_json(path: Path) -> dict[str, Any]:
    """Load a JSON policy file."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid JSON ({error.msg} at line {error.lineno})") from error
    if not isinstance(data, dict):
        # Bad file content, not a wrong argument; load_documents() catches ValueError.
        raise ValueError("JSON document must be an object")  # noqa: TRY004
    return build_record(data, str(data.get("content", "")), path)


def build_record(fields: dict[str, Any], body: str, path: Path) -> dict[str, Any]:
    """Build the output record for a document."""
    return {
        "doc_id": fields.get("doc_id"),
        "title": fields.get("title"),
        "owner": fields.get("owner"),
        "version": str(fields["version"]) if "version" in fields else None,
        "source_file": path.name,
        "char_count": len(body),
    }


LOADERS = {".md": load_markdown, ".json": load_json}


def load_document(path: Path) -> dict[str, Any]:
    """Load one document, raising ValueError with the reason if it cannot be loaded."""
    extension = path.suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported extension '{extension or '(none)'}'")
    if path.stat().st_size == 0:
        raise ValueError("Empty file")
    return LOADERS[extension](path)


def load_documents(directory: Path) -> list[dict[str, Any]]:
    """Load all documents in a directory, sorted by doc_id, reporting skipped files on stderr.

    Hidden files (names starting with '.') are ignored.
    """
    records: list[dict[str, Any]] = []
    for path in directory.iterdir():
        if not path.is_file() or path.name.startswith("."):
            continue
        try:
            records.append(load_document(path))
        except (OSError, ValueError) as error:
            print(f"Skipped {path.name}: {error}", file=sys.stderr)
    return sorted(records, key=lambda record: record["doc_id"] or "")


def main() -> None:
    directory = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/policies")
    if not directory.is_dir():
        sys.exit(f"Directory not found: {directory}")
    print(json.dumps(load_documents(directory), indent=2))


if __name__ == "__main__":
    main()
