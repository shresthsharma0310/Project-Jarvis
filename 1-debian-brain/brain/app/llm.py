import json
import re
from datetime import datetime, timedelta, timezone
import httpx
from typing import Any, Dict, List, Optional, Tuple
from .speech_normalizer import strip_emojis

try:
    from zoneinfo import ZoneInfo
    IST = ZoneInfo("Asia/Kolkata")
except Exception:
    IST = timezone(timedelta(hours=5, minutes=30))

_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "to", "of", "in", "on", "at", "for",
    "and", "or", "if", "it", "my", "me", "i", "you", "your", "do", "does", "did", "what",
    "when", "where", "who", "how", "why", "can", "could", "will", "would", "should", "have",
    "has", "had", "this", "that", "these", "those", "about", "with", "from", "just", "hey",
    "jarvis", "please", "tell", "give", "show", "check", "any", "some", "there", "all",
}

_PREFIX = r"^\s*(?:hey\s+jarvis[, ]+|jarvis[, ]+)?(?:please\s+|can\s+you\s+|could\s+you\s+)?"

_MEMORY_RE = re.compile(
    _PREFIX
    + r"(?:remember(?:\s+that|\s+this)?|save(?:\s+this|\s+that)?\s+to\s+memory|"
    + r"store\s+in\s+memory|add\s+to\s+memory|note\s+down(?:\s+that)?|don'?t\s+forget(?:\s+that)?)"
    + r"[:,\s]+(.+)$",
    re.IGNORECASE,
)

_OPEN_RE = re.compile(
    _PREFIX + r"(?:open|launch|start|run|play|press|trigger)\s+(.+)$",
    re.IGNORECASE,
)

_SEARCH_RE = re.compile(
    _PREFIX + r"(?:search(?:\s+the\s+web)?\s+for|google|look\s+up)\s+(.+)$",
    re.IGNORECASE,
)

_BRIGHTNESS_RE = re.compile(
    r"(?:brightness|screen\s+brightness|dim(?:\s+the)?\s+screen).*?(\d{1,3})\s*%?",
    re.IGNORECASE,
)

_VOLUME_RE = re.compile(
    r"(?:debian\s+)?(?:volume|speaker\s+volume|sound\s+level).*?(\d{1,3})\s*%?",
    re.IGNORECASE,
)

_FOLLOWUP_NUM_RE = re.compile(
    _PREFIX + r"(?:ok(?:ay)?[, ]+)?(?:now\s+)?(?:make|set|change|put|bump|drop)\s+it\s+(?:to\s+)?(\d{1,3})\s*%?\s*[.!?]*$",
    re.IGNORECASE,
)

_ALARM_REL_RE = re.compile(
    r"(?:set|create|add|make)\s+(?:an?\s+)?alarm\s+(?:for\s+)?(?:in\s+)?(\d+)\s*(?:min|mins|minute|minutes)",
    re.IGNORECASE,
)


def get_ist_now() -> datetime:
    return datetime.now(IST)


