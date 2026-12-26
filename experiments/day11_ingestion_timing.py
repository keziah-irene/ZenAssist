"""Day 11: compare the execution time of synchronous and asynchronous ingestion.

Both pipelines ingest the real policies with the real embedding model. Every run writes to
a new temporary store, so data/chroma is not touched. The model is loaded and one unrecorded
run of each is made first; the order alternates so neither benefits from going second.

Scenarios: files read from the local disk, and the same files with a simulated delay per
read (like a network share or document API).

Run from the project root:
    .venv312\\Scripts\\python experiments/day11_ingestion_timing.py [--runs N]
"""

from __future__ import annotations

import argparse
import asyncio
import statistics
import sys
import tempfile
import time
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import loader
from app.ingestion import (
    Embedder,
    Model2VecEmbedder,
    ingest_policies,
    ingest_policies_async,
)
from app.retrieval import open_existing_collection
from app.settings import DEFAULT_POLICY_DIR

OUTPUT_PATH = ROOT / "docs" / "day11_ingestion_timing.md"
DEFAULT_RUNS = 10
MODEL_NAME = "minishlab/potion-base-8M"  # the default model when the timings were recorded
SIMULATED_DELAY_SECONDS = 0.05

Task = Callable[[Path], object]


@dataclass(frozen=True)
class Timing:
    """Seconds per run for both versions of one measurement."""

    scenario: str
    measured: str
    sync: list[float]
    asynchronous: list[float]


def slow_reads(delay: float) -> AbstractContextManager[Any]:
    """Make every policy file read wait `delay` seconds (0 = unchanged)."""
    if delay == 0:
        return nullcontext()
    original = loader.read_document

    def read(path: Path) -> tuple[dict[str, Any], str]:
        time.sleep(delay)
        return original(path)

    return patch.object(loader, "read_document", read)


def timed(task: Task) -> float:
    """Seconds `task` takes with a new, empty store folder (creating it is not timed)."""
    # Chroma keeps its files open on Windows, so cleanup errors are ignored.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        start = time.perf_counter()
        task(Path(folder) / "db")
        return time.perf_counter() - start


def compare(
    scenario: str, measured: str, sync_task: Task, async_task: Task, runs: int
) -> Timing:
    """Time both tasks `runs` times, alternating which goes first, after one warm-up each."""
    timed(sync_task)
    timed(async_task)
    result = Timing(scenario, measured, [], [])
    for run in range(runs):
        order = [(sync_task, result.sync), (async_task, result.asynchronous)]
        for task, times in order if run % 2 == 0 else reversed(order):
            times.append(timed(task))
    return result


def measure(policy_dir: Path, embedder: Embedder, runs: int, delay: float) -> list[Timing]:
    """Timings for file loading alone and for the whole pipeline."""
    scenario = f"Simulated {delay * 1000:.0f} ms delay per file" if delay else "Local disk"
    with slow_reads(delay):
        return [
            compare(
                scenario,
                "File loading only",
                lambda _: loader.load_policy_documents(policy_dir),
                lambda _: asyncio.run(loader.load_policy_documents_async(policy_dir)),
                runs,
            ),
            compare(
                scenario,
                "Full ingestion",
                lambda store: ingest_policies(policy_dir, store, embedder),
                lambda store: asyncio.run(ingest_policies_async(policy_dir, store, embedder)),
                runs,
            ),
        ]


def stored_chunks(store_dir: Path) -> dict[str, tuple[object, object, list[float]]]:
    """Every stored chunk by ID: text, metadata and embedding."""
    data = open_existing_collection(store_dir).get(
        include=["documents", "metadatas", "embeddings"]
    )
    documents, metadatas, embeddings = data["documents"], data["metadatas"], data["embeddings"]
    if documents is None or metadatas is None or embeddings is None:
        raise RuntimeError("Vector store returned incomplete data")
    return {
        chunk_id: (text, metadata, [float(value) for value in vector])
        for chunk_id, text, metadata, vector in zip(
            data["ids"], documents, metadatas, embeddings, strict=True
        )
    }


