"""Provider-agnostic LLM access: AWS Bedrock (Converse API), OpenAI, or an offline mock."""
import json
import os
import re
import time

BEDROCK_MODEL = os.getenv("BEDROCK_MODEL_ID", "eu.anthropic.claude-haiku-5-5")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "anthropic/claude-sonnet-4.5")


ROLE_PREFERENCE = {"patient": "openai", "feedback": "openai", "agent": "bedrock", "casegen": "bedrock"}


def override(role: str | None = None) -> str | None:
    """Explicit provider choice from the environment: per-role first, then LLM_PROVIDER=openrouter for every role."""
    if role and os.getenv(f"LLM_PROVIDER_{role.upper()}"):
        return os.getenv(f"LLM_PROVIDER_{role.upper()}")
    if os.getenv("LLM_PROVIDER") == "openrouter":
        return "openrouter"
    return None


def provider(role: str | None = None) -> str:
    """Patient realism is best on OpenAI (Avelios key); the autonomous coach runs on Bedrock (Reply)."""
    o = override(role)
    if o:
        return o
    if role:
        pref = ROLE_PREFERENCE.get(role)
        if pref == "openai" and os.getenv("OPENAI_API_KEY"):
            return "openai"
        if pref == "bedrock" and (os.getenv("AWS_ACCESS_KEY_ID") or os.getenv("AWS_PROFILE")):
            return "bedrock"
    p = os.getenv("LLM_PROVIDER")
    if p:
        return p
    if os.getenv("AWS_ACCESS_KEY_ID") or os.getenv("AWS_PROFILE"):
        return "bedrock"
    if os.getenv("OPENAI_API_KEY"):
        return "openai"
    return "mock"


_clients = {}
USAGE_LOG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "usage.jsonl")


