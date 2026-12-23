"""JSON schema for the Answer model, for use by the structured-output module.

The schema is generated from app.models.Answer with model_json_schema(), so the
Pydantic model stays the single source of truth. A copy is saved to
app/schemas/answer.schema.json for inspection and for tools that need a file.

Note: JSON schema cannot express every Answer rule (blank-string rejection,
"citations required unless abstained" and "abstained means low confidence" are
Python validators). Unknown fields are rejected (additionalProperties: false).
Always validate
model output with Answer.model_validate() / validate_answer_json() as well.

Regenerate the saved file after changing Answer:
    .venv\\Scripts\\python -m app.answer_schema
"""

from __future__ import annotations

import copy
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.models import Answer

SCHEMA_PATH = Path(__file__).resolve().parent / "schemas" / "answer.schema.json"


@lru_cache(maxsize=1)
def _cached_schema() -> dict[str, Any]:
    return Answer.model_json_schema()


def get_answer_schema() -> dict[str, Any]:
    """Return the Answer JSON schema (a fresh copy, safe for callers to modify)."""
    return copy.deepcopy(_cached_schema())


def schema_to_json(schema: dict[str, Any]) -> str:
    """Serialise a schema with stable formatting."""
    return json.dumps(schema, indent=2, sort_keys=True) + "\n"


def write_answer_schema(path: Path = SCHEMA_PATH) -> Path:
    """Write the Answer schema to a JSON file and return its path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(schema_to_json(get_answer_schema()), encoding="utf-8")
    return path


def load_answer_schema(path: Path = SCHEMA_PATH) -> dict[str, Any]:
    """Load the saved schema file."""
    result: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return result


def validate_answer_json(raw: str) -> Answer:
    """Parse and fully validate model output (JSON text) as an Answer.

    Raises pydantic.ValidationError if the JSON is malformed or breaks any rule.
    """
    return Answer.model_validate_json(raw)


if __name__ == "__main__":
    print(f"Wrote {write_answer_schema()}")
