import time
from config.settings import CONFIG
from market_data.gamma_client import get_top_open_markets
from market_data.clob_client import get_midpoint, get_orderbook_summary
from signals.time_series import evaluate_signal
from local_ai.client import propose_action_with_local_ai
from execution.risk_guard import check_risk_limits
from execution.paper_broker import PaperBroker


def run_once(broker: PaperBroker, market: dict, price_history: list[float]) -> None:
    token_id = market["primary_token_id"]
    price = get_midpoint(token_id)
    book = get_orderbook_summary(token_id)
    price_history.append(price)

    sig = evaluate_signal(price_history, threshold=CONFIG.signal_threshold)
    cash, shares, sod_equity = broker.get_state()
    current_equity = cash + shares * price
    daily_pnl = current_equity - sod_equity

    ai_proposal = propose_action_with_local_ai({
        "market_question": market["question"],
        "token_id": token_id,
        "current_price": price,
        "orderbook": book,
        "signal_stats": sig,
        "portfolio": {"cash": round(cash, 2), "shares": round(shares, 4), "equity": round(current_equity, 2)},
    })

    approved, risk_note = check_risk_limits(
        proposed_action=ai_proposal["action"],
        cash=cash,
        shares_held=shares,
        current_price=price,
        daily_pnl=daily_pnl,
    )

    final_action = ai_proposal["action"] if approved else "HOLD"
    result = broker.step(
        token_id=token_id,
        price=price,
        stat_signal=sig["stat_signal"],
        ai_action=final_action,
        approved=approved,
        risk_note=risk_note,
    )

    print(
        f"[{market['question'][:45]}...] price={price:.3f} | "
        f"stat={sig['stat_signal']} | ai={ai_proposal['action']} | "
        f"exec={result['executed_action']} | equity=${result['equity']} | {risk_note}"
    )


def main() -> None:
    if not CONFIG.paper_mode:
        raise RuntimeError("Esta v0.1 está configurada exclusivamente para PAPER_MODE=true.")

    markets = get_top_open_markets(limit=1)
    if not markets:
        print("No se encontraron mercados abiertos.")
        return

    target_market = markets[0]
    broker = PaperBroker()
    price_history: list[float] = []

    print(f"Iniciando bot v0.1 (Paper) en: {target_market['question']}")
    while True:
        try:
            run_once(broker, target_market, price_history)
        except Exception as exc:
            print(f"[ERROR] Ciclo interrumpido de forma segura: {exc}")
        time.sleep(CONFIG.poll_seconds)


if __name__ == "__main__":
    main()
