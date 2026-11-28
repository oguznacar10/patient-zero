# Patient Zero – a voice patient to practise history-taking + an autonomous training coach

hackaTUM 2026 · Tracks: **Avelios** (Virtual Interview Patient) + **Reply** (Create an agent that acts)

Medical students need to practise history-taking, but simulated-patient actors are scarce. Patient Zero gives every student
a patient to talk to at 11 pm, and a coach agent that decides on its own what they should practise next.

Three areas, eight patients: two each in orthopaedics and dermatology, four in internal medicine. Three of them are **second-opinion** cases: the patient arrives with a referral letter from another doctor
who already made a diagnosis, sometimes right, sometimes wrong. The student takes the history, then decides: *I agree* or *I disagree, it is X, because...*.

| Area | Patient | Type | Truth |
|---|---|---|---|
| Orthopaedics | Felix Schröder, 24, boulderer | Second opinion: "wrist sprain" | Scaphoid fracture (previous doctor wrong) |
| Orthopaedics | Markus Vogel, 52, electrician, angry | History-taking, de-escalation | Cauda equina syndrome |
| Dermatology | Monika Seidl, 49, landscape gardener | Second opinion: "harmless mole" | Melanoma (previous doctor wrong) |
| Dermatology | Thomas Reiter, 41, forestry worker | Second opinion: erythema migrans, doxycycline | Previous doctor right; no blood test needed |
| Internal medicine | Gerd Brandl, 58, bus driver | History-taking | Stable angina |
| Internal medicine | Helga Wimmer, 71, retired | History-taking, Extreme | Atypical heart attack |
| Internal medicine | Jonas Becker, 27, software tester, autistic | History-taking, Extreme, adapted communication | Suspected Crohn's disease |
| Internal medicine | Tobias Huber, 34, bakery worker, Down syndrome, with support worker Anna | History-taking, Extreme, adapted communication | Likely hypothyroidism |

| Part | Track | What it does |
|---|---|---|
| Virtual patient | Avelios | Live speech-to-speech (OpenAI Realtime over WebRTC). Distinct personalities, lay language, reveals facts only when asked (`volunteer` / `ask` / `ask_specific` per fact), never invents facts. Text fallback. |
| Feedback coach | Avelios | Scores the second opinion (verdict right/wrong, diagnosis 0–5, reasoning 0–5, the findings that decide it). Grades the interview against the hidden case record: critical facts elicited (with quotes), 6 communication skills, missed red flags, structured patient history. |
| Coach agent | Reply | Wakes up by itself after each interview and on a schedule. Reads results, picks or **generates** the next patient for the weak spot, books slots into free calendar gaps (TUMonline iCal) before the exam, messages the student. Tool-using agent on AWS Bedrock. Calendar is subscribable (`.ics`). |
| Case generator | Reply | Used by the coach (API only, no page): brief + area + "previous doctor right/wrong" → full validated case. |

## Run

```bash
pip install -r requirements.txt
export OPENAI_API_KEY=...            # patient voice (Realtime) + text fallback
export AWS_ACCESS_KEY_ID=... AWS_SECRET_ACCESS_KEY=... AWS_REGION=eu-west-1   # coach agent on Bedrock
uvicorn backend.app:app --port 8000  # open http://localhost:8000
```
Or put the keys in a `.env` file (copy `.env.example`); it is loaded automatically and git-ignored.

Windows PowerShell:
```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env; notepad .env   # paste keys
python -m uvicorn backend.app:app --port 8000   # open http://localhost:8000
```
Without keys it runs in an offline mock mode.

Models are routed by role (override with `LLM_PROVIDER_<ROLE>` = `openai` | `bedrock` | `openrouter`):

| Role | Default | Why |
|---|---|---|
| Voice patient | OpenAI `gpt-realtime-mini` (`OPENAI_REALTIME_MODEL`) | speech-to-speech, low latency, interruptions |
| Text patient, feedback | OpenAI `gpt-4.1-mini` (`OPENAI_MODEL`) | fewest invented facts in our eval |
| Coach agent, case generator | Bedrock `eu.anthropic.claude-haiku-5-5` (`BEDROCK_MODEL_ID`) | tool use, runs on Reply's AWS |

Every LLM call is logged to `data/usage.jsonl` (tokens per provider/model); totals at `GET /api/usage`.

## Evaluate

```bash
python -m pytest -q tests
python -m scripts.eval_patient      # no volunteering, disclosure, invented facts, contradictions, jargon, latency per case
```

Earlier run on the first patient set (3 patients, ~20 scripted questions each, judged by a separate LLM call):

| Case | No volunteering | Facts disclosed when asked | Invented | Contradictions | Jargon | Median latency (text) |
|---|---|---|---|---|---|---|
| Gerd Brandl | 100% | 88% | 0 | 0 | 0 | 694 ms |
| Lukas Meier | 100% | 86% | 0 | 0 | 0 | 725 ms |
| Sabine Hoffmann | 100% | 100% | 0 | 0 | 0 | 854 ms |

## Layout
`backend/` FastAPI (patient engine, feedback, agent, case generator, SQLite store) · `frontend/` single-page UI · `cases/` hand-written patients · `scripts/eval_patient.py` evaluation.

## Patient voice (ElevenLabs)

If `ELEVENLABS_API_KEY` is set in `.env`, the live voice runs like this: OpenAI Realtime listens and decides what the patient says (text only), and **ElevenLabs v4 Turbo** speaks it with emotion tags (e.g. `[sighs]`, `[nervous]`), with about 0.3 s until the first audio. Each patient has their own voice (`backend/tts.py`). The in-character feedback uses ElevenLabs v4. Set `VOICE_ENGINE=openai` to switch back to OpenAI's built-in voice.

## Live face (Anam)

If `ANAM_API_KEY`, `ELEVENLABS_API_KEY` and `ELEVENLABS_AGENT_ID` are all set, the voice room shows the patient as a live Anam face that speaks with the ElevenLabs agent voice. Anam talks to the agent itself; the server only mints a short-lived session token (`POST /api/session/{sid}/face`), so no key reaches the browser. The ElevenLabs key must belong to the account that owns the agent.

- `FACE_ENGINE=none` (any value other than `anam`) switches the face off on the server.
- `ANAM_MAX_SESSION_SECONDS` caps one face session (default 170; the Anam Free plan stops a session at 3 minutes).
- `?face=0` in the page address (or `localStorage.face = 'off'`) skips the face without a restart.
- Tobias Huber has no face yet: his support worker Anna needs a second voice, so he uses the voice-only engine. If the face cannot start, the room falls back to the voice engine and says so.
- OpenAI is still needed for the trust meter and the fallback voice: without `OPENAI_API_KEY` the app stays in text mode and the face is not used. In the face, the trust meter is display only; the patient's openness follows rules in its own prompt.
