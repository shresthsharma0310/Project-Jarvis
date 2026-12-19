from typing import Any, Dict
from .beszel import run_beszel_stats
from .webhook import run_webhook


async def execute_action(action: Dict[str, Any], args: Dict[str, Any] | None = None) -> Dict[str, Any]:
    action_type = action.get("action_type", "webhook")
    config = action.get("config") or {}
    args = args or {}

    try:
        if action_type == "beszel_stats":
            return await run_beszel_stats(config, args)
        elif action_type == "webhook":
            return await run_webhook(config, args)
        else:
            return {"ok": False, "error": f"Unknown action_type: {action_type}"}
    except Exception as e:
        return {"ok": False, "error": str(e)}
