import pytest

from backend import llm, mood, store

ENV = ["LLM_PROVIDER", "OPENAI_API_KEY", "OPENROUTER_API_KEY", "OPENROUTER_API_KEY_FALLBACK", "AWS_ACCESS_KEY_ID", "AWS_PROFILE", "MOOD_MODEL",
       "OPENROUTER_REASONING_EFFORT", "OPENROUTER_REASONING_RESERVE"] + [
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
    llm._no_reasoning_field.clear()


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


def test_guardrail_404_switches_key(monkeypatch):
    bad, good = _setup(monkeypatch, 404)
    assert llm.chat("s", [{"role": "user", "content": "a"}], prov="openrouter") == "hi"
    assert llm._or_active["fallback"] is True


def test_404_on_both_keys_raises_without_moving_the_switch(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "x")
    monkeypatch.setenv("OPENROUTER_API_KEY_FALLBACK", "y")
    llm._clients["openrouter"], llm._clients["openrouter_fallback"] = FailingClient(404), FailingClient(404)
    with pytest.raises(KeyErr):
        llm.chat("s", [{"role": "user", "content": "a"}], prov="openrouter")
    assert llm._or_active["fallback"] is False


class Scripted(FakeClient):
    """Returns (content, finish_reason) pairs in order, or raises a listed exception."""

    def __init__(self, *steps):
        super().__init__()
        self.steps = list(steps)

    def create(self, **kw):
        self.calls.append(kw)
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        text, finish = step
        msg = type("M", (), {"content": text, "tool_calls": None, "model_dump": lambda self, **k: {"role": "assistant"}})()
        return type("R", (), {"usage": None, "choices": [type("C", (), {"message": msg, "finish_reason": finish})()]})()


def _or(monkeypatch, client):
    monkeypatch.setenv("OPENROUTER_API_KEY", "x")
    llm._clients["openrouter"] = client
    return client


def test_openrouter_sends_low_reasoning_and_headroom(monkeypatch):
    c = _or(monkeypatch, Scripted(("Finally.", "stop")))
    assert llm.chat("s", [{"role": "user", "content": "a"}], max_tokens=250, prov="openrouter") == "Finally."
    assert c.calls[0]["extra_body"] == {"reasoning": {"effort": "low"}}
    assert c.calls[0]["max_tokens"] == 250 + 1024


def test_reasoning_env_overrides(monkeypatch):
    monkeypatch.setenv("OPENROUTER_REASONING_EFFORT", "")
    monkeypatch.setenv("OPENROUTER_REASONING_RESERVE", "100")
    c = _or(monkeypatch, Scripted(("ok", "stop")))
    llm.chat("s", [{"role": "user", "content": "a"}], max_tokens=250, prov="openrouter")
    assert "extra_body" not in c.calls[0] and c.calls[0]["max_tokens"] == 350


def test_empty_length_reply_retries_with_double_reserve(monkeypatch):
    c = _or(monkeypatch, Scripted(("", "length"), ("Waterworks are fine.", "stop")))
    assert llm.chat("s", [{"role": "user", "content": "a"}], max_tokens=250, prov="openrouter") == "Waterworks are fine."
    assert [k["max_tokens"] for k in c.calls] == [250 + 1024, 250 + 2048]


def test_still_empty_raises_clear_error(monkeypatch):
    c = _or(monkeypatch, Scripted(("", "length"), ("", "length")))
    with pytest.raises(llm.EmptyReplyError, match="model returned no text"):
        llm.chat("s", [{"role": "user", "content": "a"}], max_tokens=250, prov="openrouter")
    assert len(c.calls) == 2


def test_empty_reply_that_was_not_cut_is_returned_as_before(monkeypatch):
    c = _or(monkeypatch, Scripted(("", "stop")))
    assert llm.chat("s", [{"role": "user", "content": "a"}], prov="openrouter") == ""
    assert len(c.calls) == 1


def test_mandatory_reasoning_400_retries_without_the_field_and_remembers(monkeypatch):
    refused = KeyErr(400)
    refused.args = ("Reasoning is mandatory for this endpoint and cannot be disabled",)
    c = _or(monkeypatch, Scripted(refused, ("hi", "stop"), ("again", "stop")))
    assert llm.chat("s", [{"role": "user", "content": "a"}], prov="openrouter") == "hi"
    assert "extra_body" in c.calls[0] and "extra_body" not in c.calls[1]
    assert llm.chat("s", [{"role": "user", "content": "b"}], prov="openrouter") == "again"
    assert "extra_body" not in c.calls[2]


def test_other_400_is_not_retried(monkeypatch):
    c = _or(monkeypatch, Scripted(KeyErr(400)))
    with pytest.raises(KeyErr):
        llm.chat("s", [{"role": "user", "content": "a"}], prov="openrouter")
    assert len(c.calls) == 1


def test_backup_key_still_switches_with_reasoning(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "x")
    monkeypatch.setenv("OPENROUTER_API_KEY_FALLBACK", "y")
    llm._clients["openrouter"] = Scripted(KeyErr(429))
    good = llm._clients["openrouter_fallback"] = Scripted(("", "length"), ("hi", "stop"))
    assert llm.chat("s", [{"role": "user", "content": "a"}], max_tokens=10, prov="openrouter") == "hi"
    assert good.calls[0]["extra_body"] == {"reasoning": {"effort": "low"}} and good.calls[1]["max_tokens"] == 10 + 2048


@pytest.mark.parametrize("env,want", [(None, 20.0), ("7", 7.0), ("junk", 20.0)])
def test_clients_get_request_timeout_and_one_retry(monkeypatch, env, want):
    import sys
    import types
    made = []
    fake = types.ModuleType("openai")
    fake.OpenAI = lambda **kw: made.append(kw) or FakeClient("ok")
    monkeypatch.setitem(sys.modules, "openai", fake)
    if env is not None:
        monkeypatch.setenv("LLM_TIMEOUT_S", env)
    else:
        monkeypatch.delenv("LLM_TIMEOUT_S", raising=False)
    monkeypatch.setenv("OPENROUTER_API_KEY", "x")
    monkeypatch.setenv("OPENROUTER_API_KEY_FALLBACK", "y")
    llm._openai("openai")
    llm._openai("openrouter")
    llm._or_client(True)
    assert len(made) == 3
    assert all(kw["timeout"] == want and kw["max_retries"] == 1 for kw in made)


def test_slow_scorer_still_returns_unscored_within_its_own_limit(monkeypatch):
    import time
    monkeypatch.setenv("MOOD_TIMEOUT_S", "0.5")
    monkeypatch.setattr(llm, "chat_json", lambda *a, **k: time.sleep(2) or {"delta": 5})
    t0 = time.time()
    st = mood.update("s", CASE, "hello")
    assert st["scored"] is False and st["delta"] == 0 and time.time() - t0 < 1.5


def test_agent_loop_on_openrouter_gets_reasoning(monkeypatch):
    c = _or(monkeypatch, Scripted(("done", "stop")))
    out = llm.run_agent("s", "u", {}, prov="openrouter")
    assert out["final"] == "done" and c.calls[0]["extra_body"] == {"reasoning": {"effort": "low"}}
