from config.settings import CONFIG


def check_risk_limits(
    proposed_action: str,
    cash: float,
    shares_held: float,
    current_price: float,
    daily_pnl: float,
    max_position_pct_override: float | None = None,
) -> tuple[bool, str]:
    """Valida reglas de riesgo deterministas antes de ejecutar una orden."""
    action = proposed_action.upper().strip()

    if action == "HOLD":
        return True, "Mantener / sin operación"

    if current_price <= 0:
        return False, "Precio inválido o no disponible"

    # Límite de pérdida diaria máxima (aplica especialmente a nuevas compras)
    sod_reference = max(CONFIG.initial_capital, cash + shares_held * current_price - daily_pnl)
    max_daily_loss_usd = sod_reference * CONFIG.max_daily_loss_pct
    if action == "BUY" and daily_pnl <= -max_daily_loss_usd:
        return False, f"Límite de pérdida diaria alcanzado (${daily_pnl:,.2f})"

    if action == "BUY":
        if cash < 1.0:
            return False, "Sin efectivo disponible para comprar"

        max_pos_pct = (
            max_position_pct_override
            if max_position_pct_override is not None
            else max(CONFIG.max_position_pct, 0.40)
        )
        total_equity = max(cash + shares_held * current_price, 1.0)
        current_pos_value = shares_held * current_price
        max_pos_value = total_equity * max_pos_pct

        if current_pos_value >= max_pos_value:
            return False, f"Límite de exposición por posición alcanzado ({max_pos_pct*100:.0f}%)"

        return True, "Aprobado por filtro de riesgo"

    if action == "SELL":
        if shares_held <= 0:
            return False, "No hay posición abierta para vender"
        return True, "Aprobado por filtro de riesgo"

    return False, f"Acción no reconocida: {action}"
