"""Etapa 4: pantalla ORDENES y sus ventanas (repuestos, cobros, detalle de seguros, control de
horas, recorrida, cambio de matrícula IMM, historial y comentarios del auto).

La lógica sale de ORDENES.SPR, REPU2.PRG / REPUESTO.PRG, COBROSS.PRG, ORDEN_S/H/RE.SPR,
CBIOMAT.SPR, CAMBIO.SPR, KA_HISTO.PRG y COMENTS.PRG.
"""
import datetime as dt
import decimal
from decimal import Decimal

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QHeaderView, QLabel, QLineEdit,
                               QMessageBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

import db
import pantalla
from ficha import TITULO, Buscar, Ficha, a_texto, de_texto, mensaje, tipos

# En GESTOR estas pantallas estaban limitadas a nombres de usuario fijos en el código
# (SUPERVISOR, THENET, TALLER). Ahora son permisos de cada usuario (pantalla Usuarios).
PERMISO_HORAS = "u_horas"            # Control de horas (ORDEN_H)
PERMISO_RECORRIDA = "u_recorrida"    # Recorrida en taller (ORDEN_RE)
PERMISO_COBROS = "u_cobros"          # Cobros ($$) y listado de órdenes al cobro

PUNTOS = "." * 50   # COMENTA por defecto al dar de alta
CERO = Decimal(0)


def num(v):
    return Decimal(v) if v is not None else CERO


def valor_hora(cia_seg, rubro, fecha=None):
    """Valor de la hora según compañía y renglón (VALID de mobra1..4 en ORDENES.SPR).
    rubro 2 = renglón de pintura; rubro 1 = los otros tres."""
    f = db.uno("SELECT valor FROM valor_hora WHERE rubro = %s AND cia_seg IS NOT DISTINCT FROM %s "
               "AND vigente_desde <= %s ORDER BY vigente_desde DESC LIMIT 1",
               (rubro, cia_seg, fecha or dt.date.today()))
    if f:
        return Decimal(f["valor"])
    if cia_seg:
        return Decimal(430)
    return Decimal(450 if rubro == 1 else 600)


def contexto_auto(trmat, clcod=None):
    """Valores de autos, modelo y cliente para los SAY ('autos.aucolor', 'clientes.clnom', ...)."""
    ctx = {}
    a = db.uno("SELECT * FROM autos WHERE aumat = %s", (trmat,)) if trmat else None
    if a:
        ctx.update({f"autos.{k}": v for k, v in a.items()})
        if a.get("aumodelo") is not None:
            t = db.uno("SELECT * FROM tbautos WHERE cod1 = %s", (a["aumodelo"],))
            if t:
                ctx.update({f"tbautos.{k}": v for k, v in t.items()})
        if a.get("aumarca") is not None and not ctx.get("tbautos.nom2"):
            m = db.uno("SELECT nom2 FROM marcas WHERE cod2 = %s", (a["aumarca"],))
            ctx["tbautos.nom2"] = (m or {}).get("nom2")
        clcod = clcod if clcod is not None else a.get("aucod")
    if clcod is not None:
        c = db.uno("SELECT * FROM clientes WHERE clcod = %s", (clcod,))
        if c:
            ctx.update({f"clientes.{k}": v for k, v in c.items()})
    return ctx


def usuario_en(sesion, permiso):
    return sesion.puede(permiso)


# ---------------------------------------------------------------- ventanas sobre la misma orden

