"""Tests for annual leave accrual (POL-HR-001: 1.5 days per month, max 18 per year).

Written before the implementation.
"""

import sys
from pathlib import Path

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
