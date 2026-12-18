"""Ficha genérica: reproduce el comportamiento de las pantallas de FoxPro con la barra
<<  <  Alta  Graba  Borra  >  >>  y los botones de búsqueda, impresión y salida.

Los controles se vinculan a las columnas por nombre: un QLineEdit llamado `clnom` muestra y
graba la columna `clnom`; un SAY cuya expresión es `m.clcod` la muestra. Las expresiones
SAY más complejas (p. ej. `Tblocal.nom1`) se resuelven con funciones en `calculados`.
"""
import datetime as dt
import decimal
import re

import psycopg
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QDialog, QHeaderView, QLabel, QLineEdit,
                               QMessageBox, QPlainTextEdit, QPushButton, QRadioButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

import db
import pantalla

TITULO = "GESTOR · CLS Motores"
_TIPOS = {}


def tipos(tabla):
    """{columna: (data_type, largo_max)} desde el catálogo de PostgreSQL."""
    if tabla not in _TIPOS:
        filas = db.consulta("SELECT column_name, data_type, character_maximum_length FROM information_schema.columns "
                            "WHERE table_schema = 'gestor' AND table_name = %s", (tabla,))
        _TIPOS[tabla] = {f["column_name"]: (f["data_type"], f["character_maximum_length"]) for f in filas}
    return _TIPOS[tabla]


def a_texto(v):
    if v is None:
        return ""
    if isinstance(v, dt.datetime):
        return v.strftime("%d/%m/%Y %H:%M")
    if isinstance(v, dt.date):
        return v.strftime("%d/%m/%Y")  # SET DATE FRENCH
    if isinstance(v, decimal.Decimal):
        return format(v, "f")
    return str(v)


def de_texto(texto, tipo):
    data_type, largo = tipo
    t = (texto or "").strip()
    if t == "":
        return None
    if data_type in ("smallint", "integer", "bigint"):
        return int(t)
    if data_type == "numeric":
        return decimal.Decimal(t.replace(",", "."))
    if data_type == "date":
        d, m, a = re.split(r"[/.-]", t)
        a = int(a)
        return dt.date(a + 2000 if a < 100 else a, int(m), int(d))
    if data_type == "boolean":
        return t.upper() in ("S", "SI", "T", ".T.", "1", "TRUE")
    return t[:largo] if largo else t


def evaluar(expr, registro, contexto):
    """Evalúa las expresiones SAY simples de FoxPro: `m.campo`, `Tabla.campo`, literales y
    `alltrim(...)` unidos con `+`. Lo que no entiende (iif, funciones) devuelve None."""
    partes, actual, comilla = [], "", None
    for ch in expr:
        if comilla:
            actual += ch
            if ch == comilla:
                comilla = None
        elif ch in "'\"":
            comilla = ch
            actual += ch
        elif ch == "+":
            partes.append(actual)
            actual = ""
        else:
            actual += ch
    partes.append(actual)
    out = []
    for p in partes:
        p = p.strip()
        recortar = False
        m = re.fullmatch(r"(?i)alltrim\((.+)\)", p)
        if m:
            p, recortar = m.group(1).strip(), True
        if len(p) >= 2 and p[0] == p[-1] and p[0] in "'\"":
            v = p[1:-1]
        elif re.fullmatch(r"(?i)m\.\w+", p):
            v = a_texto(registro.get(p[2:].lower()))
        elif re.fullmatch(r"\w+\.\w+", p) and p.lower() in contexto:
            v = a_texto(contexto[p.lower()])
        else:
            return None
        out.append(v.strip() if recortar else v)
    return "".join(out)


def mensaje(padre, texto, error=False):
    (QMessageBox.warning if error else QMessageBox.information)(padre, TITULO, texto)


