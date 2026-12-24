# Contributing to Itera

Thank you for your interest in contributing to Itera!

## Getting Started

1. **Fork the repository** on GitHub and clone your fork locally.
2. **Create a feature branch** from `main`:
   ```bash
   git checkout -b feat/your-feature-name
   ```
3. **Set up your local environment** following the instructions in [`README.md`](./README.md#local-development-clone--fork).

## Running Tests & Linters

Before opening a pull request, make sure all checks pass locally:

### Backend (`backend/`)
```bash
cd backend
uv sync
uv run ruff check .
uv run alembic upgrade head
uv run pytest -q
```

### Frontend (`frontend/`)
```bash
cd frontend
npm ci
npm run lint
npm test
npm run build
```

## Pull Request Checklist

- [ ] Changes are scoped to a clear, single purpose.
- [ ] New or modified behavior is covered by backend (`pytest`) and/or frontend (`vitest`) tests.
- [ ] Database schema changes include a corresponding Alembic migration (and RLS policies if adding a tenant-scoped table).
- [ ] Linters (`ruff`, `npm run lint`) and builds (`npm run build`) pass without errors.
- [ ] Documentation (`README.md`, `PRIVACY.md`, etc.) is updated if user-facing behavior or configuration changed.
- [ ] No secrets, `.env` files, or local database dumps are committed.

## License Agreement

Itera is **source-available** under the **PolyForm Noncommercial License 1.0.0** with commercial rights reserved (see [`COMMERCIAL_LICENSE.md`](./COMMERCIAL_LICENSE.md)). By submitting a pull request or contribution, you agree that your contributions are licensed under the project's existing license terms.
