# generikDBHistogramData

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)

> **English summary.** A backtesting toolkit for crypto spot strategies. It has a dual engine
> (a pure-Python reference engine and an optional Rust core exposed through `pyo3`/`maturin`,
> with automatic fallback to Python), a Parquet-first data lake with SQLite or PostgreSQL
> metadata, a parallel orchestrator with per-job process isolation and a CPU/RAM `ResourceGuard`,
> Optuna optimization, walk-forward and multi-symbol evaluation, resumable runs through
> checkpoints, reproducible dataset artifacts (gap diagnostics + git snapshot), DuckDB-based
> reports, and a plug-in library of bots with manifests and presets. It is a research tool:
> it does not need exchange credentials to backtest.

Toolkit de backtesting para estrategias de trading spot que prioriza **reproducibilidad,
datos íntegros y uso racional de recursos**: permite correr millones de velas en una máquina
personal sin que un solo proceso se coma la RAM, y poder retomar o auditar cualquier corrida.

## Qué problema resuelve

Probar estrategias sobre datos de alta frecuencia (hasta velas de 1 s por año) en una laptop
suele fallar por cuatro razones. Este proyecto ataca cada una:

| Problema | Respuesta en el código |
| --- | --- |
| Corridas largas que se pierden al fallar | Checkpoints JSON atómicos y `--resume` (`backtest/checkpoint.py`) |
| Datos con huecos que falsean resultados | Diagnóstico de gaps y artefactos de dataset verificables (`backtest/data_integrity.py`, `dataset_artifact.py`) |
| Optimizaciones en paralelo que saturan CPU/RAM | Orquestador con procesos aislados y `ResourceGuard` que reduce o sube workers (`backtest/orchestrator.py`, `guards.py`) |
| Resultados que no se pueden reproducir ni auditar | Snapshot de git en cada artefacto de dataset y walk-forward para detectar sobreajuste |

## Funcionalidades (verificadas en el código)

- **Motor dual**: motor de referencia en Python (`backtest/engine.py`) y núcleo opcional en Rust
  (`crates/genericbt-core`, `pyo3` + `maturin`). Si la wheel no está instalada, el shim
  `genericbt_core` cae al motor Python automáticamente; hay pruebas de paridad entre ambos.
- **Broker spot simulado** con comisión (0.1 % por defecto) y deslizamiento en puntos base
  (2 bps por defecto), indicadores (SMA, EMA, RSI, ATR) y transformación Heikin‑Ashi.
- **Métricas**: retorno, drawdown, Sharpe, Sortino, Calmar, Ulcer Index, win rate, profit factor
  y número de trades.
- **Data lake Parquet‑first** por símbolo/intervalo/año/mes, con metadatos en SQLite o
  PostgreSQL y reportes con DuckDB sobre Parquet (con respaldo en SQLite).
- **Descarga de klines de Binance** por API REST o por archivos mensuales de
  data.binance.vision, hacia SQLite (`cli.py`, `binance_hist_downloader.py`).
- **Subcomandos de `backtest_cli.py`**: `run`, `optimize`, `show`, `plot`, `sweet-spot`
  (búsqueda en dos fases: amplia y luego enfocada sobre la ventana completa), `cleanup`, `cache`,
  `dataset`, `walk-forward`, `multi-symbol`, `library`, `pg-init`, `migrate` y `menu`.
- **Optimización con Optuna** y ejecución con `ray`, `joblib` o `serial`.
- **Walk‑forward** con folds rodantes (ventanas semiabiertas: train y test se tocan pero no se
  solapan) y evaluación **multi‑símbolo**.
- **Biblioteca de bots** (`library/`): cada bot es una carpeta con `manifest.yaml` (parámetros,
  espacio de búsqueda, requisitos de datos), notas y presets; se registran en el CLI sin tocar
  el motor.
- **Servicio local de datos** con FastAPI (`service.py`) para consultar los klines almacenados.
- **Módulo de clúster** (`backtest/agartha_cluster/`): servicio que supervisa varias instancias de
  bots con máquina de estados, presupuesto de llamadas a la API, reconciliación y esquema SQL
  versionado. No se documenta aquí a nivel de estrategia.

## Arquitectura

