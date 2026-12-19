import asyncio
from typing import Any, Dict, List


def _sync_ddg_search(query: str, max_results: int = 5) -> List[Dict[str, str]]:
    from ddgs import DDGS
    results = []
    with DDGS() as ddgs:
        for r in ddgs.text(query, max_results=max_results):
            results.append({
                "title": r.get("title", ""),
                "snippet": r.get("body", ""),
                "url": r.get("href", ""),
            })
    return results


async def run_web_search(query: str, max_results: int = 5) -> Dict[str, Any]:
    q = (query or "").strip()
    if not q:
        return {"ok": False, "error": "Search query is empty."}
    try:
        results = await asyncio.to_thread(_sync_ddg_search, q, max_results)
        return {"ok": True, "query": q, "results": results}
    except Exception as e:
        return {"ok": False, "error": str(e)}
