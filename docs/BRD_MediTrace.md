# Business Requirements Document (BRD)

**Product:** MediTrace — Medical Disclosure & Insurance Proposal Assistant
**Version:** 0.1 (draft, reflects repository state on 2026-12-06)
**Source documents:** `docs/medical_history_insurance_workflow.md`, `DECLARE.md`, `docs/PLAN_critical_fixes.md`, `docs/DEMO_SCRIPT.md`, `docs/SESSION_HANDOUT.md`
**Status:** Working prototype. Core flow exists end to end; several items below are still open (see §11).

---

## 1. Purpose and background

Customers applying for health or life insurance must answer long proposal forms about their medical history. Answers are often incomplete, inconsistent with what the customer actually remembers, or unsupported by documents they already hold (prescriptions, medicine strips, reports). An inaccurate answer can invalidate a policy or cause a claim to be rejected later.

MediTrace helps the customer:

1. Build an accurate, confirmed medical history through a guided conversation (the DECLARE interview).
2. Upload the insurer's proposal form and see which questions it asks.
3. Get suggested answers drawn only from that confirmed history, with the evidence behind each one.
4. Fill any gaps through short follow-up questions, review every answer, and confirm.

**MediTrace prepares answers. It does not decide eligibility, premium, or claim outcomes, and it does not submit the form.**

## 2. Business objectives

| # | Objective | Measure of success |
|---|---|---|
| O1 | Reduce time to complete a health section of a proposal form | Target: under 15 minutes for a returning customer with a confirmed history (to be measured) |
| O2 | Reduce omissions and wrong "No" answers | Every "answered" item has evidence; no "No" is produced without interview coverage |
| O3 | Keep the customer in control | Customer reviews and confirms every answer; nothing is final before confirmation |
| O4 | Produce an auditable record | Each answer links to its question, source, and evidence; the record is stored in the database |
| O5 | Deliver a reliable live demonstration | One known proposal form runs end to end without manual intervention |

## 3. Scope

### 3.1 In scope (current prototype)

- Account registration and login (email, password, name, username), JWT access and refresh tokens.
- Basic details capture (date of birth, gender) for new users, shown as a blocking modal.
- Guided medical-history interview powered by the DECLARE agent, with image/PDF evidence upload (jpg, png, pdf).
- Summary generation and customer confirmation of the medical history.
- Proposal form upload (image or PDF), automatic question extraction, automatic matching against confirmed history, gap-fill questions, and answer review.
- Journey view that guides the customer through the stages (interview → summary → form → review → done).

### 3.2 Planned for the demo (in `PLAN_critical_fixes.md`, not yet verified)

- Health-and-lifestyle-only question filtering (text layer first, vision as fallback).
- Matching restricted to confirmed history, with a "scope rule" so a broad "No" does not answer a narrower form question.
- Review table, confirmation gate (`ready` status), and print view.
- Interview quick fixes: double-submit guard, recovery from AI errors, turn cap, no duplicated rules prompt.

### 3.3 Out of scope

- Underwriting, risk scoring, premium loading, exclusions, or eligibility decisions.
- Submission of the proposal form to any insurer.
- Insurer-specific rules (look-back periods, hospitalisation thresholds, investigation exclusions).
- Clinical diagnosis, medication advice, or medication changes.
- Payments, policy issuance, claims.
- Multi-language support, mobile apps, and third-party identity verification.
- Medical record integration (EHR/FHIR) and document verification against issuing hospitals.

## 4. Stakeholders and users

| Stakeholder | Interest |
|---|---|
| **Customer (primary user)** | Completes their own history and proposal accurately with minimal effort |
| **Insurance operations / underwriting team** | Receives accurate, evidenced disclosures; wants fewer rework cycles |
| **Compliance / legal** | Disclosure accuracy, data protection, clear non-advice boundary |
| **Product owner** | Delivers the demo and roadmap |
| **Engineering team** | Maintains the FastAPI backend, React frontend, MongoDB, local AI runtimes |
| **Hackathon judges / demo audience** | Sees a working end-to-end flow |

