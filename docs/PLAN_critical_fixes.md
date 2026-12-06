# MediTrace — Hackathon plan (3–5 hours)

**Goal:** one reliable end-to-end demo:
interview → confirmed medical history → upload proposal form → only the **health** questions shown → suggested disclosure answers (with evidence) → customer reviews and confirms.

**Rules for the next 5 hours**
- Fix what breaks the demo. Everything else goes in "Future enhancements" at the bottom.
- No test suite, no new services, no refactors.
- Demo with **one known proposal form** (the `proposal_form.pdf` you already tested), and make that one work well.

## How we test (applies to every task)

**Rule: a task is not finished until its "Verify" checklist passes. Don't start the next task before that.**

- Each task ends with a **Verify** block: a happy-path check, at least one failure-path check, and one thing to look for in the logs or database.
- Use the helper from Task 0 (`backend/scripts/dump_proposal.py <proposal_id>`) to print a proposal's questions, statuses and evidence straight from Mongo. This is faster and more trustworthy than reading the UI.
- Watch the uvicorn log while testing. The log lines to look for are named in each Verify block.
- **Time-box:** if a failed check takes more than 15 minutes to fix, write it in the Test log at the bottom, and move on. Apply the cut order below if you're behind.
- Record every result (pass / fail / skipped) in the **Test log** at the end of this file. That log is also your list of known issues for the demo.

## Time budget (about 4.5 h plus buffer)

| # | Task | Build | Verify | Must-have? |
|---|---|---|---|---|
| 0 | Prep: check the form, demo data, test helper | 15 min | – | yes |
| 1 | Health-only question extraction | 60 min | 15 min | yes |
| 2 | Safe matching | 35 min | 10 min | yes |
| 3 | Gap-fill with context + review screen | 45 min | 15 min | yes |
| 4 | Interview quick fixes | 20 min | 10 min | yes |
| 5 | End-to-end run, fixes, demo script | 40 min | (this is the test) | yes |
| | Buffer | 25 min | | |

If you fall behind, cut in this order: the Task 4 extras, then the review screen's print view, then the Task 3 gap-fill context. Never cut a Verify block for Tasks 1 and 2; they protect the correctness of the answers.

---

## Task 0 — Prep (15 min)

- [ ] **Test helper (5 min):** add `backend/scripts/dump_proposal.py <proposal_id>`. It reads the proposal from Mongo and prints each question with its category, status, answer and evidence, plus the proposal status. Run it with `backend/.venv/bin/python`.
- [ ] Check whether `proposal_form.pdf` has a text layer: open it, try to select text, or run `pypdfium2` `get_textpage().get_text_range()` on it. **This decides Task 1's path.** Digital PDF → use text (fast and exact). Scanned → vision path.
- [ ] Run one interview to the end and **confirm the summary**, so a `completed` session exists for the demo user. Matching in Task 2 only uses confirmed history.
- [ ] Start opencode (`opencode service restart`) and warm the vision model with one throwaway upload, so the first demo upload doesn't pay the model-load time.

---

## Task 1 — Only health questions from the form (60 min build + 15 min verify)

**Why:** the form currently produces non-health "questions" because the wrong prompt is used and nothing filters them.

Files: `backend/app/services/vision_service.py`, `backend/app/services/proposal_service.py`

- [ ] **Text first (25 min).** Add `extract_pdf_text(content)` using `pypdfium2`, one string per page. In `extract_questions`, if the PDF has enough text (say 200+ characters per page), skip vision completely. This also removes the ~43 s per page wait.
- [ ] **Vision fallback (only if the form is scanned) (15 min).** Keep the existing vision call with `max_tokens=2500`. Add a short extra instruction for proposal forms: "Copy every question exactly as written. Do not describe or explain."
- [ ] **One filter call (25 min).** Send the raw text or vision output to the `proposal` agent in one call: "List every question on this form. For each, give `category`: HEALTH, LIFESTYLE (smoking/alcohol/hazardous work), or OTHER." Code keeps only HEALTH and LIFESTYLE. Store OTHER as `status: "skipped"` and don't show it.
- [ ] **Delete the keyword fallback** in `extract_questions` (`proposal_service.py` around lines 141–157). If nothing is extracted, set the status `extract_failed` and show "Couldn't read the form" in the UI. Never make up questions.
**Verify (15 min)**
- [ ] *Happy path:* upload the demo form, then run `dump_proposal.py`. Every active question is health or lifestyle. None is a name, address, phone, nominee, policy, signature or declaration field.
- [ ] *Coverage:* count the health questions on the form by hand. The extracted count is at least ~90% of yours (write both numbers in the Test log).
- [ ] *Skipped fields kept out of the way:* non-health fields exist in the data with status `skipped` and don't appear in the UI list.
- [ ] *Speed:* a digital PDF finishes in about a minute. The log shows the text path and **no** `vision inference start` lines.
- [ ] *Failure path:* upload a non-form file (a photo of a medicine strip). The result is `extract_failed` with a clear message, and **no invented questions**.
- [ ] *Failure path 2:* stop the opencode service, upload the form. You get an error, not a list built from guesses. Then restart it with `opencode service restart`.

