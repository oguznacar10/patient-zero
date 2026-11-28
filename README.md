# VIP Coach – Virtual Interview Patient + autonomous training agent

hackaTUM 2026 · Tracks: **Avelios** (Virtual Interview Patient) + **Reply** (Create an agent that acts)

Medical students need to practise history-taking, but simulated-patient actors are scarce. VIP Coach gives every student
a patient to talk to at 11 pm, and a coach agent that decides on its own what they should practise next.

| Part | Track | What it does |
|---|---|---|
| Virtual patient | Avelios | Live speech-to-speech (OpenAI Realtime over WebRTC). Distinct personalities, lay language, reveals facts only when asked (`volunteer` / `ask` / `ask_specific` per fact), never invents facts. Text fallback. |
| Feedback coach | Avelios | Grades the interview against the hidden case record: critical facts elicited (with quotes), 6 communication skills, missed red flags, structured patient history. |
| Coach agent | Reply | Wakes up by itself after each interview and on a schedule. Reads results, picks or **generates** the next patient for the weak spot, books slots into free calendar gaps (TUMonline iCal) before the exam, messages the student. Tool-using agent on AWS Bedrock. Calendar is subscribable (`.ics`). |
| Case creator | both | One-sentence brief → full validated patient case. |

## Run

```bash
pip install -r requirements.txt
export OPENAI_API_KEY=...            # patient voice (Realtime) + text fallback
export AWS_ACCESS_KEY_ID=... AWS_SECRET_ACCESS_KEY=... AWS_REGION=eu-central-1   # coach agent on Bedrock
uvicorn backend.app:app --port 8000  # open http://localhost:8000
```
Without keys it runs in an offline mock mode. Optional: `BEDROCK_MODEL_ID`, `OPENAI_MODEL`, `OPENAI_REALTIME_MODEL`, `LLM_PROVIDER`, `AGENT_INTERVAL_S`.

## Evaluate

```bash
python -m pytest -q tests
python -m scripts.eval_patient      # no volunteering, disclosure, invented facts, contradictions, jargon, latency per case
```

## Layout
`backend/` FastAPI (patient engine, feedback, agent, case creator, SQLite store) · `frontend/` single-page UI · `cases/` hand-written patients · `scripts/eval_patient.py` evaluation.
