"""Motor de reportes: dibuja los .FRX originales de GESTOR (convertidos a JSON en app/reportes)
con los datos que arma cada listado. Reemplaza REPORT FORM ... PREVIEW / TO PRINTER.

    r = Reporte("hr_cons")
    r.vista_previa(padre, filas, variables={"xtipo": 1})     # o r.imprimir(...) / r.pdf(...)

Cada fila es un dict; las claves pueden ser 'campo' o 'alias.campo' (las expresiones del
reporte resuelven ORDENES.TRMAT, TRMAT o m.TRMAT contra la fila y las variables).
"""
import json
import os

from PySide6.QtCore import QMarginsF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen, QPixmap
from PySide6.QtPrintSupport import QPrintDialog, QPrinter, QPrintPreviewDialog

import foxexpr

BASE = os.path.dirname(os.path.abspath(__file__))
PAPEL = {1: QPageSize.Letter, 5: QPageSize.Legal, 9: QPageSize.A4}
MARGEN = 0.25   # pulgadas; FoxPro imprimía desde el borde imprimible


def _numero(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


class _Acum:
    """Totales de campos y variables (TOTALTYPE: 1 cuenta, 2 suma, 3 promedio, 4 mínimo, 5 máximo)."""

    def __init__(self, tipo, inicial=None):
        self.tipo, self.inicial = tipo, inicial
        self.reiniciar()

    def reiniciar(self):
        self.n, self.suma, self.valor = 0, 0.0, self.inicial

    def agregar(self, v):
        self.n += 1
        if self.tipo == 1:
            self.valor = self.n
        elif self.tipo == 2:
            self.suma += _numero(v)
            self.valor = self.suma
        elif self.tipo == 3:
            self.suma += _numero(v)
            self.valor = self.suma / self.n
        elif self.tipo == 4:
            self.valor = v if self.valor is None or foxexpr._cmp(v, self.valor) < 0 else self.valor
        elif self.tipo == 5:
            self.valor = v if self.valor is None or foxexpr._cmp(v, self.valor) > 0 else self.valor
        else:
            self.valor = v


class Reporte:
    def __init__(self, nombre):
        with open(os.path.join(BASE, "reportes", f"{nombre.lower()}.json"), encoding="utf-8") as fh:
            self.d = json.load(fh)
        self.nombre = nombre
        self.bandas = self.d["bandas"]
        self.grupos = [b for b in self.bandas if b["tipo"] == "enc_grupo"]
        self.pies = [b for b in self.bandas if b["tipo"] == "pie_grupo"]   # en orden inverso (el interno primero)

    def banda(self, tipo):
        return next((b for b in self.bandas if b["tipo"] == tipo), None)

    # ------------------------------------------------------------ salida
    def _impresora(self, impresora):
        impresora.setPageSize(QPageSize(PAPEL.get(self.d.get("papel"), QPageSize.A4)))
        impresora.setPageOrientation(QPageLayout.Landscape if self.d.get("orientacion") == 2 else QPageLayout.Portrait)
        impresora.setPageMargins(QMarginsF(MARGEN * 25.4, MARGEN * 25.4, MARGEN * 25.4, MARGEN * 25.4),
                                 QPageLayout.Millimeter)

    def vista_previa(self, padre, filas, variables=None, funciones=None, titulo=None):
        impresora = QPrinter(QPrinter.HighResolution)
        self._impresora(impresora)
        dlg = QPrintPreviewDialog(impresora, padre)
        dlg.setWindowTitle(titulo or f"Vista previa — {self.nombre.upper()}")
        dlg.paintRequested.connect(lambda p: self.dibujar(p, filas, variables, funciones))
        dlg.resize(1000, 760)
        dlg.exec()

    def imprimir(self, padre, filas, variables=None, funciones=None):
        impresora = QPrinter(QPrinter.HighResolution)
        self._impresora(impresora)
        if QPrintDialog(impresora, padre).exec():
            self.dibujar(impresora, filas, variables, funciones)

    def pdf(self, ruta, filas, variables=None, funciones=None):
        w = QPdfWriter(ruta)
        w.setResolution(300)
        self._impresora(w)
        return self.dibujar(w, filas, variables, funciones)

    # ------------------------------------------------------------ dibujo
    def dibujar(self, dispositivo, filas, variables=None, funciones=None):
        """Devuelve la cantidad de páginas."""
        filas = list(filas)
        variables = {k.lower(): v for k, v in (variables or {}).items()}
        pintor = QPainter(dispositivo)
        try:
            return _Corrida(self, pintor, dispositivo, filas, variables, funciones or {}).correr()
        finally:
            pintor.end()


class _Corrida:
    def __init__(self, rep, pintor, dispositivo, filas, variables, funciones):
        self.rep, self.p, self.dev = rep, pintor, dispositivo
        self.filas, self.vars, self.funcs = filas, variables, funciones
        self.dpi = dispositivo.logicalDpiX()
        rect = dispositivo.pageLayout().paintRectPixels(dispositivo.resolution()) if hasattr(dispositivo, "pageLayout") \
            else QRectF(0, 0, dispositivo.width(), dispositivo.height())
        self.alto_pagina = rect.height()
        self.k = dispositivo.resolution() / 10000.0   # 1/10000 de pulgada -> píxeles del dispositivo
        self.pagina = 0
        self.y = 0.0
        # Totales de campos (por objeto) y variables del reporte
        self.acum = {}
        for b in rep.bandas:
            for o in b["objetos"]:
                if o["tipo"] == "campo" and o.get("total"):
                    self.acum[id(o)] = (_Acum(o["total"]), o)
        self.variables = [(v, _Acum(v["total"])) for v in rep.d.get("variables", [])]
        self.ultimo = {}   # para "no repetir valores"

    # contexto de evaluación
    def ctx(self, fila):
        vs = dict(self.vars)
        vs["_pageno"] = self.pagina
        for v, a in self.variables:
            vs[v["nombre"]] = a.valor
        return foxexpr.Contexto(fila, vs, self.funcs)

    def ev(self, expr, fila, defecto=""):
        try:
            return foxexpr.compilar(expr)(self.ctx(fila))
        except Exception:   # noqa: BLE001 - una expresión rota no debe frenar el listado
            return defecto

    def px(self, v):
        return v * self.k

    # páginas
    def nueva_pagina(self, fila):
        if self.pagina:
            self.pie_pagina(fila)
            self.dev.newPage()
        self.pagina += 1
        self.y = 0.0
        self.ultimo = {}
        if self.pagina == 1:
            t = self.rep.banda("titulo")
            if t:
                self.banda(t, fila)
        e = self.rep.banda("encabezado")
        if e:
            self.banda(e, fila)

    def pie_pagina(self, fila):
        b = self.rep.banda("pie_pagina")
        if b:
            y = self.y
            self.y = self.alto_pagina - self.px(b["alto"])
            self.banda(b, fila)
            self.y = y
        for a, o in self.acum.values():
            if o.get("reinicio") == 2:
                a.reiniciar()
        for v, a in self.variables:
            if v.get("reinicio") == 2:
                a.reiniciar()

    def espacio(self):
        b = self.rep.banda("pie_pagina")
        return self.alto_pagina - (self.px(b["alto"]) if b else 0) - self.y

    def alto_banda(self, b, fila):
        h = self.px(b["alto"])
        for o in b["objetos"]:
            if o["tipo"] == "campo" and o.get("estirar"):
                texto = self.texto_campo(o, fila, contar=False)
                f = self.fuente(o)
                fm = QFontMetricsF(f, self.dev)
                r = fm.boundingRect(QRectF(0, 0, self.px(o["w"]), 1e6), Qt.TextWordWrap, texto)
                extra = r.height() - self.px(o["h"])
                if extra > 0:
                    h = max(h, self.px(o["y"]) + r.height() + 2)
        return h

    def asegurar(self, b, fila):
        if self.alto_banda(b, fila) > self.espacio():
            self.nueva_pagina(fila)

    # objetos
    def fuente(self, o):
        cara, tam, estilo = o.get("fuente") or ["Arial", 10, 0]
        f = QFont(cara)
        f.setPointSizeF(float(tam or 10))
        f.setBold(bool(estilo & 1))
        f.setItalic(bool(estilo & 2))
        f.setUnderline(bool(estilo & 4))
        if cara.lower() == "arial narrow" and not QFont(cara).exactMatch():
            f.setFamily("Arial")
            f.setStretch(82)
        return f

    def texto_campo(self, o, fila, contar=True):
        if id(o) in self.acum:
            v = self.acum[id(o)][0].valor
        else:
            v = self.ev(o.get("expr") or "", fila)
        return foxexpr.transform(v, o.get("picture") or "") if o.get("picture") else (
            foxexpr._str_valor(v) if not foxexpr.es_num(v) else foxexpr.transform(v))

    def banda(self, b, fila):
        h = self.alto_banda(b, fila)
        y0 = self.y
        for o in b["objetos"]:
            self.objeto(o, fila, y0, h - self.px(b["alto"]))
        self.y = y0 + h

    def objeto(self, o, fila, y0, crecimiento):
        p = self.p
        x, y = self.px(o["x"]), y0 + self.px(o["y"])
        w, h = self.px(o["w"]), self.px(o["h"])
        t = o["tipo"]
        if t == "etiqueta":
            p.setFont(self.fuente(o))
            p.setPen(QColor(*(o.get("color") or [0, 0, 0])))
            texto = (o.get("expr") or "").strip()
            if len(texto) >= 2 and texto[0] == texto[-1] and texto[0] in "\"'":
                texto = texto[1:-1]
            p.drawText(QRectF(x, y, max(w, 1) * 1.05, max(h, 1)), self._alinear(o) | Qt.AlignTop, texto)
        elif t == "campo":
            if o.get("cuando") and not self.ev(o["cuando"], fila, True):
                return
            texto = self.texto_campo(o, fila)
            if o.get("sin_repetir"):
                if self.ultimo.get(id(o)) == texto:
                    return
                self.ultimo[id(o)] = texto
            p.setFont(self.fuente(o))
            p.setPen(QColor(*(o.get("color") or [0, 0, 0])))
            if o.get("estirar"):
                p.drawText(QRectF(x, y, w, h + crecimiento + 1), self._alinear(o) | Qt.TextWordWrap | Qt.AlignTop, texto)
            else:
                p.drawText(QRectF(x, y, w * 1.02, h), self._alinear(o) | Qt.AlignTop, texto.rstrip() if
                           self._alinear(o) != Qt.AlignRight else texto)
        elif t in ("linea", "caja"):
            pen_px = max(1.0, (o.get("pen") or 1) * self.dpi / 96.0)
            pen = QPen(QColor(*(o.get("color") or [0, 0, 0])), pen_px)
            if o.get("patron_pen") == 0 and t == "caja":
                pen = Qt.NoPen
            p.setPen(pen)
            if t == "linea":
                if w >= h:
                    p.drawLine(x, y, x + w, y)
                else:
                    p.drawLine(x, y, x, y + h)
            else:
                if o.get("relleno") and o.get("fondo"):
                    p.setBrush(QColor(*o["fondo"]))
                else:
                    p.setBrush(Qt.NoBrush)
                r = QRectF(x, y, w, h)
                if o.get("curva"):
                    p.drawRoundedRect(r, o["curva"] * 0.6, o["curva"] * 0.6, Qt.RelativeSize)
                else:
                    p.drawRect(r)
        elif t == "imagen" and o.get("archivo"):
            ruta = os.path.join(BASE, "recursos", o["archivo"])
            if os.path.exists(ruta):
                p.drawPixmap(QRectF(x, y, w, h).toRect(), QPixmap(ruta))

    @staticmethod
    def _alinear(o):
        return {1: Qt.AlignRight, 2: Qt.AlignHCenter}.get(o.get("alinear") or 0, Qt.AlignLeft)

    # recorrido de datos
    def claves_grupo(self, fila):
        return [self.ev(g.get("expr") or "", fila, None) for g in self.rep.grupos]

    def acumular(self, fila):
        for a, o in self.acum.values():
            a.agregar(self.ev(o.get("expr") or "", fila, 0))
        for v, a in self.variables:
            a.agregar(self.ev(v.get("expr") or "", fila, None))

    def reiniciar_grupo(self, nivel):
        """Reinicia los totales de los grupos >= nivel (RESETTOTAL 3 = grupo 1, 4 = grupo 2...)."""
        for a, o in self.acum.values():
            if (o.get("reinicio") or 1) >= 3 + nivel:
                a.reiniciar()
        for v, a in self.variables:
            if (v.get("reinicio") or 1) >= 3 + nivel:
                a.reiniciar()

    def correr(self):
        det = self.rep.banda("detalle")
        grupos, pies = self.rep.grupos, list(reversed(self.rep.pies))
        filas = self.filas or [{}]
        primera = filas[0]
        for v, a in self.variables:
            if v.get("inicial"):
                a.inicial = self.ev(v["inicial"], primera, None)
                a.reiniciar()
        self.nueva_pagina(primera)
        anteriores, anterior = None, None
        for i, fila in enumerate(filas):
            fila = {**fila, "_recno": i + 1}
            claves = self.claves_grupo(fila)
            if anteriores is not None:
                cambio = next((n for n, (a, b) in enumerate(zip(anteriores, claves)) if a != b), None)
                if cambio is not None:
                    self.cerrar_grupos(cambio, anterior, pies)
                    self.abrir_grupos(cambio, fila, grupos)
            else:
                self.abrir_grupos(0, fila, grupos)
            self.acumular(fila)
            if det and self.filas:
                self.asegurar(det, fila)
                self.banda(det, fila)
            anteriores, anterior = claves, fila
        if anterior is not None:
            self.cerrar_grupos(0, anterior, pies)
        s = self.rep.banda("resumen")
        if s:
            self.asegurar(s, anterior or primera)
            self.banda(s, anterior or primera)
        self.pie_pagina(anterior or primera)
        return self.pagina

    def abrir_grupos(self, desde, fila, grupos):
        for n in range(desde, len(grupos)):
            g = grupos[n]
            if g.get("nueva_pagina") and self.y > 0 and n == desde:
                self.nueva_pagina(fila)
            self.asegurar(g, fila)
            self.banda(g, fila)

    def cerrar_grupos(self, desde, fila, pies):
        for n in range(len(pies) - 1, desde - 1, -1):
            if n < len(pies):
                self.asegurar(pies[n], fila)
                self.banda(pies[n], fila)
            self.reiniciar_grupo(n)
