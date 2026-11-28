import pytest

from backend import llm, mood, store

ENV = ["LLM_PROVIDER", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "OPENROUTER_API_KEY_FALLBACK", "AWS_ACCESS_KEY_ID", "AWS_PROFILE", "MOOD_MODEL"] + [
    f"LLM_PROVIDER_{r.upper()}" for r in ("patient", "feedback", "agent", "casegen", "mood")]


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for k in ENV:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(llm, "_log_usage", lambda *a, **k: None)
    monkeypatch.setattr(store, "kv_set", lambda *a, **k: None)
    monkeypatch.setattr(store, "kv_get", lambda *a, **k: None)
    llm._clients.clear()
    llm._or_active["fallback"] = False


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


class KeyErr(Exception):
    def __init__(self, status):
        super().__init__(f"status {status}")
        self.status_code = status


class FailingClient(FakeClient):
    def __init__(self, status):
        super().__init__()
        self.status = status

    def create(self, **kw):
        self.calls.append(kw)
        raise KeyErr(self.status)


def _setup(monkeypatch, status, backup=True):
    monkeypatch.setenv("OPENROUTER_API_KEY", "x")
    if backup:
        monkeypatch.setenv("OPENROUTER_API_KEY_FALLBACK", "y")
    bad, good = FailingClient(status), FakeClient("hi")
    llm._clients["openrouter"] = bad
    llm._clients["openrouter_fallback"] = good
    return bad, good


@pytest.mark.parametrize("status", [401, 402, 403, 429])
def test_backup_key_switch_and_sticky(monkeypatch, status):
    bad, good = _setup(monkeypatch, status)
    assert llm.chat("s", [{"role": "user", "content": "a"}], prov="openrouter") == "hi"
    assert len(bad.calls) == 1 and len(good.calls) == 1
    assert llm.chat("s", [{"role": "user", "content": "b"}], prov="openrouter") == "hi"
    assert len(bad.calls) == 1 and len(good.calls) == 2


def test_backup_key_on_connection_error(monkeypatch):
    bad, good = _setup(monkeypatch, 401)
    bad.create = lambda **kw: (_ for _ in ()).throw(ConnectionError("down"))
    assert llm.chat("s", [{"role": "user", "content": "a"}], prov="openrouter") == "hi"


def test_backup_key_applies_to_chat_json(monkeypatch):
    _, good = _setup(monkeypatch, 429)
    good.text = '{"a": 1}'
    assert llm.chat_json("s", [{"role": "user", "content": "a"}], prov="openrouter") == {"a": 1}


def test_switch_log_has_no_key(monkeypatch, capsys):
    _setup(monkeypatch, 401)
    llm.chat("s", [{"role": "user", "content": "a"}], prov="openrouter")
    out = capsys.readouterr().out
    assert "key switched" in out and "OPENROUTER_API_KEY" not in out


def test_no_backup_key_raises(monkeypatch):
    bad, good = _setup(monkeypatch, 401, backup=False)
    with pytest.raises(KeyErr):
        llm.chat("s", [{"role": "user", "content": "a"}], prov="openrouter")
    assert good.calls == []


def test_bad_request_no_switch(monkeypatch):
    bad, good = _setup(monkeypatch, 400)
    with pytest.raises(KeyErr):
        llm.chat("s", [{"role": "user", "content": "a"}], prov="openrouter")
    assert good.calls == []