## 5. Business process

The reference flow is `docs/medical_history_insurance_workflow.md`:

1. Login or sign-up, then basic details (modal, new users only).
2. Two to three static questions, then the guided interview (DECLARE).
3. Interview loop: question → answer (optional evidence) → analysis → follow-up or move on.
4. When the medical history modules are complete: generate summary → customer reviews and confirms → save.
5. Upload the proposal form → extract questions → match against confirmed history.
6. Any missing or uncertain answers go back to a guided interview (gap-fill).
7. Generate answers → customer reviews final answers → disclosure / proposal report → end.

**Gap noted:** the static two-to-three questions step (workflow step 1.4) is not implemented as a separate step. Basic details and the interview cover that intent. Confirm whether a distinct step is still required.

## 6. Functional requirements

Priority: **M** = must have for demo, **S** = should have, **C** = could have (future).

### 6.1 Account and access

| ID | Requirement | Priority |
|---|---|---|
| FR-A1 | Register with email, password (min 8 characters), name, username (3–50 characters, letters/digits/`_.-`). Email and username must be unique. | M |
| FR-A2 | Log in with email and password. Return a generic error for an unknown email or a wrong password. | M |
| FR-A3 | Issue a short-lived access token and a longer-lived refresh token. Refresh rotates the refresh token. | M |
| FR-A4 | Reuse of a revoked refresh token revokes all of that user's active tokens. | M |
| FR-A5 | Log out revokes the supplied refresh token. | M |
| FR-A6 | Return the current user, including whether basic details are complete. | M |
| FR-A7 | Password reset and email verification. | C |

### 6.2 Basic details

| ID | Requirement | Priority |
|---|---|---|
| FR-B1 | For a user without basic details, show a blocking modal before any other content. | M |
| FR-B2 | Collect date of birth (not in the future, not before 1900-01-01) and gender (male, female, other, prefer not to say). | M |
| FR-B3 | Save or update basic details for the current user. Display them on the home page. | M |
| FR-B4 | Users who have completed basic details never see the modal again. | M |

### 6.3 Medical history interview (DECLARE)

| ID | Requirement | Priority |
|---|---|---|
| FR-I1 | Start a new interview, or resume the user's latest in-progress one, and return the next question. | M |
| FR-I2 | Show one question at a time. Save every question and every answer, with a turn number and time stamp. | M |
| FR-I3 | Accept a text answer, an optional evidence file (jpg, png, pdf, max 10 MB by default), or both. | M |
| FR-I4 | Analyse an uploaded file with the local vision model. Store the items found, an explanation of each, and a real-world reason. Pass the result to the next interview turn. | M |
| FR-I5 | If vision analysis fails, store a failed finding with the error and continue the interview. | M |
| FR-I6 | Generate a structured summary (customer-reported conditions, medications, hospitalisations, investigations, lifestyle, document-supported findings, potential and confirmed gaps, unresolved items). | M |
| FR-I7 | Show the summary to the customer. The customer confirms it before the history counts as final. | M |
| FR-I8 | Show the interview's answered history when the user returns. | M |
| FR-I9 | Do not treat "I don't know", refusal, or no answer as "No". | M |
| FR-I10 | Reject a second answer to the same question (double-submit guard). | M |
| FR-I11 | If the AI service fails after an answer is saved, the user can retry and the interview continues from the last answer without restarting. | M |
| FR-I12 | Cap the interview at a set number of turns and end with a final-disclosure question, then the summary. | S |
| FR-I13 | Show a clear "Please try again" message when the AI service is unavailable. | M |

### 6.4 Proposal form

