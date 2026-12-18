"""Genera instalador/datos/catalogos.dump: el esquema `gestor` con los catálogos migrados, sin historial.

Se corre una vez, sobre una base cargada con `migrar_dbf.py` (modo por defecto, solo catálogos):

    python herramientas\\exportar_catalogos.py --dsn "host=localhost dbname=gestor_cat user=postgres"

Copia la base a una temporal, deja solo el usuario SUPERVISOR (sin clave: el configurador la pide),
vacía las incidencias de la migración y vuelca todo con pg_dump (formato propio). Así el instalador
no lleva los DBF originales.
"""
import argparse
import os
import subprocess
import sys

import psycopg

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "herramientas"))
from copia_seguridad import buscar_programa  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dsn", required=True, help="base con los catálogos migrados (usuario con permiso CREATEDB)")
    ap.add_argument("--salida", default=os.path.join(RAIZ, "instalador", "datos", "catalogos.dump"))
    a = ap.parse_args()

    origen = psycopg.conninfo.conninfo_to_dict(a.dsn)
    temporal = "gestor_exportar_tmp"
    with psycopg.connect(a.dsn, autocommit=True) as c:
        c.execute(f"DROP DATABASE IF EXISTS {temporal}")
        c.execute(f'CREATE DATABASE {temporal} TEMPLATE "{origen["dbname"]}"')
    dsn_tmp = psycopg.conninfo.make_conninfo(a.dsn, dbname=temporal)
    try:
        with psycopg.connect(dsn_tmp, autocommit=True) as c:
            c.execute("SET search_path = gestor")
            c.execute("DELETE FROM usuarios WHERE usuario <> 'SUPERVISOR'")
            c.execute("UPDATE usuarios SET clave_hash = '' WHERE usuario = 'SUPERVISOR'")
            c.execute("TRUNCATE migracion_incidencias")
            n = c.execute("SELECT count(*) FROM ordenes").fetchone()[0]
            if n:
                sys.exit(f"La base tiene {n} órdenes: debe ser una base solo de catálogos.")
        os.makedirs(os.path.dirname(a.salida), exist_ok=True)
        subprocess.run([buscar_programa("pg_dump"), "--format=custom", "--compress=9", "--no-owner",
                        "--no-privileges", "--schema=gestor", f"--file={a.salida}", f"--dbname={dsn_tmp}"],
                       check=True)
        print(f"Listo: {a.salida} ({os.path.getsize(a.salida) / 1e3:.0f} KB)")
    finally:
        with psycopg.connect(a.dsn, autocommit=True) as c:
            c.execute(f"DROP DATABASE IF EXISTS {temporal}")


if __name__ == "__main__":
    main()
