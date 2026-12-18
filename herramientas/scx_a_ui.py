"""Convierte el layout extraído de los .SCX de FoxPro en archivos .ui de Qt Designer.

Entrada: pantallas_layout.json (generado del análisis). Salida: un .ui por pantalla, con
cada control en la misma posición, tamaño, fuente y colores que en FoxPro. Los .ui se
pueden abrir y retocar en Qt Designer; la app los carga en tiempo de ejecución.

Nombres de objeto (para conectar la lógica desde Python):
  campo GET  -> nombre de la variable sin "m." (p. ej. clnom); si se repite, clnom_2
  botones    -> variable + _1.._n por cada opción (main_1 ... main_5)
  radio      -> variable + _1.._n ; check -> variable ; popup -> variable
  SAY        -> say_<n> con la propiedad dinámica "expr" con la expresión FoxPro
Cada control guarda en propiedades dinámicas: picture, valid, when, mensaje (para portar la lógica).

Uso: python scx_a_ui.py pantallas_layout.json carpeta_salida [pantalla ...]
"""
import json
import os
import re
import sys
from xml.sax.saxutils import escape

FUENTES = {"ms sans serif": "Microsoft Sans Serif", "foxfont": "Courier New", "foxprint": "Courier New"}


def unq(e):
    e = (e or "").strip()
    if len(e) >= 2 and e[0] == e[-1] and e[0] in "\"'":
        return e[1:-1]
    return e


def nombre_var(v):
    v = (v or "").strip()
    v = re.sub(r"^[mM]\.", "", v)
    v = re.sub(r"\W", "_", v).lower()
    return v or "ctl"


def opciones(picture):
    """'"@*BHN a.bmp;b.bmp"' -> ('BHN', ['a.bmp','b.bmp'], tipo_prefijo)"""
    p = unq(picture)
    m = re.match(r"@(\*|\^)?([A-Z]*)\s*(.*)$", p, re.S)
    if not m:
        return "", [p], ""
    ops = m.group(3).split(";") if m.group(3) else [""]
    return m.group(2), ops, m.group(1) or ""


def rgb(c):
    return f"rgb({c[0]},{c[1]},{c[2]})" if c else None


class Gen:
    def __init__(self):
        self.usados = {}
        self.out = []

    def nombre(self, base):
        n = self.usados.get(base, 0) + 1
        self.usados[base] = n
        return base if n == 1 else f"{base}_{n}"

    def prop(self, k, v, tipo="string"):
        if v is None or v == "":
            return ""
        if tipo == "string":
            return f'<property name="{k}"><string>{escape(str(v))}</string></property>'
        if tipo == "bool":
            return f'<property name="{k}"><bool>{"true" if v else "false"}</bool></property>'
        if tipo == "raw":
            return f'<property name="{k}">{v}</property>'
        return ""

    def geo(self, x, y, w, h):
        return (f'<property name="geometry"><rect><x>{int(x)}</x><y>{int(y)}</y>'
                f'<width>{max(1, int(w))}</width><height>{max(1, int(h))}</height></rect></property>')

    def font(self, f):
        if not f or not f[0]:
            return ""
        face, size, style = f[0], f[1] or 8, f[2] or 0
        face = FUENTES.get(face.lower(), face)
        st = style if isinstance(style, int) else 0
        return (f'<property name="font"><font><family>{escape(face)}</family><pointsize>{int(size)}</pointsize>'
                f'<bold>{"true" if st & 1 else "false"}</bold><italic>{"true" if st & 2 else "false"}</italic>'
                f'</font></property>')

    def widget(self, clase, nombre, geo, props="", dinamicas=None):
        din = ""
        for k, v in (dinamicas or {}).items():
            if v:
                din += f'<property name="{k}" stdset="0"><string>{escape(str(v))}</string></property>'
        self.out.append(f'<widget class="{clase}" name="{nombre}">{geo}{props}{din}</widget>')


