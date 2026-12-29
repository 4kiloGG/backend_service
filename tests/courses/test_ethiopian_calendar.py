from datetime import date

import pytest

from utils.ethiopian_calendar import ethiopian_year, normalize_year_of_study, student_batch_year, year_of_study


@pytest.mark.parametrize(
    "day, expected",
    [
        (date(2026, 12, 20), 2019),
        (date(2026, 9, 10), 2018),  # last day of 2018 E.C.
        (date(2026, 9, 11), 2019),  # Meskerem 1, 2019 (2027 is not a leap year)
        (date(2027, 9, 11), 2019),  # 2028 is a leap year, so the new year moves to 12 September
        (date(2027, 9, 12), 2020),
        (date(2027, 1, 1), 2019),
    ],
)
def test_ethiopian_year(day, expected):
    assert ethiopian_year(day) == expected


@pytest.mark.parametrize(
    "value, expected",
    [
        (1, 1),
        ("4", 4),
        ("5th", 5),
        ("1st", 1),
        ("2nd", 2),
        ("3rd", 3),
        ("freshman", 1),
        ("Senior", 4),
        ("graduate", None),
        ("", None),
        (None, None),
        ("8", None),
        ("0", None),
        ("abc", None),
    ],
)
def test_normalize_year_of_study(value, expected):
    assert normalize_year_of_study(value) == expected


def test_year_of_study_counts_from_the_batch_year():
    assert year_of_study(2016, 2019) == 4
    assert year_of_study(2019, 2019) == 1


@pytest.mark.parametrize(
    "student, expected",
    [
        ({"batch_year": 2016, "academic_year": "1"}, 2016),  # stored batch wins
        ({"batch_year": None, "academic_year": "senior"}, 2016),  # 4th year in 2019
        ({"academic_year": "1st"}, 2019),
        ({"academic_year": "graduate"}, None),
        ({}, None),
    ],
)
def test_student_batch_year(student, expected):
    assert student_batch_year(student, 2019) == expected
