"""Plain AI requests for background work (no tools, no chat history), plus the daily AI budget.

Free AI plans have a daily request limit (OpenRouter's free models: about 50 a day, reset at midnight UTC).
Every request Jarvis makes to an online model is counted here. Your own chat is never blocked; the
background agent stops at its share (Settings -> Agent) and always leaves room for you."""
import base64
import datetime as dt
import json
import re
import threading
import time

import httpx

from . import providers
from .config import HOME, get_secret, settings

USAGE_FILE = HOME / "ai_usage.json"
_lock = threading.Lock()


class OutOfBudget(RuntimeError):
    pass


# ------------------------------------------------------------------ budget
def _day():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")  # free plans reset at midnight UTC


def _read():
    try:
        data = json.loads(USAGE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if data.get("day") != _day():
        data = {"day": _day(), "chat": 0, "agent": 0, "exhausted": False, "agents": {}}
    data.setdefault("down", {})       # provider -> unix time it may be tried again
    data.setdefault("why", {})        # provider -> what kind of failure it's resting from
    data.setdefault("providers", {})  # provider -> requests today
    return data


def _write(d):
    USAGE_FILE.write_text(json.dumps(d), encoding="utf-8")


def _all_down(d):
    """True when every provider in the chain is resting (no backup left)."""
    chain = providers.chain()
    now = time.time()
    return bool(chain) and all(d["down"].get(n, 0) > now for n in chain)


def _number(key, default):
    """A whole number from Settings. 0 counts as 0; only an empty box means the default."""
    value = settings.get(key)
    return default if value is None or value == "" else int(value)


def usage():
    with _lock:
        d = _read()
    limit = _number("ai_daily_limit", 50)
    return {"chat": d["chat"], "agent": d["agent"], "total": d["chat"] + d["agent"], "limit": limit,
            "agent_budget": _number("agent_daily_budget", 25),
            # resting because of a limit, not because the internet dropped for a minute
            "exhausted": _all_down(d) and any(d["why"].get(n) != "network" for n in providers.chain()) if providers.chain() else d["exhausted"],
            "by_agent": dict(d.get("agents") or {}), "by_agent_background": dict(d.get("agents_background") or {}), "by_provider": dict(d["providers"]),
            "resting": {n: int(t) for n, t in d["down"].items() if t > time.time()}, "active": active()}


def count(kind="chat", agent=None):
    """Counts one request: as your chat or background work, and under the team member who made it."""
    if not providers.is_cloud():
        return  # a model on this PC has no daily limit
    with _lock:
        d = _read()
        d[kind] = d.get(kind, 0) + 1
        who = agent or ("jarvis" if kind == "chat" else "scholar")
        agents = d.setdefault("agents", {})  # usage files from before the team have no per-agent counts yet
        agents[who] = agents.get(who, 0) + 1
        if kind == "agent":
            own = d.setdefault("agents_background", {})      # what counts against that member's own share
            own[who] = own.get(who, 0) + 1
        pn = providers.name()
        d["providers"][pn] = d["providers"].get(pn, 0) + 1
        _write(d)


def _midnight_utc():
    now = dt.datetime.now(dt.timezone.utc)
    return (now + dt.timedelta(days=1)).replace(hour=0, minute=0, second=5, microsecond=0).timestamp()


def mark_exhausted(provider_name=None, seconds=None, why="daily"):
    """A provider hit its limit: rest it until midnight UTC (when free plans reset), or for `seconds`."""
    with _lock:
        d = _read()
        d["down"][provider_name or providers.name()] = time.time() + seconds if seconds else _midnight_utc()
        d["why"][provider_name or providers.name()] = why
        d["exhausted"] = _all_down(d)
        _write(d)


def is_down(provider_name):
    with _lock:
        return _read()["down"].get(provider_name, 0) > time.time()


def order(heavy=False):
    """Providers to try for the next request: the chain minus the resting ones (the main one if all rest)."""
    chain = providers.chain(True) if heavy else providers.chain()
    up = [n for n in chain if not is_down(n)]
    return up or chain[:1] or [providers.main()]


# In split mode these are worth sending to Groq. Anything about messages or your own things stays on this PC.
HEAVY = re.compile(r"\b(?:presentations?|slides?|essays?|reports?|documents?|research|explain|plan|summari[sz]e|write|code|program|compare|analy[sz]e|"
                   r"homework|assignment|study|revise|quiz|translate|news|latest|why)\b", re.I)
PRIVATE_TALK = re.compile(r"\b(?:reply|message[sd]?|text|tell|send|whatsapp|discord|slack|telegram|e-?mails?|mail|inbox|classroom|teacher|calendar|my tasks?|screen)\b", re.I)


def is_heavy(text):
    return not PRIVATE_TALK.search(text) and bool(HEAVY.search(text) or len(text.split()) > 40)


_LOCAL = r"(?:local|offline|qwen|quinn|gwen|kwen|on[- ]?device)"
_GROQ = r"(?:groq|grok|grock|online|cloud)"
_SPLIT = r"(?:split|automatic|auto|smart|mixed|both)"
_VERB = r"(?:switch|change|swap|move|go|use|put|run|get back|go back)"


def switch_asked(text):
    """("local" | "groq" | "split", size in billions or "") when the words ask to change which model answers, else None.
    Any wording: a verb and the name, or "... model / AI / mode"."""
    t = re.sub(r"[^a-z0-9. -]", " ", text.lower())
    t = re.sub(r"\bnine\b", "9", re.sub(r"\bseven\b", "7", re.sub(r"\bthree\b", "3", " ".join(t.split()))))
    size = re.search(r"\b(\d+) ?(?:b|bn|billion)\b", t)
    if re.match(r"^(?:how|what|why|who|which|is|are|does|do|did|can i|should)\b", t) or len(t.split()) > 18 or not re.search(rf"\b{_VERB}\b", t):
        return None
    noun = r"(?:ai|model|brain|mode|llm)"
    named = r"(?:qwen|quinn|gwen|kwen|groq|grock)"
    for mode, words in (("split", _SPLIT), ("local", _LOCAL), ("groq", _GROQ)):
        if re.search(rf"\b{words}\b(?:[ .-]+[\w.]+){{0,4}}? {noun}\b|\b{noun} (?:to |the )?{words}\b", t) \
                or re.search(rf"\b{_VERB}(?: back| over| me| yourself)*(?: to| on(?:to)?)?(?: the| your)? (?:{_GROQ if mode == 'groq' else words})\b(?!\.\w)", t) \
                and re.search(rf"\b(?:{named}|{noun})\b", t):
            return mode, size[1] if size and mode == "local" else ""
    return None


def active():
    """The provider the next request goes to."""
    return order()[0]


def failure_kind(err):
    """Why a request failed, as far as switching to a backup goes: "daily" (limit for today), "limit" (too many
    requests just now), "credit", "key", "model", "network", or None (anything else: no switching)."""
    msg = str(err)
    low = msg.lower()
    if "insufficient_quota" in low:      # OpenAI's 429 for an account without money: waiting doesn't help
        return "credit"
    if re.search(r"\b429\b", msg) or "resource_exhausted" in low or "rate limit" in low or "rate-limit" in low or "too many requests" in low:
        return "daily" if re.search(r"per[- ]?day|daily", low) else "limit"
    if re.search(r"\b402\b", msg) or "credit" in low or "insufficient" in low or "quota" in low:
        return "credit"
    if "api key" in low or re.search(r"\b40[13]\b", msg) or "permission_denied" in low or "authentication" in low or "unauthorized" in low:
        return "key"
    if "model" in low and re.search(r"\b404\b|model_not_found|does not exist|not a valid model|decommissioned|isn't installed", low):
        return "model"
    if isinstance(err, (httpx.ConnectError, httpx.TimeoutException)) or re.search(
            r"getaddrinfo|couldn't reach|connection error|connection reset|timed out|overloaded|service unavailable|temporarily unavailable|"
            r"internal server error|bad gateway|gateway time-?out|\b(?:error|failed|code|status|http)\W{0,12}5\d\d\b|\b(?:502|503|504|529)\b", low):
        return "network"      # it can't be reached, or it's out of order at the moment
    return None


# How long a provider rests after each kind of failure (None = until midnight UTC).
REST = {"daily": None, "limit": 90, "credit": 6 * 3600, "key": 1800, "model": 1800, "network": 60}


def rest(provider_name, kind):
    if kind in REST:
        mark_exhausted(provider_name, REST[kind], kind)


def _candidates(heavy=False):
    """Models for background requests, best first. In private mode a model on this PC is never replaced by an online one:
    these requests can hold your messages or your screen."""
    names = [n for n in (order(True) if heavy else order()) if n]
    main = providers.main()
    if settings.get("private_mode") and not _online(main):
        names = [n for n in names if not _online(n)] or [main]
    return names


def _online(slot):
    with providers.use(slot):
        return providers.is_cloud()


def _share_left(n=1, agent=None):
    from . import team
    u = usage()
    if agent and (who := team.agent(agent)) and not who.may_use(u["by_agent_background"], n):
        return False
    return u["agent"] + n <= u["agent_budget"] and u["total"] + n <= u["limit"] - _number("ai_chat_reserve", 15)


def agent_may_use(n=1, agent=None):
    """Whether the background agent may make n more requests today, also within that team member's own share."""
    if not (providers.chain(True) if agent == "forge" and providers.mode() else providers.chain()):
        return False
    names = (_candidates(True) if agent == "forge" and providers.mode() else _candidates())
    if any(not _online(x) for x in names):
        return True      # a model on this PC has no daily limit
    return any(not is_down(x) for x in names) and _share_left(n, agent)


def why_waiting(agent=None):
    """Why agent_may_use() said no, for the user."""
    if not providers.chain():
        return "No AI model is set up. Add one in Settings."
    if not _share_left():
        return "Today's AI budget for the agent is used up; the rest waits until it resets."
    if agent and not _share_left(agent=agent):
        return f"{agent.capitalize()}'s share of today's AI budget is used up; the rest waits until it resets."
    names = (_candidates(True) if agent == "forge" and providers.mode() else _candidates())
    with _lock:
        why = {_read()["why"].get(n) for n in names if n}
    if why == {"network"}:
        return "The AI service couldn't be reached; I'll try again at the next check."
    if why & {"key", "model", "credit"}:
        return f"{providers.label(names[0])} isn't working (check its key, model and credit in Settings); the rest waits."
    return "Every AI model you've set up has reached its limit; the rest waits until one resets."


# ------------------------------------------------------------------ one-shot requests
def complete(system, prompt, kind="agent", max_tokens=6000, agent=None, image=None, schema=None):
    """Send one request to the chosen AI model and return its text. Raises OutOfBudget when the agent's
    share is used up, or RuntimeError with a readable message on any other failure. `agent` is the team
    member asking (scholar, forge...), for the per-agent count. `image`: PNG bytes to look at. `schema`: the JSON shape
    a local model is held to (the others get it from the prompt)."""
    heavy = agent == "forge" or kind == "learn" and not settings.get("learn_local")
    heavy = heavy and bool(providers.mode())
    if not (providers.chain(True) if heavy else providers.chain()):
        raise RuntimeError("No AI model is set up. Add one in Settings.")
    if kind == "agent" and not agent_may_use(agent=agent):
        raise OutOfBudget(why_waiting(agent))
    names = _candidates(True) if heavy else _candidates()
    if kind == "learn" and settings.get("learn_local") and providers.mode():
        names = ["ollama"]
    last, why = None, None
    for n in names:
        with providers.use(n):
            if kind == "agent" and providers.is_cloud() and not _share_left(agent=agent):
                last, why = last or OutOfBudget(why_waiting(agent)), why or "budget"
                continue
            try:
                return _complete_one(system, prompt, kind, max_tokens, agent, image, schema)
            except Exception as e:
                last, why = e, failure_kind(e)
                if why is None:
                    raise
                rest(n, why)
    if why in ("daily", "limit"):
        raise OutOfBudget("Every AI model you've set up has reached its limit; the agent waits until one resets.") from last
    raise last


def _complete_one(system, prompt, kind, max_tokens, agent, image=None, schema=None):
    b64 = base64.b64encode(image).decode() if image else ""
    p = providers.current()
    count(kind, agent)
    try:
        if p["kind"] == "anthropic":
            import anthropic
            model = providers.model(providers.current())
            extra = {"output_config": {"effort": settings["anthropic_effort"]}} \
                if re.match(r"claude-(?:opus|sonnet|haiku|fable)-5|claude-opus-4-[5-8]|claude-sonnet-4-6", model) else {}
            client = anthropic.Anthropic(api_key=providers.key(providers.current()), timeout=300)
            with client.messages.stream(model=model, max_tokens=max_tokens, system=system,
                                        messages=[{"role": "user", "content": prompt if not image else [
                                            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": b64}},
                                            {"type": "text", "text": prompt}]}], **extra) as s:
                resp = s.get_final_message()
            if resp.stop_reason == "refusal":
                raise RuntimeError("The AI declined this request.")
            return "".join(b.text for b in resp.content if b.type == "text")
        if p["kind"] == "gemini":
            from google import genai
            from google.genai import types
            client = genai.Client(api_key=providers.key(providers.current()))
            resp = client.models.generate_content(model=providers.model(providers.current()),
                                                  contents=[types.Part.from_bytes(data=image, mime_type="image/png"), prompt] if image else prompt,
                                                  config=types.GenerateContentConfig(system_instruction=system, temperature=0.3))
            return resp.text or ""
        if p["kind"] == "ollama":
            r = httpx.post(settings["ollama_url"] + "/api/chat", timeout=600, json={
                "model": providers.model(providers.current()), "stream": False,
                "think": bool(settings.get("ollama_think", False)),
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt, **({"images": [b64]} if image else {})}],
                **({"format": schema, "keep_alive": "20m", "options": {"temperature": 0, "num_predict": max_tokens}} if schema else {})})
            if r.status_code >= 400:
                raise RuntimeError(ollama_error(r.status_code, r.text, providers.model(p)))
            return r.json()["message"].get("content", "")
        headers = {"Content-Type": "application/json", "X-Title": "Jarvis"}
        if key := providers.key(p):
            headers["Authorization"] = f"Bearer {key}"
        limits = {"temperature": 0.3, "max_tokens": max_tokens}
        if p["provider"] == "openai" and re.match(r"gpt-5|o\d", providers.model(p) or ""):
            limits = {"max_completion_tokens": max_tokens + 4000}      # these models refuse the usual two, and think first (which counts)
        r = httpx.post(providers.base_url(p) + "/chat/completions", headers=headers, timeout=300, json={
            "model": providers.model(p), **limits,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt if not image else [
                {"type": "text", "text": prompt}, {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}}]}]})
        if r.status_code == 429:
            raise RuntimeError(f"{p['label']}'s limit has been reached (429): {r.text[:200]}")
        if r.status_code >= 400:
            raise RuntimeError(f"AI request failed ({r.status_code}): {r.text[:200]}")
        return r.json()["choices"][0]["message"].get("content") or ""
    except httpx.HTTPError as e:
        raise RuntimeError(f"Couldn't reach the AI service: {e}") from e


