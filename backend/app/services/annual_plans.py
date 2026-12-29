from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.models.annual_plan import DEFAULT_RETROSPECTIVE, AnnualPlan, Quarter
from app.models.goal import Goal
from app.models.habit import Habit, HabitStatus
from app.schemas.annual_plan import (
    AnnualGuidelines,
    AnnualPlanOut,
    AntiFailureRule,
    MicroGoalItem,
    NonNegotiableHabitSummary,
    NonNegotiableItem,
    ObstacleItem,
    OnePagerChecklistItem,
    OnePagerOut,
    OnePagerQuarterActionItem,
    QuarterlyReviewData,
    QuarterOut,
    RetrospectiveAreaEntry,
    WishItem,
)
from app.schemas.goal import GoalOut
from app.schemas.weekly_review import ActiveQuarterFocusOut, ActiveQuarterSmartActionOut
from app.services.goals import build_goals_out, get_or_create_annual_plan
from app.services.habits import build_habits_out


def _today_local() -> date:
    return datetime.now(ZoneInfo(settings.app_timezone)).date()


def build_quarter_out(quarter: Quarter, goals: Sequence[Goal]) -> QuarterOut:
    """Serialize a Quarter with computed smart hours and non-someday goals count."""
    q_goals = [g for g in goals if g.quarter_id == quarter.id and g.status != "someday"]
    total_hours = round(
        sum(
            float(a.get("estimated_hours") or 0.0)
            for g in q_goals
            for a in (g.smart_actions or [])
        ),
        2,
    )
    weekly_needed = round(total_hours / 13.0, 2)
    micro_goals = [MicroGoalItem.model_validate(m) for m in (quarter.micro_goals or [])]
    q_review = (
        QuarterlyReviewData.model_validate(quarter.quarterly_review)
        if quarter.quarterly_review is not None
        else None
    )
    return QuarterOut(
        id=quarter.id,
        annual_plan_id=quarter.annual_plan_id,
        quarter_number=quarter.quarter_number,
        theme=quarter.theme,
        notes=quarter.notes,
        primary_goal_id=quarter.primary_goal_id,
        micro_goals=micro_goals,
        weekly_hours_budget=quarter.weekly_hours_budget,
        review_date=quarter.review_date,
        quarterly_review=q_review,
        total_smart_hours=total_hours,
        weekly_hours_needed=weekly_needed,
        goals_count=len(q_goals),
    )


def enrich_non_negotiables(
    db: Session, raw_items: Sequence[dict] | None
) -> list[NonNegotiableItem]:
    """Parse non_negotiables and enrich items with live Habit summary if linked."""
    parsed = [NonNegotiableItem.model_validate(item) for item in (raw_items or [])]
    habit_ids = [item.habit_id for item in parsed if item.habit_id is not None]
    if not habit_ids:
        return parsed

    habits = db.scalars(
        select(Habit)
        .options(joinedload(Habit.area), joinedload(Habit.goal), joinedload(Habit.linked_project))
        .where(Habit.id.in_(habit_ids), Habit.status != HabitStatus.ARCHIVED.value)
    ).all()
    if not habits:
        return parsed

    habits_out = build_habits_out(db, habits)
    summary_by_id: dict[uuid.UUID, NonNegotiableHabitSummary] = {
        h.id: NonNegotiableHabitSummary(
            id=h.id,
            title=h.title,
            current_streak=h.current_streak,
            adherence_30d=h.adherence_30d,
            today_status=str(h.today_status),
        )
        for h in habits_out
    }

    return [
        item.model_copy(update={"habit_summary": summary_by_id.get(item.habit_id)})
        if item.habit_id is not None
        else item
        for item in parsed
    ]


