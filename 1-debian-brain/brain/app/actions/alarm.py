import httpx
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional


def _headers(api_token: str) -> Dict[str, str]:
    h = {"Content-Type": "application/json"}
    if api_token and api_token.strip():
        h["Authorization"] = f"Bearer {api_token.strip()}"
    return h


async def _resolve_server_now(client: httpx.AsyncClient, base_url: str, api_token: str) -> datetime:
    try:
        resp = await client.get(f"{base_url.rstrip('/')}/api/status", headers=_headers(api_token))
        if resp.status_code == 200:
            data = resp.json()
            for key in ("server_time", "time", "now", "current_time"):
                val = data.get(key)
                if isinstance(val, str) and val:
                    try:
                        return datetime.fromisoformat(val.replace("Z", "+00:00")).replace(tzinfo=None)
                    except Exception:
                        pass
                    for fmt in ("%Y-%m-%d %H:%M:%S", "%H:%M:%S", "%H:%M"):
                        try:
                            parsed = datetime.strptime(val.strip()[:len(fmt)+2], fmt)
                            if fmt in ("%H:%M:%S", "%H:%M"):
                                now = datetime.now()
                                return now.replace(hour=parsed.hour, minute=parsed.minute, second=parsed.second)
                            return parsed
                        except Exception:
                            pass
    except Exception:
        pass
    return datetime.now()


async def alarm_status(base_url: str, api_token: str = "") -> Dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(f"{base_url.rstrip('/')}/api/status", headers=_headers(api_token))
            return {"ok": 200 <= resp.status_code < 300, "status_code": resp.status_code, "data": resp.json()}
    except Exception as e:
        return {"ok": False, "error": str(e)}


async def alarm_stop(base_url: str, api_token: str = "") -> Dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(f"{base_url.rstrip('/')}/api/alarm/stop", headers=_headers(api_token), json={"source": "jarvis"})
            return {"ok": 200 <= resp.status_code < 300, "status_code": resp.status_code, "data": resp.json()}
    except Exception as e:
        return {"ok": False, "error": str(e)}


async def alarm_snooze(base_url: str, api_token: str = "", minutes: Optional[int] = None) -> Dict[str, Any]:
    payload: Dict[str, Any] = {"source": "jarvis"}
    if minutes is not None:
        payload["minutes"] = max(1, min(120, int(minutes)))
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(f"{base_url.rstrip('/')}/api/alarm/snooze", headers=_headers(api_token), json=payload)
            return {"ok": 200 <= resp.status_code < 300, "status_code": resp.status_code, "data": resp.json()}
    except Exception as e:
        return {"ok": False, "error": str(e)}


async def alarm_list(base_url: str, api_token: str = "") -> Dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(f"{base_url.rstrip('/')}/api/alarms", headers=_headers(api_token))
            return {"ok": 200 <= resp.status_code < 300, "status_code": resp.status_code, "data": resp.json()}
    except Exception as e:
        return {"ok": False, "error": str(e)}


async def alarm_create(
    base_url: str,
    api_token: str,
    time_str: Optional[str] = None,
    minutes_from_now: Optional[int] = None,
    label: str = "Alarm",
    days: Optional[List[str]] = None,
    ringtone_id: int = 1,
    snooze_minutes: int = 5,
) -> Dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            if minutes_from_now is not None and int(minutes_from_now) > 0:
                now = await _resolve_server_now(client, base_url, api_token)
                target = now + timedelta(minutes=int(minutes_from_now))
                computed_time = target.strftime("%H:%M")
                day_abbr = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"][target.weekday()]
                final_days = days if days is not None else [day_abbr]
            else:
                computed_time = (time_str or "07:00").strip()
                final_days = days if days is not None else ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]

            payload = {
                "time": computed_time,
                "label": (label or "Alarm").strip(),
                "days": final_days,
                "ringtone_id": int(ringtone_id or 1),
                "backup_ringtone_id": None,
                "start_volume": 20,
                "end_volume": 90,
                "ramp_seconds": 60,
                "ramp_curve": "linear",
                "snooze_minutes": max(1, min(120, int(snooze_minutes or 5))),
                "escalate_after_sec": 180,
                "auto_timeout_sec": 900,
            }
            resp = await client.post(f"{base_url.rstrip('/')}/api/alarms", headers=_headers(api_token), json=payload)
            return {"ok": 200 <= resp.status_code < 300, "status_code": resp.status_code, "scheduled_time": computed_time, "data": resp.json()}
    except Exception as e:
        return {"ok": False, "error": str(e)}


async def alarm_update(
    base_url: str,
    api_token: str,
    alarm_id: int,
    time_str: Optional[str] = None,
    minutes_from_now: Optional[int] = None,
    label: Optional[str] = None,
    days: Optional[List[str]] = None,
    enabled: Optional[bool] = None,
    snooze_minutes: Optional[int] = None,
) -> Dict[str, Any]:
    url = f"{base_url.rstrip('/')}/api/alarms/{int(alarm_id)}"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            payload: Dict[str, Any] = {}
            if minutes_from_now is not None and int(minutes_from_now) > 0:
                now = await _resolve_server_now(client, base_url, api_token)
                target = now + timedelta(minutes=int(minutes_from_now))
                payload["time"] = target.strftime("%H:%M")
            elif time_str is not None:
                payload["time"] = time_str.strip()
            if label is not None:
                payload["label"] = label.strip()
            if days is not None:
                payload["days"] = days
            if enabled is not None:
                payload["enabled"] = bool(enabled)
            if snooze_minutes is not None:
                payload["snooze_minutes"] = max(1, min(120, int(snooze_minutes)))

            resp = await client.put(url, headers=_headers(api_token), json=payload)
            if resp.status_code in (404, 405):
                resp = await client.patch(url, headers=_headers(api_token), json=payload)
            return {"ok": 200 <= resp.status_code < 300, "status_code": resp.status_code, "data": resp.json() if resp.text else {}}
    except Exception as e:
        return {"ok": False, "error": str(e)}


async def alarm_delete(base_url: str, api_token: str, alarm_id: int) -> Dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.delete(f"{base_url.rstrip('/')}/api/alarms/{int(alarm_id)}", headers=_headers(api_token))
            return {"ok": 200 <= resp.status_code < 300, "status_code": resp.status_code, "deleted_id": int(alarm_id)}
    except Exception as e:
        return {"ok": False, "error": str(e)}
