"""Tests for asynchronous ingestion: same result as the synchronous version (offline)."""

import asyncio
import hashlib
import sys
import threading
from collections.abc import Sequence
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "experiments"))

import day11_ingestion_timing as timing

import loader
from app.ingestion import (
    EmbeddingError,
    IngestionError,
    ingest_policies,
    ingest_policies_async,
    main,
)

POLICY_DIR = PROJECT_ROOT / "data" / "policies"


class FakeEmbedder:
    """Deterministic offline embedder."""

    model_name = "fake-model"

    def embed(self, texts: list[str]) -> Sequence[Sequence[float]]:
        return [[b / 255 + 0.01 for b in hashlib.sha256(t.encode()).digest()[:8]] for t in texts]


class FailingEmbedder(FakeEmbedder):
    def embed(self, texts: list[str]) -> Sequence[Sequence[float]]:
        raise RuntimeError("model crashed")


def write_policy(folder: Path, number: int) -> Path:
    """Write a small synthetic policy file."""
    folder.mkdir(exist_ok=True)
    path = folder / f"POL-TEST-{number:03}.md"
    path.write_text(
        f"---\ndoc_id: POL-TEST-{number:03}\ntitle: Test\nowner: Team\nversion: 1.0\n---\n"
        f"## 1. Rules\n1.1 Synthetic rule {number}.\n",
        encoding="utf-8",
    )
    return path


def test_async_stores_exactly_what_sync_stores(tmp_path: Path) -> None:
    sync_result = ingest_policies(POLICY_DIR, tmp_path / "sync", FakeEmbedder())
    async_result = asyncio.run(
        ingest_policies_async(POLICY_DIR, tmp_path / "async", FakeEmbedder())
    )

    assert async_result.added == sync_result.added == 57
    assert timing.stored_chunks(tmp_path / "async") == timing.stored_chunks(tmp_path / "sync")


def test_rerun_adds_nothing_and_removed_policy_is_deleted(tmp_path: Path) -> None:
    folder, store = tmp_path / "policies", tmp_path / "db"
    paths = [write_policy(folder, number) for number in (1, 2)]
    ingest_policies(folder, store, FakeEmbedder())

    again = asyncio.run(ingest_policies_async(folder, store, FakeEmbedder()))
    paths[1].unlink()
    after_removal = asyncio.run(ingest_policies_async(folder, store, FakeEmbedder()))

    assert (again.added, again.updated, again.deleted) == (0, 2, 0)
    assert (after_removal.deleted, after_removal.total_in_store) == (1, 1)


def test_bad_files_are_skipped_like_sync(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_policy(tmp_path, 1)
    (tmp_path / "empty.md").touch()
    (tmp_path / "notes.txt").write_text("x", encoding="utf-8")
    (tmp_path / ".hidden.md").touch()

    expected = loader.load_policy_documents(tmp_path)
    sync_errors = capsys.readouterr().err
    documents = asyncio.run(loader.load_policy_documents_async(tmp_path))
    async_errors = capsys.readouterr().err

    assert documents == expected
    assert len(documents) == 1
    assert sorted(async_errors.splitlines()) == sorted(sync_errors.splitlines())
    assert len(sync_errors.splitlines()) == 2


def test_files_are_read_at_the_same_time_up_to_the_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for number in range(6):
        write_policy(tmp_path, number)
    original = loader.read_document
    # Reads only continue in groups of 3, so this times out if fewer run together.
    barrier = threading.Barrier(3, timeout=10)
    lock = threading.Lock()
    active = peak = 0

    def read(path: Path) -> tuple[dict[str, object], str]:
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        barrier.wait()
        with lock:
            active -= 1
        return original(path)

    monkeypatch.setattr(loader, "read_document", read)

    documents = asyncio.run(loader.load_policy_documents_async(tmp_path, max_concurrency=3))

    assert [d.doc_id for d in documents] == [f"POL-TEST-{n:03}" for n in range(6)]
    assert peak == 3


def test_embedding_failure_leaves_store_unchanged(tmp_path: Path) -> None:
    folder, store = tmp_path / "policies", tmp_path / "db"
    write_policy(folder, 1)
    ingest_policies(folder, store, FakeEmbedder())
    before = timing.stored_chunks(store)
    write_policy(folder, 2)

    with pytest.raises(EmbeddingError, match="model crashed"):
        asyncio.run(ingest_policies_async(folder, store, FailingEmbedder()))

    assert timing.stored_chunks(store) == before


def test_empty_folder_is_refused(tmp_path: Path) -> None:
    with pytest.raises(IngestionError, match="No chunks to ingest"):
        asyncio.run(ingest_policies_async(tmp_path, tmp_path / "db", FakeEmbedder()))


def test_invalid_concurrency_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="at least 1"):
        asyncio.run(loader.load_policy_documents_async(tmp_path, max_concurrency=0))


def test_command_line_async_option(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("app.ingestion.Model2VecEmbedder", FakeEmbedder)
    monkeypatch.setattr(
        "app.ingestion.ingest_policies", lambda *a, **k: pytest.fail("used the sync version")
    )

    main(["--async", "--policy-dir", str(POLICY_DIR), "--db-dir", str(tmp_path / "db")])

    assert "57 added" in capsys.readouterr().out


def test_timing_report_shows_medians_and_speed_up() -> None:
    result = timing.Timing("Local disk", "Full ingestion", [0.1, 0.3, 0.2], [0.1, 0.1, 0.1])

    report = timing.build_report([result], files=12, chunks=57, runs=3)

    assert "| Local disk | Full ingestion | 200.0 (100.0-300.0) | 100.0 (100.0-100.0) | 2.00x |" in report
    assert "| Local disk | Full ingestion | Sync | 100.0, 300.0, 200.0 |" in report
