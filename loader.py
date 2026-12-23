"""Load policy documents (.md with front matter, .json) and output their metadata as JSON."""

import json
import sys
from pathlib import Path
from typing import Any

SUPPORTED_EXTENSIONS = {".md", ".json"}
FRONT_MATTER_DELIMITER = "---"
QUOTE_CHARS = "\"'"
REQUIRED_FIELDS = ("doc_id", "title", "owner", "version")
TEXT_FIELDS = ("doc_id", "title", "owner")
# utf-8-sig reads plain UTF-8 and also removes a leading byte-order mark (BOM).
FILE_ENCODING = "utf-8-sig"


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
        fields[key.strip()] = _strip_matching_quotes(value.strip())
    return fields


def _strip_matching_quotes(value: str) -> str:
    """Remove one pair of surrounding quotes ("x" or 'x'); keep any other quote characters."""
    if len(value) >= 2 and value[0] == value[-1] and value[0] in QUOTE_CHARS:
        return value[1:-1]
    return value


def load_markdown(path: Path) -> dict[str, Any]:
    """Load a markdown policy file with front matter."""
    fields, body = parse_front_matter(path.read_text(encoding=FILE_ENCODING))
    return build_record(fields, body, path)


def load_json(path: Path) -> dict[str, Any]:
    """Load a JSON policy file."""
    try:
        data = json.loads(path.read_text(encoding=FILE_ENCODING))
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid JSON ({error.msg} at line {error.lineno})") from error
    if not isinstance(data, dict):
        # Bad file content, not a wrong argument; load_documents() catches ValueError.
        raise ValueError("JSON document must be an object")  # noqa: TRY004
    content = data.get("content")
    if not isinstance(content, str):
        raise ValueError("Missing or invalid content")  # noqa: TRY004  # bad file content; see above
    return build_record(data, content, path)


def _is_blank(value: Any) -> bool:
    """True for a missing value or an empty / whitespace-only string."""
    return value is None or (isinstance(value, str) and not value.strip())


def check_required_fields(fields: dict[str, Any]) -> None:
    """Raise ValueError naming any required field that is missing, blank or the wrong type."""
    missing = [name for name in REQUIRED_FIELDS if _is_blank(fields.get(name))]
    if missing:
        raise ValueError(f"Missing {', '.join(missing)}")
    not_text = [name for name in TEXT_FIELDS if not isinstance(fields[name], str)]
    if not_text:
        raise ValueError(f"{', '.join(not_text)} must be a string")
    version = fields["version"]
    if isinstance(version, bool) or not isinstance(version, (str, int, float)):
        # Bad file content, not a wrong argument; load_documents() catches ValueError.
        raise ValueError("version must be text or a number")  # noqa: TRY004


def build_record(fields: dict[str, Any], body: str, path: Path) -> dict[str, Any]:
    """Build the output record for a document, raising ValueError if a required field is bad."""
    check_required_fields(fields)
    return {
        "doc_id": fields["doc_id"],
        "title": fields["title"],
        "owner": fields["owner"],
        "version": str(fields["version"]),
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
    return sorted(records, key=lambda record: record["doc_id"])


def main() -> None:
    directory = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/policies")
    if not directory.is_dir():
        sys.exit(f"Directory not found: {directory}")
    print(json.dumps(load_documents(directory), indent=2))


if __name__ == "__main__":
    main()
