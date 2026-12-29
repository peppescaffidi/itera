from __future__ import annotations

from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.annual_plan import AnnualPlan, Quarter
from app.models.goal import Goal
from app.models.habit import Habit, HabitStatus
from app.models.task import Task, TaskStatus
from app.models.weekly_review import WeeklyReview
from app.services.habits import build_habits_out

CoachingMode = Literal[
    "step1_obstacles",
    "step2_retrospective",
    "step3_direction",
    "step4_goals",
    "step5_smart_actions",
    "step6_one_pager",
    "quarterly_review",
]

_MODE_INSTRUCTIONS: dict[CoachingMode, str] = {
    "step1_obstacles": (
        "PASSO 1 — Desideri, Ostacoli ricorrenti & Regola anti-fallimento:\n"
        "1. Aiuta l'utente a definire al massimo 3 desideri concreti per i prossimi 12 mesi "
        "(con motivazione 1–10 e cosa aggiungerebbe un '+1 punto').\n"
        "2. Aiuta a individuare 2–3 ostacoli ricorrenti reali "
        "(cosa li innesca e contromisura pratica).\n"
        "3. Definisci 1 regola anti-fallimento semplice da testare per 7 giorni."
    ),
    "step2_retrospective": (
        "PASSO 2 — Retrospettiva per Aree & 3 Lezioni Chiave:\n"
        "1. Guida la valutazione delle 5 aree (Lavoro, Finanze, Salute, Relazioni, "
        "Crescita personale) con voto 1–5, cosa ha funzionato, cosa no e 1 lezione.\n"
        "2. Distilla esattamente le 3 lezioni chiave da portare nel nuovo anno."
    ),
    "step3_direction": (
        "PASSO 3 — Direzione, Principi, Regole non negoziabili & Linee guida:\n"
        "1. Definisci Titolo dell'anno, Mission breve e Visione 3–5 anni (incluso 'se i soldi non "
        "fossero un problema').\n"
        "2. Scegli 3–4 Principi semplici.\n"
        "3. Definisci 3–5 Regole non negoziabili (collegabili alle abitudini di Itera) e le 4 "
        "Linee guida (Lavoro, Sfera emotiva, Soldi, Salute)."
    ),
    "step4_goals": (
        "PASSO 4 — Obiettivi (max 10), Tessera del domino & Trimestri:\n"
        "1. Definisci al massimo 10 obiettivi annuali attivi con un segnale numerico chiaro e "
        "ordine di priorità.\n"
        "2. Scegli UNA sola Tessera del domino (l'obiettivo che sblocca gli altri).\n"
        "3. Distribuisci gli obiettivi nei 4 trimestri (max 3 per trimestre), definisci 2–3 "
        "micro-obiettivi per Q1 e parcheggia gli extra nella lista 'Un giorno forse' (someday)."
    ),
    "step5_smart_actions": (
        "PASSO 5 — Azioni SMART & Verifica Budget Ore (13 settimane):\n"
        "1. Per ogni obiettivo del trimestre attivo, definisci azioni SMART concrete con scadenza "
        "e ore stimate.\n"
        "2. Controlla che la media settimanale (totale_ore / 13) rientri nel budget reale "
        "settimanale dell'utente, aiutandolo a tagliare o spostare se è sovraccarico."
    ),
    "step6_one_pager": (
        "PASSO 6 — Anno su una pagina & Check finale:\n"
        "1. Riassumi la coerenza tra Direzione, Tessera del domino, Trimestre attivo e "
        "Regole non negoziabili.\n"
        "2. Verifica cosa manca nella checklist 'Prima di partire' e proponi eventuali "
        "ultimi ritocchi."
    ),
    "quarterly_review": (
        "REVIEW TRIMESTRALE (90 min):\n"
        "1. Guida una breve scrittura libera su come è andato il trimestre.\n"
        "2. Valuta ogni obiettivo del trimestre (raggiunto / a metà / mancato, ostacoli, "
        "prossima mossa o eventuale spostamento).\n"
        "3. Raccogli 3 successi (wins), 3 sfide, verifica sensazioni e titolo dell'anno, "
        "mentori/visione e focus del trimestre successivo."
    ),
}

