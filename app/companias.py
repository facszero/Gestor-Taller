"""Mantenedor de compañías de seguro y de sus valores hora (pedido de Fernando, 2026-12-04).

Usa la pantalla CIA_SEG original (código, abreviatura y nombre) y le agrega abajo la tabla de
valores hora de la compañía. Cada valor rige desde su fecha: una orden toma el último valor con
«vigente desde» igual o anterior a la fecha del cálculo, así que un aumento se carga como una fila
nueva y las órdenes viejas no cambian. Los valores de los particulares (órdenes sin compañía) se
editan con el botón «Particulares».
"""
import datetime as dt
from decimal import Decimal, InvalidOperation

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

import db
from ficha import TITULO, Ficha, a_texto, de_texto, mensaje

RUBROS = [(1, "Mano de obra"), (2, "Pintura")]
PERMISO = "uh_per"   # cambian solo los que administran (los demás ven los valores)


class TablaValores(QWidget):
    """Grilla de valores hora de una compañía (o de los particulares si cia es None)."""

    def __init__(self, padre=None, editable=True):
        super().__init__(padre)
        self.editable = editable
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 4, 8, 6)
        cab = QHBoxLayout()
        titulo = QLabel("VALORES HORA")
        titulo.setStyleSheet("font: bold 9pt 'Arial';")
        self.vigentes = QLabel()
        self.vigentes.setStyleSheet("font: 8pt 'Arial';")
        cab.addWidget(titulo)
        cab.addStretch(1)
        cab.addWidget(self.vigentes)
        lay.addLayout(cab)
        self.grilla = QTableWidget(0, 3)
        self.grilla.setHorizontalHeaderLabels(["Vigente desde", "Rubro", "Valor hora"])
        self.grilla.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.grilla.verticalHeader().setVisible(False)
        self.grilla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.grilla.setMinimumHeight(130)
        if not editable:
            self.grilla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        lay.addWidget(self.grilla)
        botones = QHBoxLayout()
        self.b_agregar = QPushButton("Agregar valor (F6)")
        self.b_borrar = QPushButton("Quitar valor (F4)")
        self.b_agregar.clicked.connect(lambda: self.agregar())
        self.b_borrar.clicked.connect(self.quitar)
        for b in (self.b_agregar, self.b_borrar):
            b.setEnabled(editable)
            botones.addWidget(b)
        botones.addStretch(1)
        lay.addLayout(botones)
        self.cia = None

    def keyPressEvent(self, e):
        if self.editable and e.key() == Qt.Key_F6:
            self.agregar()
        elif self.editable and e.key() == Qt.Key_F4:
            self.quitar()
        else:
            super().keyPressEvent(e)

    # ---- filas
    def _fila(self, fecha, rubro, valor):
        i = self.grilla.rowCount()
        self.grilla.insertRow(i)
        self.grilla.setItem(i, 0, QTableWidgetItem(a_texto(fecha)))
        combo = QComboBox()
        for n, t in RUBROS:
            combo.addItem(t, n)
        combo.setCurrentIndex(max(0, combo.findData(rubro)))
        combo.setEnabled(self.editable)
        self.grilla.setCellWidget(i, 1, combo)
        it = QTableWidgetItem(a_texto(valor))
        it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.grilla.setItem(i, 2, it)
        return i

    def agregar(self, rubro=1):
        i = self._fila(dt.date.today(), rubro, "")
        self.grilla.setCurrentCell(i, 2)
        self.grilla.editItem(self.grilla.item(i, 2))

    def quitar(self):
        i = self.grilla.currentRow()
        if i >= 0:
            self.grilla.removeRow(i)

    # ---- base
    def cargar(self, cia):
        self.cia = cia
        self.grilla.setRowCount(0)
        for r in db.consulta("SELECT * FROM valor_hora WHERE cia_seg IS NOT DISTINCT FROM %s "
                             "ORDER BY vigente_desde DESC, rubro", (cia,)):
            self._fila(r["vigente_desde"], r["rubro"], r["valor"])
        self.mostrar_vigentes()

    def mostrar_vigentes(self):
        import ordenes
        hoy = [f"{t}: $ {ordenes.valor_hora(self.cia, n)}" for n, t in RUBROS]
        self.vigentes.setText("Hoy rigen  " + "  ·  ".join(hoy))

    def leer(self):
        """Devuelve [(fecha, rubro, valor)] o lanza ValueError con un texto para el usuario."""
        filas, vistos = [], set()
        for i in range(self.grilla.rowCount()):
            t_fecha = (self.grilla.item(i, 0).text() if self.grilla.item(i, 0) else "").strip()
            t_valor = (self.grilla.item(i, 2).text() if self.grilla.item(i, 2) else "").strip()
            if not t_fecha and not t_valor:
                continue
            try:
                fecha = de_texto(t_fecha, ("date", None))
            except (ValueError, TypeError):
                raise ValueError(f"Fila {i + 1}: la fecha debe ser dd/mm/aaaa.")
            try:
                valor = Decimal(t_valor.replace(",", "."))
            except InvalidOperation:
                raise ValueError(f"Fila {i + 1}: el valor hora debe ser un número.")
            if fecha is None or valor <= 0:
                raise ValueError(f"Fila {i + 1}: falta la fecha o el valor.")
            rubro = self.grilla.cellWidget(i, 1).currentData()
            if (fecha, rubro) in vistos:
                raise ValueError(f"Fila {i + 1}: hay dos valores de {dict(RUBROS)[rubro]} desde la misma fecha.")
            vistos.add((fecha, rubro))
            filas.append((fecha, rubro, valor))
        return filas

    def guardar(self, cia):
        filas = self.leer()
        with db.conexion().transaction():
            with db.conexion().cursor() as cur:
                cur.execute("DELETE FROM valor_hora WHERE cia_seg IS NOT DISTINCT FROM %s", (cia,))
                for fecha, rubro, valor in filas:
                    cur.execute("INSERT INTO valor_hora (cia_seg, rubro, vigente_desde, valor) VALUES (%s, %s, %s, %s)",
                                (cia, rubro, fecha, valor))
        self.cargar(cia)


