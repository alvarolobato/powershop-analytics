---
id: D-070
title: El espejo no lleva claves foráneas entre tablas ps_* y los TRUNCATE no llevan CASCADE
date: 2026-12-05
---

# D-070: El espejo no lleva claves foráneas entre tablas ps_*

*Decided: 2026-12-05*

**Context**: `ps_articulos` tenía FK (NOT VALID, DEFERRABLE) hacia los cinco
catálogos y `ps_lineas_compras` hacia `ps_compras`. El full refresh hace
`TRUNCATE ... CASCADE`, así que vaciar un catálogo vaciaba también
`ps_articulos`, que sólo se rellenaba en el paso siguiente. El 5-dic-2026 el
proceso del ETL murió por OOM (cgroup de 2 GB, `dmesg`) a los 45 s de leer
`Articulos`, justo después de `catalogos`: `ps_articulos` quedó vacía y los
deltas horarios sólo repusieron lo modificado (1 fila). Todo panel que une con
`ps_articulos` —rentabilidad, filtros de temporada y proveedor— salió vacío el
día entero. Ya había pasado el 1-sep y el 11-nov (triggers manuales 10 y 11).

**Decision**:
- Ninguna tabla `ps_*` declara FK hacia otra. `init.sql` borra las que hubo
  (`DROP CONSTRAINT IF EXISTS`) y un test falla si reaparece un `REFERENCES ps_*`.
- `truncate_and_insert` y `truncate_and_insert_streaming` truncan **sin**
  `CASCADE`: si alguien reintroduce una FK, el full falla a la vista en vez de
  vaciar otra tabla en silencio.

**Alternatives rejected**:
- Cargar catálogos por upsert: arregla los catálogos pero deja el mismo patrón
  en compras → líneas, y en cualquier FK futura.
- Que el delta de artículos detecte una tabla encogida y haga full: parche sobre
  el síntoma; la carga completa ya es atómica por sí sola.

**Rationale**: las FK no protegían nada —la integridad la da 4D y eran NOT
VALID— y su único efecto real era convertir un fallo cualquiera entre dos
pasos en pérdida de datos. Sin ellas, cada full refresh es una transacción
autónoma: o se carga entera o se queda la tabla anterior.

**See**: `etl/schema/init.sql`, `etl/db/postgres.py`,
`etl/tests/test_sin_fk_entre_tablas_ps.py`, D-063, D-067.
