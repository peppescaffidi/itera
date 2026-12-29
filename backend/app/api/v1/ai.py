import json
import re
import uuid
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.api.v1.settings import get_effective_ai_config
from app.api.v1.weekly_reviews import _week_utc_bounds
from app.core.config import settings
from app.core.database import get_db
from app.models.leisure import LeisureCategory, LeisureItem, LeisureStatus
from app.models.settings_ai import AIMessage
from app.models.task import Task, TaskStatus
from app.models.weekly_review import WeeklyReview
from app.providers.base import AIProviderError, ChatMessage
from app.providers.factory import create_llm_provider
from app.schemas.leisure import normalize_tags
from app.schemas.settings_ai import (
    AIChatRequest,
    AIChatResponse,
    AIMessageOut,
    ChronicPostponedTaskOut,
    FocusAdvisorOut,
    FocusAdvisorRequest,
    FocusRecommendationOut,
    GoalCoachDraftRequest,
    GoalCoachDraftResponse,
    LeisureAdvisorOut,
    LeisureAdvisorRequest,
    LeisureRecommendationOut,
    WeeklyReviewCopilotOut,
    WeeklyReviewCopilotRequest,
)
from app.services.ai_context import build_gtd_context, build_leisure_context
from app.services.goal_coach_prompts import (
    build_goal_setting_context,
    get_coaching_system_prompt,
    get_draft_extraction_prompt,
)

router = APIRouter(prefix="/ai", tags=["ai"])

_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL | re.IGNORECASE)


def _extract_json_dict(raw_text: str) -> dict[str, Any] | None:
    """Parse JSON from LLM output, stripping markdown code fences or surrounding prose."""
    stripped = raw_text.strip()
    candidates = [stripped]
    match = _CODE_FENCE_RE.search(raw_text)
    if match:
        candidates.insert(0, match.group(1).strip())
    first_brace = stripped.find("{")
    last_brace = stripped.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        candidates.append(stripped[first_brace : last_brace + 1])
    for cand in candidates:
        try:
            parsed = json.loads(cand)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            continue
    return None


def _build_provider(db: Session):
    cfg = get_effective_ai_config(db)
    llm = create_llm_provider(
        provider=cfg["provider"],
        model=cfg["model"],
        base_url=cfg["base_url"],
        api_key=cfg["api_key"],
    )
    return llm, cfg


@router.post("/focus-advisor", response_model=FocusAdvisorOut)
async def focus_advisor(
    payload: FocusAdvisorRequest | None = None, db: Session = Depends(get_db)
) -> FocusAdvisorOut:
    """Analyze tasks, goals, and calendar slots to recommend top 3 focus actions."""
    context = build_gtd_context(db, include_leisure=False)
    req = payload or FocusAdvisorRequest()

    constraints = []
    if req.available_minutes:
        constraints.append(f"Tempo disponibile ora: {req.available_minutes} minuti")
    if req.energy_level:
        constraints.append(f"Livello di energia: {req.energy_level}")
    if req.focus_note:
        constraints.append(f"Nota utente: {req.focus_note}")
    constraints_text = "\n".join(constraints) if constraints else "Nessun vincolo specifico."

    system_prompt = (
        "Sei un coach GTD pragmatico. Rispondi in italiano e restituisci SOLO un oggetto JSON "
        "valido con chiavi: "
        '{"summary": str, "recommendations": [{"task_id": str|null, "title": str, '
        '"reason": str, "suggested_minutes": int|null}]}. '
        "Massimo 3 raccomandazioni ordinate per impatto."
    )
    user_prompt = (
        f"Contesto attuale:\n{context}\n\n"
        f"Vincoli attuali:\n{constraints_text}\n\n"
        "Suggerisci le Top 3 attività da fare adesso."
    )

    try:
        llm, cfg = _build_provider(db)
        resp = await llm.generate(
            [
                ChatMessage(role="system", content=system_prompt),
                ChatMessage(role="user", content=user_prompt),
            ],
            temperature=cfg["temperature"],
            json_mode=True,
        )
    except AIProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    parsed = _extract_json_dict(resp.content)
    if parsed is not None:
        summary = str(parsed.get("summary") or "Ecco i consigli per il tuo focus attuale.")
        recs_raw = parsed.get("recommendations") or []
        recommendations = []
        for item in recs_raw[:3]:
            if isinstance(item, dict) and item.get("title"):
                recommendations.append(
                    FocusRecommendationOut(
                        task_id=str(item["task_id"]) if item.get("task_id") else None,
                        title=str(item["title"]),
                        reason=str(item.get("reason") or ""),
                        suggested_minutes=(
                            int(item["suggested_minutes"])
                            if item.get("suggested_minutes") is not None
                            else None
                        ),
                    )
                )
    else:
        summary = resp.content.strip()
        recommendations = []

    return FocusAdvisorOut(
        summary=summary,
        recommendations=recommendations,
        provider=resp.provider,
        model=resp.model,
        generated_at=datetime.now(UTC),
    )


