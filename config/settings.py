import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class BotConfig:
    gamma_api_url: str = os.getenv("GAMMA_API_URL", "https://gamma-api.polymarket.com")
    clob_api_url: str = os.getenv("CLOB_API_URL", "https://clob.polymarket.com")

    alpaca_api_key: str = os.getenv("ALPACA_API_KEY", "")
    alpaca_secret_key: str = os.getenv("ALPACA_SECRET_KEY", "")
    alpaca_paper: bool = os.getenv("ALPACA_PAPER", "true").lower() == "true"
    alpaca_default_symbol: str = os.getenv("ALPACA_DEFAULT_SYMBOL", "AAPL").upper().strip()

    local_ai_url: str = os.getenv("LOCAL_AI_URL", "http://127.0.0.1:18444/v1/chat/completions")
    local_ai_model: str = os.getenv("LOCAL_AI_MODEL", "qwen2.5-coder:14b")
    local_ai_api_key: str = os.getenv("LOCAL_AI_API_KEY", "")
    local_ai_timeout: int = 20

    paper_mode: bool = os.getenv("PAPER_MODE", "true").lower() == "true"
    initial_capital: float = 10_000.0
    max_position_pct: float = 0.20
    max_daily_loss_pct: float = 0.05
    signal_threshold: float = 0.015
    poll_seconds: int = 30


CONFIG = BotConfig()
