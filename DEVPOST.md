# Patient Zero: a patient to practise on at 11 pm, and a coach that plans your practice for you

## Inspiration
Medical students learn history-taking with paid actors. Slots are rare ("Tue 10:00, 20 min, fully booked"), so most students walk into their OSCE having interviewed a simulated patient only a few times.

## What it does
The student talks to a patient out loud, in English, and takes the history. We focus on three areas with two patients each. Three of them are **second-opinion** cases: the patient arrives with a referral letter from another doctor who already made a diagnosis, sometimes right, sometimes a classic mistake. The student then decides: *I agree* or *I disagree, it is X, because...*.
- **Orthopaedics:** Felix (24, boulderer) was told "wrist sprain" after a normal X-ray, but it's a scaphoid fracture (second opinion). Markus (52) arrives angry after a 4-hour wait and has cauda equina red flags he doesn't mention.
- **Dermatology:** Monika (49) was told her mole is harmless, but it has grown, has an irregular edge, three colours and bled (second opinion). Thomas (41) has erythema migrans and the GP was right, but he hasn't taken his antibiotics because of internet forums and wants a blood test he doesn't need (second opinion).
- **Internal medicine:** Gerd (58) downplays exertional chest tightness (stable angina). Helga (71) blames the pork roast for an atypical heart attack and hides her drinking.

What makes the patients believable (Avelios):
- **Hidden, medically consistent case records:** facts come out only when asked, in lay words, never invented or contradicted.
- **Personality and emotion in the voice:** OpenAI Realtime listens; ElevenLabs v4 Turbo speaks with sighs, nerves, anger or tears. A live trust meter: empathy opens the patient up, rushing or judging closes them down or makes them angry.
- **Difficulty slider:** Easy, Medium, Hard, Extreme (the patient lies about embarrassing facts until trust is built).
- **Feedback:** was your second opinion right, the findings that decide it, critical facts found and missed, communication scores, the patient telling you in character how it felt, and the cues you didn't follow up.

**Autonomous coach agent (Reply):** after every interview the agent wakes up by itself. It reads your results, including wrong second opinions per area, picks or *generates* the next patient for that weakness, finds free gaps in your calendar before your exam, books practice sessions (subscribable `.ics`), matches you with a peer and messages you.

**Three specialties:** the student picks Orthopaedics, Dermatology or Internal medicine on the home screen. When the coach needs a patient that doesn't exist yet, it generates a full, validated case for that area.

## How we built it
FastAPI + a vanilla JS single page. OpenAI Realtime over WebRTC for speech-to-speech (browser connects directly with a short-lived token). Cases are structured JSON with a disclosure policy per fact (`volunteer` / `ask` / `ask_specific`). The coach agent is a tool-using loop on AWS Bedrock (Claude Haiku, Converse API) with tools: `get_student_profile`, `get_recent_sessions`, `list_cases`, `generate_case`, `find_free_slots`, `schedule_practice`, `send_message`. Deterministic code checks every booking (no overlaps, no past slots, before the exam).

## Proof it behaves (beyond one lucky demo)
`scripts/eval_patient.py` runs a scripted student against every patient and has a separate LLM judge each answer: 0 invented facts, 0 contradictions, 0 jargon, 100% no-volunteering, 86–100% of facts disclosed when asked, ~0.7–0.9 s median text latency.

## Challenges
Selective disclosure vs. a helpful LLM; empty/invalid model output (fail-safe retries); choosing models per role by measurement (the patient stays on OpenAI because Claude Haiku invented facts for the anxious patient).

## What's next
Real-time facial expressions, photos for the dermatology cases, real TUMonline OAuth, Moodle integration for course schedules.

## Built with
python, fastapi, openai-realtime, webrtc, aws-bedrock, claude, sqlite, javascript, tailwind
