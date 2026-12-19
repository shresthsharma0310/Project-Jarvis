import importlib.util
import os
import sys
from typing import Any, Callable, Dict, List

PLUGINS_DIR = os.getenv("PLUGINS_DIR", "/app/plugins")


class PluginRegistry:
    def __init__(self, plugins_dir: str = PLUGINS_DIR):
        self.plugins_dir = plugins_dir
        self.tools: Dict[str, Dict[str, Any]] = {}
        self.errors: List[str] = []

    def reload(self) -> Dict[str, Any]:
        self.tools = {}
        self.errors = []
        os.makedirs(self.plugins_dir, exist_ok=True)

        for fname in sorted(os.listdir(self.plugins_dir)):
            if not fname.endswith(".py") or fname.startswith("_"):
                continue
            fpath = os.path.join(self.plugins_dir, fname)
            mod_name = f"jarvis_plugin_{fname[:-3]}"
            try:
                if mod_name in sys.modules:
                    del sys.modules[mod_name]
                spec = importlib.util.spec_from_file_location(mod_name, fpath)
                if not spec or not spec.loader:
                    continue
                mod = importlib.util.module_from_spec(spec)
                sys.modules[mod_name] = mod
                spec.loader.exec_module(mod)

                mod_tools = getattr(mod, "TOOLS", [])
                for t in mod_tools:
                    name = (t.get("name") or "").strip()
                    handler: Callable = t.get("handler")
                    if not name or not callable(handler):
                        continue
                    self.tools[name] = {
                        "name": name,
                        "description": t.get("description", ""),
                        "parameters": t.get("parameters") or {"type": "object", "properties": {}, "required": []},
                        "handler": handler,
                        "source_file": fname,
                    }
            except Exception as e:
                self.errors.append(f"{fname}: {e}")

        return self.summary()

    def get_ollama_schemas(self) -> List[Dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t["description"],
                    "parameters": t["parameters"],
                },
            }
            for t in self.tools.values()
        ]

    def summary(self) -> Dict[str, Any]:
        return {
            "count": len(self.tools),
            "tools": [
                {"name": t["name"], "description": t["description"], "source_file": t["source_file"]}
                for t in self.tools.values()
            ],
            "errors": self.errors,
        }

    async def execute(self, name: str, args: Dict[str, Any], settings: Dict[str, str]) -> Dict[str, Any]:
        tool = self.tools.get(name)
        if not tool:
            return {"ok": False, "error": f"Plugin tool '{name}' not found."}
        try:
            res = tool["handler"](args or {}, settings)
            if hasattr(res, "__await__"):
                return await res
            return res
        except Exception as e:
            return {"ok": False, "error": str(e)}


plugin_registry = PluginRegistry()
