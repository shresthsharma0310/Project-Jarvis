import httpx
from typing import Any, Dict, List, Optional


def _cfg(settings: Dict[str, str]):
    base_url = (settings.get("alarm_server_url") or "http://192.168.50.1:5057").rstrip("/")
    token = (settings.get("alarm_api_token") or "").strip()
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    default_ringtone = int(settings.get("alarm_default_ringtone_id") or 1)
    return base_url, headers, default_ringtone


async def _fetch_alarms(client: httpx.AsyncClient, base_url: str, headers: Dict[str, str]) -> List[Dict[str, Any]]:
    resp = await client.get(f"{base_url}/api/alarms", headers=headers)
    if resp.status_code != 200:
        return []
    data = resp.json()
    return data.get("alarms", []) if isinstance(data, dict) else []


async def _resolve_alarm(
    client: httpx.AsyncClient,
    base_url: str,
    headers: Dict[str, str],
    alarm_id: Optional[int] = None,
    match: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    alarms = await _fetch_alarms(client, base_url, headers)
    if not alarms:
        return None
    if alarm_id is not None:
        for a in alarms:
            if int(a.get("id", -1)) == int(alarm_id):
                return a
        return None
    if match:
        q = match.strip().lower()
        for a in alarms:
            if q in (a.get("label") or "").lower() or q in (a.get("time") or "").lower():
                return a
    if len(alarms) == 1:
        return alarms[0]
    return None


async def _resolve_ringtone_id(
    client: httpx.AsyncClient,
    base_url: str,
    headers: Dict[str, str],
    ringtone_id: Optional[int] = None,
    ringtone_name: Optional[str] = None,
) -> Optional[int]:
    if ringtone_id is not None:
        return int(ringtone_id)
    if not ringtone_name:
        return None
    resp = await client.get(f"{base_url}/api/ringtones", headers=headers)
    if resp.status_code != 200:
        return None
    data = resp.json()
    items = data.get("ringtones", data) if isinstance(data, dict) else data
    q = ringtone_name.strip().lower()
    if isinstance(items, list):
        for r in items:
            if q in (r.get("name") or "").lower():
                return int(r.get("id"))
    return None


async def _update_alarm_request(
    client: httpx.AsyncClient,
    base_url: str,
    headers: Dict[str, str],
    alarm_id: int,
    payload: Dict[str, Any],
) -> httpx.Response:
    resp = await client.put(f"{base_url}/api/alarms/{alarm_id}", headers=headers, json=payload)
    if resp.status_code in (404, 405):
        resp = await client.patch(f"{base_url}/api/alarms/{alarm_id}", headers=headers, json=payload)
    return resp


async def alarm_set_enabled(args: Dict[str, Any], settings: Dict[str, str]) -> Dict[str, Any]:
    base_url, headers, _ = _cfg(settings)
    enabled = bool(args.get("enabled"))
    alarm_id = args.get("alarm_id")
    match = args.get("match")

    async with httpx.AsyncClient(timeout=15.0) as client:
        target = await _resolve_alarm(client, base_url, headers, alarm_id=alarm_id, match=match)
        if not target:
            alarms = await _fetch_alarms(client, base_url, headers)
            return {
                "ok": False,
                "error": "Could not uniquely match the alarm. Ask the user to specify the ID, time, or label.",
                "available_alarms": [
                    {"id": a.get("id"), "time": a.get("time"), "label": a.get("label"), "enabled": a.get("enabled")}
                    for a in alarms
                ],
            }

        aid = int(target["id"])
        resp = await _update_alarm_request(client, base_url, headers, aid, {"enabled": enabled})
        if resp.status_code not in (200, 201, 204):
            if bool(target.get("enabled")) != enabled:
                resp = await client.post(f"{base_url}/api/alarms/{aid}/toggle", headers=headers)

        after = await _resolve_alarm(client, base_url, headers, alarm_id=aid)
        verified_state = after.get("enabled") if after else None
        return {
            "ok": resp.status_code in (200, 201, 204) and (verified_state == enabled),
            "alarm_id": aid,
            "time": target.get("time"),
            "label": target.get("label"),
            "requested_enabled": enabled,
            "verified_enabled": verified_state,
            "status_code": resp.status_code,
        }


async def alarm_delete_and_verify(args: Dict[str, Any], settings: Dict[str, str]) -> Dict[str, Any]:
    base_url, headers, _ = _cfg(settings)
    alarm_id = args.get("alarm_id")
    match = args.get("match")

    async with httpx.AsyncClient(timeout=15.0) as client:
        target = await _resolve_alarm(client, base_url, headers, alarm_id=alarm_id, match=match)
        if not target:
            alarms = await _fetch_alarms(client, base_url, headers)
            return {
                "ok": False,
                "error": "Alarm not found. Specify the exact ID, time, or label.",
                "available_alarms": [
                    {"id": a.get("id"), "time": a.get("time"), "label": a.get("label")}
                    for a in alarms
                ],
            }

        aid = int(target["id"])
        del_resp = await client.delete(f"{base_url}/api/alarms/{aid}", headers=headers)
        remaining = await _fetch_alarms(client, base_url, headers)
        still_exists = any(int(a.get("id", -1)) == aid for a in remaining)

        return {
            "ok": (del_resp.status_code in (200, 204)) and (not still_exists),
            "deleted_id": aid,
            "deleted_label": target.get("label"),
            "deleted_time": target.get("time"),
            "verified_deleted": not still_exists,
            "remaining_count": len(remaining),
        }


async def alarm_list_ringtones(args: Dict[str, Any], settings: Dict[str, str]) -> Dict[str, Any]:
    base_url, headers, _ = _cfg(settings)
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(f"{base_url}/api/ringtones", headers=headers)
        if resp.status_code != 200:
            return {"ok": False, "status_code": resp.status_code, "error": resp.text[:300]}
        return {"ok": True, "data": resp.json()}


async def alarm_set_ringtone(args: Dict[str, Any], settings: Dict[str, str]) -> Dict[str, Any]:
    base_url, headers, _ = _cfg(settings)
    alarm_id = args.get("alarm_id")
    match = args.get("match")
    ringtone_id = args.get("ringtone_id")
    ringtone_name = args.get("ringtone_name")
    backup_ringtone_id = args.get("backup_ringtone_id")

    async with httpx.AsyncClient(timeout=15.0) as client:
        target = await _resolve_alarm(client, base_url, headers, alarm_id=alarm_id, match=match)
        if not target:
            alarms = await _fetch_alarms(client, base_url, headers)
            return {"ok": False, "error": "Could not match the alarm.", "available_alarms": alarms}

        rid = await _resolve_ringtone_id(client, base_url, headers, ringtone_id=ringtone_id, ringtone_name=ringtone_name)
        if rid is None and backup_ringtone_id is None:
            return {"ok": False, "error": "Could not find that ringtone. Try alarm_list_ringtones first."}

        payload: Dict[str, Any] = {}
        if rid is not None:
            payload["ringtone_id"] = rid
        if backup_ringtone_id is not None:
            payload["backup_ringtone_id"] = int(backup_ringtone_id)

        aid = int(target["id"])
        resp = await _update_alarm_request(client, base_url, headers, aid, payload)
        after = await _resolve_alarm(client, base_url, headers, alarm_id=aid)

        return {
            "ok": resp.status_code in (200, 201, 204),
            "alarm_id": aid,
            "label": target.get("label"),
            "updated_ringtone_id": after.get("ringtone_id") if after else rid,
            "ringtone_name": after.get("ringtone_name") if after else ringtone_name,
            "status_code": resp.status_code,
        }


async def alarm_edit_ringtone(args: Dict[str, Any], settings: Dict[str, str]) -> Dict[str, Any]:
    base_url, headers, _ = _cfg(settings)
    ringtone_id = args.get("ringtone_id")
    new_name = (args.get("name") or "").strip()
    if ringtone_id is None or not new_name:
        return {"ok": False, "error": "Both ringtone_id and new name are required."}

    async with httpx.AsyncClient(timeout=15.0) as client:
        rid = int(ringtone_id)
        payload = {"name": new_name}
        resp = await client.put(f"{base_url}/api/ringtones/{rid}", headers=headers, json=payload)
        if resp.status_code in (404, 405):
            resp = await client.patch(f"{base_url}/api/ringtones/{rid}", headers=headers, json=payload)
        return {
            "ok": resp.status_code in (200, 201, 204),
            "status_code": resp.status_code,
            "ringtone_id": rid,
            "new_name": new_name,
            "response": resp.text[:300],
        }


TOOLS = [
    {
        "name": "alarm_set_enabled",
        "description": (
            "Enable or disable an alarm and automatically VERIFY its new state on the Debian Alarm Server. "
            "Use this whenever the user asks to enable, disable, turn on, or turn off an alarm."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "enabled": {"type": "boolean", "description": "True to enable/turn on, False to disable/turn off."},
                "alarm_id": {"type": "integer", "description": "Optional numeric alarm ID."},
                "match": {"type": "string", "description": "Optional alarm label or time (e.g. 'morning' or '07:00') to find the alarm automatically."},
            },
            "required": ["enabled"],
        },
        "handler": alarm_set_enabled,
    },
    {
        "name": "alarm_delete_and_verify",
        "description": "Delete an alarm and automatically CHECK/VERIFY that it was actually removed from the Debian Alarm Server.",
        "parameters": {
            "type": "object",
            "properties": {
                "alarm_id": {"type": "integer", "description": "Optional numeric alarm ID."},
                "match": {"type": "string", "description": "Optional alarm label or time to locate the alarm."},
            },
            "required": [],
        },
        "handler": alarm_delete_and_verify,
    },
    {
        "name": "alarm_list_ringtones",
        "description": "List all available ringtones on the Debian Alarm Server with their IDs and names.",
        "parameters": {"type": "object", "properties": {}, "required": []},
        "handler": alarm_list_ringtones,
    },
    {
        "name": "alarm_set_ringtone",
        "description": "Change the ringtone (or backup ringtone) of an existing alarm by alarm ID, label, or time.",
        "parameters": {
            "type": "object",
            "properties": {
                "alarm_id": {"type": "integer", "description": "Optional numeric alarm ID."},
                "match": {"type": "string", "description": "Optional alarm label or time."},
                "ringtone_id": {"type": "integer", "description": "Ringtone ID to assign."},
                "ringtone_name": {"type": "string", "description": "Ringtone name to search and assign."},
                "backup_ringtone_id": {"type": "integer", "description": "Optional backup ringtone ID."},
            },
            "required": [],
        },
        "handler": alarm_set_ringtone,
    },
    {
        "name": "alarm_edit_ringtone",
        "description": "Rename/edit a ringtone entry on the Debian Alarm Server by its ringtone_id.",
        "parameters": {
            "type": "object",
            "properties": {
                "ringtone_id": {"type": "integer", "description": "Numeric ID of the ringtone to edit."},
                "name": {"type": "string", "description": "New name for the ringtone."},
            },
            "required": ["ringtone_id", "name"],
        },
        "handler": alarm_edit_ringtone,
    },
]
