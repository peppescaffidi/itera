<p align="center"><img src="frontend/public/itera-logo.png" alt="Itera" width="320" /></p>

# Itera — Personal Life OS & Productivity Workspace

*Source-Available — Free for Personal Use*

Itera is a unified personal productivity and knowledge management workspace built with **FastAPI**, **Next.js**, and **PostgreSQL / SQLite**. It combines GTD workflows, annual/quarterly goal planning, habits, Obsidian-style Markdown notes, and personal life tracking in a single self-hostable application.

---

## Feature Highlights

- **GTD Tasks, Projects & Areas:** Inbox capture, next actions, waiting-for, someday/maybe, projects, and life areas.
- **Goals & Annual/Quarterly Planning:** Long-term vision, annual objectives, and quarterly milestones aligned with daily execution.
- **Weekly Reviews:** Structured weekly review flow to clear your inbox, review projects, and plan the week ahead.
- **Habit Tracker & Streaks:** Daily and weekly habits with streak tracking, streak freezes, and adherence history.
- **Apple Health & Leisure Library:** Track workouts/health metrics alongside books, movies, shows, and games in your leisure library.
- **Places & Location Visits:** Save places, log visits, and explore your personal map.
- **Obsidian-Style Markdown Wiki:** Rich Markdown note editor with `[[wikilinks]]`, backlinks, and local or GCS storage.
- **BYOK AI Assistant:** Bring your own AI key (Ollama local models, OpenAI, Anthropic, Gemini) for planning, coaching, and natural-language capture.
- **Remote MCP Server:** Expose Itera tools over the Model Context Protocol (MCP) for external AI agents and workflows.

---

## Quickstart (Localhost in 30 Seconds)

### Option A: All-in-One Single Container (SQLite)

Run everything (frontend + backend + SQLite persistence) in one container:

```bash
docker run -p 3000:3000 -v itera_data:/data ghcr.io/peppescaffidi/itera:latest
```

Open [http://localhost:3000](http://localhost:3000) in your browser.

### Option B: Docker Compose (PostgreSQL + `pgvector`)

Start the full stack using pre-built GHCR images with zero `.env` configuration required:

```bash
docker compose up -d
```

Open [http://localhost:3000](http://localhost:3000).

---

## Local Development (Clone & Fork)

### Using Docker Compose (Dev Build)

```bash
git clone https://github.com/peppescaffidi/itera.git
cd itera
docker compose -f docker-compose.dev.yml up --build
```

### Manual Setup (Backend + Frontend)

**Backend (Python 3.12 + `uv`):**

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8000
```

**Frontend (Node 20):**

```bash
cd frontend
npm ci
npm run dev
```

**Running Tests:**

```bash
# Backend tests
cd backend && uv run pytest -q

# Frontend tests
cd frontend && npm test
```

---

## Managed Cloud & Pro

Itera Community is free for personal, single-user self-hosting. A separate managed **Itera Cloud & Pro** service—featuring managed hosting, multi-device sync, and the EOS Roadmap—is offered by the author.

---

## Privacy & Security

- **Privacy & Data Architecture:** See [`PRIVACY.md`](./PRIVACY.md) for details on self-hosted zero-telemetry mode and HKDF+Fernet secret encryption.
- **Security Policy:** See [`SECURITY.md`](./SECURITY.md) for responsible vulnerability disclosure and security architecture notes.

---

## License

**Source-Available ([PolyForm Noncommercial License 1.0.0](./LICENSE))**

- **Free** for personal, individual, non-commercial use and personal self-hosting.
- **Commercial use** (business/organizational use, reselling, embedding in commercial products, or offering Itera as a hosted SaaS) requires a separate Commercial License. See [`COMMERCIAL_LICENSE.md`](./COMMERCIAL_LICENSE.md) for details.

> Itera is **source-available**, not OSI-approved open source.