def build_annual_plan_out(db: Session, plan: AnnualPlan) -> AnnualPlanOut:
    """Serialize an AnnualPlan with enriched quarters, goals, and habit summaries."""
    quarters = db.scalars(
        select(Quarter)
        .where(Quarter.annual_plan_id == plan.id)
        .order_by(Quarter.quarter_number.asc())
    ).all()
    goals = db.scalars(
        select(Goal)
        .options(joinedload(Goal.quarter), joinedload(Goal.area))
        .where(Goal.annual_plan_id == plan.id)
        .order_by(Goal.priority_order.asc(), Goal.created_at.asc())
    ).all()

    retro = {**DEFAULT_RETROSPECTIVE, **(plan.retrospective or {})}
    retro_areas = {
        k: RetrospectiveAreaEntry.model_validate(v)
        for k, v in (plan.retrospective_areas or {}).items()
    }
    wishes = [WishItem.model_validate(w) for w in (plan.wishes or [])]
    obstacles = [ObstacleItem.model_validate(o) for o in (plan.obstacles or [])]
    anti_failure = (
        AntiFailureRule.model_validate(plan.anti_failure_rule)
        if plan.anti_failure_rule is not None
        else None
    )
    non_negotiables = enrich_non_negotiables(db, plan.non_negotiables)
    guidelines = AnnualGuidelines.model_validate(plan.guidelines or {})

    return AnnualPlanOut(
        id=plan.id,
        year=plan.year,
        vision_3_5y=plan.vision_3_5y,
        retrospective=retro,
        money_no_object=plan.money_no_object,
        principles=plan.principles,
        mission=plan.mission,
        year_title=plan.year_title,
        wishes=wishes,
        retrospective_areas=retro_areas,
        top_lessons=list(plan.top_lessons or []),
        obstacles=obstacles,
        anti_failure_rule=anti_failure,
        principles_list=list(plan.principles_list or []),
        non_negotiables=non_negotiables,
        guidelines=guidelines,
        quarters=[build_quarter_out(q, goals) for q in quarters],
        goals=build_goals_out(db, goals),
        created_at=plan.created_at,
        updated_at=plan.updated_at,
    )


def _active_quarter_for_year(year: int, today: date) -> int:
    if today.year == year:
        return (today.month - 1) // 3 + 1
    if today.year < year:
        return 1
    return 4


def _build_learnn_ai_prompt(plan_out: AnnualPlanOut, non_someday_goals: list[GoalOut]) -> str:
    work_area_names = {"lavoro", "work", "carriera", "business"}
    pro_goals = [
        g
        for g in non_someday_goals
        if (g.area_name and g.area_name.strip().lower() in work_area_names)
        or g.quarter_number == 1
    ]
    if not pro_goals:
        pro_goals = non_someday_goals[:3]

    q1 = next((q for q in plan_out.quarters if q.quarter_number == 1), None)
    lines = [
        f"Agisci come il mio Executive Coach & Strategist per il {plan_out.year}.",
        f"Titolo dell'anno: {plan_out.year_title or '(non definito)'}",
        f"Mission: {plan_out.mission or '(non definita)'}",
        f"Focus Q1: {q1.theme if q1 and q1.theme else '(non definito)'}",
        "",
        "Questi sono i miei obiettivi professionali / Q1 principali:",
    ]
    for idx, g in enumerate(pro_goals, start=1):
        domino_tag = " [TESSERA DEL DOMINO]" if g.is_domino else ""
        lines.append(f"{idx}. {g.title}{domino_tag} (Q{g.quarter_number or '?'})")
        if g.expected_outcome:
            lines.append(f"   Risultato atteso: {g.expected_outcome}")
        for act in g.smart_actions:
            status = "x" if act.completed else " "
            hours = f" (~{act.estimated_hours}h)" if act.estimated_hours else ""
            lines.append(f"   - [{status}] {act.text}{hours}")

    lines.extend(
        [
            "",
            "Aiutami a:",
            "1. Identificare i colli di bottiglia nelle azioni SMART sopra.",
            "2. Suggerire le 3 priorità settimanali più ad alto impatto per sbloccare "
            "questi obiettivi.",
            "3. Segnalare eventuali rischi di sovraccarico rispetto al tempo disponibile.",
        ]
    )
    return "\n".join(lines)