class FichaCompanias(Ficha):
    def __init__(self, padre, sesion):
        self._editable = sesion.puede(PERMISO)
        super().__init__(padre, sesion, "cia_seg", "cia_seg", "cia_seg", "cia_seg", "Compañías de seguro",
                         autonumero=True, permisos={"alta": PERMISO, "mod": PERMISO, "baja": PERMISO},
                         busqueda=([("cia_seg", "Código"), ("abrev", "Abrev."), ("nombre", "Nombre")], "nombre"))
        self.boton("main_1", self.buscar)          # «lista»
        self.boton("loc_btn_1", self.buscar)       # «busca»
        # Debajo de la pantalla original: valores hora y botón de particulares
        lay = self.layout()
        self.valores = TablaValores(self, self._editable)
        lay.addWidget(self.valores)
        b = QPushButton("Valores hora de particulares (órdenes sin compañía)…")
        b.clicked.connect(lambda: valores_particulares(self, self.sesion))
        fila = QHBoxLayout()
        fila.setContentsMargins(8, 0, 8, 8)
        fila.addWidget(b)
        fila.addStretch(1)
        lay.addLayout(fila)
        self.setFixedSize(self.ui.width(), self.ui.height() + 250)
        self.al_mostrar()

    def _vincular(self):
        # En la pantalla el nombre se llama CIA_NOMBRE; en la base, nombre
        w = self.ui.findChild(QLineEdit, "cia_nombre")
        if w is not None:
            w.setObjectName("nombre")
        super()._vincular()

    def al_mostrar(self):
        if hasattr(self, "valores"):
            if self.agregando or not self.registro:
                self.valores.cia = None
                self.valores.grilla.setRowCount(0)
                self.valores.vigentes.setText("")
            else:
                self.valores.cargar(self.registro["cia_seg"])

    def validar(self, datos):
        if not (datos.get("nombre") or "").strip():
            return "Falta el nombre de la compañía."
        if not (datos.get("abrev") or "").strip():
            datos["abrev"] = datos["nombre"].strip()[:10]
        try:
            self._valores = self.valores.leer()
        except ValueError as e:
            return str(e)
        return None

    def grabar(self):
        """Graba la compañía y, si se grabó, sus valores hora (leídos de la grilla en validar)."""
        if not self.puede("alta" if self.agregando else "mod"):
            return
        self._valores = None
        super().grabar()
        if self._valores is None or self.agregando or self.registro.get("cia_seg") is None:
            return   # no pasó la validación o no se pudo grabar (el aviso ya se mostró)
        self._guardar_valores(self.registro["cia_seg"], self._valores)

    def _guardar_valores(self, cia, filas):
        with db.conexion().transaction():
            with db.conexion().cursor() as cur:
                cur.execute("DELETE FROM valor_hora WHERE cia_seg = %s", (cia,))
                for fecha, rubro, valor in filas:
                    cur.execute("INSERT INTO valor_hora (cia_seg, rubro, vigente_desde, valor) VALUES (%s, %s, %s, %s)",
                                (cia, rubro, fecha, valor))
        self.valores.cargar(cia)

    def borrar(self):
        cia = self.registro.get("cia_seg")
        if cia is not None and db.uno("SELECT 1 AS x FROM ordenes WHERE cia_seg = %s LIMIT 1", (cia,)):
            mensaje(self, "No se puede borrar: hay órdenes de esta compañía.", True)
            return
        if cia is not None and self.puede("baja"):
            db.ejecutar("DELETE FROM valor_hora WHERE cia_seg = %s", (cia,))
        super().borrar()


def valores_particulares(padre, sesion):
    editable = sesion.puede(PERMISO)
    d = QDialog(padre)
    d.setWindowTitle(f"Valores hora de particulares — {TITULO}")
    lay = QVBoxLayout(d)
    t = TablaValores(d, editable)
    t.cargar(None)
    lay.addWidget(t)
    fila = QHBoxLayout()
    fila.addStretch(1)
    graba = QPushButton("Graba")
    salir = QPushButton("Salida")
    graba.setEnabled(editable)
    fila.addWidget(graba)
    fila.addWidget(salir)
    lay.addLayout(fila)

    def grabar():
        try:
            t.guardar(None)
            mensaje(d, "Valores grabados.")
        except ValueError as e:
            mensaje(d, str(e), True)
    graba.clicked.connect(grabar)
    salir.clicked.connect(d.reject)
    d.resize(460, 300)
    d.exec()


def abrir(padre, sesion):
    FichaCompanias(padre, sesion).exec()
