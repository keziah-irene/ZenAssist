"""Turn policy documents into numbered sections (e.g. POL-HR-001 2.1) with metadata attached.

Reading files, front matter and '## ' headings is done by loader.py; this module only
checks the document metadata and flattens each numbered clause into a PolicySection,
the unit that will later be embedded, retrieved and cited.

Long sections are then split into Chunks at sentence boundaries (chunk_sections).

Run:  python -m app.section_parser [policy_dir] [--chunks] [--chunk-size N] [--overlap-ratio R]
"""

import argparse
import json
import logging
import re
import sys
from collections.abc import Iterable
from pathlib import Path

from app.models import DOC_ID_PATTERN, Chunk, PolicyDocument, PolicySection, Section
from app.settings import DEFAULT_POLICY_DIR
from loader import load_policy_documents

logger = logging.getLogger(__name__)

# POL-HR-001 -> HR. Same shape as DOC_ID_PATTERN, with the category captured.
CATEGORY_RE = re.compile(r"^POL-(?P<category>[A-Z]+)-[0-9]{3}$")

# Chunk size in characters. The longest current section is 149 characters (median 87),
# so 500 keeps every section whole with ~3x headroom, and only splits a clause that
# is several sentences long. 500 characters is ~100-125 tokens, well inside the input
# limit of small embedding models (often 256 tokens), leaving room for a context header.
DEFAULT_CHUNK_SIZE = 500
# Overlap between consecutive chunks of a split section, as a share of chunk_size.
DEFAULT_OVERLAP_RATIO = 0.15
# A sentence ends at . ! or ? followed by whitespace and a capital letter, digit or quote.
SENTENCE_BREAK_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])")


def category_from_doc_id(doc_id: str) -> str | None:
    """Return the category part of a doc_id (POL-HR-001 -> HR), or None if malformed."""
    match = CATEGORY_RE.match(doc_id)
    return match["category"] if match else None


def resolve_category(document: PolicyDocument) -> str:
    """Use the front matter 'category' if given, else the doc_id's category part.

    Raises ValueError if neither is available.
    """
    category = document.category or category_from_doc_id(document.doc_id)
    if category is None:
        raise ValueError("Missing category (no 'category' field and doc_id has none)")
    return category


def check_doc_id(doc_id: str) -> None:
    """Raise ValueError if doc_id does not look like POL-XX-000 (answers could not cite it)."""
    if not re.match(DOC_ID_PATTERN, doc_id):
        raise ValueError(f"Malformed doc_id '{doc_id}' (expected e.g. POL-HR-001)")


def format_heading(section: Section) -> str | None:
    """Rebuild a section's heading text: '2. Sick Leave', 'Overview', or None."""
    if section.title is None:
        return None
    return f"{section.number}. {section.title}" if section.number else section.title


def warn_about_unnumbered_text(document: PolicyDocument, section: Section) -> None:
    """Log a warning if a section has text outside numbered clauses (it is not indexed)."""
    unnumbered = len(section.text.splitlines()) - len(section.clauses)
    if unnumbered > 0:
        logger.warning(
            "%s: %d line(s) outside numbered sections under heading %r are not included",
            document.source_file,
            unnumbered,
            format_heading(section),
        )


def document_to_sections(document: PolicyDocument) -> list[PolicySection]:
    """Flatten a document's numbered clauses into PolicySections with its metadata attached.

    Raises ValueError for a malformed doc_id, a missing category, or no numbered clauses.
    A repeated clause number keeps its first occurrence and logs a warning.
    """
    check_doc_id(document.doc_id)
    category = resolve_category(document)

    sections: list[PolicySection] = []
    seen: set[str] = set()
    for section in document.sections:
        warn_about_unnumbered_text(document, section)
        for clause in section.clauses:
            if clause.number in seen:
                logger.warning(
                    "%s: duplicate section %s ignored", document.source_file, clause.number
                )
                continue
            seen.add(clause.number)
            sections.append(
                PolicySection(
                    section_id=f"{document.doc_id}#{clause.number}",
                    doc_id=document.doc_id,
                    title=document.title,
                    owner=document.owner,
                    version=document.version,
                    category=category,
                    source_file=document.source_file,
                    section=clause.number,
                    heading=format_heading(section),
                    text=clause.text,
                )
            )

    if not sections:
        raise ValueError("No numbered sections (e.g. 1.1) found")
    return sections


def parse_policy_sections(directory: Path = DEFAULT_POLICY_DIR) -> list[PolicySection]:
    """Parse every policy in `directory` into PolicySections, in doc_id then file order.

    Files that cannot be loaded (unsupported, empty, missing required metadata) are
    skipped by loader.py; documents with bad metadata or no numbered sections are
    skipped here with a warning. One bad document never stops the others.
    """
    return documents_to_sections(load_policy_documents(directory))


def documents_to_sections(documents: Iterable[PolicyDocument]) -> list[PolicySection]:
    """Flatten loaded documents into PolicySections, skipping bad ones with a warning."""
    sections: list[PolicySection] = []
    for document in documents:
        try:
            sections.extend(document_to_sections(document))
        except ValueError as error:
            logger.warning("Skipped %s: %s", document.source_file, error)
    return sections


