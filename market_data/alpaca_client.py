from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockLatestQuoteRequest
from config.settings import CONFIG


def _get_stock_client() -> StockHistoricalDataClient:
    if not CONFIG.alpaca_api_key or not CONFIG.alpaca_secret_key:
        raise ValueError("Faltan ALPACA_API_KEY o ALPACA_SECRET_KEY en el archivo .env")
    return StockHistoricalDataClient(CONFIG.alpaca_api_key, CONFIG.alpaca_secret_key)


def get_alpaca_quote_and_price(symbol: str) -> tuple[float, dict]:
    """Obtiene el último bid/ask y midpoint/precio de un símbolo en Alpaca."""
    sym = symbol.upper().strip()
    client = _get_stock_client()
    req = StockLatestQuoteRequest(symbol_or_symbols=[sym])
    quotes = client.get_stock_latest_quote(req)
    q = quotes[sym]

    bid = float(q.bid_price or 0.0)
    ask = float(q.ask_price or 0.0)

    if bid > 0 and ask > 0:
        price = round((bid + ask) / 2.0, 4)
        spread = round(max(0.0, ask - bid), 4)
    else:
        price = round(ask or bid, 4)
        spread = 0.0

    book = {
        "best_bid": bid,
        "best_ask": ask,
        "spread": spread,
    }
    return price, book
