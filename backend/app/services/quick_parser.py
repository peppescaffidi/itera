import calendar
import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.core.config import settings
from app.models.task import TaskStatus
from app.schemas.task import RecurrenceRule
from app.services.recurrence import compute_first_occurrence, normalize_recurrence_rule

ITALIAN_WEEKDAYS: dict[str, int] = {
    "lunedì": 0,
    "lunedi": 0,
    "martedì": 1,
    "martedi": 1,
    "mercoledì": 2,
    "mercoledi": 2,
    "giovedì": 3,
    "giovedi": 3,
    "venerdì": 4,
    "venerdi": 4,
    "sabato": 5,
    "domenica": 6,
}

ITALIAN_MONTHS: dict[str, int] = {
    "gen": 1,
    "gennaio": 1,
    "feb": 2,
    "febbraio": 2,
    "mar": 3,
    "marzo": 3,
    "apr": 4,
    "aprile": 4,
    "mag": 5,
    "maggio": 5,
    "giu": 6,
    "giugno": 6,
    "lug": 7,
    "luglio": 7,
    "ago": 8,
    "agosto": 8,
    "set": 9,
    "settembre": 9,
    "ott": 10,
    "ottobre": 10,
    "nov": 11,
    "novembre": 11,
    "dic": 12,
    "dicembre": 12,
}

# Matches #Area, #Project, #Area/Project, #Area/"Multi Word", #"Multi Word"/"Sub Project"
_HASH_SEGMENT = r'(?:"[^"]+"|[^\s/]+)'
_HASH_PATTERN = re.compile(rf"(?<!\S)#({_HASH_SEGMENT}(?:/{_HASH_SEGMENT})?)")

_PRIORITY_BANG_PATTERN = re.compile(r"(?<!\S)!!([1-4])?(?!\S)")
_PRIORITY_P_PATTERN = re.compile(r"(?<!\S)[pP]([1-4])(?!\S)")

_DURATION_PATTERN = re.compile(
    r"(?<!\S)~(?:(\d+(?:[.,]\d+)?)h(?:(\d+)m)?|(\d+)m)(?!\S)",
    re.IGNORECASE,
)

_STATUS_PATTERN = re.compile(r"(?<!\S)@(attesa|waiting|someday|forse)(?!\S)", re.IGNORECASE)
_RESERVED_STATUS_TOKENS = frozenset({"attesa", "waiting", "someday", "forse"})
_AT_SEGMENT = r'(?:"[^"]+"|\S+)'
_AT_PATTERN = re.compile(rf"(?<!\S)@({_AT_SEGMENT})")

_TIME_ALLE_PATTERN = re.compile(r"(?<!\S)alle\s+(\d{1,2})(?::(\d{2}))?(?!\S)", re.IGNORECASE)
_TIME_BARE_PATTERN = re.compile(r"(?<!\S)([01]?\d|2[0-3]):([0-5]\d)(?!\S)")

_DATE_ISO_PATTERN = re.compile(r"(?<!\S)(\d{4})-(\d{2})-(\d{2})(?!\S)")
_DATE_SLASH_PATTERN = re.compile(r"(?<!\S)(\d{1,2})/(\d{1,2})(?:/(\d{4}))?(?!\S)")
_DATE_TRA_PATTERN = re.compile(r"(?<!\S)tra\s+(\d+)\s+giorn[oi](?!\S)", re.IGNORECASE)
_MONTH_NAMES_REGEX = "|".join(sorted(ITALIAN_MONTHS.keys(), key=len, reverse=True))
_DATE_MONTH_PATTERN = re.compile(
    rf"(?<!\S)(\d{{1,2}})\s+({_MONTH_NAMES_REGEX})(?!\S)",
    re.IGNORECASE,
)
_WEEKDAY_NAMES_REGEX = "|".join(sorted(ITALIAN_WEEKDAYS.keys(), key=len, reverse=True))
_DATE_WEEKDAY_PATTERN = re.compile(rf"(?<!\S)({_WEEKDAY_NAMES_REGEX})(?!\S)", re.IGNORECASE)
_DATE_RELATIVE_PATTERN = re.compile(r"(?<!\S)(oggi|domani|dopodomani)(?!\S)", re.IGNORECASE)

