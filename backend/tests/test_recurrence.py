from datetime import date

import pytest
from pydantic import ValidationError

from app.schemas.task import RecurrenceRule
from app.services.recurrence import (
    compute_first_occurrence,
    compute_next_occurrence,
    format_recurrence_label,
    normalize_recurrence_rule,
)


def test_recurrence_rule_validation():
    # Weekdays deduplicated and sorted
    rule = RecurrenceRule(frequency="weekly", weekdays=[4, 0, 4, 2])
    assert rule.weekdays == [0, 2, 4]

    # Invalid weekday
    with pytest.raises(ValidationError):
        RecurrenceRule(frequency="weekly", weekdays=[7])

    with pytest.raises(ValidationError):
        RecurrenceRule(frequency="weekly", weekdays=[-1])

    # Invalid ordinal
    with pytest.raises(ValidationError):
        RecurrenceRule(frequency="monthly", ordinal=5, ordinal_weekday=0)

    # Valid ordinals: 1, 2, 3, 4, -1
    for ord_val in (1, 2, 3, 4, -1):
        r = RecurrenceRule(frequency="monthly", ordinal=ord_val, ordinal_weekday=0)
        assert r.ordinal == ord_val

    # Interval bounds
    with pytest.raises(ValidationError):
        RecurrenceRule(frequency="daily", interval=0)
    with pytest.raises(ValidationError):
        RecurrenceRule(frequency="daily", interval=366)


def test_normalize_recurrence_rule():
    # Weekly without weekdays -> anchor weekday
    anchor = date(2026, 12, 3)  # Thursday = 3
    r_weekly = normalize_recurrence_rule(RecurrenceRule(frequency="weekly"), anchor)
    assert r_weekly.weekdays == [3]
    assert r_weekly.label == "Ogni giovedì"

    # Monthly without day_of_month or ordinal -> anchor day
    r_monthly = normalize_recurrence_rule(RecurrenceRule(frequency="monthly"), anchor)
    assert r_monthly.day_of_month == 3
    assert r_monthly.label == "Ogni 3 del mese"

    # Yearly without month/day -> anchor month & day
    r_yearly = normalize_recurrence_rule(RecurrenceRule(frequency="yearly"), anchor)
    assert r_yearly.month_of_year == 12
    assert r_yearly.day_of_month == 3
    assert r_yearly.label == "Ogni 3 dicembre"


def test_format_recurrence_label():
    assert format_recurrence_label(RecurrenceRule(frequency="daily")) == "Ogni giorno"
    assert format_recurrence_label(RecurrenceRule(frequency="daily", interval=3)) == "Ogni 3 giorni"
    assert format_recurrence_label(RecurrenceRule(frequency="weekdays")) == "Giorni feriali"
    assert format_recurrence_label(RecurrenceRule(frequency="weekends")) == "Ogni weekend"
    assert (
        format_recurrence_label(RecurrenceRule(frequency="weekly", weekdays=[0]))
        == "Ogni lunedì"
    )
    assert (
        format_recurrence_label(RecurrenceRule(frequency="weekly", weekdays=[0, 3]))
        == "Ogni lunedì e giovedì"
    )
    assert (
        format_recurrence_label(RecurrenceRule(frequency="weekly", interval=2))
        == "Ogni 2 settimane"
    )
    assert (
        format_recurrence_label(RecurrenceRule(frequency="weekly", interval=2, weekdays=[0]))
        == "Ogni 2 settimane"
    )
    assert format_recurrence_label(RecurrenceRule(frequency="monthly")) == "Ogni mese"
    assert (
        format_recurrence_label(RecurrenceRule(frequency="monthly", day_of_month=15))
        == "Ogni 15 del mese"
    )
    assert (
        format_recurrence_label(
            RecurrenceRule(frequency="monthly", ordinal=1, ordinal_weekday=0)
        )
        == "Ogni primo lunedì del mese"
    )
    assert (
        format_recurrence_label(
            RecurrenceRule(frequency="monthly", ordinal=-1, ordinal_weekday=4)
        )
        == "Ogni ultimo venerdì del mese"
    )
    assert (
        format_recurrence_label(RecurrenceRule(frequency="monthly", ordinal=-1))
        == "Ogni ultimo giorno del mese"
    )
    assert format_recurrence_label(RecurrenceRule(frequency="yearly")) == "Ogni anno"
    assert (
        format_recurrence_label(
            RecurrenceRule(frequency="yearly", month_of_year=3, day_of_month=15)
        )
        == "Ogni 15 marzo"
    )
    assert (
        format_recurrence_label(
            RecurrenceRule(
                frequency="daily",
                end_date=date(2026, 12, 31),
                max_occurrences=10,
            )
        )
        == "Ogni giorno fino al 31/12/2026 (max 10 volte)"
    )


