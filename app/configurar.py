"""Configurador de GESTOR: deja el sistema listo para usar en esta PC.

Lo corre el instalador al terminar de copiar los archivos (y queda en el menú Inicio como
«Configurar GESTOR» para repetirlo). Dos modos:

* Servidor (o PC única): instala PostgreSQL si falta, crea la base `gestor` con los catálogos,
  el usuario de conexión `gestor_app`, la clave de SUPERVISOR, config.ini + pgpass.conf en
  C:\\ProgramData\\GESTOR, y opcionalmente abre la base a la red local y programa la copia diaria.
* Puesto de la red: pide el servidor y la clave de conexión y escribe config.ini + pgpass.conf.

Si la base `gestor` ya existe no se toca su contenido (sirve para reinstalar o actualizar).

La lógica está en funciones sin pantallas (se prueban solas); la pantalla es un QWizard.
"""
import glob
import os
import secrets
import shutil
import string
import subprocess
import sys
import traceback

import psycopg
from psycopg import sql

import rutas

BASE = "gestor"
PUERTO = 5432
TAREA_COPIA = "GESTOR copia de seguridad"
CREAR_SIN_VENTANA = 0x08000000 if os.name == "nt" else 0   # subprocess sin abrir una consola


# ------------------------------------------------------------------ utilidades

def clave_nueva(largo=20):
    letras = string.ascii_letters + string.digits
    return "".join(secrets.choice(letras) for _ in range(largo))


def _correr(args, env=None, timeout=None):
    r = subprocess.run(args, capture_output=True, text=True, env=env, timeout=timeout,
                       creationflags=CREAR_SIN_VENTANA)
    if r.returncode != 0:
        raise RuntimeError(f"{os.path.basename(args[0])} terminó con error {r.returncode}:\n"
                           f"{(r.stderr or r.stdout).strip()}")
    return r.stdout


def buscar_postgres():
    """Carpeta bin de PostgreSQL (la versión más nueva instalada) o None."""
    if os.environ.get("GESTOR_PG_BIN"):
        return os.environ["GESTOR_PG_BIN"]
    if os.name == "nt":
        raices = [os.environ.get("ProgramW6432", r"C:\Program Files"), os.environ.get("ProgramFiles", "")]
        for raiz in raices:
            hallados = glob.glob(os.path.join(raiz, "PostgreSQL", "*", "bin", "pg_restore.exe"))
            if hallados:
                hallados.sort(key=lambda p: int("".join(c for c in p.split(os.sep)[-3] if c.isdigit()) or 0))
                return os.path.dirname(hallados[-1])
        return None
    p = shutil.which("pg_restore")
    return os.path.dirname(p) if p else None


def programa(bin_pg, nombre):
    return os.path.join(bin_pg, nombre + (".exe" if os.name == "nt" else ""))


def instalar_postgres(instalador, superclave, puerto=PUERTO):
    """Instalador oficial de EnterpriseDB en modo desatendido: solo servidor y herramientas de línea."""
    _correr([instalador, "--mode", "unattended", "--unattendedmodeui", "none",
             "--superpassword", superclave, "--serverport", str(puerto),
             "--disable-components", "pgAdmin,stackbuilder"], timeout=1800)
    bin_pg = buscar_postgres()
    if not bin_pg:
        raise RuntimeError("PostgreSQL se instaló pero no se encuentra su carpeta bin.")
    return bin_pg


def _escapar_pgpass(v):
    return str(v).replace("\\", "\\\\").replace(":", "\\:")


def _carpeta_admin():
    return os.path.join(rutas.carpeta_datos(), "admin")


def guardar_superclave(clave):
    """La clave de postgres queda en C:\\ProgramData\\GESTOR\\admin, legible solo por Administradores."""
    carpeta = _carpeta_admin()
    os.makedirs(carpeta, exist_ok=True)
    archivo = os.path.join(carpeta, "postgres_clave.txt")
    with open(archivo, "w", encoding="utf-8") as f:
        f.write("Clave del superusuario «postgres» de PostgreSQL (la creó el instalador de GESTOR).\n"
                "Solo hace falta para administrar la base (restaurar copias, pgAdmin, etc.).\n\n"
                f"{clave}\n")
    if os.name == "nt":
        subprocess.run(["icacls", carpeta, "/inheritance:r", "/grant:r", "*S-1-5-32-544:(OI)(CI)F",
                        "/grant:r", "*S-1-5-18:(OI)(CI)F"], capture_output=True, creationflags=CREAR_SIN_VENTANA)
    return archivo


