# AI usage

**In the product**
- OpenAI Realtime (`gpt-realtime-mini`): the patient's voice, speech-to-speech over WebRTC. Facts come only from the structured case JSON injected as instructions.
- OpenAI `gpt-4.1-mini`: text patient, feedback grading against the case record, and the LLM judge in `scripts/eval_patient.py`.
- AWS Bedrock (Claude Haiku, eu-west-1): the autonomous coach agent (Converse API with tool use) and the case creator.
- Deterministic code around the models: disclosure policy per fact, coverage/score computation, case validation, calendar slot search, booking conflict checks, past-time checks.

**While building**
- The code was written with an AI coding agent (Devin) and reviewed/tested by the team.
- Model choice per role was decided by running `scripts/eval_patient.py` on each provider (Claude Haiku invented facts for the anxious patient, so the patient stays on OpenAI).