def compare_stores(policy_dir: Path, embedder: Embedder) -> int:
    """Number of chunks stored by both pipelines; raises RuntimeError if any differ."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        sync_dir, async_dir = Path(folder) / "sync", Path(folder) / "async"
        ingest_policies(policy_dir, sync_dir, embedder)
        asyncio.run(ingest_policies_async(policy_dir, async_dir, embedder))
        expected = stored_chunks(sync_dir)
        if not expected or stored_chunks(async_dir) != expected:
            raise RuntimeError("Synchronous and asynchronous stores differ")
        return len(expected)


def result_row(timing: Timing) -> str:
    """One Markdown row: median (min-max) in ms, and the speed-up of the medians."""

    def cell(times: list[float]) -> str:
        low, mid, high = (value * 1000 for value in (min(times), statistics.median(times), max(times)))
        return f"{mid:.1f} ({low:.1f}-{high:.1f})"

    ratio = statistics.median(timing.sync) / statistics.median(timing.asynchronous)
    return (
        f"| {timing.scenario} | {timing.measured} | {cell(timing.sync)} | "
        f"{cell(timing.asynchronous)} | {ratio:.2f}x |"
    )


def build_report(timings: list[Timing], files: int, chunks: int, runs: int) -> str:
    """The Markdown timing report."""
    lines = [
        "# Day 11 – Synchronous vs Asynchronous Ingestion",
        "",
        f"**Date:** {date.today().isoformat()}  ",
        f"**Input:** {files} policy files, {chunks} chunks  ",
        f"**Runs:** {runs} of each, alternating order, after a warm-up; new store every run  ",
        f"**Concurrency:** up to {loader.MAX_CONCURRENT_FILES} files at once",
        "",
        (
            "Times are milliseconds: median (min-max). Speed-up is sync / async, so above 1 means "
            "async was faster. Loading the embedding model is not included."
        ),
        "",
        "| Scenario | Measured | Sync ms | Async ms | Speed-up |",
        "|---|---|---|---|---|",
        *(result_row(timing) for timing in timings),
        "",
        "## Notes",
        "",
        (
            f"- Both pipelines stored the same {chunks} chunks: IDs, text, metadata and "
            "embeddings were compared."
        ),
        (
            "- Only file loading is concurrent. Embedding (one batch) and the ChromaDB write "
            "are the same in both."
        ),
        (
            "- The delay is simulated, to show slow storage. It is not a measurement of a real "
            "network share."
        ),
        "",
        "## Every run (ms)",
        "",
        "| Scenario | Measured | Version | Times |",
        "|---|---|---|---|",
    ]
    for timing in timings:
        for name, times in (("Sync", timing.sync), ("Async", timing.asynchronous)):
            values = ", ".join(f"{value * 1000:.1f}" for value in times)
            lines.append(f"| {timing.scenario} | {timing.measured} | {name} | {values} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Time sync and async ingestion.")
    parser.add_argument("--runs", type=int, default=DEFAULT_RUNS)
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    if args.runs < 1:
        parser.error("--runs must be at least 1")
    embedder = Model2VecEmbedder(MODEL_NAME)
    chunks = compare_stores(DEFAULT_POLICY_DIR, embedder)  # also loads the model
    timings = [
        timing
        for delay in (0.0, SIMULATED_DELAY_SECONDS)
        for timing in measure(DEFAULT_POLICY_DIR, embedder, args.runs, delay)
    ]
    files = len(loader.load_policy_documents(DEFAULT_POLICY_DIR))
    OUTPUT_PATH.write_text(build_report(timings, files, chunks, args.runs), encoding="utf-8")
    for timing in timings:
        print(result_row(timing))
    print(f"Wrote {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