def _log_usage(prov: str, model: str, inp: int, out: int, kind: str):
    os.makedirs(os.path.dirname(USAGE_LOG), exist_ok=True)
    with open(USAGE_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": time.time(), "provider": prov, "model": model, "kind": kind, "in": inp, "out": out}) + "\n")


def usage_summary() -> dict:
    tot = {}
    if os.path.exists(USAGE_LOG):
        for line in open(USAGE_LOG, encoding="utf-8"):
            r = json.loads(line)
            t = tot.setdefault(f"{r['provider']}:{r['model']}", {"calls": 0, "in": 0, "out": 0})
            t["calls"] += 1; t["in"] += r["in"]; t["out"] += r["out"]
    return tot


def _inf(max_tokens: int, temperature: float) -> dict:
    cfg = {"maxTokens": max_tokens}
    if "anthropic" not in BEDROCK_MODEL:
        cfg["temperature"] = temperature
    return cfg


def _bedrock():
    if "bedrock" not in _clients:
        import boto3
        _clients["bedrock"] = boto3.client("bedrock-runtime", region_name=os.getenv("AWS_REGION", "eu-west-1"))
    return _clients["bedrock"]


def _timeout_s() -> float:
    try:
        return max(1.0, float(os.getenv("LLM_TIMEOUT_S") or 20))
    except ValueError:
        return 20.0


def _client_opts() -> dict:
    """The SDK default is 600 s with 2 retries, which can hold a mood-scoring thread for minutes after its 6 s limit passed."""
    return {"timeout": _timeout_s(), "max_retries": 1}


def _openai(prov: str = "openai"):
    if prov not in _clients:
        from openai import OpenAI
        _clients[prov] = (OpenAI(base_url="https://openrouter.ai/api/v1", api_key=os.environ["OPENROUTER_API_KEY"].strip(), **_client_opts())
                          if prov == "openrouter" else OpenAI(**_client_opts()))
    return _clients[prov]


# 404 included: OpenRouter answers 404 when a key's own privacy or guardrail settings block the model, which the other key may
# allow; a 404 for a wrong model id fails on both keys and is raised from the second call without moving the sticky switch.
_KEY_STATUS = {401, 402, 403, 404, 429}
_or_active = {"fallback": False}
_no_reasoning_field: set[str] = set()


class EmptyReplyError(RuntimeError):
    pass


def _is_key_error(e: Exception) -> bool:
    if getattr(e, "status_code", None) in _KEY_STATUS:
        return True
    return isinstance(e, (ConnectionError, TimeoutError)) or any(c.__name__ == "APIConnectionError" for c in type(e).__mro__)


def _or_client(fallback: bool):
    name = "openrouter_fallback" if fallback else "openrouter"
    if name not in _clients:
        from openai import OpenAI
        key = os.environ["OPENROUTER_API_KEY_FALLBACK" if fallback else "OPENROUTER_API_KEY"].strip()  # a secret store can hand the key over with a trailing newline, which breaks the HTTP header
        _clients[name] = OpenAI(base_url="https://openrouter.ai/api/v1", api_key=key, **_client_opts())
    return _clients[name]


def _create(prov: str, **kw):
    """Chat completion call; on OpenRouter a key-related failure retries once with OPENROUTER_API_KEY_FALLBACK, and the switch is sticky."""
    if prov != "openrouter":
        return _openai(prov).chat.completions.create(**kw)
    if not os.getenv("OPENROUTER_API_KEY_FALLBACK"):
        return _openai(prov).chat.completions.create(**kw)
    first = _or_active["fallback"]
    try:
        return _or_client(first).chat.completions.create(**kw)
    except Exception as e:
        if not _is_key_error(e):
            raise
    r = _or_client(not first).chat.completions.create(**kw)
    _or_active["fallback"] = not first
    print(f"[llm] OpenRouter key switched to the {'backup' if not first else 'primary'} key after a key error", flush=True)
    return r


def _reasoning_effort() -> str:
    v = os.getenv("OPENROUTER_REASONING_EFFORT")
    return "low" if v is None else v.strip()


def _reasoning_reserve() -> int:
    try:
        return max(0, int(os.getenv("OPENROUTER_REASONING_RESERVE") or 1024))
    except ValueError:
        return 1024


def _reasoning_refused(e: Exception) -> bool:
    msg = str(getattr(e, "message", "") or e).lower()
    return getattr(e, "status_code", None) == 400 and "reasoning" in msg and ("mandatory" in msg or "cannot" in msg)


def _or_complete(max_tokens: int | None = None, **kw):
    """OpenRouter call. Reasoning tokens count against max_tokens on reasoning models, so the effort is set low and a reserve is
    added on top of the caller's budget; a reply cut at the limit with no text is retried once with double the reserve."""
    model = kw.get("model", "")
    effort = "" if model in _no_reasoning_field else _reasoning_effort()
    reserve = _reasoning_reserve()
    for attempt in (1, 2):
        args = dict(kw)
        if max_tokens is not None:
            args["max_tokens"] = max_tokens + reserve
        if effort:
            args["extra_body"] = {"reasoning": {"effort": effort}}
        try:
            r = _create("openrouter", **args)
        except Exception as e:
            if not (effort and _reasoning_refused(e)):
                raise
            _no_reasoning_field.add(model)
            effort = ""
            args.pop("extra_body", None)
            r = _create("openrouter", **args)
        choice = r.choices[0]
        cut = getattr(choice, "finish_reason", None) == "length"
        if choice.message.content or getattr(choice.message, "tool_calls", None) or not cut:
            return r
        reserve *= 2
    raise EmptyReplyError("model returned no text")


def _model(prov: str) -> str:
    return OPENROUTER_MODEL if prov == "openrouter" else OPENAI_MODEL


def chat(system: str, messages: list[dict], max_tokens: int = 800, temperature: float = 0.7, prov: str | None = None,
         model: str | None = None) -> str:
    """messages: [{"role": "user"|"assistant", "content": str}]"""
    prov = prov or provider()
    if prov == "bedrock":
        msgs = [{"role": m["role"], "content": [{"text": (m["content"] or "").strip() or "..."}]} for m in messages]
        r = _bedrock().converse(
            modelId=BEDROCK_MODEL, system=[{"text": system}], messages=msgs,
            inferenceConfig=_inf(max_tokens, temperature),
        )
        u = r.get("usage", {}); _log_usage("bedrock", BEDROCK_MODEL, u.get("inputTokens", 0), u.get("outputTokens", 0), "chat")
        return "".join(c.get("text", "") for c in r["output"]["message"]["content"])
    if prov in ("openai", "openrouter"):
        kw = dict(model=model or _model(prov), temperature=temperature, messages=[{"role": "system", "content": system}] + messages)
        if prov == "openrouter":
            r = _or_complete(max_tokens=max_tokens, **kw)
        else:
            r = _create(prov, max_completion_tokens=max_tokens, **kw)
        if r.usage:
            _log_usage(prov, model or _model(prov), r.usage.prompt_tokens, r.usage.completion_tokens, "chat")
        return r.choices[0].message.content or ""
    return _mock(system, messages)


def chat_json(system: str, messages: list[dict], max_tokens: int = 2000, prov: str | None = None, model: str | None = None) -> dict:
    text = chat(system + "\n\nRespond with a single JSON object only, no prose, no markdown fences.",
                messages, max_tokens=max_tokens, temperature=0.0, prov=prov, model=model)
    return parse_json(text)


def parse_json(text: str) -> dict:
    text = text.strip()
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError(f"no JSON in model output: {text[:200]}")
    return json.loads(m.group(0))


def run_agent(system: str, user: str, tools: dict, max_steps: int = 12, prov: str | None = None) -> dict:
    """Tool-using agent loop. tools: name -> {"description", "schema", "fn"}. Returns {"final", "trace"}."""
    prov = prov or provider()
    trace = []
    if prov == "bedrock":
        tool_cfg = {"tools": [{"toolSpec": {"name": n, "description": t["description"],
                                            "inputSchema": {"json": t["schema"]}}} for n, t in tools.items()]}
        msgs = [{"role": "user", "content": [{"text": user}]}]
        for _ in range(max_steps):
            r = _bedrock().converse(modelId=BEDROCK_MODEL, system=[{"text": system}], messages=msgs,
                                    toolConfig=tool_cfg, inferenceConfig=_inf(2000, 0.3))
            u = r.get("usage", {}); _log_usage("bedrock", BEDROCK_MODEL, u.get("inputTokens", 0), u.get("outputTokens", 0), "agent")
            out = r["output"]["message"]
            msgs.append(out)
            uses = [c["toolUse"] for c in out["content"] if "toolUse" in c]
            text = "".join(c.get("text", "") for c in out["content"])
            if text:
                trace.append({"type": "thought", "text": text})
            if not uses:
                return {"final": text, "trace": trace}
            results = []
            for u in uses:
                res = _call_tool(tools, u["name"], u["input"], trace)
                results.append({"toolResult": {"toolUseId": u["toolUseId"], "content": [{"json": res}]}})
            msgs.append({"role": "user", "content": results})
        return {"final": "(step limit reached)", "trace": trace}
    if prov in ("openai", "openrouter"):
        oa_tools = [{"type": "function", "function": {"name": n, "description": t["description"], "parameters": t["schema"]}}
                    for n, t in tools.items()]
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        for _ in range(max_steps):
            kw = dict(model=_model(prov), messages=msgs, tools=oa_tools, temperature=0.3)
            r = _or_complete(max_tokens=2000, **kw) if prov == "openrouter" else _create(prov, **kw)
            if r.usage:
                _log_usage(prov, _model(prov), r.usage.prompt_tokens, r.usage.completion_tokens, "agent")
            m = r.choices[0].message
            msgs.append(m.model_dump(exclude_none=True))
            if m.content:
                trace.append({"type": "thought", "text": m.content})
            if not m.tool_calls:
                return {"final": m.content or "", "trace": trace}
            for tc in m.tool_calls:
                res = _call_tool(tools, tc.function.name, json.loads(tc.function.arguments or "{}"), trace)
                msgs.append({"role": "tool", "tool_call_id": tc.id, "content": json.dumps(res)})
        return {"final": "(step limit reached)", "trace": trace}
    return _mock_agent(tools, trace)


def _call_tool(tools, name, args, trace):
    t0 = time.time()
    try:
        res = tools[name]["fn"](**args) if name in tools else {"error": f"unknown tool {name}"}
    except Exception as e:  # tool errors are returned to the model, not raised
        res = {"error": str(e)}
    if not isinstance(res, dict):
        res = {"result": res}
    trace.append({"type": "tool", "name": name, "args": args, "result": res, "ms": int((time.time() - t0) * 1000)})
    return res


def _mock(system, messages):
    last = messages[-1]["content"] if messages else ""
    if "JSON" in system:
        return "{}"
    return f"(offline mock) You said: {last[:80]}"


def _mock_agent(tools, trace):
    for name in ("get_student_profile", "list_cases", "find_free_slots"):
        if name in tools:
            _call_tool(tools, name, {}, trace)
    return {"final": "(offline mock) No LLM configured; the agent only read the profile.", "trace": trace}