_RECURRENCE_WEEKDAYS: dict[str, int] = {
    **ITALIAN_WEEKDAYS,
    "lun": 0,
    "mar": 1,
    "mer": 2,
    "gio": 3,
    "ven": 4,
    "sab": 5,
    "dom": 6,
}
_REC_WEEKDAY_REGEX = "|".join(sorted(_RECURRENCE_WEEKDAYS.keys(), key=len, reverse=True))
_REC_WEEKDAY_TOKEN_PATTERN = re.compile(rf"\b({_REC_WEEKDAY_REGEX})\b", re.IGNORECASE)

_ORDINAL_MAP: dict[str, int] = {
    "primo": 1,
    "1°": 1,
    "1": 1,
    "secondo": 2,
    "2°": 2,
    "2": 2,
    "terzo": 3,
    "3°": 3,
    "3": 3,
    "quarto": 4,
    "4°": 4,
    "4": 4,
    "ultimo": -1,
}
_ORDINAL_REGEX = "|".join(sorted(_ORDINAL_MAP.keys(), key=len, reverse=True))

_REC_ORDINAL_WEEKDAY_PATTERN = re.compile(
    rf"(?<!\S)ogni\s+({_ORDINAL_REGEX})\s+({_REC_WEEKDAY_REGEX})\s+del\s+mese(?!\S)",
    re.IGNORECASE,
)
_REC_LAST_DAY_MONTH_PATTERN = re.compile(
    r"(?<!\S)ogni\s+ultimo\s+giorno\s+del\s+mese(?!\S)",
    re.IGNORECASE,
)
_REC_DAY_OF_MONTH_PATTERN = re.compile(
    r"(?<!\S)ogni\s+(\d{1,2})\s+del\s+mese(?!\S)",
    re.IGNORECASE,
)
_REC_YEAR_DATE_PATTERN = re.compile(
    rf"(?<!\S)ogni\s+(\d{{1,2}})\s+({_MONTH_NAMES_REGEX})(?!\S)",
    re.IGNORECASE,
)
_REC_WEEKDAYS_LIST_PATTERN = re.compile(
    rf"(?<!\S)ogni\s+((?:{_REC_WEEKDAY_REGEX})(?:(?:\s*,\s*|\s+e\s+)(?:{_REC_WEEKDAY_REGEX}))*)(?!\S)",
    re.IGNORECASE,
)
_REC_WEEKDAYS_FREQ_PATTERN = re.compile(
    r"(?<!\S)(?:ogni\s+giorno\s+feriale|tutti\s+(?:i\s+)?giorni\s+feriali|nei\s+giorni\s+feriali|ogni\s+feriale)(?!\S)",
    re.IGNORECASE,
)
_REC_WEEKENDS_FREQ_PATTERN = re.compile(
    r"(?<!\S)(?:ogni\s+weekend|ogni\s+fine\s+settimana|tutti\s+i\s+weekend)(?!\S)",
    re.IGNORECASE,
)
_REC_DAILY_PATTERN = re.compile(
    r"(?<!\S)(?:ogni\s+giorno|tutti\s+i\s+giorni)(?!\S)",
    re.IGNORECASE,
)
_REC_INTERVAL_PATTERN = re.compile(
    r"(?<!\S)ogni\s+(\d+)\s+(giorn[oi]|settiman[ae]|mes[ei]|ann[oi])(?!\S)",
    re.IGNORECASE,
)
_REC_SIMPLE_UNIT_PATTERN = re.compile(
    r"(?<!\S)ogni\s+(settimana|mese|anno)(?!\S)",
    re.IGNORECASE,
)
_REC_MAX_OCCURRENCES_PATTERN = re.compile(
    r"(?<!\S)(?:per|max)\s+(\d+)\s+volt[ae](?!\S)",
    re.IGNORECASE,
)
_REC_END_DATE_PATTERN = re.compile(
    rf"(?<!\S)fino\s+al\s+(\d{{4}}-\d{{2}}-\d{{2}}|\d{{1,2}}/\d{{1,2}}(?:/\d{{4}})?|\d{{1,2}}\s+(?:{_MONTH_NAMES_REGEX})(?:\s+\d{{4}})?)(?!\S)",
    re.IGNORECASE,
)
_DATE_MONTH_OPT_YEAR_PATTERN = re.compile(
    rf"(\d{{1,2}})\s+({_MONTH_NAMES_REGEX})(?:\s+(\d{{4}}))?",
    re.IGNORECASE,
)

