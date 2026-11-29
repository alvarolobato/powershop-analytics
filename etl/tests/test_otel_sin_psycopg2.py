"""El ETL no debe instrumentar psycopg2 (spans con el SQL entero).

La auto-instrumentacion de psycopg2 pone `db.statement` con el texto completo de
cada sentencia, y nuestros INSERT ... VALUES multi-fila pesan megabytes. Un lote
de 512 spans superaba entonces los 4 MiB del receptor gRPC del collector
(`RESOURCE_EXHAUSTED ... 6.7 MB vs 4194304`, 421 exportaciones perdidas entre el
11 y el 29 de noviembre de 2026, 112 en una sola hora de la sincronizacion
completa). Los spans manuales del ETL no dependen de esa instrumentacion.
"""

import pathlib

import yaml

RAIZ = pathlib.Path(__file__).resolve().parents[2]


def test_ambos_compose_desactivan_psycopg2_en_el_etl():
    for nombre in ("docker-compose.yml", "docker-compose.prod.yml"):
        compose = yaml.safe_load((RAIZ / nombre).read_text(encoding="utf-8"))
        env = compose["services"]["etl"]["environment"]
        assert "psycopg2" in str(env.get("OTEL_PYTHON_DISABLED_INSTRUMENTATIONS")), (
            f"{nombre}: el servicio etl debe desactivar la instrumentacion de psycopg2"
        )
