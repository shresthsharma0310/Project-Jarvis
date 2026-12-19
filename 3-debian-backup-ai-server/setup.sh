#!/usr/bin/env bash
set -e
echo "Starting lightweight Debian Backup AI Server (Ollama :11435 + Kokoro CPU :8881)..."
docker compose up -d
echo "Waiting for Ollama API..."
sleep 5
echo "Pulling lightweight model qwen2.5:1.5b (~986 MB)..."
docker exec jarvis-ollama-fallback ollama pull qwen2.5:1.5b
echo "Done!"
echo "  Ollama Fallback: http://192.168.50.1:11435"
echo "  Kokoro Fallback: http://192.168.50.1:8881"