```mermaid
flowchart TB
    subgraph Datos
        DL["cli.py · binance_hist_downloader.py<br/>klines API / ZIP mensual"] --> SQ[("klines.db<br/>SQLite")]
        SQ --> PQ[("Data lake Parquet<br/>data_cache.py")]
        DS["dataset prepare / verify<br/>data_integrity + repro"] --- PQ
    end
    subgraph Orquestacion["Orquestación (backtest_cli.py)"]
        CLI["Subcomandos: run · optimize · sweet-spot<br/>walk-forward · multi-symbol · library"] --> ORC["Orchestrator<br/>ray | joblib | serial"]
        ORC --> WI["worker_isolation<br/>subproceso por job + límites"]
        GU["ResourceGuard<br/>tope CPU/RAM"] -. "ajusta workers" .-> ORC
        LIB["library/ + registry<br/>manifest · presets · estrategias"] --> CLI
    end
    subgraph Simulacion
        SH["genericbt_core (shim)"] --> RS["Núcleo Rust (opcional)<br/>pyo3 / maturin"]
        SH --> PY["backtest.engine<br/>referencia y fallback"]
        PY --> BR["SpotBroker<br/>comisión + deslizamiento"]
    end
    subgraph Persistencia
        SF["storage_facade"] --> SL[("SQLite")]
        SF --> PG[("PostgreSQL")]
        EV[("Parquet: eventos · equity · checkpoints")]
    end
    subgraph Reportes
        RP["plots + duckdb_reads"]
    end
    WI --> SH
    PQ --> SH
    PY --> SF
    PY --> EV
    SF --> RP
    EV --> RP
```

## Stack

Python 3.11+ · Rust (`pyo3`, `maturin`) · SQLite · PostgreSQL (`psycopg`, `sqlalchemy`) ·
Parquet (`pyarrow`) · DuckDB · Optuna · Ray (opcional) / joblib · FastAPI · matplotlib · pytest · ruff · mypy ·
GitHub Actions.

## Instalación y uso rápido

```bash
python -m venv .venv
source .venv/bin/activate         # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -r requirements-dev.txt   # opcional: ruff, mypy, pre-commit, maturin

# Datos sintéticos para probar sin descargar nada (1000 velas BTCUSDT 1h)
python scripts/ci/build_synthetic_klines_db.py --db demo.db

# Backtest con la estrategia baseline sma_cross
python backtest_cli.py --db demo.db run --strategy sma_cross --symbol BTCUSDT --interval 1h

# Optimización (Optuna), sin paralelismo
python backtest_cli.py --db demo.db optimize --strategy sma_cross --symbol BTCUSDT \
  --interval 1h --study demo --trials 30 --executor serial
```

Para datos reales usa `python cli.py --symbol BTCUSDT --interval 1h --mode zip --year 2024 --month 1`
y revisa `python backtest_cli.py --help`. El paso a paso completo está en
[`USER_MANUAL.md`](USER_MANUAL.md) y las directivas operativas en
[`docs/OPERATIVA.md`](docs/OPERATIVA.md).

> Las salidas de los comandos de arriba sobre los datos sintéticos solo sirven para comprobar
> que el flujo corre; no son resultados de mercado.

### Núcleo Rust (opcional)

```bash
maturin develop --manifest-path crates/genericbt-core/Cargo.toml --release
python backtest_cli.py --db demo.db run --engine rust --strategy sma_cross --symbol BTCUSDT --interval 1h
```

Sin la wheel de Rust, `--engine rust` cae al motor Python con una advertencia y las pruebas de
paridad se omiten solas. (El build de Rust no se reejecutó al preparar esta documentación.)

## Pruebas y CI

```bash
PYTHONPATH=. pytest tests/ -q
ruff check . && ruff format --check .
mypy --ignore-missing-imports backtest db.py cli.py backtest_cli.py
```

La suite tiene 36 archivos de prueba con 259 pruebas recolectadas. Revisión puntual al preparar
esta documentación (Linux, Python 3.13, sin Rust ni servidor PostgreSQL): 246 pasaron y 8 se
omitieron, excluyendo `tests/test_optuna_pg.py`, que necesita PostgreSQL.

Workflows de GitHub Actions (`.github/workflows/`): `ci.yml` (ruff, pre-commit, mypy en modo
informativo, pruebas en Ubuntu y Windows con Python 3.11 y 3.13, smoke de scripts),
`pg-integration.yml` (contra `postgres:16-alpine`), `wheels.yml` (wheels del núcleo Rust para
Linux, Windows y macOS) y `nightly-integrity.yml` (validación periódica del lake Parquet).

## Decisiones de diseño y trade-offs

