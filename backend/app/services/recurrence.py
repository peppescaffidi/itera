import calendar
from datetime import date, timedelta

from app.schemas.task import RecurrenceRule

_WEEKDAY_NAMES = [
    "lunedì",
    "martedì",
    "mercoledì",
    "giovedì",
    "venerdì",
    "sabato",
    "domenica",
]

_MONTH_NAMES = [
    "",
    "gennaio",
    "febbraio",
    "marzo",
    "aprile",
    "maggio",
    "giugno",
    "luglio",
    "agosto",
    "settembre",
    "ottobre",
    "novembre",
    "dicembre",
]

_ORDINAL_NAMES = {
    1: "primo",
    2: "secondo",
    3: "terzo",
    4: "quarto",
    -1: "ultimo",
}


def _join_italian_list(items: list[str]) -> str:
    if len(items) == 1:
        return items[0]
    return f"{', '.join(items[:-1])} e {items[-1]}"


def format_recurrence_label(rule: RecurrenceRule) -> str:
    """Format a RecurrenceRule into a concise, human-readable Italian label."""
    freq = rule.frequency
    interval = rule.interval

    if freq == "daily":
        base = "Ogni giorno" if interval == 1 else f"Ogni {interval} giorni"
    elif freq == "weekdays":
        base = "Giorni feriali"
    elif freq == "weekends":
        base = "Ogni weekend"
    elif freq == "weekly":
        if interval == 1:
            if rule.weekdays:
                day_names = [_WEEKDAY_NAMES[d] for d in rule.weekdays]
                base = f"Ogni {_join_italian_list(day_names)}"
            else:
                base = "Ogni settimana"
        else:
            base = f"Ogni {interval} settimane"
            if rule.weekdays and len(rule.weekdays) > 1:
                day_names = [_WEEKDAY_NAMES[d] for d in rule.weekdays]
                base = f"{base} ({_join_italian_list(day_names)})"
    elif freq == "monthly":
        if rule.ordinal is not None:
            ord_name = _ORDINAL_NAMES.get(rule.ordinal, str(rule.ordinal))
            if rule.ordinal_weekday is not None:
                wd_name = _WEEKDAY_NAMES[rule.ordinal_weekday]
                base = f"Ogni {ord_name} {wd_name} del mese"
            else:
                base = f"Ogni {ord_name} giorno del mese"
        elif rule.day_of_month is not None:
            if interval == 1:
                base = f"Ogni {rule.day_of_month} del mese"
            else:
                base = f"Ogni {interval} mesi il {rule.day_of_month}"
        else:
            base = "Ogni mese" if interval == 1 else f"Ogni {interval} mesi"
    elif freq == "yearly":
        if rule.month_of_year is not None and rule.day_of_month is not None:
            month_name = _MONTH_NAMES[rule.month_of_year]
            if interval == 1:
                base = f"Ogni {rule.day_of_month} {month_name}"
            else:
                base = f"Ogni {interval} anni il {rule.day_of_month} {month_name}"
        else:
            base = "Ogni anno" if interval == 1 else f"Ogni {interval} anni"
    else:
        base = freq

    if rule.end_date is not None:
        base += f" fino al {rule.end_date.strftime('%d/%m/%Y')}"
    if rule.max_occurrences is not None:
        unit = "volta" if rule.max_occurrences == 1 else "volte"
        base += f" (max {rule.max_occurrences} {unit})"

    return base


def normalize_recurrence_rule(rule: RecurrenceRule, anchor_date: date) -> RecurrenceRule:
    """Fill implicit anchor fields on a RecurrenceRule and regenerate its canonical label."""
    updates: dict = {}

    if rule.frequency == "weekly" and not rule.weekdays:
        updates["weekdays"] = [anchor_date.weekday()]
    elif rule.frequency == "monthly" and not rule.day_of_month and rule.ordinal is None:
        updates["day_of_month"] = anchor_date.day
    elif rule.frequency == "yearly" and (not rule.day_of_month or not rule.month_of_year):
        updates["month_of_year"] = rule.month_of_year or anchor_date.month
        updates["day_of_month"] = rule.day_of_month or anchor_date.day

    normalized = rule.model_copy(update=updates) if updates else rule.model_copy()
    return normalized.model_copy(update={"label": format_recurrence_label(normalized)})


def _add_months(year: int, month: int, delta_months: int) -> tuple[int, int]:
    total = (year * 12 + (month - 1)) + delta_months
    return total // 12, (total % 12) + 1


