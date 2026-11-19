import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from config.settings import CONFIG


class PaperBroker:
    def __init__(self, db_path: str = "data/bot_state.db"):
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self._init_db()

    def _init_db(self) -> None:
        with self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS portfolio (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    cash REAL NOT NULL,
                    shares REAL NOT NULL,
                    start_of_day_equity REAL NOT NULL
                )
            """)
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    token_id TEXT NOT NULL,
                    price REAL NOT NULL,
                    stat_signal TEXT NOT NULL,
                    ai_action TEXT NOT NULL,
                    executed_action TEXT NOT NULL,
                    risk_note TEXT NOT NULL,
                    cash_after REAL NOT NULL,
                    shares_after REAL NOT NULL,
                    equity_after REAL NOT NULL
                )
            """)
            cur = self.conn.execute("SELECT id FROM portfolio WHERE id = 1").fetchone()
            if cur is None:
                self.conn.execute(
                    "INSERT INTO portfolio (id, cash, shares, start_of_day_equity) VALUES (1, ?, 0.0, ?)",
                    (CONFIG.initial_capital, CONFIG.initial_capital),
                )

    def get_state(self) -> tuple[float, float, float]:
        cash, shares, sod_equity = self.conn.execute(
            "SELECT cash, shares, start_of_day_equity FROM portfolio WHERE id = 1"
        ).fetchone()
        return float(cash), float(shares), float(sod_equity)

    def step(
        self,
        token_id: str,
        price: float,
        stat_signal: str,
        ai_action: str,
        approved: bool,
        risk_note: str,
    ) -> dict:
        cash, shares, sod_equity = self.get_state()
        executed_action = "HOLD"

        if approved and ai_action == "BUY":
            equity_now = cash + shares * price
            target_budget = min(cash, max(0.0, equity_now * CONFIG.max_position_pct - shares * price))
            if target_budget > 0:
                bought_shares = target_budget / price
                cash -= target_budget
                shares += bought_shares
                executed_action = "BUY"
        elif approved and ai_action == "SELL" and shares > 0:
            proceeds = shares * price
            cash += proceeds
            shares = 0.0
            executed_action = "SELL"

        equity_after = cash + shares * price
        with self.conn:
            self.conn.execute(
                "UPDATE portfolio SET cash = ?, shares = ? WHERE id = 1",
                (cash, shares),
            )
            ts = datetime.now(timezone.utc).isoformat()
            self.conn.execute(
                """
                INSERT INTO logs (
                    timestamp, token_id, price, stat_signal, ai_action,
                    executed_action, risk_note, cash_after, shares_after, equity_after
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ts, token_id, price, stat_signal, ai_action,
                    executed_action, risk_note, cash, shares, equity_after,
                ),
            )

        return {
            "executed_action": executed_action,
            "cash": round(cash, 2),
            "shares": round(shares, 4),
            "equity": round(equity_after, 2),
            "daily_pnl": round(equity_after - sod_equity, 2),
        }
