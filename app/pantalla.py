"""Carga las pantallas .ui generadas desde los .SCX y aplica el comportamiento de FoxPro."""
import os
import re

from PySide6.QtCore import QDir, QFile, QRect, QSize, Qt
from PySide6.QtGui import QFont, QFontDatabase, QIntValidator, QRegularExpressionValidator
from PySide6.QtCore import QRegularExpression
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import QAbstractButton, QCheckBox, QFrame, QLabel, QLineEdit, QPushButton, QRadioButton, QWidget

BASE = os.path.dirname(os.path.abspath(__file__))

# Pantallas que se muestran agrandadas (pedido de Fernando: Órdenes en v1.0.3, el resto en v1.0.4):
# todo se multiplica por el factor (posiciones, tamaños, fuentes e iconos), así la disposición queda
# igual pero más legible. Los textos que aun así quedarían chicos suben al menos a FUENTE_MINIMA puntos.
# El código que agrega controles a mano lee el factor con escala_de(pantalla).
ESCALAS = {n: 1.2 for n in (
    "ordenes", "autos", "coments", "clientes", "listado", "tablas", "usuario", "param",
    "depto", "local", "marcas", "modelos", "recepcio", "reclamos", "tareas", "servicio")}
FUENTE_MINIMA = 9


def recurso(nombre):
    return os.path.join(BASE, "recursos", nombre)


def cargar(nombre, padre=None):
    loader = QUiLoader()
    loader.setWorkingDirectory(QDir(BASE))
    f = QFile(os.path.join(BASE, "pantallas", f"{nombre}.ui"))
    f.open(QFile.ReadOnly)
    w = loader.load(f, padre)
    f.close()
    if w is None:
        raise RuntimeError(f"No se pudo cargar la pantalla {nombre}: {loader.errorString()}")
    aplicar_pictures(w)
    ordenar_capas(w)
    ajustar_fuentes(w)
    if nombre in ESCALAS:
        escalar(w, ESCALAS[nombre])
    else:
        # Textos que ya no entran en su lugar (p. ej. "PRIM. CLS MOTORES", antes "PRIM. DUNIS"):
        # se achican hasta 2 puntos como mucho.
        for x in w.findChildren(QWidget):
            if x.testAttribute(Qt.WA_SetFont) and x.font().pointSizeF() > 0:
                _que_entre(x, max(6.0, x.font().pointSizeF() - 2))
    mostrar_indicadores(w)
    import tema
    tema.aplicar(w)
    botones_compactos(w)
    return w


def escalar(raiz: QWidget, f: float, minima=FUENTE_MINIMA):
    """Agranda la pantalla entera en proporción `f`. Cada borde se redondea por separado para que
    los controles que estaban pegados sigan pegados."""
    def r(v):
        return int(round(v * f))
    hijos = raiz.findChildren(QWidget)
    fuentes = {w: QFont(w.font()) for w in [raiz] + hijos}
    propias = {w for w in [raiz] + hijos if w.testAttribute(Qt.WA_SetFont)}
    for w in hijos:
        g = w.geometry()
        w.setGeometry(QRect(r(g.x()), r(g.y()), r(g.x() + g.width()) - r(g.x()), r(g.y() + g.height()) - r(g.y())))
        if isinstance(w, QAbstractButton) and not w.icon().isNull():
            w.setIconSize(QSize(r(w.iconSize().width()), r(w.iconSize().height())))
    for w, fu in fuentes.items():
        original = fu.pointSizeF()
        if original > 0:
            tam = original * f
            if w in propias:
                tam = max(tam, minima)
            fu.setPointSizeF(round(tam * 2) / 2)
            w.setFont(fu)
            if w in propias:
                _que_entre(w, original)
    raiz.setProperty("escala", f)
    t = QSize(r(raiz.width()), r(raiz.height()))
    raiz.setMinimumSize(t)
    raiz.setMaximumSize(t)
    raiz.resize(t)


def escala_de(raiz: QWidget) -> float:
    return float(raiz.property("escala") or 1.0)


def _que_entre(w, piso):
    """Si al subir la fuente un texto ya no entra en su lugar, se achica de a medio punto hasta
    que entre (sin bajar del tamaño original)."""
    if not isinstance(w, (QLabel, QCheckBox, QRadioButton)) or not w.text().strip():
        return

    def ancho():
        if isinstance(w, QLabel):
            return max(w.fontMetrics().horizontalAdvance(l) for l in w.text().split("\n")) + 2
        return w.sizeHint().width()
    fu = QFont(w.font())
    while ancho() > w.width() and fu.pointSizeF() - 0.5 >= piso:
        fu.setPointSizeF(fu.pointSizeF() - 0.5)
        w.setFont(fu)