@router.post("/weekly-review-copilot", response_model=WeeklyReviewCopilotOut)
async def weekly_review_copilot(
    payload: WeeklyReviewCopilotRequest, db: Session = Depends(get_db)
) -> WeeklyReviewCopilotOut:
    """Generate reflection drafts and highlight chronically postponed tasks for a Weekly Review."""
    review = db.get(WeeklyReview, payload.review_id)
    if review is None:
        raise HTTPException(status_code=404, detail="WeeklyReview not found")

    week_start_dt, week_end_dt = _week_utc_bounds(review.week_start_date)
    completed_tasks = db.scalars(
        select(Task)
        .where(
            Task.status == TaskStatus.DONE.value,
            Task.completed_at.is_not(None),
            Task.completed_at >= week_start_dt,
            Task.completed_at < week_end_dt,
        )
        .order_by(Task.completed_at.desc())
        .limit(20)
    ).all()

    prev_review = db.scalar(
        select(WeeklyReview)
        .where(WeeklyReview.week_start_date < review.week_start_date)
        .order_by(WeeklyReview.week_start_date.desc())
        .limit(1)
    )
    prev_goals_lines: list[str] = []
    if prev_review and prev_review.weekly_goals:
        for goal in prev_review.weekly_goals:
            status_mark = "[x]" if goal.get("completed") else "[ ]"
            line = f"- {status_mark} {goal.get('text', '')}"
            if goal.get("notes"):
                line += f" (Nota: {goal['notes']})"
            prev_goals_lines.append(line)
    prev_goals_str = "\n".join(prev_goals_lines) if prev_goals_lines else "Nessuno"

    chronic_tasks = db.scalars(
        select(Task)
        .where(
            Task.status.in_([TaskStatus.INBOX.value, TaskStatus.ACTIVE.value]),
            Task.postpone_count >= 2,
        )
        .order_by(Task.postpone_count.desc())
        .limit(10)
    ).all()

    context = build_gtd_context(db, include_leisure=False)
    completed_str = (
        ", ".join(t.title for t in completed_tasks[:10]) if completed_tasks else "Nessuno"
    )
    chronic_str = (
        ", ".join(f"{t.title} ({t.postpone_count} rinvii)" for t in chronic_tasks)
        if chronic_tasks
        else "Nessuno"
    )

    system_prompt = (
        "Sei un Copilot per la Weekly Review GTD. Rispondi in italiano e restituisci SOLO un "
        "oggetto JSON valido con chiavi: "
        '{"summary": str, "went_well_draft": str, "stop_doing_draft": str, '
        '"start_doing_draft": str, "suggested_weekly_goals": [str]}.'
    )
    user_prompt = (
        f"{context}\n\n"
        f"Task completati questa settimana ({len(completed_tasks)}): {completed_str}\n"
        f"Task rimandati spesso: {chronic_str}\n"
        f"Obiettivi settimana precedente:\n{prev_goals_str}\n\n"
        "Genera una sintesi e bozze per went_well_draft, stop_doing_draft, start_doing_draft e "
        "2-3 suggested_weekly_goals."
    )

    try:
        llm, cfg = _build_provider(db)
        resp = await llm.generate(
            [
                ChatMessage(role="system", content=system_prompt),
                ChatMessage(role="user", content=user_prompt),
            ],
            temperature=cfg["temperature"],
            json_mode=True,
        )
    except AIProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    parsed = _extract_json_dict(resp.content)
    if parsed is not None:
        summary = str(parsed.get("summary") or "Sintesi settimanale generata.")
        went_well_draft = str(parsed.get("went_well_draft") or "")
        stop_doing_draft = str(parsed.get("stop_doing_draft") or "")
        start_doing_draft = str(parsed.get("start_doing_draft") or "")
        suggested_goals = [str(g) for g in (parsed.get("suggested_weekly_goals") or []) if g][:5]
    else:
        summary = resp.content.strip()
        went_well_draft = ""
        stop_doing_draft = ""
        start_doing_draft = ""
        suggested_goals = []

    review.ai_summary = summary
    db.commit()

    return WeeklyReviewCopilotOut(
        review_id=review.id,
        summary=summary,
        went_well_draft=went_well_draft,
        stop_doing_draft=stop_doing_draft,
        start_doing_draft=start_doing_draft,
        suggested_weekly_goals=suggested_goals,
        chronic_postponed_tasks=[
            ChronicPostponedTaskOut(id=t.id, title=t.title, postpone_count=t.postpone_count)
            for t in chronic_tasks
        ],
        provider=resp.provider,
        model=resp.model,
    )