def leer_superclave():
    archivo = os.path.join(_carpeta_admin(), "postgres_clave.txt")
    try:
        with open(archivo, encoding="utf-8") as f:
            return [l.strip() for l in f if l.strip()][-1]
    except (OSError, IndexError):
        return None


def leer_clave_app():
    """Clave de gestor_app ya guardada en pgpass.conf (para no cambiarla al reconfigurar)."""
    try:
        with open(os.path.join(rutas.carpeta_datos(), "pgpass.conf"), encoding="utf-8") as f:
            for linea in f:
                partes = linea.rstrip("\n").split(":")
                if len(partes) >= 5 and partes[3] == "gestor_app":
                    return ":".join(partes[4:]).replace("\\:", ":").replace("\\\\", "\\")
    except OSError:
        pass
    return None


# ------------------------------------------------------------------ base de datos

def conectar_super(superclave, host="localhost", puerto=PUERTO, base="postgres"):
    return psycopg.connect(host=host, port=puerto, dbname=base, user="postgres", password=superclave,
                           autocommit=True, connect_timeout=10)


def base_existe(superclave, host="localhost", puerto=PUERTO, base=BASE):
    with conectar_super(superclave, host, puerto) as c:
        return c.execute("SELECT 1 FROM pg_database WHERE datname = %s", (base,)).fetchone() is not None


def crear_base(bin_pg, superclave, dump, host="localhost", puerto=PUERTO, base=BASE, primer_orden=1):
    """Crea la base vacía y le carga el esquema + catálogos de `dump` (pg_restore)."""
    with conectar_super(superclave, host, puerto) as c:
        c.execute(sql.SQL("CREATE DATABASE {} ENCODING 'UTF8' TEMPLATE template0").format(sql.Identifier(base)))
    env = dict(os.environ, PGPASSWORD=superclave)
    try:
        _correr([programa(bin_pg, "pg_restore"), "--no-owner", "--no-privileges", "--exit-on-error",
                 "-h", host, "-p", str(puerto), "-U", "postgres", "-d", base, dump], env=env, timeout=900)
    except Exception:
        # Sin esto, al reintentar se vería «la base ya existe» y quedaría a medio cargar.
        with conectar_super(superclave, host, puerto) as c:
            c.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(base)))
        raise
    with conectar_super(superclave, host, puerto, base) as c:
        c.execute("SELECT setval('gestor.ordenes_ca_numero_seq', "
                  "GREATEST(COALESCE((SELECT max(ca_numero) FROM gestor.ordenes), 0) + 1, %s), false)",
                  (max(1, int(primer_orden)),))


def crear_rol_app(superclave, clave_app, host="localhost", puerto=PUERTO, base=BASE):
    """Lo mismo que sql/03_rol_aplicacion.sql: rol sin privilegios de administración."""
    with conectar_super(superclave, host, puerto, base) as c:
        if not c.execute("SELECT 1 FROM pg_roles WHERE rolname = 'gestor_app'").fetchone():
            c.execute("CREATE ROLE gestor_app LOGIN")
        c.execute(sql.SQL("ALTER ROLE gestor_app WITH LOGIN PASSWORD {}").format(sql.Literal(clave_app)))
        c.execute("ALTER ROLE gestor_app SET search_path = gestor")
        c.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO gestor_app").format(sql.Identifier(base)))
        for orden in ("GRANT USAGE ON SCHEMA gestor TO gestor_app",
                      "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA gestor TO gestor_app",
                      "GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA gestor TO gestor_app",
                      "ALTER DEFAULT PRIVILEGES IN SCHEMA gestor GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO gestor_app",
                      "ALTER DEFAULT PRIVILEGES IN SCHEMA gestor GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO gestor_app"):
            c.execute(orden)


def poner_clave_supervisor(superclave, clave, host="localhost", puerto=PUERTO, base=BASE):
    import seguridad
    h = seguridad.hash_clave(clave.strip().upper())
    with conectar_super(superclave, host, puerto, base) as c:
        n = c.execute("UPDATE gestor.usuarios SET clave_hash = %s, activo = true WHERE usuario = 'SUPERVISOR'",
                      (h,)).rowcount
        if not n:
            cols = ["usuario", "clave_hash", "nusuario"] + seguridad.PERMISOS
            vals = ["SUPERVISOR", h, "Supervisor"] + [{"uo_rec": 3, "uh_p": 2}.get(p, True) for p in seguridad.PERMISOS]
            c.execute(sql.SQL("INSERT INTO gestor.usuarios ({}) VALUES ({})").format(
                sql.SQL(", ").join(map(sql.Identifier, cols)), sql.SQL(", ").join([sql.Placeholder()] * len(cols))),
                vals)


