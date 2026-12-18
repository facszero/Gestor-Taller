# -*- mode: python ; coding: utf-8 -*-
# PyInstaller: arma GESTOR.exe, Configurar.exe y CopiaSeguridad.exe en una sola carpeta (comparten
# Python, Qt y las pantallas). Se usa desde construir.ps1; a mano:
#   pyinstaller --noconfirm --distpath build\dist --workpath build\work gestor.spec
import os

RAIZ = os.path.abspath(os.path.join(SPECPATH, ".."))
APP = os.path.join(RAIZ, "app")
HERR = os.path.join(RAIZ, "herramientas")
ICONO = os.path.join(APP, "recursos", "gestor.ico")
DATOS = [(os.path.join(APP, d), d) for d in ("pantallas", "reportes", "recursos")]
OCULTOS = ["ordenes", "listados", "usuarios", "companias", "modulos", "openpyxl", "psycopg_binary"]
FUERA = ["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore",
         "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtMultimedia", "PySide6.QtCharts",
         "PySide6.QtDataVisualization", "PySide6.QtBluetooth", "PySide6.QtPositioning"]


def analizar(script, rutas):
    return Analysis([script], pathex=rutas, datas=DATOS, hiddenimports=OCULTOS, excludes=FUERA, noarchive=False)


a_gestor = analizar(os.path.join(APP, "main.py"), [APP])
a_conf = analizar(os.path.join(APP, "configurar.py"), [APP])
a_copia = Analysis([os.path.join(HERR, "copia_seguridad.py")], pathex=[HERR], excludes=FUERA + ["PySide6"])


def ejecutable(a, nombre, consola=False, admin=False):
    return EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name=nombre, icon=ICONO,
               console=consola, uac_admin=admin, upx=False)


COLLECT(
    ejecutable(a_gestor, "GESTOR"), a_gestor.binaries, a_gestor.datas,
    ejecutable(a_conf, "Configurar", admin=True), a_conf.binaries, a_conf.datas,
    ejecutable(a_copia, "CopiaSeguridad", consola=True), a_copia.binaries, a_copia.datas,
    name="GESTOR", upx=False)