**Done when:** all boxes above are ticked, or the failures are logged in the Test log.

---

## Task 2 — Safe matching (35 min build + 10 min verify)

**Why:** a wrong "No" in an insurance application is the most harmful thing this app can do.

File: `backend/app/services/declare_interview_service.py` (`get_confirmed_medical_history`) and `backend/app/services/proposal_service.py` (`match_questions`)

- [ ] **Confirmed history only (10 min).** In `get_confirmed_medical_history`, change the status filter to `["completed"]` only. If there isn't one, the proposal page shows "Finish and confirm your medical interview first" with a link.
- [ ] **Scope rule in the matching prompt (20 min).** Add to the prompt: "A 'No' from the interview only answers a form question if the interview question covered the same conditions and time period. Otherwise return `needs_confirmation`. Never turn missing information into 'No'." Ask for `status` (`answered` / `needs_confirmation` / `missing`), `suggested_answer`, `evidence` (the interview question and answer used), and `reason`.
- [ ] **Code guard (10 min).** If `status == "answered"` but `evidence` is empty, downgrade it to `missing`. Treat `needs_confirmation` like `missing` in gap-fill.
- [ ] **Show evidence (5 min).** The proposal page already shows `source` and `reason`; add the `evidence` text under each answer.

**Verify (10 min)**
- [ ] *Covered question:* a question the confirmed interview clearly answered comes back `answered`, with evidence text shown. `dump_proposal.py` shows the same.
- [ ] *Uncovered question:* a question the interview never asked about (for example diabetes, if the customer was only asked about the heart) comes back `missing`, **not** "No".
- [ ] *Scope check:* a customer "No" to a broad question does not fill a narrower or differently-timed form question. It shows `needs_confirmation`.
- [ ] *Evidence guard:* in the data, every `answered` question has non-empty `evidence`. Check with `dump_proposal.py`.
- [ ] *Confirmed only:* with a user whose interview is only `in_progress` or `review_required`, the proposal page says to finish and confirm the interview first, and no matching runs.
- [ ] *Failure path:* stop opencode and click Re-match. You see the 502 retry message, and the questions are **not** all flipped to `missing`.

**Done when:** all boxes above are ticked, or the failures are logged in the Test log.

---

## Task 3 — Gap-fill and review screen (45 min build + 15 min verify)

**Why:** this is the product's purpose: the user ends with answers they can trust and has checked.

Files: `backend/app/services/proposal_service.py`, `frontend/src/pages/ProposalPage.tsx`

- [ ] **Gap-fill with context (15 min).** In `next_gap_question`, include the confirmed summary text in the prompt, so questions are phrased with what is already known. Treat `missing` and `needs_confirmation` as the gap list.
- [ ] **Review table (30 min).** After gap-fill is done, show a table: question, answer (editable text box), source, status. Saving an edit updates the stored answer (reuse `answer_gap_question`).
- [ ] **Confirmation (10 min).** A checkbox "I have reviewed these answers" and a **Confirm** button that sets the proposal status to `ready`. Disabled while any answer is empty. Add a one-line disclaimer: this tool helps prepare accurate answers; it does not decide eligibility.
- [ ] **Print (5 min).** A "Print / save as PDF" button that calls `window.print()`.

**Verify (15 min)**
- [ ] *Gap-fill:* each gap question is a health question that matches the form question it came from. It does not look like an interview screening question (this was the original bug).
- [ ] *No repeats:* answer every gap question once. The same question never comes back, and the count of remaining questions goes down by one each time.
- [ ] *Saving:* after answering, run `dump_proposal.py`. The answer is stored, with the status `answered` and the source `gap_fill`.
- [ ] *Review table:* edit one answer, save, then re-open the proposal (`GET /api/proposals/{id}` or `dump_proposal.py`). The edit persisted.
- [ ] *Confirm gate:* the Confirm button is disabled while any answer is empty or the checkbox is unticked. After confirming, the proposal status is `ready`.
- [ ] *Print:* the print preview shows the table and the disclaimer, and doesn't include buttons.
- [ ] *Failure path:* stop opencode while a gap question loads. The page shows the original form question as a fallback instead of freezing.

**Done when:** all boxes above are ticked, or the failures are logged in the Test log.

---

## Task 4 — Interview quick fixes (20 min build + 10 min verify)

**Why:** these stop the interview breaking during the live demo.

File: `backend/app/services/declare_interview_service.py`

