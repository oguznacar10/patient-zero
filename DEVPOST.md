# Patient Zero: a patient to practise on at 11 pm, and a coach that plans your practice for you

## Inspiration
Medical students learn history-taking with paid actors. Slots are rare ("Tue 10:00, 20 min, fully booked"), so most students walk into their OSCE having interviewed a simulated patient only a few times.

## What it does
- **Virtual patient (Avelios):** talk to a patient out loud, in your browser. Each patient has a full hidden case record, a personality and an emotion. They reveal facts only when you ask the right question, in lay words, and never invent or contradict facts. Gerd (58, bus driver) downplays chest pain with dry jokes; Sabine (61, teacher) has similar heart symptoms but is anxious and chatty; Lukas (23, TUM student) has appendicitis and wants to get back to his hackathon.
- **Feedback coach (Avelios):** after the interview you get the critical facts you found and missed (with quotes), 6 communication skills scored 0–5, and a structured patient history.
- **Autonomous coach agent (Reply):** after every interview, and on a schedule, the agent wakes up by itself. It reads your results, finds your weak skills and repeatedly missed topics, picks or *generates* the next patient for exactly that weakness, finds free gaps in your TUMonline calendar before your exam, books practice sessions and messages you. The plan is a subscribable `.ics` calendar.
- **Case creator:** a teacher types one sentence and gets a full, validated patient case.
- **Live trust meter (Avelios):** the patient's trust in you is visible while you talk. Empathy and explaining why you ask raise it; jargon, rushing and blunt questions lower it. Low trust makes the patient hold back or lie: Helga denies her bottle of wine a day until you apologise and explain. The feedback shows a trust chart with the moments that moved it.
- **Breaking bad news (Avelios):** Claudia (46) is about to hear she has breast cancer. She reacts with shock, denial and tears, and you're scored on the SPIKES protocol.
- **Communication needs:** Jonas (27, autistic) takes questions literally; Tobias (34, Down syndrome) comes with his support worker Anna. An extra score rewards adapted communication.
- **Angry patients and de-escalation:** dismissive or judgmental wording makes a patient angry, and they raise their voice. Markus (52) arrives angry after being sent home with "a pulled muscle". The student has to calm him down and still find the cauda equina red flags he doesn't mention.
- **Expressive voices:** OpenAI Realtime listens and thinks; ElevenLabs v4 Turbo speaks with emotion (sighs, whispering, crying, anger), and Anna has her own voice.
- **Difficulty levels:** Easy, Medium, Hard and Overkill (rare or atypical real disease, overlapping conditions, red herrings).
- **Patient feedback in character + missed-cue replay:** the patient tells you, in their own voice, how the conversation felt, and the transcript highlights the hints you didn't follow up, each with a better question.
- **Peer matchmaker (Reply):** the coach pairs you with a student who is strong where you are weak and books a peer OSCE in a free slot.

## How we built it
FastAPI + a vanilla JS single page. OpenAI Realtime over WebRTC for speech-to-speech (browser connects directly with a short-lived token). Cases are structured JSON with a disclosure policy per fact (`volunteer` / `ask` / `ask_specific`). The coach agent is a tool-using loop on AWS Bedrock (Claude Haiku, Converse API) with tools: `get_student_profile`, `get_recent_sessions`, `list_cases`, `generate_case`, `find_free_slots`, `schedule_practice`, `send_message`. Deterministic code checks every booking (no overlaps, no past slots, before the exam).

## Proof it behaves (beyond one lucky demo)
`scripts/eval_patient.py` runs a scripted student against every patient and has a separate LLM judge each answer: 0 invented facts, 0 contradictions, 0 jargon, 100% no-volunteering, 86–100% of facts disclosed when asked, ~0.7–0.9 s median text latency.

## Challenges
Selective disclosure vs. a helpful LLM; empty/invalid model output (fail-safe retries); choosing models per role by measurement (the patient stays on OpenAI because Claude Haiku invented facts for the anxious patient).

## What's next
Avatar with facial expressions, breaking-bad-news cases, real TUMonline OAuth, Moodle integration for course schedules.

## Built with
python, fastapi, openai-realtime, webrtc, aws-bedrock, claude, sqlite, javascript, tailwind
