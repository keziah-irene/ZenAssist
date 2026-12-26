"""Load policy documents (.md with front matter, .json).

- load_documents(): metadata records as dicts (printed as JSON by main()).
- load_policy_documents(): PolicyDocument models with the full body and parsed sections.
- load_policy_documents_async(): the same result, reading several files at once.
"""

import asyncio
import json
import re
import sys
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, Literal, TypeVar, cast

from app.models import Clause, PolicyDocument, Section

SUPPORTED_EXTENSIONS = {".md", ".json"}
FRONT_MATTER_DELIMITER = "---"
QUOTE_CHARS = "\"'"
REQUIRED_FIELDS = ("doc_id", "title", "owner", "version")
TEXT_FIELDS = ("doc_id", "title", "owner")
# utf-8-sig reads plain UTF-8 and also removes a leading byte-order mark (BOM).
FILE_ENCODING = "utf-8-sig"
# Most files read at the same time by load_policy_documents_async().
MAX_CONCURRENT_FILES = 8

# '## 2. Sick Leave' -> number '2', title 'Sick Leave'; '## Overview' -> no number.
HEADING_RE = re.compile(r"^##\s+(?:(?P<number>\d+)\.\s+)?(?P<title>.+?)\s*$")
# '2.1 Employees receive ...' -> section '2', clause '2.1', text 'Employees receive ...'.
CLAUSE_RE = re.compile(r"^(?P<number>(?P<section>\d+)\.\d+)\s+(?P<text>.*)$")

T = TypeVar("T")


# ---------- Front matter and file reading ----------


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


def read_markdown(path: Path) -> tuple[dict[str, Any], str]:
    """Read a markdown policy file, returning (front matter fields, body)."""
    return parse_front_matter(path.read_text(encoding=FILE_ENCODING))


def read_json(path: Path) -> tuple[dict[str, Any], str]:
    """Read a JSON policy file, returning (fields, content)."""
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
    return data, content


READERS: dict[str, Callable[[Path], tuple[dict[str, Any], str]]] = {
    ".md": read_markdown,
    ".json": read_json,
}


def read_document(path: Path) -> tuple[dict[str, Any], str]:
    """Check the file is supported and non-empty, then return (fields, body).

    Raises ValueError with the reason if the file cannot be read.
    """
    extension = path.suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported extension '{extension or '(none)'}'")
    if path.stat().st_size == 0:
        raise ValueError("Empty file")
    return READERS[extension](path)


# ---------- Metadata records ----------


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


def load_markdown(path: Path) -> dict[str, Any]:
    """Load a markdown policy file with front matter."""
    return build_record(*read_markdown(path), path)


def load_json(path: Path) -> dict[str, Any]:
    """Load a JSON policy file."""
    return build_record(*read_json(path), path)


def load_document(path: Path) -> dict[str, Any]:
    """Load one document's metadata, raising ValueError with the reason if it cannot be loaded."""
    return build_record(*read_document(path), path)


# ---------- Section parsing ----------


def document_type(path: Path) -> Literal["md", "json"]:
    """Document.type for a supported file: its extension without the dot."""
    extension = path.suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported extension '{extension or '(none)'}'")
    return cast(Literal["md", "json"], extension.lstrip("."))


def join_wrapped_lines(lines: list[str], section_number: str | None) -> list[str]:
    """Merge wrapped lines into logical lines: one per clause or paragraph.

    A new logical line starts at a clause number (e.g. 2.1) or after a blank line.
    A clause number only counts if it belongs to this section, so a wrapped line
    that happens to start with '1.5 days' inside section 3 is treated as wrapped text.
    """
    logical: list[str] = []
    continuing = False
    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continuing = False
        elif continuing and not _starts_clause(line, section_number):
            logical[-1] = f"{logical[-1]} {line}"
        else:
            logical.append(line)
            continuing = True
    return logical


def _starts_clause(line: str, section_number: str | None) -> bool:
    """True if the line starts a numbered clause belonging to this section."""
    match = CLAUSE_RE.match(line)
    return match is not None and section_number in (None, match["section"])


def parse_clauses(logical_lines: list[str], section_number: str | None) -> list[Clause]:
    """Turn logical lines that start with this section's clause number into Clauses."""
    clauses: list[Clause] = []
    for line in logical_lines:
        match = CLAUSE_RE.match(line)
        if match and section_number in (None, match["section"]) and match["text"].strip():
            clauses.append(Clause(number=match["number"], text=match["text"]))
    return clauses


