"""Annual leave calculations based on the Leave Policy (POL-HR-001)."""

import operator
from typing import SupportsIndex

DAYS_PER_MONTH = 1.5
ANNUAL_CAP_DAYS = 18.0


def annual_accrual(months_worked: SupportsIndex) -> float:
    """Return annual leave days earned: 1.5 per month worked, capped at 18 per year.

    Any integer type is accepted, including NumPy/pandas integers (e.g. numpy.int64).
    Raises TypeError if months_worked is not an integer (bool is rejected too).
    Raises ValueError if months_worked is negative.
    """
    type_error = TypeError(f"months_worked must be an int, got {type(months_worked).__name__}")
    if isinstance(months_worked, bool):
        raise type_error
    try:
        months = operator.index(months_worked)  # int, or an integer type such as numpy.int64
    except TypeError:
        raise type_error from None
    if months < 0:
        raise ValueError(f"months_worked must not be negative, got {months}")
    return min(months * DAYS_PER_MONTH, ANNUAL_CAP_DAYS)