def _build_one_pager_markdown(
    plan_out: AnnualPlanOut,
    active_q_num: int,
    domino_goal: GoalOut | None,
    non_someday_goals: list[GoalOut],
    someday_goals: list[GoalOut],
    active_actions: list[OnePagerQuarterActionItem],
    checklist: list[OnePagerChecklistItem],
) -> str:
    lines: list[str] = [
        f"# Il mio {plan_out.year} su una pagina",
        "",
        f"**Titolo dell'anno:** {plan_out.year_title or '—'}",
        f"**Mission:** {plan_out.mission or '—'}",
        f"**Visione 3–5 anni:** {plan_out.vision_3_5y or '—'}",
        "",
        "## 1. I 4 Trimestri",
    ]
    for q in plan_out.quarters:
        rev = f" | Review: {q.review_date.isoformat()}" if q.review_date else ""
        budget = f" | Budget: {q.weekly_hours_needed}h / {q.weekly_hours_budget or '?'}h sett."
        lines.append(
            f"- **Q{q.quarter_number}**: {q.theme or '—'} ({q.goals_count} obiettivi{budget}{rev})"
        )

    lines.extend(["", "## 2. Obiettivi dell'Anno (max 10)"])
    if domino_goal:
        lines.append(f"- ⭐ **Tessera del domino:** {domino_goal.title}")
    for g in non_someday_goals:
        q_label = f"Q{g.quarter_number}" if g.quarter_number else "Anno"
        star = " ⭐" if g.is_domino else ""
        lines.append(f"- [{g.status}] **{g.title}**{star} ({q_label})")

    lines.extend(["", f"## 3. Azioni SMART del Trimestre Attivo (Q{active_q_num})"])
    if not active_actions:
        lines.append("- Nessuna azione SMART definita per questo trimestre.")
    for item in active_actions:
        mark = "x" if item.action.completed else " "
        hrs = f" ({item.action.estimated_hours}h)" if item.action.estimated_hours else ""
        lines.append(f"- [{mark}] {item.action.text}{hrs} — *{item.goal_title}*")

    lines.extend(["", "## 4. Lezioni, Principi, Regole & Ostacoli"])
    if plan_out.top_lessons:
        lines.append("**3 Lezioni chiave:** " + " | ".join(plan_out.top_lessons))
    if plan_out.principles_list:
        lines.append("**Principi:** " + " | ".join(plan_out.principles_list))
    if plan_out.non_negotiables:
        lines.append("**Regole non negoziabili:**")
        for nn in plan_out.non_negotiables:
            lines.append(f"- {nn.rule}")
    if plan_out.obstacles:
        lines.append("**Ostacoli & Contromisure:**")
        for obs in plan_out.obstacles:
            lines.append(f"- **{obs.title}** → {obs.countermeasure or '—'}")

    lines.extend(["", "## 5. Se il piano salta"])
    if plan_out.anti_failure_rule:
        lines.append(f"- **Regola anti fallimento:** {plan_out.anti_failure_rule.rule}")
    lines.append(f"- **Parcheggio 'Un giorno forse':** {len(someday_goals)} obiettivi")

    lines.extend(["", "## 6. Prima di partire (Checklist)"])
    for c in checklist:
        mark = "x" if c.done else " "
        detail = f" ({c.missing_detail})" if not c.done and c.missing_detail else ""
        lines.append(f"- [{mark}] {c.label}{detail}")

    return "\n".join(lines)


def build_annual_plan_one_pager(db: Session, year: int) -> OnePagerOut:
    """Build the Passo 6 'Il mio anno su una pagina' payload and markdown."""
    plan = get_or_create_annual_plan(db, year)
    plan_out = build_annual_plan_out(db, plan)
    today = _today_local()
    active_q_num = _active_quarter_for_year(year, today)

    non_someday_goals = [g for g in plan_out.goals if g.status != "someday"]
    someday_goals = [g for g in plan_out.goals if g.status == "someday"]
    domino_goal = next((g for g in non_someday_goals if g.is_domino), None)

    active_actions: list[OnePagerQuarterActionItem] = []
    for g in non_someday_goals:
        if g.quarter_number == active_q_num:
            for act in g.smart_actions:
                active_actions.append(
                    OnePagerQuarterActionItem(
                        goal_id=g.id,
                        goal_title=g.title,
                        is_domino=g.is_domino,
                        action=act,
                    )
                )

    active_q = next((q for q in plan_out.quarters if q.quarter_number == active_q_num), None)

    checklist = [
        OnePagerChecklistItem(
            key="compass",
            label="Titolo dell'anno e mission definiti",
            done=bool(plan_out.year_title and plan_out.mission),
            missing_detail="Compila titolo e mission nella tab Direzione",
        ),
        OnePagerChecklistItem(
            key="retrospective",
            label="Retrospettiva e lezioni chiave completate",
            done=len(plan_out.top_lessons) >= 1,
            missing_detail="Aggiungi almeno 1 lezione chiave in Retrospettiva",
        ),
        OnePagerChecklistItem(
            key="anti_failure",
            label="Ostacoli e regola anti fallimento definiti",
            done=bool(plan_out.obstacles) and plan_out.anti_failure_rule is not None,
            missing_detail="Definisci almeno 1 ostacolo e la regola anti fallimento",
        ),
        OnePagerChecklistItem(
            key="non_negotiables",
            label="Regole non negoziabili definite",
            done=len(plan_out.non_negotiables) >= 1,
            missing_detail="Aggiungi almeno 1 regola non negoziabile",
        ),
        OnePagerChecklistItem(
            key="goals_and_domino",
            label="Obiettivi attivi (1-10) e Tessera del domino scelti",
            done=0 < len(non_someday_goals) <= 10 and domino_goal is not None,
            missing_detail="Seleziona fino a 10 obiettivi e marca la Tessera del domino",
        ),
        OnePagerChecklistItem(
            key="active_quarter",
            label=f"Trimestre attivo Q{active_q_num} pianificato con azioni SMART",
            done=bool(active_q and active_q.theme and len(active_actions) > 0),
            missing_detail=f"Imposta tema e azioni SMART per Q{active_q_num}",
        ),
    ]

    learnn_prompt = _build_learnn_ai_prompt(plan_out, non_someday_goals)
    markdown = _build_one_pager_markdown(
        plan_out=plan_out,
        active_q_num=active_q_num,
        domino_goal=domino_goal,
        non_someday_goals=non_someday_goals,
        someday_goals=someday_goals,
        active_actions=active_actions,
        checklist=checklist,
    )

    return OnePagerOut(
        year=plan_out.year,
        year_title=plan_out.year_title,
        mission=plan_out.mission,
        vision_3_5y=plan_out.vision_3_5y,
        money_no_object=plan_out.money_no_object,
        quarters=plan_out.quarters,
        active_quarter_number=active_q_num,
        domino_goal=domino_goal,
        goals=non_someday_goals,
        someday_goals=someday_goals,
        active_quarter_actions=active_actions,
        top_lessons=plan_out.top_lessons,
        obstacles=plan_out.obstacles,
        anti_failure_rule=plan_out.anti_failure_rule,
        principles_list=plan_out.principles_list,
        non_negotiables=plan_out.non_negotiables,
        guidelines=plan_out.guidelines,
        if_plan_fails={
            "anti_failure_rule": (
                plan_out.anti_failure_rule.model_dump(mode="json")
                if plan_out.anti_failure_rule
                else None
            ),
            "obstacles": [o.model_dump(mode="json") for o in plan_out.obstacles],
            "someday_count": len(someday_goals),
        },
        readiness_checklist=checklist,
        learnn_ai_prompt=learnn_prompt,
        markdown=markdown,
    )


