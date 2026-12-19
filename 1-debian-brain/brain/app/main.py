import asyncio
import time
import httpx
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .pb_client import pb
from .llm import route_command, summarize_action_result, ask_secondary_reasoning, get_ist_now
from .tts import synthesize_speech
from .plugin_loader import plugin_registry
from .debug_logger import log_event, get_logs as get_debug_logs, clear_logs as clear_debug_logs
from .actions.executor import execute_action
from .actions.web_search import run_web_search
from .actions.alarm import (
    alarm_status,
    alarm_stop,
    alarm_snooze,
    alarm_list,
    alarm_create,
    alarm_update,
    alarm_delete,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await pb.ensure_collections()
    plugin_registry.reload()
    yield


app = FastAPI(title="Jarvis Brain API v4.7", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class CommandRequest(BaseModel):
    text: str
    history: Optional[List[Dict[str, str]]] = None


class TTSRequest(BaseModel):
    text: str


class MemoryPayload(BaseModel):
    content: str
    category: str = "general"
    pinned: bool = False


class MemoryPatchPayload(BaseModel):
    pinned: Optional[bool] = None
    category: Optional[str] = None
    content: Optional[str] = None


class AlarmCreatePayload(BaseModel):
    time: Optional[str] = None
    minutes_from_now: Optional[int] = None
    label: str = "Alarm"
    days: Optional[List[str]] = None
    snooze_minutes: int = 5


class AlarmUpdatePayload(BaseModel):
    time: Optional[str] = None
    minutes_from_now: Optional[int] = None
    label: Optional[str] = None
    days: Optional[List[str]] = None
    enabled: Optional[bool] = None
    snooze_minutes: Optional[int] = None


class ActionPayload(BaseModel):
    name: str
    description: str
    action_type: str = "webhook"
    config: Dict[str, Any] = {}
    enabled: bool = True


class SettingsPayload(BaseModel):
    ollama_url: Optional[str] = None
    ollama_model: Optional[str] = None
    ollama_secondary_model: Optional[str] = None
    dual_model_enabled: Optional[str] = None
    use_fallback_server: Optional[str] = None
    fallback_ollama_url: Optional[str] = None
    fallback_ollama_model: Optional[str] = None
    fallback_kokoro_url: Optional[str] = None
    humor_level: Optional[str] = None
    temperature: Optional[str] = None
    num_ctx: Optional[str] = None
    num_predict: Optional[str] = None
    kokoro_url: Optional[str] = None
    kokoro_voice: Optional[str] = None
    alarm_server_url: Optional[str] = None
    alarm_api_token: Optional[str] = None
    alarm_default_ringtone_id: Optional[str] = None
    macrodeck_url: Optional[str] = None
    wake_word: Optional[str] = None
    persistent_call_mode: Optional[str] = None
    conversation_timeout_sec: Optional[str] = None


async def _ping_url(url: str, path: str = "") -> bool:
    if not url:
        return False
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            resp = await client.get(f"{url.rstrip('/')}{path}")
            return resp.status_code < 500
    except Exception:
        return False


@app.get("/api/health")
async def health():
    return {"status": "ok", "version": "4.7"}


@app.get("/api/system/status")
async def system_status():
    s = await pb.get_settings()
    primary_ollama = s.get("ollama_url", "http://192.168.50.2:11434")
    backup_ollama = s.get("fallback_ollama_url", "http://192.168.50.1:11435")
    primary_kokoro = s.get("kokoro_url", "http://192.168.50.2:8880")
    backup_kokoro = s.get("fallback_kokoro_url", "http://192.168.50.1:8881")
    alarm_url = s.get("alarm_server_url", "http://192.168.50.1:5057")

    p_ol, b_ol, p_ko, b_ko, al_ok = await asyncio.gather(
        _ping_url(primary_ollama, "/api/tags"),
        _ping_url(backup_ollama, "/api/tags"),
        _ping_url(primary_kokoro, "/health"),
        _ping_url(backup_kokoro, "/health"),
        _ping_url(alarm_url, "/api/status"),
    )
    return {
        "use_fallback_server": str(s.get("use_fallback_server", "false")).lower() == "true",
        "primary_ollama": p_ol,
        "backup_ollama": b_ol,
        "primary_kokoro": p_ko,
        "backup_kokoro": b_ko,
        "alarm_server": al_ok,
    }


@app.post("/api/tts")
async def api_tts(req: TTSRequest):
    s = await pb.get_settings()
    use_fallback = str(s.get("use_fallback_server", "false")).lower() == "true"
    kokoro_url = s.get("kokoro_url", "http://192.168.50.2:8880")
    fallback_kokoro = s.get("fallback_kokoro_url", "http://192.168.50.1:8881")
    voice = s.get("kokoro_voice", "bm_george+hm_psi")

    active_kokoro = fallback_kokoro if use_fallback else kokoro_url
    audio_b64 = await synthesize_speech(req.text, active_kokoro, voice)
    if not audio_b64 and not use_fallback and fallback_kokoro:
        audio_b64 = await synthesize_speech(req.text, fallback_kokoro, voice)
    return {"audio_base64": audio_b64}


@app.get("/api/debug-logs")
async def api_get_debug_logs(limit: int = 200):
    return {"logs": get_debug_logs(limit=limit), "retention_hours": 24}


@app.delete("/api/debug-logs")
async def api_clear_debug_logs():
    clear_debug_logs()
    return {"cleared": True}


@app.get("/api/ollama/models")
async def list_ollama_models():
    settings = await pb.get_settings()
    use_fallback = str(settings.get("use_fallback_server", "false")).lower() == "true"
    ollama_url = (
        settings.get("fallback_ollama_url", "http://192.168.50.1:11435")
        if use_fallback
        else settings.get("ollama_url", "http://192.168.50.2:11434")
    ).rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(f"{ollama_url}/api/tags")
            resp.raise_for_status()
            data = resp.json()
            models = [m.get("name") for m in data.get("models", []) if m.get("name")]
            return {"ok": True, "models": models, "active_url": ollama_url}
    except Exception as e:
        return {"ok": False, "models": [], "active_url": ollama_url, "error": str(e)}


@app.get("/api/plugins")
async def get_plugins():
    return plugin_registry.summary()


@app.post("/api/plugins/reload")
async def reload_plugins():
    return plugin_registry.reload()


@app.get("/api/alarms")
async def api_alarm_list():
    s = await pb.get_settings()
    return await alarm_list(s.get("alarm_server_url", "http://192.168.50.1:5057"), s.get("alarm_api_token", ""))


@app.get("/api/alarms/status")
async def api_alarm_status():
    s = await pb.get_settings()
    return await alarm_status(s.get("alarm_server_url", "http://192.168.50.1:5057"), s.get("alarm_api_token", ""))


@app.post("/api/alarms")
async def api_alarm_create(payload: AlarmCreatePayload):
    s = await pb.get_settings()
    return await alarm_create(
        s.get("alarm_server_url", "http://192.168.50.1:5057"),
        s.get("alarm_api_token", ""),
        time_str=payload.time,
        minutes_from_now=payload.minutes_from_now,
        label=payload.label,
        days=payload.days,
        ringtone_id=int(s.get("alarm_default_ringtone_id") or 1),
        snooze_minutes=payload.snooze_minutes,
    )


@app.put("/api/alarms/{alarm_id}")
async def api_alarm_update(alarm_id: int, payload: AlarmUpdatePayload):
    s = await pb.get_settings()
    return await alarm_update(
        s.get("alarm_server_url", "http://192.168.50.1:5057"),
        s.get("alarm_api_token", ""),
        alarm_id=alarm_id,
        time_str=payload.time,
        minutes_from_now=payload.minutes_from_now,
        label=payload.label,
        days=payload.days,
        enabled=payload.enabled,
        snooze_minutes=payload.snooze_minutes,
    )


@app.delete("/api/alarms/{alarm_id}")
async def api_alarm_delete(alarm_id: int):
    s = await pb.get_settings()
    return await alarm_delete(s.get("alarm_server_url", "http://192.168.50.1:5057"), s.get("alarm_api_token", ""), alarm_id)


@app.post("/api/alarms/stop")
async def api_alarm_stop():
    s = await pb.get_settings()
    return await alarm_stop(s.get("alarm_server_url", "http://192.168.50.1:5057"), s.get("alarm_api_token", ""))


@app.post("/api/alarms/snooze")
async def api_alarm_snooze(minutes: Optional[int] = None):
    s = await pb.get_settings()
    return await alarm_snooze(s.get("alarm_server_url", "http://192.168.50.1:5057"), s.get("alarm_api_token", ""), minutes=minutes)


@app.post("/api/command")
async def process_command(req: CommandRequest):
    start = time.time()
    transcript = req.text.strip()
    if not transcript:
        raise HTTPException(status_code=400, detail="Empty command")

    settings = await pb.get_settings()
    ollama_url = settings.get("ollama_url", "http://192.168.50.2:11434")
    primary_model = settings.get("ollama_model", "qwen3:4b-instruct")
    secondary_model = settings.get("ollama_secondary_model", "qwen3:4b")
    dual_model_enabled = str(settings.get("dual_model_enabled", "true")).lower() == "true"

    use_fallback = str(settings.get("use_fallback_server", "false")).lower() == "true"
    fallback_url = settings.get("fallback_ollama_url", "http://192.168.50.1:11435")
    fallback_model = settings.get("fallback_ollama_model", "qwen2.5:1.5b")
    fallback_kokoro_url = settings.get("fallback_kokoro_url", "http://192.168.50.1:8881")

    active_url = fallback_url if use_fallback else ollama_url
    active_primary = fallback_model if use_fallback else primary_model
    active_dual = False if use_fallback else dual_model_enabled

    humor_level = float(settings.get("humor_level", "0.6"))
    temperature = float(settings.get("temperature", "0.7"))
    num_ctx = int(settings.get("num_ctx", "4096"))
    num_predict = int(settings.get("num_predict", "160"))
    kokoro_url = settings.get("kokoro_url", "http://192.168.50.2:8880")
    kokoro_voice = settings.get("kokoro_voice", "bm_george+hm_psi")
    alarm_url = settings.get("alarm_server_url", "http://192.168.50.1:5057")
    alarm_token = settings.get("alarm_api_token", "")
    alarm_ringtone_id = int(settings.get("alarm_default_ringtone_id") or 1)

    actions = await pb.list_actions(only_enabled=True)
    memories = await pb.list_memories(limit=200)
    history = req.history if req.history is not None else await pb.get_recent_history(turns=6)
    action_map = {a["name"]: a for a in actions}
    plugin_schemas = plugin_registry.get_ollama_schemas()

    matched_action = None
    action_result = None
    tool_args: Dict[str, Any] = {}
    used_secondary = False
    used_fallback = use_fallback
    model_used = f"{active_primary} (fallback)" if use_fallback else active_primary
    error_str = None
    system_prompt_used = ""
    usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "tokens_per_sec": 0.0}

    def _merge_usage(sum_usage: Dict[str, Any]):
        usage["prompt_tokens"] += sum_usage["prompt_tokens"]
        usage["completion_tokens"] += sum_usage["completion_tokens"]
        usage["total_tokens"] += sum_usage["total_tokens"]
        if sum_usage["tokens_per_sec"] > 0:
            usage["tokens_per_sec"] = sum_usage["tokens_per_sec"]

    try:
        try:
            tool_name, tool_args, direct_reply, usage, system_prompt_used = await route_command(
                transcript,
                actions,
                active_url,
                active_primary,
                history=history,
                memories=memories,
                plugin_tools=plugin_schemas,
                humor_level=humor_level,
                temperature=temperature,
                num_ctx=num_ctx,
                num_predict=num_predict,
                dual_model_enabled=active_dual,
            )
        except (httpx.ConnectError, httpx.TimeoutException) as conn_err:
            if not use_fallback:
                print(f"[Fallback] Primary Ollama unreachable ({conn_err}); switching to Debian fallback {fallback_url}")
                active_url = fallback_url
                active_primary = fallback_model
                active_dual = False
                used_fallback = True
                model_used = f"{fallback_model} (auto-fallback)"
                tool_name, tool_args, direct_reply, usage, system_prompt_used = await route_command(
                    transcript,
                    actions,
                    active_url,
                    active_primary,
                    history=history,
                    memories=memories,
                    plugin_tools=plugin_schemas,
                    humor_level=humor_level,
                    temperature=temperature,
                    num_ctx=min(num_ctx, 2048),
                    num_predict=num_predict,
                    dual_model_enabled=False,
                )
            else:
                raise

        if tool_name == "ask_secondary_model":
            matched_action = "ask_secondary_model"
            used_secondary = True
            model_used = f"{active_primary} -> {secondary_model}"
            q = (tool_args.get("question") or transcript).strip()
            reply_text, sec_usage = await ask_secondary_reasoning(
                q,
                active_url,
                secondary_model,
                history=history,
                humor_level=humor_level,
                temperature=min(temperature, 0.6),
                num_ctx=num_ctx,
            )
            action_result = {"ok": True, "secondary_model": secondary_model, "question": q}
            _merge_usage(sec_usage)

        elif tool_name == "save_memory":
            matched_action = "save_memory"
            content = (tool_args.get("content") or transcript).strip()
            category = (tool_args.get("category") or "general").strip().lower()
            pinned = bool(tool_args.get("pinned") or category == "preference")
            saved = await pb.create_memory(content, category, pinned=pinned)
            action_result = {"ok": True, "saved": saved}
            reply_text, sum_usage = await summarize_action_result(
                transcript, tool_name, {"ok": True, "saved_memory": content, "category": category, "always_on": pinned},
                active_url, active_primary, humor_level, temperature, num_ctx, num_predict,
            )
            _merge_usage(sum_usage)

        elif tool_name == "web_search":
            matched_action = "web_search"
            query = (tool_args.get("query") or transcript).strip()
            action_result = await run_web_search(query, max_results=5)
            reply_text, sum_usage = await summarize_action_result(
                transcript, tool_name, action_result, active_url, active_primary, humor_level, temperature, num_ctx, num_predict
            )
            _merge_usage(sum_usage)

        elif tool_name == "alarm_status":
            matched_action = "alarm_status"
            action_result = await alarm_status(alarm_url, alarm_token)
            reply_text, sum_usage = await summarize_action_result(transcript, tool_name, action_result, active_url, active_primary, humor_level, temperature, num_ctx, num_predict)
            _merge_usage(sum_usage)

        elif tool_name == "alarm_stop":
            matched_action = "alarm_stop"
            action_result = await alarm_stop(alarm_url, alarm_token)
            reply_text, sum_usage = await summarize_action_result(transcript, tool_name, action_result, active_url, active_primary, humor_level, temperature, num_ctx, num_predict)
            _merge_usage(sum_usage)

        elif tool_name == "alarm_snooze":
            matched_action = "alarm_snooze"
            action_result = await alarm_snooze(alarm_url, alarm_token, minutes=tool_args.get("minutes"))
            reply_text, sum_usage = await summarize_action_result(transcript, tool_name, action_result, active_url, active_primary, humor_level, temperature, num_ctx, num_predict)
            _merge_usage(sum_usage)

        elif tool_name == "alarm_list":
            matched_action = "alarm_list"
            action_result = await alarm_list(alarm_url, alarm_token)
            reply_text, sum_usage = await summarize_action_result(transcript, tool_name, action_result, active_url, active_primary, humor_level, temperature, num_ctx, num_predict)
            _merge_usage(sum_usage)

        elif tool_name == "alarm_create":
            matched_action = "alarm_create"
            action_result = await alarm_create(
                alarm_url, alarm_token,
                time_str=tool_args.get("time"),
                minutes_from_now=tool_args.get("minutes_from_now"),
                label=tool_args.get("label", "Alarm"),
                days=tool_args.get("days"),
                ringtone_id=alarm_ringtone_id,
                snooze_minutes=tool_args.get("snooze_minutes", 5),
            )
            reply_text, sum_usage = await summarize_action_result(transcript, tool_name, action_result, active_url, active_primary, humor_level, temperature, num_ctx, num_predict)
            _merge_usage(sum_usage)

        elif tool_name == "alarm_update":
            matched_action = "alarm_update"
            action_result = await alarm_update(
                alarm_url, alarm_token,
                alarm_id=int(tool_args.get("alarm_id")),
                time_str=tool_args.get("time"),
                minutes_from_now=tool_args.get("minutes_from_now"),
                label=tool_args.get("label"),
                days=tool_args.get("days"),
                enabled=tool_args.get("enabled"),
                snooze_minutes=tool_args.get("snooze_minutes"),
            )
            reply_text, sum_usage = await summarize_action_result(transcript, tool_name, action_result, active_url, active_primary, humor_level, temperature, num_ctx, num_predict)
            _merge_usage(sum_usage)

        elif tool_name == "alarm_delete":
            matched_action = "alarm_delete"
            action_result = await alarm_delete(alarm_url, alarm_token, alarm_id=int(tool_args.get("alarm_id")))
            reply_text, sum_usage = await summarize_action_result(transcript, tool_name, action_result, active_url, active_primary, humor_level, temperature, num_ctx, num_predict)
            _merge_usage(sum_usage)

        elif tool_name and tool_name in plugin_registry.tools:
            matched_action = tool_name
            action_result = await plugin_registry.execute(tool_name, tool_args, settings)
            reply_text, sum_usage = await summarize_action_result(transcript, tool_name, action_result, active_url, active_primary, humor_level, temperature, num_ctx, num_predict)
            _merge_usage(sum_usage)

        elif tool_name and tool_name in action_map:
            matched_action = tool_name
            action_result = await execute_action(action_map[tool_name], tool_args)
            reply_text, sum_usage = await summarize_action_result(transcript, tool_name, action_result, active_url, active_primary, humor_level, temperature, num_ctx, num_predict)
            _merge_usage(sum_usage)
        else:
            reply_text = direct_reply
    except Exception as e:
        error_str = str(e)
        reply_text = f"I encountered an error talking to the local model: {error_str}"

    # TTS with automatic fallback from LOQ Kokoro -> Debian Kokoro -> (Browser TTS in frontend)
    active_kokoro = fallback_kokoro_url if used_fallback else kokoro_url
    audio_b64 = await synthesize_speech(reply_text, active_kokoro, kokoro_voice)
    if not audio_b64 and not used_fallback and fallback_kokoro_url:
        audio_b64 = await synthesize_speech(reply_text, fallback_kokoro_url, kokoro_voice)

    latency_ms = int((time.time() - start) * 1000)

    try:
        await pb.add_log(
            transcript=transcript,
            matched_action=matched_action or "",
            response_text=reply_text,
            latency_ms=latency_ms,
            model_name=model_used,
            prompt_tokens=usage["prompt_tokens"],
            completion_tokens=usage["completion_tokens"],
            total_tokens=usage["total_tokens"],
            tokens_per_sec=usage["tokens_per_sec"],
        )
    except Exception as e:
        print(f"[Logs] Failed saving log: {e}")

    log_event({
        "transcript": transcript,
        "history_sent": history,
        "system_prompt_preview": system_prompt_used[:1200],
        "matched_action": matched_action,
        "tool_args": tool_args,
        "action_result": action_result,
        "reply": reply_text,
        "model_used": model_used,
        "used_secondary": used_secondary,
        "used_fallback": used_fallback,
        "active_url": active_url,
        "settings_snapshot": {
            "humor_level": humor_level,
            "temperature": temperature,
            "num_ctx": num_ctx,
            "num_predict": num_predict,
            "dual_model_enabled": dual_model_enabled,
            "use_fallback_server": use_fallback,
        },
        "usage": usage,
        "latency_ms": latency_ms,
        "error": error_str,
    })

    return {
        "transcript": transcript,
        "matched_action": matched_action,
        "action_result": action_result,
        "used_secondary": used_secondary,
        "used_fallback": used_fallback,
        "reply": reply_text,
        "audio_base64": audio_b64,
        "latency_ms": latency_ms,
        "model_name": model_used,
        "usage": usage,
    }


@app.get("/api/memories")
async def get_memories():
    return await pb.list_memories(limit=200)


@app.post("/api/memories")
async def add_memory(payload: MemoryPayload):
    return await pb.create_memory(payload.content, payload.category, pinned=payload.pinned)


@app.patch("/api/memories/{record_id}")
async def patch_memory(record_id: str, payload: MemoryPatchPayload):
    return await pb.update_memory(record_id, payload.model_dump(exclude_none=True))


@app.delete("/api/memories/{record_id}")
async def delete_memory(record_id: str):
    await pb.delete_memory(record_id)
    return {"deleted": True}


@app.get("/api/usage")
async def get_usage():
    logs = await pb.list_logs(limit=200)
    total_prompt = sum(int(l.get("prompt_tokens") or 0) for l in logs)
    total_completion = sum(int(l.get("completion_tokens") or 0) for l in logs)
    total_tokens = sum(int(l.get("total_tokens") or 0) for l in logs)
    tps_vals = [float(l.get("tokens_per_sec") or 0) for l in logs if float(l.get("tokens_per_sec") or 0) > 0]
    lat_vals = [int(l.get("latency_ms") or 0) for l in logs if int(l.get("latency_ms") or 0) > 0]
    tool_calls = sum(1 for l in logs if l.get("matched_action"))

    by_model: Dict[str, Dict[str, Any]] = {}
    for l in logs:
        m = l.get("model_name") or "unknown"
        entry = by_model.setdefault(m, {"requests": 0, "tokens": 0})
        entry["requests"] += 1
        entry["tokens"] += int(l.get("total_tokens") or 0)

    return {
        "total_requests": len(logs),
        "tool_calls": tool_calls,
        "total_prompt_tokens": total_prompt,
        "total_completion_tokens": total_completion,
        "total_tokens": total_tokens,
        "avg_tokens_per_sec": round(sum(tps_vals) / len(tps_vals), 1) if tps_vals else 0.0,
        "avg_latency_ms": int(sum(lat_vals) / len(lat_vals)) if lat_vals else 0,
        "by_model": by_model,
        "recent_logs": logs[:30],
    }


@app.get("/api/actions")
async def get_actions():
    return await pb.list_actions(only_enabled=False)


@app.post("/api/actions")
async def create_action(payload: ActionPayload):
    return await pb.create_action(payload.model_dump())


@app.put("/api/actions/{record_id}")
async def update_action(record_id: str, payload: ActionPayload):
    return await pb.update_action(record_id, payload.model_dump())


@app.delete("/api/actions/{record_id}")
async def delete_action(record_id: str):
    await pb.delete_action(record_id)
    return {"deleted": True}


@app.post("/api/actions/{record_id}/test")
async def test_action(record_id: str):
    action = await pb.get_action(record_id)
    result = await execute_action(action, {})
    return {"action": action["name"], "result": result}


@app.get("/api/settings")
async def get_settings():
    return await pb.get_settings()


@app.put("/api/settings")
async def update_settings(payload: SettingsPayload):
    data = payload.model_dump(exclude_none=True)
    for k, v in data.items():
        await pb.set_setting(k, str(v))
    return await pb.get_settings()


@app.get("/api/logs")
async def get_logs():
    return await pb.list_logs(limit=40)
