"""Tests for annual leave accrual (POL-HR-001: 1.5 days per month, max 18 per year).

Written before the implementation.
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # import app/ from any directory

from app.leave import annual_accrual


def test_accrual_normal() -> None:
    assert annual_accrual(6) == 9.0


def test_accrual_capped() -> None:
    assert annual_accrual(14) == 18  # cap at 18


def test_accrual_zero() -> None:
    assert annual_accrual(0) == 0


def test_accrual_negative() -> None:  # must raise ValueError
    with pytest.raises(ValueError):
        annual_accrual(-1)


@pytest.mark.parametrize("months_worked", [6.5, "6", None, True, False, [6], float("nan")])
def test_accrual_invalid_type(months_worked: object) -> None:  # must raise TypeError
    with pytest.raises(TypeError, match="months_worked must be an int"):
        annual_accrual(months_worked)  # type: ignore[arg-type]  # wrong type on purpose


@pytest.mark.parametrize(
    ("months_worked", "expected_days"),
    [
        (1, 1.5),  # smallest positive value: 1.5 per month
        (11, 16.5),  # one month below the cap: not yet capped
        (12, 18.0),  # exactly reaches the cap
        (13, 18.0),  # first value past the cap
        (10**6, 18.0),  # very large value still capped
    ],
)
def test_accrual_cap_boundaries(months_worked: int, expected_days: float) -> None:
    assert annual_accrual(months_worked) == expected_days


def test_accrual_negative_error_names_value() -> None:
    with pytest.raises(ValueError, match="must not be negative, got -1"):
        annual_accrual(-1)


# F10 regression tests (docs/code_review_log.md): NumPy/pandas integers are accepted.
@pytest.mark.parametrize(
    ("months_worked", "expected_days"),
    [(np.int64(6), 9.0), (np.int32(20), 18.0), (np.uint8(0), 0.0), (pd.Series([4]).iloc[0], 6.0)],
)
def test_accrual_accepts_numpy_integers(months_worked: np.integer, expected_days: float) -> None:
    result = annual_accrual(months_worked)

    assert result == expected_days
    assert type(result) is float


def test_accrual_negative_numpy_integer_raises_value_error() -> None:
    with pytest.raises(ValueError, match="must not be negative, got -1"):
        annual_accrual(np.int64(-1))


@pytest.mark.parametrize("months_worked", [np.float64(6.0), np.True_])
def test_accrual_rejects_numpy_non_integers(months_worked: object) -> None:
    with pytest.raises(TypeError, match="months_worked must be an int"):
        annual_accrual(months_worked)  # type: ignore[arg-type]  # wrong type on purpose