_DRAFT_SCHEMA_HINTS: dict[CoachingMode, str] = {
    "step1_obstacles": (
        "Popola annual_plan_patch con i campi pertinenti tra: "
        "wishes ([{id, text, motivation (1..10), plus_one?}]), "
        "obstacles ([{id, title, trigger?, countermeasure?, tool?}]), "
        "anti_failure_rule ({rule, start_date?, days: []})."
    ),
    "step2_retrospective": (
        "Popola annual_plan_patch con: "
        "retrospective_areas ({work|finances|health|relationships|personal_growth: "
        "{rating (1..5), went_well?, went_wrong?, lesson?}}), "
        "top_lessons ([str, max 3])."
    ),
    "step3_direction": (
        "Popola annual_plan_patch con: "
        "year_title, mission, vision_3_5y, money_no_object, principles_list ([str]), "
        "non_negotiables ([{id, rule, reason?}]), "
        "guidelines ({work?, emotional?, finances?, health?})."
    ),
    "step4_goals": (
        "Popola quarter_patch ({quarter_number, theme?, notes?, "
        "micro_goals?: [{id, text, metric?, completed: false}]}) "
        "e suggested_goals ([{title, area_name?, quarter_number?, expected_outcome?, "
        "is_domino?, target_value?, unit?, status?}])."
    ),
    "step5_smart_actions": (
        "Popola quarter_patch ({quarter_number, weekly_hours_budget?}) e "
        "suggested_smart_actions ([{goal_id?, goal_title?, text, due_date? (YYYY-MM-DD), "
        "estimated_hours?, is_specific_measurable: bool, is_realistic: bool}])."
    ),
    "step6_one_pager": (
        "Riassumi lo stato di prontezza in summary e popola solo eventuali patch mancanti "
        "in annual_plan_patch o quarter_patch."
    ),
    "quarterly_review": (
        "Popola quarter_patch con {quarter_number, quarterly_review: "
        "{status: 'draft', free_writing?, wins: [str], challenges: [str], "
        "feelings_and_title_check?, mentors_and_vision?}}."
    ),
}


def build_goal_setting_context(
    db: Session, year: int, quarter_number: int | None = None
) -> str:
    """Build concise live Itera context for the Goal Setting & Review AI Coach."""
    lines: list[str] = [f"### Contesto Live Itera per il {year}"]

    # 1. Previous year plan & goals
    prev_year = year - 1
    prev_plan = db.scalar(select(AnnualPlan).where(AnnualPlan.year == prev_year))
    if prev_plan is not None:
        lines.append(
            f"\n#### Anno precedente ({prev_year}): titolo={prev_plan.year_title or '—'}, "
            f"mission={prev_plan.mission or '—'}"
        )
        prev_goals = db.scalars(
            select(Goal)
            .where(Goal.annual_plan_id == prev_plan.id)
            .order_by(Goal.priority_order.asc())
        ).all()
        if prev_goals:
            for g in prev_goals[:12]:
                note = f" — Note: {g.outcome_notes}" if g.outcome_notes else ""
                lines.append(f"- [{g.status}] {g.title}{note}")
    else:
        lines.append(f"\n#### Anno precedente ({prev_year}): nessun piano registrato")

    # 2. Top postponed tasks (postpone_count >= 3)
    postponed = db.scalars(
        select(Task)
        .where(
            Task.status.in_([TaskStatus.INBOX.value, TaskStatus.ACTIVE.value]),
            Task.postpone_count >= 3,
        )
        .order_by(Task.postpone_count.desc())
        .limit(8)
    ).all()
    lines.append("\n#### Task rimandati spesso (postpone_count >= 3)")
    if postponed:
        for t in postponed:
            lines.append(f"- {t.title} ({t.postpone_count} rinvii)")
    else:
        lines.append("- Nessuno")

    # 3. Recent weekly reviews
    recent_reviews = db.scalars(
        select(WeeklyReview).order_by(WeeklyReview.week_start_date.desc()).limit(3)
    ).all()
    lines.append("\n#### Ultime Weekly Review")
    if recent_reviews:
        for r in recent_reviews:
            ww = (r.went_well or "").strip() or "—"
            sd = (r.stop_doing or "").strip() or "—"
            lines.append(f"- Settimana {r.week_start_date}: bene='{ww}' | stop='{sd}'")
    else:
        lines.append("- Nessuna review recente")

    # 4. Active habits & 30d adherence
    active_habits = db.scalars(
        select(Habit)
        .options(joinedload(Habit.area), joinedload(Habit.goal), joinedload(Habit.linked_project))
        .where(Habit.status == HabitStatus.ACTIVE.value)
        .order_by(Habit.created_at.asc())
    ).all()
    lines.append("\n#### Abitudini attive & aderenza 30gg")
    if active_habits:
        habits_out = build_habits_out(db, active_habits)
        for h in habits_out[:12]:
            lines.append(
                f"- {h.title}: streak {h.current_streak}, aderenza 30gg {h.adherence_30d:.0%}"
            )
    else:
        lines.append("- Nessuna abitudine attiva")

    # 5. Current year plan, quarters & goals already filled in
    curr_plan = db.scalar(select(AnnualPlan).where(AnnualPlan.year == year))
    lines.append(f"\n#### Piano attuale ({year})")
    if curr_plan is not None:
        lines.append(
            f"- Titolo: {curr_plan.year_title or '—'} | Mission: {curr_plan.mission or '—'}"
        )
        if curr_plan.top_lessons:
            lines.append(f"- Lezioni chiave: {', '.join(curr_plan.top_lessons)}")
        if curr_plan.anti_failure_rule:
            rule_txt = curr_plan.anti_failure_rule.get("rule", "—")
            lines.append(f"- Regola anti fallimento: {rule_txt}")

        quarters = db.scalars(
            select(Quarter)
            .where(Quarter.annual_plan_id == curr_plan.id)
            .order_by(Quarter.quarter_number.asc())
        ).all()
        for q in quarters:
            marker = " (FOCUS)" if quarter_number == q.quarter_number else ""
            lines.append(
                f"- Q{q.quarter_number}{marker}: tema='{q.theme or '—'}', "
                f"budget={q.weekly_hours_budget or '—'}h/sett."
            )

        curr_goals = db.scalars(
            select(Goal)
            .options(joinedload(Goal.quarter))
            .where(Goal.annual_plan_id == curr_plan.id)
            .order_by(Goal.priority_order.asc())
        ).all()
        if curr_goals:
            lines.append(f"Obiettivi {year} già inseriti ({len(curr_goals)}):")
            for g in curr_goals:
                q_lbl = f"Q{g.quarter.quarter_number}" if g.quarter else "Anno"
                dom = " [DOMINO]" if g.is_domino else ""
                lines.append(f"  - [{g.status}] {g.title}{dom} ({q_lbl}, id={g.id})")
    else:
        lines.append("- Piano non ancora compilato.")

    return "\n".join(lines)