class Subventana(QDialog):
    """Ventana que edita campos de la orden en memoria (como las SPR que trabajan sobre m.*).
    Lo editado se graba con el botón Graba de la orden, igual que en FoxPro."""

    def __init__(self, padre, nombre_ui, titulo, valores, horas=()):
        super().__init__(padre)
        self.setWindowTitle(f"{titulo} — {TITULO}")
        self.ui = pantalla.cargar(nombre_ui, self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.ui)
        self.setFixedSize(self.ui.size())
        self.tipos = tipos("ordenes")
        self.horas = set(horas)   # campos HHMM con PICTURE 99:99
        self.campos = {}
        for w in self.ui.findChildren(QWidget):
            n = w.objectName()
            col = n[:-2] if isinstance(w, QCheckBox) and n.endswith("_1") else n
            if isinstance(w, (QLineEdit, QCheckBox)) and col in self.tipos:
                self.campos[col] = w
        for col, w in self.campos.items():
            v = valores.get(col)
            if isinstance(w, QCheckBox):
                w.setChecked(bool(v))
            elif col in self.horas:
                w.setText(f"{int(v) // 100:02d}:{int(v) % 100:02d}" if v else "")
            else:
                w.setText(a_texto(v))

    def valores(self):
        out = {}
        for col, w in self.campos.items():
            if isinstance(w, QCheckBox):
                out[col] = w.isChecked()
            elif col in self.horas:
                t = w.text().replace(":", "").replace(".", "").strip()
                out[col] = int(t) if t.isdigit() else None
            else:
                out[col] = de_texto(w.text(), self.tipos[col])
        return out

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.accept()
        else:
            super().keyPressEvent(e)

    def closeEvent(self, e):
        self.setResult(QDialog.Accepted)
        super().closeEvent(e)


class Grilla(QDialog):
    """Reemplaza los BROWSE editables: F4 borra, F5 recupera, F6 agrega, Enter en la última
    columna pasa a la línea siguiente (y la crea si hace falta)."""

    def __init__(self, padre, titulo, columnas, filas, nueva=None):
        super().__init__(padre)
        self.setWindowTitle(titulo)
        self.columnas = columnas            # [(col, encabezado, tipo('t','n','d'), editable)]
        self.nueva = nueva or {}
        self.borradas = set()
        lay = QVBoxLayout(self)
        ayuda = QLabel("F4 = borra   F5 = recupera   F6 = agrega   Esc = termina")
        lay.addWidget(ayuda)
        self.t = QTableWidget(0, len(columnas))
        self.t.setHorizontalHeaderLabels([c[1] for c in columnas])
        self.t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.t.setSelectionBehavior(QAbstractItemView.SelectItems)
        lay.addWidget(self.t)
        self.datos = []
        for f in filas or [dict(self.nueva)]:
            self._agregar(f)
        self.t.itemChanged.connect(self._cambio)
        QShortcut(QKeySequence("F4"), self, activated=self.borrar)
        QShortcut(QKeySequence("F5"), self, activated=self.recuperar)
        QShortcut(QKeySequence("F6"), self, activated=lambda: self._agregar(dict(self.nueva), foco=True))
        self.resize(min(1100, 140 + 95 * len(columnas)), 420)

    def _agregar(self, fila, foco=False):
        self.t.blockSignals(True)
        i = self.t.rowCount()
        self.t.insertRow(i)
        self.datos.append(dict(fila))
        for j, (col, _, tipo, editable) in enumerate(self.columnas):
            it = QTableWidgetItem(a_texto(fila.get(col)))
            if tipo == "n":
                it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            if not editable:
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.t.setItem(i, j, it)
        self.t.blockSignals(False)
        if foco:
            self.t.setCurrentCell(i, 0)

    def _cambio(self, it):
        i, j = it.row(), it.column()
        col, _, tipo, _ = self.columnas[j]
        texto = it.text().strip()
        try:
            if tipo == "n":
                v = Decimal(texto.replace(",", ".")) if texto else None
            elif tipo == "d":
                v = de_texto(texto, ("date", None))
            else:
                v = texto.upper() if col in ("lo_grupo",) else texto
        except (ValueError, decimal.InvalidOperation):
            v = self.datos[i].get(col)
        self.datos[i][col] = v
        self.al_cambiar(i, col)

    def al_cambiar(self, i, col):
        pass

    def poner(self, i, col, v):
        self.datos[i][col] = v
        j = [c[0] for c in self.columnas].index(col)
        self.t.blockSignals(True)
        self.t.item(i, j).setText(a_texto(v))
        self.t.blockSignals(False)

    def borrar(self):
        i = self.t.currentRow()
        if i >= 0:
            self.borradas.add(i)
            for j in range(self.t.columnCount()):
                f = self.t.item(i, j).font()
                f.setStrikeOut(True)
                self.t.item(i, j).setFont(f)

    def recuperar(self):
        i = self.t.currentRow()
        if i in self.borradas:
            self.borradas.discard(i)
            for j in range(self.t.columnCount()):
                f = self.t.item(i, j).font()
                f.setStrikeOut(False)
                self.t.item(i, j).setFont(f)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and self.t.currentColumn() == self.t.columnCount() - 1:
            i = self.t.currentRow()
            if i == self.t.rowCount() - 1:
                self._agregar(dict(self.nueva))
            self.t.setCurrentCell(i + 1, 0)
        elif e.key() == Qt.Key_Escape:
            self.accept()
        else:
            super().keyPressEvent(e)

    def filas(self):
        return [f for i, f in enumerate(self.datos) if i not in self.borradas]


