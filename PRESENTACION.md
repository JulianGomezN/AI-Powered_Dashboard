# Presentación — Uso de herramientas de AI

Guion para la presentación al equipo de tech (~5–8 min + demo).

## 1. Problema y datos reales
- Objetivo: dashboard + chatbot sobre disponibilidad de tiendas.
- Hallazgo clave: el enunciado habla de eventos online/offline por tienda, pero los CSV
  entregados son **una serie agregada** (nº de tiendas visibles cada 10s). Lo verifiqué
  explorando los 201 archivos antes de diseñar.
- Decisión: tratar la métrica como serie temporal continua. Documentado en README.
- Mostrar la gráfica de exploración: patrón diario tipo campana, picos 4.5M–6.2M.

## 2. Herramientas de AI usadas
- **Google Gemini `gemini-3.8-flash`** para el chatbot: *function calling* nativo, detrás de
  una interfaz `LLMProvider` para poder cambiarlo. Tras ejecutar las tools, la respuesta se
  formatea de forma determinista para reducir llamadas.
- **Asistente de código** durante el desarrollo (scaffolding, tests, refactors).

## 3. Cómo las usé (lo importante)
- El chatbot usa **tool calling** sobre funciones predefinidas y parametrizadas
  (`get_summary`, `get_drops`), no SQL libre.
- Las tools llaman a la **misma capa de métricas** que el dashboard → una sola fuente de
  cifras. El LLM solo elige tool + parámetros (validados por Pydantic).
- **No se inventan cifras:** todo número viene de las tools. Si no hay datos en el rango,
  el asistente lo dice. Hay un **fallback determinista** si no hay clave de API.

## 4. Decisiones y trade-offs
- DuckDB en memoria (analítica rápida, cero infra).
- Un solo servicio en Railway (FastAPI sirve el build de React).
- Limpieza robusta: dedupe por solapamiento, archivos multi-bloque, TZ Colombia.

## 5. Demo en vivo
- Dashboard: tarjetas, gráfico por hora, filtro de rango, lista de caídas.
- Chatbot: "¿máximo el 2 de febrero?", "¿hubo caídas el 9 de febrero?", una pregunta
  fuera de alcance para mostrar la negativa honesta.

## 6. Con más tiempo
- Más tools (comparación entre días en el chat), streaming de respuestas, caché de
  agregados, tests de frontend, y persistir DuckDB en disco para arranques más rápidos.
