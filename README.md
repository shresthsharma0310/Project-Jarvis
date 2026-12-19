# J.A.R.V.I.S. v4.7 — Complete 3-Component Bundle

## Components
1. `1-debian-brain/` — Debian (`192.168.50.1`): Web HUD (`:13430`), Brain API (`:13480`), PocketBase (`:13490`), all plugins (`alarm_pro.py`, `macrodeck.py`, `example_ping.py`), and both Dockerfiles.
2. `2-loq-main-ai-server/` — Windows 11 Lenovo LOQ RTX 5050 (`192.168.50.2`): Ollama GPU (`:11434`) and Kokoro-82M GPU (`:8880`).
3. `3-debian-backup-ai-server/` — Debian HP ProBook 6570b (`192.168.50.1`, i5-3340M / 4GB RAM): Ollama CPU (`:11435`, 2000M cap) and Kokoro-82M CPU (`:8881`, 950M cap).
