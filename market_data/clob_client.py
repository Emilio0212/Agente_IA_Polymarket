import requests
from config.settings import CONFIG


def get_midpoint(token_id: str) -> float:
    """Consulta el precio medio actual de un token en el CLOB."""
    url = f"{CONFIG.clob_api_url}/midpoint"
    resp = requests.get(url, params={"token_id": token_id}, timeout=10)
    resp.raise_for_status()
    data = resp.json()
    mid = data.get("mid")
    if mid is None:
        raise ValueError(f"Respuesta sin 'mid' para token_id={token_id}: {data}")
    return float(mid)


def get_orderbook_summary(token_id: str) -> dict:
    """Obtiene mejor bid, mejor ask y spread para dar contexto al análisis."""
    url = f"{CONFIG.clob_api_url}/book"
    resp = requests.get(url, params={"token_id": token_id}, timeout=10)
    resp.raise_for_status()
    book = resp.json()

    bids = book.get("bids", [])
    asks = book.get("asks", [])
    best_bid = float(bids[0]["price"]) if bids else None
    best_ask = float(asks[0]["price"]) if asks else None
    spread = (best_ask - best_bid) if (best_bid is not None and best_ask is not None) else None

    return {
        "best_bid": best_bid,
        "best_ask": best_ask,
        "spread": spread,
    }
