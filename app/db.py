"""Acceso a PostgreSQL. Las pantallas no usan SQL directo: llaman a los servicios."""
import os

import psycopg
from psycopg.rows import dict_row

import rutas

_conn = None


def dsn():
    return os.environ.get("GESTOR_DSN") or rutas.leer_config().get("base", "dsn")


def conexion():
    global _conn
    if _conn is None or _conn.closed or _conn.broken:
        # En red, si se cortó la conexión (servidor reiniciado, cable, Wi-Fi) se abre otra.
        # autocommit: cada sentencia suelta se confirma sola y `with conexion().transaction()`
        # abre una transacción real (sin autocommit sería solo un savepoint dentro de una
        # transacción implícita que nunca se confirma).
        _conn = psycopg.connect(dsn(), row_factory=dict_row, autocommit=True, connect_timeout=8,
                                application_name="GESTOR", options="-c search_path=gestor")
    return _conn


def consulta(sql, params=None):
    try:
        with conexion().cursor() as cur:
            cur.execute(sql, params or ())
            return cur.fetchall()
    except psycopg.OperationalError:
        # Una lectura se puede repetir sin riesgo: se reintenta una vez con una conexión nueva.
        if _conn is not None and not _conn.broken:
            raise
        with conexion().cursor() as cur:
            cur.execute(sql, params or ())
            return cur.fetchall()


def uno(sql, params=None):
    filas = consulta(sql, params)
    return filas[0] if filas else None


def ejecutar(sql, params=None):
    with conexion().transaction():
        with conexion().cursor() as cur:
            cur.execute(sql, params or ())
            return cur.rowcount
