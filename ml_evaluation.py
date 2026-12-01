import warnings
import numpy as np
import pandas as pd
import yfinance as yf
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.metrics import brier_score_loss, accuracy_score, roc_auc_score
from sklearn.calibration import calibration_curve

warnings.filterwarnings("ignore")

# ==============================================================================
# 1. CONFIGURACIÓN DEL EXPERIMENTO (SIN MIRAR EL FUTURO)
# ==============================================================================
TICKER = "NVDA"
START_DATE = "2022-01-01"
END_DATE = "2026-11-01"
HORIZON_DAYS = 5          # Predecir si en 5 días el retorno supera el umbral
TARGET_RETURN = 0.015     # +1.5% neto objetivo (alineado a TP vs SL)
EMBARGO_DAYS = 5          # Días muertos entre train y test para evitar fuga temporal
COST_BPS = 10             # 10 bps (0.10%) por transacción (comisión + spread + slippage)
CONFIDENCE_THRESHOLD = 0.60  # Umbral mínimo de probabilidad calibrada para entrar en LONG


def download_and_prepare_features(ticker: str, start: str, end: str) -> pd.DataFrame:
    """Descarga datos OHLCV y crea features estrictamente retrospectivas."""
    df = yf.download(ticker, start=start, end=end, progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna().copy()

    # --- Features exclusivamente del pasado (t, t-1, t-k) ---
    df["ret_1d"] = df["Close"].pct_change(1)
    df["ret_5d"] = df["Close"].pct_change(5)
    df["ret_10d"] = df["Close"].pct_change(10)
    df["ret_20d"] = df["Close"].pct_change(20)

    # Volatilidad histórica (rolling std)
    df["vol_10d"] = df["ret_1d"].rolling(10).std()
    df["vol_20d"] = df["ret_1d"].rolling(20).std()

    # Distancia a medias móviles simples (SMA)
    df["sma_10"] = df["Close"].rolling(10).mean()
    df["sma_30"] = df["Close"].rolling(30).mean()
    df["dist_sma10"] = (df["Close"] - df["sma_10"]) / df["sma_10"]
    df["dist_sma30"] = (df["Close"] - df["sma_30"]) / df["sma_30"]
    df["sma_ratio"] = df["sma_10"] / df["sma_30"] - 1.0

    # RSI de 14 días (Wilder simplificado)
    delta = df["Close"].diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss.replace(0, np.nan)
    df["rsi_14"] = 100.0 - (100.0 / (1.0 + rs))

    # Volumen relativo
    df["vol_ratio"] = df["Volume"] / df["Volume"].rolling(20).mean()

    # --- Variable Objetivo (Target): Retorno futuro a H días ---
    # Nota: forward_ret solo se usa como etiqueta 'y', NUNCA como feature X
    df["forward_ret"] = df["Close"].shift(-HORIZON_DAYS) / df["Close"] - 1.0
    df["daily_next_ret"] = df["Close"].shift(-1) / df["Close"] - 1.0
    df["target"] = (df["forward_ret"] > TARGET_RETURN).astype(int)

    df.dropna(inplace=True)
    return df


def walk_forward_validation(
    df: pd.DataFrame,
    feature_cols: list[str],
    n_splits: int = 5,
    embargo: int = EMBARGO_DAYS,
) -> pd.DataFrame:
    """
    Validación temporal Walk-Forward con ventana expansiva y embargo.
    Nunca mezcla datos al azar ni escala usando estadísticas futuras.
    """
    n = len(df)
    fold_size = n // (n_splits + 1)
    oos_predictions = []

    for fold in range(1, n_splits + 1):
        train_end = fold * fold_size
        test_start = train_end + embargo
        test_end = min((fold + 1) * fold_size, n)

        if test_start >= test_end:
            break

        train_df = df.iloc[:train_end]
        test_df = df.iloc[test_start:test_end]

        X_train, y_train = train_df[feature_cols], train_df["target"]
        X_test = test_df[feature_cols]

        # Modelo 1: Regresión Logística (lineal base calibrado)
        clf_lr = make_pipeline(StandardScaler(), LogisticRegression(C=0.5, max_iter=500))
        clf_lr.fit(X_train, y_train)
        prob_lr = clf_lr.predict_proba(X_test)[:, 1]

        # Modelo 2: Gradient Boosting (no lineal)
        clf_gb = HistGradientBoostingClassifier(
            max_iter=100, max_depth=3, learning_rate=0.05, random_state=42
        )
        clf_gb.fit(X_train, y_train)
        prob_gb = clf_gb.predict_proba(X_test)[:, 1]

        # Ensamble simple de probabilidades
        prob_ens = 0.5 * prob_lr + 0.5 * prob_gb

        fold_res = test_df[["Close", "sma_10", "sma_30", "daily_next_ret", "target"]].copy()
        fold_res["prob_lr"] = prob_lr
        fold_res["prob_gb"] = prob_gb
        fold_res["prob_ml"] = prob_ens
        fold_res["fold"] = fold
        oos_predictions.append(fold_res)

    return pd.concat(oos_predictions)


def simulate_strategy_pnl(
    oos_df: pd.DataFrame,
    signal_series: pd.Series,
    cost_bps: float = COST_BPS,
) -> dict:
    """
    Simula PnL diario fuera de muestra aplicando costos de transacción
    cada vez que cambia la posición (0 -> 1 o 1 -> 0).
    """
    pos = signal_series.astype(int).values
    next_rets = oos_df["daily_next_ret"].values
    cost_rate = cost_bps / 10000.0

    # Detectar cambios de posición (entradas y salidas)
    trades = np.abs(np.diff(pos, prepend=0))
    net_daily_rets = (pos * next_rets) - (trades * cost_rate)

    equity = np.cumprod(1.0 + net_daily_rets)
    total_return = equity[-1] - 1.0
    ann_return = (1.0 + total_return) ** (252 / len(net_daily_rets)) - 1.0
    ann_vol = np.std(net_daily_rets) * np.sqrt(252)
    sharpe = ann_return / ann_vol if ann_vol > 0 else 0.0

    peak = np.maximum.accumulate(equity)
    drawdown = (equity - peak) / peak
    max_dd = float(np.min(drawdown))

    active_days = net_daily_rets[pos == 1]
    win_rate = float(np.mean(active_days > 0)) if len(active_days) > 0 else 0.0

    return {
        "Retorno Total (%)": round(total_return * 100, 2),
        "Retorno Anual (%)": round(ann_return * 100, 2),
        "Sharpe Neto": round(sharpe, 2),
        "Max Drawdown (%)": round(max_dd * 100, 2),
        "Win Rate Días Activos (%)": round(win_rate * 100, 2),
        "Operaciones (cambios pos)": int(np.sum(trades)),
    }


def main() -> None:
    print(f"=== EVALUACIÓN ML WALK-FORWARD SIN FUGA DE DATOS ({TICKER}) ===")
    df = download_and_prepare_features(TICKER, START_DATE, END_DATE)

    feature_cols = [
        "ret_1d", "ret_5d", "ret_10d", "ret_20d",
        "vol_10d", "vol_20d",
        "dist_sma10", "dist_sma30", "sma_ratio",
        "rsi_14", "vol_ratio",
    ]

    oos = walk_forward_validation(df, feature_cols, n_splits=5, embargo=EMBARGO_DAYS)
    print(f"Periodo fuera de muestra (OOS): {oos.index.min().date()} a {oos.index.max().date()} ({len(oos)} días)\n")

    # 1. Calibración y Brier Score
    brier = brier_score_loss(oos["target"], oos["prob_ml"])
    auc = roc_auc_score(oos["target"], oos["prob_ml"])
    prob_true, prob_pred = calibration_curve(oos["target"], oos["prob_ml"], n_bins=5)

    print("--- 1. CALIBRACIÓN Y MÉTRICAS PROBABILÍSTICAS ---")
    print(f"Brier Score (menor es mejor, base ~0.25): {brier:.4f}")
    print(f"ROC-AUC fuera de muestra: {auc:.4f}")
    print("Curva de calibración (Prob. Predicha vs Frecuencia Real):")
    for p_pred, p_true in zip(prob_pred, prob_true):
        print(f"  Predicho: {p_pred:.2%} -> Real: {p_true:.2%}")
    print()

    # 2. Comparación contra 3 Líneas Base (después de costos de 10 bps)
    np.random.seed(42)
    sig_ml = (oos["prob_ml"] >= CONFIDENCE_THRESHOLD).astype(int)
    sig_buy_hold = pd.Series(1, index=oos.index)
    sig_sma_cross = (oos["sma_10"] > oos["sma_30"]).astype(int)
    sig_random = pd.Series(np.random.choice([0, 1], size=len(oos), p=[0.5, 0.5]), index=oos.index)

    results = pd.DataFrame({
        f"Modelo ML (P >= {CONFIDENCE_THRESHOLD:.0%})": simulate_strategy_pnl(oos, sig_ml),
        "Base 1: Buy & Hold": simulate_strategy_pnl(oos, sig_buy_hold),
        "Base 2: Cruce SMA (10/30)": simulate_strategy_pnl(oos, sig_sma_cross),
        "Base 3: Aleatorio (50/50)": simulate_strategy_pnl(oos, sig_random),
    }).T

    print(f"--- 2. COMPARACIÓN FUERA DE MUESTRA CON COSTOS ({COST_BPS} bps/op) ---")
    print(results.to_string())
    print("\nNota: Todas las métricas incluyen comisiones y deslizamiento por cada entrada/salida.")


if __name__ == "__main__":
    main()
