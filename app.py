import time
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config.settings import CONFIG
from market_data.gamma_client import get_top_open_markets
from market_data.clob_client import get_midpoint, get_orderbook_summary
from market_data.alpaca_client import get_alpaca_quote_and_price
from signals.time_series import evaluate_signal
from execution.risk_guard import check_risk_limits
from execution.paper_broker import PaperBroker
from execution.alpaca_trader import get_alpaca_account_snapshot, submit_alpaca_order
from execution.actuarial import compute_actuarial_summary


st.set_page_config(
    page_title="Agente Trading — Portafolio 30 Empresas (Paper)",
    page_icon="📈",
    layout="wide",
)

PORTFOLIO_30_STOCKS = [
    "NVDA", "AAPL", "MSFT", "AMZN", "GOOGL", "META", "TSLA", "AMD", "AVGO", "NFLX",
    "JPM", "V", "MA", "BAC", "COST", "WMT", "HD", "PG", "KO", "PEP",
    "DIS", "CRM", "ADBE", "CSCO", "INTC", "QCOM", "ORCL", "LLY", "UNH", "XOM",
]

FAKE_PRICE_SERIES = [
    0.40, 0.42, 0.45, 0.48, 0.52, 0.56, 0.60,
    0.60, 0.59, 0.58, 0.57, 0.56, 0.55, 0.54,
    0.52, 0.49, 0.46, 0.43, 0.40, 0.37, 0.34,
]


@st.cache_resource
def get_broker() -> PaperBroker:
    return PaperBroker()


@st.cache_data(ttl=60)
def load_markets(limit: int = 10) -> list[dict]:
    return get_top_open_markets(limit=limit)


def init_session_state() -> None:
    if "price_histories" not in st.session_state:
        st.session_state.price_histories = {}
    if "last_decision" not in st.session_state:
        st.session_state.last_decision = None
    if "fake_idx" not in st.session_state:
        st.session_state.fake_idx = 0
    if "portfolio_scan_df" not in st.session_state:
        st.session_state.portfolio_scan_df = pd.DataFrame()


def signal_proposal(stat_signal: str, momentum_score: float) -> dict:
    """Genera la propuesta de operación a partir de la señal cuantitativa."""
    conf = min(0.99, round(abs(momentum_score) * 10, 2))
    if stat_signal == "BUY":
        return {
            "action": "BUY",
            "confidence": max(0.55, conf),
            "reason": f"Impulso alcista detectado ({momentum_score:+.4f})",
        }
    if stat_signal == "SELL":
        return {
            "action": "SELL",
            "confidence": max(0.55, conf),
            "reason": f"Presión bajista detectada ({momentum_score:+.4f})",
        }
    return {
        "action": "HOLD",
        "confidence": 0.50,
        "reason": f"Sin cruce de umbral ({momentum_score:+.4f})",
    }


def build_candlestick_chart(ordered_df: pd.DataFrame) -> go.Figure:
    """Construye una gráfica de velas japonesas a partir del historial en SQLite."""
    df = ordered_df.copy().reset_index(drop=True)
    closes = df["price"].astype(float)
    opens = closes.shift(1).fillna(closes.iloc[0])

    body_max = pd.concat([opens, closes], axis=1).max(axis=1)
    body_min = pd.concat([opens, closes], axis=1).min(axis=1)
    wick_pad = ((body_max - body_min) * 0.35).clip(lower=0.003)

    highs = body_max + wick_pad
    lows = (body_min - wick_pad).clip(lower=0.0001)

    fig = go.Figure(
        data=[
            go.Candlestick(
                x=df["id"],
                open=opens,
                high=highs,
                low=lows,
                close=closes,
                name="Precio (Velas)",
                increasing_line_color="#26a69a",
                increasing_fillcolor="#26a69a",
                decreasing_line_color="#ef5350",
                decreasing_fillcolor="#ef5350",
            )
        ]
    )

    buys = df[df["executed_action"] == "BUY"]
    if not buys.empty:
        fig.add_trace(
            go.Scatter(
                x=buys["id"],
                y=buys["price"].astype(float) * 0.985,
                mode="markers",
                name="BUY ejecutado",
                marker=dict(symbol="triangle-up", size=12, color="#00e676"),
            )
        )

    sells = df[df["executed_action"] == "SELL"]
    if not sells.empty:
        fig.add_trace(
            go.Scatter(
                x=sells["id"],
                y=sells["price"].astype(float) * 1.015,
                mode="markers",
                name="SELL ejecutado",
                marker=dict(symbol="triangle-down", size=12, color="#ff5252"),
            )
        )

    fig.update_layout(
        title="Gráfica de Velas Japonesas (Precio y Operaciones Paper)",
        xaxis_title="Ciclo / Registro (id)",
        yaxis_title="Precio",
        xaxis_rangeslider_visible=False,
        height=360,
        margin=dict(l=20, r=20, t=45, b=20),
    )
    return fig