class Buscar(QDialog):
    """Lista para elegir un registro, filtrando mientras se escribe (reemplaza los BROWSE de FoxPro)."""

    def __init__(self, padre, titulo, tabla, pk, columnas, orden, filtro=None, params=(), texto=""):
        super().__init__(padre)
        self.setWindowTitle(titulo)
        self.tabla, self.pk, self.columnas, self.orden = tabla, pk, columnas, orden
        self.filtro, self.params, self.elegido = filtro, params, None
        lay = QVBoxLayout(self)
        self.texto = QLineEdit(placeholderText="Escriba para filtrar…")
        self.grilla = QTableWidget(0, len(columnas))
        self.grilla.setHorizontalHeaderLabels([c[1] for c in columnas])
        self.grilla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.grilla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.grilla.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.grilla.horizontalHeader().setStretchLastSection(True)
        lay.addWidget(self.texto)
        lay.addWidget(self.grilla)
        self.resize(640, 420)
        self.texto.textChanged.connect(self.cargar)
        self.texto.returnPressed.connect(self.aceptar)
        self.grilla.doubleClicked.connect(self.aceptar)
        self.texto.setText(texto)
        self.cargar(texto)

    def cargar(self, texto):
        cond, params = [], list(self.params)
        if self.filtro:
            cond.append(self.filtro)
        if texto.strip():
            cols = " || ' ' || ".join(f"coalesce({c[0]}::text,'')" for c in self.columnas)
            cond.append(f"({cols}) ILIKE %s")
            params.append(f"%{texto.strip()}%")
        where = f"WHERE {' AND '.join(cond)}" if cond else ""
        filas = db.consulta(f"SELECT {self.pk} AS _pk, {', '.join(c[0] for c in self.columnas)} FROM {self.tabla} "
                            f"{where} ORDER BY {self.orden} LIMIT 300", params)
        self.grilla.setRowCount(len(filas))
        self._pks = [f["_pk"] for f in filas]
        for i, f in enumerate(filas):
            for j, c in enumerate(self.columnas):
                self.grilla.setItem(i, j, QTableWidgetItem(a_texto(f[c[0]])))
        if filas:
            self.grilla.selectRow(0)

    def aceptar(self):
        fila = self.grilla.currentRow()
        if 0 <= fila < len(self._pks):
            self.elegido = self._pks[fila]
            self.accept()

    @classmethod
    def elegir(cls, *a, **k):
        d = cls(*a, **k)
        return d.elegido if d.exec() == QDialog.Accepted else None