_UNIT_TO_FREQ: dict[str, str] = {
    "giorno": "daily",
    "giorni": "daily",
    "settimana": "weekly",
    "settimane": "weekly",
    "mese": "monthly",
    "mesi": "monthly",
    "anno": "yearly",
    "anni": "yearly",
}


@dataclass(frozen=True)
class AreaRef:
    id: uuid.UUID
    name: str
    slug: str


@dataclass(frozen=True)
class ProjectRef:
    id: uuid.UUID
    name: str
    area_id: uuid.UUID
    parent_id: uuid.UUID | None = None


@dataclass(frozen=True)
class PlaceRef:
    id: uuid.UUID
    name: str
    slug: str
    monogram: str
    area_id: uuid.UUID | None = None


@dataclass
class ParsedTask:
    title: str
    priority: int = 4
    due_date: date | None = None
    due_time: time | None = None
    estimated_minutes: int | None = None
    status: str = TaskStatus.INBOX.value
    area_id: uuid.UUID | None = None
    area_name: str | None = None
    project_id: uuid.UUID | None = None
    project_name: str | None = None
    place_id: uuid.UUID | None = None
    place_name: str | None = None
    place_monogram: str | None = None
    recurrence_rule: RecurrenceRule | None = None
    warnings: list[str] = field(default_factory=list)


def _normalize_name(value: str) -> str:
    """Normalize area/project names for forgiving case/separator matching."""
    cleaned = value.strip().strip('"').strip("'").lower()
    return re.sub(r"[-_]+", " ", cleaned)


def _rollover_date(day: int, month: int, ref: date) -> date | None:
    """Build a date in ref.year, rolling to ref.year + 1 if strictly before ref."""
    try:
        candidate = date(ref.year, month, day)
    except ValueError:
        return None
    if candidate < ref:
        try:
            candidate = date(ref.year + 1, month, day)
        except ValueError:
            return None
    return candidate


