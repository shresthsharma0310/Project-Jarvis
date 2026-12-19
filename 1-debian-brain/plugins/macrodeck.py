import re
import httpx
from typing import Any, Dict, List, Tuple

DEFAULT_BASE_URL = "http://192.168.50.1:8091"

_FILLER_WORDS = {
    "open", "launch", "start", "run", "play", "press", "hit", "trigger", "execute",
    "click", "use", "the", "my", "on", "in", "a", "an", "key", "macro", "button",
    "sound", "app", "game", "please", "jarvis", "can", "you", "loq", "debian", "for", "me",
}


def _base_url(settings: Dict[str, str]) -> str:
    return (settings.get("macrodeck_url") or DEFAULT_BASE_URL).rstrip("/")


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _clean_tokens(text: str) -> set[str]:
    return {w for w in _norm(text).split() if w and w not in _FILLER_WORDS}


def _extract_all_bindings(state: Dict[str, Any]) -> List[Dict[str, Any]]:
    config = state.get("config") or {}
    items: List[Dict[str, Any]] = []

    layers = config.get("layers") or {}
    if isinstance(layers, dict):
        for layer_name, bindings in layers.items():
            if not isinstance(bindings, dict):
                continue
            for key_code, action in bindings.items():
                if not isinstance(action, dict) or not action.get("op"):
                    continue
                file_stem = (action.get("file") or "").rsplit(".", 1)[0]
                label = (action.get("label") or file_stem or action.get("target") or key_code).strip()
                items.append({
                    "scope": layer_name,
                    "key": key_code,
                    "label": label,
                    "op": action.get("op", ""),
                    "action": action,
                })

    global_map = config.get("global") or {}
    if isinstance(global_map, dict):
        for key_code, action in global_map.items():
            if not isinstance(action, dict) or not action.get("op"):
                continue
            file_stem = (action.get("file") or "").rsplit(".", 1)[0]
            label = (action.get("label") or file_stem or action.get("target") or key_code).strip()
            items.append({
                "scope": "global",
                "key": key_code,
                "label": label,
                "op": action.get("op", ""),
                "action": action,
            })

    return items


def _score_binding(query: str, entry: Dict[str, Any], active_layer: str) -> int:
    q_norm = _norm(query)
    if not q_norm:
        return 0

    label_norm = _norm(entry["label"])
    file_norm = _norm((entry["action"].get("file") or "").rsplit(".", 1)[0])
    target_norm = _norm(str(entry["action"].get("target") or ""))
    key_norm = _norm(entry["key"])

    q_tokens = _clean_tokens(query)
    label_tokens = _clean_tokens(entry["label"])
    extra_tokens = _clean_tokens(f"{file_norm} {target_norm}")

    score = 0
    if q_norm == label_norm or (file_norm and q_norm == file_norm):
        score = 120
    elif q_tokens and label_tokens and q_tokens == label_tokens:
        score = 110
    elif label_norm and (label_norm in q_norm or q_norm in label_norm):
        score = 90
    elif file_norm and (file_norm in q_norm or q_norm in file_norm):
        score = 85
    elif q_norm == key_norm:
        score = 75
    elif q_tokens:
        label_overlap = len(q_tokens & label_tokens)
        extra_overlap = len(q_tokens & extra_tokens)
        if label_overlap > 0 or extra_overlap > 0:
            score = label_overlap * 30 + extra_overlap * 15

    if score > 0 and entry["scope"] == active_layer:
        score += 5
    return score


async def macrodeck_press_key(args: Dict[str, Any], settings: Dict[str, str]) -> Dict[str, Any]:
    query = (args.get("query") or "").strip()
    layer_filter = _norm(args.get("layer") or "")
    if not query:
        return {"ok": False, "error": "Provide a key label or action name in 'query'."}

    base = _base_url(settings)
    async with httpx.AsyncClient(timeout=15.0) as client:
        state_resp = await client.get(f"{base}/api/state")
        if state_resp.status_code != 200:
            return {"ok": False, "status_code": state_resp.status_code, "error": "Failed to fetch /api/state"}

        state = state_resp.json()
        active_layer = state.get("active_layer") or "default"
        bindings = _extract_all_bindings(state)

        if layer_filter:
            filtered = [b for b in bindings if _norm(b["scope"]) == layer_filter]
            if filtered:
                bindings = filtered

        scored: List[Tuple[int, Dict[str, Any]]] = [
            (_score_binding(query, b, active_layer), b) for b in bindings
        ]
        scored = [s for s in scored if s[0] > 0]
        scored.sort(key=lambda x: x[0], reverse=True)

        if not scored:
            return {
                "ok": False,
                "error": f"No MacroDeck key matched '{query}'.",
                "available_keys": [
                    {"layer": b["scope"], "key": b["key"], "label": b["label"], "op": b["op"]}
                    for b in bindings
                ],
            }

        best_score, best = scored[0]
        test_resp = await client.post(f"{base}/api/test", json=best["action"])
        return {
            "ok": 200 <= test_resp.status_code < 300,
            "triggered_label": best["label"],
            "layer": best["scope"],
            "key": best["key"],
            "op": best["op"],
            "match_score": best_score,
            "status_code": test_resp.status_code,
        }


