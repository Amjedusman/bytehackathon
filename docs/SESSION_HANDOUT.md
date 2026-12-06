# MediTrace — Session Handover

## What this project is
Medical history + insurance proposal workflow app (per `docs/medical_history_insurance_workflow.md`).

## Stack
- **Frontend:** React + TypeScript + Vite (`frontend/`)
- **Backend:** FastAPI (`backend/`, Python venv at `backend/.venv`)
- **DB:** MongoDB Atlas via **PyMongo async** (`pymongo.AsyncMongoClient`)
- **Interview LLM:** local `opencode` CLI agent `declare` (configured by user with Groq). Backend calls OpenCode server API (`opencode api`) against warm background service (no `opencode run` per turn).
- **Vision LLM:** local `mlx-vlm` model, default `mlx-community/Qwen3-VL-8B-Instruct-4bit` (`VISION_MODEL` in config). No model change requested except quantized 4-bit for memory.

## What is implemented
### Auth (Mongo)
- `POST /api/auth/register` `{email,password,name,username}`
- `POST /api/auth/login` `{email,password}`
- `POST /api/auth/refresh` `{refresh_token}` (rotation)
- `POST /api/auth/logout`
- `GET /api/auth/me` returns `basic_details_completed`
- JWT access + refresh, refresh token hashed in Mongo, argon2 passwords.

### Basic details (Mongo)
- Modal shown in frontend when `basic_details_completed` is false (new/missing users).
- `GET/PUT /api/onboarding/basic-details` (`date_of_birth`, `gender`).

### DECLARE interview (Mongo)
- `POST /api/interview/start` (start/resume)
- `GET /api/interview/{session_id}`
- `POST /api/interview/{session_id}/answer` (multipart: `turn_id`, `answer_text`, optional `image` jpg/png/pdf)
- `POST /api/interview/{session_id}/summary`, `GET /summary`, `POST /confirm-summary`
- Stores question+answer turns in `interview_turns`; session state in `interview_sessions`.
- Image upload analyzed by local vision service; `vision_reason`/`vision_result` stored on turn and in `vision_findings`; passed to next DECLARE turn.
- Frontend `/interview` shows Q&A, conditional upload, summary.

### Proposal flow (MVP, Mongo)
- `POST /api/proposals/upload` (multipart `file`) — saves file, **auto-extracts questions + auto-matches answers** from saved medical history.
- `POST /api/proposals/{id}/extract`, `POST /{id}/match` (manual retry)
- `GET /api/proposals/{id}/gap-fill/next`, `POST /api/proposals/{id}/gap-fill/answer`
- `GET /api/proposals/{id}`
- Frontend `/proposal`: upload -> auto extract/map -> gap-fill missing questions -> Q&A review.
- Gap-fill answers saved into proposal and pushed into interview `collected_facts`.

## Key files
- Backend entry/config: `backend/app/main.py`, `backend/app/core/config.py`, `backend/app/core/deps.py`
- DB: `backend/app/db/session.py` (PyMongo async client/indexes)
- Auth: `backend/app/api/routes/auth.py`, `backend/app/core/security.py`
- Interview: `backend/app/api/routes/interview.py`, `backend/app/services/declare_interview_service.py`
- Vision: `backend/app/services/vision_service.py` (mlx-vlm, PDF->images via pypdfium2, page-by-page inference)
- LLM bridge: `backend/app/services/llm_service.py` (uses `opencode api` to warm server; creates session/prompt/wait/read messages)
- Proposal: `backend/app/api/routes/proposal.py`, `backend/app/services/proposal_service.py`
- Frontend: `frontend/src/app/App.tsx`, `frontend/src/pages/*`, `frontend/src/features/*`, `frontend/src/api/endpoints/*`

## Env / secrets
- Real Mongo creds are in `backend/atlas-credentials.env` (gitignored, contains secrets; **do not commit**).
- `.env.example` / `backend/.env.example` show required vars (`MONGODB_URI`, `MONGODB_DB_NAME`, JWT, `OPENCODE_*`, `VISION_MODEL`, upload).
- Config loads `.env` and also attempts atlas-credentials env names.

## How to run
```bash
# from repo root
docker not required for Mongo (Atlas used)
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload --port 8000

# frontend
cd frontend
npm run dev
```
Health: `GET /health`, `GET /health/vision`.

## Important recent fixes
- Migrated DB from Postgres/SQLAlchemy to Mongo/PyMongo async.
- Latency: replaced per-turn `opencode run` spawn with warm OpenCode server API calls (`llm_service.py`).
- Vision logs added (`app.vision`, `app.interview`, `app.proposal`) + `/health/vision`.
- PDF vision fixed: render PDF pages to images with `pypdfium2` before mlx-vlm.
- OOM fix: 4-bit model default (`mlx-community/Qwen3-VL-8B-Instruct-4bit`), downscaled images, 1-page-at-a-time inference, max 4 pages, max_tokens 700.
- Proposal upload now auto-extracts and auto-matches.