class Repuestos(Grilla):
    """REPU2.PRG (usuarios con UO_REC 1 o 2) y REPUESTO.PRG (UO_REC 3, con precios y descuentos)."""

    def __init__(self, padre, ca_numero, completo):
        cols = [("lo_tas", "tas", "t", True), ("lo_grupo", "gr", "t", True), ("pr_nombre", "proveedor", "t", True),
                ("st_nombre", "repuesto", "t", True)]
        if completo:
            cols += [("lo_precio", "precio", "n", True), ("lo_dto1", "dto", "n", True), ("lo_dto2", "dto", "n", True),
                     ("lo_dto3", "dto", "n", True), ("lo_costo", "costo", "n", False)]
        cols += [("campo1", "pte", "t", True), ("fecha", "recibido", "d", True), ("sugerido", "pcio.Suger", "n", True),
                 ("lo_venta", "venta", "n", True)]
        filas = db.consulta("SELECT * FROM linord WHERE ca_numero = %s ORDER BY renglon, id", (ca_numero,))
        titulo = f"O/R: {ca_numero}   prim=_  ampl=*   grupo A=ch. B=pin. C=mec.   F2 = proveedor"
        super().__init__(padre, titulo, cols, filas, nueva={"ca_numero": ca_numero} if completo
                         else {"ca_numero": ca_numero, "campo1": "X"})
        self.ca_numero = ca_numero
        QShortcut(QKeySequence("F2"), self, activated=self.proveedor)

    def proveedor(self):
        # B_ACRE.PRG: elige el acreedor y copia código y nombre
        k = Buscar.elegir(self, "Proveedores", "acreeds", "pr_codigo",
                          [("pr_codigo", "Código"), ("pr_nombre", "Nombre")], "pr_nombre")
        i = self.t.currentRow()
        if k is not None and i >= 0:
            p = db.uno("SELECT pr_codigo, pr_nombre FROM acreeds WHERE pr_codigo = %s", (k,))
            self.datos[i]["pr_codigo"] = str(p["pr_codigo"])
            self.poner(i, "pr_nombre", p["pr_nombre"])

    def al_cambiar(self, i, col):
        # DESCTA: costo = precio con los tres descuentos en cascada
        if col in ("lo_precio", "lo_dto1", "lo_dto2", "lo_dto3"):
            f = self.datos[i]
            c = num(f.get("lo_precio"))
            for d in ("lo_dto1", "lo_dto2", "lo_dto3"):
                c *= 1 - num(f.get(d)) / 100
            self.poner(i, "lo_costo", c.quantize(Decimal("0.01")))

    def guardar(self):
        """Reemplaza las líneas de la orden; devuelve el total de venta (m.reptos)."""
        filas = [f for f in self.filas() if (f.get("st_nombre") or "").strip() or (f.get("pr_nombre") or "").strip()]
        cols = [c for c in tipos("linord") if c not in ("id",)]
        con = db.conexion()
        with con.transaction(), con.cursor() as cur:
            cur.execute("DELETE FROM linord WHERE ca_numero = %s", (self.ca_numero,))
            for n, f in enumerate(filas, start=1):
                f = {**f, "ca_numero": self.ca_numero, "renglon": n}
                cur.execute(f"INSERT INTO linord ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))})",
                            [f.get(c) for c in cols])
        return sum((num(f.get("lo_venta")) for f in filas), CERO)


