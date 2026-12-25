"""Tests for experiments/day10_chunk_statistics.py. Uses a fake embedder and temporary stores."""

from __future__ import annotations

import hashlib
import importlib.util
import shutil
import sys
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.ingestion import IngestionResult

SCRIPT = PROJECT_ROOT / "experiments" / "day10_chunk_statistics.py"
POLICY_DIR = PROJECT_ROOT / "data" / "policies"


@pytest.fixture
def cs() -> ModuleType:
    spec = importlib.util.spec_from_file_location("day10_chunk_statistics", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["day10_chunk_statistics"] = module
    spec.loader.exec_module(module)
    return module


class FakeEmbedder:
    model_name = "fake-model"

    def embed(self, texts: list[str]) -> Sequence[Sequence[float]]:
        return [[b / 255 + 0.01 for b in hashlib.sha256(t.encode()).digest()[:8]] for t in texts]


def stored(cs: ModuleType, chunk_id: str, text: str, **metadata: object) -> object:
    base: dict[str, object] = {
        "doc_id": "POL-T-001", "section": chunk_id.partition("#")[2], "owner": "O",
        "version": "1", "category": "T", "chunk_index": 1,
    }
    base.update(metadata)
    return cs.StoredChunk(chunk_id, text, base)


def result(chunks: int, added: int, total: int) -> IngestionResult:
    return IngestionResult(chunks, added, chunks - added, 0, total, "fake-model", Path("db"))


# ---------- Statistics ----------


def test_compute_stats(cs: ModuleType) -> None:
    chunks = [stored(cs, "POL-T-001#1.1", "abcd"), stored(cs, "POL-T-001#1.2", "ab"),
              stored(cs, "POL-T-001#1.3", "abcdef"), stored(cs, "POL-T-001#1.4", "ab")]

    stats = cs.compute_stats(chunks)

    assert (stats.total, stats.average, stats.shortest, stats.longest) == (4, 3.5, 2, 6)
    assert stats.shortest_ids == ["POL-T-001#1.2", "POL-T-001#1.4"]
    assert stats.longest_ids == ["POL-T-001#1.3"]


def test_compute_stats_empty_raises(cs: ModuleType) -> None:
    with pytest.raises(ValueError, match="No chunks stored"):
        cs.compute_stats([])


# ---------- Metadata and duplicate checks ----------


def test_missing_and_blank_metadata_are_reported(cs: ModuleType) -> None:
    good = stored(cs, "POL-T-001#1.1", "x")
    missing = stored(cs, "POL-T-001#1.2", "x")
    del missing.metadata["owner"]  # type: ignore[attr-defined]
    blank = stored(cs, "POL-T-001#1.3", "x", category="  ", version=2)

    assert cs.missing_metadata([good, missing, blank]) == {
        "POL-T-001#1.2": ["owner"],
        "POL-T-001#1.3": ["version", "category"],
    }


def test_duplicate_keys(cs: ModuleType) -> None:
    a = stored(cs, "POL-T-001#1.1", "x")
    same_place = stored(cs, "OTHER-ID", "x", section="1.1")

    assert cs.duplicate_keys([a, stored(cs, "POL-T-001#1.2", "x")]) == []
    assert cs.duplicate_keys([a, same_place]) == ["POL-T-001#1.1-1"]


def test_rerun_check_fails_when_second_run_adds_chunks(cs: ModuleType) -> None:
    chunks = [stored(cs, "POL-T-001#1.1", "x")]
    checks = cs.run_checks(
        chunks, {"POL-T-001#1.1": "x"}, result(1, 1, 1), result(1, 1, 2), ["a"], ["a", "b"]
    )

    rerun = checks[-1]
    assert not rerun.passed
    assert "run 2 added 1" in rerun.detail and "changed" in rerun.detail


def test_text_mismatch_is_reported(cs: ModuleType) -> None:
    chunks = [stored(cs, "POL-T-001#1.1", "stored text")]
    checks = cs.run_checks(
        chunks, {"POL-T-001#1.1": "new text"}, result(1, 1, 1), result(1, 0, 1), ["a"], ["a"]
    )

    match = next(c for c in checks if c.name.startswith("Stored chunks match"))
    assert not match.passed
    assert "1 with different text" in match.detail


# ---------- End to end ----------


def test_main_on_real_policies_passes_all_checks(
    cs: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    output = tmp_path / "stats.md"

    assert cs.main(output, POLICY_DIR, tmp_path / "db", FakeEmbedder()) == 0

    report = output.read_text(encoding="utf-8")
    assert "| Total chunks | 57 |" in report
    assert "FAIL" not in report
    assert report.count("| PASS |") == 5
    assert "| 1 | 57 | 57 | 0 | 0 | 57 |" in report  # first run into an empty store
    assert "| 2 | 57 | 0 | 57 | 0 | 57 |" in report  # re-run: nothing added


def test_main_removes_stale_chunks_from_an_older_store(cs: ModuleType, tmp_path: Path) -> None:
    policies = tmp_path / "policies"
    shutil.copytree(POLICY_DIR, policies)
    assert cs.main(tmp_path / "a.md", policies, tmp_path / "db", FakeEmbedder()) == 0
    (policies / "POL-IT-002.md").unlink()  # 4 chunks fewer

    assert cs.main(tmp_path / "b.md", policies, tmp_path / "db", FakeEmbedder()) == 0

    report = (tmp_path / "b.md").read_text(encoding="utf-8")
    assert "| Total chunks | 53 |" in report
    assert "| 1 | 53 | 0 | 53 | 4 | 53 |" in report


def test_main_fails_cleanly_without_policies(cs: ModuleType, tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    output = tmp_path / "stats.md"

    assert cs.main(output, empty, tmp_path / "db", FakeEmbedder()) == 1
    assert not output.exists()
