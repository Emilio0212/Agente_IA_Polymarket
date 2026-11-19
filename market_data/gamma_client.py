import json
import requests
from config.settings import CONFIG


def get_top_open_markets(limit: int = 5) -> list[dict]:
    """Obtiene mercados abiertos ordenados por volumen y extrae sus token_ids."""
    url = f"{CONFIG.gamma_api_url}/markets"
    params = {
        "limit": limit,
        "closed": "false",
        "order": "volumeNum",
        "ascending": "false",
    }
    resp = requests.get(url, params=params, timeout=10)
    resp.raise_for_status()
    raw_markets = resp.json()

    markets = []
    for m in raw_markets:
        token_ids_raw = m.get("clobTokenIds")
        outcomes_raw = m.get("outcomes")
        if not token_ids_raw or not outcomes_raw:
            continue

        token_ids = json.loads(token_ids_raw) if isinstance(token_ids_raw, str) else token_ids_raw
        outcomes = json.loads(outcomes_raw) if isinstance(outcomes_raw, str) else outcomes_raw

        if token_ids:
            markets.append({
                "id": m.get("id"),
                "question": m.get("question"),
                "slug": m.get("slug"),
                "outcomes": outcomes,
                "token_ids": token_ids,
                "primary_token_id": token_ids[0],
            })
    return markets