def fetch_market_data(data_source: str, symbol: str, market: dict | None) -> tuple[str, str, float, dict]:
    if data_source == "Datos ficticios":
        token_id = f"FAKE_{symbol}"
        market_label = f"[FICTICIO] {symbol}"
        price = FAKE_PRICE_SERIES[st.session_state.fake_idx % len(FAKE_PRICE_SERIES)]
        st.session_state.fake_idx += 1
        book = {
            "best_bid": round(price - 0.01, 4),
            "best_ask": round(price + 0.01, 4),
            "spread": 0.02,
        }
        return token_id, market_label, price, book

    if data_source == "Alpaca":
        token_id = symbol
        market_label = f"[ALPACA] {symbol}"
        price, book = get_alpaca_quote_and_price(symbol)
        return token_id, market_label, price, book

    assert market is not None
    token_id = market["primary_token_id"]
    market_label = market["question"]
    price = get_midpoint(token_id)
    book = get_orderbook_summary(token_id)
    return token_id, market_label, price, book


def run_bot_cycle(
    broker: PaperBroker,
    data_source: str,
    symbol: str,
    market: dict | None,
    threshold: float,
    auto_execute_paper: bool,
    send_to_alpaca: bool,
    order_notional_usd: float,
    forced_action: str = "Auto (señal estadística)",
    alpaca_snapshot: dict | None = None,
) -> dict:
    token_id, market_label, price, book = fetch_market_data(data_source, symbol, market)

    history = st.session_state.price_histories.setdefault(token_id, [])
    history.append(price)

    sig = evaluate_signal(history, threshold=threshold)
    local_cash, local_shares, local_sod_equity = broker.get_state()

    if data_source == "Alpaca" and alpaca_snapshot is not None:
        available_cash = float(alpaca_snapshot["cash"])
        pos_info = alpaca_snapshot["positions"].get(symbol.upper(), {})
        held_shares = float(pos_info.get("qty", local_shares))
        current_equity = float(alpaca_snapshot["equity"])
        daily_pnl = current_equity - local_sod_equity
    else:
        available_cash = local_cash
        held_shares = local_shares
        current_equity = local_cash + local_shares * price
        daily_pnl = current_equity - local_sod_equity

    proposal = signal_proposal(sig["stat_signal"], sig["momentum_score"])
    if forced_action == "Forzar BUY":
        proposal = {"action": "BUY", "confidence": 1.0, "reason": "Compra forzada manual de prueba"}
    elif forced_action == "Forzar SELL":
        proposal = {"action": "SELL", "confidence": 1.0, "reason": "Venta forzada manual de prueba"}

    approved, risk_note = check_risk_limits(
        proposed_action=proposal["action"],
        cash=available_cash,
        shares_held=held_shares,
        current_price=price,
        daily_pnl=daily_pnl,
    )

    desired_action = proposal["action"] if approved else "HOLD"
    executed_action = "HOLD"
    execution_notes = [risk_note]

    if desired_action == "BUY":
        spend_usd = min(float(order_notional_usd), max(0.0, available_cash))
        if spend_usd < 1.0:
            execution_notes.append("Efectivo insuficiente para compra")
        else:
            if send_to_alpaca and data_source == "Alpaca":
                try:
                    order_res = submit_alpaca_order(
                        symbol=symbol,
                        action="BUY",
                        notional_usd=spend_usd,
                        qty_to_sell=held_shares,
                    )
                    execution_notes.append(f"Alpaca: {order_res['detail']} ({order_res['status']})")
                    if order_res["submitted"]:
                        executed_action = "BUY"
                        if alpaca_snapshot is not None:
                            alpaca_snapshot["cash"] = max(0.0, alpaca_snapshot["cash"] - spend_usd)
                except Exception as exc:
                    err_msg = f"Alpaca rechazó BUY en {symbol}: {exc}"
                    execution_notes.append(err_msg)
                    st.warning(err_msg)
            elif auto_execute_paper:
                executed_action = "BUY"
                execution_notes.append(f"Paper BUY ${spend_usd:.2f}")
            else:
                execution_notes.append("Ejecución desactivada")

    elif desired_action == "SELL":
        if held_shares <= 0:
            execution_notes.append("Sin acciones en posición para vender")
        else:
            if send_to_alpaca and data_source == "Alpaca":
                try:
                    order_res = submit_alpaca_order(
                        symbol=symbol,
                        action="SELL",
                        notional_usd=order_notional_usd,
                        qty_to_sell=held_shares,
                    )
                    execution_notes.append(f"Alpaca: {order_res['detail']} ({order_res['status']})")
                    if order_res["submitted"]:
                        executed_action = "SELL"
                        if alpaca_snapshot is not None:
                            alpaca_snapshot["cash"] += held_shares * price
                except Exception as exc:
                    err_msg = f"Alpaca rechazó SELL en {symbol}: {exc}"
                    execution_notes.append(err_msg)
                    st.warning(err_msg)
            elif auto_execute_paper:
                executed_action = "SELL"
                execution_notes.append(f"Paper SELL {held_shares:.4f} acciones")
            else:
                execution_notes.append("Ejecución desactivada")

    full_risk_note = " | ".join(execution_notes)

    broker_res = broker.step(
        token_id=token_id,
        price=price,
        stat_signal=sig["stat_signal"],
        ai_action=executed_action,
        approved=(executed_action != "HOLD"),
        risk_note=full_risk_note,
    )

    shown_cash = (
        float(alpaca_snapshot["cash"])
        if (data_source == "Alpaca" and alpaca_snapshot is not None)
        else broker_res["cash"]
    )
    shown_shares = held_shares if (data_source == "Alpaca" and alpaca_snapshot is not None) else broker_res["shares"]
    shown_equity = (
        shown_cash + shown_shares * price
        if (data_source == "Alpaca" and alpaca_snapshot is not None)
        else broker_res["equity"]
    )

    decision = {
        "market": market_label,
        "symbol": symbol,
        "price": price,
        "best_bid": book["best_bid"],
        "best_ask": book["best_ask"],
        "spread": book["spread"],
        "stat_signal": sig["stat_signal"],
        "momentum_score": sig["momentum_score"],
        "ai_action": proposal["action"],
        "ai_confidence": proposal["confidence"],
        "ai_reason": proposal["reason"],
        "executed_action": executed_action,
        "risk_note": full_risk_note,
        "equity": shown_equity,
        "cash": shown_cash,
        "shares": shown_shares,
    }
    st.session_state.last_decision = decision
    return decision