- [ ] **No repeated rules (5 min).** Call the interview's `chat_json` with `system=""`, because the `declare` agent already carries DECLARE.md. (My earlier change now sends the shorter rules prompt every turn on top of it.)
- [ ] **Double-submit guard (10 min).** Make the "mark answered" update conditional on `answered_at: None`, and reject the request if nothing was updated.
- [ ] **Recover from AI errors (10 min).** On resume with no pending question, pass the **last answered turn** as `latest_answer` (currently `None`) so the next question follows from it. In `submit_answer`, catch the AI error and return a clear 502 "Please try again" message instead of an unhandled error.
- [ ] **Short, always-ending interview (5 min).** Add a turn cap (about 12 for the demo). After it, force the final-disclosure question, then the summary. Send all turns (trimmed to about 200 characters each) instead of the last 8.

**Verify (10 min)**
- [ ] *Double submit:* double-click Submit quickly. Only one answer is saved and the next question appears once.
- [ ] *AI failure:* stop opencode, submit an answer. The page shows the "try again" message. Restart opencode, reload `/interview`. The next question follows from the answer you just gave and the interview does not start over.
- [ ] *Always ends:* run the interview to the turn cap. It reaches the final-disclosure question and then the summary on its own.
- [ ] *Memory:* give a distinctive fact early (for example "I take metformin"), answer about 8 more questions. The fact is not asked about again.
- [ ] *Prompt size:* the opencode request for an interview turn doesn't contain the rules prompt twice.
- [ ] *Regression:* a normal first question still appears for a brand-new user, and a confirmed user sees the "complete" message, not a new interview.

**Done when:** all boxes above are ticked, or the failures are logged in the Test log.

---

## Task 5 — End to end run and demo prep (40 min + buffer)

This task is the final test. Run it on a **brand-new user**, not the one you used during development.

- [ ] Fresh user → onboarding details → interview → generate summary → confirm.
- [ ] Upload the proposal form → health-only list → matching → gap-fill → review → confirm → print.
- [ ] **Pass criteria (all must hold):**
  1. Only health and lifestyle questions are shown.
  2. Every `answered` item shows its evidence.
  3. No question is marked answered "No" without interview coverage.
  4. Nothing repeats in the gap-fill.
  5. The proposal ends in `ready` and prints cleanly.
- [ ] **Regression pass:** upload a second, different form (even a rough one) and make sure nothing crashes. Quality may be lower; that's logged, not fixed.
- [ ] Fix whatever breaks. Time each slow step and note it for the demo.
- [ ] **Write a 2-minute demo script** and rehearse it twice.
- [ ] **Fallback:** record a screen capture of one clean run in case the local models are slow on stage.
- [ ] Update `docs/SESSION_HANDOUT.md` with what works and what's left.

---

## Demo risks

- **Vision speed:** if the form is a scan, expect about 40 s per page. Use the digital PDF, warm the model before the demo, and keep the screen recording ready.
- **opencode or Mongo down:** check `GET /health` and `opencode service status` right before presenting.
- **Model misclassifies a question:** keep one clean, rehearsed form; don't improvise with new forms on stage.

---

## Future enhancements (not for the hackathon)

- Per-page extraction status and "re-extract this page"; handling forms beyond 4 pages.
- Test fixtures and automated extraction/matching tests.
- Feeding the form's health questions into the interview, so it asks for them directly.
- Insurer rules such as look-back periods and hospitalisation thresholds.
- Consistency checks between gap answers and history; confidence thresholds.
- A code-driven interview state machine (category coverage, branch limits).
- Proposal list and `/proposal/:id` URLs; reopen or redo a confirmed interview.
- PDF export, drug lookup table, a faster opencode bridge (fewer subprocess calls, delete old sessions), stricter secrets and upload checks.

---

## Test log (fill in as you go)

| Task | Check | Result (pass / fail / skipped) | Notes (counts, timings, what to fix later) |
|---|---|---|---|
| 1 | Only health/lifestyle questions shown | | |
| 1 | Coverage vs. human count (extracted / on form) | | e.g. 14 / 15 |
| 1 | Digital PDF time, no vision lines | | |
| 1 | Non-form file → `extract_failed`, no invented questions | | |
| 1 | opencode down → error, not guesses | | |
| 2 | Covered question → `answered` with evidence | | |
| 2 | Uncovered question → `missing` | | |
| 2 | Scope check → `needs_confirmation` | | |
| 2 | Every `answered` has evidence | | |
| 2 | Unconfirmed interview → blocked | | |
| 2 | opencode down → 502, no all-missing | | |
| 3 | Gap questions are form-related, no repeats | | |
| 3 | Answers and edits persist | | |
| 3 | Confirm gate and `ready` status | | |
| 3 | Print preview | | |
| 4 | Double submit saves once | | |
| 4 | AI failure recovers without restarting | | |
| 4 | Interview ends at the turn cap | | |
| 4 | Early fact not asked again | | |
| 5 | Full run on a fresh user: all 5 pass criteria | | |
| 5 | Second form doesn't crash | | |
