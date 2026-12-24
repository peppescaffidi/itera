# Privacy & Data Architecture

Itera Community is designed around **data ownership** and **100% local execution** for single-user self-hosting.

---

## 1. Self-Hosted (Local / Docker)

When you run Itera Community on your own machine or private server (via `docker run`, `docker compose`, or a local source checkout):

- **100% Local Execution:** All application data stays on your own hardware and volumes.
- **Zero Telemetry:** Itera sends no analytics, crash reports, usage telemetry, or tracking pings to the author or third parties.
- **Direct Control:** You directly own and manage:
  - Your database (SQLite file or local PostgreSQL instance).
  - Your Markdown Wiki files on local disk (or your own configured storage).
  - Your optional **BYOK (Bring Your Own Key)** AI provider credentials (e.g., local Ollama, OpenAI, Anthropic, or Gemini).
  - Optional third-party integrations (Google Calendar, Spotify, Apple Health exports), which only communicate with those providers when you explicitly configure and authorize them.

---

## 2. Local Secret Encryption

Sensitive credentials stored in your local database—such as BYOK AI API keys and Google Calendar / Spotify OAuth tokens—are encrypted at the application layer using **keys derived via HKDF and Fernet** symmetric encryption from your `APP_SECRET_KEY` before persistence.

---

## 3. Data Portability

You have direct filesystem and database access to all your tasks, projects, goals, habits, Markdown notes, places, and leisure items at all times, and can back up or export your data whenever you choose.
