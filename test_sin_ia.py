from signals.time_series import evaluate_signal
from execution.risk_guard import check_risk_limits
from execution.paper_broker import PaperBroker


def sim_ai_rule(stat_signal: str) -> dict:
    """Regla ficticia sin LLM: replica la señal estadística solo para probar el flujo."""
    if stat_signal == "BUY":
        return {"action": "BUY", "confidence": 0.85, "reason": "[TEST FICTICIO] Tendencia alcista simulada"}
    if stat_signal == "SELL":
        return {"action": "SELL", "confidence": 0.80, "reason": "[TEST FICTICIO] Tendencia bajista simulada"}
    return {"action": "HOLD", "confidence": 0.50, "reason": "[TEST FICTICIO] Sin señal suficiente"}


def main() -> None:
    # Usa una BD temporal de prueba para no mezclar con tu historial real en data/bot_state.db
    broker = PaperBroker(db_path="data/test_sim.db")
    token_id = "TEST_TOKEN_001"

    # Serie ficticia de precios: sube progresivamente y luego cae
    fake_prices = [
        0.40, 0.42, 0.45, 0.48, 0.52, 0.56, 0.60,  # impulso alcista -> BUY
        0.60, 0.59, 0.58, 0.57, 0.56, 0.55, 0.54,  # retroceso -> HOLD/SELL
        0.52, 0.49, 0.46, 0.43, 0.40, 0.37, 0.34,  # caída fuerte -> SELL
    ]

    history: list[float] = []
    for step_idx, price in enumerate(fake_prices, start=1):
        history.append(price)
        sig = evaluate_signal(history, threshold=0.015)
        ai_prop = sim_ai_rule(sig["stat_signal"])

        cash, shares, sod_equity = broker.get_state()
        daily_pnl = (cash + shares * price) - sod_equity

        approved, risk_note = check_risk_limits(
            proposed_action=ai_prop["action"],
            cash=cash,
            shares_held=shares,
            current_price=price,
            daily_pnl=daily_pnl,
        )

        final_action = ai_prop["action"] if approved else "HOLD"
        res = broker.step(
            token_id=token_id,
            price=price,
            stat_signal=sig["stat_signal"],
            ai_action=final_action,
            approved=approved,
            risk_note=risk_note,
        )

        print(
            f"Paso {step_idx:02d} | p={price:.2f} | stat={sig['stat_signal']:4s} | "
            f"exec={res['executed_action']:4s} | cash=${res['cash']:8.2f} | "
            f"shares={res['shares']:7.2f} | eq=${res['equity']:8.2f} | {risk_note}"
        )


if __name__ == "__main__":
    main()
