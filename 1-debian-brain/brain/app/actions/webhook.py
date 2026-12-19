import json
import httpx
from typing import Any, Dict


async def run_webhook(config: Dict[str, Any], args: Dict[str, Any]) -> Dict[str, Any]:
    url = (config.get("url") or "").strip()
    method = (config.get("method") or "POST").upper()
    headers = config.get("headers") or {}
    body = config.get("body")

    if not url:
        return {"ok": False, "error": "Webhook URL is missing."}

    if isinstance(headers, str):
        try:
            headers = json.loads(headers) if headers.strip() else {}
        except Exception:
            headers = {}

    payload = body
    if isinstance(body, str) and body.strip():
        try:
            payload = json.loads(body)
        except Exception:
            payload = body

    async with httpx.AsyncClient(timeout=15.0) as client:
        req_kwargs: Dict[str, Any] = {"headers": headers}
        if method in ("POST", "PUT", "PATCH") and payload is not None:
            if isinstance(payload, (dict, list)):
                req_kwargs["json"] = payload
            else:
                req_kwargs["content"] = str(payload)

        resp = await client.request(method, url, **req_kwargs)
        preview = resp.text[:500]
        return {
            "ok": 200 <= resp.status_code < 300,
            "status_code": resp.status_code,
            "response": preview,
        }