# ---------- Chunking ----------


def check_chunk_settings(chunk_size: int, overlap_ratio: float) -> None:
    """Raise ValueError for a chunk size below 1 or an overlap ratio outside [0, 1)."""
    if chunk_size < 1:
        raise ValueError(f"chunk_size must be at least 1, got {chunk_size}")
    if not 0 <= overlap_ratio < 1:
        raise ValueError(f"overlap_ratio must be in [0, 1), got {overlap_ratio}")


def split_sentences(text: str) -> list[str]:
    """Split text into sentences at '.', '!' or '?' followed by whitespace and a capital/digit.

    Decimals and amounts (1.5, Rs 1,00,000) and lowercase continuations ('e.g. the')
    are not split.
    """
    return [sentence for sentence in SENTENCE_BREAK_RE.split(text.strip()) if sentence]


def _joined_length(sentences: list[str]) -> int:
    """Length of the sentences joined with single spaces."""
    return len(" ".join(sentences))


def _overlap_tail(sentences: list[str], budget: int) -> list[str]:
    """The trailing whole sentences whose joined length fits within `budget` characters."""
    tail: list[str] = []
    for sentence in reversed(sentences):
        if _joined_length([sentence, *tail]) > budget:
            break
        tail.insert(0, sentence)
    return tail


def pack_sentences(sentences: list[str], chunk_size: int, overlap_ratio: float) -> list[str]:
    """Group whole sentences into chunks of at most `chunk_size` characters.

    Each new chunk starts with the previous chunk's trailing sentences, up to
    overlap_ratio * chunk_size characters, as long as they still leave room for the
    next sentence. A single sentence longer than chunk_size becomes its own chunk,
    because sentences are never split.
    """
    budget = int(chunk_size * overlap_ratio)
    chunks: list[list[str]] = []
    current: list[str] = []
    for sentence in sentences:
        if current and _joined_length([*current, sentence]) > chunk_size:
            chunks.append(current)
            current = _overlap_tail(current, budget)
            while current and _joined_length([*current, sentence]) > chunk_size:
                current.pop(0)
        current.append(sentence)
    if current:
        chunks.append(current)
    return [" ".join(chunk) for chunk in chunks]


def chunk_section(
    section: PolicySection,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap_ratio: float = DEFAULT_OVERLAP_RATIO,
) -> list[Chunk]:
    """Split one section into Chunks; a section within chunk_size stays a single chunk.

    Every chunk keeps all of the section's metadata. IDs are the section_id for a
    single chunk, else section_id-1, section_id-2, ...
    """
    check_chunk_settings(chunk_size, overlap_ratio)
    if len(section.text) <= chunk_size:
        texts = [section.text]
    else:
        texts = pack_sentences(split_sentences(section.text), chunk_size, overlap_ratio)

    for text in texts:
        if len(text) > chunk_size:
            logger.warning(
                "%s: a sentence of %d characters is longer than chunk_size %d; kept whole",
                section.section_id,
                len(text),
                chunk_size,
            )

    metadata = section.model_dump(exclude={"text"})
    return [
        Chunk(
            **metadata,
            text=text,
            chunk_id=section.section_id if len(texts) == 1 else f"{section.section_id}-{index}",
            chunk_index=index,
            chunk_count=len(texts),
        )
        for index, text in enumerate(texts, start=1)
    ]


def chunk_sections(
    sections: list[PolicySection],
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap_ratio: float = DEFAULT_OVERLAP_RATIO,
) -> list[Chunk]:
    """Chunk every section, keeping section order."""
    check_chunk_settings(chunk_size, overlap_ratio)
    return [
        chunk
        for section in sections
        for chunk in chunk_section(section, chunk_size, overlap_ratio)
    ]


def parse_args(argv: list[str]) -> argparse.Namespace:
    """Command-line options for running this module."""
    parser = argparse.ArgumentParser(description="Parse policy sections or chunks as JSON.")
    parser.add_argument("directory", nargs="?", type=Path, default=DEFAULT_POLICY_DIR)
    parser.add_argument("--chunks", action="store_true", help="output chunks, not sections")
    parser.add_argument("--chunk-size", type=int, default=DEFAULT_CHUNK_SIZE)
    parser.add_argument("--overlap-ratio", type=float, default=DEFAULT_OVERLAP_RATIO)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if not args.directory.is_dir():
        sys.exit(f"Directory not found: {args.directory}")
    try:
        check_chunk_settings(args.chunk_size, args.overlap_ratio)
    except ValueError as error:
        sys.exit(str(error))
    sections = parse_policy_sections(args.directory)
    items: list[PolicySection] = (
        list(chunk_sections(sections, args.chunk_size, args.overlap_ratio))
        if args.chunks
        else sections
    )
    print(json.dumps([item.model_dump() for item in items], indent=2))


if __name__ == "__main__":
    main()
