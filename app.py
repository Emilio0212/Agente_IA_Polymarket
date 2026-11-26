import time
import pandas as pd
import streamlit as st

from config.settings import CONFIG
from market_data.gamma_client import get_top_open_markets
from market_data.clob_client import get_midpoint, get_orderbook_summary
from signals.time_series import evaluate_signal
from local_ai.client import propose_action_with_local_ai
from execution.risk_guard import check_risk_limits
from execution.paper_broker import PaperBroker


st.set_page_config(
    page_title="Agente IA Polymarket",
    page_icon="📈",
    layout="wide",
)


@st.cache_resource
def get_broker() -> PaperBroker:
    return PaperBroker()


@st.cache_data(ttl=60)
def load_markets(limit: int = 10) -> list[dict]:
    return get_top_open_markets(limit=limit)


def init_session_state() -> None:
    if "price_history" not in st.session_state:
        st.session_state.price_history = []
    if "selected_token_id" not in st.session_state:
        st.session_state.selected_token_id = None
    if "last_decision" not in st.session_state:
        st.session_state.last_decision = None


def run_bot_cycle(
    broker: PaperBroker,
    market: dict,
    threshold: float,
    auto_execute_paper: bool,
) -> dict:
    token_id = market["primary_token_id"]
    if st.session_state.selected_token_id != token_id:
        st.session_state.selected_token_id = token_id
        st.session_state.price_history = []

    price = get_midpoint(token_id)
    book = get_orderbook_summary(token_id)
    st.session_state.price_history.append(price)

    sig = evaluate_signal(st.session_state.price_history, threshold=threshold)
    cash, shares, sod_equity = broker.get_state()
    current_equity = cash + shares * price
    daily_pnl = current_equity - sod_equity

    ai_proposal = propose_action_with_local_ai({
        "market_question": market["question"],
        "token_id": token_id,
        "current_price": price,
        "orderbook": book,
        "signal_stats": sig,
        "portfolio": {
            "cash": round(cash, 2),
            "shares": round(shares, 4),
            "equity": round(current_equity, 2),
        },
    })

    approved, risk_note = check_risk_limits(
        proposed_action=ai_proposal["action"],
        cash=cash,
        shares_held=shares,
        current_price=price,
        daily_pnl=daily_pnl,
    )

    if not auto_execute_paper:
        action_to_broker = "HOLD"
        effective_approved = False
        note_to_broker = f"Solo recomendación (auto_execute=OFF) | {risk_note}"
    else:
        action_to_broker = ai_proposal["action"] if approved else "HOLD"
        effective_approved = approved
        note_to_broker = risk_note

    broker_res = broker.step(
        token_id=token_id,
        price=price,
        stat_signal=sig["stat_signal"],
        ai_action=action_to_broker,
        approved=effective_approved,
        risk_note=note_to_broker,
    )

    decision = {
        "market": market["question"],
        "price": price,
        "best_bid": book["best_bid"],
        "best_ask": book["best_ask"],
        "spread": book["spread"],
        "stat_signal": sig["stat_signal"],
        "momentum_score": sig["momentum_score"],
        "ai_action": ai_proposal["action"],
        "ai_confidence": ai_proposal["confidence"],
        "ai_reason": ai_proposal["reason"],
        "executed_action": broker_res["executed_action"],
        "risk_note": note_to_broker,
        "equity": broker_res["equity"],
        "cash": broker_res["cash"],
        "shares": broker_res["shares"],
    }
    st.session_state.last_decision = decision
    return decision


