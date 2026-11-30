from alpaca.trading.client import TradingClient
from alpaca.trading.enums import OrderSide, TimeInForce
from alpaca.trading.requests import MarketOrderRequest
from config.settings import CONFIG


def get_trading_client() -> TradingClient:
    if not CONFIG.alpaca_api_key or not CONFIG.alpaca_secret_key:
        raise ValueError("Faltan ALPACA_API_KEY o ALPACA_SECRET_KEY en .env")
    return TradingClient(
        api_key=CONFIG.alpaca_api_key,
        secret_key=CONFIG.alpaca_secret_key,
        paper=CONFIG.alpaca_paper,
    )


def get_alpaca_account_snapshot() -> dict:
    """Obtiene efectivo disponible, patrimonio y posiciones actuales en Alpaca Paper."""
    client = get_trading_client()
    acct = client.get_account()
    positions = client.get_all_positions()

    pos_map = {
        p.symbol.upper(): {
            "qty": float(p.qty),
            "market_value": float(p.market_value),
            "avg_entry_price": float(p.avg_entry_price),
            "unrealized_pl": float(p.unrealized_pl),
        }
        for p in positions
    }

    return {
        "cash": float(acct.cash),
        "buying_power": float(acct.buying_power),
        "equity": float(acct.equity),
        "positions": pos_map,
    }


def submit_alpaca_order(
    symbol: str,
    action: str,
    notional_usd: float = 100.0,
    qty_to_sell: float = 0.0,
) -> dict:
    """Envía una orden de mercado en Alpaca (por defecto en modo Paper)."""
    action_norm = action.upper().strip()
    sym = symbol.upper().strip()
    client = get_trading_client()

    if action_norm == "BUY":
        if notional_usd < 1.0:
            return {
                "submitted": False,
                "order_id": None,
                "status": "SKIPPED",
                "detail": f"Monto insuficiente para comprar {sym} (${notional_usd:.2f})",
            }
        req = MarketOrderRequest(
            symbol=sym,
            notional=round(notional_usd, 2),
            side=OrderSide.BUY,
            time_in_force=TimeInForce.DAY,
        )
        order = client.submit_order(req)
        return {
            "submitted": True,
            "order_id": str(order.id),
            "status": str(order.status),
            "detail": f"BUY ${notional_usd:.2f} en {sym}",
        }

    if action_norm == "SELL":
        if qty_to_sell <= 0:
            return {
                "submitted": False,
                "order_id": None,
                "status": "SKIPPED",
                "detail": f"Sin acciones disponibles para vender en {sym}",
            }
        req = MarketOrderRequest(
            symbol=sym,
            qty=round(qty_to_sell, 6),
            side=OrderSide.SELL,
            time_in_force=TimeInForce.DAY,
        )
        order = client.submit_order(req)
        return {
            "submitted": True,
            "order_id": str(order.id),
            "status": str(order.status),
            "detail": f"SELL {round(qty_to_sell, 6)} acciones de {sym}",
        }

    return {
        "submitted": False,
        "order_id": None,
        "status": "HOLD",
        "detail": "Sin orden enviada (HOLD)",
    }
