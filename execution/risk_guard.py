from config.settings import CONFIG


def check_risk_limits(
    proposed_action: str,
    cash: float,
    shares_held: float,
    current_price: float,
    daily_pnl: float,
) -> tuple[bool, str]:
    """Valida reglas deterministas antes de simular una orden."""
    if current_price <= 0:
        return False, "Precio inválido (<= 0)"

    equity = cash + (shares_held * current_price)
    max_daily_loss_allowed = -(CONFIG.max_daily_loss_pct * equity)
    if daily_pnl <= max_daily_loss_allowed:
        return False, f"Límite de pérdida diaria alcanzado ({daily_pnl:.2f})"

    if proposed_action == "BUY":
        max_allocation = equity * CONFIG.max_position_pct
        current_pos_value = shares_held * current_price
        if current_pos_value >= max_allocation:
            return False, "Límite de exposición máxima por posición alcanzado"
        if cash <= 1.0:
            return False, "Efectivo insuficiente para comprar"
        return True, "Aprobado"

    if proposed_action == "SELL":
        if shares_held <= 0:
            return False, "No hay posición abierta para vender"
        return True, "Aprobado"

    return True, "Mantener / sin operación"
