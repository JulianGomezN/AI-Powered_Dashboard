# Rappi · Dashboard de Disponibilidad de Tiendas + Chatbot

Aplicación web que (1) visualiza datos históricos de disponibilidad de tiendas en un
dashboard y (2) incluye un chatbot semántico que responde preguntas sobre esos mismos
datos usando *tool calling* sobre funciones de consulta predefinidas.

Un solo servicio: **FastAPI** sirve la API y el build estático de **React**.

---

## Interpretación de los datos (importante)

El enunciado describe "cambios de estado online/offline" de tiendas. Los CSV entregados,
sin embargo, contienen **una única métrica agregada**: `synthetic_monitoring_visible_stores`
= número de tiendas visibles (online) **muestreado cada 10 segundos**. No hay identificador
de tienda ni eventos de transición por tienda.

Decisión de diseño (acordada): se trata la métrica como una **serie temporal agregada y
continua** de "tiendas visibles en el tiempo", y todo el dashboard y el chatbot se construyen
sobre eso. Los valores grandes (millones) son parte legítima de la curva, no errores.

Lo que muestran los datos (ver `backend/exploration_output/`):

- **Rango:** 2026-02-01 06:11 → 2026-02-11 15:00, zona horaria de Colombia (GMT-5).
- **Patrón diario tipo campana:** cada día sube desde ~0 de madrugada, alcanza un pico de
  4.5M–6.2M a media tarde (14–17h) y baja a ~0 de noche.
- **67.141 puntos** tras limpieza (69.128 crudos; se eliminan ~1.987 duplicados porque las
  ventanas de tiempo de archivos consecutivos se solapan).
- Caídas bruscas puntuales = posibles incidentes de disponibilidad (los resalta el dashboard).

### Formato de los CSV

Matriz ancha. Cada bloque:

```
Plot name,metric (sf_metric),Value Prefix,Value Suffix,<ts_1>,<ts_2>,...
NOW,synthetic_monitoring_visible_stores,,,<v_1>,<v_2>,...
```

Los timestamps vienen como `Sun Feb 01 2026 06:11:20 GMT-0500 (hora estándar de Colombia)`.
Algunos archivos contienen **varios bloques** (varios pares header/datos); el parser los
recorre por bloques.

> Los CSV son potencialmente confidenciales: **no** se versionan (`/csv` está en `.gitignore`)
> ni se incluyen en la imagen Docker. Se montan/copian en el entorno de ejecución.

---

## Arquitectura

```
Frontend (React + TS + Vite + Tailwind + Recharts)
  └─ cliente API tipado → 
Backend (FastAPI)
  ├─ rutas (Pydantic in/out, errores consistentes)
  ├─ servicios
  │   ├─ data_loader  → parseo CSV + dedupe → DuckDB
  │   ├─ metrics      → ÚNICO lugar de cálculo (dashboard y chatbot lo comparten)
  │   ├─ tools        → funciones de consulta parametrizadas del chatbot
  │   └─ chat_service → orquesta tool calling + fallback determinista
  └─ llm
      ├─ provider (interfaz LLMProvider intercambiable)
      └─ gemini   (implementación Google Gemini)
```

- **Las métricas se calculan en un solo módulo** (`services/metrics.py`). El chatbot no
  reimplementa cálculos: sus tools llaman a la misma capa.
- **El chatbot no ejecuta SQL libre ni inventa cifras.** El LLM solo elige una tool
  predefinida y sus parámetros (validados). Si no hay datos para responder, lo dice.
- **El proveedor LLM está detrás de una interfaz** (`LLMProvider`), para cambiar Gemini por
  otro sin tocar la lógica del chat. Si no hay `GEMINI_API_KEY`, un **fallback determinista**
  responde igualmente con cifras reales de las tools (útil para la demo sin clave).

### Modelo de datos (DuckDB, en memoria)

`availability(ts TIMESTAMPTZ, visible_stores BIGINT)` — poblada al arranque, deduplicada
(última lectura gana por timestamp) y ordenada ascendente.

### Endpoints

| Método | Ruta | Descripción |
|-------|------|-------------|
| GET | `/health` | Estado + nº de puntos y rango de fechas |
| GET | `/api/metrics/summary?from&to` | Actual, máx, mín, promedio, conteo |
| GET | `/api/metrics/timeseries?from&to&granularity=raw\|hour\|day` | Serie para el gráfico |
| GET | `/api/metrics/drops?from&to&threshold` | Caídas (descensos bruscos) |
| GET | `/api/metrics/compare-days?days=YYYY-MM-DD,...` | Comparación por hora entre días |
| POST | `/api/chat` | `{message}` → `{answer, tool_calls_usados, llm_used}` |

### Definición de métricas

- **Actual:** última lectura en el rango.
- **Máx / Mín / Promedio:** agregados sobre `visible_stores` en el rango.
- **Caída (drop):** par consecutivo donde `(prev − curr) / prev ≥ threshold` (default 5%).
- **Agregación hora/día:** promedio por bucket.
- **Comparación entre días:** promedio por hora-del-día alineado por fecha.

---

## Cómo correr en local

Requisitos: Python 3.11+ y Node 18+.

