from datetime import datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo
    IST = ZoneInfo("Asia/Kolkata")
except Exception:
    IST = timezone(timedelta(hours=5, minutes=30))


async def get_server_time(args: dict, settings: dict) -> dict:
    now = datetime.now(IST)
    return {
        "ok": True,
        "timezone": "IST (UTC+5:30)",
        "local_time": now.strftime("%I:%M %p IST"),
        "date": now.strftime("%A, %B %d, %Y"),
    }


TOOLS = [
    {
        "name": "get_server_time",
        "description": "Get the exact current local time and date in IST (Asia/Kolkata) from the Jarvis server.",
        "parameters": {"type": "object", "properties": {}, "required": []},
        "handler": get_server_time,
    }
]