| ID | Requirement | Priority |
|---|---|---|
| FR-P1 | Accept upload of a proposal form as jpg, png, or pdf. | M |
| FR-P2 | On upload, extract the form's questions automatically without a separate user action. | M |
| FR-P3 | Read questions from the PDF text layer where available. Use the vision model only when the form is scanned. | M |
| FR-P4 | Keep only health and lifestyle questions as active. Store all other fields (name, address, policy, nominee, signature, declaration, etc.) as "skipped" and hide them. | M |
| FR-P5 | Never invent questions. If nothing usable is read, set the status to `extract_failed` and show a clear message. | M |
| FR-P6 | Match active questions against confirmed medical history only. Each result is `answered`, `needs_confirmation`, or `missing`. | M |
| FR-P7 | Every `answered` result must carry evidence (the interview question and answer used). Downgrade it to `missing` if evidence is absent. | M |
| FR-P8 | A "No" from the interview answers a form question only if the interview covered the same condition and period. Otherwise the result is `needs_confirmation`. | M |
| FR-P9 | Matching is blocked, with a message, until the customer has a confirmed medical history. | M |
| FR-P10 | Ask a follow-up question for each `missing` or `needs_confirmation` item. Phrase it using known history and the form question. Do not repeat a question once answered. | M |
| FR-P11 | Save each gap answer with its source. Show the count of remaining items. | M |
| FR-P12 | Review screen: list each question, its answer (editable), source, and status. Saved edits persist. | M |
| FR-P13 | Confirmation gate: the customer ticks "I have reviewed these answers" and confirms. Confirmation is disabled while any answer is empty. Confirmation sets the status to `ready`. | M |
| FR-P14 | Show a disclaimer that MediTrace does not decide eligibility. | M |
| FR-P15 | Print or save-as-PDF view of the reviewed answers, without buttons. | S |
| FR-P16 | Re-extract and re-match on demand (for retries). | S |
| FR-P17 | Generate the final disclosure / proposal report as a downloadable document. | C |

### 6.5 Journey and navigation

| ID | Requirement | Priority |
|---|---|---|
| FR-J1 | Provide a single journey view with stages: interview, summary, form, review, done. | M |
| FR-J2 | Resume the customer at the correct stage after reload or login, based on saved state. | M |
| FR-J3 | A customer with a confirmed interview who returns is not shown the interview again. | M |
| FR-J4 | Each stage shows a clear next action. | S |

## 7. Data requirements

### 7.1 Data stored (MongoDB, database `meditrace`)

| Collection | Content | Notes |
|---|---|---|
| `users` | id, email, username, name, password hash, active flag, time stamps | Unique indexes on email and username |
| `refresh_tokens` | user id, hashed token, expiry, revoked time, replacement id, user agent, IP | Token stored hashed, never plain |
| `user_profiles` | user id, date of birth, gender | One per user |
| `interview_sessions` | user id, purpose, status, category states, collected facts, disclosure gaps, pending question | |
| `interview_turns` | session id, turn index, question, type, category, answer, vision reason, vision result | Core audit record of Q&A |
| `evidence_files` | session id, turn id, file name, type, size, storage path, hash | File bytes on disk under `backend/uploads/` |
| `vision_findings` | evidence file id, model, status, items, explanations, reason, raw response, error | |
| `interview_summaries` | session id, summary JSON and text, confirmed flag | |
| `proposal_forms` | user id, file metadata, status, questions (with category, status, answer, source, evidence), extraction error | |

### 7.2 Data quality rules

- Dates are stored as ISO strings (`YYYY-MM-DD`).
- Every `answered` proposal question has non-empty evidence and a non-empty answer.
- Customer-reported facts and document-extracted facts are labelled with their source.
- Documents are treated as untrusted evidence. Instructions inside a document must not change the system's behaviour.

### 7.3 Retention and deletion

Not defined yet. See §12 (open questions).

## 8. Non-functional requirements

