"""Copia de seguridad de la base GESTOR con pg_dump.

Uso (en el servidor; se programa con el Programador de tareas de Windows, ver README):

    python herramientas\\copia_seguridad.py --carpeta D:\\Copias\\GESTOR
    python herramientas\\copia_seguridad.py --carpeta D:\\Copias\\GESTOR --conservar 30 --extra E:\\GESTOR

- Deja un archivo gestor_AAAAMMDD_HHMM.dump (formato propio de PostgreSQL, comprimido).
- Comprueba que el archivo se pueda leer (pg_restore --list) antes de darlo por bueno.
- Borra las copias de la carpeta que superen --conservar (por defecto 30), nunca la recién hecha.
- --extra copia además el archivo a otra carpeta (un disco USB o una carpeta de otra PC).
- La conexión sale de --dsn o de app\\config.ini; la clave, de pgpass.conf (no se escribe en la línea de comandos).

Restaurar (borra lo que haya en la base de destino):

    pg_restore --clean --if-exists -U postgres -d gestor D:\\Copias\\GESTOR\\gestor_20261204_2100.dump
"""
import argparse
import configparser
import datetime as dt
import glob
import os
import shutil
import subprocess
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def buscar_programa(nombre):
    """pg_dump / pg_restore: en el PATH o en la instalación estándar de PostgreSQL para Windows."""
    en_path = shutil.which(nombre)
    if en_path:
        return en_path
    candidatos = sorted(glob.glob(rf"C:\Program Files\PostgreSQL\*\bin\{nombre}.exe"), reverse=True)
    if candidatos:
        return candidatos[0]
    sys.exit(f"No se encontró {nombre}. Instale PostgreSQL o agregue su carpeta bin al PATH.")


def dsn_por_defecto():
    cfg = configparser.ConfigParser()
    # Instalado: C:\ProgramData\GESTOR\config.ini; desde el código fuente: app\config.ini.
    comun = os.path.join(os.environ.get("PROGRAMDATA", ""), "GESTOR", "config.ini")
    cfg.read(os.environ.get("GESTOR_CONFIG") or (comun if os.path.exists(comun) else
                                                  os.path.join(RAIZ, "app", "config.ini")), encoding="utf-8")
    return os.environ.get("GESTOR_DSN") or cfg.get("base", "dsn", fallback="dbname=gestor")


def main():
    ap = argparse.ArgumentParser(description="Copia de seguridad de la base GESTOR")
    ap.add_argument("--carpeta", required=True, help="carpeta donde se guardan las copias")
    ap.add_argument("--dsn", default=None, help="conexión (por defecto la de app\\config.ini)")
    ap.add_argument("--conservar", type=int, default=30, help="cuántas copias guardar en la carpeta")
    ap.add_argument("--extra", default=None, help="otra carpeta donde copiar el archivo")
    a = ap.parse_args()

    os.makedirs(a.carpeta, exist_ok=True)
    nombre = f"gestor_{dt.datetime.now():%Y%m%d_%H%M}.dump"
    destino = os.path.join(a.carpeta, nombre)
    temporal = destino + ".parcial"
    dsn = a.dsn or dsn_por_defecto()

    r = subprocess.run([buscar_programa("pg_dump"), "--format=custom", "--compress=6", "--no-owner",
                        "--schema=gestor", f"--file={temporal}", f"--dbname={dsn}"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        if os.path.exists(temporal):
            os.remove(temporal)
        sys.exit(f"pg_dump falló:\n{r.stderr}")
    v = subprocess.run([buscar_programa("pg_restore"), "--list", temporal], capture_output=True, text=True)
    if v.returncode != 0 or "TABLE DATA gestor ordenes" not in v.stdout:
        sys.exit(f"La copia {temporal} no se pudo verificar; se deja con extensión .parcial.\n{v.stderr}")
    os.replace(temporal, destino)
    print(f"Copia hecha: {destino} ({os.path.getsize(destino) / 1e6:.1f} MB)")

    copias = sorted(glob.glob(os.path.join(a.carpeta, "gestor_*.dump")))
    for viejo in copias[:-a.conservar] if a.conservar > 0 else []:
        if viejo != destino:
            os.remove(viejo)
            print(f"Borrada copia vieja: {viejo}")

    if a.extra:
        try:
            os.makedirs(a.extra, exist_ok=True)
            shutil.copy2(destino, os.path.join(a.extra, nombre))
            print(f"Copiada también a {a.extra}")
        except OSError as e:
            sys.exit(f"La copia principal está bien, pero no se pudo copiar a {a.extra}: {e}")


if __name__ == "__main__":
    main()