def _clean_reply(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    if "</think>" in text:
        text = text.split("</think>")[-1]
    text = re.sub(r"\[last_tool:[^\]]*\]\s*", "", text)
    text = strip_emojis(text)
    return text.strip()


def _humor_instruction(humor_level: float) -> str:
    if humor_level <= 0.15:
        return "Keep a completely serious, crisp, factual tone with zero jokes."
    if humor_level <= 0.45:
        return "Use light, occasional subtle Indian humor in plain English when natural."
    if humor_level <= 0.75:
        return "Use a warm, witty personality with subtle Indian humor expressed in plain English."
    return "Be playful, clever, and witty with dry Indian humor in plain English, while staying helpful and concise."


def _select_memories(
    transcript: str,
    memories: Optional[List[Dict[str, Any]]],
    max_relevant: int = 8,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    if not memories:
        return [], []

    pinned_mems: List[Dict[str, Any]] = []
    other_mems: List[Dict[str, Any]] = []
    for m in memories:
        cat = (m.get("category") or "general").strip().lower()
        if m.get("pinned") or cat == "preference":
            pinned_mems.append(m)
        else:
            other_mems.append(m)

    tokens = {
        w for w in re.findall(r"[a-z0-9]+", (transcript or "").lower())
        if len(w) >= 3 and w not in _STOPWORDS
    }
    if not tokens:
        return pinned_mems, []

    scored: List[Tuple[int, Dict[str, Any]]] = []
    for m in other_mems:
        text = f"{m.get('category', '')} {m.get('content', '')}".lower()
        m_tokens = set(re.findall(r"[a-z0-9]+", text))
        overlap = len(tokens & m_tokens)
        if overlap > 0:
            scored.append((overlap, m))

    scored.sort(key=lambda x: x[0], reverse=True)
    return pinned_mems, [m for _, m in scored[:max_relevant]]


def _extract_usage(data: Dict[str, Any]) -> Dict[str, Any]:
    prompt_eval = int(data.get("prompt_eval_count") or 0)
    eval_count = int(data.get("eval_count") or 0)
    eval_dur_ns = float(data.get("eval_duration") or 0)
    tps = (eval_count / (eval_dur_ns / 1e9)) if eval_dur_ns > 0 else 0.0
    return {
        "prompt_tokens": prompt_eval,
        "completion_tokens": eval_count,
        "total_tokens": prompt_eval + eval_count,
        "tokens_per_sec": round(tps, 1),
    }


def _has_tool(tools: List[Dict[str, Any]], name: str) -> bool:
    return any(t.get("function", {}).get("name") == name for t in tools)


def _deterministic_fallback(
    transcript: str,
    tools: List[Dict[str, Any]],
    history: Optional[List[Dict[str, str]]],
) -> Optional[Tuple[str, Dict[str, Any]]]:
    text = (transcript or "").strip()
    lower = text.lower()

    # 1. Explicit memory save
    m = _MEMORY_RE.match(text)
    if m:
        content = m.group(1).strip().rstrip(".")
        if len(content) >= 3:
            c_low = content.lower()
            if any(k in c_low for k in ("always ", "never ", "prefer ", "call me ", "speak ", "respond ")):
                return "save_memory", {"content": content, "category": "preference", "pinned": True}
            if any(k in c_low for k in ("exam", "test", "quiz")):
                return "save_memory", {"content": content, "category": "exam", "pinned": False}
            if any(k in c_low for k in ("remind", "tomorrow")):
                return "save_memory", {"content": content, "category": "reminder", "pinned": False}
            return "save_memory", {"content": content, "category": "general", "pinned": False}

    # 2. Explicit web search
    ms = _SEARCH_RE.match(text)
    if ms:
        q = ms.group(1).strip().rstrip(".!?")
        if len(q) >= 2:
            return "web_search", {"query": q}

    # 3. Stop all sounds on Debian
    if _has_tool(tools, "macrodeck_stop_all") and any(
        p in lower for p in ("stop sound", "stop all sound", "stop audio", "stop sfx", "stop playing")
    ):
        return "macrodeck_stop_all", {}

    # 4. Direct Brightness
    if _has_tool(tools, "macrodeck_set_brightness"):
        mb = _BRIGHTNESS_RE.search(text)
        if mb:
            return "macrodeck_set_brightness", {"brightness": max(1, min(100, int(mb.group(1))))}

    # 5. Direct Volume
    if _has_tool(tools, "macrodeck_set_volume"):
        mv = _VOLUME_RE.search(text)
        if mv:
            return "macrodeck_set_volume", {"volume": max(0, min(200, int(mv.group(1))))}

    # 6. Follow-up numeric command ("ok make it 100%", "set it to 50")
    mf = _FOLLOWUP_NUM_RE.match(text)
    if mf and history:
        num = int(mf.group(1))
        recent_blob = " ".join((h.get("content") or "").lower() for h in history[-4:])
        if "brightness" in recent_blob and _has_tool(tools, "macrodeck_set_brightness"):
            return "macrodeck_set_brightness", {"brightness": max(1, min(100, num))}
        if "volume" in recent_blob and _has_tool(tools, "macrodeck_set_volume"):
            return "macrodeck_set_volume", {"volume": max(0, min(200, num))}

    # 7. Alarms
    if "stop alarm" in lower or "turn off alarm" in lower:
        return "alarm_stop", {}
    if "snooze alarm" in lower:
        ms_min = re.search(r"(\d+)\s*(?:min|minute)", lower)
        return "alarm_snooze", {"minutes": int(ms_min.group(1))} if ms_min else {}
    if "list alarm" in lower or "show alarm" in lower or "my alarms" in lower:
        return "alarm_list", {}
    if "alarm status" in lower:
        return "alarm_status", {}
    ma = _ALARM_REL_RE.search(text)
    if ma:
        return "alarm_create", {"minutes_from_now": int(ma.group(1)), "label": "Alarm"}

    # 8. MacroDeck list keys
    if _has_tool(tools, "macrodeck_list_keys") and any(
        p in lower for p in ("list key", "list my key", "show key", "macrodeck key")
    ):
        return "macrodeck_list_keys", {}

    # 9. MacroDeck open/launch/play/press/trigger
    if _has_tool(tools, "macrodeck_press_key"):
        mo = _OPEN_RE.match(text)
        if mo:
            target = mo.group(1).strip().rstrip(".!?")
            if target and "alarm" not in target.lower() and len(target) >= 2:
                return "macrodeck_press_key", {"query": target}

    # 10. Explicit time in IST
    if _has_tool(tools, "get_server_time") and any(
        p in lower for p in ("what time", "current time", "time in ist", "tell me the time")
    ):
        return "get_server_time", {}

    return None


def build_ollama_tools(
    actions: List[Dict[str, Any]],
    plugin_tools: Optional[List[Dict[str, Any]]] = None,
    dual_model_enabled: bool = True,
) -> List[Dict[str, Any]]:
    tools = [
        {
            "type": "function",
            "function": {
                "name": "save_memory",
                "description": "Save a personal fact, note, reminder, exam date, or preference to persistent memory. Always call this when asked to remember, note down, or save something to memory.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "content": {"type": "string", "description": "Clear concise fact to remember."},
                        "category": {"type": "string", "description": "Category: 'preference', 'exam', 'reminder', or 'general'."},
                        "pinned": {"type": "boolean", "description": "Set true if permanent preference."},
                    },
                    "required": ["content"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "web_search",
                "description": "Search the live web for current facts, news, weather, prices, releases, sports scores, or anything you are unsure about.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Concise search query."},
                    },
                    "required": ["query"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "alarm_status",
                "description": "Check the Debian Alarm Server status, whether an alarm is currently ringing, and the next scheduled alarm.",
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "alarm_stop",
                "description": "Stop the currently ringing alarm on the Debian Alarm Server immediately.",
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "alarm_snooze",
                "description": "Snooze the currently ringing alarm on the Debian Alarm Server.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "minutes": {"type": "integer", "description": "Snooze duration in minutes (1 to 120)."},
                    },
                    "required": [],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "alarm_list",
                "description": "List all scheduled alarms on the Debian Alarm Server with their numeric IDs.",
                "parameters": {"type": "object", "properties": {}, "required": []},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "alarm_create",
                "description": "Create a new alarm on the Debian Alarm Server. For relative times like 'in 1 minute', pass 'minutes_from_now'.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "time": {"type": "string", "description": "Exact 24-hour HH:MM time in IST."},
                        "minutes_from_now": {"type": "integer", "description": "Relative minutes from now."},
                        "label": {"type": "string", "description": "Short label for the alarm."},
                        "days": {"type": "array", "items": {"type": "string"}},
                        "snooze_minutes": {"type": "integer"},
                    },
                    "required": [],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "alarm_update",
                "description": "Edit/modify an existing alarm by ID.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "alarm_id": {"type": "integer"},
                        "time": {"type": "string"},
                        "minutes_from_now": {"type": "integer"},
                        "label": {"type": "string"},
                        "days": {"type": "array", "items": {"type": "string"}},
                        "enabled": {"type": "boolean"},
                        "snooze_minutes": {"type": "integer"},
                    },
                    "required": ["alarm_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "alarm_delete",
                "description": "Delete an existing alarm by numeric ID.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "alarm_id": {"type": "integer"},
                    },
                    "required": ["alarm_id"],
                },
            },
        },
    ]

    if dual_model_enabled:
        tools.append({
            "type": "function",
            "function": {
                "name": "ask_secondary_model",
                "description": "Escalate complex math, coding, logic, or deep reasoning questions to the secondary reasoning model.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "question": {"type": "string", "description": "The full question requiring deep reasoning."},
                    },
                    "required": ["question"],
                },
            },
        })

    for act in actions:
        props: Dict[str, Any] = {}
        if act.get("action_type") == "beszel_stats":
            props["system_name"] = {"type": "string", "description": "Optional specific server name."}
        tools.append({
            "type": "function",
            "function": {
                "name": act["name"],
                "description": act.get("description", ""),
                "parameters": {"type": "object", "properties": props, "required": []},
            },
        })

    if plugin_tools:
        tools.extend(plugin_tools)

    return tools