def test_compute_first_occurrence():
    # Daily -> same day
    assert compute_first_occurrence(
        RecurrenceRule(frequency="daily"), date(2026, 12, 3)
    ) == date(2026, 12, 3)

    # Weekdays on Saturday -> Monday
    assert compute_first_occurrence(
        RecurrenceRule(frequency="weekdays"), date(2026, 12, 5)  # Saturday
    ) == date(2026, 12, 7)

    # Weekends on Thursday -> Saturday
    assert compute_first_occurrence(
        RecurrenceRule(frequency="weekends"), date(2026, 12, 3)  # Thursday
    ) == date(2026, 12, 5)

    # Weekly Mon/Thu from Tuesday -> Thursday
    assert compute_first_occurrence(
        RecurrenceRule(frequency="weekly", weekdays=[0, 3]), date(2026, 12, 1)  # Tuesday
    ) == date(2026, 12, 3)

    # Monthly 15th from Dec 20 -> Jan 15
    assert compute_first_occurrence(
        RecurrenceRule(frequency="monthly", day_of_month=15), date(2026, 12, 20)
    ) == date(2027, 1, 15)

    # End date before first match -> None
    assert (
        compute_first_occurrence(
            RecurrenceRule(frequency="weekdays", end_date=date(2026, 12, 6)),
            date(2026, 12, 5),  # Saturday -> next weekday is Dec 7
        )
        is None
    )


def test_compute_next_occurrence():
    # Daily
    assert compute_next_occurrence(
        RecurrenceRule(frequency="daily", interval=3), date(2026, 12, 3)
    ) == date(2026, 12, 6)

    # Weekdays: Friday -> Monday
    assert compute_next_occurrence(
        RecurrenceRule(frequency="weekdays"), date(2026, 12, 4)  # Friday
    ) == date(2026, 12, 7)

    # Weekends: Saturday -> Sunday, Sunday -> Saturday
    assert compute_next_occurrence(
        RecurrenceRule(frequency="weekends"), date(2026, 12, 5)  # Saturday
    ) == date(2026, 12, 6)
    assert compute_next_occurrence(
        RecurrenceRule(frequency="weekends"), date(2026, 12, 6)  # Sunday
    ) == date(2026, 12, 12)

    # Weekly with interval=2, Mon & Thu:
    # Completed on Mon Dec 7 -> Thu Dec 10 (same week)
    assert compute_next_occurrence(
        RecurrenceRule(frequency="weekly", interval=2, weekdays=[0, 3]),
        date(2026, 12, 7),  # Monday
    ) == date(2026, 12, 10)
    # Completed on Thu Dec 10 -> wraps past Sunday + 2 weeks -> Mon Dec 21
    assert compute_next_occurrence(
        RecurrenceRule(frequency="weekly", interval=2, weekdays=[0, 3]),
        date(2026, 12, 10),  # Thursday
    ) == date(2026, 12, 21)

    # Monthly day_of_month=31 in Jan -> Feb 28 (non-leap) or Feb 29 (leap)
    assert compute_next_occurrence(
        RecurrenceRule(frequency="monthly", day_of_month=31),
        date(2026, 1, 31),
    ) == date(2026, 2, 28)
    assert compute_next_occurrence(
        RecurrenceRule(frequency="monthly", day_of_month=31),
        date(2024, 1, 31),
    ) == date(2024, 2, 29)

    # Monthly ordinal: 1st Monday
    assert compute_next_occurrence(
        RecurrenceRule(frequency="monthly", ordinal=1, ordinal_weekday=0),
        date(2026, 12, 7),  # 1st Monday of Dec 2026
    ) == date(2027, 1, 4)  # 1st Monday of Jan 2027

    # Monthly ordinal=-1 (last day of month)
    assert compute_next_occurrence(
        RecurrenceRule(frequency="monthly", ordinal=-1),
        date(2026, 1, 31),
    ) == date(2026, 2, 28)

    # Monthly ordinal=-1, weekday=4 (last Friday)
    assert compute_next_occurrence(
        RecurrenceRule(frequency="monthly", ordinal=-1, ordinal_weekday=4),
        date(2026, 11, 27),
    ) == date(2026, 12, 25)

    # Yearly Feb 29 -> non-leap year Feb 28
    assert compute_next_occurrence(
        RecurrenceRule(frequency="yearly", month_of_year=2, day_of_month=29),
        date(2024, 2, 29),
    ) == date(2025, 2, 28)

    # Max occurrences reached -> None
    assert (
        compute_next_occurrence(
            RecurrenceRule(frequency="daily", max_occurrences=3),
            date(2026, 12, 3),
            current_occurrence_index=3,
        )
        is None
    )

    # End date exceeded -> None
    assert (
        compute_next_occurrence(
            RecurrenceRule(frequency="daily", end_date=date(2026, 12, 3)),
            date(2026, 12, 3),
        )
        is None
    )