@router.get("/chat/history", response_model=list[AIMessageOut])
def get_chat_history(
    session_id: str = Query(default="default"),
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[AIMessageOut]:
    """Return recent AI chat messages for a session ordered chronologically."""
    rows = db.scalars(
        select(AIMessage)
        .where(AIMessage.session_id == session_id)
        .order_by(AIMessage.created_at.desc())
        .limit(limit)
    ).all()
    rows.reverse()
    return [AIMessageOut.model_validate(r) for r in rows]


@router.post("/chat", response_model=AIChatResponse)
async def send_chat_message(
    payload: AIChatRequest, db: Session = Depends(get_db)
) -> AIChatResponse:
    """Send a contextual message to the AI assistant (or Goal Setting Coach) and persist it."""
    history = db.scalars(
        select(AIMessage)
        .where(AIMessage.session_id == payload.session_id)
        .order_by(AIMessage.created_at.desc())
        .limit(10)
    ).all()
    history.reverse()

    if payload.coaching_mode is not None:
        target_year = payload.year or datetime.now(ZoneInfo(settings.app_timezone)).year
        coach_prompt = get_coaching_system_prompt(
            payload.coaching_mode, target_year, payload.quarter_number
        )
        coach_context = build_goal_setting_context(
            db, target_year, payload.quarter_number
        )
        system_content = f"{coach_prompt}\n\n{coach_context}"
        context_type = f"goal_coach:{payload.coaching_mode}"
    else:
        context = build_gtd_context(db)
        system_content = (
            "Sei l'assistente personale GTD dell'utente. Rispondi in italiano in modo "
            "chiaro, conciso e azionabile basandoti sul contesto reale seguente:\n\n"
            f"{context}"
        )
        context_type = "chat"

    messages: list[ChatMessage] = [ChatMessage(role="system", content=system_content)]
    for msg in history:
        if msg.role in {"user", "assistant"}:
            messages.append(ChatMessage(role=msg.role, content=msg.content))  # type: ignore[arg-type]
    messages.append(ChatMessage(role="user", content=payload.message.strip()))

    try:
        llm, cfg = _build_provider(db)
        resp = await llm.generate(messages, temperature=cfg["temperature"], json_mode=False)
    except AIProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    user_row = AIMessage(
        session_id=payload.session_id,
        context_type=context_type,
        role="user",
        content=payload.message.strip(),
        metadata_json={},
    )
    assistant_row = AIMessage(
        session_id=payload.session_id,
        context_type=context_type,
        role="assistant",
        content=resp.content.strip(),
        metadata_json={"provider": resp.provider, "model": resp.model},
    )
    db.add(user_row)
    db.add(assistant_row)
    db.commit()
    db.refresh(user_row)
    db.refresh(assistant_row)

    return AIChatResponse(
        user_message=AIMessageOut.model_validate(user_row),
        assistant_message=AIMessageOut.model_validate(assistant_row),
        provider=resp.provider,
        model=resp.model,
    )


@router.post("/goal-coach-draft", response_model=GoalCoachDraftResponse)
async def extract_goal_coach_draft(
    payload: GoalCoachDraftRequest, db: Session = Depends(get_db)
) -> GoalCoachDraftResponse:
    """Extract structured Goal Setting / Review draft fields from a coaching chat session."""
    target_year = payload.year or datetime.now(ZoneInfo(settings.app_timezone)).year
    history = db.scalars(
        select(AIMessage)
        .where(AIMessage.session_id == payload.session_id)
        .order_by(AIMessage.created_at.desc())
        .limit(20)
    ).all()
    history.reverse()

    transcript_lines = [
        f"{m.role.upper()}: {m.content}" for m in history if m.role in {"user", "assistant"}
    ]
    transcript = (
        "\n".join(transcript_lines) if transcript_lines else "Nessun messaggio nella sessione."
    )
    coach_context = build_goal_setting_context(db, target_year, payload.quarter_number)
    system_prompt = get_draft_extraction_prompt(
        payload.coaching_mode, target_year, payload.quarter_number
    )
    user_prompt = (
        f"{coach_context}\n\n"
        f"### Conversazione Coaching (session_id={payload.session_id}):\n{transcript}\n\n"
        "Estrai la bozza strutturata in JSON."
    )

    try:
        llm, cfg = _build_provider(db)
        resp = await llm.generate(
            [
                ChatMessage(role="system", content=system_prompt),
                ChatMessage(role="user", content=user_prompt),
            ],
            temperature=cfg["temperature"],
            json_mode=True,
        )
    except AIProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    parsed = _extract_json_dict(resp.content)
    if parsed is None:
        return GoalCoachDraftResponse(
            coaching_mode=payload.coaching_mode,
            summary=resp.content.strip() or "Impossibile estrarre la bozza strutturata.",
        )

    annual_patch = parsed.get("annual_plan_patch")
    quarter_patch = parsed.get("quarter_patch")
    suggested_goals = parsed.get("suggested_goals")
    suggested_smart = parsed.get("suggested_smart_actions")

    return GoalCoachDraftResponse(
        coaching_mode=payload.coaching_mode,
        summary=str(parsed.get("summary") or "Bozza estratta dalla conversazione."),
        annual_plan_patch=annual_patch if isinstance(annual_patch, dict) else None,
        quarter_patch=quarter_patch if isinstance(quarter_patch, dict) else None,
        suggested_goals=(
            [g for g in suggested_goals if isinstance(g, dict)]
            if isinstance(suggested_goals, list)
            else []
        ),
        suggested_smart_actions=(
            [a for a in suggested_smart if isinstance(a, dict)]
            if isinstance(suggested_smart, list)
            else []
        ),
    )


@router.delete("/chat/history", status_code=status.HTTP_204_NO_CONTENT)
def clear_chat_history(
    session_id: str = Query(default="default"),
    db: Session = Depends(get_db),
) -> None:
    """Clear AI chat history for a session."""
    db.execute(delete(AIMessage).where(AIMessage.session_id == session_id))
    db.commit()


_CATEGORY_ALIASES: dict[str, LeisureCategory] = {
    "libro": LeisureCategory.BOOK,
    "libri": LeisureCategory.BOOK,
    "books": LeisureCategory.BOOK,
    "film": LeisureCategory.MOVIE,
    "movies": LeisureCategory.MOVIE,
    "serie": LeisureCategory.SERIES,
    "serie tv": LeisureCategory.SERIES,
    "tv": LeisureCategory.SERIES,
    "youtube": LeisureCategory.VIDEO,
    "videos": LeisureCategory.VIDEO,
    "corso": LeisureCategory.COURSE,
    "corsi": LeisureCategory.COURSE,
    "courses": LeisureCategory.COURSE,
    "podcasts": LeisureCategory.PODCAST,
    "gioco": LeisureCategory.GAME,
    "giochi": LeisureCategory.GAME,
    "videogioco": LeisureCategory.GAME,
    "videogiochi": LeisureCategory.GAME,
    "games": LeisureCategory.GAME,
}
_VALID_ENERGY_LEVELS = {"low", "medium", "high"}


def _sanitize_leisure_category(
    raw: Any,
    matched_item: LeisureItem | None,
    requested_categories: list[LeisureCategory] | None,
) -> LeisureCategory:
    if matched_item is not None:
        return LeisureCategory(matched_item.category)
    text = str(raw or "").strip().lower()
    if text in {c.value for c in LeisureCategory}:
        return LeisureCategory(text)
    if text in _CATEGORY_ALIASES:
        return _CATEGORY_ALIASES[text]
    if requested_categories:
        return requested_categories[0]
    return LeisureCategory.BOOK


def _sanitize_leisure_recommendation(
    raw: dict[str, Any],
    items_by_id: dict[str, LeisureItem],
    requested_categories: list[LeisureCategory] | None,
    mode: str = "mix",
) -> LeisureRecommendationOut | None:
    title = str(raw.get("title") or "").strip()[:500]
    if not title:
        return None

    matched_item: LeisureItem | None = None
    verified_id: str | None = None
    if mode != "discover_only":
        raw_id = raw.get("leisure_item_id")
        if raw_id is not None and str(raw_id).strip():
            try:
                normalized_id = str(uuid.UUID(str(raw_id).strip()))
                if normalized_id in items_by_id:
                    matched_item = items_by_id[normalized_id]
                    verified_id = normalized_id
            except ValueError:
                verified_id = None

    if matched_item is not None:
        if matched_item.status == LeisureStatus.IN_PROGRESS.value:
            source = "in_progress"
        elif matched_item.status == LeisureStatus.PAUSED.value:
            source = "paused"
        else:
            source = "backlog"
    else:
        if mode == "backlog_only":
            return None
        source = "discovery"

    category = _sanitize_leisure_category(raw.get("category"), matched_item, requested_categories)
    if requested_categories and category not in requested_categories:
        return None

    raw_creator = raw.get("creator")
    creator = str(raw_creator).strip()[:250] if raw_creator else None
    if creator == "":
        creator = None

    reason = str(raw.get("reason") or "").strip()[:4000]

    suggested_minutes: int | None = None
    raw_minutes = raw.get("suggested_minutes")
    if raw_minutes is not None and not isinstance(raw_minutes, bool):
        try:
            minutes_val = int(raw_minutes)
            if 1 <= minutes_val <= 10000:
                suggested_minutes = minutes_val
        except (TypeError, ValueError):
            suggested_minutes = None

    raw_energy = str(raw.get("energy_level") or "").strip().lower()
    energy_level = raw_energy if raw_energy in _VALID_ENERGY_LEVELS else None

    raw_tags = raw.get("tags")
    tags = normalize_tags(
        [str(t) for t in raw_tags if t is not None] if isinstance(raw_tags, list) else []
    )

    return LeisureRecommendationOut(
        source=source,  # type: ignore[arg-type]
        leisure_item_id=verified_id,
        title=title,
        category=category,
        creator=creator,
        reason=reason,
        suggested_minutes=suggested_minutes,
        energy_level=energy_level,  # type: ignore[arg-type]
        tags=tags,
    )


@router.post("/leisure-advisor", response_model=LeisureAdvisorOut)
async def leisure_advisor(
    payload: LeisureAdvisorRequest | None = None, db: Session = Depends(get_db)
) -> LeisureAdvisorOut:
    """Recommend tailored evening/free-time picks from backlog and new discoveries."""
    req = payload or LeisureAdvisorRequest()
    context = build_leisure_context(db, categories=req.categories)

    mode_instructions = {
        "mix": (
            "Modalità: mix — combina elementi in corso o nel backlog dell'utente "
            "(usando il leisure_item_id reale) con 1-2 nuove scoperte originali "
            "(source: 'discovery', leisure_item_id: null)."
        ),
        "backlog_only": (
            "Modalità: backlog_only — proponi SOLO elementi già presenti in 'In Corso', "
            "'In Pausa' o 'Backlog Tempo Libero' con il loro leisure_item_id reale "
            "(niente discovery)."
        ),
        "discover_only": (
            "Modalità: discover_only — proponi SOLO nuove scoperte originali "
            "(source: 'discovery', leisure_item_id: null) coerenti coi gusti ma assenti dal "
            "backlog/storico."
        ),
    }

    constraints = [mode_instructions[req.mode]]
    if req.available_minutes is not None:
        constraints.append(f"Tempo disponibile: {req.available_minutes} minuti")
    if req.energy_level:
        constraints.append(f"Livello di energia attuale: {req.energy_level}")
    if req.categories:
        constraints.append(
            "Categorie richieste: " + ", ".join(c.value for c in req.categories)
        )
    if req.mood_note:
        constraints.append(f"Umore / nota utente: {req.mood_note}")
    constraints_text = "\n".join(constraints)

    system_prompt = (
        "Sei un curatore personale di tempo libero (libri, film, serie, video, corsi, podcast, "
        "giochi). Rispondi in italiano e restituisci SOLO un oggetto JSON valido con schema: "
        '{"summary": str, "recommendations": [{"source": '
        '"in_progress"|"paused"|"backlog"|"discovery", '
        '"leisure_item_id": str|null, "title": str, '
        '"category": "book"|"movie"|"series"|"video"|"course"|"podcast"|"game", '
        '"creator": str|null, "reason": str, "suggested_minutes": int|null, '
        '"energy_level": "low"|"medium"|"high"|null, "tags": [str]}]}. '
        "Proponi massimo 3 raccomandazioni mirate evitando i tag da evitare."
    )
    user_prompt = (
        f"Libreria e profilo tempo libero:\n{context}\n\n"
        f"Vincoli della sessione:\n{constraints_text}\n\n"
        "Genera le migliori raccomandazioni per il tempo libero."
    )

    try:
        llm, cfg = _build_provider(db)
        resp = await llm.generate(
            [
                ChatMessage(role="system", content=system_prompt),
                ChatMessage(role="user", content=user_prompt),
            ],
            temperature=cfg["temperature"],
            json_mode=True,
        )
    except AIProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    parsed = _extract_json_dict(resp.content)
    if parsed is not None:
        summary = str(parsed.get("summary") or "Ecco alcune proposte per il tuo tempo libero.")
        recs_raw = parsed.get("recommendations")
        if not isinstance(recs_raw, list):
            recs_raw = []

        active_items = db.scalars(
            select(LeisureItem).where(
                LeisureItem.status.in_(
                    [
                        LeisureStatus.TO_CONSUME.value,
                        LeisureStatus.IN_PROGRESS.value,
                        LeisureStatus.PAUSED.value,
                    ]
                )
            )
        ).all()
        items_by_id = {str(it.id): it for it in active_items}

        recommendations: list[LeisureRecommendationOut] = []
        for raw_item in recs_raw:
            if not isinstance(raw_item, dict):
                continue
            sanitized = _sanitize_leisure_recommendation(
                raw_item, items_by_id, req.categories, mode=req.mode
            )
            if sanitized is not None:
                recommendations.append(sanitized)
                if len(recommendations) >= 3:
                    break
    else:
        summary = resp.content.strip() or "Ecco alcune proposte per il tuo tempo libero."
        recommendations = []

    return LeisureAdvisorOut(
        summary=summary,
        recommendations=recommendations,
        provider=resp.provider,
        model=resp.model,
        generated_at=datetime.now(UTC),
    )
