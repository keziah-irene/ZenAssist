"""Tests for experiments/day9_cost_estimate.py (no API calls, synthetic log data)."""

from __future__ import annotations

import csv
import json
import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.cost_logger import ModelPrice

SCRIPT = Path(__file__).resolve().parent.parent / "experiments" / "day9_cost_estimate.py"
MODEL = "test/model"
PRICE = ModelPrice(input_per_mtok=0.10, output_per_mtok=0.50)


@pytest.fixture(scope="module")
def mod() -> SimpleNamespace:
    return SimpleNamespace(**runpy.run_path(str(SCRIPT)))


def write_log(path: Path, records: list[dict[str, object]]) -> Path:
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    return path


def rec(
    request_id: str, tokens_in: int, tokens_out: int, model: str = MODEL,
    ts: str = "2026-12-23T10:00:00Z",
) -> dict[str, object]:
    return {"ts": ts, "request_id": request_id, "model": model, "input_tokens": tokens_in,
            "output_tokens": tokens_out}


def as_dict(rows: list[tuple[str, str, str, str]]) -> dict[str, str]:
    return {item: value for item, value, _, _ in rows}


def test_queries_per_month(mod: SimpleNamespace) -> None:
    assert mod.queries_per_month() == 1720


def test_averages_per_query_add_retries_and_skip_other_models(
    mod: SimpleNamespace, tmp_path: Path
) -> None:
    log = write_log(tmp_path / "u.jsonl", [
        rec("a", 900, 40),
        rec("b", 1000, 50), rec("b", 1100, 30),  # retried query: both calls billed
        rec("c", 9999, 9999, model="other/model"),
    ])

    usage = mod.read_usage(log, MODEL)

    assert (usage.calls, usage.queries) == (3, 2)
    assert usage.avg_input_tokens == (900 + 2100) / 2
    assert usage.avg_output_tokens == (40 + 80) / 2


def test_missing_log_or_no_matching_calls(mod: SimpleNamespace, tmp_path: Path) -> None:
    assert mod.read_usage(tmp_path / "missing.jsonl", MODEL) is None
    log = write_log(tmp_path / "u.jsonl", [rec("a", 1, 1, model="other/model")])
    assert mod.read_usage(log, MODEL) is None


def test_monthly_cost_formula(mod: SimpleNamespace) -> None:
    usage = mod.Usage(calls=3, queries=3, avg_input_tokens=934.0, avg_output_tokens=41.0)
    expected = 1720 * (934.0 * 0.10 + 41.0 * 0.50) / 1_000_000
    assert mod.monthly_cost(1720, usage, PRICE) == pytest.approx(expected)


def test_few_queries_marked_insufficient_but_calculated(mod: SimpleNamespace) -> None:
    usage = mod.Usage(calls=3, queries=3, avg_input_tokens=934.0, avg_output_tokens=41.0)
    rows = as_dict(mod.build_rows(MODEL, usage, PRICE, "2026-12-23"))

    assert rows["data_status"].startswith("INSUFFICIENT DATA: 3 of 20")
    assert rows["estimated_monthly_cost"] == f"{1720 * (93.4 + 20.5) / 1_000_000:.4f}"


def test_enough_queries_marked_ok(mod: SimpleNamespace) -> None:
    usage = mod.Usage(calls=25, queries=20, avg_input_tokens=1000.0, avg_output_tokens=50.0)
    assert as_dict(mod.build_rows(MODEL, usage, PRICE, "d"))["data_status"] == "OK"


@pytest.mark.parametrize("missing", ["usage", "price"])
def test_missing_inputs_are_not_filled_in(mod: SimpleNamespace, missing: str) -> None:
    usage = mod.Usage(calls=1, queries=1, avg_input_tokens=10.0, avg_output_tokens=5.0)
    rows = as_dict(mod.build_rows(
        MODEL, None if missing == "usage" else usage, None if missing == "price" else PRICE, "d"
    ))

    assert rows["data_status"].startswith("MISSING DATA")
    assert rows["estimated_monthly_cost"] == "MISSING"
    assert rows["cost_per_query"] == "MISSING"


def test_csv_has_header_and_all_required_items(mod: SimpleNamespace, tmp_path: Path) -> None:
    usage = mod.Usage(calls=3, queries=3, avg_input_tokens=934.3, avg_output_tokens=41.0)
    path = tmp_path / "estimate.csv"

    mod.write_csv(mod.build_rows(MODEL, usage, PRICE, "2026-12-23"), path)

    with path.open(encoding="utf-8", newline="") as file:
        rows = list(csv.reader(file))
    assert rows[0] == list(mod.HEADER)
    items = {row[0] for row in rows[1:]}
    assert {
        "queries_per_month", "avg_input_tokens", "avg_output_tokens",
        "input_price_per_million", "output_price_per_million", "estimated_monthly_cost",
    } <= items


def test_reused_request_id_later_counts_as_new_query(mod: SimpleNamespace, tmp_path: Path) -> None:
    """Day 8 reuses IDs like Q1 on every run; separate runs must not be merged."""
    log = write_log(tmp_path / "u.jsonl", [
        rec("Q1", 900, 40, ts="2026-12-23T10:00:00Z"),
        rec("Q1", 950, 30, ts="2026-12-23T10:00:05Z"),  # retry 5 s later: same query
        rec("Q1", 1000, 50, ts="2026-12-23T11:00:00Z"),  # next run: new query
    ])

    usage = mod.read_usage(log, MODEL)

    assert (usage.calls, usage.queries) == (3, 2)
    assert usage.avg_input_tokens == (1850 + 1000) / 2