def build_active_quarter_focus(
    db: Session,
    week_start_date: date,
    reference_now: datetime | None = None,
) -> ActiveQuarterFocusOut | None:
    """Build active quarter focus for Weekly Review Step 9."""
    year = week_start_date.year
    quarter_number = (week_start_date.month - 1) // 3 + 1

    plan = db.scalar(
        select(AnnualPlan)
        .options(joinedload(AnnualPlan.quarters))
        .where(AnnualPlan.year == year)
    )
    if plan is None:
        return None

    quarter = next((q for q in plan.quarters if q.quarter_number == quarter_number), None)
    if quarter is None:
        return None

    goals = db.scalars(
        select(Goal)
        .options(joinedload(Goal.quarter), joinedload(Goal.area))
        .where(Goal.annual_plan_id == plan.id)
        .order_by(Goal.priority_order.asc(), Goal.created_at.asc())
    ).all()
    goals_out = build_goals_out(db, goals)
    non_someday_goals = [g for g in goals_out if g.status != "someday"]

    domino_goal = next((g for g in non_someday_goals if g.is_domino), None)
    primary_goal = (
        next((g for g in non_someday_goals if g.id == quarter.primary_goal_id), None)
        if quarter.primary_goal_id is not None
        else None
    )

    q_out = build_quarter_out(quarter, goals)
    now_utc = reference_now or datetime.now(UTC)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=UTC)

    smart_actions: list[ActiveQuarterSmartActionOut] = []
    stale_count = 0
    for g in non_someday_goals:
        if g.quarter_id != quarter.id:
            continue
        for act in g.smart_actions:
            ref_ts = act.updated_at or act.created_at
            is_stale = False
            if not act.completed and ref_ts is not None:
                ts_utc = ref_ts if ref_ts.tzinfo is not None else ref_ts.replace(tzinfo=UTC)
                if (now_utc - ts_utc) > timedelta(days=14):
                    is_stale = True
                    stale_count += 1
            smart_actions.append(
                ActiveQuarterSmartActionOut(
                    goal_id=g.id,
                    goal_title=g.title,
                    is_domino=g.is_domino,
                    action=act,
                    is_stale=is_stale,
                )
            )

    anti_failure = (
        AntiFailureRule.model_validate(plan.anti_failure_rule)
        if plan.anti_failure_rule is not None
        else None
    )

    return ActiveQuarterFocusOut(
        year=year,
        quarter_number=quarter_number,
        quarter_id=quarter.id,
        theme=quarter.theme,
        notes=quarter.notes,
        review_date=quarter.review_date,
        domino_goal=domino_goal,
        primary_goal=primary_goal,
        micro_goals=q_out.micro_goals,
        smart_actions=smart_actions,
        stale_actions_count=stale_count,
        total_smart_hours=q_out.total_smart_hours,
        weekly_hours_needed=q_out.weekly_hours_needed,
        weekly_hours_budget=q_out.weekly_hours_budget,
        anti_failure_rule=anti_failure,
    )
