import os
import httpx
from typing import Any, Dict, List, Optional

PB_URL = os.getenv("PB_URL", "http://pocketbase:8090").rstrip("/")
PB_ADMIN_EMAIL = os.getenv("PB_ADMIN_EMAIL", "admin@jarvis.local")
PB_ADMIN_PASSWORD = os.getenv("PB_ADMIN_PASSWORD", "jarvisadmin123")


class PocketBaseClient:
    def __init__(self):
        self.base_url = PB_URL
        self.token: Optional[str] = None

    async def authenticate(self):
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{self.base_url}/api/collections/_superusers/auth-with-password",
                json={"identity": PB_ADMIN_EMAIL, "password": PB_ADMIN_PASSWORD},
            )
            resp.raise_for_status()
            self.token = resp.json()["token"]

    async def _headers(self) -> Dict[str, str]:
        if not self.token:
            await self.authenticate()
        return {"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"}

    async def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        headers = await self._headers()
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.request(method, f"{self.base_url}{path}", headers=headers, **kwargs)
            if resp.status_code == 401:
                await self.authenticate()
                headers = await self._headers()
                resp = await client.request(method, f"{self.base_url}{path}", headers=headers, **kwargs)
            return resp

    async def ensure_collections(self):
        await self.authenticate()
        existing_resp = await self._request("GET", "/api/collections?perPage=100")
        existing_resp.raise_for_status()
        existing_map = {c["name"]: c for c in existing_resp.json().get("items", [])}

        schemas = [
            {
                "name": "actions",
                "type": "base",
                "fields": [
                    {"name": "name", "type": "text", "required": True},
                    {"name": "description", "type": "text", "required": True},
                    {"name": "action_type", "type": "text", "required": True},
                    {"name": "config", "type": "json", "required": False},
                    {"name": "enabled", "type": "bool", "required": False},
                ],
            },
            {
                "name": "settings",
                "type": "base",
                "fields": [
                    {"name": "key", "type": "text", "required": True},
                    {"name": "value", "type": "text", "required": False},
                ],
            },
            {
                "name": "memories",
                "type": "base",
                "fields": [
                    {"name": "content", "type": "text", "required": True},
                    {"name": "category", "type": "text", "required": False},
                    {"name": "pinned", "type": "bool", "required": False},
                ],
            },
            {
                "name": "logs",
                "type": "base",
                "fields": [
                    {"name": "transcript", "type": "text", "required": False},
                    {"name": "matched_action", "type": "text", "required": False},
                    {"name": "response_text", "type": "text", "required": False},
                    {"name": "latency_ms", "type": "number", "required": False},
                    {"name": "model_name", "type": "text", "required": False},
                    {"name": "prompt_tokens", "type": "number", "required": False},
                    {"name": "completion_tokens", "type": "number", "required": False},
                    {"name": "total_tokens", "type": "number", "required": False},
                    {"name": "tokens_per_sec", "type": "number", "required": False},
                ],
            },
        ]

        for schema in schemas:
            if schema["name"] not in existing_map:
                resp = await self._request("POST", "/api/collections", json=schema)
                if resp.status_code not in (200, 201):
                    print(f"[PocketBase] Failed creating {schema['name']}: {resp.text}")
            elif schema["name"] in ("logs", "memories"):
                col = existing_map[schema["name"]]
                existing_fields = {f["name"] for f in col.get("fields", [])}
                new_fields = [f for f in schema["fields"] if f["name"] not in existing_fields]
                if new_fields:
                    merged = list(col.get("fields", [])) + new_fields
                    await self._request("PATCH", f"/api/collections/{col['id']}", json={"fields": merged})

        current_settings = await self.get_settings()
        defaults = {
            "ollama_url": os.getenv("OLLAMA_URL", "http://192.168.50.2:11434"),
            "ollama_model": os.getenv("OLLAMA_MODEL", "qwen3:4b-instruct"),
            "ollama_secondary_model": os.getenv("OLLAMA_SECONDARY_MODEL", "qwen3:4b"),
            "dual_model_enabled": os.getenv("DUAL_MODEL_ENABLED", "true"),
            "use_fallback_server": os.getenv("USE_FALLBACK_SERVER", "false"),
            "fallback_ollama_url": os.getenv("FALLBACK_OLLAMA_URL", "http://192.168.50.1:11435"),
            "fallback_ollama_model": os.getenv("FALLBACK_OLLAMA_MODEL", "qwen2.5:1.5b"),
            "fallback_kokoro_url": os.getenv("FALLBACK_KOKORO_URL", "http://192.168.50.1:8881"),
            "humor_level": os.getenv("HUMOR_LEVEL", "0.6"),
            "temperature": os.getenv("TEMPERATURE", "0.7"),
            "num_ctx": os.getenv("NUM_CTX", "4096"),
            "num_predict": os.getenv("NUM_PREDICT", "160"),
            "kokoro_url": os.getenv("KOKORO_URL", "http://192.168.50.2:8880"),
            "kokoro_voice": os.getenv("KOKORO_VOICE", "bm_george+hm_psi"),
            "alarm_server_url": os.getenv("ALARM_SERVER_URL", "http://192.168.50.1:5057"),
            "alarm_api_token": os.getenv("ALARM_API_TOKEN", ""),
            "alarm_default_ringtone_id": os.getenv("ALARM_DEFAULT_RINGTONE_ID", "1"),
            "macrodeck_url": os.getenv("MACRODECK_URL", "http://192.168.50.1:8091"),
            "wake_word": os.getenv("WAKE_WORD", "jarvis"),
            "persistent_call_mode": os.getenv("PERSISTENT_CALL_MODE", "true"),
            "conversation_timeout_sec": os.getenv("CONVERSATION_TIMEOUT_SEC", "25"),
        }
        for k, v in defaults.items():
            if k not in current_settings:
                await self.set_setting(k, v)

    async def list_actions(self, only_enabled: bool = False) -> List[Dict[str, Any]]:
        query = "?perPage=200"
        if only_enabled:
            query += "&filter=(enabled=true)"
        resp = await self._request("GET", f"/api/collections/actions/records{query}")
        resp.raise_for_status()
        return resp.json().get("items", [])

    async def get_action(self, record_id: str) -> Dict[str, Any]:
        resp = await self._request("GET", f"/api/collections/actions/records/{record_id}")
        resp.raise_for_status()
        return resp.json()

    async def create_action(self, data: Dict[str, Any]) -> Dict[str, Any]:
        resp = await self._request("POST", "/api/collections/actions/records", json=data)
        resp.raise_for_status()
        return resp.json()

    async def update_action(self, record_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        resp = await self._request("PATCH", f"/api/collections/actions/records/{record_id}", json=data)
        resp.raise_for_status()
        return resp.json()

    async def delete_action(self, record_id: str) -> None:
        resp = await self._request("DELETE", f"/api/collections/actions/records/{record_id}")
        resp.raise_for_status()

    async def list_memories(self, limit: int = 200) -> List[Dict[str, Any]]:
        resp = await self._request("GET", f"/api/collections/memories/records?perPage={limit}")
        resp.raise_for_status()
        return list(reversed(resp.json().get("items", [])))

    async def create_memory(self, content: str, category: str = "general", pinned: bool = False) -> Dict[str, Any]:
        cat = (category or "general").strip().lower()
        is_pinned = bool(pinned or cat == "preference")
        resp = await self._request(
            "POST",
            "/api/collections/memories/records",
            json={"content": content.strip(), "category": cat, "pinned": is_pinned},
        )
        resp.raise_for_status()
        return resp.json()

    async def update_memory(self, record_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        resp = await self._request("PATCH", f"/api/collections/memories/records/{record_id}", json=data)
        resp.raise_for_status()
        return resp.json()

    async def delete_memory(self, record_id: str) -> None:
        resp = await self._request("DELETE", f"/api/collections/memories/records/{record_id}")
        resp.raise_for_status()

    async def get_settings(self) -> Dict[str, str]:
        resp = await self._request("GET", "/api/collections/settings/records?perPage=100")
        resp.raise_for_status()
        return {item["key"]: item.get("value", "") for item in resp.json().get("items", [])}

    async def set_setting(self, key: str, value: str) -> None:
        resp = await self._request("GET", f"/api/collections/settings/records?filter=(key='{key}')")
        resp.raise_for_status()
        items = resp.json().get("items", [])
        if items:
            await self._request("PATCH", f"/api/collections/settings/records/{items[0]['id']}", json={"value": value})
        else:
            await self._request("POST", "/api/collections/settings/records", json={"key": key, "value": value})

    async def add_log(
        self,
        transcript: str,
        matched_action: str,
        response_text: str,
        latency_ms: int,
        model_name: str = "",
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        total_tokens: int = 0,
        tokens_per_sec: float = 0.0,
    ) -> None:
        await self._request(
            "POST",
            "/api/collections/logs/records",
            json={
                "transcript": transcript,
                "matched_action": matched_action,
                "response_text": response_text,
                "latency_ms": latency_ms,
                "model_name": model_name,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
                "tokens_per_sec": round(tokens_per_sec, 1),
            },
        )

    async def list_logs(self, limit: int = 100) -> List[Dict[str, Any]]:
        resp = await self._request("GET", f"/api/collections/logs/records?perPage={limit}")
        resp.raise_for_status()
        items = resp.json().get("items", [])
        return list(reversed(items))

    async def get_recent_history(self, turns: int = 6) -> List[Dict[str, str]]:
        logs = await self.list_logs(limit=turns)
        history: List[Dict[str, str]] = []
        for l in reversed(logs):
            u = (l.get("transcript") or "").strip()
            a = (l.get("response_text") or "").strip()
            act = (l.get("matched_action") or "").strip()
            if u:
                history.append({"role": "user", "content": u})
            if a:
                history.append({"role": "assistant", "content": a})
        return history


pb = PocketBaseClient()
