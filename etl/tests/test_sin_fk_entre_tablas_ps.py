"""D-070: el espejo no lleva claves foraneas entre tablas ps_*.

Con una FK, el `TRUNCATE ... CASCADE` del full refresh de la tabla padre vacia
tambien la hija. El 5-dic-2026 el ETL murio por OOM justo despues de
`catalogos` y ps_articulos quedo con una sola fila durante todo el dia.

Dos comprobaciones:
  * estatica: init.sql no declara ninguna FK hacia una tabla ps_*;
  * con PostgreSQL: tras aplicar init.sql sobre una base que aun tenga las FK
    antiguas, desaparecen, y vaciar un catalogo deja ps_articulos intacta.
"""

from __future__ import annotations

import re
from pathlib import Path

_SCHEMA_SQL = Path(__file__).parent.parent / "schema" / "init.sql"


def _sin_comentarios(sql: str) -> str:
    return "\n".join(line.split("--", 1)[0] for line in sql.splitlines())


def test_init_sql_no_declara_fk_hacia_tablas_ps():
    sql = _sin_comentarios(_SCHEMA_SQL.read_text(encoding="utf-8"))
    hallazgos = re.findall(r"REFERENCES\s+(ps_\w+)", sql, flags=re.IGNORECASE)
    assert hallazgos == [], (
        f"init.sql declara FK hacia {hallazgos}: un TRUNCATE CASCADE de la "
        "tabla padre vaciaria la hija (D-070)"
    )


def _apply_schema(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(_SCHEMA_SQL.read_text(encoding="utf-8"))
    conn.commit()


def test_init_sql_borra_las_fk_antiguas_y_el_catalogo_no_arrastra_articulos(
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

        # Sin FK, vaciar el catalogo con CASCADE no toca ps_articulos.
        cur.execute("SAVEPOINT s")
        cur.execute(
            "INSERT INTO ps_articulos (reg_articulo, codigo) "
            "VALUES (-70.99, '_test_d070')"
        )
        cur.execute("TRUNCATE ps_familias CASCADE")
        cur.execute("SELECT count(*) FROM ps_articulos WHERE codigo = '_test_d070'")
        assert cur.fetchone()[0] == 1
        cur.execute("ROLLBACK TO SAVEPOINT s")
    pg_conn.rollback()
