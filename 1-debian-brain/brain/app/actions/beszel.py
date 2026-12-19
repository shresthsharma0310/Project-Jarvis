import httpx
from typing import Any, Dict


async def run_beszel_stats(config: Dict[str, Any], args: Dict[str, Any]) -> Dict[str, Any]:
    hub_url = (config.get("hub_url") or "").rstrip("/")
    email = config.get("email") or ""
    password = config.get("password") or ""
    target_name = (args.get("system_name") or config.get("system_name") or "").strip().lower()

    if not hub_url or not email or not password:
        return {"ok": False, "error": "Beszel hub_url, email, and password are required in action config."}

    async with httpx.AsyncClient(timeout=15.0) as client:
        auth_resp = await client.post(
            f"{hub_url}/api/collections/users/auth-with-password",
            json={"identity": email, "password": password},
        )
        if auth_resp.status_code != 200:
            return {"ok": False, "error": f"Beszel auth failed ({auth_resp.status_code}): {auth_resp.text}"}

        token = auth_resp.json().get("token")
        sys_resp = await client.get(
            f"{hub_url}/api/collections/systems/records?perPage=50",
            headers={"Authorization": token},
        )
        if sys_resp.status_code != 200:
            return {"ok": False, "error": f"Failed to fetch Beszel systems ({sys_resp.status_code})"}

        items = sys_resp.json().get("items", [])
        if target_name:
            filtered = [s for s in items if target_name in (s.get("name") or "").lower()]
            if filtered:
                items = filtered

        summaries = []
        for s in items:
            info = s.get("info") or {}
            summaries.append({
                "name": s.get("name", "unknown"),
                "status": s.get("status", "unknown"),
                "cpu_percent": info.get("cpu"),
                "memory_percent": info.get("mp"),
                "disk_percent": info.get("dp"),
                "temp_c": info.get("t"),
                "uptime_sec": info.get("u"),
            })

        return {"ok": True, "systems": summaries}
