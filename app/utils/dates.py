"""Date-related helper functions."""

from datetime import date
from typing import Optional


def days_until(target_date: Optional[date]) -> Optional[int]:
    """Return the number of days until a target date."""
    if target_date is None:
        return None
    return (target_date - date.today()).days
