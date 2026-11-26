import json
import requests
from config.settings import CONFIG

ALLOWED_ACTIONS = {"BUY", "SELL", "HOLD"}


def propose_action_with_local_ai(payload: dict) -> dict:
    # 1. ENCABEZADOS Y AUTENTICACIÓN HACIA EL CONECTOR LOCAL (127.0.0.1:18444)
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if CONFIG.local_ai_api_key:
        headers["Authorization"] = f"Bearer {CONFIG.local_ai_api_key}"

    # 2. INSTRUCCIONES Y DATOS DEL MERCADO QUE SE MANDAN AL LLM LOCAL
    system_prompt = (
        "Eres un asistente cuantitativo para simulacion en Polymarket. "
        "Analiza unicamente los datos recibidos y responde SOLO con un JSON valido: "
        '{"action": "BUY|SELL|HOLD", "confidence": 0.0, "reason": "explicacion breve"}. '
        "Sin markdown ni texto adicional."
    )

    body = {
        "model": CONFIG.local_ai_model,       # <-- AQUÍ VA EL NOMBRE DEL MODELO (ej. qwen2.5-coder:14b)
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(payload)},
        ],
    }

    try:
        # 3. LLAMADA POST A LA URL DEL CONECTOR LOCAL
        resp = requests.post(
            CONFIG.local_ai_url,              # <-- AQUÍ VA http://127.0.0.1:18444/v1/chat/completions
            headers=headers,
            json=body,
            timeout=CONFIG.local_ai_timeout,
        )
        resp.raise_for_status()
        data = resp.json()

        # 4. EXTRACCIÓN Y VALIDACIÓN DEL JSON QUE REGRESA EL LLM
        content = data["choices"][0]["message"]["content"]
        parsed = json.loads(content)

        action = str(parsed.get("action", "HOLD")).upper().strip()
        if action not in ALLOWED_ACTIONS:
            return {"action": "HOLD", "confidence": 0.0, "reason": "Accion fuera de BUY/SELL/HOLD"}

        confidence = max(0.0, min(1.0, float(parsed.get("confidence", 0.0))))
        reason = str(parsed.get("reason", "Sin justificacion"))[:200]
        return {"action": action, "confidence": confidence, "reason": reason}

    except Exception as exc:
        return {
            "action": "HOLD",
            "confidence": 0.0,
            "reason": f"Fallback seguro por error en LocalIA: {exc}",
        }