class Cobros(Grilla):
    def __init__(self, padre, ca_numero):
        filas = db.consulta("SELECT * FROM cobros WHERE ca_numero = %s ORDER BY ca_fecha, id", (ca_numero,))
        super().__init__(padre, f"Cobros de la orden {ca_numero}",
                         [("ca_fecha", "fecha", "d", True), ("ca_monto", "monto", "n", True)], filas,
                         nueva={"ca_numero": ca_numero})
        self.ca_numero = ca_numero
        self.resize(320, 300)

    def guardar(self):
        filas = [f for f in self.filas() if num(f.get("ca_monto")) != 0]
        cols = [c for c in tipos("cobros") if c != "id"]
        con = db.conexion()
        with con.transaction(), con.cursor() as cur:
            cur.execute("DELETE FROM cobros WHERE ca_numero = %s", (self.ca_numero,))
            for f in filas:
                f = {**f, "ca_numero": self.ca_numero}
                cur.execute(f"INSERT INTO cobros ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))})",
                            [f.get(c) for c in cols])


class CambioIMM(QDialog):
    """CBIOMAT.SPR: consulta de la tabla de la IMM de matrículas viejas y nuevas."""

    def __init__(self, padre):
        super().__init__(padre)
        self.setWindowTitle(f"Matrículas IMM — {TITULO}")
        self.ui = pantalla.cargar("cbiomat", self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.ui)
        self.setFixedSize(self.ui.size())
        self.vieja, self.nueva = pantalla.hijo(self.ui, "xvieja"), pantalla.hijo(self.ui, "xnueva")
        pantalla.hijo(self.ui, "main1_1").clicked.connect(lambda: self.buscar("mat_vie", self.vieja, "mat_nue", self.nueva))
        pantalla.hijo(self.ui, "main2_1").clicked.connect(lambda: self.buscar("mat_nue", self.nueva, "mat_vie", self.vieja))
        pantalla.hijo(self.ui, "mainv_1").clicked.connect(lambda: self.lista("mat_vie", self.vieja))
        pantalla.hijo(self.ui, "mainn_1").clicked.connect(lambda: self.lista("mat_nue", self.nueva))
        pantalla.hijo(self.ui, "main_1").clicked.connect(self.accept)

    def buscar(self, col, origen, otra, destino):
        v = origen.text().strip().upper()
        origen.setText(v)
        f = db.uno(f"SELECT {otra} AS x FROM cbiomat WHERE {col} = %s LIMIT 1", (v,))
        if f:
            destino.setText(f["x"] or "")
        else:
            destino.clear()
            mensaje(self, "No se encontró en la base de datos de la IMM.", True)

    def lista(self, col, campo):
        k = Buscar.elegir(self, "Matrículas IMM", "cbiomat", col,
                          [("mat_vie", "Vieja"), ("mat_nue", "Nueva"), ("padron", "Padrón")], col,
                          texto=campo.text().strip())
        if k:
            campo.setText(k)


# ---------------------------------------------------------------- ficha de órdenes