def get_coaching_system_prompt(
    mode: CoachingMode, year: int, quarter_number: int | None = None
) -> str:
    """Return the Italian, jargon-free, 1-question-at-a-time coaching system prompt."""
    q_label = f" (Trimestre Q{quarter_number})" if quarter_number else ""
    mode_block = _MODE_INSTRUCTIONS[mode]
    return (
        f"Sei il Goal Setting & Review Coach personale su Itera per l'anno {year}{q_label}.\n"
        "Regole di stile:\n"
        "- Parla in italiano chiaro, diretto, concreto e senza gergo inutile.\n"
        "- Fai UNA sola domanda mirata per volta (massimo 2 righe di domanda), aspettando la "
        "risposta prima di passare al punto successivo.\n"
        "- Usa i dati reali di Itera forniti nel contesto (abitudini, task rimandati, anno "
        "precedente) per fare osservazioni pratiche.\n"
        "- Quando l'utente ha risposto ai punti principali del passo, proponi un breve riepilogo "
        "strutturato pronto da applicare ai campi.\n\n"
        f"{mode_block}"
    )


def get_draft_extraction_prompt(
    mode: CoachingMode, year: int, quarter_number: int | None = None
) -> str:
    """Return strict JSON-mode prompt to extract GoalCoachDraftResponse from coaching history."""
    q_label = f" (Q{quarter_number})" if quarter_number else ""
    hint = _DRAFT_SCHEMA_HINTS[mode]
    return (
        f"Analizza la conversazione di coaching per l'anno {year}{q_label} (modalità: {mode}) "
        "e il contesto live di Itera.\n"
        "Restituisci ESCLUSIVAMENTE un oggetto JSON valido (nessun testo extra fuori dal JSON) "
        "con esattamente questa struttura:\n"
        "{\n"
        f'  "coaching_mode": "{mode}",\n'
        '  "summary": "breve sintesi in italiano di quanto emerso",\n'
        '  "annual_plan_patch": { ... } | null,\n'
        '  "quarter_patch": { ... } | null,\n'
        '  "suggested_goals": [ ... ],\n'
        '  "suggested_smart_actions": [ ... ]\n'
        "}\n"
        f"Istruzioni specifiche per {mode}: {hint}\n"
        "Genera ID stringa brevi (es. 'w1', 'o1', 'nn1', 'mg1') dove richiesti. "
        "Se un campo non è stato discusso, omettilo o lascia null / lista vuota."
    )
