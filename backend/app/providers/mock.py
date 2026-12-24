import json
import re

from app.providers.base import ChatMessage, LLMResponse, TokenUsage, ToolCall, ToolDefinition

_LEISURE_LINE_RE = re.compile(
    r"\[leisure_id:([0-9a-fA-F-]+)\]\s*\((\w+)\)\s*(.+)"
)


def _extract_leisure_candidates(prompt_text: str) -> list[dict[str, str]]:
    """Extract active/backlog leisure items formatted by build_leisure_context."""
    candidates: list[dict[str, str]] = []
    current_section = "backlog"
    for line in prompt_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("### In Corso"):
            current_section = "in_progress"
            continue
        if stripped.startswith("### In Pausa"):
            current_section = "paused"
            continue
        if stripped.startswith("### Backlog"):
            current_section = "backlog"
            continue
        if stripped.startswith("### Storico"):
            current_section = "history"
            continue
        if current_section == "history":
            continue
        match = _LEISURE_LINE_RE.search(stripped)
        if not match:
            continue
        item_id, category, rest = match.groups()
        title = rest
        for marker in (" di ", " [progresso:", " energia:", " (~", " tags:", " note:"):
            title = title.split(marker)[0]
        title = title.strip()
        candidates.append(
            {
                "source": current_section,
                "leisure_item_id": item_id,
                "category": category,
                "title": title,
            }
        )
    return candidates


def _build_leisure_advisor_mock(messages: list[ChatMessage]) -> str:
    combined = "\n".join(m.content for m in messages)
    if "Modalità: backlog_only" in combined:
        mode = "backlog_only"
    elif "Modalità: discover_only" in combined:
        mode = "discover_only"
    else:
        mode = "mix"

    requested_categories: set[str] = set()
    cat_match = re.search(r"Categorie richieste:\s*([^\n]+)", combined)
    if cat_match:
        requested_categories = {
            c.strip().lower() for c in cat_match.group(1).split(",") if c.strip()
        }

    candidates = _extract_leisure_candidates(combined)
    if requested_categories:
        candidates = [c for c in candidates if c["category"] in requested_categories]

    discoveries = [
        {
            "source": "discovery",
            "leisure_item_id": None,
            "title": "Dark Matter",
            "category": "series",
            "creator": "Blake Crouch",
            "reason": "Sci-fi psicologica ad alto coinvolgimento ideale per la serata.",
            "suggested_minutes": 45,
            "energy_level": "medium",
            "tags": ["sci-fi", "thriller"],
        },
        {
            "source": "discovery",
            "leisure_item_id": None,
            "title": "Project Hail Mary",
            "category": "book",
            "creator": "Andy Weir",
            "reason": "Lettura brillante e scorrevole a tema scientifico.",
            "suggested_minutes": 30,
            "energy_level": "low",
            "tags": ["sci-fi", "science"],
        },
        {
            "source": "discovery",
            "leisure_item_id": None,
            "title": "Arrival",
            "category": "movie",
            "creator": "Denis Villeneuve",
            "reason": "Film sci-fi riflessivo e visivamente memorabile.",
            "suggested_minutes": 116,
            "energy_level": "medium",
            "tags": ["sci-fi", "drama"],
        },
        {
            "source": "discovery",
            "leisure_item_id": None,
            "title": "Kurzgesagt — The Egg",
            "category": "video",
            "creator": "Kurzgesagt",
            "reason": "Breve video stimolante perfetto quando hai poca energia.",
            "suggested_minutes": 10,
            "energy_level": "low",
            "tags": ["philosophy", "animation"],
        },
        {
            "source": "discovery",
            "leisure_item_id": None,
            "title": "Hardcore History",
            "category": "podcast",
            "creator": "Dan Carlin",
            "reason": "Narrazione storica coinvolgente da ascoltare in relax.",
            "suggested_minutes": 45,
            "energy_level": "low",
            "tags": ["storia"],
        },
        {
            "source": "discovery",
            "leisure_item_id": None,
            "title": "Learning How to Learn",
            "category": "course",
            "creator": "Barbara Oakley",
            "reason": "Modulo breve ad alto impatto per migliorare lo studio.",
            "suggested_minutes": 25,
            "energy_level": "medium",
            "tags": ["learning"],
        },
        {
            "source": "discovery",
            "leisure_item_id": None,
            "title": "Balatro",
            "category": "game",
            "creator": "LocalThunk",
            "reason": "Partite brevi e strategiche ideali per staccare.",
            "suggested_minutes": 25,
            "energy_level": "low",
            "tags": ["indie", "roguelike"],
        },
    ]
    if requested_categories:
        discoveries = [d for d in discoveries if d["category"] in requested_categories]

    recommendations: list[dict] = []
    if mode in {"mix", "backlog_only"}:
        for cand in candidates[: (2 if mode == "backlog_only" else 1)]:
            recommendations.append(
                {
                    "source": cand["source"],
                    "leisure_item_id": cand["leisure_item_id"],
                    "title": cand["title"],
                    "category": cand["category"],
                    "creator": None,
                    "reason": (
                        "Già nella tua libreria e coerente con il tempo ed energia di stasera."
                    ),
                    "suggested_minutes": 30,
                    "energy_level": "low",
                    "tags": [],
                }
            )

    if mode in {"mix", "discover_only"}:
        needed = 2 if mode == "discover_only" else max(1, 3 - len(recommendations))
        recommendations.extend(discoveries[:needed])

    summary = (
        "Il tuo backlog è vuoto al momento."
        if mode == "backlog_only" and not recommendations
        else "Ecco le proposte calibrate su tempo, energia e gusti per il tuo tempo libero."
    )
    return json.dumps({"summary": summary, "recommendations": recommendations[:3]})