async def route_command(
    transcript: str,
    actions: List[Dict[str, Any]],
    ollama_url: str,
    model: str,
    history: Optional[List[Dict[str, str]]] = None,
    memories: Optional[List[Dict[str, Any]]] = None,
    plugin_tools: Optional[List[Dict[str, Any]]] = None,
    humor_level: float = 0.6,
    temperature: float = 0.7,
    num_ctx: int = 4096,
    num_predict: int = 160,
    dual_model_enabled: bool = True,
) -> Tuple[Optional[str], Dict[str, Any], str, Dict[str, Any], str]:
    url = f"{ollama_url.rstrip('/')}/api/chat"
    tools = build_ollama_tools(actions, plugin_tools=plugin_tools, dual_model_enabled=dual_model_enabled)

    pinned_mems, relevant_mems = _select_memories(transcript, memories)
    memory_parts = []
    if pinned_mems:
        memory_parts.append(
            "USER PREFERENCES (ALWAYS FOLLOW):\n"
            + "\n".join(f"- {m.get('content', '')}" for m in pinned_mems)
        )
    if relevant_mems:
        memory_parts.append(
            "RELEVANT SAVED MEMORIES:\n"
            + "\n".join(f"- [{m.get('category', 'general')}] {m.get('content', '')}" for m in relevant_mems)
        )
    memory_block = ("\n" + "\n".join(memory_parts)) if memory_parts else ""
    now_str = get_ist_now().strftime("%A, %Y-%m-%d %I:%M %p IST")

    system_prompt = (
        f"You are Jarvis, a sharp, warm, local AI assistant. {_humor_instruction(humor_level)} "
        "Respond STRICTLY in English only. Never use Hindi, Hinglish, emojis, markdown, bullet lists, or asterisks. "
        "Never write '[last_tool: ...]' or bracketed metadata tags. "
        f"Current local time: {now_str}. Running on local model '{model}'. "
        f"{memory_block}\n"
        "RULES:\n"
        "- If the user asks to DO an action (open/launch/play, brightness, volume, alarm, save memory, web search, check stats), emit a real tool call.\n"
        "- If the user gives a short follow-up ('make it 100%', 'set it to 50'), reuse the exact tool from the previous turn.\n"
        "- Otherwise reply directly in 1 to 3 concise spoken English sentences."
    )

    messages: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]
    if history:
        messages.extend(history[-6:])
    messages.append({"role": "user", "content": transcript})

    route_temp = min(float(temperature), 0.2)
    payload: Dict[str, Any] = {
        "model": model,
        "stream": False,
        "think": False,
        "messages": messages,
        "options": {
            "num_ctx": int(num_ctx),
            "num_predict": int(num_predict),
            "temperature": route_temp,
        },
        "tools": tools,
    }

    async with httpx.AsyncClient(timeout=90.0) as client:
        resp = await client.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()

    usage = _extract_usage(data)
    msg = data.get("message", {})
    tool_calls = msg.get("tool_calls") or []
    if tool_calls:
        fn = tool_calls[0].get("function", {})
        name = fn.get("name")
        args = fn.get("arguments") or {}
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except Exception:
                args = {}
        return name, args, "", usage, system_prompt

    fb = _deterministic_fallback(transcript, tools, history)
    if fb:
        return fb[0], fb[1], "", usage, system_prompt

    return None, {}, _clean_reply(msg.get("content") or "Right here, ready when you are."), usage, system_prompt