class FichaOrdenes(Ficha):
    CIA_VACIA = "(particular)"
    extra, _ctx_clave, _ctx = {}, None, {}

    def __init__(self, padre, sesion, ca_numero=None, matricula=None):
        hoy = dt.date.today()
        super().__init__(padre, sesion, "ordenes", "ordenes", "ca_numero", "ca_numero", "Órdenes",
                         por_defecto={"status_s": 1, "orig": 2, "ca_fecha": hoy, "trfecrec": hoy, "trfecent": hoy,
                                      "m_deduc": 1},
                         permisos={"alta": "uo_alt", "mod": "uo_mod", "baja": "uo_bor"},
                         busqueda=([("ca_fecha", "Fecha"), ("ca_numero", "Número"), ("trmat", "Matrícula")],
                                   "ca_numero DESC"))
        self.extra = {}   # lo editado en las ventanas auxiliares y los totales recalculados
        self._ctx_clave, self._ctx = None, {}
        u = self.ui
        # Compañías: el índice del desplegable es el código (0 = sin compañía)
        self.cia = pantalla.hijo(u, "cia_seg")
        self.cia.clear()
        self.cia.addItem(self.CIA_VACIA, None)
        for f in db.consulta("SELECT cia_seg, coalesce(abrev, nombre) AS n FROM cia_seg ORDER BY cia_seg"):
            self.cia.addItem(f"{f['cia_seg']:>2}  {f['n']}", f["cia_seg"])
        # Campos de pantalla que no son columnas
        self.kmat = pantalla.hijo(u, "kmat")
        self.kmat.setEnabled(True)
        self.kmat.setToolTip("Número de orden + Enter")
        self.kmat.returnPressed.connect(self.ir_numero)
        self.xhorent = pantalla.hijo(u, "xhorent")
        self.xhorent.setEnabled(True)
        self.xhorent.setToolTip("Hora de entrega prometida (hh.mm)")
        # Validaciones (VALID de FoxPro)
        c = self.campos
        c["trmat"].editingFinished.connect(self.validar_matricula)
        c["trkms"].editingFinished.connect(lambda: self._poner_fecha_desde_recepcion())
        for i in (1, 2, 3, 4):
            c[f"phoras{i}"].editingFinished.connect(lambda i=i: self.cambio_phoras(i))
            c[f"mobra{i}"].editingFinished.connect(lambda i=i: self.cambio_mobra(i))
        c["cant2"].editingFinished.connect(lambda: self.cambio_phoras(2))
        c["cumplida"].editingFinished.connect(self.validar_cumplida)
        # Botones
        self.boton("repp_1", self.repuestos)
        self.boton("immi_1", lambda: CambioIMM(self).exec())
        self.boton("immi_1_2", self.cobros)
        self.boton("bsin_1", self.por_siniestro)
        self.boton("rein_btn_1", self.reingreso)
        self.boton("xmain_1", self.detalle_seguros)
        self.boton("xmain_1_2", self.control_horas)
        self.boton("xmain_1_3", self.recorrida)
        for b in ("xhr_1", "xhr_2", "xhr_3", "hr_1", "hr_1_2", "hr_1_3", "xhr_1_2", "extr_btn_1"):
            self.boton(b, lambda _=False, b=b: self.reporte(b))
        self.tecla("F2", self.ordenes_por_matricula)
        self.tecla("F4", self.elegir_auto, c["trmat"])
        if ca_numero is not None and self.ir_a(ca_numero):
            pass
        elif matricula:
            self.ordenes_por_matricula(matricula)
        else:
            self.ir(len(self.pks) - 1)   # la última orden

    # ---------- mostrar / leer ----------
    def contexto(self, r):
        clave = (r.get("trmat"), r.get("clcod"))
        if clave != self._ctx_clave:
            self._ctx_clave, self._ctx = clave, contexto_auto(*clave)
        return self._ctx

    def mostrar(self):
        self.extra = {}
        if not hasattr(self, "cia"):     # primera llamada, desde Ficha.__init__
            return super().mostrar()
        r = self.registro
        i = self.cia.findData(r.get("cia_seg")) if r.get("cia_seg") is not None else 0
        self.cia.setCurrentIndex(max(i, 0))
        h = (r.get("trhorent") or "").strip()
        self.xhorent.setText(h if h not in ("", "0.00") else "")
        super().mostrar()

    def leer(self):
        d = super().leer()
        if not hasattr(self, "cia"):
            return d
        d["cia_seg"] = self.cia.currentData()
        h = self.xhorent.text().strip().replace(":", ".")
        try:
            d["trhorent"] = f"{float(h):5.2f}" if h else None
        except ValueError:
            raise ValueError("hora")
        d.update(self.extra)
        return d

    def reporte(self, boton):
        """Hojas de ruta y reportes de la orden (HR_*.PRG)."""
        if self.agregando or self.registro.get("ca_numero") is None:
            mensaje(self, "Grabe la orden antes de imprimirla.")
            return
        import listados
        listados.reporte_orden(self, boton, {**self._actual(), **self.extra})

    def _actual(self):
        """Registro con lo que hay en pantalla (sin grabar)."""
        try:
            return {**self.registro, **self.leer()}
        except (ValueError, decimal.InvalidOperation):
            return dict(self.registro)

    def _poner(self, col, v):
        self.extra[col] = v
        w = self.campos.get(col)
        if isinstance(w, QLineEdit):
            w.setText(a_texto(v))
        self.refrescar_says(self._actual())

    # ---------- VALID ----------
    def ir_numero(self):
        t = self.kmat.text().strip()
        self.kmat.clear()
        if t.isdigit() and not self.ir_a(int(t)):
            mensaje(self, f"No está la orden {t}.", True)

    def validar_matricula(self):
        w = self.campos["trmat"]
        mat = w.text().strip().upper()
        w.setText(mat)
        if not mat:
            return
        a = db.uno("SELECT aucod FROM autos WHERE aumat = %s", (mat,))
        if a:
            self._poner("clcod", a["aucod"])
        else:
            mensaje(self, "MATRICULA NO ESTA", True)
            w.setFocus()

    def elegir_auto(self):
        from modulos import buscar_auto
        k = buscar_auto(self)
        if k:
            self.campos["trmat"].setText(k)
            self.validar_matricula()

    def _poner_fecha_desde_recepcion(self):
        r = self._actual()
        if r.get("trfecrec"):
            self._poner("ca_fecha", r["trfecrec"])

    def _num(self, col):
        try:
            return num(de_texto(self.campos[col].text(), self.tipos[col]))
        except (ValueError, decimal.InvalidOperation):
            return CERO

    def _totales(self):
        self._poner("phorast", sum((self._num(f"phoras{i}") for i in (1, 2, 3, 4)), CERO))
        self._poner("horast", sum((self._num(f"horas{i}") for i in (1, 2, 3, 4)), CERO))
        self._poner("mobra", sum((self._num(f"mobra{i}") for i in (1, 2, 3, 4)), CERO))

    def cambio_phoras(self, i):
        # Las horas de producción toman las horas presupuestadas del renglón
        self._poner(f"horas{i}", self._num(f"phoras{i}"))
        self._totales()

    def cambio_mobra(self, i):
        # Horas = mano de obra / valor hora de la compañía (renglón 2 = pintura tiene su propio valor)
        r = self._actual()
        valor = valor_hora(self.cia.currentData(), 2 if i == 2 else 1, r.get("ca_fecha"))
        self._poner(f"horas{i}", (self._num(f"mobra{i}") / valor).quantize(Decimal("0.01")))
        self._totales()

    def validar_cumplida(self):
        r = self._actual()
        c = r.get("cumplida")
        if c and c < dt.date.today() and c != r.get("trfecrec"):
            mensaje(self, "FECHA INCORRECTA", True)
            self.campos["cumplida"].setText(a_texto(r.get("cumplids")))
            return
        if c and r.get("orig") == 1:
            mensaje(self, "RECUERDE LIQUIDAR LA ORDEN A ADMINISTRACION")

    def reingreso(self):
        self._poner("ca_fecha", dt.date.today())

    # ---------- ventanas ----------
    def _sub(self, nombre_ui, titulo, horas=()):
        s = Subventana(self, nombre_ui, titulo, self._actual(), horas)
        return s

    def detalle_seguros(self):
        if self._actual().get("orig") != 2:
            mensaje(self, "El detalle de seguros es solo para órdenes de seguros.")
            return
        s = self._sub("orden_s", "Detalle de órdenes de seguros", horas=("s_hora1", "s_hora2", "s_hora3", "s_hora4"))
        b = pantalla.hijo(s.ui, "main_1")
        if b is not None:   # tilde: m_sinies = mano de obra + repuestos
            b.clicked.connect(lambda: self.extra.__setitem__("m_sinies",
                                                             num(self._actual().get("mobra")) + num(self._actual().get("reptos"))))
        s.exec()
        self.extra.update(s.valores())

    def control_horas(self):
        if not usuario_en(self.sesion, PERMISO_HORAS):
            mensaje(self, "USUARIO NO AUTORIZADO", True)
            return
        s = self._sub("orden_h", "Control horas siniestros")
        s.exec()
        self.extra.update(s.valores())

    def recorrida(self):
        if not usuario_en(self.sesion, PERMISO_RECORRIDA):
            mensaje(self, "USUARIO NO AUTORIZADO", True)
            return
        s = self._sub("orden_re", "Recorrida en taller")
        s.exec()
        self.extra.update(s.valores())

    def _orden_grabada(self):
        if self.agregando or self.registro.get("ca_numero") is None:
            mensaje(self, "Primero grabe la orden.", True)
            return False
        return True

    def repuestos(self):
        if not self._orden_grabada():
            return
        if not self.sesion.puede("uo_rep"):
            mensaje(self, "No tiene permisos para esta operación.", True)
            return
        nivel = self.sesion.permisos.get("uo_rec") or 0
        if nivel not in (1, 2, 3):
            mensaje(self, "Su usuario no tiene asignado el tipo de pantalla de repuestos (UO_REC).", True)
            return
        g = Repuestos(self, self.registro["ca_numero"], completo=(nivel == 3))
        g.exec()
        total = g.guardar()
        self._poner("reptos", total)
        self._poner("importe", num(self._actual().get("mobra")) + total)

    def cobros(self):
        if not self._orden_grabada():
            return
        if not usuario_en(self.sesion, PERMISO_COBROS):
            return   # en GESTOR la ventana simplemente no se abría
        g = Cobros(self, self.registro["ca_numero"])
        g.exec()
        g.guardar()

    # ---------- búsquedas ----------
    def ordenes_por_matricula(self, texto=None):
        # F_ORDEN.PRG: órdenes cuya matrícula contiene el texto (historial del auto)
        if texto is None:
            texto = self.campos["trmat"].text().strip()
        k = Buscar.elegir(self, "Órdenes por matrícula", "ordenes", "ca_numero",
                          [("trmat", "Matrícula"), ("ca_fecha", "Fecha"), ("ca_numero", "Número")],
                          "ca_fecha DESC, ca_numero DESC", texto=texto)
        if k is not None:
            self.ir_a(k)

    def por_siniestro(self):
        # FSIN.PRG
        k = Buscar.elegir(self, "Órdenes por siniestro", "ordenes", "ca_numero",
                          [("sniestro", "Siniestro"), ("ca_fecha", "Fecha"), ("ca_numero", "Número"),
                           ("trmat", "Matrícula"), ("cia_seg", "Cía")], "ca_fecha DESC", "sniestro IS NOT NULL")
        if k is not None:
            self.ir_a(k)

    # ---------- grabar / borrar ----------
    def validar(self, datos):
        if not datos.get("trmat"):
            return "Falta la matrícula (F4 para buscar)."
        a = db.uno("SELECT aucod FROM autos WHERE aumat = %s", (datos["trmat"],))
        if not a:
            return "MATRICULA NO ESTA (F4 para buscar)."
        if self.agregando or datos.get("clcod") is None:
            datos["clcod"] = a["aucod"]
        if (datos.get("m_deduc") or 0) < 1:
            datos["m_deduc"] = 1
        if self.agregando:
            ahora = dt.datetime.now()
            datos.update(ing_date=ahora.date(), ing_time=ahora.strftime("%H:%M:%S"))
            datos["comenta"] = datos.get("comenta") or PUNTOS
            datos["ca_numero"] = None   # el número lo da la secuencia de la base (seguro con varios usuarios)
        return None

    def alta(self):
        super().alta()
        self.registro["ca_numero"] = None
        self.campos["ca_numero"].setText("")
        self.campos["ca_numero"].setPlaceholderText("nueva")
        self.campos["trmat"].setFocus()

    def borrar(self):
        # En GESTOR solo se podían borrar órdenes de seguros (ORIG = 2)
        if not self.registro or self.agregando or not self.puede("baja"):
            return
        if self.registro.get("orig") != 2:
            mensaje(self, "Solo se pueden borrar órdenes de seguros.", True)
            return
        n = self.registro["ca_numero"]
        if QMessageBox.question(self, TITULO, f"¿Está seguro de borrar la orden {n} con sus repuestos y cobros?") \
                != QMessageBox.Yes:
            return
        con = db.conexion()
        with con.transaction(), con.cursor() as cur:
            cur.execute("DELETE FROM linord WHERE ca_numero = %s", (n,))
            cur.execute("DELETE FROM cobros WHERE ca_numero = %s", (n,))
            cur.execute("DELETE FROM ordenes WHERE ca_numero = %s", (n,))
        pos = self.pos
        self.refrescar_lista()
        self.ir(min(pos, len(self.pks) - 1))


