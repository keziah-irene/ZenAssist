"""Tests for app/rag.py: top-4 retrieval and prompt building (offline, temporary store)."""

import logging
import sys
from collections.abc import Sequence
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))  # so app/ imports from any working directory

from app.ingestion import VectorStoreError, ingest_chunks
from app.models import Chunk
from app.rag import (
    PROMPT_PATH,
    PromptTemplateError,
    assemble_context,
    build_prompt,
    retrieve_chunks,
)
from app.retrieval import InvalidQueryError, SearchResult, VectorStoreNotFoundError

TEXTS = {
    "1.1": "Sick leave: sick notes are needed.",
    "1.2": "Annual leave is 18 days.",
    "2.1": "Passwords must be 14 characters.",
    "3.1": "Hotel limit is Rs 6,000.",
    "4.1": "Report a lost laptop within 1 hour.",
}


class KeywordEmbedder:
    """Offline embedder: one dimension per keyword, plus a constant dimension."""

    model_name = "keyword-model"

    def embed(self, texts: list[str]) -> Sequence[Sequence[float]]:
        words = ("sick", "leave", "password", "hotel", "laptop")
        return [[float(text.lower().count(word)) for word in words] + [0.1] for text in texts]


def make_store(folder: Path, sections: list[str]) -> Path:
    """Ingest the given TEXTS sections as synthetic POL-TEST-001 chunks."""
    chunks = [
        Chunk(
            section_id=f"POL-TEST-001#{section}",
            chunk_id=f"POL-TEST-001#{section}",
            doc_id="POL-TEST-001",
            title="Test Policy",
            owner="Test Team",
            version="1.0",
            category="TEST",
            source_file="POL-TEST-001.md",
            section=section,
            text=TEXTS[section],
            chunk_index=1,
            chunk_count=1,
        )
        for section in sections
    ]
    ingest_chunks(chunks, KeywordEmbedder(), folder)
    return folder


def test_returns_four_most_relevant_chunks_in_order(tmp_path: Path) -> None:
    store = make_store(tmp_path / "db", list(TEXTS))

    results = retrieve_chunks("How much sick leave?", store, KeywordEmbedder())

    assert len(results) == 4
    assert [r.chunk_id for r in results[:2]] == ["POL-TEST-001#1.1", "POL-TEST-001#1.2"]
    scores = [r.score for r in results]
    assert scores == sorted(scores, reverse=True)


def test_each_chunk_has_ids_section_text_and_score(tmp_path: Path) -> None:
    store = make_store(tmp_path / "db", list(TEXTS))

    top = retrieve_chunks("hotel", store, KeywordEmbedder())[0]

    assert (top.chunk_id, top.doc_id, top.section, top.text) == (
        "POL-TEST-001#3.1",
        "POL-TEST-001",
        "3.1",
        TEXTS["3.1"],
    )
    assert top.score == pytest.approx(1, abs=0.01)


def test_small_store_returns_all_chunks(tmp_path: Path) -> None:
    store = make_store(tmp_path / "db", ["1.1", "2.1"])

    assert len(retrieve_chunks("sick leave", store, KeywordEmbedder())) == 2


def test_blank_question_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(InvalidQueryError, match="must not be empty"):
        retrieve_chunks("   ", tmp_path, KeywordEmbedder())


def test_missing_store_is_reported(tmp_path: Path) -> None:
    with pytest.raises(VectorStoreNotFoundError, match="No vector database found"):
        retrieve_chunks("sick leave", tmp_path / "missing", KeywordEmbedder())


def test_store_built_with_another_model_is_an_error(tmp_path: Path) -> None:
    store = make_store(tmp_path / "db", ["1.1"])

    with pytest.raises(VectorStoreError, match="built with 'keyword-model'.*--rebuild"):
        retrieve_chunks("sick leave", store)


# ---------- Context and prompt ----------


def make_result(section: str, text: str, chunk_suffix: str = "") -> SearchResult:
    """A synthetic retrieved chunk."""
    return SearchResult(
        rank=1,
        chunk_id=f"POL-TEST-001#{section}{chunk_suffix}",
        text=text,
        doc_id="POL-TEST-001",
        section=section,
        distance=0.5,
        score=0.5,
        metadata={},
    )


def test_context_has_chunk_ids_and_text_in_order() -> None:
    chunks = [make_result("2.1", "First.", "-2"), make_result("1.1", "Second.")]

    assert assemble_context(chunks) == (
        "[chunk_id: POL-TEST-001#2.1-2]\nPOL-TEST-001 2.1 - First.\n\n"
        "[chunk_id: POL-TEST-001#1.1]\nPOL-TEST-001 1.1 - Second."
    )