async def ask_secondary_reasoning(
    question: str,
    ollama_url: str,
    secondary_model: str,
    history: Optional[List[Dict[str, str]]] = None,
    humor_level: float = 0.6,
    temperature: float = 0.5,
    num_ctx: int = 4096,
) -> Tuple[str, Dict[str, Any]]:
    url = f"{ollama_url.rstrip('/')}/api/chat"
    messages: List[Dict[str, str]] = [
        {
            "role": "system",
            "content": (
                f"You are Jarvis's deep-reasoning secondary brain running on '{secondary_model}'. "
                f"{_humor_instruction(humor_level)} "
                "Think carefully inside your reasoning trace, then deliver a crisp final answer in 1 to 4 plain spoken English sentences. "
                "No Hindi, no Hinglish, no emojis, no markdown, no bullet points."
            ),
        }
    ]
    if history:
        messages.extend(history[-4:])
    messages.append({"role": "user", "content": question})

    payload = {
        "model": secondary_model,
        "stream": False,
        "messages": messages,
        "options": {
            "num_ctx": int(num_ctx),
            "num_predict": 400,
            "temperature": float(temperature),
        },
    }
    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await client.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()

    raw = data.get("message", {}).get("content") or ""
    return _clean_reply(raw) or "I thought about it, and I am ready to answer.", _extract_usage(data)