# ---------------------------------------------------------------- desde la ficha de Autos

def historial(padre, aumat):
    """KA_HISTO.PRG: ventana con las órdenes del auto y sus observaciones."""
    d = QDialog(padre)
    d.setWindowTitle(f"Órdenes de este auto — {TITULO}")
    ui = pantalla.cargar("ventana", d)
    lay = QVBoxLayout(d)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.addWidget(ui)
    d.setFixedSize(ui.size())
    ctx = contexto_auto(aumat)
    ctx["vtitulo1"] = " recep          km           recibido          entregado        servicio "
    for w in ui.findChildren(QLabel):
        e = (w.property("expr") or "").strip().lower()
        if e:
            w.setText(a_texto(ctx.get(e)))
    fv = pantalla.hijo(ui, "autos_aufecvta")
    if fv is not None:
        fv.setText(a_texto(ctx.get("autos.aufecvta")))
        fv.setReadOnly(True)
    texto = []
    for o in db.consulta("SELECT * FROM ordenes WHERE trmat = %s ORDER BY ca_fecha, ca_numero", (aumat,)):
        texto.append(f" ({o['operador'] or ''})  {o['ca_numero']:>6} {a_texto(o['trkms']):>6}       "
                     f"{a_texto(o['trfecrec'])} - {(o['trhorrec'] or '').strip()}hs     "
                     f"{a_texto(o['trfecent'])} - {(o['trhorent'] or '').strip()}hs    {a_texto(o['servicio'])}\n\n"
                     f"      {o['observa'] or ''}\n{'_' * 70}\n")
    if not texto:
        mensaje(padre, "No hay órdenes que listar.")
        return
    campo = pantalla.hijo(ui, "ventana_campo")
    campo.setPlainText("".join(texto))
    campo.setReadOnly(True)
    d.exec()