class QuickAddParser:
    """Deterministic Todoist-style inline parser for Italian GTD quick capture."""

    def __init__(
        self,
        areas: list[AreaRef],
        projects: list[ProjectRef],
        reference_date: date | None = None,
        places: Sequence[PlaceRef] = (),
    ) -> None:
        self.areas = areas
        self.projects = projects
        self.places = list(places)
        self.reference_date = reference_date or datetime.now(ZoneInfo(settings.app_timezone)).date()
        self._areas_by_id = {area.id: area for area in areas}
        self._projects_by_id = {project.id: project for project in projects}
        self._hash_targets = self._build_hash_targets()

    def _build_hash_targets(
        self,
    ) -> list[tuple[re.Pattern[str], uuid.UUID | None, str | None, uuid.UUID | None, str | None]]:
        """Build longest-first compiled patterns for known Area/Project/Subproject targets."""
        raw_targets: list[
            tuple[int, int, str, uuid.UUID | None, str | None, uuid.UUID | None, str | None]
        ] = []

        def _add(
            key: str,
            precedence: int,
            area_id: uuid.UUID | None,
            area_name: str | None,
            project_id: uuid.UUID | None,
            project_name: str | None,
        ) -> None:
            norm = _normalize_name(key)
            if not norm:
                return
            raw_targets.append(
                (len(norm), precedence, norm, area_id, area_name, project_id, project_name)
            )

        for project in self.projects:
            area = self._areas_by_id.get(project.area_id)
            area_name = area.name if area else None
            if area is not None:
                _add(f"{area.name}/{project.name}", 0, area.id, area.name, project.id, project.name)
                _add(f"{area.slug}/{project.name}", 0, area.id, area.name, project.id, project.name)
            if project.parent_id is not None:
                parent = self._projects_by_id.get(project.parent_id)
                if parent is not None:
                    _add(
                        f"{parent.name}/{project.name}",
                        1,
                        project.area_id,
                        area_name,
                        project.id,
                        project.name,
                    )

        for area in self.areas:
            _add(area.name, 2, area.id, area.name, None, None)
            _add(area.slug, 2, area.id, area.name, None, None)

        for project in self.projects:
            area = self._areas_by_id.get(project.area_id)
            _add(
                project.name,
                3,
                project.area_id,
                area.name if area else None,
                project.id,
                project.name,
            )

        raw_targets.sort(key=lambda item: (-item[0], item[1]))
        seen: set[str] = set()
        compiled: list[
            tuple[re.Pattern[str], uuid.UUID | None, str | None, uuid.UUID | None, str | None]
        ] = []
        for _, _, norm, area_id, area_name, project_id, project_name in raw_targets:
            if norm in seen:
                continue
            seen.add(norm)
            parts = [re.escape(seg) for seg in norm.split(" ")]
            pattern_str = r"[-_\s]+".join(parts) + r"(?=\s|$)"
            compiled.append(
                (re.compile(pattern_str, re.IGNORECASE), area_id, area_name, project_id, project_name)
            )
        return compiled

    def parse(
        self,
        raw_text: str,
        *,
        default_area_id: uuid.UUID | None = None,
        default_project_id: uuid.UUID | None = None,
        default_status: str | None = None,
        default_due_date: date | None = None,
    ) -> ParsedTask:
        text = raw_text.strip()
        warnings: list[str] = []

        priority, text = self._extract_priority(text)
        estimated_minutes, text = self._extract_duration(text)
        status_override, text = self._extract_status(text)
        due_time, text = self._extract_time(text)
        recurrence_rule, text = self._extract_recurrence(text)
        due_date, text = self._extract_date(text)
        area_id, area_name, project_id, project_name, text, hash_attempted = self._extract_hash_target(
            text, warnings
        )
        place_id, place_name, place_monogram, place_area_id, text = self._extract_place_target(
            text, warnings
        )

        if area_id is None and project_id is None:
            if place_area_id is not None:
                area_id = place_area_id
                area = self._areas_by_id.get(place_area_id)
                area_name = area.name if area else None
            elif not hash_attempted:
                if default_project_id is not None and default_project_id in self._projects_by_id:
                    proj = self._projects_by_id[default_project_id]
                    project_id = proj.id
                    project_name = proj.name
                    area_id = proj.area_id
                    area = self._areas_by_id.get(proj.area_id)
                    area_name = area.name if area else None
                elif default_area_id is not None and default_area_id in self._areas_by_id:
                    area = self._areas_by_id[default_area_id]
                    area_id = area.id
                    area_name = area.name

        if due_date is None and recurrence_rule is None and default_due_date is not None:
            due_date = default_due_date

        if recurrence_rule is not None:
            if due_date is None:
                due_date = compute_first_occurrence(recurrence_rule, self.reference_date)
                if due_date is None:
                    warnings.append(
                        "La data di fine ricorrenza è già passata: "
                        "nessuna occorrenza futura calcolata"
                    )
            recurrence_rule = normalize_recurrence_rule(
                recurrence_rule, due_date or self.reference_date
            )

        title = re.sub(r"\s+", " ", text).strip()
        if not title:
            raise ValueError("Task title cannot be empty after parsing quick-add tokens.")

        if status_override is not None:
            status = status_override
        elif default_status is not None:
            status = default_status
        elif (
            area_id is not None
            or project_id is not None
            or place_id is not None
            or due_date is not None
            or recurrence_rule is not None
        ):
            status = TaskStatus.ACTIVE.value
        else:
            status = TaskStatus.INBOX.value

        return ParsedTask(
            title=title,
            priority=priority,
            due_date=due_date,
            due_time=due_time,
            estimated_minutes=estimated_minutes,
            status=status,
            area_id=area_id,
            area_name=area_name,
            project_id=project_id,
            project_name=project_name,
            place_id=place_id,
            place_name=place_name,
            place_monogram=place_monogram,
            recurrence_rule=recurrence_rule,
            warnings=warnings,
        )

    def _extract_recurrence(self, text: str) -> tuple[RecurrenceRule | None, str]:
        rule: RecurrenceRule | None = None
        cleaned = text

        if match := _REC_ORDINAL_WEEKDAY_PATTERN.search(cleaned):
            ordinal = _ORDINAL_MAP[match.group(1).lower()]
            wd = _RECURRENCE_WEEKDAYS[match.group(2).lower()]
            rule = RecurrenceRule(frequency="monthly", ordinal=ordinal, ordinal_weekday=wd)
            cleaned = cleaned[: match.start()] + cleaned[match.end() :]
        elif match := _REC_LAST_DAY_MONTH_PATTERN.search(cleaned):
            rule = RecurrenceRule(frequency="monthly", ordinal=-1, ordinal_weekday=None)
            cleaned = cleaned[: match.start()] + cleaned[match.end() :]
        elif match := _REC_DAY_OF_MONTH_PATTERN.search(cleaned):
            day = int(match.group(1))
            if 1 <= day <= 31:
                rule = RecurrenceRule(frequency="monthly", day_of_month=day)
                cleaned = cleaned[: match.start()] + cleaned[match.end() :]
        elif match := _REC_YEAR_DATE_PATTERN.search(cleaned):
            day = int(match.group(1))
            month = ITALIAN_MONTHS[match.group(2).lower()]
            if 1 <= day <= calendar.monthrange(2024, month)[1]:
                rule = RecurrenceRule(frequency="yearly", day_of_month=day, month_of_year=month)
                cleaned = cleaned[: match.start()] + cleaned[match.end() :]
        elif match := _REC_WEEKDAYS_LIST_PATTERN.search(cleaned):
            weekdays = [
                _RECURRENCE_WEEKDAYS[tok.lower()]
                for tok in _REC_WEEKDAY_TOKEN_PATTERN.findall(match.group(1))
            ]
            rule = RecurrenceRule(frequency="weekly", weekdays=weekdays)
            cleaned = cleaned[: match.start()] + cleaned[match.end() :]
        elif match := _REC_WEEKDAYS_FREQ_PATTERN.search(cleaned):
            rule = RecurrenceRule(frequency="weekdays")
            cleaned = cleaned[: match.start()] + cleaned[match.end() :]
        elif match := _REC_WEEKENDS_FREQ_PATTERN.search(cleaned):
            rule = RecurrenceRule(frequency="weekends")
            cleaned = cleaned[: match.start()] + cleaned[match.end() :]
        elif match := _REC_DAILY_PATTERN.search(cleaned):
            rule = RecurrenceRule(frequency="daily")
            cleaned = cleaned[: match.start()] + cleaned[match.end() :]
        elif match := _REC_INTERVAL_PATTERN.search(cleaned):
            interval = int(match.group(1))
            unit = match.group(2).lower()
            if 1 <= interval <= 365:
                rule = RecurrenceRule(frequency=_UNIT_TO_FREQ[unit], interval=interval)
                cleaned = cleaned[: match.start()] + cleaned[match.end() :]
        elif match := _REC_SIMPLE_UNIT_PATTERN.search(cleaned):
            unit = match.group(1).lower()
            rule = RecurrenceRule(frequency=_UNIT_TO_FREQ[unit], interval=1)
            cleaned = cleaned[: match.start()] + cleaned[match.end() :]

        if rule is None:
            return None, text

        return self._extract_recurrence_end_limits(rule, cleaned)

    def _extract_recurrence_end_limits(
        self, rule: RecurrenceRule, text: str
    ) -> tuple[RecurrenceRule, str]:
        updates: dict = {}
        cleaned = text

        if match := _REC_END_DATE_PATTERN.search(cleaned):
            parsed_end = self._parse_explicit_date(match.group(1))
            if parsed_end is not None:
                updates["end_date"] = parsed_end
                cleaned = cleaned[: match.start()] + cleaned[match.end() :]

        if match := _REC_MAX_OCCURRENCES_PATTERN.search(cleaned):
            count = int(match.group(1))
            if count >= 1:
                updates["max_occurrences"] = count
                cleaned = cleaned[: match.start()] + cleaned[match.end() :]

        if updates:
            rule = rule.model_copy(update=updates)
        return rule, cleaned

    def _parse_explicit_date(self, token: str) -> date | None:
        ref = self.reference_date
        if match := _DATE_ISO_PATTERN.fullmatch(token):
            try:
                return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
            except ValueError:
                return None

        if match := _DATE_SLASH_PATTERN.fullmatch(token):
            day, month = int(match.group(1)), int(match.group(2))
            if match.group(3):
                try:
                    return date(int(match.group(3)), month, day)
                except ValueError:
                    return None
            return _rollover_date(day, month, ref)

        if match := _DATE_MONTH_OPT_YEAR_PATTERN.fullmatch(token):
            day = int(match.group(1))
            month = ITALIAN_MONTHS[match.group(2).lower()]
            if match.group(3):
                try:
                    return date(int(match.group(3)), month, day)
                except ValueError:
                    return None
            return _rollover_date(day, month, ref)

        return None

    def _extract_priority(self, text: str) -> tuple[int, str]:
        match = _PRIORITY_BANG_PATTERN.search(text)
        if match:
            prio = int(match.group(1)) if match.group(1) else 1
            return prio, text[: match.start()] + text[match.end() :]

        match = _PRIORITY_P_PATTERN.search(text)
        if match:
            prio = int(match.group(1))
            return prio, text[: match.start()] + text[match.end() :]

        return 4, text

    def _extract_duration(self, text: str) -> tuple[int | None, str]:
        match = _DURATION_PATTERN.search(text)
        if not match:
            return None, text

        hours_str, extra_mins_str, mins_only_str = match.groups()
        if mins_only_str is not None:
            minutes = int(mins_only_str)
        else:
            hours = float(hours_str.replace(",", "."))
            minutes = round(hours * 60) + (int(extra_mins_str) if extra_mins_str else 0)

        if minutes <= 0:
            return None, text

        return minutes, text[: match.start()] + text[match.end() :]

    def _extract_status(self, text: str) -> tuple[str | None, str]:
        match = _STATUS_PATTERN.search(text)
        if not match:
            return None, text
        token = match.group(1).lower()
        status = (
            TaskStatus.WAITING_FOR.value
            if token in {"attesa", "waiting"}
            else TaskStatus.SOMEDAY_MAYBE.value
        )
        return status, text[: match.start()] + text[match.end() :]

    def _extract_time(self, text: str) -> tuple[time | None, str]:
        match = _TIME_ALLE_PATTERN.search(text)
        if match:
            hour = int(match.group(1))
            minute = int(match.group(2) or 0)
            if 0 <= hour <= 23 and 0 <= minute <= 59:
                return time(hour, minute), text[: match.start()] + text[match.end() :]

        match = _TIME_BARE_PATTERN.search(text)
        if match:
            hour = int(match.group(1))
            minute = int(match.group(2))
            return time(hour, minute), text[: match.start()] + text[match.end() :]

        return None, text

    def _extract_date(self, text: str) -> tuple[date | None, str]:
        ref = self.reference_date

        if match := _DATE_ISO_PATTERN.search(text):
            year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
            try:
                return date(year, month, day), text[: match.start()] + text[match.end() :]
            except ValueError:
                pass

        if match := _DATE_SLASH_PATTERN.search(text):
            day, month = int(match.group(1)), int(match.group(2))
            year_str = match.group(3)
            parsed = None
            if year_str:
                try:
                    parsed = date(int(year_str), month, day)
                except ValueError:
                    parsed = None
            else:
                parsed = _rollover_date(day, month, ref)
            if parsed is not None:
                return parsed, text[: match.start()] + text[match.end() :]

        if match := _DATE_TRA_PATTERN.search(text):
            days = int(match.group(1))
            return ref + timedelta(days=days), text[: match.start()] + text[match.end() :]

        if match := _DATE_MONTH_PATTERN.search(text):
            day = int(match.group(1))
            month = ITALIAN_MONTHS[match.group(2).lower()]
            parsed = _rollover_date(day, month, ref)
            if parsed is not None:
                return parsed, text[: match.start()] + text[match.end() :]

        if match := _DATE_RELATIVE_PATTERN.search(text):
            keyword = match.group(1).lower()
            offset = {"oggi": 0, "domani": 1, "dopodomani": 2}[keyword]
            return ref + timedelta(days=offset), text[: match.start()] + text[match.end() :]

        if match := _DATE_WEEKDAY_PATTERN.search(text):
            target_wd = ITALIAN_WEEKDAYS[match.group(1).lower()]
            delta = (target_wd - ref.weekday()) % 7
            if delta == 0:
                delta = 7
            return ref + timedelta(days=delta), text[: match.start()] + text[match.end() :]

        return None, text

    def _extract_hash_target(
        self, text: str, warnings: list[str]
    ) -> tuple[uuid.UUID | None, str | None, uuid.UUID | None, str | None, str, bool]:
        hash_match = re.search(r"(?<!\S)#", text)
        if not hash_match:
            return None, None, None, None, text, False

        hash_start = hash_match.start()
        rest_start = hash_match.end()

        # Longest-match against known areas/projects (supports unquoted multi-word names like #AI Governance)
        for pattern, area_id, area_name, project_id, project_name in self._hash_targets:
            target_match = pattern.match(text, rest_start)
            if target_match:
                cleaned_text = text[:hash_start] + text[target_match.end() :]
                return area_id, area_name, project_id, project_name, cleaned_text, True

        match = _HASH_PATTERN.search(text)
        if not match:
            return None, None, None, None, text, False

        raw_token = match.group(1)
        cleaned_text = text[: match.start()] + text[match.end() :]

        if "/" in raw_token:
            left_raw, right_raw = raw_token.split("/", 1)
            left_norm = _normalize_name(left_raw)
            right_norm = _normalize_name(right_raw)

            # 1. Try Area/Project
            matched_area = self._find_area(left_norm)
            if matched_area is not None:
                for project in self.projects:
                    if (
                        project.area_id == matched_area.id
                        and _normalize_name(project.name) == right_norm
                    ):
                        return (
                            matched_area.id,
                            matched_area.name,
                            project.id,
                            project.name,
                            cleaned_text,
                            True,
                        )

            # 2. Try Project/Subproject
            for parent in self.projects:
                if _normalize_name(parent.name) == left_norm:
                    for sub in self.projects:
                        if sub.parent_id == parent.id and _normalize_name(sub.name) == right_norm:
                            area = self._areas_by_id.get(sub.area_id)
                            return (
                                sub.area_id,
                                area.name if area else None,
                                sub.id,
                                sub.name,
                                cleaned_text,
                                True,
                            )

            warnings.append(
                f"Progetto o area '#{raw_token}' non trovato: attività lasciata in Inbox"
            )
            return None, None, None, None, cleaned_text, True

        target_norm = _normalize_name(raw_token)

        # Single token: match Area first, then Project
        matched_area = self._find_area(target_norm)
        if matched_area is not None:
            return matched_area.id, matched_area.name, None, None, cleaned_text, True

        for project in self.projects:
            if _normalize_name(project.name) == target_norm:
                area = self._areas_by_id.get(project.area_id)
                return (
                    project.area_id,
                    area.name if area else None,
                    project.id,
                    project.name,
                    cleaned_text,
                    True,
                )

        warnings.append(f"Progetto o area '#{raw_token}' non trovato: attività lasciata in Inbox")
        return None, None, None, None, cleaned_text, True

    def _find_area(self, norm_name: str) -> AreaRef | None:
        for area in self.areas:
            if _normalize_name(area.name) == norm_name or _normalize_name(area.slug) == norm_name:
                return area
        return None

    def _extract_place_target(
        self, text: str, warnings: list[str]
    ) -> tuple[uuid.UUID | None, str | None, str | None, uuid.UUID | None, str]:
        for match in _AT_PATTERN.finditer(text):
            raw_token = match.group(1)
            cleaned_token = raw_token.strip().strip('"').strip("'").strip()
            if not cleaned_token:
                continue
            if cleaned_token.lower() in _RESERVED_STATUS_TOKENS:
                continue

            cleaned_text = text[: match.start()] + text[match.end() :]
            matched = self._find_place(cleaned_token)
            if matched is not None:
                return (
                    matched.id,
                    matched.name,
                    matched.monogram,
                    matched.area_id,
                    cleaned_text,
                )

            warnings.append(f"Luogo '@{raw_token}' non trovato")
            return None, None, None, None, cleaned_text

        return None, None, None, None, text

    def _find_place(self, token: str) -> PlaceRef | None:
        token_lower = token.lower()
        token_norm = _normalize_name(token)

        for place in self.places:
            if place.slug.lower() == token_lower:
                return place

        for place in self.places:
            if (
                place.name.strip().lower() == token_lower
                or _normalize_name(place.name) == token_norm
            ):
                return place

        for place in self.places:
            if (
                place.slug.lower().startswith(token_lower)
                or place.name.strip().lower().startswith(token_lower)
                or _normalize_name(place.name).startswith(token_norm)
            ):
                return place

        return None
