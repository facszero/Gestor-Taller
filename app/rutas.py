"""Dónde están config.ini y los datos de la instalación.

Orden de búsqueda de config.ini:
  1. la variable de entorno GESTOR_CONFIG (ruta completa del archivo);
  2. %PROGRAMDATA%\\GESTOR\\config.ini (lo escribe el instalador, lo leen todos los usuarios de Windows);
  3. junto al programa (carpeta app\\ al correr desde el código fuente, o la del .exe).
"""
import os
import sys


def carpeta_programa():
    """Carpeta del .exe (empaquetado) o de app\\ (código fuente)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def carpeta_datos():
    """Carpeta común de la instalación: C:\\ProgramData\\GESTOR (en Linux, para pruebas, ~/.gestor)."""
    base = os.environ.get("PROGRAMDATA")
    return os.path.join(base, "GESTOR") if base else os.path.join(os.path.expanduser("~"), ".gestor")


def config_ini():
    if os.environ.get("GESTOR_CONFIG"):
        return os.environ["GESTOR_CONFIG"]
    comun = os.path.join(carpeta_datos(), "config.ini")
    if os.path.exists(comun):
        return comun
    return os.path.join(carpeta_programa(), "config.ini")


def leer_config():
    import configparser
    cfg = configparser.ConfigParser()
    cfg.read(config_ini(), encoding="utf-8")
    return cfg
