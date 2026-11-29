![Patient Zero: practise the patient interview with a virtual patient that has a live face and a voice](docs/readme/banner.png)

# Patient Zero

Patient Zero lets medical students practise the patient interview out loud. The student talks to a virtual patient with a live video face and a voice. Each patient holds facts back for a personal reason and opens up when the student meets that patient's need. Some patients bring another doctor's diagnosis, and the student has to judge it. After the talk, the student gets feedback on what the patient held back and why, and a coach books the next practice case.

**Live demo:** https://educators-virgin-nations-lock.trycloudflare.com (runs from our laptop during hackaTUM judging on 29 November 2026, one talk at a time; use Chrome and allow the microphone).

Built at hackaTUM 2026 (27 to 29 November 2026) for the Avelios track "Virtual Interview Patient" and the Reply track "AI on Campus".

## Why

- Practice with people is limited. The TUM course "Medical Interviewing 1" uses trained actors, and TUM's page says "currently around 25 actors as simulated patients".
- An earlier diagnosis can mislead. In a randomised simulator trial at the University of Basel with 4th-year medical students, 14 of 52 (27%) found the heart attack when handed a wrong earlier diagnosis, and 48 of 52 (92%) found it with none (Meyer et al., J Clin Med 2021;10(4):826).

## Try it in 2 minutes

Requirements: Python 3.10 or newer, a current desktop browser, a microphone, and a quiet room or a headset.

```bash
git clone https://github.com/oguznacar10/patient-zero.git
cd patient-zero
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

Create a file `.env` in the repo root. It is loaded at start and is git-ignored.

```bash
ELEVENLABS_AGENT_ID=...
ELEVENLABS_API_KEY=...
ANAM_API_KEY=...
OPENAI_API_KEY=...
LLM_PROVIDER=openrouter
OPENROUTER_API_KEY=...
OPENROUTER_API_KEY_FALLBACK=...
OPENROUTER_MODEL=anthropic/claude-sonnet-5.5
MOOD_MODEL=anthropic/claude-haiku-5.5
```

Start the server and open the page:

```bash
python -m uvicorn backend.app:app --host 127.0.0.1 --port 8010
```

Open `http://127.0.0.1:8010/#/patients`. Without any keys the app still starts in text mode with an offline mock, which shows the screens but gives no real answers.

A first talk to try: choose **Gerhard "Gerd" Brandl**, keep the difficulty on **Medium**, and click **Voice**. Hold the Space key while you speak.

1. Gerd opens with: "Morning. Honestly, it's probably nothing. My wife made me come."
2. Lecture him: "You smoke, don't you? You really should have come in sooner." His case file gives him a closing line and a cover answer for this: "Right. It's nothing then." and "I like a smoke, yes. Bit more on a bad shift."
3. Now meet his need for plain questions with a reason and no lecture: "I ask because it matters for your heart: how many do you smoke a day?" His full answer in the case file is: "Twenty a day. For thirty years. I'm very good at it."
4. Click **End interview & get feedback**. Answer the one optional question or click **Skip to feedback**.

The live patient is a language model, so the exact wording can differ from the case file.

## What makes it different

**1. The patient has a face, a voice and a temper.** Eight patients appear as a live video face. Each one has its own voice, made with ElevenLabs voice design. The face reacts with a small set of emotion cues such as a sigh or an angry tone.

![The talk room with Gerd Brandl as a live face and the conversation next to it](docs/readme/live-patient.jpg)

**2. Each patient hides facts for a reason.** Every hidden fact in a case file has a cover answer, a reason the patient holds it back, and the kind of question that lifts it. Each patient also has three needs, for example Markus Vogel wants his four-hour wait named. A lecture or a rushed question closes the patient; meeting a need opens them. Three patients bring a referral letter with another doctor's diagnosis: Felix's GP is wrong, Monika's GP is wrong, and Thomas's GP is right. Gerd Brandl and Ingrid Lechner share one diagnosis and have opposite personalities.

![The patient list with area, difficulty and second-opinion labels](docs/readme/choose-a-patient.jpg)

**3. The feedback explains the patient.** For second-opinion cases the student first fills in a verdict form (agree or disagree, diagnosis, reasoning). Then comes one optional reflection question. The feedback shows the key facts found and missed with quotes, six communication skills, and two debrief cards: "What [name] held back, and why" and "What [name] needed from you". The debrief cards are built from the saved transcript without a model call.

![The optional reflection question before the feedback](docs/readme/before-your-feedback.jpg)

## How it works

1. The browser asks the server to start a face session. The server gets a signed URL from ElevenLabs and a short-lived session token from Anam. No key reaches the browser.
2. The Anam avatar (model `cara-4.1-express`) connects directly to one ElevenLabs agent. The agent is configured outside this repo with the speech model `eleven_v4` and the language model `gpt-4.1-mini`. For each talk the server sends that patient's prompt, first line and voice.
3. After every student turn the browser reports the text to the server. A small model scores trust, emotion and which needs were met or broken. The patient's own openness follows rules in its prompt.
4. At the end the server grades the transcript against the hidden case record, builds the debrief, and wakes the coach. The coach is a tool-using agent: it reads the results, picks the next case and difficulty, and books practice sessions into a plan (page `#/plan`, also served as an `.ics` calendar).

