import contextlib
from datetime import UTC, date, datetime, time
from urllib.parse import quote
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.config import settings
from app.core.crypto import sign_user_oauth_state, verify_user_oauth_state
from app.core.database import get_db, set_rls_user_context
from app.models.calendar import CalendarConnection, CalendarEventCache
from app.models.user import User
from app.services.user_settings import get_user_setting
from app.schemas.calendar import (
    CalendarEventOut,
    CalendarEventsResponse,
    CalendarInfo,
    CalendarSelectRequest,
    CalendarStatusOut,
    CalendarSyncOut,
    FreeSlotOut,
    OAuthStartOut,
)
from app.services.calendar import (
    CalendarServiceError,
    build_google_oauth_url,
    compute_free_slots,
    exchange_code_and_connect,
    is_google_configured,
    sync_calendar_events,
)

router = APIRouter(prefix="/calendar", tags=["calendar"])
public_router = APIRouter(prefix="/calendar", tags=["calendar"])


def _get_work_prefs(db: Session) -> tuple[str, int, int]:
    val = get_user_setting(db, "ai_settings") or {}
    tz_name = str(val.get("timezone") or settings.app_timezone)
    work_start = int(val.get("work_start_hour", 8))
    work_end = int(val.get("work_end_hour", 20))
    return tz_name, work_start, work_end


def _to_status_out(conn: CalendarConnection | None) -> CalendarStatusOut:
    configured = is_google_configured()
    if conn is None:
        return CalendarStatusOut(configured=configured, connected=False)
    return CalendarStatusOut(
        configured=configured,
        connected=True,
        email=conn.email,
        selected_calendar_ids=conn.selected_calendar_ids or ["primary"],
        available_calendars=[
            CalendarInfo.model_validate(c) for c in (conn.available_calendars or [])
        ],
        last_synced_at=conn.last_synced_at,
    )


@router.get("/status", response_model=CalendarStatusOut)
def get_calendar_status(db: Session = Depends(get_db)) -> CalendarStatusOut:
    """Return Google Calendar configuration and connection status."""
    conn = db.scalar(select(CalendarConnection).where(CalendarConnection.provider == "google"))
    return _to_status_out(conn)


@router.get("/oauth/start", response_model=OAuthStartOut)
def start_google_oauth(user: User = Depends(get_current_user)) -> OAuthStartOut:
    """Generate a Google OAuth2 authorization URL with signed state."""
    if not is_google_configured():
        raise HTTPException(
            status_code=400,
            detail=(
                "Google Calendar non configurato: imposta GOOGLE_CLIENT_ID e "
                "GOOGLE_CLIENT_SECRET in .env"
            ),
        )
    state = sign_user_oauth_state("google_calendar", user.id)
    return OAuthStartOut(auth_url=build_google_oauth_url(state))


@public_router.get("/oauth/callback")
async def google_oauth_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> RedirectResponse:
    """Handle Google OAuth2 callback, save encrypted tokens, and redirect to frontend."""
    base_redirect = f"{settings.frontend_url.rstrip('/')}/settings"
    if error:
        return RedirectResponse(url=f"{base_redirect}?calendar=error&reason={quote(error)}")
    user_id = verify_user_oauth_state(state or "", expected_purpose="google_calendar")
    if not code or user_id is None:
        return RedirectResponse(url=f"{base_redirect}?calendar=error&reason=invalid_state")

    set_rls_user_context(db, user_id)

    try:
        conn = await exchange_code_and_connect(db, code)
        tz_name, _, _ = _get_work_prefs(db)
        await sync_calendar_events(db, conn, tz_name=tz_name)
    except CalendarServiceError as exc:
        return RedirectResponse(url=f"{base_redirect}?calendar=error&reason={quote(str(exc))}")

    return RedirectResponse(url=f"{base_redirect}?calendar=connected")


@router.put("/calendars", response_model=CalendarStatusOut)
async def update_selected_calendars(
    payload: CalendarSelectRequest, db: Session = Depends(get_db)
) -> CalendarStatusOut:
    """Update selected calendar IDs and refresh cached events."""
    conn = db.scalar(select(CalendarConnection).where(CalendarConnection.provider == "google"))
    if conn is None:
        raise HTTPException(status_code=404, detail="Google Calendar non collegato")

    conn.selected_calendar_ids = payload.selected_calendar_ids
    db.commit()
    db.refresh(conn)

    tz_name, _, _ = _get_work_prefs(db)
    with contextlib.suppress(CalendarServiceError):
        await sync_calendar_events(db, conn, tz_name=tz_name)
    db.refresh(conn)
    return _to_status_out(conn)


@router.post("/sync", response_model=CalendarSyncOut)
async def sync_calendar(db: Session = Depends(get_db)) -> CalendarSyncOut:
    """Force sync Google Calendar events for the -1d..+14d window."""
    conn = db.scalar(select(CalendarConnection).where(CalendarConnection.provider == "google"))
    if conn is None:
        raise HTTPException(status_code=404, detail="Google Calendar non collegato")

    tz_name, _, _ = _get_work_prefs(db)
    try:
        count = await sync_calendar_events(db, conn, tz_name=tz_name)
    except CalendarServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    db.refresh(conn)
    return CalendarSyncOut(
        synced_events=count,
        last_synced_at=conn.last_synced_at or datetime.now(UTC),
    )


@router.get("/events", response_model=CalendarEventsResponse)
def get_calendar_events(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
) -> CalendarEventsResponse:
    """Return cached events and computed free slots for the date range."""
    conn = db.scalar(select(CalendarConnection).where(CalendarConnection.provider == "google"))
    if conn is None:
        return CalendarEventsResponse(
            connected=False, last_synced_at=None, events=[], free_slots=[]
        )

    tz_name, work_start, work_end = _get_work_prefs(db)
    tz = ZoneInfo(tz_name)
    today = datetime.now(tz).date()
    s_date = start_date or today
    e_date = end_date or s_date

    range_start = datetime.combine(s_date, time.min, tzinfo=tz).astimezone(UTC)
    range_end = datetime.combine(e_date, time.max, tzinfo=tz).astimezone(UTC)

    events = db.scalars(
        select(CalendarEventCache)
        .where(
            CalendarEventCache.connection_id == conn.id,
            CalendarEventCache.end_at > range_start,
            CalendarEventCache.start_at < range_end,
        )
        .order_by(CalendarEventCache.start_at.asc())
    ).all()

    free_slots = compute_free_slots(
        events,
        s_date,
        e_date,
        tz_name=tz_name,
        work_start_hour=work_start,
        work_end_hour=work_end,
    )

    return CalendarEventsResponse(
        connected=True,
        last_synced_at=conn.last_synced_at,
        events=[CalendarEventOut.model_validate(e) for e in events],
        free_slots=[
            FreeSlotOut(
                date=s.date,
                start_at=s.start_at,
                end_at=s.end_at,
                duration_minutes=s.duration_minutes,
            )
            for s in free_slots
        ],
    )


@router.delete("/disconnect", status_code=status.HTTP_204_NO_CONTENT)
def disconnect_calendar(db: Session = Depends(get_db)) -> None:
    """Disconnect Google Calendar and delete cached tokens and events."""
    conn = db.scalar(select(CalendarConnection).where(CalendarConnection.provider == "google"))
    if conn is not None:
        db.delete(conn)
        db.commit()