async def summarize_action_result(
    transcript: str,
    action_name: str,
    result: Dict[str, Any],
    ollama_url: str,
    model: str,
    humor_level: float = 0.6,
    temperature: float = 0.6,
    num_ctx: int = 4096,
    num_predict: int = 160,
) -> Tuple[str, Dict[str, Any]]:
    url = f"{ollama_url.rstrip('/')}/api/chat"
    payload = {
        "model": model,
        "stream": False,
        "think": False,
        "messages": [
            {
                "role": "system",
                "content": (
                    f"You are Jarvis, running on model '{model}'. {_humor_instruction(humor_level)} "
                    "Respond STRICTLY in English only. Never use Hindi, Hinglish, emojis, markdown, bullet points, or URLs. "
                    "Summarize the tool result in 1 to 3 natural spoken sentences. Round percentages to whole numbers."
                ),
            },
            {
                "role": "user",
                "content": f"User asked: {transcript}\nTool '{action_name}' returned: {json.dumps(result)}",
            },
        ],
        "options": {
            "num_ctx": int(num_ctx),
            "num_predict": int(num_predict),
            "temperature": float(temperature),
        },
    }
    async with httpx.AsyncClient(timeout=90.0) as client:
        resp = await client.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()
        return _clean_reply(data.get("message", {}).get("content") or "All done."), _extract_usage(data)
