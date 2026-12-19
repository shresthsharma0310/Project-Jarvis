import json
import os
import time
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List

DEBUG_LOG_PATH = os.getenv("DEBUG_LOG_PATH", "/app/debug_logs_24h.jsonl")
RETENTION_SEC = 24 * 60 * 60  # 24 hours
_lock = threading.Lock()


def _prune_lines(lines: List[str], cutoff_ts: float) -> List[str]:
    kept: List[str] = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if float(obj.get("ts", 0)) >= cutoff_ts:
                kept.append(json.dumps(obj, ensure_ascii=False))
        except Exception:
            continue
    return kept


def log_event(entry: Dict[str, Any]) -> None:
    now = time.time()
    cutoff = now - RETENTION_SEC
    record = {
        "ts": now,
        "iso": datetime.fromtimestamp(now, tz=timezone.utc).isoformat(),
        **entry,
    }
    with _lock:
        try:
            existing: List[str] = []
            if os.path.isfile(DEBUG_LOG_PATH):
                with open(DEBUG_LOG_PATH, "r", encoding="utf-8") as f:
                    existing = f.readlines()
            kept = _prune_lines(existing, cutoff)
            kept.append(json.dumps(record, ensure_ascii=False))
            tmp_path = DEBUG_LOG_PATH + ".tmp"
            with open(tmp_path, "w", encoding="utf-8") as f:
                f.write("\n".join(kept) + "\n")
            os.replace(tmp_path, DEBUG_LOG_PATH)
        except Exception as e:
            print(f"[DebugLogger] write error: {e}")


def get_logs(limit: int = 200) -> List[Dict[str, Any]]:
    cutoff = time.time() - RETENTION_SEC
    with _lock:
        if not os.path.isfile(DEBUG_LOG_PATH):
            return []
        try:
            with open(DEBUG_LOG_PATH, "r", encoding="utf-8") as f:
                lines = f.readlines()
            kept = _prune_lines(lines, cutoff)
            items = [json.loads(line) for line in kept]
            items.reverse()  # newest first
            return items[:limit]
        except Exception as e:
            print(f"[DebugLogger] read error: {e}")
            return []


def clear_logs() -> None:
    with _lock:
        try:
            if os.path.isfile(DEBUG_LOG_PATH):
                os.remove(DEBUG_LOG_PATH)
        except Exception as e:
            print(f"[DebugLogger] clear error: {e}")