def main() -> None:
    init_session_state()
    broker = get_broker()

    st.title("Agente de Trading — Portafolio de 30 Empresas (Modo Paper)")
    st.caption(
        f"Alpaca Paper: `{CONFIG.alpaca_paper}` · "
        f"Universo: `{len(PORTFOLIO_30_STOCKS)}` empresas (incluye NVDA, AAPL, MSFT, AMZN, GOOGL, META, TSLA...)"
    )

    alpaca_snapshot = None
    if CONFIG.alpaca_api_key and CONFIG.alpaca_secret_key:
        try:
            alpaca_snapshot = get_alpaca_account_snapshot()
        except Exception:
            alpaca_snapshot = None

    with st.sidebar:
        st.header("Configuración del ciclo")

        data_source = st.selectbox(
            "Fuente de datos",
            options=["Alpaca", "Datos ficticios", "Polymarket"],
            index=0,
        )

        symbol = CONFIG.alpaca_default_symbol
        selected_market = None

        if data_source in ("Alpaca", "Datos ficticios"):
            symbol = st.selectbox(
                "Empresa del portafolio (30 acciones)",
                options=PORTFOLIO_30_STOCKS,
                index=PORTFOLIO_30_STOCKS.index("NVDA") if "NVDA" in PORTFOLIO_30_STOCKS else 0,
            )
            custom_sym = st.text_input("O escribe otro ticker", value="", max_chars=12).upper().strip()
            if custom_sym:
                symbol = custom_sym
        else:
            try:
                markets = load_markets(limit=10)
            except Exception as exc:
                st.error(f"Error al cargar mercados de Polymarket: {exc}")
                markets = []

            if not markets:
                st.warning("No hay mercados abiertos disponibles.")
                return

            market_labels = [
                f"{m['question'][:65]}..." if len(m["question"]) > 65 else m["question"]
                for m in markets
            ]
            selected_idx = st.selectbox(
                "Mercado activo",
                options=range(len(markets)),
                format_func=lambda idx: market_labels[idx],
            )
            selected_market = markets[selected_idx]

        st.divider()
        st.subheader("Ejecución de operaciones")
        forced_action = st.selectbox(
            "Modo de señal / prueba",
            options=["Auto (señal estadística)", "Forzar BUY", "Forzar SELL"],
            index=0,
        )
        auto_execute_paper = st.toggle(
            "Ejecutar BUY/SELL en Paper local",
            value=True,
        )
        send_to_alpaca = st.toggle(
            "Enviar órdenes a Alpaca Paper",
            value=True,
            help="Usa tu efectivo disponible en Alpaca Paper para ejecutar BUY y vender posiciones en SELL.",
        )
        order_notional_usd = st.number_input(
            "Monto por compra (USD)",
            min_value=10.0,
            max_value=5000.0,
            value=100.0,
            step=25.0,
        )

        st.divider()
        threshold = st.slider(
            "Umbral de señal estadística",
            min_value=0.001,
            max_value=0.100,
            value=float(CONFIG.signal_threshold),
            step=0.001,
            format="%.3f",
        )
        poll_seconds = st.number_input(
            "Intervalo de actualización (seg)",
            min_value=1,
            max_value=300,
            value=2,
            step=1,
        )
        auto_loop = st.toggle("Modo continuo automático", value=False)

        col_btn1, col_btn2 = st.columns(2)
        run_once_clicked = col_btn1.button("Evaluar ahora", type="primary", use_container_width=True)
        if col_btn2.button("Reiniciar prueba", use_container_width=True):
            st.session_state.price_histories = {}
            st.session_state.fake_idx = 0
            st.rerun()

        scan_portfolio_clicked = False
        if data_source in ("Alpaca", "Datos ficticios"):
            scan_portfolio_clicked = st.button(
                "Evaluar / Operar 30 empresas",
                use_container_width=True,
            )

    if scan_portfolio_clicked and data_source in ("Alpaca", "Datos ficticios"):
        rows = []
        with st.spinner("Evaluando las 30 empresas del portafolio..."):
            for ticker in PORTFOLIO_30_STOCKS:
                try:
                    res = run_bot_cycle(
                        broker=broker,
                        data_source=data_source,
                        symbol=ticker,
                        market=None,
                        threshold=threshold,
                        auto_execute_paper=auto_execute_paper,
                        send_to_alpaca=send_to_alpaca,
                        order_notional_usd=float(order_notional_usd),
                        forced_action=forced_action,
                        alpaca_snapshot=alpaca_snapshot,
                    )
                    rows.append({
                        "Ticker": ticker,
                        "Precio": res["price"],
                        "Señal": res["stat_signal"],
                        "Momentum": round(res["momentum_score"], 4),
                        "Acción": res["executed_action"],
                        "Detalle": res["risk_note"],
                    })
                except Exception as exc:
                    rows.append({
                        "Ticker": ticker,
                        "Precio": 0.0,
                        "Señal": "ERR",
                        "Momentum": 0.0,
                        "Acción": "HOLD",
                        "Detalle": str(exc),
                    })
        st.session_state.portfolio_scan_df = pd.DataFrame(rows)

    elif run_once_clicked or auto_loop:
        try:
            run_bot_cycle(
                broker=broker,
                data_source=data_source,
                symbol=symbol,
                market=selected_market,
                threshold=threshold,
                auto_execute_paper=auto_execute_paper,
                send_to_alpaca=send_to_alpaca,
                order_notional_usd=float(order_notional_usd),
                forced_action=forced_action,
                alpaca_snapshot=alpaca_snapshot,
            )
        except Exception as exc:
            st.error(f"Error durante el ciclo: {exc}")

    local_cash, local_shares, local_sod_equity = broker.get_state()
    last = st.session_state.last_decision
    last_price = float(last["price"]) if last else 0.0

    if data_source == "Alpaca" and alpaca_snapshot is not None:
        cash = float(alpaca_snapshot["cash"])
        active_sym = last["symbol"] if last and "symbol" in last else symbol
        shares = float(alpaca_snapshot["positions"].get(active_sym.upper(), {}).get("qty", 0.0))
        equity = float(alpaca_snapshot["equity"])
        daily_pnl = equity - local_sod_equity
    else:
        cash = local_cash
        shares = local_shares
        equity = local_cash + local_shares * last_price
        daily_pnl = equity - local_sod_equity

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Patrimonio Paper (USD)", f"${equity:,.2f}", delta=f"{daily_pnl:+,.2f} hoy")
    m2.metric("Efectivo disponible", f"${cash:,.2f}")
    m3.metric("Acciones en posición", f"{shares:,.4f}")
    m4.metric("Precio actual", f"${last_price:.4f}" if last_price > 0 else "—")

    if not st.session_state.portfolio_scan_df.empty:
        st.subheader("Resultados del portafolio de 30 empresas")
        st.dataframe(st.session_state.portfolio_scan_df, use_container_width=True, hide_index=True)

    st.subheader("Última señal y filtro de riesgo")
    if last:
        c1, c2, c3, c4 = st.columns(4)
        c1.info(f"**Señal estadística:** `{last['stat_signal']}` ({last['momentum_score']:+.4f})")
        c2.info(f"**Propuesta:** `{last['ai_action']}` (conf. {last['ai_confidence']:.2f})")
        c3.success(f"**Acción ejecutada:** `{last['executed_action']}`")
        c4.warning(f"**Riesgo / Ejecución:** {last['risk_note']}")
        st.write(f"**Activo:** `{last['market']}` · **Motivo:** {last['ai_reason']}")
    else:
        st.caption("Presiona **Evaluar ahora**, **Evaluar / Operar 30 empresas** o activa **Modo continuo automático**.")

    st.subheader("Gráfica de velas y evolución del patrimonio")
    logs_df = pd.read_sql_query(
        "SELECT id, timestamp, price, stat_signal, ai_action, executed_action, risk_note, cash_after, shares_after, equity_after "
        "FROM logs ORDER BY id DESC LIMIT 100",
        broker.conn,
    )

    if not logs_df.empty:
        ordered_df = logs_df.sort_values("id").reset_index(drop=True)
        candle_fig = build_candlestick_chart(ordered_df)
        st.plotly_chart(candle_fig, use_container_width=True)

        with st.expander("Ver evolución del patrimonio Paper (USD)"):
            st.line_chart(ordered_df.set_index("id")[["equity_after"]], height=200)

        st.subheader("Resumen actuarial de operaciones")
        act_stats = compute_actuarial_summary(logs_df)

        a1, a2, a3, a4 = st.columns(4)
        a1.metric("Operaciones ejecutadas", act_stats["executed_trades"])
        a2.metric("Win Rate (%)", f"{act_stats['win_rate_pct']:.2f}%")
        a3.metric("Esperanza / ciclo", f"${act_stats['expectancy_usd']:+.2f}")
        a4.metric(
            "Max Drawdown",
            f"-${act_stats['max_drawdown_usd']:,.2f} ({act_stats['max_drawdown_pct']:.2f}%)",
        )

        act_table = pd.DataFrame([
            {"Métrica actuarial": "Ciclos evaluados", "Valor": act_stats["total_cycles"]},
            {"Métrica actuarial": "Operaciones BUY/SELL", "Valor": act_stats["executed_trades"]},
            {"Métrica actuarial": "Tasa de acierto (Win Rate)", "Valor": f"{act_stats['win_rate_pct']:.2f}%"},
            {"Métrica actuarial": "Ganancia media positiva", "Valor": f"${act_stats['avg_gain_usd']:,.2f}"},
            {"Métrica actuarial": "Pérdida media negativa", "Valor": f"${act_stats['avg_loss_usd']:,.2f}"},
            {"Métrica actuarial": "Esperanza matemática", "Valor": f"${act_stats['expectancy_usd']:+,.2f}"},
            {"Métrica actuarial": "Profit Factor", "Valor": act_stats["profit_factor"]},
            {
                "Métrica actuarial": "Máxima caída (Max Drawdown)",
                "Valor": f"-${act_stats['max_drawdown_usd']:,.2f} ({act_stats['max_drawdown_pct']:.2f}%)",
            },
            {"Métrica actuarial": "Volatilidad de retornos", "Valor": act_stats["return_volatility"]},
        ])
        st.dataframe(act_table, use_container_width=True, hide_index=True)

        st.subheader("Historial detallado de registros")
        st.dataframe(logs_df, use_container_width=True, hide_index=True)
    else:
        st.caption("Aún no hay registros en la base de datos Paper.")

    if auto_loop:
        time.sleep(int(poll_seconds))
        st.rerun()


if __name__ == "__main__":
    main()
