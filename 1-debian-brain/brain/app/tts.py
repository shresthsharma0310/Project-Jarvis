import base64
import httpx
from typing import Optional
from .speech_normalizer import normalize_for_speech


async def synthesize_speech(text: str, kokoro_url: str, voice: str = "af_heart") -> Optional[str]:
    if not text or not kokoro_url:
        return None
    spoken_text = normalize_for_speech(text)
    if not spoken_text:
        return None
    url = f"{kokoro_url.rstrip('/')}/v1/audio/speech"
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                url,
                json={
                    "model": "kokoro",
                    "voice": voice,
                    "input": spoken_text,
                    "response_format": "mp3",
                },
            )
            if resp.status_code == 200:
                return base64.b64encode(resp.content).decode("utf-8")
            print(f"[Kokoro TTS] Status {resp.status_code}: {resp.text[:200]}")
    except Exception as e:
        print(f"[Kokoro TTS] Unavailable ({e})")
    return None
