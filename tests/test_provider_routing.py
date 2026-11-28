import pytest

from backend import llm, mood, store

ENV = ["LLM_PROVIDER", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "AWS_ACCESS_KEY_ID", "AWS_PROFILE", "MOOD_MODEL"] + [
    f"LLM_PROVIDER_{r.upper()}" for r in ("patient", "feedback", "agent", "casegen", "mood")]


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for k in ENV:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(llm, "_log_usage", lambda *a, **k: None)
    monkeypatch.setattr(store, "kv_set", lambda *a, **k: None)
    monkeypatch.setattr(store, "kv_get", lambda *a, **k: None)
    llm._clients.clear()


class FakeClient:
    def __init__(self, text='{"delta": 3, "emotion": "calm", "reason": "ok"}'):
        self.calls = []
        self.text = text
        self.chat = self
        self.completions = self

    def create(self, **kw):
        self.calls.append(kw)
        msg = type("M", (), {"content": self.text})()
        return type("R", (), {"usage": None, "choices": [type("C", (), {"message": msg})()]})()


CASE = {"name": "A", "personality": {"summary": "x", "emotion": "calm"}}


def test_openrouter_overrides_every_role(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    monkeypatch.setenv("AWS_PROFILE", "x")
    monkeypatch.setenv("LLM_PROVIDER", "openrouter")
    for role in ("patient", "feedback", "agent", "casegen", "mood"):
        assert llm.provider(role) == "openrouter"
    assert llm.provider() == "openrouter"


def test_per_role_override(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    monkeypatch.setenv("LLM_PROVIDER_PATIENT", "openrouter")
    assert llm.provider("patient") == "openrouter"
    assert llm.provider("feedback") == "openai"


def test_no_override_unchanged(monkeypatch):
    assert llm.provider("patient") == "mock"
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    assert llm.provider("patient") == "openai"
    assert llm.provider("feedback") == "openai"
    assert llm.provider("agent") == "openai"
    monkeypatch.setenv("AWS_PROFILE", "x")
    assert llm.provider("agent") == "bedrock"
    assert llm.provider("patient") == "openai"


def test_mood_default_is_openai(monkeypatch):
    fake = FakeClient()
    llm._clients["openai"] = fake
    st = mood.update("s", CASE, "hello")
    assert st["delta"] == 3
    assert fake.calls[0]["model"] == "gpt-4.1-mini"


def test_mood_on_openrouter(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openrouter")
    fake = FakeClient()
    llm._clients["openrouter"] = fake
    llm._clients["openai"] = None  # any OpenAI use would fail the call and zero the delta
    st = mood.update("s", CASE, "hello")
    assert st["delta"] == 3
    assert fake.calls[0]["model"] == llm.OPENROUTER_MODEL
    assert "max_tokens" in fake.calls[0]


def test_mood_model_env_wins(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER_MOOD", "openrouter")
    monkeypatch.setenv("MOOD_MODEL", "vendor/small")
    fake = FakeClient()
    llm._clients["openrouter"] = fake
    mood.update("s", CASE, "hello")
    assert fake.calls[0]["model"] == "vendor/small"


def test_chat_json_openrouter():
    fake = FakeClient('```json\n{"a": 1}\n```')
    llm._clients["openrouter"] = fake
    assert llm.chat_json("sys", [{"role": "user", "content": "hi"}], prov="openrouter") == {"a": 1}
