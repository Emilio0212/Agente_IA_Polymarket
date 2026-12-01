# Agente de Trading Cuantitativo — Portafolio de 30 Empresas (Modo Paper)

Aplicación interactiva en **Streamlit** para monitorear precios de mercado, evaluar señales cuantitativas de *momentum*, validar límites de riesgo, ejecutar operaciones de compra (`BUY`) y venta (`SELL`) sobre un portafolio de **30 empresas** (con integración a **Alpaca Paper**, **Datos ficticios** y **Polymarket**) y analizar el rendimiento mediante un **módulo actuarial** y persistencia en **SQLite**.

---

## Características principales

* **Fuentes de datos múltiples:**
  * **Alpaca (`ALPACA_PAPER=true`):** consulta de cotizaciones y ejecución de órdenes en modo simulado (*Paper Trading*).
  * **Datos ficticios:** serie de precios simulada para pruebas rápidas de señales y velas.
  * **Polymarket:** consulta de mercados abiertos y libro de órdenes.
* **Portafolio de 30 empresas:** incluye tickers como `NVDA`, `AAPL`, `MSFT`, `AMZN`, `GOOGL`, `META`, `TSLA`, `AMD`, `AVGO`, `NFLX`, `JPM`, `V`, `MA`, `BAC`, `COST`, `WMT`, `HD`, `PG`, `KO`, `PEP`, `DIS`, `CRM`, `ADBE`, `CSCO`, `INTC`, `QCOM`, `ORCL`, `LLY`, `UNH` y `XOM`, con evaluación individual o en lote.
* **Señales cuantitativas (`signals/time_series.py`):** cálculo de rendimientos simples, *momentum* ponderado, volatilidad y generación de señales `BUY`, `SELL` o `HOLD` según el umbral configurado.
* **Evaluación de Machine Learning (`ml_evaluation.py`):** ensamble probabilístico (`50% / 50%`) entre **Regresión Logística** (`LogisticRegression` con `StandardScaler` ajustado por pliegue) y **Gradient Boosting** (`HistGradientBoostingClassifier`), validado fuera de muestra mediante *walk-forward* con periodo de embargo para evitar fuga de datos, calibración (*Brier Score* y *ROC-AUC*) y comparación frente a líneas base (*Buy & Hold*, cruce *SMA* y aleatorio) descontando **10 bps** de costos por cambio de posición.
* **Control de riesgo (`execution/risk_guard.py`):** validación determinista de efectivo disponible, existencia de posición abierta al vender, exposición máxima y pérdida diaria máxima.
* **Ejecución en Paper local y Alpaca Paper (`execution/paper_broker.py` y `execution/alpaca_trader.py`):** registro de efectivo, posiciones por activo (`positions`) y bitácora (`logs`) en SQLite (`data/bot_state.db`), además de envío de órdenes de mercado a Alpaca Paper y modo de prueba manual (`Auto`, `Forzar BUY`, `Forzar SELL`).
* **Visualización y análisis actuarial (`app.py` y `execution/actuarial.py`):** gráfica de velas japonesas con Plotly (con marcadores de `BUY` y `SELL`), curva de patrimonio, *win rate*, ganancia/pérdida media, esperanza matemática, *profit factor*, *max drawdown* y volatilidad de retornos.

---

## Estructura del proyecto

```text
.
├── .github/
│   └── workflows/
│       └── ci.yml                # Workflow de CI para compilación y verificación en GitHub Actions
├── app.py                        # Interfaz principal en Streamlit, velas, escaneo de 30 empresas y paneles
├── ml_evaluation.py              # Validación walk-forward, modelos ML, calibración y líneas base con costos
├── config/
│   └── settings.py               # Configuración centralizada (CONFIG) y variables de entorno
├── docs/                         # Diagrama de arquitectura, informe de estrategia y evidencias
├── market_data/
│   ├── alpaca_client.py          # Obtención de precios y cotizaciones desde Alpaca
│   ├── gamma_client.py           # Consulta de mercados abiertos en Polymarket
│   └── clob_client.py            # Precios medios y resumen de orderbook en Polymarket
├── signals/
│   └── time_series.py            # Cálculo de retornos, momentum y señales BUY/SELL/HOLD
├── execution/
│   ├── risk_guard.py             # Reglas y límites de riesgo previos a la ejecución
│   ├── paper_broker.py           # Broker simulado local con persistencia en SQLite
│   ├── alpaca_trader.py          # Consulta de cuenta/posiciones y envío de órdenes a Alpaca Paper
│   └── actuarial.py              # Métricas actuariales y de riesgo sobre el historial de operaciones
├── data/
│   └── bot_state.db              # Base de datos SQLite generada en ejecución (excluida de Git)
├── .env                          # Credenciales y parámetros locales (excluido de Git)
└── README.md
```

---

## Instalación y ejecución

1. **Crea y activa tu entorno virtual e instala dependencias:**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

2. **Configura tus variables de entorno en `.env`:**

```env
ALPACA_API_KEY=tu_api_key_paper
ALPACA_SECRET_KEY=tu_secret_key_paper
ALPACA_PAPER=true
ALPACA_DEFAULT_SYMBOL=NVDA
INITIAL_CAPITAL=10000.0
MAX_POSITION_PCT=0.20
MAX_DAILY_LOSS_PCT=0.05
SIGNAL_THRESHOLD=0.001
```

3. **Inicia el panel de control:**

```bash
streamlit run app.py
```

4. **Ejecuta la evaluación de Machine Learning fuera de muestra:**

```bash
python ml_evaluation.py
```

---

## Uso rápido

1. Selecciona la **Fuente de datos** (`Alpaca`, `Datos ficticios` o `Polymarket`) en la barra lateral.
2. Elige una empresa del portafolio de **30 acciones** (por ejemplo `NVDA` o `AAPL`) o presiona **Evaluar / Operar 30 empresas** para escanear el universo completo.
3. Ajusta el **Monto por compra (USD)**, el **Umbral de señal estadística** y el **Intervalo de actualización (seg)**.
4. Activa **Ejecutar BUY/SELL en Paper local** y/o **Enviar órdenes a Alpaca Paper** (`ALPACA_PAPER=true`).
5. Usa **Evaluar ahora** para pruebas puntuales o **Modo continuo automático** para ejecución periódica, y revisa la gráfica de velas, el resumen actuarial y el historial de registros.

---

## Nota sobre simulación y riesgo

Este proyecto está diseñado con fines académicos y de simulación en **modo Paper** (`ALPACA_PAPER=true`). No constituye asesoría financiera ni garantiza resultados en mercados reales.

## Capturas de pantalla del funcionamiento de la aplicación se encuentran en la carpeta evidencias.
