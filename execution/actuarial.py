import numpy as np
import pandas as pd


def compute_actuarial_summary(logs_df: pd.DataFrame) -> dict:
    """Calcula métricas actuariales y de riesgo a partir del historial de logs."""
    if logs_df is None or logs_df.empty:
        return {
            "total_cycles": 0,
            "executed_trades": 0,
            "win_rate_pct": 0.0,
            "avg_gain_usd": 0.0,
            "avg_loss_usd": 0.0,
            "expectancy_usd": 0.0,
            "profit_factor": 0.0,
            "max_drawdown_usd": 0.0,
            "max_drawdown_pct": 0.0,
            "return_volatility": 0.0,
        }

    df = logs_df.sort_values("id").reset_index(drop=True).copy()
    equities = df["equity_after"].astype(float)

    # Cambio de patrimonio por ciclo y operaciones ejecutadas (BUY / SELL)
    df["step_pnl"] = equities.diff().fillna(0.0)
    trade_rows = df[df["executed_action"].isin(["BUY", "SELL"])]

    # Para evaluar operaciones cerradas/realizadas o impactos directos en patrimonio:
    pnls = trade_rows["step_pnl"] if not trade_rows.empty else df["step_pnl"]
    wins = pnls[pnls > 0]
    losses = pnls[pnls < 0]

    n_trades = len(trade_rows)
    n_evaluated = len(pnls[pnls != 0])
    win_rate_pct = (len(wins) / n_evaluated * 100.0) if n_evaluated > 0 else 0.0

    avg_gain = float(wins.mean()) if not wins.empty else 0.0
    avg_loss = float(losses.mean()) if not losses.empty else 0.0  # negativo si hay pérdidas

    p_win = (len(wins) / n_evaluated) if n_evaluated > 0 else 0.0
    p_loss = (len(losses) / n_evaluated) if n_evaluated > 0 else 0.0
    expectancy = (p_win * avg_gain) + (p_loss * avg_loss)

    gross_profit = float(wins.sum()) if not wins.empty else 0.0
    gross_loss = abs(float(losses.sum())) if not losses.empty else 0.0
    profit_factor = (gross_profit / gross_loss) if gross_loss > 0 else (float("inf") if gross_profit > 0 else 0.0)

    # Drawdown máximo sobre la curva de patrimonio
    rolling_peak = equities.cummax()
    drawdown_usd = rolling_peak - equities
    max_dd_usd = float(drawdown_usd.max()) if not drawdown_usd.empty else 0.0
    peak_at_max_dd = float(rolling_peak.loc[drawdown_usd.idxmax()]) if max_dd_usd > 0 else float(equities.iloc[0])
    max_dd_pct = (max_dd_usd / peak_at_max_dd * 100.0) if peak_at_max_dd > 0 else 0.0

    step_returns = equities.pct_change().dropna()
    ret_vol = float(step_returns.std()) if not step_returns.empty else 0.0

    return {
        "total_cycles": int(len(df)),
        "executed_trades": int(n_trades),
        "win_rate_pct": round(win_rate_pct, 2),
        "avg_gain_usd": round(avg_gain, 2),
        "avg_loss_usd": round(avg_loss, 2),
        "expectancy_usd": round(expectancy, 2),
        "profit_factor": round(profit_factor, 2) if np.isfinite(profit_factor) else 999.99,
        "max_drawdown_usd": round(max_dd_usd, 2),
        "max_drawdown_pct": round(max_dd_pct, 2),
        "return_volatility": round(ret_vol, 5),
    }
