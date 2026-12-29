from __future__ import annotations

import json
from datetime import date, timedelta

from app.models.annual_plan import AnnualPlan
from app.models.goal import Goal
from app.models.habit import Habit
from app.models.task import Task, TaskStatus
from app.models.weekly_review import WeeklyReview, default_checklist_state
from app.providers.base import ChatMessage, LLMResponse
from app.services.goal_coach_prompts import (
    CoachingMode,
    build_goal_setting_context,
    get_coaching_system_prompt,
    get_draft_extraction_prompt,
)


def test_build_goal_setting_context_includes_live_data(db_session):
    # Previous year plan + goal
    prev_plan = AnnualPlan(year=2026, year_title="Anno 2026", mission="Crescere")
    db_session.add(prev_plan)
    db_session.flush()
    db_session.add(
        Goal(
            annual_plan_id=prev_plan.id,
            title="Correre maratona",
            status="partial",
            outcome_notes="Fermato a 30km per infortunio",
        )
    )

    # Current year plan + goal
    curr_plan = AnnualPlan(year=2027, year_title="Anno 2027", top_lessons=["Riposa di più"])
    db_session.add(curr_plan)
    db_session.flush()
    db_session.add(
        Goal(
            annual_plan_id=curr_plan.id,
            title="Lanciare Itera Pro",
            status="active",
            is_domino=True,
        )
    )

    # Chronically postponed task (postpone_count >= 3)
    db_session.add(
        Task(
            title="Rinnovare assicurazione",
            status=TaskStatus.ACTIVE.value,
            postpone_count=4,
        )
    )

    # Recent weekly review
    db_session.add(
        WeeklyReview(
            week_start_date=date.today() - timedelta(days=date.today().weekday()),
            status="completed",
            checklist_state=default_checklist_state(),
            went_well="Focus mattutino costante",
            stop_doing="Controllare email prima delle 10",
            weekly_goals=[],
        )
    )

    # Active habit
    db_session.add(
        Habit(
            title="Meditazione",
            cadence_type="daily",
            target_value=1,
            status="active",
            start_date=date.today(),
        )
    )
    db_session.commit()

    ctx = build_goal_setting_context(db_session, year=2027, quarter_number=1)
    assert "2026" in ctx
    assert "Correre maratona" in ctx
    assert "Fermato a 30km per infortunio" in ctx
    assert "Rinnovare assicurazione" in ctx
    assert "Focus mattutino costante" in ctx
    assert "Controllare email prima delle 10" in ctx
    assert "Meditazione" in ctx
    assert "Lanciare Itera Pro" in ctx
    assert "Riposa di più" in ctx


def test_coaching_prompts_cover_all_modes():
    modes: list[CoachingMode] = [
        "step1_obstacles",
        "step2_retrospective",
        "step3_direction",
        "step4_goals",
        "step5_smart_actions",
        "step6_one_pager",
        "quarterly_review",
    ]
    for mode in modes:
        sys_prompt = get_coaching_system_prompt(mode, year=2027, quarter_number=2)
        assert "2027" in sys_prompt
        assert len(sys_prompt) > 50
        draft_prompt = get_draft_extraction_prompt(mode, year=2027, quarter_number=2)
        assert "JSON" in draft_prompt


def test_ai_chat_with_coaching_mode_and_draft_extraction(client, monkeypatch):
    captured_calls: list[dict] = []

    class FakeLLM:
        async def generate(
            self,
            messages: list[ChatMessage],
            temperature: float = 0.3,
            json_mode: bool = False,
        ):
            captured_calls.append(
                {
                    "messages": [{"role": m.role, "content": m.content} for m in messages],
                    "json_mode": json_mode,
                }
            )
            if json_mode:
                payload = {
                    "coaching_mode": "step1_obstacles",
                    "summary": "Bozza generata per ostacoli e desideri.",
                    "annual_plan_patch": {
                        "wishes": [
                            {
                                "id": "w1",
                                "text": "Più energia al mattino",
                                "motivation": 9,
                                "plus_one": "Routine serale",
                            }
                        ],
                        "obstacles": [
                            {
                                "id": "o1",
                                "title": "Notifiche serali",
                                "trigger": "Dopo cena",
                                "countermeasure": "Modalità aereo alle 21",
                                "tool": "Itera",
                            }
                        ],
                        "anti_failure_rule": {
                            "rule": "Telefono fuori dalla camera",
                            "start_date": "2027-01-04",
                            "days": [],
                        },
                    },
                    "quarter_patch": None,
                    "suggested_goals": [],
                    "suggested_smart_actions": [],
                }
                return LLMResponse(
                    content=f"```json\n{json.dumps(payload)}\n```",
                    provider="mock",
                    model="mock-1",
                )
            return LLMResponse(
                content="Ottimo! Qual è il primo desiderio che vorresti realizzare nel 2027?",
                provider="mock",
                model="mock-1",
            )

    monkeypatch.setattr(
        "app.api.v1.ai._build_provider", lambda db: (FakeLLM(), {"temperature": 0.3})
    )

    # 1. Chat with coaching_mode
    res = client.post(
        "/api/v1/ai/chat",
        json={
            "message": "Voglio iniziare il Passo 1 per il 2027",
            "session_id": "goal_coach_2027_step1",
            "coaching_mode": "step1_obstacles",
            "year": 2027,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["user_message"]["context_type"] == "goal_coach:step1_obstacles"
    assert data["assistant_message"]["context_type"] == "goal_coach:step1_obstacles"
    assert "2027" in captured_calls[0]["messages"][0]["content"]

    # 2. Regular chat without coaching_mode stays context_type="chat"
    res_plain = client.post(
        "/api/v1/ai/chat",
        json={"message": "Ciao", "session_id": "plain_session"},
    )
    assert res_plain.status_code == 200
    assert res_plain.json()["user_message"]["context_type"] == "chat"

    # 3. Extract draft from coaching session
    draft_res = client.post(
        "/api/v1/ai/goal-coach-draft",
        json={
            "coaching_mode": "step1_obstacles",
            "session_id": "goal_coach_2027_step1",
            "year": 2027,
        },
    )
    assert draft_res.status_code == 200
    draft = draft_res.json()
    assert draft["coaching_mode"] == "step1_obstacles"
    assert draft["annual_plan_patch"]["wishes"][0]["text"] == "Più energia al mattino"
    assert draft["annual_plan_patch"]["anti_failure_rule"]["rule"] == "Telefono fuori dalla camera"
    assert captured_calls[-1]["json_mode"] is True
