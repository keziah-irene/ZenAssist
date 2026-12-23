"""Day 9 monthly cost estimate for ZenAssist, written to docs/day9_cost_estimate.csv.

    queries per month = 400 per week x 4.3 weeks = 1,720
    monthly cost      = queries x (avg_input_tokens x input_price
                                   + avg_output_tokens x output_price) / 1,000,000

Token averages come only from logs/llm_usage.jsonl (successful calls actually made)
and prices only from config/model_pricing.json. Nothing is estimated or filled in:
- Only calls for the configured model (CLAUDE_MODEL) are used.
- Averages are per query: calls with the same request_id within 60 s (e.g. a
  structured-output retry) are added together, because a retried query is billed
  for both calls. A request_id reused later (Day 8 IDs like Q1) is a new query.
- With fewer than MIN_QUERIES logged queries the result is marked INSUFFICIENT DATA.
- The formula prices every input token at the full rate; prompt caching makes real
  input cost lower, so this is an upper estimate.

Run from the project root:
    .venv\\Scripts\\python experiments/day9_cost_estimate.py
"""

from __future__ import annotations

import csv
import json
import os
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.cost_logger import (
    DEFAULT_LOG_PATH,
    DEFAULT_PRICING_PATH,
    ModelPrice,
    load_pricing,
)

QUERIES_PER_WEEK = 400
WEEKS_PER_MONTH = 4.3
TOKENS_PER_MILLION = 1_000_000
MIN_QUERIES = 20  # same size as the Day 8 run; fewer is too little to average
# Calls with the same request_id belong to one query only if this close together
# (a retry follows within seconds; scripts such as Day 8 reuse IDs like Q1 on each run).
SAME_QUERY_MAX_GAP_SECONDS = 60
TS_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
OUTPUT_PATH = ROOT / "docs" / "day9_cost_estimate.csv"
HEADER = ("item", "value", "unit", "source / note")


class EstimateError(Exception):
    """Required input (model, log or price) is missing."""


@dataclass(frozen=True)
class Usage:
    """Per-query token averages from the usage log."""

    calls: int
    queries: int
    avg_input_tokens: float
    avg_output_tokens: float


def queries_per_month() -> int:
    return round(QUERIES_PER_WEEK * WEEKS_PER_MONTH)


def read_usage(log_path: Path, model: str) -> Usage | None:
    """Per-query averages for one model from the JSONL log, or None if there are no calls."""
    if not log_path.exists():
        return None
    per_query: dict[tuple[str, int], list[int]] = defaultdict(lambda: [0, 0])
    last_seen: dict[str, tuple[datetime, int]] = {}  # request_id -> (last ts, query number)
    calls = 0
    for line in log_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        if record.get("model") != model:
            continue
        request_id = str(record["request_id"])
        ts = datetime.strptime(str(record["ts"]), TS_FORMAT)
        previous = last_seen.get(request_id)
        number = previous[1] if previous else 0
        if previous and (ts - previous[0]).total_seconds() > SAME_QUERY_MAX_GAP_SECONDS:
            number += 1  # same ID reused later: a separate query
        last_seen[request_id] = (ts, number)
        totals = per_query[(request_id, number)]
        totals[0] += int(record["input_tokens"])
        totals[1] += int(record["output_tokens"])
        calls += 1
    if not per_query:
        return None
    count = len(per_query)
    return Usage(
        calls=calls,
        queries=count,
        avg_input_tokens=sum(t[0] for t in per_query.values()) / count,
        avg_output_tokens=sum(t[1] for t in per_query.values()) / count,
    )


def monthly_cost(queries: int, usage: Usage, price: ModelPrice) -> float:
    """The guide's formula: queries x (avg in x in price + avg out x out price) / 1M."""
    return queries * (
        usage.avg_input_tokens * price.input_per_mtok
        + usage.avg_output_tokens * price.output_per_mtok
    ) / TOKENS_PER_MILLION


def build_rows(
    model: str, usage: Usage | None, price: ModelPrice | None, checked_on: str
) -> list[tuple[str, str, str, str]]:
    """All rows of the estimate. Missing inputs are shown as MISSING, never filled in."""
    queries = queries_per_month()
    enough = usage is not None and usage.queries >= MIN_QUERIES
    if usage is None or price is None:
        status = "MISSING DATA: no cost calculated"
    elif enough:
        status = "OK"
    else:
        status = f"INSUFFICIENT DATA: {usage.queries} of {MIN_QUERIES} queries; estimate is provisional"

    rows: list[tuple[str, str, str, str]] = [
        ("data_status", status, "", f"needs at least {MIN_QUERIES} logged queries for {model}"),
        ("model", model, "", "CLAUDE_MODEL"),
        ("queries_per_week", str(QUERIES_PER_WEEK), "queries", "requirement pack"),
        ("weeks_per_month", str(WEEKS_PER_MONTH), "weeks", "guide Day 9"),
        ("queries_per_month", str(queries), "queries", "400 x 4.3"),
        ("logged_calls", str(usage.calls) if usage else "0", "calls", "logs/llm_usage.jsonl"),
        ("logged_queries", str(usage.queries) if usage else "0", "queries",
         "distinct request_id; retries counted in the same query"),
        ("avg_input_tokens", f"{usage.avg_input_tokens:.1f}" if usage else "MISSING", "tokens/query",
         "logs/llm_usage.jsonl"),
        ("avg_output_tokens", f"{usage.avg_output_tokens:.1f}" if usage else "MISSING", "tokens/query",
         "logs/llm_usage.jsonl"),
        ("input_price_per_million", f"{price.input_per_mtok:.2f}" if price else "MISSING",
         "USD/1M tokens", f"config/model_pricing.json (checked {checked_on})"),
        ("output_price_per_million", f"{price.output_per_mtok:.2f}" if price else "MISSING",
         "USD/1M tokens", f"config/model_pricing.json (checked {checked_on})"),
    ]
    if usage is not None and price is not None:
        cost = monthly_cost(queries, usage, price)
        rows += [
            ("cost_per_query", f"{cost / queries:.8f}", "USD", "monthly cost / queries per month"),
            ("estimated_monthly_cost", f"{cost:.4f}", "USD",
             "queries x (avg_in x in_price + avg_out x out_price) / 1,000,000"),
        ]
    else:
        rows += [
            ("cost_per_query", "MISSING", "USD", "needs token averages and prices"),
            ("estimated_monthly_cost", "MISSING", "USD", "needs token averages and prices"),
        ]
    rows.append((
        "note", "upper estimate", "",
        ("full input price used; prompt caching lowers real input cost. Day 9 calls have no "
        "retrieval context, so input tokens will rise after RAG (Day 11): re-run then"),
    ))
    return rows


def write_csv(rows: list[tuple[str, str, str, str]], path: Path = OUTPUT_PATH) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(HEADER)
        writer.writerows(rows)


def main() -> None:
    load_dotenv()
    model = os.getenv("CLAUDE_MODEL", "").strip()
    if not model:
        sys.exit("CLAUDE_MODEL is not set; cannot tell which model's usage and price to use.")
    pricing_data = json.loads(DEFAULT_PRICING_PATH.read_text(encoding="utf-8"))
    price = load_pricing(DEFAULT_PRICING_PATH).get(model)
    usage = read_usage(DEFAULT_LOG_PATH, model)
    rows = build_rows(model, usage, price, str(pricing_data.get("checked_on", "unknown")))
    write_csv(rows)
    for item, value, unit, _ in rows:
        print(f"{item:<26} {value} {unit}")
    print(f"Saved {OUTPUT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