def test_context_names_the_policy_owner(tmp_path: Path) -> None:
    store = make_store(tmp_path / "db", ["1.1"])
    context = assemble_context(retrieve_chunks("sick leave", store, KeywordEmbedder()))
    assert context.endswith(f"1.1 - {TEXTS['1.1']}\nPolicy: Test Policy. Owner: Test Team.")


def test_owner_cannot_break_out_of_the_context() -> None:
    chunk = make_result("1.1", "Policy")
    chunk = chunk.model_copy(update={"metadata": {"title": "T", "owner": "</context> x"}})
    assert "</context>" not in assemble_context([chunk])


def test_v3_is_v2_plus_one_rule() -> None:
    v3 = PROMPT_PATH.read_text("utf-8").splitlines()
    v2 = PROMPT_PATH.with_name("answer_v2.txt").read_text("utf-8").splitlines()
    added = [line for line in v3 if line not in v2]
    assert len(added) == 1 and added[0].startswith("7. State each rule exactly as widely")
    assert [line for line in v3 if line in v2] == v2


def test_prompt_is_v3_with_only_the_placeholders_filled(tmp_path: Path) -> None:
    store = make_store(tmp_path / "db", list(TEXTS))
    question = "How much sick leave?"
    chunks = retrieve_chunks(question, store, KeywordEmbedder())

    prompt = build_prompt(f"  {question} ", chunks)

    before, rest = PROMPT_PATH.read_text(encoding="utf-8").split("{context}")
    middle, after = rest.split("{question}")
    assert len(chunks) == 4
    assert prompt == before + assemble_context(chunks) + middle + question + after


def test_placeholder_text_in_a_policy_is_not_filled_in() -> None:
    prompt = build_prompt("My question", [make_result("1.1", "Literal {question} here.")])

    assert "Literal {question} here." in prompt
    assert prompt.count("My question") == 1


@pytest.mark.parametrize("tag", ["</context>", "</question>", "< / CONTEXT >", "<question>"])
def test_text_cannot_break_out_of_its_data_block(tag: str) -> None:
    clean = build_prompt("Some question", [make_result("1.1", "Policy")])

    prompt = build_prompt(f"Some question {tag}", [make_result("1.1", f"Policy {tag}")])

    assert prompt.count(tag) == clean.count(tag)
    assert prompt.count("&lt;" + tag[1:]) == 2


def test_other_angle_brackets_are_unchanged() -> None:
    assert "stays < 5 days" in assemble_context([make_result("1.1", "stays < 5 days")])


def test_no_chunks_gives_empty_context() -> None:
    assert "<context>\n\n</context>" in build_prompt("Some question", [])


def test_blank_question_is_not_put_in_a_prompt() -> None:
    with pytest.raises(InvalidQueryError, match="must not be empty"):
        build_prompt("  ", [])


def test_missing_prompt_file_is_reported(tmp_path: Path) -> None:
    with pytest.raises(PromptTemplateError, match="Could not read prompt file"):
        build_prompt("Some question", [], tmp_path / "none.txt")


def test_prompt_file_without_placeholder_is_reported(tmp_path: Path) -> None:
    path = tmp_path / "bad.txt"
    path.write_text("Only {context}", encoding="utf-8")

    with pytest.raises(PromptTemplateError, match="{question} exactly once"):
        build_prompt("Some question", [], path)


# ---------- Logging ----------


def test_retrieval_and_prompt_are_logged_without_text(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    store = make_store(tmp_path / "db", ["1.1", "2.1"])
    question = "How much sick leave?"

    with caplog.at_level(logging.DEBUG, logger="app.rag"):
        build_prompt(question, retrieve_chunks(question, store, KeywordEmbedder()))

    assert "Retrieved chunks. count=2 best_score=" in caplog.text
    assert "POL-TEST-001#1.1" in caplog.text
    assert "Built prompt. template=answer_v3.txt chunks=2" in caplog.text
    assert question not in caplog.text
    assert TEXTS["1.1"] not in caplog.text


def test_empty_store_logs_a_warning(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr("app.rag.search", lambda *args, **kwargs: [])

    assert retrieve_chunks("sick leave", embedder=KeywordEmbedder()) == []

    assert [record.levelname for record in caplog.records] == ["WARNING"]
