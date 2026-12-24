# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability in Itera, **please do not open a public GitHub issue**.

Instead, please report it responsibly by contacting the maintainer directly:

- **GitHub Security Advisories:** Use the **Security → Advisories → Report a vulnerability** tab on the [peppescaffidi/itera](https://github.com/peppescaffidi/itera) repository.
- **Direct Contact:** Reach out to Giuseppe Scaffidi ([@peppescaffidi](https://github.com/peppescaffidi)) with a clear description of the issue, reproduction steps, and potential impact.

We will acknowledge receipt promptly and work to investigate, patch, and coordinate disclosure before any public announcement.

---

## Security Architecture Summary

- **Single-User Local Execution:** Itera Community is designed for single-user local and self-hosted deployments. If you expose your instance beyond localhost, place it behind an authenticating reverse proxy with HTTPS/TLS.
- **Secret Encryption at Rest:** User-supplied secrets (BYOK AI API keys, Google Calendar OAuth tokens, Spotify OAuth tokens) are encrypted using keys derived via **HKDF** and **Fernet** symmetric encryption (`APP_SECRET_KEY`) before being stored in the database.
- **CORS & Transport Security:** Configurable `CORS_ORIGINS` and `FRONTEND_URL` restrict cross-origin browser access to trusted origins.