| Part | File | What it does |
|---|---|---|
| API and routes | `backend/app.py` | FastAPI server, sessions, feedback, calendar |
| Live face | `backend/face.py`, `frontend/face.js` | Anam session token, per-patient prompt, first line and voice |
| Patient prompt | `backend/patient.py` | Builds the prompt from the case file, with the rules for hidden facts |
| Trust score | `backend/mood.py` | Trust 0 to 100, emotion and a four-step guard after every student turn |
| Feedback and debrief | `backend/feedback.py` | Grading, second-opinion check, reflection check, debrief cards |
| Coach | `backend/agent.py`, `backend/casegen.py`, `backend/peers.py` | Next case, bookings, new cases from a brief, practice partners |
| Model access | `backend/llm.py` | OpenRouter, OpenAI, AWS Bedrock or an offline mock; usage log |
| Speech | `backend/tts.py` | ElevenLabs text-to-speech for the voice-only engine |
| Page | `frontend/index.html`, `frontend/app.js` | Single page without a build step |
| Cases | `cases/*.json` | Nine hand-written patients |

The text roles (patient in text mode, trust score, feedback, coach) run through OpenRouter when `LLM_PROVIDER=openrouter` is set. If a call fails on the first key with a key or connection error, the server retries once with the backup key and stays on it. `backend/llm.py` also supports OpenAI and AWS Bedrock directly, and `LLM_PROVIDER_<ROLE>` overrides the provider for one role (`patient`, `feedback`, `agent`, `casegen`, `mood`).

**Presenter view.** The live trust meter is hidden in the talk room by default, so the student reads the patient. Add `?coach=1` before the `#` to show the meter, the guard step and the last scored event: `http://127.0.0.1:8010/?coach=1#/patients`.

## The patients

| Patient | Age | Setting | What they hide, or the letter they bring |
|---|---|---|---|
| Felix Schröder | 24 | Orthopaedics outpatient clinic | Letter from his GP: wrist sprain. The GP is wrong (suspected scaphoid fracture). He downplays the pain to be cleared for a competition. |
| Markus Vogel | 52 | Emergency department | Angry after a four-hour wait and an earlier visit that sent him home. Hides numbness between the legs and bladder trouble out of shame (suspected cauda equina syndrome). |
| Monika Seidl | 49 | Dermatology outpatient clinic | Letter from her GP: harmless mole. The GP is wrong (suspected melanoma). She avoids saying how the mole changed because she fears the answer. |
| Thomas Reiter | 41 | Dermatology outpatient clinic | Letter from his GP: erythema migrans, doxycycline. The GP is right. He hides that he has not started the tablets. |
| Gerd Brandl | 58 | GP practice | Downplays chest tightness, smoking and missed tablets out of pride (suspected stable angina). |
| Ingrid Lechner | 63 | GP practice | Same diagnosis as Gerd. Anxious and full of detail; hides her smoking out of shame. |
| Helga Wimmer | 71 | Emergency department | Blames her stomach and hides her evening wine out of shame (atypical heart attack). |
| Jonas Becker | 27 | GP practice | Autistic adult who takes questions literally; facts stay unsaid until the question is concrete (suspected Crohn's disease). |
| Tobias Huber | 34 | GP practice | Has Down syndrome and comes with his support worker Anna (likely hypothyroidism). Voice only, see the limits below. |

Each case can be played on four difficulty levels: Easy, Medium, Hard and Extreme.

## Configuration

| Variable | Purpose |
|---|---|
| `ANAM_API_KEY`, `ELEVENLABS_API_KEY`, `ELEVENLABS_AGENT_ID` | All three are needed for the live face. The ElevenLabs key must belong to the account that owns the agent. |
| `OPENAI_API_KEY` | The page enables voice mode only when this is set. It is used by the voice-only engine (Tobias Huber, and the fallback if the face cannot start), which needs Realtime access. |
| `LLM_PROVIDER` | `openrouter` sends every text role to OpenRouter. |
| `OPENROUTER_API_KEY`, `OPENROUTER_API_KEY_FALLBACK` | Main key and optional backup key. |
| `OPENROUTER_MODEL` | Model for patient text mode, feedback and coach. The demo uses `anthropic/claude-sonnet-5.5`; the default in the code is `anthropic/claude-sonnet-4.5`. |
| `MOOD_MODEL` | Model for the trust score. The demo uses `anthropic/claude-haiku-5.5`. |
| `ANAM_MAX_SESSION_SECONDS` | Longest face session in seconds, default 170. |
| `FACE_ENGINE` | Any value other than `anam` switches the face off. `?face=0` in the page address does the same for one browser. |
| `LLM_TIMEOUT_S`, `MOOD_TIMEOUT_S`, `AGENT_INTERVAL_S` | Optional: model timeout (20), trust score timeout (6), seconds between scheduled coach runs (3600). |

## Tests

```bash
python -m pytest -q             # 230 passed
node --test tests/*.test.js     # 27 passed
```

The tests use no keys and no network. `python -m scripts.eval_patient` runs scripted interviews against the configured models and needs keys.

## Limits and data

- This is a hackathon prototype. Its effect on learning has not been measured.
- English only.
- Voice mode needs a quiet room or a headset.
- Speech and text go to outside AI services (Anam, ElevenLabs, OpenRouter, OpenAI). Never enter real patient data.
- Tobias Huber has no face: his support worker needs a second voice, so he uses a voice-only engine that needs an OpenAI key with Realtime access. He is not part of the demo.
- The coach plans around a built-in sample week unless a calendar URL is set in the student profile, and its practice-partner list includes three sample students.
- Sessions are stored locally in a SQLite file under `data/`. There are no user accounts.

## Team

Arda Sarikaya and Oguz Nacar.