class MockLLMProvider:
    """Deterministic mock provider for tests and offline development."""

    provider = "mock"

    def __init__(self, *, model: str = "mock-1", response_text: str | None = None) -> None:
        self.model = model
        self.response_text = response_text

    async def generate(
        self,
        messages: list[ChatMessage],
        *,
        temperature: float = 0.3,
        json_mode: bool = False,
        tools: list[ToolDefinition] | None = None,
        max_tokens: int | None = None,
    ) -> LLMResponse:
        if self.response_text is not None:
            return LLMResponse(
                content=self.response_text,
                provider=self.provider,
                model=self.model,
                usage=TokenUsage(input_tokens=50, output_tokens=25, total_tokens=75),
            )

        system_text = "\n".join(m.content for m in messages if m.role == "system")
        last_user = next((m.content for m in reversed(messages) if m.role == "user"), "")

        if "Scrivi da 3 a 6 passi brevi e concreti" in last_user:
            return LLMResponse(
                content=(
                    "Definire la lista dei 5 contatti prioritari\n"
                    "Preparare lo script di proposta commerciale\n"
                    "Inviare i messaggi personalizzati entro domani\n"
                    "Fissare le call di follow-up in calendario"
                ),
                provider=self.provider,
                model=self.model,
                usage=TokenUsage(input_tokens=80, output_tokens=40, total_tokens=120),
            )

        if tools and "[TEST_TOOL_LOOP]" in last_user:
            # Find tool messages after the last user message
            last_user_idx = max(
                (i for i, m in enumerate(messages) if m.role == "user"),
                default=-1,
            )
            recent_tool_names = {
                m.name for m in messages[last_user_idx + 1 :] if m.role == "tool" and m.name
            }
            if "get_financial_overview" not in recent_tool_names:
                return LLMResponse(
                    content="",
                    provider=self.provider,
                    model=self.model,
                    tool_calls=(
                        ToolCall(id="tc_fin", name="get_financial_overview", arguments={}),
                        ToolCall(
                            id="tc_skill",
                            name="load_skill",
                            arguments={"skillId": "eos_vision"},
                        ),
                        ToolCall(
                            id="tc_mem",
                            name="update_coach_memory",
                            arguments={
                                "key": "coach_memory",
                                "appendNote": "Focus Q4 su clienti enterprise ad alto margine.",
                            },
                        ),
                    ),
                    usage=TokenUsage(input_tokens=150, output_tokens=60, total_tokens=210),
                )
            if "propose_workspace_changes" not in recent_tool_names:
                venture_match = re.search(
                    r"-\s*\[([0-9a-fA-F-]{36})\]",
                    system_text,
                )
                venture_id = venture_match.group(1) if venture_match else "venture-1"
                return LLMResponse(
                    content="",
                    provider=self.provider,
                    model=self.model,
                    tool_calls=(
                        ToolCall(
                            id="tc_prop",
                            name="propose_workspace_changes",
                            arguments={
                                "title": "Piano EOS Q4 · Visione, Rock & Azione Tier A",
                                "rationale": (
                                    "Allinea visione 3 anni, priorità trimestrale "
                                    "e cassa immediata."
                                ),
                                "mutations": [
                                    {
                                        "tableName": "ventures",
                                        "operation": "update",
                                        "recordId": venture_id,
                                        "summary": "Aggiorna target 3 anni della visione",
                                        "payload": {
                                            "vision.target3": "1M ARR con 15 clienti enterprise"
                                        },
                                    },
                                    {
                                        "tableName": "rocks",
                                        "operation": "create",
                                        "recordId": "new_rock_1",
                                        "summary": "Crea Rock Q4: Lancio v2 Enterprise",
                                        "payload": {
                                            "venture_id": venture_id,
                                            "title": "Lancio v2 Enterprise",
                                            "status": "in_linea",
                                        },
                                    },
                                    {
                                        "tableName": "actions",
                                        "operation": "create",
                                        "recordId": "new_act_1",
                                        "summary": "Crea azione Tier A: Contattare 5 prospect",
                                        "payload": {
                                            "venture_id": venture_id,
                                            "title": "Contattare 5 prospect Tier A",
                                            "tier": "A",
                                            "estimated_value": 3000,
                                        },
                                    },
                                ],
                            },
                        ),
                    ),
                    usage=TokenUsage(input_tokens=220, output_tokens=90, total_tokens=310),
                )
            return LLMResponse(
                content=(
                    "1. Ho analizzato il quadro finanziario e salvato la nota strategica in "
                    "MEMORY.md.\n"
                    "2. Ho preparato la proposta con visione 3 anni, Rock Q4 e azione Tier A "
                    "da €3.000: clicca **Applica** per confermare."
                ),
                provider=self.provider,
                model=self.model,
                usage=TokenUsage(input_tokens=320, output_tokens=140, total_tokens=460),
            )

        if tools:
            return LLMResponse(
                content=(
                    "1. Concentrati oggi sulla prima azione Tier A per generare cassa immediata.\n"
                    "2. Verifica la Scorecard settimanale prima della riunione L10."
                ),
                provider=self.provider,
                model=self.model,
                usage=TokenUsage(input_tokens=180, output_tokens=60, total_tokens=240),
            )
        if json_mode and "went_well_draft" in last_user:
            content = json.dumps(
                {
                    "summary": "Settimana produttiva con focus sulle priorità principali.",
                    "went_well_draft": "Completamento costante delle attività ad alta priorità.",
                    "stop_doing_draft": (
                        "Rimandare attività complesse senza spezzarle in micro-passi."
                    ),
                    "start_doing_draft": "Bloccare 45 minuti al mattino per il lavoro profondo.",
                    "suggested_weekly_goals": [
                        "Chiudere i task P1 scaduti",
                        "Avanzare sull'obiettivo principale del trimestre",
                    ],
                }
            )
        elif json_mode and "leisure_item_id" in system_text:
            content = _build_leisure_advisor_mock(messages)
        elif json_mode:
            content = json.dumps(
                {
                    "summary": "Ecco le attività più adatte al tuo contesto attuale.",
                    "recommendations": [
                        {
                            "task_id": None,
                            "title": "Revisiona le priorità di oggi",
                            "reason": "Allineamento rapido con gli obiettivi del trimestre.",
                            "suggested_minutes": 25,
                        }
                    ],
                }
            )
        else:
            content = "Concentrati prima sulle attività P1 di oggi e sfrutta gli slot liberi."

        return LLMResponse(content=content, provider=self.provider, model=self.model)

    async def healthcheck(self) -> tuple[bool, str]:
        return True, "Mock provider pronto."