- **Python de referencia + Rust opcional, con el mismo contrato.** El motor Python es la fuente
  de verdad y el fallback; Rust acelera el bucle por barra. A cambio hay que mantener dos
  implementaciones en paridad (broker, indicadores y transformaciones tienen equivalente 1:1) y
  el callback `on_bar` de la estrategia sigue corriendo en Python, lo que limita la ganancia.
- **Parquet primero, SQL para metadatos.** Parquet da lecturas columnares rápidas con DuckDB y
  streaming de datos grandes; SQLite basta para un usuario, pero no soporta bien varias
  optimizaciones concurrentes, por eso PostgreSQL es una opción para el trabajo paralelo.
- **Un subproceso aislado por job** con límites de memoria (rlimits en POSIX, vigilante con
  `psutil` en Windows). Un trial que revienta no tumba al orquestador, que devuelve un
  `FailureResult`; el costo es el arranque de proceso y la serialización de cada job.
- **`ResourceGuard` con histéresis** (varias ventanas altas para bajar workers y varias de
  recuperación para subirlos, tope por defecto del 80 % de CPU y RAM) en vez de fijar
  `n_jobs = cpu_count()`.
- **Checkpoints pequeños y atómicos** (escritura a temporal y renombrado, con versión del motor
  dentro del archivo) para poder reanudar sin corromper una corrida.
- **Modos de eventos `full`, `lite` y `minimal`** para decidir cuánto persistir: la
  optimización amplia usa menos detalle y solo los mejores candidatos se repiten con detalle
  completo (`sweet-spot`).
- **Walk‑forward con ventanas que no se solapan**, para que el tramo de prueba nunca contenga
  datos del entrenamiento.
- **Artefactos de dataset con diagnóstico de gaps y snapshot de git**: se puede repetir una
  corrida sobre exactamente la misma ventana de datos y saber con qué versión del código se
  preparó.
- **API de estrategias mínima** (`on_start`, `on_bar`, `on_fill`, `on_finish`, más
  `export_state`/`import_state` para reanudar) que permite añadir bots sin tocar el motor.

## Roadmap

- [ ] Mover a Rust el pre‑pase de velas y la persistencia Parquet.
- [ ] Implementar `share_cash_pool=True` en `multi-symbol` (bolsa de efectivo compartida).
- [ ] Mini‑DSL de estrategias que evite el callback de Python por barra.
- [ ] Activar la publicación de wheels a PyPI con *trusted publishing* (OIDC), hoy comentada en
  `wheels.yml`.
- [ ] Dejar el CI en verde de forma estable y añadir su insignia a este README.

## Qué aprendí

- A diseñar un motor con una frontera Python/Rust clara y probarlo con pruebas de paridad, en
  vez de reescribir todo de una vez.
- Que la fiabilidad de un backtest depende tanto de los datos (huecos, ventanas, trazabilidad)
  como de la estrategia.
- A construir un orquestador que se autolimita: medir CPU/RAM, aislar procesos y degradar con
  gracia en lugar de caer.
- A mantener la documentación como parte del producto: manuales, runbooks y documentos por
  subsistema (`docs/`).

## Documentación

| Documento | Foco |
| --- | --- |
| [`USER_MANUAL.md`](USER_MANUAL.md) | Manual del operador: subcomandos, flags, recetas |
| [`docs/OPERATIVA.md`](docs/OPERATIVA.md) | Directivas operativas, variables de entorno y flujo de desarrollo |
| [`docs/RUST_CORE.md`](docs/RUST_CORE.md) | Núcleo Rust: build, frontera Python/Rust, paridad |
| [`docs/CHECKPOINTING.md`](docs/CHECKPOINTING.md) | Checkpoints y reanudación |
| [`docs/WALKFORWARD.md`](docs/WALKFORWARD.md) | Evaluación walk‑forward |
| [`docs/MULTI_SYMBOL.md`](docs/MULTI_SYMBOL.md) | Evaluación multi‑símbolo |
| [`docs/POSTGRES.md`](docs/POSTGRES.md) | PostgreSQL, migraciones y Optuna en PG |
| [`docs/REPORTS.md`](docs/REPORTS.md) | Reportes con DuckDB sobre Parquet |
| [`docs/LIBRARY.md`](docs/LIBRARY.md) | Biblioteca de bots, indicadores y herramientas |
| [`docs/TESTER_CAPABILITIES.md`](docs/TESTER_CAPABILITIES.md) | Referencia técnica de QA y auditoría |

## Autor

Juan Cuevaz — Mos Ex Machina.

## Licencia

Apache-2.0 — ver [LICENSE](LICENSE).
