"""Estética moderna para las pantallas generadas desde FoxPro (pedido de Fernando, 2026-12-04).

No mueve nada: cada control queda en la misma posición, con el mismo tamaño, fuente y orden.
Solo cambia colores, bordes y fondos, siguiendo el estilo de la sección de valores hora:

- fondo claro neutro y campos blancos con borde fino y esquinas apenas redondeadas;
- el color de fondo original de cada ventana pasa a ser su color de acento: una franja arriba,
  los títulos y textos que antes iban claros sobre fondo oscuro, las líneas y el borde del campo activo;
- las cajas quedan como paneles con borde suave; los botones usan el estilo del sistema.

Se activa con `estilo = moderno` (por defecto) en la sección [apariencia] de config.ini;
`estilo = clasico` deja los colores originales de FoxPro.
"""
import os
import re

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QFrame, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QRadioButton,
                               QWidget)

FONDO = QColor(239, 239, 239)          # el gris claro de la sección de valores hora
PANEL = QColor(247, 247, 247)
TEXTO = QColor(32, 32, 32)
BORDE = "#b9b9b9"
ACENTO_NEUTRO = QColor(52, 73, 94)     # para ventanas grises, blancas o negras

_RGB = re.compile(r"rgb\((\d+),\s*(\d+),\s*(\d+)\)")
_ESTILO = None


def estilo():
    global _ESTILO
    if _ESTILO is None:
        import rutas
        cfg = rutas.leer_config()
        _ESTILO = os.environ.get("GESTOR_ESTILO") or cfg.get("apariencia", "estilo", fallback="moderno")
    return _ESTILO.strip().lower()


def moderno():
    return estilo() != "clasico"


# ------------------------------------------------------------------ colores
def _lum(c):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(c.red()) + 0.7152 * ch(c.green()) + 0.0722 * ch(c.blue())


