# MediTrace

Medical history and insurance proposal workflow app.

## Current scope (built)
- **Backend (FastAPI + Postgres):** JWT auth with access + refresh tokens.
  - `POST /api/auth/register` (email, password, name, username)
  - `POST /api/auth/login` (email, password)
  - `POST /api/auth/refresh` (refresh token rotation)
  - `POST /api/auth/logout`
  - `GET /api/auth/me`
- **Frontend (React + TS + Vite):** basic auth UI (register/login/me/logout) wired to the API.

## Planned (not built yet)
- Onboarding (basic details, static questions)
- LLM-guided medical history interview (reusable state machine)
- Medical history summary/confirm/save
- Proposal upload + OCR/Vision extraction + question matching
- Gap-fill interview, answer generation, disclosure/proposal report

See `docs/medical_history_insurance_workflow.md`.

## Prerequisites
- Python 3.11+
- Node.js 18+
- Docker (for Postgres)

## Run locally

### 1) Start Postgres
```bash
docker compose up -d db
```

### 2) Backend
```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # adjust if needed
uvicorn app.main:app --reload --port 8000
```

API: http://localhost:8000 (health: `/health`, docs: `/docs`)

> Dev note: the app auto-creates tables on startup for the current auth scope. Alembic is configured for migrations (`cd backend && alembic revision --autogenerate -m "init" && alembic upgrade head`).

### 3) Frontend
```bash
cd frontend
npm install
npm run dev
```

App: http://localhost:5173

## Auth notes
- Access token: short-lived JWT (Bearer).
- Refresh token: opaque random token, stored hashed in Postgres, rotated on refresh; revoked on logout/reuse.
- Register: `email, password, name, username`. Login: `email, password`.
# bytehackathon
# bytehackathon
