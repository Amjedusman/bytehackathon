# MediTrace demo script (2 minutes, draft)

Rehearse twice before presenting. Time every step on the rehearsal and fill in the **Measured** column. Targets are guesses until measured.

**Before going on stage** (see PLAN Demo risks):
- `GET /health` returns ok, and `opencode service status` is running.
- The model quota is available (a test call answers).
- The vision model is warm: upload one throwaway image.
- The demo user has a **confirmed** interview (status `completed`).
- The screen recording of one clean run is ready as a fallback.

| # | Say / do | Screen | Target | Measured |
|---|---|---|---|---|
| 1 | "Customers have to answer long insurance forms about their health. MediTrace prepares those answers from a medical history they have already confirmed." | Home / login | 10 s | |
| 2 | Show the confirmed medical-history summary. "This is the history the customer confirmed in the interview. Nothing on the form is answered from anything else." | `/interview` summary (confirmed) | 15 s | |
| 3 | Upload the proposal form (PDF). "MediTrace reads the form's own text and keeps only the health and lifestyle questions. Personal details are hidden." | `/proposal` upload | 20 s | |
| 4 | Point at the question list. "Every question shown is a health or lifestyle question. Non-health fields are kept for audit but hidden." | question list | 15 s | |
| 5 | Point at one `answered` item and its evidence. "This answer is supported by the interview question and the customer's answer. MediTrace does not guess." | answered row + evidence | 15 s | |
| 6 | Point at a `missing` or `needs_confirmation` item. "If the interview did not cover it, or only partly covered it, MediTrace asks instead of answering No." | gap question | 15 s | |
| 7 | Answer the gap question. "The follow-up uses what the customer already told us." | gap-fill form | 15 s | |
| 8 | Review table: edit one answer, save. "The customer checks every answer and can edit it before confirming." | review table | 15 s | |
| 9 | Tick "I have reviewed these answers" and click **Confirm**. "The proposal is ready. MediTrace helps prepare answers; it does not decide eligibility." | confirm, status `ready` | 10 s | |
| 10 | Click **Print / save as PDF**. | print preview | 10 s | |

**Closing line:** "Everything you saw came from the customer's confirmed history and the form itself, and the customer confirmed it."

## Fallbacks
- If opencode or the model is slow on stage: play the screen recording of one clean run and narrate over it.
- If a step fails on stage: say what the app did instead (for example the "did not respond" message and the saved answer), then move to the next step.
- If the form is a scan: vision takes about 40 s per page. Use the digital PDF.

## Known gaps to mention if asked
- Only one proposal form has been tested. A second form may give lower-quality results.
- Eligibility, look-back periods and insurer rules are not handled.