def _monthly_date(year: int, month: int, rule: RecurrenceRule, fallback_day: int) -> date:
    last_day = calendar.monthrange(year, month)[1]
    if rule.ordinal is not None:
        if rule.ordinal_weekday is not None:
            matches = [
                date(year, month, day)
                for day in range(1, last_day + 1)
                if date(year, month, day).weekday() == rule.ordinal_weekday
            ]
            if rule.ordinal == -1:
                return matches[-1]
            idx = min(rule.ordinal - 1, len(matches) - 1)
            return matches[idx]
        if rule.ordinal == -1:
            return date(year, month, last_day)
        return date(year, month, min(rule.ordinal, last_day))

    day = min(rule.day_of_month or fallback_day, last_day)
    return date(year, month, day)


def _yearly_date(year: int, month: int, day: int) -> date:
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day, last_day))


def _clamp_end_date(candidate: date, rule: RecurrenceRule) -> date | None:
    if rule.end_date is not None and candidate > rule.end_date:
        return None
    return candidate


def compute_first_occurrence(rule: RecurrenceRule, reference_date: date) -> date | None:
    """Return the first date >= reference_date matching the rule, or None if past end_date."""
    freq = rule.frequency

    if freq == "daily":
        candidate = reference_date
    elif freq == "weekdays":
        candidate = reference_date
        while candidate.weekday() >= 5:
            candidate += timedelta(days=1)
    elif freq == "weekends":
        candidate = reference_date
        while candidate.weekday() < 5:
            candidate += timedelta(days=1)
    elif freq == "weekly":
        target_weekdays = set(rule.weekdays) if rule.weekdays else {reference_date.weekday()}
        candidate = reference_date
        for offset in range(7):
            d = reference_date + timedelta(days=offset)
            if d.weekday() in target_weekdays:
                candidate = d
                break
    elif freq == "monthly":
        candidate = _monthly_date(
            reference_date.year, reference_date.month, rule, reference_date.day
        )
        if candidate < reference_date:
            ny, nm = _add_months(reference_date.year, reference_date.month, 1)
            candidate = _monthly_date(ny, nm, rule, reference_date.day)
    elif freq == "yearly":
        month = rule.month_of_year or reference_date.month
        day = rule.day_of_month or reference_date.day
        candidate = _yearly_date(reference_date.year, month, day)
        if candidate < reference_date:
            candidate = _yearly_date(reference_date.year + 1, month, day)
    else:
        candidate = reference_date

    return _clamp_end_date(candidate, rule)


def compute_next_occurrence(
    rule: RecurrenceRule,
    today: date,
    current_occurrence_index: int = 1,
) -> date | None:
    """Compute the next occurrence strictly > today from the current day (not overdue due_date)."""
    if rule.max_occurrences is not None and current_occurrence_index >= rule.max_occurrences:
        return None

    freq = rule.frequency

    if freq == "daily":
        next_date = today + timedelta(days=rule.interval)
    elif freq == "weekdays":
        next_date = today + timedelta(days=1)
        while next_date.weekday() >= 5:
            next_date += timedelta(days=1)
    elif freq == "weekends":
        next_date = today + timedelta(days=1)
        while next_date.weekday() < 5:
            next_date += timedelta(days=1)
    elif freq == "weekly":
        target_weekdays = sorted(set(rule.weekdays)) if rule.weekdays else [today.weekday()]
        today_wd = today.weekday()
        same_week_matches = [wd for wd in target_weekdays if wd > today_wd]
        if same_week_matches:
            next_date = today + timedelta(days=same_week_matches[0] - today_wd)
        else:
            current_week_monday = today - timedelta(days=today_wd)
            target_week_monday = current_week_monday + timedelta(weeks=rule.interval)
            next_date = target_week_monday + timedelta(days=target_weekdays[0])
    elif freq == "monthly":
        candidate_this_month = _monthly_date(today.year, today.month, rule, today.day)
        if rule.interval == 1 and candidate_this_month > today:
            next_date = candidate_this_month
        else:
            ny, nm = _add_months(today.year, today.month, rule.interval)
            next_date = _monthly_date(ny, nm, rule, today.day)
    elif freq == "yearly":
        month = rule.month_of_year or today.month
        day = rule.day_of_month or today.day
        candidate_this_year = _yearly_date(today.year, month, day)
        if rule.interval == 1 and candidate_this_year > today:
            next_date = candidate_this_year
        else:
            next_date = _yearly_date(today.year + rule.interval, month, day)
    else:
        return None

    return _clamp_end_date(next_date, rule)
