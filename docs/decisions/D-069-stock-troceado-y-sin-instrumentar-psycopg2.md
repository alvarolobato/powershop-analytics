---
id: D-069
title: El stock se lee troceado dentro de cada tienda y el ETL no instrumenta psycopg2
date: 2026-11-29
---

# D-069: El stock se lee troceado dentro de cada tienda y el ETL no instrumenta psycopg2

*Decidido: 2026-11-29*

**Context**: dos hallazgos de una investigación de solo lectura del 2026-11-29.

1. El full nocturno moría en silencio durante la carga de `ps_stock_tienda`
   (`processing 55 stores progressively`): el 27-nov a las ~05:47 sin traza,
   reinicio de Docker a las 06:58, `OOMKilled=false`; el mismo patrón el 12, 14,
   19 y 24. Memoria ~800 MB en reposo, picos de ~1,57 GB frente a un `mem_limit`
   de 2 GB. [D-004](D-004-stock-sync-per-store.md) ya troceaba por tienda, pero
   una tienda son ~41.000 filas de origen de 74 columnas: `safe_fetch` las
   materializaba como tuplas crudas **y** como diccionarios, más ~250.000 filas
   normalizadas en `pg_buffer`, antes de insertar la primera.
2. El ETL registraba `Failed to export traces: RESOURCE_EXHAUSTED ... received
   message larger than max (6.7 MB vs 4,194,304)`: 421 veces desde el 11-nov y
   112 entre las 05:00 y las 06:00 del full. La imagen arranca con
   `opentelemetry-instrument`, que activa la instrumentación de psycopg2, y esta
   pone el SQL completo en `db.statement`; nuestros `INSERT ... VALUES`
   multi-fila pesan megabytes y un lote de 512 spans superaba los 4 MiB del
   receptor gRPC del collector. Comprobado: con `OTEL_PYTHON_DISABLED_INSTRUMENTATIONS=psycopg2`
   `Psycopg2Instrumentor` queda sin instrumentar; sin ella, instrumentado.

**Decision**:
- `sync_stock` lee cada tienda con `safe_fetch_streaming` (trozos de 2.000 filas
  de origen) y hace `upsert` cada `_PG_BATCH` (5.000) filas normalizadas. En
  memoria solo hay un trozo crudo y un buffer acotado, no una tienda. Misma
  semántica de antes: upsert idempotente con commit por lote, mismas filas, mismo
  salto de filas inválidas.
- Los dos compose fijan `OTEL_PYTHON_DISABLED_INSTRUMENTATIONS=psycopg2` en el
  servicio `etl`. Los spans manuales del ETL (pasada, tabla) no dependen de ella.

**Alternatives rejected**: subir el límite del receptor del collector (trata el
síntoma, y los spans seguirían llevando megabytes de SQL); subir `mem_limit`
(el pico es de la aplicación, igual que en [D-059](D-059-tablas-grandes-troceadas.md)).

**Rationale**: la lectura troceada ya existía y está probada en las tablas de
albaranes. Diferencia aceptada: `safe_fetch_streaming` ABORTA ante una anomalía
de decodificación en vez de refetchear; lo ya upserteado de la tienda son filas
válidas (cada trozo se escanea antes de entregarse) y el upsert es idempotente,
así que un reintento es seguro.

**See**: `etl/sync/stock.py`, `etl/tests/test_sync_stock.py`,
`etl/tests/test_otel_sin_psycopg2.py`, `docker-compose.yml`, `docker-compose.prod.yml`.
