import importlib.util
import sys
import types

import pytest

# backend.tts imports httpx at the top; this test fakes every HTTP call, so a stand-in module is enough when httpx is absent.
if importlib.util.find_spec("httpx") is None:
    sys.modules.setdefault("httpx", types.ModuleType("httpx"))

from backend import face, tts  # noqa: E402
from backend.patient import load_cases  # noqa: E402

KEYS = {"ANAM_API_KEY": "anam-secret-key", "ELEVENLABS_API_KEY": "el-secret-key", "ELEVENLABS_AGENT_ID": "agent_test"}


@pytest.fixture(autouse=True)
def env(monkeypatch):
    for k in (*KEYS, "FACE_ENGINE", "ANAM_MAX_SESSION_SECONDS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(face, "_minted", {})
    monkeypatch.setattr(face, "_count", 0)
    yield monkeypatch


def keys(monkeypatch):
    for k, v in KEYS.items():
        monkeypatch.setenv(k, v)


class Resp:
    def __init__(self, status, data):
        self.status_code, self._data = status, data

    def json(self):
        return self._data


class FakeHttp:
    def __init__(self, get=(200, {"signed_url": "wss://signed.example/secret-signed"}), post=(200, {"sessionToken": "tok-123"}), boom=False):
        self.get_r, self.post_r, self.boom, self.calls = get, post, boom, []

    def get(self, url, **kw):
        self.calls.append(("GET", url, kw))
        if self.boom:
            raise RuntimeError("connect failed for wss://signed.example/secret-signed with el-secret-key")
        return Resp(*self.get_r)

    def post(self, url, **kw):
        self.calls.append(("POST", url, kw))
        return Resp(*self.post_r)


def test_engine_resolution(env):
    assert face.engine() == "none"
    env.setenv("ANAM_API_KEY", "x")
    env.setenv("ELEVENLABS_API_KEY", "y")
    assert face.engine() == "none"
    env.setenv("ELEVENLABS_AGENT_ID", "z")
    assert face.engine() == "anam"
    env.setenv("FACE_ENGINE", "none")
    assert face.engine() == "none"
    env.setenv("FACE_ENGINE", "off")
    assert face.engine() == "none"
    env.setenv("FACE_ENGINE", "anam")
    assert face.engine() == "anam"


def test_overrides_prompt_voice_and_first_message():
    for cid in face.AVATARS:
        c = load_cases()[cid]
        o = face.build_overrides(c, "medium")
        p = o["agent"]["prompt"]["prompt"]
        assert all(f["lay"] in p for f in c["facts"])
        assert "Use only these tags:" in p and "[sighs]" in p and "[hesitant]" not in p
        assert "HOW OPEN YOU ARE" in p
        assert f'You have already said: "{c["opening_line"]}"' in p
        assert "Start the conversation with" not in p
        assert c["diagnosis"] not in p
        assert o["agent"]["firstMessage"] == c["opening_line"]
        assert o["tts"]["voiceId"] == (face.FACE_VOICES.get(c["id"]) or tts.voice_for(c))
    easy = face.build_overrides(load_cases()["gerd_brandl"], "easy")["agent"]["prompt"]["prompt"]
    assert "HOW OPEN YOU ARE" not in easy


def test_companion_case_has_no_face(env):
    keys(env)
    c = load_cases()["tobias_huber"]
    assert face.avatar_for(c) is None
    code, body = face.start("s1", c, "medium", FakeHttp())
    assert code == 409 and "reason" in body


def test_mint_request_shape(env):
    keys(env)
    env.setenv("ANAM_MAX_SESSION_SECONDS", "120")
    c = load_cases()["felix_schroeder"]
    http = FakeHttp()
    code, body = face.start("s1", c, "hard", http)
    assert (code, body) == (200, {"sessionToken": "tok-123", "engine": "anam"})
    (m1, u1, k1), (m2, u2, k2) = http.calls
    assert m1 == "GET" and u1 == face.EL_SIGNED_URL and k1["params"] == {"agent_id": "agent_test"}
    assert k1["headers"] == {"xi-api-key": "el-secret-key"} and k1["timeout"] == 15
    assert m2 == "POST" and u2 == face.ANAM_TOKEN_URL and k2["headers"] == {"Authorization": "Bearer anam-secret-key"}
    b = k2["json"]
    assert b["maxSessions"] == 1 and b["expiresInSeconds"] == 300
    assert b["personaConfig"] == {"avatarId": face.AVATARS["felix_schroeder"], "avatarModel": "cara-4.1-express", "maxSessionLengthSeconds": 120}
    el = b["environment"]["elevenLabsAgentSettings"]
    assert el["signedUrl"] == "wss://signed.example/secret-signed" and el["agentId"] == "agent_test"
    assert el["conversationConfigOverride"] == face.build_overrides(c, "hard")


def test_default_session_length(env):
    assert face.max_seconds() == 170
    env.setenv("ANAM_MAX_SESSION_SECONDS", "abc")
    assert face.max_seconds() == 170


def test_one_mint_per_session_unless_failed(env):
    keys(env)
    c = load_cases()["gerd_brandl"]
    assert face.start("s1", c, "medium", FakeHttp(post=(500, {"error": "anam-secret-key"})))[0] == 502
    assert face.start("s1", c, "medium", FakeHttp())[0] == 200
    assert face.start("s1", c, "medium", FakeHttp())[0] == 409


def test_mint_limit(env):
    keys(env)
    c = load_cases()["gerd_brandl"]
    env.setattr(face, "_count", face.MAX_MINTS)
    assert face.start("s9", c, "medium", FakeHttp())[0] == 429


def test_no_secret_in_errors(env):
    keys(env)
    c = load_cases()["monika_seidl"]
    secrets = [*KEYS.values(), "wss://signed.example/secret-signed", "tok-123"]
    for i, http in enumerate([FakeHttp(boom=True), FakeHttp(get=(401, {"detail": "bad el-secret-key"})),
                              FakeHttp(post=(403, {"detail": "bad anam-secret-key"})), FakeHttp(post=(200, {}))]):
        code, body = face.start(f"e{i}", c, "medium", http)
        assert code == 502 and set(body) == {"reason"}
        assert not any(s in body["reason"] for s in secrets), body


def test_same_disease_second_patient():
    cases = load_cases()
    c, gerd = cases["ingrid_lechner"], cases["gerd_brandl"]
    assert c["diagnosis"] == gerd["diagnosis"]
    assert face.avatar_for(c) == "c98240cb-78df-4ddf-a042-000ffa1821e6"
    assert face.FACE_VOICES["ingrid_lechner"] == face.INGRID_LECHNER_VOICE == "2JRpkyPsVmVREtjBQ2Yo"
    assert face.INGRID_LECHNER_VOICE != face.FACE_VOICES["helga_wimmer"]
    assert {f["id"] for f in gerd["facts"]} <= {f["id"] for f in c["facts"]}
    assert set(gerd["pertinent_negatives"]) <= set(c["pertinent_negatives"])


def test_face_answer_order_comes_last_with_case_lines():
    m = load_cases()["markus_vogel"]
    p = face.build_overrides(m, "hard")["agent"]["prompt"]["prompt"]
    block = p[p.index("ANSWER ORDER FOR HIDDEN FACTS"):]
    assert p.endswith(block) and p.index("YOUR VOICE AND FACE") < p.index("ANSWER ORDER")
    assert "before a need of yours is met" in block and "COVER words only" in block and "HALF is wrong here" in block
    assert m["needs"][0]["met_by"] in block and "real repair, never a formula" in block
    assert 'always begin "All right. I said fine. It\'s not fine."' in block
    assert 'rushed first ask: "Forget it. My legs are a bit funny."' in block
    assert "if rushed, judged or asked several things" in face.answer_order(load_cases()["gerd_brandl"], "medium")


def test_face_answer_order_off_on_easy_and_text_path_unchanged():
    from backend.patient import instructions
    cases = load_cases()
    for cid in face.AVATARS:
        c = cases[cid]
        assert face.answer_order(c, "easy") == ""
        assert "ANSWER ORDER" not in face.build_overrides(c, "easy")["agent"]["prompt"]["prompt"]
        for d in ("medium", "hard"):
            assert "ANSWER ORDER" not in instructions(c, "text", d)
            assert len(face.answer_order(c, d)) <= 1100, (cid, d)