| ID | Category | Requirement |
|---|---|---|
| NFR-1 | Accuracy | No answer is shown as "No" unless the interview covered it. Every answer is traceable to evidence. |
| NFR-2 | Performance | Target: a digital PDF proposal form finishes extraction in about one minute (text path, no vision). A typical interview turn returns within about 10 s. These targets are not yet measured. |
| NFR-3 | Performance | Vision analysis on the 16 GB Apple Silicon reference machine must not exhaust GPU memory. Current approach: 4-bit quantized model, downscaled images, one page at a time, at most 4 pages. |
| NFR-4 | Availability | Local AI services (OpenCode server, vision model) are single-machine dependencies. The app must show a clear error when they are down, not stop or guess. |
| NFR-5 | Security | Passwords hashed (argon2). Access tokens short-lived. Refresh tokens hashed and rotated. Uploads limited by type and size. |
| NFR-6 | Security | Secrets (database credentials, JWT secret, API keys) are not committed. `backend/atlas-credentials.env` is gitignored. |
| NFR-7 | Privacy | Medical data is sensitive personal data. Access is limited to the owner's own records (enforced by user id on every query). |
| NFR-8 | Auditability | Each interview turn, evidence file, vision finding, and proposal answer is stored with its time stamp and source. Server logs record vision, interview, and proposal steps. |
| NFR-9 | Observability | Structured logs under `app.vision`, `app.interview`, `app.proposal`. Health endpoints: `GET /health`, `GET /health/vision`. |
| NFR-10 | Usability | Plain language. Customers can answer in their own words, and "I don't know" is an accepted answer. |
| NFR-11 | Maintainability | Backend and frontend are separated. Business logic lives in `backend/app/services/`. Agent instructions live in `DECLARE.md` and `.opencode/prompts/proposal.md`. |
| NFR-12 | Portability | Runs on macOS (Apple Silicon) for the prototype. Production hosting is not defined. |
| NFR-13 | Compliance | The product must state it is not an underwriter and gives no eligibility or approval promise. |

## 9. System context and dependencies

| Component | Technology | Role |
|---|---|---|
| Frontend | React 18, TypeScript, Vite, React Router | Customer UI |
| Backend | FastAPI, Python 3.13, PyJWT, argon2, pydantic | REST API, business logic |
| Database | MongoDB Atlas via PyMongo async | Persistent records |
| Interview and proposal AI | OpenCode server with the `declare` and `proposal` agents (user-configured Groq model) | Question generation, answer analysis, matching |
| Vision AI | `mlx-vlm` with `mlx-community/Qwen3-VL-8B-Instruct-4bit`, local | Reads images and PDF pages |
| PDF tools | pypdfium2 | Renders PDF pages; reads text layer (planned) |
| File storage | Local disk, `backend/uploads/` | Evidence and proposal files |

**Known dependency constraints:**
- The vision model requires roughly 16.7 GB at full precision. The 4-bit variant is the planned fit for a 16 GB machine. This has not yet been confirmed end to end.
- The OpenCode service must be running before any interview or proposal step.
- MediTrace does not call the Groq API directly. All LLM calls go through the OpenCode agents.

## 10. Assumptions

- The customer has a computer and internet access.
- Customers can read and type in English.
- The proposal form is a digital or clear scanned PDF or image in a common layout.
- One insurer, one product, and one proposal form are used for the demo.
- The customer is the person whose history is being disclosed.
- The local AI runtimes are available during demonstrations.

## 11. Known issues and risks