def escribir_config(host, clave_app, puerto=PUERTO, base=BASE, estilo="moderno"):
    """config.ini y pgpass.conf en la carpeta común (C:\\ProgramData\\GESTOR)."""
    carpeta = rutas.carpeta_datos()
    os.makedirs(carpeta, exist_ok=True)
    pgpass = os.path.join(carpeta, "pgpass.conf")
    with open(pgpass, "w", encoding="utf-8", newline="\n") as f:
        f.write(f"{_escapar_pgpass(host)}:{puerto}:{_escapar_pgpass(base)}:gestor_app:{_escapar_pgpass(clave_app)}\n")
    if os.name != "nt":
        os.chmod(pgpass, 0o600)
    ini = os.path.join(carpeta, "config.ini")
    anterior = rutas.leer_config() if os.path.exists(ini) else None
    if anterior is not None:
        estilo = anterior.get("apariencia", "estilo", fallback=estilo)
    pass_dsn = pgpass.replace("\\", "/")   # libpq acepta / en Windows y evita escapar las \
    with open(ini, "w", encoding="utf-8") as f:
        f.write("; Lo escribió «Configurar GESTOR». Para cambiar de servidor, vuelva a correrlo.\n"
                "[base]\n"
                f"dsn = host={host} port={puerto} dbname={base} user=gestor_app passfile='{pass_dsn}'\n\n"
                "[apariencia]\n"
                "; moderno = estética nueva; clasico = colores originales de FoxPro\n"
                f"estilo = {estilo}\n")
    return ini


def probar_conexion(host, clave_app, puerto=PUERTO, base=BASE):
    with psycopg.connect(host=host, port=puerto, dbname=base, user="gestor_app", password=clave_app,
                         connect_timeout=8, options="-c search_path=gestor") as c:
        return c.execute("SELECT count(*) FROM usuarios").fetchone()[0]


# ------------------------------------------------------------------ Windows: red y tareas

def abrir_red_local(superclave, puerto=PUERTO, base=BASE):
    """Escucha en todas las interfaces, acepta gestor_app desde las subredes locales (samenet)
    y abre el puerto en el firewall solo para la red local; reinicia el servicio."""
    with conectar_super(superclave, "localhost", puerto) as c:
        hba = c.execute("SHOW hba_file").fetchone()[0]
        c.execute("ALTER SYSTEM SET listen_addresses = '*'")
    linea = f"host    {base}    gestor_app    samenet    scram-sha-256"
    with open(hba, encoding="utf-8", errors="replace") as f:
        actual = f.read()
    if linea not in actual:
        with open(hba, "a", encoding="utf-8") as f:
            f.write(f"\n# Agregado por Configurar GESTOR: puestos de la red local\n{linea}\n")
    if os.name == "nt":
        subprocess.run(["netsh", "advfirewall", "firewall", "delete", "rule", "name=GESTOR PostgreSQL"],
                       capture_output=True, creationflags=CREAR_SIN_VENTANA)
        _correr(["netsh", "advfirewall", "firewall", "add", "rule", "name=GESTOR PostgreSQL", "dir=in",
                 "action=allow", "protocol=TCP", f"localport={puerto}", "remoteip=localsubnet",
                 "profile=private,domain"])
        _correr(["powershell", "-NoProfile", "-Command",
                 "Get-Service -Name 'postgresql*' | Where-Object Status -eq Running | Restart-Service -Force"],
                timeout=180)


def programar_copia(carpeta, hora="21:00"):
    exe = os.path.join(rutas.carpeta_programa(), "CopiaSeguridad.exe")
    os.makedirs(carpeta, exist_ok=True)
    _correr(["schtasks", "/Create", "/TN", TAREA_COPIA, "/TR", f'"{exe}" --carpeta "{carpeta}"',
             "/SC", "DAILY", "/ST", hora, "/RU", "SYSTEM", "/RL", "HIGHEST", "/F"])


# ------------------------------------------------------------------ pasos completos