def mezclar(c, hacia, f):
    return [round(a + (b - a) * f) for a, b in zip(c, hacia)]


def convertir(nombre, p):
    g = Gen()
    W, H = p["ventana"]["px"]
    bg = p["ventana"].get("fondo") or [192, 192, 192]
    for c in p["controles"]:
        t = c["tipo"]
        x, y, w, h = c["px"]
        f = g.font(c.get("font"))
        fg = rgb(c.get("color"))
        fill = rgb(c.get("fondo"))
        din = {"picture": unq(c.get("picture")), "valid": c.get("valid"), "when": c.get("when"),
               "mensaje": c.get("mensaje")}
        if t == "etiqueta":
            css = "background: transparent;" + (f"color:{fg};" if fg else "")
            g.widget("QLabel", g.nombre("lbl"), g.geo(x, y, w + 6, h + 2),
                     g.prop("text", unq(c.get("expr"))) + f + g.prop("styleSheet", css))
        elif t == "caja" or t == "linea":
            pen = c.get("pen") or 1
            borde = f"border:{max(1, int(pen))}px solid {fg or 'black'};" if pen else "border:none;"
            fondo = f"background:{fill};" if (fill and c.get("patron")) else "background: transparent;"
            if t == "linea":
                if w >= h:
                    h = max(1, int(pen or 1))
                else:
                    w = max(1, int(pen or 1))
                fondo, borde = f"background:{fg or 'black'};", "border:none;"
            g.widget("QFrame", g.nombre("caja" if t == "caja" else "linea"), g.geo(x, y, w + 1, h + 1),
                     g.prop("styleSheet", fondo + borde) + g.prop("enabled", False, "bool"))
        elif t == "imagen":
            img = unq(c.get("picture")).split("\\")[-1].lower()
            g.widget("QLabel", g.nombre("img"), g.geo(x, y, w, h),
                     g.prop("pixmap", f"<pixmap>recursos/{escape(img)}</pixmap>", "raw") +
                     g.prop("scaledContents", True, "bool") + g.prop("styleSheet", "background: transparent;"),
                     {"imagen": img})
        elif t == "campo":
            borde_campo = "border:1px solid gray;"
            if c.get("modo") != "SAY" and c.get("fondo") and list(c["fondo"]) == list(bg):
                # Campo con el mismo color que la ventana: se aclara un 25% para que se distinga.
                fill = rgb(mezclar(bg, [255, 255, 255], 0.25))
                borde_campo = f"border:1px solid {rgb(mezclar(bg, [0, 0, 0], 0.3))}; border-radius:2px;"
            css = (f"color:{fg};" if fg else "") + (f"background:{fill};" if fill else "")
            if c.get("modo") == "SAY":
                g.widget("QLabel", g.nombre("say"), g.geo(x, y, w, h + 2),
                         f + g.prop("styleSheet", css + ("" if fill else "background: transparent;")),
                         {**din, "expr": c.get("expr")})
            elif c.get("modo") == "EDIT":
                g.widget("QPlainTextEdit", g.nombre(nombre_var(c.get("var"))), g.geo(x, y, w, h),
                         f + g.prop("styleSheet", css + borde_campo), {**din, "var": c.get("var")})
            else:
                oculto = c.get("color") and c.get("color") == c.get("fondo")
                props = f + g.prop("styleSheet", css + borde_campo)
                if oculto:
                    props += g.prop("echoMode", "<enum>QLineEdit::Password</enum>", "raw")
                g.widget("QLineEdit", g.nombre(nombre_var(c.get("var"))), g.geo(x, y, w, h + 4), props,
                         {**din, "var": c.get("var")})
        elif t in ("boton", "boton_invisible", "radio", "check"):
            flags, ops, _ = opciones(c.get("picture"))
            base = nombre_var(c.get("var"))
            vert = "V" in flags
            sp = c.get("espaciado") or 0
            # El espaciado entre opciones va en unidades de la fuente del objeto
            fw, fh = c.get("foxel_obj") or p["ventana"]["foxel_px"]
            for i, o in enumerate(ops, start=1):
                bx = x + (0 if vert else (i - 1) * (w + sp * fw))
                by = y + ((i - 1) * (h + sp * fh) if vert else 0)
                nom = g.nombre(f"{base}_{i}")
                d = {**din, "var": c.get("var"), "opcion": str(i)}
                if t == "boton" and "B" in flags:
                    img = o.split("\\")[-1].strip().lower()
                    g.widget("QPushButton", nom, g.geo(bx, by, w, h),
                             g.prop("icon", f"<iconset><normaloff>recursos/{escape(img)}</normaloff></iconset>", "raw") +
                             g.prop("iconSize", f"<size><width>{int(w) - 4}</width><height>{int(h) - 4}</height></size>", "raw"),
                             {**d, "imagen": img})
                elif t == "boton":
                    txt = o.replace("\\<", "&").replace("\\!", "").replace("\\?", "")
                    g.widget("QPushButton", nom, g.geo(bx, by, w, h), g.prop("text", txt) + f, d)
                elif t == "boton_invisible":
                    g.widget("QPushButton", nom, g.geo(bx, by, w, h),
                             g.prop("flat", True, "bool") +
                             g.prop("styleSheet", "background: transparent; border: none;"), d)
                elif t == "radio":
                    g.widget("QRadioButton", nom, g.geo(bx, by, w + 8, h + 2),
                             g.prop("text", o) + f + g.prop("styleSheet", "background: transparent;" + (f"color:{fg};" if fg else "")),
                             {**d, "grupo": base})
                else:
                    g.widget("QCheckBox", nom, g.geo(bx, by, w + 8, h + 2),
                             g.prop("text", o) + f + g.prop("styleSheet", "background: transparent;" + (f"color:{fg};" if fg else "")), d)
        elif t == "popup":
            _, ops, _ = opciones(c.get("picture"))
            items = "".join(f'<item><property name="text"><string>{escape(o)}</string></property></item>' for o in ops)
            g.out.append(f'<widget class="QComboBox" name="{g.nombre(nombre_var(c.get("var")))}">'
                         f'{g.geo(x, y, w, h + 6)}{f}{items}</widget>')
        elif t == "lista":
            g.widget("QListWidget", g.nombre(nombre_var(c.get("var"))), g.geo(x, y, w, h), f, din)
        elif t == "spinner":
            g.widget("QSpinBox", g.nombre(nombre_var(c.get("var"))), g.geo(x, y, w, h + 4), f, din)
    hijos = "\n".join(g.out)
    titulo = escape(p.get("titulo") or nombre.upper())
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<ui version="4.0">
 <class>{nombre}</class>
 <widget class="QWidget" name="{nombre}">
  <property name="geometry"><rect><x>0</x><y>0</y><width>{W}</width><height>{H}</height></rect></property>
  <property name="minimumSize"><size><width>{W}</width><height>{H}</height></size></property>
  <property name="maximumSize"><size><width>{W}</width><height>{H}</height></size></property>
  <property name="windowTitle"><string>{titulo}</string></property>
  <property name="styleSheet"><string>QWidget#{nombre} {{ background: {rgb(bg)}; }}</string></property>
  {hijos}
 </widget>
 <resources/>
 <connections/>
</ui>
"""


def main():
    layout = json.load(open(sys.argv[1], encoding="utf-8"))
    out = sys.argv[2]
    os.makedirs(out, exist_ok=True)
    nombres = sys.argv[3:] or sorted(layout)
    for n in nombres:
        with open(os.path.join(out, f"{n}.ui"), "w", encoding="utf-8") as fh:
            fh.write(convertir(n, layout[n]))
    print(f"{len(nombres)} pantallas convertidas")


if __name__ == "__main__":
    main()