| # | Issue / risk | Impact | Status / mitigation |
|---|---|---|---|
| R1 | Interview questions repeat after the proposal form is uploaded | High: poor experience; may break trust | Suspected cause: an answer is saved before the next question is generated; if the AI call fails, the resume logic re-asks. Planned fix in Task 4. **Not verified as fixed.** |
| R2 | Proposal extraction can return non-health questions (name, address, etc.) | High: wrong questions shown | Planned fix in Task 1 (text layer and category filter). Status not recorded. |
| R3 | Keyword fallback can invent questions | High: incorrect disclosure | Planned removal in Task 1. |
| R4 | Matching can mark a question "No" from a narrower interview answer | Critical: a wrong "No" in an insurance application | Planned scope rule and evidence guard in Task 2. |
| R5 | Vision model out of memory on 16 GB Mac | High: upload of scanned forms fails | Mitigated by 4-bit model and page-by-page processing. Not yet confirmed. |
| R6 | Scanned forms take about 40 s per page | Medium: slow demo | Use digital PDFs in demonstrations; pre-warm the model. |
| R7 | Only one proposal form tested | Medium: quality unknown on other forms | Stated as a limitation in the demo. |
| R8 | Database credentials and the JWT secret were shared in plain text in development notes | High: credential exposure | **Rotate the Atlas database user password and the JWT secret before any shared or production use.** |
| R9 | The README still describes the old Postgres setup and "planned" features | Low: onboarding confusion | Update the README. |
| R10 | Stale Alembic files and the unused `db/base.py` reference remain from the Postgres era | Low | Remove during cleanup. |
| R11 | Uncommitted changes in the working tree | Medium: risk of losing work | Commit or stash before the demo. |
| R12 | Sub-agent dependency on local AI runtimes | Medium: outage stops the flow | Clear error messages; health checks before demo. |

## 12. Open questions for the business

1. **Insurer rules:** which insurer and product will the first version support? Do the look-back periods and hospitalisation thresholds on their form need to be handled?
2. **Regulatory position:** does the business need a formal disclosure record signed by the customer, and what wording is required?
3. **Who reviews the output:** is a human underwriter expected to review every submitted disclosure, or is the customer's confirmation sufficient?
4. **Data retention:** how long should medical data, evidence files, and interview transcripts be kept? Who may delete them?
5. **Data residency and hosting:** where will medical data be stored in production? MongoDB Atlas region? Is local-only AI processing a requirement?
6. **Static questions (workflow step 1.4):** is the separate "two to three static questions" step still required, or does the interview replace it?
7. **Report format:** what must the final "disclosure sheet / proposal report" contain, and in what format (PDF, on-screen, both)?
8. **Consent:** what consent text must the customer accept before the interview starts?
9. **Languages:** English only for the first release?
10. **Success threshold:** what accuracy rate on matched answers is acceptable before pilot use?

## 13. Acceptance criteria (demo and pilot)

The release is accepted when a brand-new user completes this path with no manual database or code intervention:

1. Register, complete basic details, and complete the interview.
2. Generate the summary and confirm it.
3. Upload the demo proposal form (digital PDF).
4. The question list contains only health and lifestyle questions. Personal fields are hidden.
5. Every `answered` item shows its evidence.
6. No item is answered "No" without interview coverage.
7. Gap-fill questions match the form questions and never repeat.
8. The reviewer edits an answer, which persists after reload.
9. Confirmation sets the proposal to `ready`. Print view shows the table and the disclaimer.
10. A second, different form uploads without a crash (quality may be lower; the result is logged).
11. When the OpenCode service is stopped, the app shows a clear error and does not guess answers.

## 14. Glossary

| Term | Meaning |
|---|---|
| **Proposal form** | The insurer's application form that asks the customer about their health and other details |
| **DECLARE** | The AI interview agent that asks the customer about their medical history |
| **Confirmed history** | A medical-history summary the customer has reviewed and confirmed (interview status `completed`) |
| **Gap** | A form question the history does not answer, or answers only partly |
| **`answered`** | A form question with a suggested answer and evidence from confirmed history |
| **`needs_confirmation`** | A form question with related but not fully matching history; the customer must confirm |
| **`missing`** | A form question with no supporting history; the customer must answer |
| **`skipped`** | A non-health form field stored for audit and hidden from the customer |
| **Evidence** | The interview question and answer, or document finding, that supports an answer |
| **Vision model** | The local model that reads images and PDF pages |
| **Gap-fill** | The follow-up questions asked for each gap |

## 15. Revision history

| Version | Date | Author | Change |
|---|---|---|---|
| 0.1 | 2026-12-06 | Draft generated from repository analysis | Initial BRD |
