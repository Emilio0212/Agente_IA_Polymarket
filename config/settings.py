import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class BotConfig:
    gamma_api_url: str = os.getenv("GAMMA_API_URL", "https://gamma-api.polymarket.com")
    clob_api_url: str = os.getenv("CLOB_API_URL", "https://clob.polymarket.com")

    local_ai_url: str = os.getenv("LOCAL_AI_URL", "http://localhost:11434/api/chat")
    local_ai_model: str = os.getenv("LOCAL_AI_MODEL", "llama3.1")
    local_ai_api_key: str = os.getenv("LOCAL_AI_API_KEY", "")
    local_ai_timeout: int = 20

    # Simulación Paper y controles deterministas
    paper_mode: bool = os.getenv("PAPER_MODE", "true").lower() == "true"
    initial_capital: float = 10_000.0
    max_position_pct: float = 0.20      # Máximo 20% del patrimonio en una sola posición
    max_daily_loss_pct: float = 0.05    # Pausa si la caída diaria supera el 5%
    signal_threshold: float = 0.015     # Filtro de convicción mínima (inspirado en umbral de pronóstico)
    poll_seconds: int = 30


CONFIG = BotConfig()