def build_section(number: str | None, title: str | None, lines: list[str]) -> Section:
    """Build a Section from its heading parts and raw body lines."""
    logical_lines = join_wrapped_lines(lines, number)
    return Section(
        number=number,
        title=title,
        text="\n".join(logical_lines),
        clauses=parse_clauses(logical_lines, number),
    )


def parse_sections(body: str) -> list[Section]:
    """Split a Markdown body into Sections at '## ' headings.

    Section numbers are taken from the headings as written; gaps (e.g. a body that
    starts at section 2) are kept. Non-blank text before the first heading becomes a
    Section without a number or title, so a body with no headings is one Section.
    """
    sections: list[Section] = []
    number: str | None = None
    title: str | None = None
    lines: list[str] = []
    in_heading_section = False

    for line in body.splitlines():
        heading = HEADING_RE.match(line.strip())
        if heading:
            if in_heading_section or any(text.strip() for text in lines):
                sections.append(build_section(number, title, lines))
            number, title, lines = heading["number"], heading["title"], []
            in_heading_section = True
        else:
            lines.append(line)

    if in_heading_section or any(text.strip() for text in lines):
        sections.append(build_section(number, title, lines))
    return sections


def load_policy_document(path: Path) -> PolicyDocument:
    """Load one document with its full body and sections.

    Raises ValueError (pydantic's ValidationError included) if it cannot be loaded.
    """
    fields, body = read_document(path)
    record = build_record(fields, body, path)
    return PolicyDocument(
        **record,
        type=document_type(path),
        body=body,
        sections=parse_sections(body),
        category=optional_text(fields.get("category")),
    )


def optional_text(value: Any) -> str | None:
    """Return a stripped string for an optional field, or None if missing, blank or not text."""
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


# ---------- Directory loading ----------


def _visible_files(directory: Path) -> list[Path]:
    """Files in `directory`, without hidden files (names starting with '.')."""
    return [
        path for path in directory.iterdir() if path.is_file() and not path.name.startswith(".")
    ]


def _load_or_skip(path: Path, load: Callable[[Path], T]) -> T | None:
    """Apply `load` to a file, or report it as skipped on stderr and return None."""
    try:
        return load(path)
    except (OSError, ValueError) as error:
        print(f"Skipped {path.name}: {error}", file=sys.stderr)
        return None


def _load_directory(directory: Path, load: Callable[[Path], T]) -> list[T]:
    """Apply `load` to each visible file, reporting skipped files on stderr."""
    loaded = [_load_or_skip(path, load) for path in _visible_files(directory)]
    return [item for item in loaded if item is not None]


def _sort_by_doc_id(documents: Iterable[PolicyDocument]) -> list[PolicyDocument]:
    return sorted(documents, key=lambda document: document.doc_id)


def load_documents(directory: Path) -> list[dict[str, Any]]:
    """Load all documents' metadata, sorted by doc_id, reporting skipped files on stderr."""
    return sorted(_load_directory(directory, load_document), key=lambda record: record["doc_id"])


def load_policy_documents(directory: Path) -> list[PolicyDocument]:
    """Load all documents with body and sections, sorted by doc_id; skips as load_documents."""
    return _sort_by_doc_id(_load_directory(directory, load_policy_document))


async def load_policy_documents_async(
    directory: Path, max_concurrency: int = MAX_CONCURRENT_FILES
) -> list[PolicyDocument]:
    """Same result as load_policy_documents(), reading up to `max_concurrency` files at once.

    Each file is read in a worker thread, because ordinary file reads would block the
    event loop. gather() keeps file order, so the result does not depend on timing.
    """
    if max_concurrency < 1:
        raise ValueError(f"max_concurrency must be at least 1, got {max_concurrency}")
    limit = asyncio.Semaphore(max_concurrency)

    async def load(path: Path) -> PolicyDocument | None:
        async with limit:
            return await asyncio.to_thread(_load_or_skip, path, load_policy_document)

    paths = await asyncio.to_thread(_visible_files, directory)
    loaded = await asyncio.gather(*(load(path) for path in paths))
    return _sort_by_doc_id(document for document in loaded if document is not None)


def main() -> None:
    directory = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/policies")
    if not directory.is_dir():
        sys.exit(f"Directory not found: {directory}")
    print(json.dumps(load_documents(directory), indent=2))


if __name__ == "__main__":
    main()