def botones_compactos(raiz: QWidget):
    """Los botones chicos de FoxPro (cha/pin/pis/mec, rptos) no tienen lugar para el margen que el
    estilo de Windows pone alrededor del texto, y el texto salía cortado ("h", "ni"). A esos se les
    da un estilo propio, liso y sin margen, parecido al de los demás botones."""
    for b in raiz.findChildren(QPushButton):
        t = b.text().replace("&", "")
        if not t.strip() or "border: none" in b.styleSheet():
            continue
        if b.fontMetrics().horizontalAdvance(t) + 12 <= b.width():
            continue
        b.setStyleSheet(
            "QPushButton { background: #fdfdfd; color: #202020; border: 1px solid #a8a8a8; border-radius: 3px;"
            " padding: 0px; }"
            "QPushButton:hover { background: #e5f1fb; border-color: #0078d4; }"
            "QPushButton:pressed { background: #cce4f7; }"
            "QPushButton:focus { border: 1px solid #0078d4; }"
            "QPushButton:disabled { color: #9a9a9a; background: #f3f3f3; }")


def ordenar_capas(raiz: QWidget):
    """En los .SCX las cajas y líneas a veces se dibujaban después de los botones y campos que
    contienen. FoxPro igual dejaba hacer clic a través de ellas; en Qt el widget de arriba se queda
    con el clic (por eso no andaban, por ejemplo, los botones de la izquierda de TABLAS). Las cajas
    y líneas pasan al fondo, conservando su orden entre sí, y ni ellas ni las etiquetas reciben clics."""
    decorados = []
    for w in raiz.findChildren(QWidget):
        if type(w) is QFrame and not w.findChildren(QWidget):
            decorados.append(w)
            w.setAttribute(Qt.WA_TransparentForMouseEvents)
        elif isinstance(w, QLabel):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)
    for w in reversed(decorados):
        w.lower()


def mostrar_indicadores(raiz: QWidget):
    """Con `background: transparent` en su hoja de estilo, Qt no dibuja la casilla de las opciones
    (QCheckBox / QRadioButton) sin marcar. Ya son transparentes sin eso, así que se quita."""
    for w in raiz.findChildren(QAbstractButton):
        if isinstance(w, (QCheckBox, QRadioButton)) and "background" in w.styleSheet():
            w.setStyleSheet(re.sub(r"background\s*:\s*transparent\s*;?", "", w.styleSheet()))


_FAMILIAS = None


def ajustar_fuentes(raiz: QWidget):
    """Las pantallas usan Arial Narrow, que en Windows viene con Office pero no siempre con el
    sistema. Si falta, se usa Arial comprimida al 82% (el ancho de Arial Narrow) para que los
    textos entren en el mismo lugar."""
    global _FAMILIAS
    if _FAMILIAS is None:
        _FAMILIAS = {f.lower() for f in QFontDatabase.families()}
    for w in [raiz] + raiz.findChildren(QWidget):
        f = w.font()
        if f.family().lower() == "small fonts":
            # Fuente de mapa de bits de Windows 3.x: en pantallas actuales se ve borrosa o no existe.
            f.setFamily("Arial")
            w.setFont(f)
        elif f.family().lower() == "arial narrow" and "arial narrow" not in _FAMILIAS:
            f.setFamily("Arial")
            f.setStretch(82)
            w.setFont(f)


def aplicar_pictures(raiz: QWidget):
    """Traduce el PICTURE de FoxPro: '!' = mayúsculas, X/9 = largo y tipo de dato."""
    for le in raiz.findChildren(QLineEdit):
        pic = le.property("picture") or ""
        funcion, _, mascara = pic.partition(" ") if pic.startswith("@") else ("", "", pic)
        if "!" in funcion:
            le.textEdited.connect(lambda t, e=le: _mayusculas(e, t))
        if mascara:
            if set(mascara) <= set("9.,"):
                enteros = mascara.split(".")[0].count("9")
                dec = mascara.split(".")[1].count("9") if "." in mascara else 0
                patron = rf"^-?\d{{0,{enteros}}}" + (rf"([.,]\d{{0,{dec}}})?$" if dec else "$")
                le.setValidator(QRegularExpressionValidator(QRegularExpression(patron), le))
                le.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            le.setMaxLength(len(mascara))


def _mayusculas(edit, texto):
    if texto != texto.upper():
        pos = edit.cursorPosition()
        edit.setText(texto.upper())
        edit.setCursorPosition(pos)


def hijo(raiz, nombre):
    w = raiz.findChild(QWidget, nombre)
    if w is None:
        raise KeyError(f"La pantalla {raiz.objectName()} no tiene el control {nombre}")
    return w