## Fixed: interview questions repeated after proposal upload
**Root cause:** `llm_service.chat_json()` ignored `system` and always used the `declare` agent, and `opencode.jsonc` loaded DECLARE.md as global `instructions` for every agent. So proposal extract/match/gap-fill got interview-format JSON back: match returned no `matches` (every question marked "missing"), and gap-fill showed DECLARE's fresh screening questions.
**Fix:**
- `opencode.jsonc` defines per-agent prompts: `declare` = `{file:./DECLARE.md}`, `proposal` = `.opencode/prompts/proposal.md`. No global `instructions`. (`.opencode/agents/declare.md` removed; it overrode the JSON config.)
- `chat_json(..., agent=...)` sends `system` text in the message; proposal_service uses `settings.proposal_agent_name`.
- Match failure now raises 502 / sets `extracted_match_failed` instead of marking everything missing; frontend only starts gap-fill when status is `matched`.
- `start_or_resume_interview` returns the confirmed (`completed`) session instead of starting a new interview.
- Gap-fill facts are pushed to the newest review_required/completed session.
- Removed pasted chat text from the end of DECLARE.md (moved to `docs/DECLARE_prompt_optimization_notes.md`).
- After changing opencode config, run `opencode service restart`.

## Other notes / risks
- Full E2E not verified against live Atlas + local opencode/vision runtime in this session; compile/import/tsc checks passed.
- `opencode api`/background service must be running and `declare` agent must exist in project context.
- Vision 4-bit model download may be required on first load.
- Proposal extraction/matching quality depends on the LLM's classification (HEALTH / LIFESTYLE / OTHER). The keyword fallback was removed; if the model fails, the form shows an error instead of guessed questions.
- `backend/atlas-credentials.env` was present in workspace and contains secrets; keep gitignored.

## Critical fixes (docs/PLAN_critical_fixes.md)
Status key: **verified** = live check passed by the user; **offline** = logic checked with a fake DB and stubbed model, live Verify still open.

- **Task 0 (prep):** `backend/scripts/dump_proposal.py <id>` prints a proposal's questions, categories, statuses, answers and evidence from Mongo. Read-only. The demo form is a digital PDF with a text layer. *Interview run and opencode warm-up were manual and are not recorded here.*
- **Task 1 (health-only questions):** **verified.** Digital PDFs are read from their text layer, with no vision call. Scanned files go to vision with a verbatim-copy instruction. One proposal-agent call classifies every question as HEALTH, LIFESTYLE or OTHER. OTHER is stored as `skipped` and hidden. Bare row labels such as "2a" are dropped. The keyword fallback is removed. Failures set `extract_failed` with a message.
- **Task 2 (safe matching):** *offline.* Only `completed` (confirmed) interviews are used. No model call otherwise; status becomes `needs_confirmed_history`. The matcher returns `answered` / `needs_confirmation` / `missing`. An `answered` result without evidence is downgraded to `missing`. Evidence is shown in the UI. Gap-filled answers survive a re-match.
- **Task 3 (gap-fill and review):** *offline.* Gap questions use the confirmed summary as context. Saving a gap answer makes one model call. Review edits go through `POST /api/proposals/{id}/questions/{qid}/answer` with no model call. `POST /api/proposals/{id}/confirm` sets `ready` once every answer is filled. Print uses CSS so only the review table and disclaimer print.
- **Task 4 (interview fixes):** *offline.* The turn is claimed before any slow work, so a double submit saves once. An AI failure returns 502 and keeps the answer; resume asks the next question from the last answer. Past 12 answers, a fixed final-disclosure question is asked, then the interview ends, with no model call. Interview turns send an empty system prompt, because the declare agent already carries DECLARE.md. `declare_interview_service.py` now defines its logger.
- **Task 5 (end-to-end and demo prep):** *not run.* Needs a live opencode model and a brand-new user. See `docs/DEMO_SCRIPT.md`.

### Known issues / open items
- Model quota: the `proposal` agent's model is set in the user's global opencode config. The free model hit its quota; switch to a provider that has quota, or the proposal steps fail with the "did not respond" message.
- Groq token limits: the matching, gap-fill and interview prompts can be large. A per-minute limit can cause 502s; reduce the history sent if this happens.
- Interview retry: after a 502 on submit, reload `/interview`. Re-submitting the same answer returns "already answered".
- Form sub-fields such as "Quantity per day:" are dropped by the classifier prompt. The model may still list some; check with `dump_proposal.py`.
- Test log in `docs/PLAN_critical_fixes.md` is not yet filled in from live runs.
