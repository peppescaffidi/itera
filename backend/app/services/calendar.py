from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.database import get_current_user_id
from app.models.calendar import CalendarConnection, CalendarEventCache

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
GOOGLE_CALENDAR_API = "https://www.googleapis.com/calendar/v3"

GOOGLE_SCOPES = (
    "https://www.googleapis.com/auth/calendar.readonly "
    "https://www.googleapis.com/auth/userinfo.email"
)


class CalendarServiceError(Exception):
    """Raised when Google Calendar OAuth or API operations fail."""


@dataclass(frozen=True)
class EventInterval:
    start_at: datetime
    end_at: datetime
    is_all_day: bool = False
    status: str = "confirmed"


@dataclass(frozen=True)
class FreeSlot:
    date: date
    start_at: datetime
    end_at: datetime
    duration_minutes: int


def _ensure_tz(dt: datetime, tz: ZoneInfo) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC).astimezone(tz)
    return dt.astimezone(tz)


def compute_free_slots(
    events: Sequence[EventInterval | CalendarEventCache],
    start_date: date,
    end_date: date,
    *,
    tz_name: str = "Europe/Rome",
    work_start_hour: int = 8,
    work_end_hour: int = 20,
    min_slot_minutes: int = 15,
) -> list[FreeSlot]:
    """Compute deterministic daily free slots >= min_slot_minutes within working hours."""
    if end_date < start_date or work_end_hour <= work_start_hour:
        return []

    tz = ZoneInfo(tz_name)
    slots: list[FreeSlot] = []
    current_day = start_date

    while current_day <= end_date:
        day_start = datetime.combine(current_day, time(work_start_hour, 0), tzinfo=tz)
        day_end = datetime.combine(current_day, time(work_end_hour, 0), tzinfo=tz)

        busy: list[tuple[datetime, datetime]] = []
        for ev in events:
            if ev.is_all_day or ev.status == "cancelled":
                continue
            ev_start = max(_ensure_tz(ev.start_at, tz), day_start)
            ev_end = min(_ensure_tz(ev.end_at, tz), day_end)
            if ev_start < ev_end:
                busy.append((ev_start, ev_end))

        busy.sort(key=lambda pair: pair[0])
        merged: list[tuple[datetime, datetime]] = []
        for b_start, b_end in busy:
            if not merged or b_start > merged[-1][1]:
                merged.append((b_start, b_end))
            else:
                merged[-1] = (merged[-1][0], max(merged[-1][1], b_end))

        cursor = day_start
        for b_start, b_end in merged:
            if b_start > cursor:
                mins = int((b_start - cursor).total_seconds() // 60)
                if mins >= min_slot_minutes:
                    slots.append(
                        FreeSlot(
                            date=current_day,
                            start_at=cursor,
                            end_at=b_start,
                            duration_minutes=mins,
                        )
                    )
            cursor = max(cursor, b_end)

        if cursor < day_end:
            mins = int((day_end - cursor).total_seconds() // 60)
            if mins >= min_slot_minutes:
                slots.append(
                    FreeSlot(
                        date=current_day,
                        start_at=cursor,
                        end_at=day_end,
                        duration_minutes=mins,
                    )
                )

        current_day += timedelta(days=1)

    return slots


def is_google_configured() -> bool:
    return bool(settings.google_client_id.strip() and settings.google_client_secret.strip())


def build_google_oauth_url(state: str) -> str:
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": GOOGLE_SCOPES,
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


def _parse_google_event_dt(raw: dict[str, Any], tz: ZoneInfo) -> tuple[datetime, bool]:
    if "dateTime" in raw:
        dt = datetime.fromisoformat(raw["dateTime"].replace("Z", "+00:00"))
        return dt.astimezone(UTC), False
    d = date.fromisoformat(raw["date"])
    dt = datetime.combine(d, time.min, tzinfo=tz).astimezone(UTC)
    return dt, True


async def exchange_code_and_connect(
    db: Session, code: str, *, client: httpx.AsyncClient | None = None
) -> CalendarConnection:
    """Exchange OAuth2 code for tokens, fetch user email/calendars, and save connection."""
    owns_client = client is None
    http = client or httpx.AsyncClient(timeout=15.0)
    try:
        token_resp = await http.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": settings.google_redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        if token_resp.status_code >= 400:
            raise CalendarServiceError(f"Token exchange failed ({token_resp.status_code})")
        token_data = token_resp.json()
        access_token = token_data["access_token"]
        refresh_token = token_data.get("refresh_token")
        expires_in = int(token_data.get("expires_in", 3600))
        expiry = datetime.now(UTC) + timedelta(seconds=expires_in)

        headers = {"Authorization": f"Bearer {access_token}"}

        email: str | None = None
        userinfo_resp = await http.get(GOOGLE_USERINFO_URL, headers=headers)
        if userinfo_resp.status_code < 400:
            email = userinfo_resp.json().get("email")

        cal_list_resp = await http.get(
            f"{GOOGLE_CALENDAR_API}/users/me/calendarList", headers=headers
        )
        available_calendars: list[dict[str, Any]] = []
        if cal_list_resp.status_code < 400:
            for item in cal_list_resp.json().get("items", []):
                available_calendars.append(
                    {
                        "id": item["id"],
                        "summary": item.get("summary", item["id"]),
                        "primary": bool(item.get("primary", False)),
                    }
                )

        uid = get_current_user_id(db)
        conn = db.scalar(select(CalendarConnection).where(CalendarConnection.provider == "google"))
        if conn is None:
            conn = CalendarConnection(
                provider="google",
                email=email,
                encrypted_access_token=encrypt_secret(access_token, user_id=uid),
                encrypted_refresh_token=(
                    encrypt_secret(refresh_token, user_id=uid) if refresh_token else None
                ),
                token_expiry=expiry,
                selected_calendar_ids=["primary"],
                available_calendars=available_calendars,
            )
            db.add(conn)
        else:
            conn.email = email or conn.email
            conn.encrypted_access_token = encrypt_secret(access_token, user_id=uid)
            if refresh_token:
                conn.encrypted_refresh_token = encrypt_secret(refresh_token, user_id=uid)
            conn.token_expiry = expiry
            if available_calendars:
                conn.available_calendars = available_calendars

        db.commit()
        db.refresh(conn)
        return conn
    finally:
        if owns_client:
            await http.aclose()


async def _ensure_valid_access_token(
    db: Session, conn: CalendarConnection, http: httpx.AsyncClient
) -> str:
    uid = conn.user_id or get_current_user_id(db)
    access_token = decrypt_secret(conn.encrypted_access_token, user_id=uid)
    now = datetime.now(UTC)
    expiry = conn.token_expiry
    if expiry is not None and expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=UTC)

    if expiry is not None and expiry > now + timedelta(seconds=60):
        return access_token

    if not conn.encrypted_refresh_token:
        return access_token

    refresh_token = decrypt_secret(conn.encrypted_refresh_token, user_id=uid)
    resp = await http.post(
        GOOGLE_TOKEN_URL,
        data={
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
    )
    if resp.status_code >= 400:
        raise CalendarServiceError(f"Token refresh failed ({resp.status_code})")

    data = resp.json()
    new_access = data["access_token"]
    expires_in = int(data.get("expires_in", 3600))
    conn.encrypted_access_token = encrypt_secret(new_access, user_id=uid)
    conn.token_expiry = now + timedelta(seconds=expires_in)
    db.commit()
    return new_access


async def sync_calendar_events(
    db: Session,
    conn: CalendarConnection,
    *,
    tz_name: str = "Europe/Rome",
    client: httpx.AsyncClient | None = None,
) -> int:
    """Sync Google Calendar events (-1d .. +14d) for selected calendars into cache."""
    owns_client = client is None
    http = client or httpx.AsyncClient(timeout=20.0)
    tz = ZoneInfo(tz_name)
    try:
        access_token = await _ensure_valid_access_token(db, conn, http)
        headers = {"Authorization": f"Bearer {access_token}"}

        today = datetime.now(tz).date()
        time_min = datetime.combine(today - timedelta(days=1), time.min, tzinfo=tz).astimezone(UTC)
        time_max = datetime.combine(today + timedelta(days=14), time.max, tzinfo=tz).astimezone(UTC)

        # Clear existing cached events for this connection before inserting fresh window
        db.execute(delete(CalendarEventCache).where(CalendarEventCache.connection_id == conn.id))

        synced = 0
        seen_keys: set[tuple[str, str]] = set()
        for cal_id in conn.selected_calendar_ids or ["primary"]:
            resp = await http.get(
                f"{GOOGLE_CALENDAR_API}/calendars/{cal_id}/events",
                headers=headers,
                params={
                    "singleEvents": "true",
                    "orderBy": "startTime",
                    "timeMin": time_min.isoformat(),
                    "timeMax": time_max.isoformat(),
                },
            )
            if resp.status_code >= 400:
                raise CalendarServiceError(
                    f"Failed to fetch events for '{cal_id}' ({resp.status_code})"
                )
            for item in resp.json().get("items", []):
                ext_id = item.get("id")
                if not ext_id or (cal_id, ext_id) in seen_keys:
                    continue
                if item.get("status") == "cancelled":
                    continue
                start_raw = item.get("start")
                end_raw = item.get("end")
                if not start_raw or not end_raw:
                    continue
                start_at, is_all_day = _parse_google_event_dt(start_raw, tz)
                end_at, _ = _parse_google_event_dt(end_raw, tz)
                seen_keys.add((cal_id, ext_id))
                db.add(
                    CalendarEventCache(
                        connection_id=conn.id,
                        external_event_id=ext_id,
                        calendar_id=cal_id,
                        title=item.get("summary") or "(Senza titolo)",
                        start_at=start_at,
                        end_at=end_at,
                        is_all_day=is_all_day,
                        location=item.get("location"),
                        status=item.get("status", "confirmed"),
                    )
                )
                synced += 1

        conn.last_synced_at = datetime.now(UTC)
        db.commit()
        return synced
    finally:
        if owns_client:
            await http.aclose()