def configurar_servidor(opciones, avisar=print):
    """opciones: dict con instalador_pg, superclave, clave_supervisor, primer_orden, red, copia_carpeta,
    dump, host, puerto, base. Devuelve un resumen (dict)."""
    host, puerto, base = opciones.get("host", "localhost"), opciones.get("puerto", PUERTO), opciones.get("base", BASE)
    resumen = {}
    bin_pg = buscar_postgres()
    superclave = opciones.get("superclave") or leer_superclave()
    if not bin_pg:
        instalador = opciones.get("instalador_pg")
        if not instalador or not os.path.exists(instalador):
            raise RuntimeError("PostgreSQL no está instalado y no se encontró su instalador.")
        superclave = clave_nueva()
        avisar("Instalando PostgreSQL (puede tardar unos minutos)…")
        bin_pg = instalar_postgres(instalador, superclave, puerto)
        resumen["superclave_archivo"] = guardar_superclave(superclave)
        avisar("PostgreSQL instalado.")
    elif opciones.get("superclave") and opciones["superclave"] != leer_superclave():
        resumen["superclave_archivo"] = guardar_superclave(superclave)
    if not superclave:
        raise RuntimeError("Falta la clave del usuario postgres de PostgreSQL.")

    if base_existe(superclave, host, puerto, base):
        avisar(f"La base «{base}» ya existe: se conservan sus datos.")
        resumen["base_nueva"] = False
    else:
        avisar("Creando la base y cargando los catálogos…")
        crear_base(bin_pg, superclave, opciones["dump"], host, puerto, base, opciones.get("primer_orden", 1))
        resumen["base_nueva"] = True

    clave_app = leer_clave_app() or clave_nueva()
    avisar("Creando el usuario de conexión gestor_app…")
    crear_rol_app(superclave, clave_app, host, puerto, base)
    resumen["clave_app"] = clave_app

    if opciones.get("clave_supervisor"):
        poner_clave_supervisor(superclave, opciones["clave_supervisor"], host, puerto, base)
        avisar("Clave de SUPERVISOR guardada.")

    resumen["config"] = escribir_config(host, clave_app, puerto, base)
    probar_conexion(host, clave_app, puerto, base)
    avisar("Conexión de prueba correcta.")

    if opciones.get("red"):
        avisar("Habilitando el acceso desde la red local…")
        abrir_red_local(superclave, puerto, base)
    if opciones.get("copia_carpeta") and os.name == "nt":
        avisar("Programando la copia de seguridad diaria…")
        programar_copia(opciones["copia_carpeta"])
        resumen["copia"] = opciones["copia_carpeta"]
    return resumen


def configurar_puesto(servidor, clave_app, puerto=PUERTO, base=BASE, avisar=print):
    avisar(f"Probando la conexión con {servidor}…")
    probar_conexion(servidor, clave_app, puerto, base)
    ini = escribir_config(servidor, clave_app, puerto, base)
    avisar("Conexión correcta. Configuración guardada.")
    return {"config": ini}


# ------------------------------------------------------------------ pantalla

