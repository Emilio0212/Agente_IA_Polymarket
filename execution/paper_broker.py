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
                CREATE TABLE IF NOT EXISTS positions (
                    token_id TEXT PRIMARY KEY,
                    shares REAL NOT NULL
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
        row = self.conn.execute(
            "SELECT cash, shares, start_of_day_equity FROM portfolio WHERE id = 1"
        ).fetchone()
        if row is None:
            with self.conn:
                self.conn.execute(
                    "INSERT OR REPLACE INTO portfolio (id, cash, shares, start_of_day_equity) VALUES (1, ?, 0.0, ?)",
                    (CONFIG.initial_capital, CONFIG.initial_capital),
                )
            return float(CONFIG.initial_capital), 0.0, float(CONFIG.initial_capital)
        return float(row[0]), float(row[1]), float(row[2])

    def get_position(self, token_id: str) -> float:
        row = self.conn.execute(
            "SELECT shares FROM positions WHERE token_id = ?",
            (token_id,),
        ).fetchone()
        return float(row[0]) if row else 0.0

    def step(
        self,
        token_id: str,
        price: float,
        stat_signal: str,
        ai_action: str,
        approved: bool,
        risk_note: str,
        budget_usd: float | None = None,
    ) -> dict:
        cash, _, sod_equity = self.get_state()
        symbol_shares = self.get_position(token_id)
        executed_action = "HOLD"

        if approved and ai_action == "BUY" and price > 0:
            if budget_usd is not None:
                target_budget = min(cash, max(0.0, float(budget_usd)))
            else:
                equity_now = cash + symbol_shares * price
                target_budget = min(
                    cash,
                    max(0.0, equity_now * max(CONFIG.max_position_pct, 0.40) - symbol_shares * price),
                )

            if target_budget >= 1.0:
                bought_shares = target_budget / price
                cash -= target_budget
                symbol_shares += bought_shares
                executed_action = "BUY"

        elif approved and ai_action == "SELL" and symbol_shares > 0 and price > 0:
            proceeds = symbol_shares * price
            cash += proceeds
            symbol_shares = 0.0
            executed_action = "SELL"

        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO positions (token_id, shares) VALUES (?, ?)",
                (token_id, symbol_shares),
            )
            total_shares_row = self.conn.execute("SELECT COALESCE(SUM(shares), 0.0) FROM positions").fetchone()
            total_shares = float(total_shares_row[0]) if total_shares_row else symbol_shares

            self.conn.execute(
                "UPDATE portfolio SET cash = ?, shares = ? WHERE id = 1",
                (cash, total_shares),
            )
            equity_after = cash + symbol_shares * price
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
                    executed_action, risk_note, cash, symbol_shares, equity_after,
                ),
            )

        return {
            "executed_action": executed_action,
            "cash": round(cash, 2),
            "shares": round(symbol_shares, 4),
            "equity": round(equity_after, 2),
            "daily_pnl": round(equity_after - sod_equity, 2),
        }
