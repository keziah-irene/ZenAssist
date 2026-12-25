"""Day 10 chunk statistics: measure the chunks actually stored by the ingestion pipeline.

Steps:
1. Run ingestion (app.ingestion.ingest_policies) twice on the real policies and store.
   The first run brings data/chroma up to date; the second checks that re-running adds
   no chunks and leaves the stored IDs unchanged.
2. Read every stored chunk back from ChromaDB and compute length statistics
   (characters of the stored chunk text; the embedding header is not stored).
3. Check required metadata (doc_id, section, owner, version, category) on every chunk,
   that stored chunks match the pipeline's chunks, and that there are no duplicates.

Writes docs/day10_chunk_statistics.md. Exit code 1 if any check fails.

Run from the project root:
    .venv312\\Scripts\\python experiments/day10_chunk_statistics.py
"""

from __future__ import annotations

import sys
from collections import Counter
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ingestion import (
    DEFAULT_COLLECTION_NAME,
    DEFAULT_VECTOR_DB_DIR,
    Embedder,
    IngestionError,
    IngestionResult,
    ingest_policies,
)
from app.retrieval import open_existing_collection
from app.section_parser import (
    DEFAULT_CHUNK_SIZE,
    DEFAULT_OVERLAP_RATIO,
    chunk_sections,
    parse_policy_sections,
)
from app.settings import DEFAULT_POLICY_DIR

OUTPUT_PATH = ROOT / "docs" / "day10_chunk_statistics.md"
REQUIRED_METADATA = ("doc_id", "section", "owner", "version", "category")


@dataclass(frozen=True)
class StoredChunk:
    """One chunk as read back from ChromaDB."""

    chunk_id: str
    text: str
    metadata: dict[str, object]


@dataclass(frozen=True)
class ChunkStats:
    """Length statistics in characters."""

    total: int
    average: float
    shortest: int
    shortest_ids: list[str]
    longest: int
    longest_ids: list[str]


@dataclass(frozen=True)
class Check:
    """One pass/fail verification with a short factual detail."""

    name: str
    passed: bool
    detail: str


def read_stored_chunks(store_dir: Path) -> list[StoredChunk]:
    """Every chunk in the collection, sorted by chunk ID."""
    raw = open_existing_collection(store_dir).get(include=["documents", "metadatas"])
    documents = raw["documents"] or []
    metadatas = raw["metadatas"] or []
    chunks = [
        StoredChunk(chunk_id, text or "", dict(metadata or {}))
        for chunk_id, text, metadata in zip(raw["ids"], documents, metadatas, strict=True)
    ]
    return sorted(chunks, key=lambda chunk: chunk.chunk_id)


def compute_stats(chunks: list[StoredChunk]) -> ChunkStats:
    """Count, average, shortest and longest chunk text length. Raises ValueError if empty."""
    if not chunks:
        raise ValueError("No chunks stored")
    lengths = {chunk.chunk_id: len(chunk.text) for chunk in chunks}
    shortest, longest = min(lengths.values()), max(lengths.values())
    return ChunkStats(
        total=len(chunks),
        average=sum(lengths.values()) / len(chunks),
        shortest=shortest,
        shortest_ids=[cid for cid, length in lengths.items() if length == shortest],
        longest=longest,
        longest_ids=[cid for cid, length in lengths.items() if length == longest],
    )


def missing_metadata(chunks: list[StoredChunk]) -> dict[str, list[str]]:
    """Chunk ID -> required fields that are missing or blank (only chunks with problems)."""
    problems: dict[str, list[str]] = {}
    for chunk in chunks:
        missing = [
            field
            for field in REQUIRED_METADATA
            if not isinstance(chunk.metadata.get(field), str)
            or not str(chunk.metadata.get(field)).strip()
        ]
        if missing:
            problems[chunk.chunk_id] = missing
    return problems


def duplicate_keys(chunks: list[StoredChunk]) -> list[str]:
    """Chunk IDs, or doc_id/section/chunk_index combinations, stored more than once."""
    ids = Counter(chunk.chunk_id for chunk in chunks)
    keys = Counter(
        f"{c.metadata.get('doc_id')}#{c.metadata.get('section')}-{c.metadata.get('chunk_index')}"
        for c in chunks
    )
    return sorted([k for k, n in ids.items() if n > 1] + [k for k, n in keys.items() if n > 1])


def run_checks(
    stored: list[StoredChunk],
    expected: dict[str, str],
    first: IngestionResult,
    second: IngestionResult,
    ids_after_first: list[str],
    ids_after_second: list[str],
) -> list[Check]:
    """All verifications for the report."""
    problems = missing_metadata(stored)
    duplicates = duplicate_keys(stored)
    stored_ids = {chunk.chunk_id for chunk in stored}
    text_mismatch = [c.chunk_id for c in stored if expected.get(c.chunk_id) not in (None, c.text)]
    return [
        Check(
            "Every chunk has doc_id, section, owner, version and category",
            not problems,
            f"{len(stored) - len(problems)} of {len(stored)} chunks have all 5 fields"
            + (f"; problems: {problems}" if problems else ""),
        ),
        Check(
            "No chunks have missing or blank metadata",
            not problems,
            "0 chunks with a missing or blank required field"
            if not problems
            else f"{len(problems)} chunk(s) affected",
        ),
        Check(
            "Stored chunks match the pipeline's chunks",
            stored_ids == set(expected) and not text_mismatch,
            f"{len(stored_ids)} stored, {len(expected)} generated; "
            f"{len(stored_ids - set(expected))} extra, {len(set(expected) - stored_ids)} missing, "
            f"{len(text_mismatch)} with different text",
        ),
        Check(
            "No duplicate chunks in the store",
            not duplicates,
            "0 duplicate chunk IDs or doc_id/section/chunk_index combinations"
            if not duplicates
            else f"duplicates: {', '.join(duplicates)}",
        ),
        Check(
            "Re-running ingestion creates no duplicates",
            second.added == 0
            and second.total_in_store == first.total_in_store == second.chunks
            and ids_after_first == ids_after_second,
            f"run 2 added {second.added}; store total {first.total_in_store} after run 1, "
            f"{second.total_in_store} after run 2; stored IDs "
            + ("identical" if ids_after_first == ids_after_second else "changed"),
        ),
    ]