def _wizard(argumentos):
    from PySide6.QtCore import QThread, Signal, Qt
    from PySide6.QtGui import QIcon, QPixmap
    from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QFileDialog, QFormLayout, QHBoxLayout,
                                   QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QRadioButton,
                                   QSpinBox, QVBoxLayout, QWidget, QWizard, QWizardPage)

    recursos = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recursos")
    dump = argumentos.dump or os.path.join(rutas.carpeta_programa(), "datos", "catalogos.dump")
    if not os.path.exists(dump):
        dump = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "instalador", "datos",
                            "catalogos.dump")

    class Trabajo(QThread):
        aviso = Signal(str)
        listo = Signal(dict, str)

        def __init__(self, funcion):
            super().__init__()
            self.funcion = funcion

        def run(self):
            try:
                self.listo.emit(self.funcion(self.aviso.emit) or {}, "")
            except Exception as e:  # se muestra el error en pantalla
                traceback.print_exc()
                self.listo.emit({}, str(e))

    class Inicio(QWizardPage):
        def __init__(self):
            super().__init__()
            self.setTitle("Configurar GESTOR — CLS Motores")
            self.setSubTitle("Elija el papel de esta PC.")
            v = QVBoxLayout(self)
            logo = QLabel()
            logo.setPixmap(QPixmap(os.path.join(recursos, "cls_logo_negro.png")).scaledToHeight(90, Qt.SmoothTransformation))
            logo.setAlignment(Qt.AlignCenter)
            v.addWidget(logo)
            self.servidor = QRadioButton("Servidor o PC única: aquí se guardan los datos (instala PostgreSQL si falta)")
            self.puesto = QRadioButton("Puesto de la red: usa los datos de otra PC que ya es servidor")
            self.servidor.setChecked(argumentos.modo != "puesto")
            self.puesto.setChecked(argumentos.modo == "puesto")
            g = QButtonGroup(self)
            g.addButton(self.servidor)
            g.addButton(self.puesto)
            v.addWidget(self.servidor)
            v.addWidget(self.puesto)
            v.addStretch()

        def nextId(self):
            return 1 if self.servidor.isChecked() else 2

    class Servidor(QWizardPage):
        def __init__(self):
            super().__init__()
            self.setTitle("Servidor")
            self.setSubTitle("Esta PC guarda los datos de GESTOR.")
            f = QFormLayout(self)
            self.bin_pg = buscar_postgres()
            self.guardada = leer_superclave()
            if self.bin_pg:
                estado = f"PostgreSQL encontrado en {self.bin_pg}."
            elif argumentos.instalador_pg:
                estado = "PostgreSQL no está instalado: se instalará ahora (con clave generada al azar)."
            else:
                estado = "PostgreSQL no está instalado y no vino su instalador: instálelo y vuelva a correr esto."
            info = QLabel(estado)
            info.setWordWrap(True)
            f.addRow(info)
            self.superclave = QLineEdit()
            self.superclave.setEchoMode(QLineEdit.Password)
            if self.bin_pg and not self.guardada:
                f.addRow("Clave de «postgres»:", self.superclave)
            self.c1, self.c2 = QLineEdit(), QLineEdit()
            for c in (self.c1, self.c2):
                c.setEchoMode(QLineEdit.Password)
            f.addRow(QLabel("Clave del usuario SUPERVISOR de GESTOR (mínimo 4; si la base ya existe, "
                            "déjela vacía para no cambiarla):"))
            f.addRow("Clave:", self.c1)
            f.addRow("Repetir:", self.c2)
            self.primer = QSpinBox()
            self.primer.setRange(1, 99999999)
            f.addRow("Número de la primera orden:", self.primer)
            self.red = QCheckBox("Permitir que otras PCs de la red local usen esta base")
            f.addRow(self.red)
            self.copia = QCheckBox("Copia de seguridad todos los días a las 21:00 en:")
            self.copia.setChecked(os.name == "nt")
            self.carpeta = QLineEdit(os.path.join(rutas.carpeta_datos(), "copias"))
            elegir = QPushButton("…")
            elegir.clicked.connect(self._elegir)
            fila = QWidget()
            h = QHBoxLayout(fila)
            h.setContentsMargins(0, 0, 0, 0)
            h.addWidget(self.carpeta)
            h.addWidget(elegir)
            f.addRow(self.copia)
            f.addRow(fila)

        def _elegir(self):
            d = QFileDialog.getExistingDirectory(self, "Carpeta de las copias", self.carpeta.text())
            if d:
                self.carpeta.setText(os.path.normpath(d))

        def validatePage(self):
            if not self.bin_pg and not argumentos.instalador_pg:
                QMessageBox.warning(self, "GESTOR", "Falta PostgreSQL.")
                return False
            if self.bin_pg and not self.guardada and not self.superclave.text():
                QMessageBox.warning(self, "GESTOR", "Escriba la clave del usuario postgres.")
                return False
            if self.c1.text() != self.c2.text() or (self.c1.text() and len(self.c1.text().strip()) < 4):
                QMessageBox.warning(self, "GESTOR", "Las claves no coinciden o tienen menos de 4 caracteres.")
                return False
            if not self.c1.text():
                try:
                    existe = self.bin_pg and base_existe(self.superclave.text() or self.guardada)
                except Exception:
                    existe = False
                if not existe:
                    QMessageBox.warning(self, "GESTOR", "Elija la clave de SUPERVISOR.")
                    return False
            return True

        def nextId(self):
            return 3

        def opciones(self):
            return {"instalador_pg": argumentos.instalador_pg, "superclave": self.superclave.text() or None,
                    "clave_supervisor": self.c1.text(), "primer_orden": self.primer.value(),
                    "red": self.red.isChecked(),
                    "copia_carpeta": self.carpeta.text() if self.copia.isChecked() else None, "dump": dump}

    class Puesto(QWizardPage):
        def __init__(self):
            super().__init__()
            self.setTitle("Puesto de la red")
            self.setSubTitle("Los datos están en el resumen que mostró el configurador en el servidor.")
            f = QFormLayout(self)
            self.servidor = QLineEdit()
            self.servidor.setPlaceholderText("nombre o IP fija del servidor, p. ej. 192.168.1.10")
            self.clave = QLineEdit()
            self.clave.setEchoMode(QLineEdit.Password)
            f.addRow("Servidor:", self.servidor)
            f.addRow("Clave de conexión:", self.clave)

        def validatePage(self):
            if not self.servidor.text().strip() or not self.clave.text():
                QMessageBox.warning(self, "GESTOR", "Complete el servidor y la clave.")
                return False
            return True

        def nextId(self):
            return 3

    class Progreso(QWizardPage):
        def __init__(self):
            super().__init__()
            self.setTitle("Configurando")
            v = QVBoxLayout(self)
            self.log = QPlainTextEdit()
            self.log.setReadOnly(True)
            v.addWidget(self.log)
            self.terminado = False
            self.trabajo = None

        def initializePage(self):
            w = self.wizard()
            self.terminado = False
            self.log.clear()
            if w.inicio.servidor.isChecked():
                op = w.pag_servidor.opciones()
                funcion = lambda avisar: configurar_servidor(op, avisar)  # noqa: E731
            else:
                srv, cl = w.pag_puesto.servidor.text().strip(), w.pag_puesto.clave.text()
                funcion = lambda avisar: configurar_puesto(srv, cl, avisar=avisar)  # noqa: E731
            self.trabajo = Trabajo(funcion)
            self.trabajo.aviso.connect(self.log.appendPlainText)
            self.trabajo.listo.connect(self._listo)
            w.button(QWizard.BackButton).setEnabled(False)
            self.trabajo.start()

        def _listo(self, resumen, error):
            if error:
                self.log.appendPlainText("\nERROR: " + error + "\n\nVuelva atrás, corrija y pruebe de nuevo.")
                self.wizard().button(QWizard.BackButton).setEnabled(True)
                return
            self.log.appendPlainText("\nListo. GESTOR ya se puede usar (usuario SUPERVISOR).")
            if resumen.get("clave_app") and self.wizard().pag_servidor.red.isChecked():
                self.log.appendPlainText(
                    "\nPara los puestos de la red, anote estos datos y úselos al instalar GESTOR en cada uno:\n"
                    f"   Servidor: el nombre de esta PC ({os.environ.get('COMPUTERNAME', '')}) o su IP fija\n"
                    f"   Clave de conexión: {resumen['clave_app']}")
            if resumen.get("superclave_archivo"):
                self.log.appendPlainText(f"\nLa clave de administración de PostgreSQL quedó en:\n   "
                                         f"{resumen['superclave_archivo']} (solo la leen los administradores).")
            if resumen.get("copia"):
                self.log.appendPlainText(f"\nCopia diaria a las 21:00 en {resumen['copia']}. "
                                         "Conviene copiar esa carpeta a un disco externo cada tanto.")
            self.terminado = True
            self.completeChanged.emit()

        def isComplete(self):
            return self.terminado

    class Asistente(QWizard):
        def __init__(self):
            super().__init__()
            self.setWindowTitle(f"Configurar GESTOR {__import__('version').VERSION}")
            self.setWindowIcon(QIcon(os.path.join(recursos, "cls_logo_negro.png")))
            self.setWizardStyle(QWizard.ModernStyle)
            self.resize(640, 520)
            self.inicio, self.pag_servidor, self.pag_puesto, self.progreso = Inicio(), Servidor(), Puesto(), Progreso()
            for i, p in enumerate((self.inicio, self.pag_servidor, self.pag_puesto, self.progreso)):
                self.setPage(i, p)
            self.setButtonText(QWizard.NextButton, "Siguiente >")
            self.setButtonText(QWizard.BackButton, "< Atrás")
            self.setButtonText(QWizard.FinishButton, "Terminar")
            self.setButtonText(QWizard.CancelButton, "Cancelar")

    app = QApplication.instance() or QApplication(sys.argv)
    a = Asistente()
    a.show()
    return app.exec()


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="Configurar GESTOR en esta PC")
    ap.add_argument("--modo", choices=["servidor", "puesto"], default=None)
    ap.add_argument("--instalador-pg", dest="instalador_pg", default=None,
                    help="instalador de PostgreSQL para Windows (lo pasa el instalador de GESTOR)")
    ap.add_argument("--dump", default=None, help="catalogos.dump (por defecto, el que vino con el programa)")
    return _wizard(ap.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
