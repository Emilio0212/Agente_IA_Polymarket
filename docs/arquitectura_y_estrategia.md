+-------------------------------------------------------------------+
|                     INTERFAZ (Streamlit - app.py)                 |
|  - Selección de fuente (Alpaca Paper / Datos ficticios / Polymarket)|
|  - Universo de 30 acciones / Modo de señal (Auto / Forzar BUY/SELL)|
|  - Gráfica de velas (Plotly), métricas actuariales e historial    |
+---------------------------------+---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|               CAPA DE DATOS DE MERCADO (market_data/)             |
|  - alpaca_client.py (precios/cotizaciones en modo paper)          |
|  - gamma_client.py y clob_client.py (mercados y orderbook)        |
+---------------------------------+---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|             SEÑALES Y MODELO ML (signals/ & ml_evaluation.py)     |
|  - Retornos simples, momentum ponderado y volatilidad histórica     |
|  - Evaluación walk-forward sin fuga de datos + calibración/líneas  |
|    base con costos                                                |
+---------------------------------+---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|        FILTRO DETERMINISTA DE RIESGO (execution/risk_guard.py)    |
|  - Verifica simulación activa (paper=True)                        |
|  - Valida efectivo disponible, posición abierta para SELL,         |
|    exposición máxima por activo y límite de pérdida diaria        |
|  - Tiene autoridad de veto vinculante sobre cualquier propuesta     |
+---------------------------------+---------------------------------+
                                  |
                 +----------------+----------------+
                 |                                 |
                 v                                 v
+---------------------------------+ +-------------------------------+
| BROKER PAPER LOCAL (SQLite)     | | ALPACA PAPER TRADER           |
| - paper_broker.py               | | - alpaca_trader.py            |
| - Tablas: portfolio, positions, | | - Envío de órdenes de prueba  |
|   logs (data/bot_state.db)      | |   en cuenta Paper             |
+----------------+----------------+ +---------------+---------------+
                 |                                 |
                 +----------------+----------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|               MÓDULO ACTUARIAL (execution/actuarial.py)           |
|  - Win Rate, ganancia/pérdida media, esperanza matemática,        |
|    Profit Factor, Max Drawdown y volatilidad de retornos          |
+-------------------------------------------------------------------+