### Backend

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate        # Windows; en Linux/Mac: source .venv/bin/activate
pip install -e ".[dev]"

# Copia el ejemplo de entorno y ajústalo
cp ../.env.example ../.env     # DATA_DIR debe apuntar a la carpeta con los CSV

# Exploración de datos (genera gráficas de validación)
python scripts/explore_data.py ../csv

# Tests y lint
pytest -q
ruff check .

# Servidor (sirve también el frontend si existe app/static)
uvicorn app.main:app --reload
```

### Frontend

```bash
cd frontend
npm install
npm run dev        # dev server con proxy a http://localhost:8000
npm run build      # genera dist/ (copiar a backend/app/static para el build único)
npm run lint
```

En desarrollo, Vite proxya `/api` y `/health` al backend en el puerto 8000.
En producción, el backend sirve `backend/app/static` (el build de React).

---

## Variables de entorno

Ver `.env.example`. Resumen:

| Variable | Default | Descripción |
|---------|---------|-------------|
| `DATA_DIR` | `./csv` | Carpeta con los CSV |
| `LLM_PROVIDER` | `gemini` | Proveedor de LLM |
| `GEMINI_API_KEY` | *(vacío)* | Clave de Gemini. Vacío → fallback determinista |
| `GEMINI_MODEL` | `gemini-3.8-flash` | Modelo |
| `CHAT_MAX_MESSAGE_CHARS` | `500` | Límite de longitud del mensaje de chat |
| `CHAT_RATE_LIMIT_PER_MINUTE` | `20` | Rate limit por IP |
| `DROP_THRESHOLD_DEFAULT` | `0.05` | Umbral de caída por defecto |
| `PORT` | `8000` | Puerto (Railway lo inyecta) |

> Los secretos van **solo** en variables de entorno del backend, nunca en el código.

---

## Despliegue (Railway, un solo servicio)

El `Dockerfile` (en la raíz) es multietapa: compila el frontend (Node) y lo copia al runtime
de FastAPI (Python), que lo sirve junto a la API. `railway.json` / `railway.toml` definen el build por
Dockerfile y el healthcheck en `/health`.

Como el repositorio es **público**, los CSV no se versionan ni se incluyen en la imagen
(datos potencialmente confidenciales). En su lugar, al arrancar la app los **descarga desde
una URL** (`DATA_URL`) hacia `DATA_DIR` si la carpeta está vacía. La descarga es idempotente
(si ya hay CSV, no vuelve a bajarlos) y acepta un `.zip` con los CSV o un único `.csv`,
incluido un enlace de Google Drive.

Pasos:

1. **Subir los datos** a un enlace accesible: comprime la carpeta `csv/` en un `.zip` y
   súbelo a Google Drive / un release de GitHub / S3, obteniendo una URL de descarga.
2. **Crear el servicio** en Railway desde el repo de GitHub (build por Dockerfile; lo
   definen `railway.json` / `railway.toml`).
3. **Variables de entorno** (Settings → Variables):
   - `GEMINI_API_KEY=<tu clave>`
   - `GEMINI_MODEL=gemini-3.8-flash`
   - `DATA_DIR=/data/csv`
   - `DATA_URL=<url del zip/csv>`
4. **Deploy**. En el primer arranque la app descarga y descomprime los CSV en `DATA_DIR`.
5. **Verificar**: `GET /health` debe devolver `data_points` > 0 (p. ej. 67141).

El healthcheck espera 200 en `/health`. Sin `DATA_URL` (y sin datos locales) la app arranca
igual, pero con el dashboard vacío (`data_points: 0`).

---

## Pruebas

Enfocadas en lo crítico (`backend/tests/`):

- **Limpieza de datos:** parseo de timestamps con TZ, archivos multi-bloque, dedupe por
  solapamiento (última lectura gana), orden ascendente.
- **Cálculo de métricas:** summary, timeseries (raw/hora), detección de caídas con umbral.
- **Tools del chatbot y fallback:** las tools devuelven cifras reales; el fallback elige la
  tool por palabras clave y responde "no hay datos" cuando corresponde.

```bash
cd backend && pytest -q
```

---

## Decisiones y trade-offs

- **DuckDB en memoria:** rápido para agregaciones analíticas sobre ~67k puntos, cero
  infraestructura, SQL expresivo. Se repuebla al arranque.
- **Un solo servicio:** FastAPI sirve el build de React → despliegue y CORS simples.
- **Gemini `gemini-3.8-flash`:** *function calling* nativo; modelo configurable con
  `GEMINI_MODEL`. Tras ejecutar las tools, el backend responde con el formateo determinista
  para reducir llamadas.
- **Fallback sin LLM:** la demo funciona aunque no haya clave, y nunca se inventan cifras.
- **Cuota de Gemini:** un 429 de cuota se comunica explícitamente, con `Retry-After` si
  Google proporciona una espera. Los límites de uso dependen de la cuota y facturación del
  proyecto en Google; la aplicación no puede aumentarlos.
- **Timestamps como texto → cast en SQL:** evita marshalling lento de datetimes tz-aware al
  cargar, manteniendo arranque rápido (importa para el healthcheck de Railway).
