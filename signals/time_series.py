import numpy as np


def compute_returns(prices: list[float]) -> np.ndarray:
    """Calcula rendimientos simples (P_t / P_{t-1}) - 1 para estabilizar la serie."""
    arr = np.asarray(prices, dtype=np.float64)
    if arr.size < 2:
        return np.array([], dtype=np.float64)
    valid = (arr[:-1] > 0) & (arr[1:] > 0)
    if not np.all(valid):
        return np.array([], dtype=np.float64)
    return np.diff(arr) / arr[:-1]


def evaluate_signal(prices: list[float], threshold: float = 0.015) -> dict:
    """Genera una señal cuantitativa base (BUY / SELL / HOLD) con filtro de umbral."""
    returns = compute_returns(prices)
    if returns.size < 2:
        return {
            "stat_signal": "HOLD",
            "momentum_score": 0.0,
            "volatility": 0.0,
            "reason": "Historial insuficiente para evaluar señal",
        }

    recent_window = returns[-5:]
    mean_ret = float(np.mean(recent_window))
    last_ret = float(recent_window[-1])
    momentum_score = (0.65 * last_ret) + (0.35 * mean_ret)

    vol_window = returns[-20:] if returns.size >= 20 else returns
    volatility = float(np.std(vol_window, ddof=1)) if vol_window.size > 1 else 0.0

    if momentum_score >= threshold:
        stat_signal = "BUY"
    elif momentum_score <= -threshold:
        stat_signal = "SELL"
    else:
        stat_signal = "HOLD"

    return {
        "stat_signal": stat_signal,
        "momentum_score": round(momentum_score, 6),
        "volatility": round(volatility, 6),
        "reason": f"Momentum={momentum_score:.4f} (último={last_ret:.4f}, media={mean_ret:.4f}), umbral={threshold:.4f}",
    }
