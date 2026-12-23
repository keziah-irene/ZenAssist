"""Usage and cost logging for model calls.

Each successful model call is appended to logs/llm_usage.jsonl as one JSON line:
    {"ts": "2026-12-23T10:42:11Z", "request_id": "a1f3c9d2", "model": "anthropic/...",
     "input_tokens": 1840, "output_tokens": 96, "latency_ms": 2310, "cost_usd": 0.000232}

- Token counts are the usage numbers returned by the API for that call.
- Prices come from config/model_pricing.json (USD per million tokens, keyed by model
  ID), never from code. A model without a price is logged with "cost_usd": null.
- Only the fields above are written: no API keys, question text, answers or names.
- Logging problems are reported as warnings and never break the answer.

Optional environment variables:
    MODEL_PRICING_FILE - path to the pricing file (default config/model_pricing.json)
    LLM_USAGE_LOG      - path to the log file (default logs/llm_usage.jsonl)
"""

from __future__ import annotations

import json
import logging
import math
import os
import threading
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PRICING_PATH = PROJECT_ROOT / "config" / "model_pricing.json"
DEFAULT_LOG_PATH = PROJECT_ROOT / "logs" / "llm_usage.jsonl"
PRICING_FILE_ENV = "MODEL_PRICING_FILE"
LOG_PATH_ENV = "LLM_USAGE_LOG"
TOKENS_PER_MILLION = 1_000_000
COST_DECIMALS = 8

_write_lock = threading.Lock()  # FastAPI runs requests in several threads
_warned_models: set[str] = set()


class PricingError(Exception):
    """The pricing file is missing or not in the expected format."""


@dataclass(frozen=True)
class ModelPrice:
    """USD per million tokens."""

    input_per_mtok: float
    output_per_mtok: float


def pricing_path() -> Path:
    return _path_from_env(PRICING_FILE_ENV, DEFAULT_PRICING_PATH)


def log_path() -> Path:
    return _path_from_env(LOG_PATH_ENV, DEFAULT_LOG_PATH)


def _path_from_env(name: str, default: Path) -> Path:
    """Use the path in the environment variable if set; relative paths are from the project."""
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    path = Path(raw)
    return path if path.is_absolute() else PROJECT_ROOT / path


@lru_cache(maxsize=8)
def load_pricing(path: Path) -> dict[str, ModelPrice]:
    """Read and check the pricing file. Cached: restart the app after editing prices."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PricingError(f"Cannot read pricing file {path.name}: {type(exc).__name__}") from exc
    models = data.get("models") if isinstance(data, dict) else None
    if not isinstance(models, dict):
        raise PricingError(f"Pricing file {path.name} has no 'models' object")
    return {model: _parse_price(model, entry) for model, entry in models.items()}


def _parse_price(model: str, entry: Any) -> ModelPrice:
    """Check one model's prices are non-negative finite numbers."""
    values = []
    for key in ("input", "output"):
        value = entry.get(key) if isinstance(entry, dict) else None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise PricingError(f"Price '{key}' for {model} must be a number")
        if not math.isfinite(value) or value < 0:
            raise PricingError(f"Price '{key}' for {model} must be zero or more")
        values.append(float(value))
    return ModelPrice(input_per_mtok=values[0], output_per_mtok=values[1])


def estimate_cost(input_tokens: int, output_tokens: int, price: ModelPrice) -> float:
    """Cost in USD = tokens x price per token, for input and output separately."""
    cost = (
        input_tokens * price.input_per_mtok + output_tokens * price.output_per_mtok
    ) / TOKENS_PER_MILLION
    return round(cost, COST_DECIMALS)


def price_for(model: str) -> ModelPrice | None:
    """The configured price for the model, or None (with a one-time warning) if unknown."""
    try:
        price = load_pricing(pricing_path()).get(model)
    except PricingError as exc:
        _warn_once(f"pricing-error:{exc}", "Cost not calculated: %s", exc)
        return None
    if price is None:
        _warn_once(f"no-price:{model}", "Cost not calculated: no price configured for model %s", model)
    return price


def _warn_once(key: str, message: str, *args: object) -> None:
    if key not in _warned_models:
        _warned_models.add(key)
        logger.warning(message, *args)


def build_record(
    request_id: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    latency_ms: int,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Build the log record. Only these seven fields are ever written."""
    price = price_for(model)
    return {
        "ts": (now or datetime.now(UTC)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "request_id": request_id,
        "model": model,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "latency_ms": latency_ms,
        "cost_usd": estimate_cost(input_tokens, output_tokens, price) if price else None,
    }


def write_record(record: dict[str, Any], path: Path | None = None) -> bool:
    """Append one JSON line, creating the logs folder if needed. Returns False on failure."""
    target = path or log_path()
    line = json.dumps(record, ensure_ascii=False) + "\n"
    try:
        with _write_lock:
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("a", encoding="utf-8") as file:
                file.write(line)
    except OSError as exc:
        logger.warning("Usage log not written to %s: %s", target.name, type(exc).__name__)
        return False
    return True


def log_model_call(
    request_id: str,
    model: str,
    input_tokens: int,
    output_tokens: int,
    latency_ms: int,
    path: Path | None = None,
) -> dict[str, Any]:
    """Log one successful model call and return the record that was logged."""
    record = build_record(request_id, model, input_tokens, output_tokens, latency_ms)
    write_record(record, path)
    return record
