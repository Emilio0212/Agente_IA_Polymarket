import json
import requests
from config.settings import CONFIG

ALLOWED_ACTIONS = {"BUY", "SELL", "HOLD"}


def propose_action_with_local_ai(payload: dict) -> dict:
    """Consulta la IA local y valida estrictamente su propuesta en formato JSON."""
    headers = {"Content-Type": "application/json"}
    if CONFIG.local_ai_api_key:
        headers["Authorization"] = f"Bearer {CONFIG.local_ai_api_key}"

    system_prompt = (
        "Eres un asistente cuantitativo de apoyo para simulación en Polymarket. "
        "Analiza únicamente los datos proporcionados y responde ÚNICAMENTE con un JSON válido "
        "con esta estructura exacta: "
        '{"action": "BUY|SELL|HOLD", "confidence": 0.0, "reason": "explicacion breve"}. '
        "No incluyas markdown ni texto fuera del JSON."
    )

    body = {
        "model": CONFIG.local_ai_model,
        "stream": False,
        "format": "json",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(payload)},
        ],
    }

    try:
        resp = requests.post(
            CONFIG.local_ai_url,
            headers=headers,
            json=body,
            timeout=CONFIG.local_ai_timeout,
        )
        resp.raise_for_status()
        raw = resp.json()

        # Soporta formato Ollama {"message": {"content": "..."}} o gateway directo {"content": "..."}
        content = (
            raw.get("message", {}).get("content")
            or raw.get("content")
            or ""
        )
        parsed = json.loads(content)
        action = str(parsed.get("action", "HOLD")).upper().strip()
        if action not in ALLOWED_ACTIONS:
            return {"action": "HOLD", "confidence": 0.0, "reason": "Acción no permitida por validación"}

        confidence = float(parsed.get("confidence", 0.0))
        reason = str(parsed.get("reason", "Sin justificación"))[:200]
        return {"action": action, "confidence": confidence, "reason": reason}

    except Exception as exc:
        return {
            "action": "HOLD",
            "confidence": 0.0,
            "reason": f"Fallback seguro por error en IA local: {exc}",
        }