def stored_ids(store_dir: Path) -> list[str]:
    """Sorted chunk IDs currently in the store."""
    return sorted(open_existing_collection(store_dir).get(include=[])["ids"])


def per_document(chunks: list[StoredChunk]) -> list[tuple[str, int, int, int]]:
    """(doc_id, chunks, shortest, longest) per document, sorted by doc_id."""
    by_doc: dict[str, list[int]] = {}
    for chunk in chunks:
        by_doc.setdefault(str(chunk.metadata.get("doc_id", "?")), []).append(len(chunk.text))
    return [(doc, len(lens), min(lens), max(lens)) for doc, lens in sorted(by_doc.items())]


def build_report(
    stats: ChunkStats,
    checks: list[Check],
    runs: list[IngestionResult],
    documents: list[tuple[str, int, int, int]],
) -> str:
    """The Markdown report."""
    lines = [
        "# Day 10 – Chunk Statistics",
        "",
        f"**Date:** {date.today().isoformat()}  ",
        (
            f"**Source:** chunks read back from ChromaDB (`data/chroma`, collection "
            f"`{DEFAULT_COLLECTION_NAME}`) after running the ingestion pipeline  "
        ),
        f"**Embedding model:** `{runs[-1].model_name}`  ",
        (
            f"**Chunking:** chunk size {DEFAULT_CHUNK_SIZE} characters, overlap ratio "
            f"{DEFAULT_OVERLAP_RATIO} (only used when a section is split)  "
        ),
        "**Script:** `experiments/day10_chunk_statistics.py`",
        "",
        (
            "Lengths are characters of the stored chunk text. The context header added before "
            "embedding (policy title, doc_id, heading) is not stored and not counted."
        ),
        "",
        "## Statistics",
        "",
        "| Measure | Value |",
        "|---------|-------|",
        f"| Total chunks | {stats.total} |",
        f"| Average length | {stats.average:.1f} characters |",
        f"| Shortest | {stats.shortest} characters ({', '.join(stats.shortest_ids)}) |",
        f"| Longest | {stats.longest} characters ({', '.join(stats.longest_ids)}) |",
        "",
        "## Chunks per document",
        "",
        "| doc_id | Chunks | Shortest | Longest |",
        "|--------|--------|----------|---------|",
        *[f"| {doc} | {count} | {low} | {high} |" for doc, count, low, high in documents],
        "",
        "## Verification",
        "",
        "| Check | Result | Detail |",
        "|-------|--------|--------|",
        *[
            f"| {c.name} | {'PASS' if c.passed else 'FAIL'} | {c.detail} |"
            for c in checks
        ],
        "",
        "## Ingestion runs",
        "",
        "| Run | Chunks generated | Added | Updated | Deleted | Total in store |",
        "|-----|------------------|-------|---------|---------|----------------|",
        *[
            f"| {n} | {r.chunks} | {r.added} | {r.updated} | {r.deleted} | {r.total_in_store} |"
            for n, r in enumerate(runs, start=1)
        ],
        "",
    ]
    return "\n".join(lines)


def main(
    output_path: Path = OUTPUT_PATH,
    policy_dir: Path = DEFAULT_POLICY_DIR,
    store_dir: Path = DEFAULT_VECTOR_DB_DIR,
    embedder: Embedder | None = None,
) -> int:
    try:
        first = ingest_policies(policy_dir, store_dir, embedder=embedder)
        ids_after_first = stored_ids(store_dir)
        second = ingest_policies(policy_dir, store_dir, embedder=embedder)
        ids_after_second = stored_ids(store_dir)
        stored = read_stored_chunks(store_dir)
        expected = {c.chunk_id: c.text for c in chunk_sections(parse_policy_sections(policy_dir))}
        stats = compute_stats(stored)
    except (IngestionError, ValueError, OSError) as error:
        print(f"Chunk statistics failed: {error}", file=sys.stderr)
        return 1

    checks = run_checks(stored, expected, first, second, ids_after_first, ids_after_second)
    output_path.write_text(
        build_report(stats, checks, [first, second], per_document(stored)), encoding="utf-8"
    )
    print(
        f"{stats.total} chunks, average {stats.average:.1f}, shortest {stats.shortest}, "
        f"longest {stats.longest}"
    )
    for check in checks:
        print(f"{'PASS' if check.passed else 'FAIL'}  {check.name}: {check.detail}")
    print(f"Wrote {output_path}")
    return 0 if all(check.passed for check in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