async def macrodeck_list_keys(args: Dict[str, Any], settings: Dict[str, str]) -> Dict[str, Any]:
    base = _base_url(settings)
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(f"{base}/api/state")
        if resp.status_code != 200:
            return {"ok": False, "status_code": resp.status_code, "error": resp.text[:300]}
        state = resp.json()
        bindings = _extract_all_bindings(state)
        return {
            "ok": True,
            "active_layer": state.get("active_layer"),
            "grab_enabled": state.get("grab_enabled"),
            "playing_sound": state.get("playing_sound"),
            "keys": [
                {"layer": b["scope"], "key": b["key"], "label": b["label"], "op": b["op"]}
                for b in bindings
            ],
            "sounds": [s.get("name") for s in (state.get("sounds") or []) if isinstance(s, dict)],
        }


async def macrodeck_set_volume(args: Dict[str, Any], settings: Dict[str, str]) -> Dict[str, Any]:
    vol = max(0, min(200, int(args.get("volume", 100))))
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(f"{_base_url(settings)}/api/volume", json={"volume": vol})
        return {"ok": 200 <= resp.status_code < 300, "volume": vol, "status_code": resp.status_code}


async def macrodeck_set_brightness(args: Dict[str, Any], settings: Dict[str, str]) -> Dict[str, Any]:
    bri = max(1, min(100, int(args.get("brightness", 75))))
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(f"{_base_url(settings)}/api/brightness", json={"brightness": bri})
        return {"ok": 200 <= resp.status_code < 300, "brightness": bri, "status_code": resp.status_code}


async def macrodeck_play_sound(args: Dict[str, Any], settings: Dict[str, str]) -> Dict[str, Any]:
    filename = (args.get("file") or "").strip()
    if not filename:
        return {"ok": False, "error": "Provide a sound filename."}
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(f"{_base_url(settings)}/api/sound/play", json={"file": filename})
        return {"ok": 200 <= resp.status_code < 300, "file": filename, "status_code": resp.status_code}


async def macrodeck_stop_all(args: Dict[str, Any], settings: Dict[str, str]) -> Dict[str, Any]:
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(f"{_base_url(settings)}/api/stop")
        return {"ok": 200 <= resp.status_code < 300, "status_code": resp.status_code}


async def macrodeck_set_layer(args: Dict[str, Any], settings: Dict[str, str]) -> Dict[str, Any]:
    target = (args.get("target") or "").strip()
    if not target:
        return {"ok": False, "error": "Layer target is required."}
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(f"{_base_url(settings)}/api/layer", json={"target": target})
        return {"ok": 200 <= resp.status_code < 300, "data": resp.json()}


async def macrodeck_set_grab(args: Dict[str, Any], settings: Dict[str, str]) -> Dict[str, Any]:
    payload: Dict[str, Any] = {}
    if "enabled" in args and args["enabled"] is not None:
        payload["enabled"] = bool(args["enabled"])
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(f"{_base_url(settings)}/api/grab", json=payload)
        return {"ok": 200 <= resp.status_code < 300, "data": resp.json()}


TOOLS = [
    {
        "name": "macrodeck_press_key",
        "description": (
            "ALWAYS call this tool to open apps/games, play sounds, move/snap windows, adjust media, or trigger ANY action mapped to a key on the user's MacroDeck. "
            "Looks up the key name/label live from MacroDeck and executes it via POST /api/test."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "What the user wants to open, play, or trigger (e.g. 'GTA 5', 'Forza Horizon', 'Whatsapp', 'Sigma', 'Left Window', 'Stop Sound')."},
                "layer": {"type": "string", "description": "Optional layer filter (e.g. 'default', 'soundboard', 'global')."},
            },
            "required": ["query"],
        },
        "handler": macrodeck_press_key,
    },
    {
        "name": "macrodeck_list_keys",
        "description": "List all available MacroDeck keys, their labels, layers, and soundboard files.",
        "parameters": {"type": "object", "properties": {}, "required": []},
        "handler": macrodeck_list_keys,
    },
    {
        "name": "macrodeck_set_volume",
        "description": "Set Debian speaker volume from 0 to 200 percent.",
        "parameters": {
            "type": "object",
            "properties": {
                "volume": {"type": "integer", "description": "Volume percentage (0-200)."},
            },
            "required": ["volume"],
        },
        "handler": macrodeck_set_volume,
    },
    {
        "name": "macrodeck_set_brightness",
        "description": "Set Debian screen brightness from 1 to 100 percent.",
        "parameters": {
            "type": "object",
            "properties": {
                "brightness": {"type": "integer", "description": "Brightness percentage (1-100)."},
            },
            "required": ["brightness"],
        },
        "handler": macrodeck_set_brightness,
    },
    {
        "name": "macrodeck_play_sound",
        "description": "Play a sound file directly from the Debian soundboard library by filename (e.g. 'sigma.mp3').",
        "parameters": {
            "type": "object",
            "properties": {
                "file": {"type": "string", "description": "Exact audio filename."},
            },
            "required": ["file"],
        },
        "handler": macrodeck_play_sound,
    },
    {
        "name": "macrodeck_stop_all",
        "description": "Stop all playing sounds and running macro sequences on Debian.",
        "parameters": {"type": "object", "properties": {}, "required": []},
        "handler": macrodeck_stop_all,
    },
    {
        "name": "macrodeck_set_layer",
        "description": "Switch the active MacroDeck layer (e.g. 'default' or 'soundboard').",
        "parameters": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "description": "Target layer name."},
            },
            "required": ["target"],
        },
        "handler": macrodeck_set_layer,
    },
    {
        "name": "macrodeck_set_grab",
        "description": "Enable, disable, or toggle MacroDeck grab mode (F4).",
        "parameters": {
            "type": "object",
            "properties": {
                "enabled": {"type": "boolean", "description": "True to grab for macros, False for Moonlight/local mode."},
            },
            "required": [],
        },
        "handler": macrodeck_set_grab,
    },
]
