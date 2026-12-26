"""Ethiopian-calendar year, batch and year-of-study helpers (see GLOSSARY.md: Batch, Year of Study)."""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any, Optional

MIN_YEAR_OF_STUDY = 1
MAX_YEAR_OF_STUDY = 7
MIN_EC_YEAR = 1990
MAX_EC_YEAR = 2200

# Old profile labels, kept until every profile stores a number.
_LEGACY_YEAR_WORDS = {"freshman": 1, "sophomore": 2, "junior": 3, "senior": 4}


def _is_gregorian_leap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def ethiopian_year(day: date) -> int:
    """Return the Ethiopian-calendar year that contains the given Gregorian date.

    The Ethiopian new year (Meskerem 1) falls on 11 September, or on 12 September
    when the following Gregorian year is a leap year.
    """
    new_year_day = 12 if _is_gregorian_leap(day.year + 1) else 11
    if (day.month, day.day) >= (9, new_year_day):
        return day.year - 7
    return day.year - 8


def ethiopian_to_gregorian(ec_year: int, month: int, day: int) -> date:
    """Gregorian date of an Ethiopian date (months 1-12 have 30 days, 13 = Pagume).

    Meskerem 1 of E.C. year ``ec_year`` is 11 September of Gregorian ``ec_year + 7``,
    or 12 September when the following Gregorian year is a leap year.
    """
    gregorian_year = ec_year + 7
    new_year = date(gregorian_year, 9, 12 if _is_gregorian_leap(gregorian_year + 1) else 11)
    return new_year + timedelta(days=(month - 1) * 30 + (day - 1))


def normalize_year_of_study(value: Any) -> Optional[int]:
    """Read a student's year of study as a number from 1 to 7, or None when unknown.

    Accepts numbers ("4", 4), ordinals ("4th") and the old word labels ("senior").
    "graduate" and anything else unrecognised return None.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        number = value
    else:
        text = str(value).strip().lower()
        if text in _LEGACY_YEAR_WORDS:
            return _LEGACY_YEAR_WORDS[text]
        match = re.fullmatch(r"(\d+)(st|nd|rd|th)?", text)
        if not match:
            return None
        number = int(match.group(1))
    if MIN_YEAR_OF_STUDY <= number <= MAX_YEAR_OF_STUDY:
        return number
    return None


def year_of_study(batch_year: int, current_ec_year: int) -> int:
    """Year of study of a batch in the given E.C. year: Batch 2016 is in year 4 in 2019."""
    return current_ec_year - batch_year + 1


def student_batch_year(student: dict, current_ec_year: int) -> Optional[int]:
    """The student's batch: the stored `batch_year`, or, until every profile has one,
    the batch implied by the year of study on their profile (`academic_year`)."""
    stored = student.get("batch_year")
    if isinstance(stored, int) and not isinstance(stored, bool):
        return stored
    year = normalize_year_of_study(student.get("academic_year"))
    if year is None:
        return None
    return current_ec_year - year + 1


def student_year_of_study(student: dict, current_ec_year: int) -> Optional[int]:
    """Computed year of study (current E.C. year - batch_year + 1), or None when unknown."""
    batch = student_batch_year(student, current_ec_year)
    if batch is None:
        return None
    return year_of_study(batch, current_ec_year)