def contraste(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _color(texto, clave):
    """Color de una propiedad (`color:` o `background:`) de una hoja de estilo generada."""
    m = re.search(rf"(?:^|;|\s){clave}\s*:\s*([^;]+)", texto)
    if not m:
        return None
    v = m.group(1).strip()
    r = _RGB.match(v)
    if r:
        return QColor(*map(int, r.groups()))
    if v in ("transparent", "none"):
        return None
    c = QColor(v)
    return c if c.isValid() else None


def acento_de(fondo):
    """El fondo original como acento, si tiene color; si era gris/blanco/negro, uno neutro."""
    if fondo is None or fondo.hsvSaturation() < 60:
        return QColor(ACENTO_NEUTRO)
    c = QColor(fondo)
    while contraste(c, FONDO) < 4.5 and c.value() > 40:
        c = c.darker(115)
    return c


def legible(c, fondo, acento):
    """El color original si se lee sobre el fondo nuevo; si no, el acento (o casi negro)."""
    if c is None:
        return TEXTO
    if contraste(c, fondo) >= 3.0:
        return c
    return acento if contraste(acento, fondo) >= 4.5 else TEXTO


def _mezcla(a, b, t):
    """a mezclado con b en proporción t de b."""
    return QColor(round(a.red() * (1 - t) + b.red() * t), round(a.green() * (1 - t) + b.green() * t),
                  round(a.blue() * (1 - t) + b.blue() * t))


def css(c):
    return f"rgb({c.red()},{c.green()},{c.blue()})"


# ------------------------------------------------------------------ aplicación
def aplicar(raiz: QWidget):
    if not moderno():
        return
    hoja = raiz.styleSheet()
    fondo_original = _color(hoja.split("{", 1)[-1], "background") if "{" in hoja else None
    acento = acento_de(fondo_original)
    raiz.setProperty("acento", css(acento))
    # Las ventanas que ya eran blancas (menú principal) siguen blancas: sus imágenes tienen fondo blanco.
    fondo_v = QColor("white") if fondo_original is not None and fondo_original.lightness() > 245 else FONDO
    # Sin pulir antes, Qt no aplica el cambio de hoja de estilo de la ventana recién cargada.
    raiz.ensurePolished()
    raiz.setStyleSheet(f"QWidget#{raiz.objectName()} {{ background: {css(fondo_v)}; }}")

    for w in raiz.findChildren(QWidget):
        ss = w.styleSheet()
        if isinstance(w, QLineEdit) or isinstance(w, QPlainTextEdit):
            tipo = "QLineEdit" if isinstance(w, QLineEdit) else "QPlainTextEdit"
            texto = legible(_color(ss, "color"), QColor("white"), acento)
            w.setStyleSheet(f"{tipo} {{ color: {css(texto)}; background: white; border: 1px solid {BORDE}; "
                            f"border-radius: 3px; padding: 0; }}"
                            f"{tipo}:focus {{ border: 1px solid {css(acento)}; }}"
                            f"{tipo}:disabled, {tipo}:read-only {{ background: {css(PANEL)}; color: #555; }}")
        elif isinstance(w, QLabel):
            if w.pixmap() is not None and not w.pixmap().isNull():
                continue
            fondo = _color(ss, "background")
            color = _color(ss, "color")
            if fondo is not None:
                # SAY con fondo propio (datos mostrados): como un campo de solo lectura
                texto = legible(color, PANEL, acento)
                w.setStyleSheet(f"color: {css(texto)}; background: rgb(228,228,228); border: none; "
                                f"border-radius: 3px; padding: 0;")
            else:
                w.setStyleSheet(f"background: transparent; color: {css(legible(color, fondo_v, acento))};")
        elif isinstance(w, (QCheckBox, QRadioButton)):
            color = legible(_color(ss, "color"), fondo_v, acento)
            w.setStyleSheet(f"color: {css(color)};")
        elif isinstance(w, QPushButton):
            if "border: none" in ss:
                continue   # botones-imagen sin marco: se dejan igual
            w.setStyleSheet("")
        elif type(w) is QFrame:
            _marco(w, ss, acento)
    _sin_sombras(raiz)
    _fondos_de_botones(raiz, acento)
    _contraste_etiquetas(raiz, fondo_v, acento)
    _franja(raiz, acento)


def _sin_sombras(raiz):
    """FoxPro imitaba texto en relieve con dos etiquetas iguales corridas 1 o 2 puntos. Con el
    estilo plano se ven borrosas: se deja solo la de adelante."""
    etiquetas = [w for w in raiz.findChildren(QLabel) if w.text().strip()]
    dist = round(3 * float(raiz.property("escala") or 1.0))   # en pantallas agrandadas la distancia crece
    for i, a in enumerate(etiquetas):
        for b in etiquetas[i + 1:]:
            if (a.text() == b.text() and a.parent() is b.parent()
                    and abs(a.x() - b.x()) <= dist and abs(a.y() - b.y()) <= dist):
                a.hide()
                break


def _marco(w, ss, acento):
    m = re.search(r"border:\s*(\d+)px solid", ss)
    fondo = _color(ss, "background")
    if not m:
        # Línea (rectángulo relleno sin borde): si era de color se respeta; si era negra o gris,
        # pasa al color de acento suavizado.
        if fondo is not None and fondo.hsvSaturation() >= 60:
            return
        c = QColor(acento)
        c.setAlpha(140)
        w.setStyleSheet(f"background: rgba({c.red()},{c.green()},{c.blue()},{c.alpha()}); border: none;")
        return
    # Las cajas con relleno de color conservan un tinte muy suave de ese color
    relleno = "transparent" if fondo is None else css(_mezcla(fondo, QColor("white"), 0.9))
    w.setStyleSheet(f"background: {relleno}; border: 1px solid #cfcfcf; border-radius: 4px;")


def _franja(raiz, acento):
    """Franja del color original arriba de la ventana: la referencia a la pantalla de FoxPro."""
    f = QFrame(raiz)
    f.setObjectName("_franja_tema")
    f.setGeometry(0, 0, raiz.width(), 4)
    f.setStyleSheet(f"background: {css(acento)}; border: none;")
    f.lower()
    f.show()


# ------------------------------------------------------------------ contraste real
def _fondo_css(w, fondo_v):
    """Color con que se pinta un QFrame según su hoja de estilo (rgba mezclado con la ventana)."""
    ss = w.styleSheet()
    m = re.search(r"background:\s*rgba\((\d+),\s*(\d+),\s*(\d+),\s*(\d+)\)", ss)
    if m:
        r, g, b, a = map(int, m.groups())
        return _mezcla(fondo_v, QColor(r, g, b), a / 255)
    return _color(ss, "background")


def _promedio_imagen(lbl, zona):
    """Color promedio de la parte de una imagen que queda debajo de `zona`."""
    pm = lbl.pixmap()
    if pm is None or pm.isNull():
        return None
    img = pm.toImage().scaled(lbl.width(), lbl.height()) if lbl.hasScaledContents() else pm.toImage()
    z = zona.translated(-lbl.x(), -lbl.y()).intersected(img.rect())
    if z.isEmpty():
        return None
    r = g = b = n = 0
    paso = max(1, min(z.width(), z.height()) // 6)
    for y in range(z.top(), z.bottom() + 1, paso):
        for x in range(z.left(), z.right() + 1, paso):
            c = img.pixelColor(x, y)
            r, g, b, n = r + c.red(), g + c.green(), b + c.blue(), n + 1
    return QColor(r // n, g // n, b // n) if n else None


def _mejor_texto(actual, fondo, acento):
    """El color que tenía si se lee bien (4,5:1); si no, el acento, casi negro o blanco."""
    if actual is not None and contraste(actual, fondo) >= 4.5:
        return actual
    for c in (acento, TEXTO, QColor("white")):
        if contraste(c, fondo) >= 4.5:
            return c
    return max((TEXTO, QColor("white")), key=lambda c: contraste(c, fondo))


def _contraste_etiquetas(raiz, fondo_v, acento):
    """Antes el color de cada texto se comparaba solo con el fondo de la ventana. Ahora se mira
    qué hay realmente debajo (una línea de color, un recuadro relleno, una imagen) y se elige un
    color que se lea. Si una línea atraviesa el texto (busca / lista / imprime en las fichas de
    Tablas), la etiqueta lleva el fondo de la ventana y la línea queda cortada detrás del texto."""
    hermanos = {}
    for w in raiz.findChildren(QWidget):
        hermanos.setdefault(w.parent(), []).append(w)
    for lbl in raiz.findChildren(QLabel):
        if not lbl.text().strip() or not lbl.isVisibleTo(raiz) or (lbl.pixmap() and not lbl.pixmap().isNull()):
            continue
        if "transparent" not in lbl.styleSheet():
            continue   # SAY con fondo propio: ya resuelto
        zona = lbl.geometry()
        debajo, chip = fondo_v, False
        for o in hermanos.get(lbl.parent(), []):
            if o is lbl or not o.isVisibleTo(raiz) or not o.geometry().intersects(zona):
                continue
            inter = o.geometry().intersected(zona)
            if type(o) is QFrame:
                c = _fondo_css(o, fondo_v)
                if c is None:
                    continue
                if o.geometry().contains(zona.center()) and inter.height() >= zona.height() * 0.8:
                    debajo = c          # recuadro relleno que contiene al texto
                elif inter.height() >= 2:
                    chip = True         # línea que cruza el texto
            elif isinstance(o, QLabel) and o.pixmap() is not None and not o.pixmap().isNull():
                if inter.width() * inter.height() >= zona.width() * zona.height() * 0.5:
                    c = _promedio_imagen(o, inter)
                    if c is not None:
                        debajo = c
        color = _mejor_texto(_color(lbl.styleSheet(), "color"), debajo, acento)
        fondo_lbl = css(debajo) if chip else "transparent"
        lbl.setStyleSheet(f"background: {fondo_lbl}; color: {css(color)};")


def _fondos_de_botones(raiz, acento):
    """Imágenes de relleno (ondas, tramas) detrás de una columna de botones: con el estilo moderno
    distraen y tapan el texto de los botones. Se reemplazan por un panel liso del color de acento,
    en el mismo lugar."""
    botones = [b for b in raiz.findChildren(QPushButton) if b.isVisibleTo(raiz)]
    for lbl in raiz.findChildren(QLabel):
        pm = lbl.pixmap()
        if pm is None or pm.isNull() or lbl.parent() is None:
            continue
        g = lbl.geometry()
        dentro = [b for b in botones if b.parent() is lbl.parent() and g.contains(b.geometry().center())]
        if len(dentro) < 2:
            continue
        panel = QFrame(lbl.parent())
        panel.setGeometry(g)
        c = _mezcla(acento, QColor("white"), 0.15)
        panel.setStyleSheet(f"background: {css(c)}; border: none; border-radius: 4px;")
        panel.stackUnder(lbl)
        panel.show()
        lbl.hide()
