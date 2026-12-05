# Medical History and Insurance Proposal Workflow

## 1. Start and user onboarding

1. **Start**
2. **User Login / Sign Up**
3. **Basic Details**
4. **Answer 2–3 Static Questions**
5. **Next Step**

After the user completes the initial questions, the workflow proceeds to an **LLM-Based Guided Interview**.

## 2. Medical history completion and guided interview

### Decision: Are the medical history modules complete?

- **Yes:** Continue to [Medical history summary and proposal processing](#3-medical-history-summary-and-proposal-processing).
- **No:** The LLM generates the next question and asks the user to answer it.

### Guided interview loop

1. **LLM Generates Question**
2. **User Answers Question**
3. **LLM Analyses Response**
4. **Decision: Is more information required?**
   - **Yes:** Generate a follow-up question, then return to **User Answers Question**. This loop continues until no further information is required.
   - **No:** Return to the **Medical History Modules Complete?** decision and check whether all medical history modules are complete.

The guided interview can also be entered from **Next Step**. It is additionally used when the proposal-question matching stage identifies missing or uncertain answers.

## 3. Medical history summary and proposal processing

When the medical history modules are complete:

1. **Generate User Medical History Summary**
2. **User Reviews and Confirms History**
3. **Save User History**
4. **Select / Upload Insurance Proposal Form**
5. **Vision LLM**
6. **Extract Proposal Questions**
7. **Match Questions with User History**

### Decision: Are any answers missing or uncertain?

- **Yes:** Send the user to the **LLM-Based Guided Interview** to collect the required information. The interview follows the question-and-answer loop described in [Section 2](#guided-interview-loop).
- **No:** Continue with proposal answer generation.

## 4. Proposal answer generation and report

When there are no missing or uncertain answers:

1. **Generate Proposal Answers**
2. **User Reviews Final Answers**
3. **Generate Disclosure Sheet / Proposal Report**
4. **End**

## 5. Workflow at a glance

```text
START
  |
  v
User Login / Sign Up
  |
  v
Basic Details
  |
  v
Answer 2–3 Static Questions
  |
  v
Next Step
  |
  v
LLM-Based Guided Interview <-------------------------------+
  |                                                        |
  v                                                        |
LLM Generates Question                                     |
  |                                                        |
  v                                                        |
User Answers Question                                      |
  |                                                        |
  v                                                        |
LLM Analyses Response                                      |
  |                                                        |
  v                                                        |
More Information Required?                                 |
  |                                                        |
  +-- Yes --> Generate Follow-up Question -----------------+
  |
  +-- No --> Medical History Modules Complete?
                  |
                  +-- No --> LLM Generates Question
                  |
                  +-- Yes
                       |
                       v
              Generate User Medical History Summary
                       |
                       v
              User Reviews and Confirms History
                       |
                       v
              Save User History
                       |
                       v
              Select / Upload Insurance Proposal Form
                       |
                       v
                   Vision LLM
                       |
                       v
              Extract Proposal Questions
                       |
                       v
              Match Questions with User History
                       |
                       v
              Any Missing or Uncertain Answers?
                       |
                       +-- Yes --> LLM-Based Guided Interview
                       |
                       +-- No
                            |
                            v
                    Generate Proposal Answers
                            |
                            v
                    User Reviews Final Answers
                            |
                            v
                    Generate Disclosure Sheet /
                    Proposal Report
                            |
                            v
                           END
```

## 6. Main components identified in the diagram

- **User onboarding:** Login / sign-up, basic details, and initial static questions.
- **LLM-based guided interview:** Generates questions, analyses user responses, and asks follow-up questions when more information is needed.
- **Medical history processing:** Checks completion, generates a medical history summary, obtains user confirmation, and saves the history.
- **Insurance proposal ingestion:** Accepts a selected or uploaded proposal form and processes it using OCR / a Vision LLM.
- **Question matching:** Extracts proposal questions and matches them against the saved user medical history.
- **Proposal completion:** Generates answers, allows the user to review them, and produces a disclosure sheet / proposal report.

## 7. Decision and loop summary

| Decision | Yes path | No path |
|---|---|---|
| Medical History Modules Complete? | Generate the medical history summary | Continue the LLM-generated question flow |
| More Information Required? | Generate a follow-up question and ask the user again | Recheck whether the medical history modules are complete |
| Any Missing or Uncertain Answers? | Use the guided interview to collect information | Generate proposal answers |

> **Note:** The text above follows the labels and connections shown in the supplied flowchart. The diagram does not specify the exact contents of the static questions, medical history modules, proposal questions, or generated report.
