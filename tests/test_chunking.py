"""Tests for section-based chunking in app/section_parser.py."""

import itertools
import json
import logging
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))  # so loader.py and app/ import from any working directory

from app.models import PolicySection
from app.section_parser import (
    DEFAULT_CHUNK_SIZE,
    chunk_section,
    chunk_sections,
    main,
    pack_sentences,
    parse_policy_sections,
    split_sentences,
)

POLICY_DIR = PROJECT_ROOT / "data" / "policies"
METADATA_FIELDS = ("doc_id", "section", "owner", "version", "category", "title", "source_file")


def make_section(text: str, section: str = "2.1") -> PolicySection:
    """A synthetic PolicySection with the given text."""
    return PolicySection(
        section_id=f"POL-TEST-001#{section}",
        doc_id="POL-TEST-001",
        title="Test Policy",
        owner="Test Team",
        version="1.0",
        category="TEST",
        source_file="POL-TEST-001.md",
        section=section,
        heading="2. Rules",
        text=text,
    )


def sentences(count: int, length: int = 40) -> list[str]:
    """`count` distinct synthetic sentences of exactly `length` characters."""
    result = []
    for index in range(count):
        stem = f"Rule {index:02d} applies here"
        result.append(stem + "x" * (length - len(stem) - 1) + ".")
    return result


# ---------- Real policies ----------


def test_real_policies_stay_one_chunk_per_section() -> None:
    sections = parse_policy_sections(POLICY_DIR)
    chunks = chunk_sections(sections)

    assert [c.chunk_id for c in chunks] == [s.section_id for s in sections]
    assert all(c.chunk_count == 1 and c.text == s.text for c, s in zip(chunks, sections))


def test_real_policies_split_with_tiny_chunk_size_keep_ids_unique() -> None:
    chunks = chunk_sections(parse_policy_sections(POLICY_DIR), chunk_size=60)

    assert len({c.chunk_id for c in chunks}) == len(chunks)
    assert "POL-FIN-001#3.1-1" in {c.chunk_id for c in chunks}


# ---------- split_sentences ----------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("One. Two! Three? Four", ["One.", "Two!", "Three?", "Four"]),
        ("Accrued at 1.5 days. Next.", ["Accrued at 1.5 days.", "Next."]),
        ("Above Rs 1,00,000 needs 3 quotes. 2 more.", ["Above Rs 1,00,000 needs 3 quotes.", "2 more."]),
        ("Use e.g. the portal.", ["Use e.g. the portal."]),
        ("  Single sentence  ", ["Single sentence"]),
    ],
)
def test_split_sentences(text: str, expected: list[str]) -> None:
    assert split_sentences(text) == expected


# ---------- pack_sentences ----------


def test_pack_never_splits_a_sentence_and_respects_size() -> None:
    parts = sentences(10)

    chunks = pack_sentences(parts, chunk_size=130, overlap_ratio=0.15)

    assert len(chunks) > 1
    assert all(len(chunk) <= 130 for chunk in chunks)
    for chunk in chunks:
        assert set(split_sentences(chunk)) <= set(parts)  # only whole sentences


def test_pack_overlap_is_about_15_percent() -> None:
    parts = sentences(10)  # 40 chars each; 15% of 300 = 45 -> one sentence overlap

    chunks = pack_sentences(parts, chunk_size=300, overlap_ratio=0.15)

    for previous, current in itertools.pairwise(chunks):
        assert split_sentences(previous)[-1] == split_sentences(current)[0]
    covered = [s for chunk in chunks for s in split_sentences(chunk)]
    assert set(covered) == set(parts)  # nothing lost


def test_pack_without_overlap_has_no_repeats() -> None:
    parts = sentences(10)

    chunks = pack_sentences(parts, chunk_size=130, overlap_ratio=0.0)

    assert [s for chunk in chunks for s in split_sentences(chunk)] == parts


def test_overlap_dropped_when_it_would_not_leave_room() -> None:
    # 15% of 90 = 13 chars: too small for any 40-char sentence, so no overlap.
    chunks = pack_sentences(sentences(4), chunk_size=90, overlap_ratio=0.15)

    assert [len(split_sentences(c)) for c in chunks] == [2, 2]


def test_sentence_longer_than_chunk_size_is_kept_whole() -> None:
    long_sentence = "This sentence is far longer than the chunk size allows."
    chunks = pack_sentences(["Short one.", long_sentence, "Tail."], chunk_size=20, overlap_ratio=0)

    assert chunks == ["Short one.", long_sentence, "Tail."]


# ---------- chunk_section ----------


def test_short_section_is_one_chunk_with_section_id() -> None:
    section = make_section("Employees receive 10 days of sick leave per year.")

    [chunk] = chunk_section(section)

    assert (chunk.chunk_id, chunk.chunk_index, chunk.chunk_count) == ("POL-TEST-001#2.1", 1, 1)
    assert chunk.text == section.text


def test_section_exactly_chunk_size_is_not_split() -> None:
    text = "".join(sentences(1, length=DEFAULT_CHUNK_SIZE))

    assert len(chunk_section(make_section(text))) == 1


def test_long_section_splits_with_numbered_ids_and_full_metadata() -> None:
    section = make_section(" ".join(sentences(6)))

    chunks = chunk_section(section, chunk_size=100, overlap_ratio=0.15)

    assert [c.chunk_id for c in chunks] == [
        f"POL-TEST-001#2.1-{i}" for i in range(1, len(chunks) + 1)
    ]
    assert all(c.chunk_count == len(chunks) for c in chunks)
    for chunk in chunks:
        for field in METADATA_FIELDS:
            assert getattr(chunk, field) == getattr(section, field)
        assert chunk.section_id == section.section_id


def test_oversized_sentence_logs_warning(caplog: pytest.LogCaptureFixture) -> None:
    section = make_section("One very long single sentence with no break at all here.")

    with caplog.at_level(logging.WARNING):
        [chunk] = chunk_section(section, chunk_size=20)

    assert chunk.text == section.text
    assert "longer than chunk_size 20; kept whole" in caplog.text


@pytest.mark.parametrize(
    ("chunk_size", "overlap_ratio", "message"),
    [(0, 0.15, "chunk_size"), (100, -0.1, "overlap_ratio"), (100, 1.0, "overlap_ratio")],
)
def test_invalid_settings_raise(chunk_size: int, overlap_ratio: float, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        chunk_section(make_section("Text."), chunk_size, overlap_ratio)


# ---------- CLI ----------


def test_main_outputs_chunks_with_custom_size(capsys: pytest.CaptureFixture[str]) -> None:
    main([str(POLICY_DIR), "--chunks", "--chunk-size", "60"])

    chunks = json.loads(capsys.readouterr().out)
    assert any(c["chunk_count"] > 1 for c in chunks)
    assert all("chunk_id" in c for c in chunks)


def test_main_rejects_invalid_chunk_size() -> None:
    with pytest.raises(SystemExit, match="chunk_size must be at least 1"):
        main([str(POLICY_DIR), "--chunks", "--chunk-size", "0"])