class Ficha(QDialog):
    def __init__(self, padre, sesion, nombre_ui, tabla, pk, orden, titulo, filtro=None, params=(),
                 por_defecto=None, autonumero=False, permisos=None, busqueda=None):
        super().__init__(padre)
        self.sesion, self.tabla, self.pk, self.orden = sesion, tabla, pk, orden
        self.filtro, self.params = filtro, tuple(params)
        self.por_defecto = por_defecto or {}
        self.autonumero = autonumero
        self.permisos = permisos or {}
        self.busqueda = busqueda  # (columnas, orden) para el diálogo Buscar
        self.calculados = {}      # expresión SAY (minúsculas) -> función(registro) -> texto
        self.tipos = tipos(tabla)
        self.registro, self.agregando = {}, False
        self.setWindowTitle(f"{titulo} — {TITULO}")
        self.ui = pantalla.cargar(nombre_ui, self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.ui)
        self.setFixedSize(self.ui.size())
        self._vincular()
        self._botones()
        self.refrescar_lista()
        self.ir(0)

    # ---------- vinculación de controles ----------
    def _vincular(self):
        self.campos, self.says = {}, []
        for w in self.ui.findChildren(QWidget):
            n = w.objectName()
            if isinstance(w, (QLineEdit, QPlainTextEdit)):
                if n in self.tipos:
                    self.campos[n] = w
                else:
                    w.setEnabled(False)
                    w.setToolTip("Campo sin columna en la base (no existía en los datos originales)")
            elif isinstance(w, QCheckBox):
                col = re.sub(r"_\d+$", "", n)
                if col in self.tipos:
                    self.campos[col] = w
            elif isinstance(w, QRadioButton):
                col = re.sub(r"_\d+$", "", n)
                if col in self.tipos:
                    self.campos.setdefault(col, []).append(w)
            elif isinstance(w, QLabel) and w.property("expr"):
                self.says.append(w)
        # Cada grupo de opciones (RVN de FoxPro) en su propio QButtonGroup: si no, Qt hace
        # excluyentes entre sí todos los radios de la misma ventana.
        self._grupos = {}
        for col, w in self.campos.items():
            if isinstance(w, list):
                g = QButtonGroup(self)
                for rb in w:
                    rb.setAutoExclusive(False)
                    g.addButton(rb)
                self._grupos[col] = g

    def _botones(self):
        acciones = {"top_btn_1": lambda: self.ir(0), "prev_btn_1": lambda: self.ir(self.pos - 1),
                    "next_btn_1": lambda: self.ir(self.pos + 1), "end_btn_1": lambda: self.ir(len(self.pks) - 1),
                    "add_btn_1": self.alta, "edit_btn_1": self.grabar, "del_btn_1": self.borrar,
                    "exit_btn_1": self.close, "loc_btn_1": self.buscar,
                    "prnt_btn_1": self.imprimir}
        for nombre, f in acciones.items():
            b = self.ui.findChild(QPushButton, nombre)
            if b is not None:
                b.clicked.connect(f)
        QShortcut(QKeySequence("PgDown"), self, activated=lambda: self.ir(self.pos + 1))
        QShortcut(QKeySequence("PgUp"), self, activated=lambda: self.ir(self.pos - 1))
        QShortcut(QKeySequence("Ctrl+S"), self, activated=self.grabar)

    def tecla(self, secuencia, funcion, widget=None):
        """Tecla de función; con widget, solo cuando ese campo tiene el foco (como ON KEY LABEL en un WHEN)."""
        sc = QShortcut(QKeySequence(secuencia), widget or self, activated=funcion)
        if widget is not None:
            sc.setContext(Qt.WidgetShortcut)
        return sc

    def boton(self, nombre, funcion):
        b = self.ui.findChild(QPushButton, nombre)
        if b is not None:
            b.clicked.connect(funcion)

    # ---------- datos ----------
    def _where(self):
        return f"WHERE {self.filtro}" if self.filtro else ""

    def _uno_solo(self, clave):
        """Condición para un registro: la clave más el filtro de la ficha. En ODATO el mismo código
        puede ser a la vez reclamo, tarea o servicio (lo_tipo distinto): sin el filtro se leía,
        grababa o borraba también el de la otra tabla."""
        if self.filtro:
            return f"{self.pk} = %s AND ({self.filtro})", (clave,) + self.params
        return f"{self.pk} = %s", (clave,)

    def refrescar_lista(self):
        self.pks = [f["k"] for f in db.consulta(f"SELECT {self.pk} AS k FROM {self.tabla} {self._where()} "
                                                 f"ORDER BY {self.orden}", self.params)]
        self.pos = 0

    def ir(self, pos, avisar=True):
        if not self.pks:
            self.registro = {}
            self.mostrar()
            return
        if pos < 0:
            pos = 0
            if avisar:
                self.statusTip("Inicio del archivo.")
        if pos >= len(self.pks):
            pos = len(self.pks) - 1
        self.pos, self.agregando = pos, False
        cond, p = self._uno_solo(self.pks[pos])
        self.registro = db.uno(f"SELECT * FROM {self.tabla} WHERE {cond}", p) or {}
        self.mostrar()

    def ir_a(self, clave):
        if clave in self.pks:
            self.ir(self.pks.index(clave))
            return True
        return False

    def statusTip(self, texto):
        self.setWindowTitle(f"{texto}  —  {TITULO}")

    def mostrar(self):
        r = self.registro
        for col, w in self.campos.items():
            v = r.get(col)
            if isinstance(w, list):
                g = self._grupos[col]
                g.setExclusive(False)
                for rb in w:
                    rb.setChecked(str(v) == rb.property("opcion"))
                g.setExclusive(True)
            elif isinstance(w, QCheckBox):
                w.setChecked(bool(v))
            elif isinstance(w, QPlainTextEdit):
                w.setPlainText(a_texto(v))
            else:
                w.setText(a_texto(v))
        self.refrescar_says()
        self.al_mostrar()

    def contexto(self, registro):
        """Valores de otras tablas para los SAY (`{'autos.aucolor': ...}`). Cada módulo lo completa."""
        return {}

    def refrescar_says(self, r=None):
        r = self.registro if r is None else r
        ctx = self.contexto(r) if r else {}
        for w in self.says:
            expr = (w.property("expr") or "").strip()
            m = re.fullmatch(r"(?i)m\.(\w+)", expr)
            if m and m.group(1).lower() in self.tipos:
                w.setText(a_texto(r.get(m.group(1).lower())))
            elif expr.lower() in self.calculados:
                w.setText(self.calculados[expr.lower()](r) if r else "")
            elif r:
                v = evaluar(expr, r, ctx)
                if v is not None:
                    w.setText(v)
            else:
                w.setText("")

    def al_mostrar(self):
        """Para que cada módulo complete lo propio."""

    def leer(self):
        datos = {}
        for col, w in self.campos.items():
            if isinstance(w, list):
                sel = [rb for rb in w if rb.isChecked()]
                datos[col] = int(sel[0].property("opcion")) if sel else None
            elif isinstance(w, QCheckBox):
                datos[col] = w.isChecked()
            else:
                texto = w.toPlainText() if isinstance(w, QPlainTextEdit) else w.text()
                datos[col] = de_texto(texto, self.tipos[col])
        return datos

    # ---------- acciones ----------
    def puede(self, accion):
        p = self.permisos.get(accion)
        if p and not self.sesion.puede(p):
            mensaje(self, "No tiene permisos para esta operación.", True)
            return False
        return True

    def alta(self):
        if not self.puede("alta"):
            return
        self.agregando = True
        self.registro = dict(self.por_defecto)
        if self.autonumero:
            self.registro[self.pk] = db.uno(f"SELECT coalesce(max({self.pk}), 0) + 1 AS n FROM {self.tabla}")["n"]
        self.mostrar()
        primero = next((w for w in self.campos.values() if isinstance(w, (QLineEdit, QPlainTextEdit)) and w.isEnabled()), None)
        if primero:
            primero.setFocus()

    def validar(self, datos):
        """Devuelve un texto de error o None. Cada módulo lo redefine."""
        return None

    def grabar(self):
        try:
            datos = self.leer()
        except (ValueError, decimal.InvalidOperation):
            mensaje(self, "Hay un dato con formato incorrecto (fechas dd/mm/aaaa, números con punto).", True)
            return
        if not self.agregando and not self.registro:
            # Tabla vacía (o sin registro a la vista): lo escrito se graba como alta, aunque no
            # se haya apretado Alta antes. Antes se ignoraba sin avisar.
            if not self.puede("alta"):
                return
            self.agregando = True
            self.registro = dict(self.por_defecto)
            if self.autonumero and datos.get(self.pk) is None:
                self.registro[self.pk] = db.uno(f"SELECT coalesce(max({self.pk}), 0) + 1 AS n FROM {self.tabla}")["n"]
        if self.agregando:
            datos = {**self.por_defecto, **{k: v for k, v in self.registro.items() if k in self.tipos and k not in datos}, **datos}
        error = self.validar(datos)
        if error:
            mensaje(self, error, True)
            return
        try:
            if self.agregando:
                if not self.puede("alta"):
                    return
                serial = datos.get(self.pk) is None and db.uno(
                    "SELECT column_default AS d FROM information_schema.columns WHERE table_schema = 'gestor' "
                    "AND table_name = %s AND column_name = %s", (self.tabla, self.pk))["d"]
                if datos.get(self.pk) is None and not serial:
                    mensaje(self, "Falta el código.", True)
                    return
                for c in ("version", "modificado") + ((self.pk,) if serial else ()):
                    datos.pop(c, None)
                cols = [c for c in datos if c in self.tipos]
                sql = (f"INSERT INTO {self.tabla} ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))}) "
                       f"RETURNING {self.pk} AS k")
                for intento in range(5):
                    try:
                        clave = db.uno(sql, [datos[c] for c in cols])["k"]
                        break
                    except psycopg.errors.UniqueViolation:
                        # En red, otro puesto pudo tomar el mismo "último + 1": se toma el siguiente.
                        if not self.autonumero or intento == 4:
                            raise
                        datos[self.pk] = db.uno(f"SELECT coalesce(max({self.pk}), 0) + 1 AS n FROM {self.tabla}")["n"]
                self.refrescar_lista()
                self.ir_a(clave)
            else:
                if not self.registro or not self.puede("mod"):
                    return
                datos.setdefault(self.pk, self.registro.get(self.pk))
                if datos.get(self.pk) != self.registro.get(self.pk):
                    mensaje(self, "Se ha cambiado el código: no se graba.", True)
                    return
                sets = [c for c in datos if c != self.pk]
                cond, p = self._uno_solo(self.registro[self.pk])
                sql = f"UPDATE {self.tabla} SET {', '.join(f'{c} = %s' for c in sets)} WHERE {cond}"
                params = [datos[c] for c in sets] + list(p)
                if "version" in self.tipos:
                    sql += " AND version = %s"
                    params.append(self.registro["version"])
                if db.ejecutar(sql, params) == 0:
                    mensaje(self, "Otro usuario modificó este registro. Se recarga para que vea los cambios.", True)
                self.ir(self.pos)
            self.statusTip("Grabado.")
        except psycopg.errors.UniqueViolation:
            mensaje(self, "Ese código ya existe.", True)
        except psycopg.errors.ForeignKeyViolation:
            mensaje(self, "Hay un código que no existe en la tabla relacionada.", True)

    def borrar(self):
        if not self.registro or self.agregando or not self.puede("baja"):
            return
        if QMessageBox.question(self, TITULO, "¿Está seguro de borrar este registro?") != QMessageBox.Yes:
            return
        try:
            cond, p = self._uno_solo(self.registro[self.pk])
            db.ejecutar(f"DELETE FROM {self.tabla} WHERE {cond}", p)
        except psycopg.errors.ForeignKeyViolation:
            mensaje(self, "No se puede borrar: tiene registros asociados.", True)
            return
        pos = self.pos
        self.refrescar_lista()
        self.ir(min(pos, len(self.pks) - 1))

    def imprimir(self):
        import listados
        listados.imprimir_tabla(self)

    def buscar(self):
        if not self.busqueda:
            return
        columnas, orden = self.busqueda
        k = Buscar.elegir(self, "Buscar", self.tabla, self.pk, columnas, orden, self.filtro, self.params)
        if k is not None:
            self.ir_a(k)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(e)