def main() -> None:
    init_session_state()
    broker = get_broker()

    st.title("Agente IA Polymarket — Panel de Control (Modo Paper)")
    st.caption(
        f"Modelo local: `{CONFIG.local_ai_model}` · Endpoint: `{CONFIG.local_ai_url}` · "
        "Simulación sin capital real"
    )

    # --- Barra lateral de configuración ---
    with st.sidebar:
        st.header("Configuración del ciclo")

        try:
            markets = load_markets(limit=10)
        except Exception as exc:
            st.error(f"Error al cargar mercados de Polymarket: {exc}")
            markets = []

        if not markets:
            st.warning("No hay mercados abiertos disponibles.")
            return

        market_labels = [f"{m['question'][:65]}..." if len(m["question"]) > 65 else m["question"] for m in markets]
        selected_idx = st.selectbox(
            "Mercado activo",
            options=range(len(markets)),
            format_func=lambda idx: market_labels[idx],
        )
        selected_market = markets[selected_idx]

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
            min_value=5,
            max_value=300,
            value=int(CONFIG.poll_seconds),
            step=5,
        )
        auto_execute_paper = st.toggle(
            "Ejecutar operaciones en Paper automáticamente",
            value=True,
            help="Si está desactivado, solo registra recomendaciones sin modificar el portafolio simulado.",
        )
        auto_loop = st.toggle("Modo continuo automático", value=False)

        col_btn1, col_btn2 = st.columns(2)
        run_once_clicked = col_btn1.button("Evaluar ahora", type="primary", use_container_width=True)
        if col_btn2.button("Limpiar historial", use_container_width=True):
            st.session_state.price_history = []
            st.rerun()

    # --- Ejecutar un ciclo si se solicitó ---
    if run_once_clicked or auto_loop:
        try:
            run_bot_cycle(
                broker=broker,
                market=selected_market,
                threshold=threshold,
                auto_execute_paper=auto_execute_paper,
            )
        except Exception as exc:
            st.error(f"Error durante el ciclo: {exc}")

    # --- Métricas superiores ---
    cash, shares, sod_equity = broker.get_state()
    last_price = (
        st.session_state.price_history[-1]
        if st.session_state.price_history
        else (st.session_state.last_decision["price"] if st.session_state.last_decision else 0.0)
    )
    equity = cash + shares * last_price
    daily_pnl = equity - sod_equity

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Patrimonio Paper (USD)", f"${equity:,.2f}", delta=f"{daily_pnl:+,.2f} hoy")
    m2.metric("Efectivo disponible", f"${cash:,.2f}")
    m3.metric("Acciones (shares)", f"{shares:,.4f}")
    m4.metric("Precio medio actual", f"{last_price:.4f}" if last_price > 0 else "—")

    # --- Última recomendación y diagnóstico ---
    st.subheader("Última recomendación y filtro de riesgo")
    last = st.session_state.last_decision
    if last:
        c1, c2, c3, c4 = st.columns(4)
        c1.info(f"**Señal estadística:** `{last['stat_signal']}` ({last['momentum_score']:+.4f})")
        c2.info(f"**IA Local propone:** `{last['ai_action']}` (conf. {last['ai_confidence']:.2f})")
        c3.success(f"**Acción Paper:** `{last['executed_action']}`")
        c4.warning(f"**Riesgo:** {last['risk_note']}")
        st.write(f"**Justificación de la IA local:** {last['ai_reason']}")
    else:
        st.caption("Presiona **Evaluar ahora** o activa **Modo continuo automático** para obtener la primera recomendación.")

    # --- Gráfica de evolución de patrimonio en SQLite ---
    st.subheader("Historial de operaciones y patrimonio")
    logs_df = pd.read_sql_query(
        "SELECT id, timestamp, price, stat_signal, ai_action, executed_action, risk_note, cash_after, shares_after, equity_after "
        "FROM logs ORDER BY id DESC LIMIT 100",
        broker.conn,
    )

    if not logs_df.empty:
        chart_df = logs_df.sort_values("id").set_index("timestamp")[["equity_after"]]
        st.line_chart(chart_df, height=240)
        st.dataframe(logs_df, use_container_width=True, hide_index=True)
    else:
        st.caption("Aún no hay registros en `data/bot_state.db`.")

    # --- Bucle automático controlado ---
    if auto_loop:
        time.sleep(int(poll_seconds))
        st.rerun()


if __name__ == "__main__":
    main()