def cambiar_matricula(padre, aumat):
    """CAMBIO.SPR: cambia la matrícula del auto; la vieja queda en AUMAT1 y las órdenes la siguen."""
    d = QDialog(padre)
    d.setWindowTitle(f"Cambio de matrícula — {TITULO}")
    ui = pantalla.cargar("cambio", d)
    lay = QVBoxLayout(d)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.addWidget(ui)
    d.setFixedSize(ui.size())
    campo = pantalla.hijo(ui, "xxmat")
    resultado = {}

    def ok():
        nueva = campo.text().strip().upper()
        if not nueva or nueva == aumat:
            d.reject()
            return
        if db.uno("SELECT 1 AS x FROM autos WHERE aumat = %s", (nueva,)):
            mensaje(d, "YA EXISTE OTRO COCHE CON ESA MATRICULA", True)
            return
        # Las órdenes y comentarios siguen al auto por la clave foránea con ON UPDATE CASCADE
        db.ejecutar("UPDATE autos SET aumat1 = aumat, aumat = %s WHERE aumat = %s", (nueva, aumat))
        db.ejecutar("UPDATE coments SET trmat = %s WHERE trmat = %s", (nueva, aumat))
        resultado["nueva"] = nueva
        d.accept()

    pantalla.hijo(ui, "main_1").clicked.connect(ok)
    pantalla.hijo(ui, "main_1_2").clicked.connect(d.reject)
    campo.returnPressed.connect(ok)
    d.exec()
    return resultado.get("nueva")


def comentarios(padre, sesion, aumat):
    """COMENTS.PRG: comentarios del auto (ORIG = 8)."""
    ahora = dt.datetime.now()
    f = Ficha(padre, sesion, "coments", "coments", "id", "ca_fecha, id", "Comentarios del auto",
              filtro="trmat = %s AND orig = 8", params=(aumat,),
              por_defecto={"orig": 8, "trmat": aumat, "ca_fecha": ahora.date(), "ing_date": ahora.date(),
                           "ing_time": ahora.strftime("%H:%M:%S")},
              busqueda=([("ca_fecha", "Fecha"), ("observa", "Comentario")], "ca_fecha"))
    f.contexto = lambda r: contexto_auto(aumat)
    if not f.pks:
        f.alta()
    else:
        f.mostrar()
    f.exec()
