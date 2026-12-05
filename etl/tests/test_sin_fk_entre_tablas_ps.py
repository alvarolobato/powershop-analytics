"""D-070: el espejo no lleva claves foraneas entre tablas ps_*.

Con una FK, el `TRUNCATE ... CASCADE` del full refresh de la tabla padre vacia
tambien la hija. El 5-dic-2026 el ETL murio por OOM justo despues de
`catalogos` y ps_articulos quedo con una sola fila durante todo el dia.

Dos comprobaciones:
  * estatica: init.sql no declara ninguna FK hacia una tabla ps_*;
  * con PostgreSQL: tras aplicar init.sql sobre una base que aun tenga las FK
    antiguas, desaparecen; y el TRUNCATE del ETL (sin CASCADE) falla si hay FK.
"""

from __future__ import annotations

import re
from pathlib import Path

import psycopg2
import psycopg2.errors
import pytest

_SCHEMA_SQL = Path(__file__).parent.parent / "schema" / "init.sql"


def _sin_comentarios(sql: str) -> str:
    return "\n".join(line.split("--", 1)[0] for line in sql.splitlines())


def test_init_sql_no_declara_fk_hacia_tablas_ps():
    sql = _sin_comentarios(_SCHEMA_SQL.read_text(encoding="utf-8"))
    hallazgos = re.findall(
        r"REFERENCES\s+(?:\w+\.)?\"?(ps_\w+)", sql, flags=re.IGNORECASE
    )
    assert hallazgos == [], (
        f"init.sql declara FK hacia {hallazgos}: un TRUNCATE CASCADE de la "
        "tabla padre vaciaria la hija (D-070)"
    )


def _apply_schema(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(_SCHEMA_SQL.read_text(encoding="utf-8"))
    conn.commit()


def test_init_sql_borra_las_fk_antiguas(
    pg_conn,
):
    _apply_schema(pg_conn)
    with pg_conn.cursor() as cur:
        # Recrear una FK como las de antes, para simular una base sin migrar.
        cur.execute(
            "ALTER TABLE ps_articulos ADD CONSTRAINT fk_art_familia "
            "FOREIGN KEY (num_familia) REFERENCES ps_familias(reg_familia) "
            "NOT VALID DEFERRABLE INITIALLY DEFERRED"
        )
    pg_conn.commit()

    _apply_schema(pg_conn)

    with pg_conn.cursor() as cur:
        cur.execute(
            "SELECT conname FROM pg_constraint "
            "WHERE contype = 'f' AND confrelid::regclass::text LIKE 'ps\\_%'"
        )
        assert cur.fetchall() == []

    pg_conn.rollback()


@pytest.mark.parametrize("variante", ["lista", "streaming"])
def test_truncate_del_etl_falla_si_hay_una_fk_en_vez_de_vaciar_la_hija(
    pg_conn, variante
):
    """Sin CASCADE: una FK reintroducida hace fallar el full, la hija sigue."""
    from etl.db.postgres import truncate_and_insert, truncate_and_insert_streaming

    with pg_conn.cursor() as cur:
        cur.execute("DROP TABLE IF EXISTS _t070_hija, _t070_padre")
        cur.execute("CREATE TABLE _t070_padre (id INT PRIMARY KEY)")
        cur.execute(
            "CREATE TABLE _t070_hija (id INT, padre INT REFERENCES _t070_padre(id))"
        )
        cur.execute("INSERT INTO _t070_padre VALUES (1)")
        cur.execute("INSERT INTO _t070_hija VALUES (1, 1)")
    pg_conn.commit()
    try:
        with pytest.raises(psycopg2.errors.FeatureNotSupported):
            if variante == "lista":
                truncate_and_insert(
                    pg_conn, "_t070_padre", [{"id": 1}], allow_shrink=True
                )
            else:
                truncate_and_insert_streaming(
                    pg_conn,
                    "_t070_padre",
                    [{"id": 1}],
                    lambda r: r,
                    allow_shrink=True,
                )
        with pg_conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM _t070_hija")
            assert cur.fetchone()[0] == 1
    finally:
        pg_conn.rollback()
        with pg_conn.cursor() as cur:
            cur.execute("DROP TABLE IF EXISTS _t070_hija, _t070_padre")
        pg_conn.commit()