def ollama_error(status, body, model):
    """Ollama's own reason, in plain words."""
    try:
        said = str(json.loads(body).get("error") or "")
    except (ValueError, AttributeError):
        said = str(body or "")
    if status == 404 and "model" in said.lower():
        return f"The AI model '{model}' isn't installed in Ollama. Pick an installed one in Settings, or run: ollama pull {model}"
    return f"Ollama gave an error {status}: {said[:200]}"


def warm_up():
    """Load a local model into memory ahead of time (it can take 10 seconds or more after a break)."""
    try:
        with providers.use(order()[0]):
            p = providers.current()
            if p and p["kind"] == "ollama":
                httpx.post(settings["ollama_url"] + "/api/generate", json={"model": providers.model(p), "keep_alive": "20m"}, timeout=90)
    except Exception:
        pass                                    # the real request will say what's wrong


def parse_json(text):
    """The first JSON object or array in an AI reply (models sometimes wrap it in prose or ``` fences)."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    start = 0
    while m := re.search(r"[\[{]", text[start:]):
        start += m.start()
        end = _balanced(text, start)
        real = re.match(r"\[\s*(?:[\[{\"\]]|$)|\{\s*(?:[\"}]|$)", text[start:])      # "[3 items]" in the prose isn't JSON
        try:
            if end is None:
                raise ValueError("the JSON in the reply was cut off")
            return _loads(text[start:end])
        except ValueError:
            if real:
                raise
        start = end or start + 1
    raise ValueError("no JSON in the reply")


def _balanced(text, start):
    """Where the bracket opened at `start` closes (just past it), or None."""
    depth, in_str, esc = 0, False, False
    for i, ch in enumerate(text[start:], start):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch in "[{":
            depth += 1
        elif ch in "]}":
            depth -= 1
            if depth == 0:
                return i + 1
    return None


def _loads(s):
    """json.loads, forgiving the slips models often make: line breaks inside strings, trailing commas."""
    try:
        return json.loads(s, strict=False)
    except ValueError:
        return json.loads(re.sub(r",\s*([\]}])", r"\1", s), strict=False)
