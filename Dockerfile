# Dockerfile en la RAÍZ del repo: el contexto de build es la raíz, así que las
# rutas de COPY (backend/..., frontend/..., csv/...) resuelven correctamente.
# (Antes estaba en backend/ y Railway tomaba backend/ como contexto, por lo que
# no encontraba ni backend/requirements.txt ni csv/.)

# === Etapa 1: build del frontend React ===
FROM node:22-slim AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install
COPY frontend/ ./
RUN npm run build

# === Etapa 2: runtime del backend FastAPI ===
FROM python:3.11-slim AS runtime
WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DATA_DIR=/data/csv

# Dependencias de Python (versiones fijadas).
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Código del backend.
COPY backend/app ./app

# Build estático de React servido por FastAPI.
COPY --from=frontend /frontend/dist ./app/static

# Datos: los CSV se copian a /data/csv (= DATA_DIR) desde el contexto de build.
# Los CSV NO están en git (.gitignore) ni en GitHub (repo público). Por eso el
# despliegue se hace con `railway up` desde la máquina local, cuyo contexto SÍ
# contiene la carpeta csv/. Un build disparado desde GitHub fallaría aquí a
# propósito, porque esos datos no deben vivir en el repositorio público.
COPY csv/ /data/csv/

EXPOSE 8000

# Railway inyecta PORT; por defecto 8000.
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
