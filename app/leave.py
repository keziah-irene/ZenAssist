"""Annual leave calculations based on the Leave Policy (POL-HR-001)."""

DAYS_PER_MONTH = 1.5
ANNUAL_CAP_DAYS = 18.0


def annual_accrual(months_worked: int) -> float:
    """Return annual leave days earned: 1.5 per month worked, capped at 18 per year.

    Raises TypeError if months_worked is not an int (bool is rejected too).
    Raises ValueError if months_worked is negative.
    """
    if isinstance(months_worked, bool) or not isinstance(months_worked, int):
        raise TypeError(f"months_worked must be an int, got {type(months_worked).__name__}")
    if months_worked < 0:
        raise ValueError(f"months_worked must not be negative, got {months_worked}")
    return min(months_worked * DAYS_PER_MONTH, ANNUAL_CAP_DAYS)
