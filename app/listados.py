"""Etapa 5: menú LISTADOS y reportes de la orden.

Cada listado reproduce el .PRG de FoxPro que lo armaba: el mismo diálogo de parámetros (MEDIO*.SPR),
la misma selección de datos y el mismo .FRX (convertido a app/reportes/*.json). Lo que en FoxPro eran
tablas temporales (DESTINO, XX, PRUEBA...) acá son listas de diccionarios: el campo de la tabla
principal va suelto (`ca_numero`) y los de las tablas relacionadas con su alias (`clientes.clnom`).
"""
import datetime as dt

from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QLineEdit,
                               QPushButton, QRadioButton, QVBoxLayout, QWidget)

import db
import pantalla
import reporte
from ficha import TITULO, Buscar, a_texto, de_texto, mensaje

VISTA, IMPRIMIR, SALIR = "vista", "imprimir", "salir"
_ACCION_IMAGEN = {"screenb": VISTA, "monitor": VISTA, "print": IMPRIMIR, "imprimir": IMPRIMIR,
                  "imprimo": IMPRIMIR, "delete": SALIR, "3": SALIR}
FIN_DE_LOS_TIEMPOS = dt.date(9999, 12, 31)


def hoy():
    return dt.date.today()


def fin_de_mes(d):
    siguiente = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    return siguiente - dt.timedelta(days=1)


def kf(d):
    """Clave de orden para fechas como DTOS(): vacía primero."""
    return d.isoformat() if d else ""


def num(v):
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


# ======================================================================= diálogo de parámetros
class Parametros(QDialog):
    """Diálogo MEDIO*.SPR genérico: los controles se enlazan por su variable FoxPro (propiedad `var`)
    y los botones con imagen (pantalla / impresora / salida) dan la acción elegida."""

    def __init__(self, padre, nombre_ui, valores, buscadores=None, titulo=None):
        super().__init__(padre)
        self.setWindowTitle(f"{titulo or 'Listado'} — {TITULO}")
        self.ui = pantalla.cargar(nombre_ui, self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.ui)
        self.setFixedSize(self.ui.size())
        self.valores = {k.lower(): v for k, v in valores.items()}
        self.accion = SALIR
        self.edits, self.radios, self.checks, self.combos = {}, {}, {}, {}
        self._grupos = {}
        buscadores = buscadores or {}
        for w in self.ui.findChildren(QWidget):
            var = (w.property("var") or "").lower()
            var = var[2:] if var.startswith("m.") else var
            nombre = w.objectName()
            if isinstance(w, QRadioButton) and var:
                self.radios.setdefault(var, []).append(w)
            elif isinstance(w, QCheckBox) and var:
                self.checks[var] = w
            elif isinstance(w, QComboBox):
                self.combos[var or nombre] = w
                if nombre == "xcia_seg":
                    # La lista de compañías venía fija en la pantalla; ahora sale de la tabla
                    # (mantenedor de compañías), con «TODAS» al final si la pantalla la tenía.
                    todas = w.findText("TODAS") >= 0
                    w.clear()
                    for c in db.consulta("SELECT cia_seg, coalesce(nullif(trim(abrev), ''), nombre) AS n "
                                         "FROM cia_seg ORDER BY cia_seg"):
                        w.addItem(c["n"], c["cia_seg"])
                    if todas:
                        w.addItem("TODAS", None)
            elif isinstance(w, QLineEdit) and var:
                self.edits[var] = w
            elif isinstance(w, QPushButton):
                if nombre in buscadores:
                    w.clicked.connect(lambda _=False, f=buscadores[nombre]: f(self))
                    continue
                img = (w.property("imagen") or "").lower().rsplit(".", 1)[0]
                if img in _ACCION_IMAGEN:
                    w.clicked.connect(lambda _=False, a=_ACCION_IMAGEN[img]: self.elegir(a))
        for var, lista in self.radios.items():
            g = QButtonGroup(self)
            for rb in lista:
                g.addButton(rb)
            self._grupos[var] = g
        self.poner()

    # valores <-> controles
    def poner(self):
        for var, w in self.edits.items():
            v = self.valores.get(var)
            w.setText(a_texto(v) if v is not None else "")
        for var, lista in self.radios.items():
            v = self.valores.get(var, 1)
            for rb in lista:
                rb.setChecked(str(v) == str(rb.property("opcion")))
        for var, w in self.checks.items():
            w.setChecked(bool(self.valores.get(var, True)))
        for var, w in self.combos.items():
            v = self.valores.get(var)
            if v is None and w.findText("TODAS") >= 0:
                w.setCurrentIndex(w.findText("TODAS"))
            else:
                w.setCurrentIndex(max(0, w.findData(v) if w.itemData(0) is not None else (v or 1) - 1))

    def edit(self, var):
        return self.edits.get(var.lower())

    def leer(self):
        r = dict(self.valores)
        for var, w in self.edits.items():
            ant, texto = self.valores.get(var), w.text().strip()
            if isinstance(ant, dt.date) or "fecha" in var:
                if not texto:
                    raise ValueError("Falta una fecha.")
                r[var] = de_texto(texto, ("date", None))
            elif isinstance(ant, (int, float)) and not isinstance(ant, bool):
                r[var] = int(texto) if texto.lstrip("-").isdigit() else (float(texto.replace(",", ".")) if texto else 0)
            else:
                r[var] = texto
        for var, lista in self.radios.items():
            r[var] = next((int(rb.property("opcion")) for rb in lista if rb.isChecked()), r.get(var, 1))
        for var, w in self.checks.items():
            r[var] = w.isChecked()
        for var, w in self.combos.items():
            r[var] = w.currentData() if w.itemData(0) is not None else w.currentIndex() + 1
        return r

    def elegir(self, accion):
        if accion != SALIR:
            try:
                self.valores = self.leer()
            except (ValueError, TypeError) as e:
                mensaje(self, f"Revise los datos: {e}", error=True)
                return
        self.accion = accion
        self.accept() if accion != SALIR else self.reject()

    @classmethod
    def pedir(cls, padre, nombre_ui, valores, **k):
        d = cls(padre, nombre_ui, valores, **k)
        d.exec()
        return (d.accion, d.valores) if d.accion != SALIR else (SALIR, None)


def buscar_marca(destino, nombre=None):
    def f(dlg):
        c = Buscar.elegir(dlg, "Marcas", "marcas", "cod2", [("cod2", "Código"), ("nom2", "Marca")], "nom2")
        if c is not None:
            dlg.edit(destino).setText(str(c))
            if nombre and dlg.edit(nombre):
                dlg.edit(nombre).setText(a_texto(db.uno("SELECT nom2 FROM marcas WHERE cod2=%s", (c,))["nom2"]))
    return f


def buscar_modelo(destino):
    def f(dlg):
        c = Buscar.elegir(dlg, "Modelos", "tbautos", "cod1", [("cod1", "Código"), ("nom2", "Marca"),
                                                              ("nom1", "Modelo")], "nom2, nom1")
        if c is not None:
            dlg.edit(destino).setText(str(c))
    return f


# ======================================================================= relaciones (SET RELATION)
_COLUMNAS = {}


def columnas(tabla):
    if tabla not in _COLUMNAS:
        _COLUMNAS[tabla] = [r["column_name"] for r in db.consulta(
            "SELECT column_name FROM information_schema.columns WHERE table_schema='gestor' AND table_name=%s "
            "ORDER BY ordinal_position", (tabla,))]
    return _COLUMNAS[tabla]


# Nombres de campo que cambiaron en la migración y que los .FRX siguen usando
_ALIAS_CAMPO = {"cia_seg": {"nombre": "cia_nombre"}}


def relacionar(filas, alias, tabla, campo, pk, alias_extra=()):
    """SET RELATION TO <campo> INTO <tabla>: agrega `alias.columna` a cada fila (vacío si no hay)."""
    claves = list({f.get(campo) for f in filas} - {None, ""})
    idx = {}
    if claves:
        idx = {r[pk]: r for r in db.consulta(f"SELECT * FROM {tabla} WHERE {pk} = ANY(%s)", (claves,))}
    cols = columnas(tabla)
    extra = _ALIAS_CAMPO.get(tabla, {})
    for f in filas:
        r = idx.get(f.get(campo)) or {}
        for a in (alias,) + tuple(alias_extra):
            for c in cols:
                f[f"{a}.{c}"] = r.get(c)
            for c, otro in extra.items():
                f[f"{a}.{otro}"] = r.get(c)
    return filas


def estandar(filas, base=""):
    """Las relaciones de ABRE.PRG: autos (+ modelo y marca), clientes y compañía de seguros.
    `base` es el prefijo de los campos de la orden ('' si la orden es la tabla principal)."""
    relacionar(filas, "autos", "autos", f"{base}trmat", "aumat")
    relacionar(filas, "tbautos", "tbautos", "autos.aumodelo", "cod1")
    relacionar(filas, "marcas", "marcas", "autos.aumarca", "cod2")
    relacionar(filas, "clientes", "clientes", f"{base}clcod", "clcod")
    relacionar(filas, "cia_seg", "cia_seg", f"{base}cia_seg", "cia_seg")
    con_param(filas)
    return filas


def con_param(filas):
    p = db.uno("SELECT * FROM param ORDER BY id LIMIT 1") or {}
    for f in filas:
        for k, v in p.items():
            f[f"param.{k}"] = v
    return filas


def ordenes(where="TRUE", params=(), orden="ca_numero"):
    return db.consulta(f"SELECT * FROM ordenes WHERE {where} ORDER BY {orden}", params)


# ======================================================================= salida
def emitir(padre, accion, nombre, filas, variables=None, funciones=None, vacio="No hay datos para listar."):
    if not filas:
        mensaje(padre, vacio)
        return False
    rep = reporte.Reporte(nombre)
    if accion == IMPRIMIR:
        rep.imprimir(padre, filas, variables, funciones)
    else:
        rep.vista_previa(padre, filas, variables, funciones)
    return True


def _rango_orig(v, campo="orig"):
    """xorig 1..4 = ese origen; 5 = todos."""
    return ("TRUE", ()) if v.get("xorig", 5) == 5 else (f"{campo} = %s", (v["xorig"],))


# ======================================================================= listados
def entcli(padre, s):
    a, v = Parametros.pedir(padre, "medio4", {"dfecha": hoy() - dt.timedelta(10), "hfecha": hoy() - dt.timedelta(3)},
                            titulo="Entradas por clientes")
    if a == SALIR:
        return
    f = ordenes("ca_fecha BETWEEN %s AND %s", (v["dfecha"], v["hfecha"]), "clcod, ca_numero")
    emitir(padre, a, "entcli", estandar(f), v)


def salcli(padre, s):
    a, v = Parametros.pedir(padre, "medio4h", {"dfecha": hoy() - dt.timedelta(10), "hfecha": hoy() - dt.timedelta(3),
                                               "xformato": 1, "xorig": 1, "xtipo": 1}, titulo="Salidas por clientes")
    if a == SALIR:
        return
    w, p = _rango_orig(v)
    f = ordenes(f"cumplida BETWEEN %s AND %s AND {w}", (v["dfecha"], v["hfecha"]) + p, "clcod, ca_numero")
    emitir(padre, a, "salclih" if v["xformato"] == 2 else "salcli", estandar(f), v)


def _entradas(padre, titulo, extra, reportes):
    """ENTRADAD / ENTRADAS / ENTRADAZ / ENTRADAG: órdenes por fecha de entrada (xtipo 1) o salida (2)."""
    a, v = Parametros.pedir(padre, "medio4h", {"dfecha": hoy(), "hfecha": hoy(), "xorig": 5, "xformato": 1,
                                               "xtipo": 1}, titulo=titulo)
    if a == SALIR:
        return
    campo = "ca_fecha" if v["xtipo"] == 1 else "cumplida"
    w, p = _rango_orig(v)
    f = ordenes(f"{campo} BETWEEN %s AND %s AND {w} AND {extra}", (v["dfecha"], v["hfecha"]) + p)
    v["xtitulo"] = "ENTRADAS" if v["xtipo"] == 1 else "SALIDAS"
    emitir(padre, a, reportes[0] if v["xformato"] == 1 else reportes[1], estandar(f), v)


def entradad(padre, s):
    _entradas(padre, "Listado de clientes por fecha", "TRUE", ("orden_jj", "orden_jj"))


def entradas(padre, s):
    _entradas(padre, "Entradas/salidas por tipo de orden", "ca_fecha IS DISTINCT FROM cumplida", ("orden_r", "orden_d"))


def entradaz(padre, s):
    _entradas(padre, "Control previo de reparación", "TRUE", ("orden_rr", "orden_rr"))


def entradag(padre, s):
    _entradas(padre, "Situación previa de reparación", "cumplida IS NOT DISTINCT FROM cumplids",
              ("orden_rr", "orden_rr"))


def _cl01(padre, ui, campo, titulo, buscador):
    a, v = Parametros.pedir(padre, ui, {"cod1": 0, "zalta": 1}, titulo=titulo,
                            buscadores={"cli_lugar_1": buscador("cod1")})
    if a == SALIR:
        return
    f = db.consulta(f"SELECT * FROM autos WHERE {campo} = %s ORDER BY aumarca, aumodelo, aucod, aumat", (v["cod1"],))
    relacionar(f, "clientes", "clientes", "aucod", "clcod")
    relacionar(f, "tbautos", "tbautos", "aumodelo", "cod1")
    relacionar(f, "marcas", "marcas", "aumarca", "cod2")
    for r in f:
        for k in list(r):
            if "." not in k:
                r[f"autos.{k}"] = r[k]
    emitir(padre, a, "cli01a" if v["zalta"] == 2 else "cli01c", f, v)


def cl01mar(padre, s):
    _cl01(padre, "cl01marc", "aumarca", "Clientes por marca", lambda d: buscar_marca(d))


def cl01mod(padre, s):
    _cl01(padre, "cl01mod", "aumodelo", "Clientes por modelo", buscar_modelo)


def reppte(padre, s):
    a, v = Parametros.pedir(padre, "medio0_c", {"xcia_seg": 1}, titulo="Repuestos pendientes")
    if a == SALIR:
        return
    f = db.consulta("""SELECT l.*, o.cia_seg AS _cia FROM linord l JOIN ordenes o USING (ca_numero)
                        WHERE o.cumplida IS NULL AND coalesce(trim(l.campo1),'') <> '' AND coalesce(trim(l.lo_grupo),'') = ''""")
    for r in f:
        r["lo_tipo"] = r.pop("_cia")
    if v["xcia_seg"] is not None:
        f = [r for r in f if r["lo_tipo"] == v["xcia_seg"]]
    f.sort(key=lambda r: (r["lo_tipo"] or 0, r["ca_numero"], r["renglon"] or 0))
    relacionar(f, "ordenes", "ordenes", "ca_numero", "ca_numero", ("zzz",))
    emitir(padre, a, "reppte", estandar(f, "ordenes."), v)


def p_reptos(padre, s):
    a, v = Parametros.pedir(padre, "medio0_p", {"xcia_seg": 1, "xformato": 1}, titulo="Repuestos a recibir")
    if a == SALIR:
        return
    f = db.consulta("""SELECT o.cia_seg AS lo_tipo, o.orig, l.ca_numero, l.st_nombre, l.renglon
                         FROM linord l JOIN ordenes o USING (ca_numero)
                        WHERE l.fecha IS NULL AND o.orig = 2
                          AND (%s::int IS NULL OR o.cia_seg = %s::int)
                        ORDER BY o.cia_seg, l.ca_numero, l.renglon""", (v["xcia_seg"], v["xcia_seg"]))
    relacionar(f, "ordenes", "ordenes", "ca_numero", "ca_numero")
    emitir(padre, a, f"p_repto{v['xformato']}", estandar(f, "ordenes."), v)


def entsal(padre, s):
    a, v = Parametros.pedir(padre, "es_medio", {"xes": 1, "xformato": 1, "xdmarca": 1, "xhmarca": 999,
                                                "ydmodelo": "", "yhmodelo": "", "dfecha": hoy(), "hfecha": hoy()},
                            titulo="Entradas / salidas",
                            buscadores={"main_1": buscar_marca("xdmarca", "ydmodelo"),
                                        "main_1_2": buscar_marca("xhmarca", "yhmodelo")})
    if a == SALIR:
        return
    rango = (v["dfecha"], v["hfecha"])
    if v["xes"] == 1:
        f = ordenes("trfecrec BETWEEN %s AND %s", rango)
    elif v["xes"] == 2:
        f = ordenes("cumplida BETWEEN %s AND %s", rango)
    else:
        f = [{**r, "tipo": 1} for r in ordenes("trfecrec BETWEEN %s AND %s", rango)] + \
            [{**r, "tipo": 2} for r in ordenes("cumplida BETWEEN %s AND %s", rango)]
    relacionar(f, "autos", "autos", "trmat", "aumat")
    for r in f:
        r["cod1"], r["cod2"] = r["autos.aumodelo"], r["autos.aumarca"]
    f = [r for r in f if v["xdmarca"] <= (r["cod2"] or 0) <= v["xhmarca"]]
    if not f:
        mensaje(padre, "No hay coches en esas fechas.")
        return
    # DESTINO2: cantidad de coches distintos por marca
    por_marca = {}
    for r in f:
        por_marca.setdefault(r["cod2"], set()).add(r["trmat"])
    v["xautos"] = sum(len(x) for x in por_marca.values())
    for r in f:
        r["destino2.cant"] = len(por_marca[r["cod2"]])
        r["destino2.cod2"] = r["cod2"]
    f.sort(key=lambda r: (r["cod2"] or 0, r["cod1"] or 0, r["ca_numero"]))
    for r in f:
        for k in [k for k in r if "." not in k]:
            r[f"ordenes.{k}"] = r[k]
    estandar(f)
    nombre = "entsalt" if v["xes"] == 3 else {1: "es_histo", 2: "es_desgl", 3: "es_resum", 4: "entsal"}[v["xformato"]]
    emitir(padre, a, nombre, f, v)


def _pivot_meses(filas, clave):
    """Arma las columnas mes01..mes12 de ES_ANUAL / A_XCIA: los primeros 12 meses (aaaamm) con datos."""
    meses = sorted({r["aamm"] for r in filas})[:12]
    col = {m: f"mes{i:02d}" for i, m in enumerate(meses, start=1)}
    salida = {}
    for r in filas:
        if r["aamm"] not in col:
            continue
        k = r[clave]
        s = salida.setdefault(k, {**{f"mes{i:02d}": 0 for i in range(1, 13)}, "cant": 0, "total": 0, clave: k})
        s.update({c: r[c] for c in r if c not in ("aamm", "cant")})
        s[col[r["aamm"]]] += r["cant"]
        s["cant"] += r["cant"]
    lit = meses + ["000000"] * (12 - len(meses))
    return list(salida.values()), {"LIT": lambda n: lit[int(n) - 1] if 1 <= int(n) <= 12 else "000000"}


def es_anual(padre, s, ui="es_anual", formato_fijo=None, titulo="Entradas/salidas anual"):
    a, v = Parametros.pedir(padre, ui, {"xes": 1, "xformato": 1, "xdmarca": 1, "xhmarca": 999, "dfecha": hoy(),
                                        "hfecha": hoy(), "xor1": True, "xor2": True, "xor3": True, "xor4": True},
                            titulo=titulo, buscadores={"main_1": buscar_marca("xdmarca"),
                                                       "main_1_2": buscar_marca("xhmarca")})
    if a == SALIR:
        return
    origenes = [n for n in (1, 2, 3, 4) if v[f"xor{n}"]]
    fecha = "ca_fecha" if v["xes"] == 1 else "cumplida"
    # PRUEBA: un movimiento por coche y fecha de entrada; PRUEBA1: un coche por mes
    movs = db.consulta(f"""SELECT DISTINCT ON (trmat, ca_fecha) trmat, orig, {fecha} AS fecha
                             FROM ordenes WHERE ca_fecha BETWEEN %s AND %s ORDER BY trmat, ca_fecha, ca_numero DESC""",
                       (v["dfecha"], v["hfecha"]))
    pares = {(m["trmat"], m["fecha"].strftime("%Y%m")) for m in movs
             if m["orig"] in origenes and m["fecha"] and m["trmat"]}
    f = [{"trmat": t, "aamm": am, "cant": 1} for t, am in sorted(pares)]
    relacionar(f, "autos", "autos", "trmat", "aumat")
    f = [{"aamm": r["aamm"], "cant": 1, "aumodelo": r["autos.aumodelo"] or 0, "aumarca": r["autos.aumarca"] or 0}
         for r in f if v["xdmarca"] <= (r["autos.aumarca"] or 0) <= v["xhmarca"]]
    if not f:
        mensaje(padre, "No hay datos para listar.")
        return
    filas, funciones = _pivot_meses(f, "aumodelo")
    tot_marca = {}
    for r in filas:
        tot_marca[r["aumarca"]] = tot_marca.get(r["aumarca"], 0) + r["cant"]
    for r in filas:
        r["orden"] = 10000 - tot_marca[r["aumarca"]]
    filas.sort(key=lambda r: (r["orden"], r["aumarca"], r["aumodelo"]))
    relacionar(filas, "tbautos", "tbautos", "aumodelo", "cod1")
    v["xtotal"] = sum(r["cant"] for r in filas)
    v["xtitulo"] = "Ordenes comprendidas: " + "".join(
        n for n, ok in zip(("Taller ", "Seguros ", "Garantia ", "Reclamos "), (v[f"xor{i}"] for i in (1, 2, 3, 4))) if ok)
    formato = formato_fijo or v["xformato"]
    emitir(padre, a, "es_anuad" if formato == 2 else "es_anual", filas, v, funciones)


def xanio(padre, s):
    es_anual(padre, s, ui="xa_anual", formato_fijo=1, titulo="Por año del coche")


def a_xcia(padre, s):
    a, v = Parametros.pedir(padre, "medio10", {"dfecha": hoy(), "hfecha": hoy(), "xes": 1},
                            titulo="Anual por compañía")
    if a == SALIR:
        return
    fecha = "ca_fecha" if v["xes"] == 1 else "cumplida"
    movs = db.consulta(f"""SELECT DISTINCT trmat, cia_seg, ca_fecha, {fecha} AS fecha FROM ordenes
                            WHERE ca_fecha BETWEEN %s AND %s AND orig = 2 AND NOT ca_numero BETWEEN 11000 AND 14999""",
                       (v["dfecha"], v["hfecha"]))
    cuenta = {}
    for m in movs:
        if m["fecha"]:
            k = (m["cia_seg"], m["fecha"].strftime("%Y%m"))
            cuenta[k] = cuenta.get(k, 0) + 1
    f = [{"cia_seg": c, "aamm": am, "cant": n} for (c, am), n in cuenta.items()]
    filas, funciones = _pivot_meses(f, "cia_seg")
    filas.sort(key=lambda r: (r["cia_seg"] is None, r["cia_seg"] or 0))
    relacionar(filas, "cia_seg", "cia_seg", "cia_seg", "cia_seg")
    emitir(padre, a, "a_xcia", filas, v, funciones)


def lcoments(padre, s):
    d = hoy()
    a, v = Parametros.pedir(padre, "medio9", {"dfecha": d.replace(day=1), "hfecha": d, "dclie": 0, "hclie": 999999,
                                              "xformato": 1}, titulo="Listado de llamadas")
    if a == SALIR:
        return
    f = db.consulta("""SELECT c.*, CASE WHEN coalesce(trim(cl.clape),'') <> '' THEN trim(cl.clape)||' '||trim(cl.clnom)
                                        ELSE trim(coalesce(cl.clnom,'')) END AS cl_nombre
                         FROM coments c LEFT JOIN clientes cl ON cl.clcod = c.clicod
                        WHERE c.orig = 9 AND c.concreta AND c.ca_fecha BETWEEN %s AND %s AND c.clicod BETWEEN %s AND %s
                        ORDER BY 2""", (v["dfecha"], v["hfecha"], v["dclie"], v["hclie"]))
    f.sort(key=lambda r: (r["cl_nombre"] or "", kf(r["ca_fecha"]), r["ing_time"] or ""))
    relacionar(f, "clientes", "clientes", "clicod", "clcod")
    emitir(padre, a, "lcomentr" if v["xformato"] == 2 else "lcoments", f, v)


def rreclamo(padre, s):
    a, v = Parametros.pedir(padre, "medio6", {"dfecha": dt.date(2001, 1, 1), "hfecha": hoy(), "dcodigo": "",
                                              "hcodigo": "", "lrecla": 1}, titulo="Reclamos")
    if a == SALIR:
        return
    if v["lrecla"] in (4, 5):
        mensaje(padre, "Esta opción no tenía listado en el sistema original.")
        return
    f = db.consulta("""SELECT l.ca_numero, l.st_codigo, l.st_nombre, o.ca_fecha FROM linord l
                         JOIN ordenes o USING (ca_numero)
                        WHERE l.lo_tipo = 7 AND o.ca_fecha BETWEEN %s AND %s""", (v["dfecha"], v["hfecha"]))
    def cod(r):
        try:
            return int(str(r["st_codigo"]).strip())
        except ValueError:
            return 0
    if v["lrecla"] in (1, 2):
        f.sort(key=lambda r: (cod(r), r["ca_numero"]))
        relacionar(f, "ordenes", "ordenes", "ca_numero", "ca_numero")
        estandar(f, "ordenes.")
        odato = {str(r["st_codigo"]).strip(): r for r in db.consulta("SELECT * FROM odato WHERE lo_tipo = 7")}
        for r in f:
            o = odato.get(str(r["st_codigo"]).strip()) or {}
            for c in columnas("odato"):
                r[f"odato.{c}"] = o.get(c)
        emitir(padre, a, f"rrecla{v['lrecla']}", f, v)
        return
    # lrecla 3: planilla con una columna por motivo (R01..R25) y su abreviatura de título (T01, T01A...)
    for o in db.consulta("SELECT st_codigo, lo_abrev FROM odato WHERE lo_tipo = 7"):
        try:
            n = int(str(o["st_codigo"]).strip())
        except ValueError:
            continue
        ab = (o["lo_abrev"] or "").ljust(10)
        v[f"t{n:02d}"], v[f"t{n:02d}a"] = ab[:5], ab[5:10]
    for i in range(1, 31):
        v.setdefault(f"t{i:02d}", " " * 5)
        v.setdefault(f"t{i:02d}a", " " * 5)
    for r in f:
        for i in range(0, 26):
            r[f"r{i:02d}"] = 0
        if 0 <= cod(r) <= 25:
            r[f"r{cod(r):02d}"] = 1
    f.sort(key=lambda r: (kf(r["ca_fecha"]), r["ca_numero"]))
    emitir(padre, a, "rrecla3", f, v)


def rcobro(padre, s):
    if not s.puede("u_cobros"):
        mensaje(padre, "No tiene permiso para ver los cobros.")
        return
    a, v = Parametros.pedir(padre, "medio12", {"xtipo1": True, "xtipo2": True, "xtipo3": True, "xtipo4": True},
                            titulo="Órdenes al cobro")
    if a == SALIR:
        return
    origenes = [n for n in (1, 2, 3, 4) if v[f"xtipo{n}"]]
    f = db.consulta("""SELECT o.*, c.cobrado AS _cobrado
                         FROM ordenes o LEFT JOIN (SELECT ca_numero, sum(ca_monto) AS cobrado FROM cobros GROUP BY 1) c
                              USING (ca_numero)
                        WHERE o.orig = ANY(%s) ORDER BY o.ca_numero""", (origenes,))
    filas = []
    for r in f:
        cobrado = r.pop("_cobrado")
        r["importe"] = num(r["monto"]) - num(cobrado) if cobrado is not None else r["monto"]
        if num(r["importe"]) <= 0 and num(r["monto"]) > 0:
            continue
        r["observa"] = r["observa1"]
        if not (r["factura"] or "").strip():
            r["factura"] = "."
        filas.append(r)
    emitir(padre, a, "rcobro", estandar(filas), v)


def salpre(padre, s):
    a, v = Parametros.pedir(padre, "msalpre", {"hfecha": hoy() + dt.timedelta(1), "xformato": 1},
                            titulo="Previstas particulares")
    if a == SALIR:
        return
    f = ordenes("trfecent <= %s AND cumplida IS NULL", (v["hfecha"],))
    for r in f:
        r["ordenes.orig"] = r["orig"]
        r["orig"] = 2 if r["orig"] == 2 else 1
    if v["xformato"] == 2:
        f = [r for r in f if r["orig"] == 1]
    elif v["xformato"] == 3:
        f = [r for r in f if r["orig"] == 2]
    f.sort(key=lambda r: (r["orig"], kf(r["trfecent"]), r["ca_numero"]))
    emitir(padre, a, "salpre", estandar(f), v)


def entregas(padre, s):
    a, v = Parametros.pedir(padre, "medio4", {"dfecha": hoy(), "hfecha": fin_de_mes(hoy())},
                            titulo="Previstas seguros")
    if a == SALIR:
        return
    f = ordenes("trfecent BETWEEN %s AND %s AND orig = 2", (v["dfecha"], v["hfecha"]),
                "trfecent, cia_seg, trhorent, ca_numero")
    emitir(padre, a, "entregas", estandar(f), v)


def _por_cia(padre, titulo, where, reporte_):
    a, v = Parametros.pedir(padre, "medio4c", {"dfecha": hoy().replace(day=1), "hfecha": hoy(), "xcia_seg": 1},
                            titulo=titulo)
    if a == SALIR:
        return
    f = ordenes(f"orig = 2 AND (%s::int IS NULL OR cia_seg = %s::int) AND {where}",
                (v["xcia_seg"], v["xcia_seg"], v["dfecha"], v["hfecha"]), "cia_seg, ca_fecha, ca_numero")
    emitir(padre, a, reporte_, estandar(f), v)


def xcia(padre, s):
    _por_cia(padre, "Órdenes por compañía", "ca_fecha BETWEEN %s AND %s", "xcia")


def xciaya(padre, s):
    _por_cia(padre, "Órdenes por compañía, montos (egresos)",
             "cumplida BETWEEN %s AND %s AND cumplida IS DISTINCT FROM ca_fecha "
             "AND (coalesce(mobra1,0) <> 0 OR coalesce(mobra2,0) <> 0)", "xciaya")


def xciaya2(padre, s):
    _por_cia(padre, "Órdenes por compañía, montos (ingresos)", "ca_fecha BETWEEN %s AND %s", "xciaya2")


SIN_CASEY = "NOT ca_numero BETWEEN 11000 AND 15000"


def segurot(padre, s):
    a, v = Parametros.pedir(padre, "mediot_s", {"xtipo": 1, "xcia_seg": 1}, titulo="Planilla por status y compañía")
    if a == SALIR:
        return
    f = ordenes(f"orig = 2 AND status_s = %s AND (%s::int IS NULL OR cia_seg = %s::int) AND {SIN_CASEY}",
                (v["xtipo"], v["xcia_seg"], v["xcia_seg"]), "cia_seg, ca_numero")
    emitir(padre, a, "segurot", estandar(f), v)


def lcobro(padre, s):
    a, v = Parametros.pedir(padre, "medio0x", {}, titulo="Cobranzas previstas")
    if a == SALIR:
        return
    f = ordenes(f"orig = 2 AND status_s = 7 AND {SIN_CASEY}")
    for r in f:
        r["s_fecha7"] = r["s_fecha7"] or FIN_DE_LOS_TIEMPOS
    f.sort(key=lambda r: (r["s_fecha7"], r["cia_seg"] or 0))
    emitir(padre, a, "lcobro", estandar(f), v)


_ORDEN_SITUACION = {
    1: lambda r: (r["ca_numero"],),
    2: lambda r: (r["cia_seg"] or 0,),
    3: lambda r: (r["cia_seg"] or 0,),
    5: lambda r: (kf(r["trfecent"]), r["cia_seg"] or 0, r["trhorent"] or ""),
    6: lambda r: (r["cia_seg"] or 0, kf(r["cumplida"])),
    7: lambda r: (r["cia_seg"] or 0, kf(r["cumplida"])),
}


def situacio(padre, s):
    a, v = Parametros.pedir(padre, "medio0", {}, titulo="Planilla de situación")
    if a == SALIR:
        return
    f = ordenes("orig = 2 AND status_s IS DISTINCT FROM 9")
    for st in range(1, 8):
        grupo = [r for r in f if r["status_s"] == st]
        if st == 4:
            grupo.sort(key=lambda r: kf(r["trfecent"]), reverse=True)
        else:
            grupo.sort(key=_ORDEN_SITUACION[st])
        for i, r in enumerate(grupo, start=1):
            r["seccion"] = i
    f.sort(key=lambda r: (r["status_s"] or 0, r["seccion"] or 0))
    emitir(padre, a, "situacio", estandar(f), v)


def xaig(padre, s):
    a, v = Parametros.pedir(padre, "medio20", {}, titulo="Informe semanal AIG")
    if a == SALIR:
        return
    f = ordenes("orig = 2 AND cia_seg = 6 AND status_s < 5", (), "cia_seg, ca_fecha, ca_numero")
    if not f:
        mensaje(padre, "No hay órdenes de AIG en curso.")
        return
    ruta, _ = QFileDialog.getSaveFileName(padre, "Guardar informe AIG", "INF-AIG.xlsx", "Excel (*.xlsx)")
    if not ruta:
        return
    from openpyxl import Workbook
    wb = Workbook()
    hoja = wb.active
    hoja.title = "INF-AIG"
    hoja.append(["CA_NUMERO", "SNIESTRO", "TRMAT", "TRFECENT"])
    for r in f:
        hoja.append([r["ca_numero"], r["sniestro"], r["trmat"], r["trfecent"]])
    wb.save(ruta)
    mensaje(padre, f"Se exportaron {len(f)} órdenes a {ruta}.")


# Botón de LISTADO.UI -> función
LISTADOS = {
    "l_opera_1": entcli, "l_opera_1_2": salcli, "l_opera_1_3": entradad, "esanual_1": xanio,
    "main_1": cl01mar, "main_2": cl01mod, "l_opera_1_4": reppte, "l_opera_1_5": p_reptos,
    "main_1_2": entsal, "esanual_1_2": es_anual, "main_1_3": lcoments, "main_1_4": rreclamo,
    "l_opera_1_6": rcobro, "l_opera_1_7": entradas, "l_opera_1_8": salpre, "l_opera_1_9": entregas,
    "l_opera_1_10": xcia, "l_opera_1_11": xciaya, "l_opera_1_12": a_xcia, "l_opera_1_13": segurot,
    "l_opera_1_14": lcobro, "l_opera_1_15": situacio, "l_opera_1_16": entradaz, "l_opera_1_17": xaig,
    "l_opera_1_18": xciaya2, "l_opera_1_19": entradag,
}


class Listados(QDialog):
    """Pantalla LISTADO: un botón por listado, como en FoxPro."""

    def __init__(self, padre, sesion):
        super().__init__(padre)
        self.sesion = sesion
        self.setWindowTitle(f"Listados — {TITULO}")
        self.ui = pantalla.cargar("listado", self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.ui)
        self.setFixedSize(self.ui.size())
        for nombre, funcion in LISTADOS.items():
            pantalla.hijo(self.ui, nombre).clicked.connect(lambda _=False, f=funcion: self.correr(f))
        pantalla.hijo(self.ui, "tabla_1").clicked.connect(self.reject)

    def correr(self, funcion):
        try:
            funcion(self, self.sesion)
        except Exception as e:  # el listado no debe tirar abajo la aplicación
            mensaje(self, f"No se pudo emitir el listado:\n{e}", error=True)
            raise


# ======================================================================= reportes de la orden
def hoja_de_ruta(padre, orden, nombre, ui="medio0_o", solo_sin_grupo=False, relleno=None, xtipo_fijo=None,
                 solo_vista=False, por_grupo=False):
    """HR_*.PRG: las líneas de la orden (filtradas por tasación según xtipo) con los datos de la orden.
    `relleno` = RE_Y: se agregan renglones vacíos (grupo Z) hasta completar la hoja."""
    if xtipo_fijo is None:
        a, v = Parametros.pedir(padre, ui, {"xtipo": 1, "xformato": 1}, titulo=f"Orden {orden.get('ca_numero')}")
        if a == SALIR:
            return
    else:
        a, v = Parametros.pedir(padre, ui, {}, titulo=f"Orden {orden.get('ca_numero')}")
        if a == SALIR:
            return
        v["xtipo"] = xtipo_fijo
    if solo_vista:
        a = VISTA
    lineas = db.consulta("SELECT * FROM linord WHERE ca_numero = %s ORDER BY renglon, id", (orden["ca_numero"],))
    tas = lambda r: (r.get("lo_tas") or "").strip()
    if v["xtipo"] == 1:
        lineas = [r for r in lineas if not tas(r)]
    elif v["xtipo"] == 2:
        lineas = [r for r in lineas if tas(r)]
    grupo = lambda r: (r.get("lo_grupo") or "").strip()
    if solo_sin_grupo:
        lineas = [r for r in lineas if not grupo(r)]
    if relleno:
        if not lineas:
            lineas = [{}]
        lineas = [r for r in lineas if grupo(r) not in ("A", "C")]
        for r in lineas:
            if not grupo(r):
                r["lo_grupo"] = "Z"
        faltan = (-len(lineas)) % relleno
        lineas += [{"lo_grupo": "Z"} for _ in range(faltan)]
        por_grupo = True
    if por_grupo:
        lineas.sort(key=lambda r: grupo(r))   # sort estable: respeta el renglón dentro del grupo
    filas = []
    for r in lineas:
        f = {**{c: None for c in columnas("linord")}, **r}
        for k, val in orden.items():
            f[f"ordenes.{k}"] = val
        f["cia_seg"] = orden.get("cia_seg")
        filas.append(f)
    estandar(filas, "ordenes.")
    variables = {**{k: val for k, val in orden.items() if "." not in k}, **v}
    return emitir(padre, a, nombre, filas, variables, vacio="La orden no tiene renglones para este listado.")


def reporte_orden(padre, boton, orden):
    """Botones de reportes de la pantalla ÓRDENES (ORDENES.SPR)."""
    cia, orig = orden.get("cia_seg"), orden.get("orig")
    if boton == "xhr_1":
        if cia in (1, 13):
            return hoja_de_ruta(padre, orden, "hr_bse", "medio0_s", solo_sin_grupo=True)
        return hoja_de_ruta(padre, orden, "hr_cias", "medio0_s", por_grupo=True)
    if boton == "hr_1":
        if cia == 1:
            return hoja_de_ruta(padre, orden, "hr_bse", "medio0_s", solo_sin_grupo=True)
        return hoja_de_ruta(padre, orden, "hr_cias", "medio0_s", por_grupo=True)
    if boton in ("xhr_2", "hr_1_3"):
        return hoja_de_ruta(padre, orden, "hr_int", "medio0_s", solo_sin_grupo=True)
    if boton == "xhr_3":
        if orig == 4:
            return hoja_de_ruta(padre, orden, "hr_order", relleno=18)
        if orig == 1:
            return hoja_de_ruta(padre, orden, "hr_ordep", relleno=15)
        return hoja_de_ruta(padre, orden, "hr_orden", relleno=28)
    if boton == "hr_1_2":
        if orig == 4:
            return hoja_de_ruta(padre, orden, "hr_order", relleno=18)
        return hoja_de_ruta(padre, orden, "hr_orden", relleno=28)
    if boton == "xhr_1_2":
        return hoja_de_ruta(padre, orden, "hr_cons", "medioc_s", solo_sin_grupo=True, solo_vista=True)
    if boton == "extr_btn_1":
        return hoja_de_ruta(padre, orden, "hr_extrs", "medio0", relleno=28, xtipo_fijo=1)


# ======================================================================= impresiones de las fichas
def fcliente(padre, clcod):
    """FCLIENTE.PRG: ficha impresa del cliente con sus vehículos."""
    f = db.consulta("SELECT * FROM autos WHERE aucod = %s ORDER BY aumat", (clcod,))
    if not f:   # sin autos igual se imprime la ficha del cliente
        f = [{"aucod": clcod}]
    relacionar(f, "marcas", "marcas", "aumarca", "cod2")
    relacionar(f, "tbautos", "tbautos", "aumodelo", "cod1")
    relacionar(f, "clientes", "clientes", "aucod", "clcod")
    relacionar(f, "tblocal", "tblocal", "clientes.cllocal", "cod1")
    rep = reporte.Reporte("fcliente")
    rep.imprimir(padre, f)


def lcliente(padre, s=None):
    """LCLIENTE.PRG: listado de clientes por código, alfabético o con sus vehículos."""
    def marca(dlg):
        c = Buscar.elegir(dlg, "Marcas", "marcas", "cod2", [("cod2", "Código"), ("nom2", "Marca")], "nom2")
        if c is not None:
            dlg.edit("xmarca").setText(str(c))
    a, v = Parametros.pedir(padre, "lcliente", {"xformato": 1, "xcual": 1, "xmarca": 1},
                            titulo="Listado de clientes", buscadores={"main_1": marca})
    if a == SALIR:
        return
    if v["xformato"] in (1, 2):
        # El CLIENTE1.FRX original era un esqueleto (solo el título): este listado se diseñó de nuevo
        # (pedido de Fernando, 1.0.6) con código, nombre, dirección, teléfonos y localidad.
        f = db.consulta("SELECT * FROM clientes")
        relacionar(f, "tblocal", "tblocal", "cllocal", "cod1")
        con_param(f)
        for r in f:
            ape, nom, emp = ((r.get(c) or "").strip() for c in ("clape", "clnom", "clempre"))
            r["nombre"] = ", ".join(x for x in (ape, nom) if x) or emp
            if emp and (ape or nom):
                r["nombre"] += f" ({emp})"
            r["telefonos"] = " / ".join(t for t in ((r.get("cltel1") or "").strip(), (r.get("cltel2") or "").strip()) if t)
            r["localidad"] = (r.get("tblocal.nom1") or "").strip()
        if v["xformato"] == 1:
            f.sort(key=lambda r: r["clcod"])
            v["xtitulo"] = "LISTADO DE CLIENTES POR CÓDIGO"
        else:
            f.sort(key=lambda r: (r["nombre"].upper(), r["clcod"]))
            v["xtitulo"] = "LISTADO ALFABÉTICO DE CLIENTES"
        return emitir(padre, a, "lclientes", f, v)
    w, p = ("aumarca = %s", (v["xmarca"],)) if v["xcual"] == 1 else ("TRUE", ())
    f = db.consulta(f"""SELECT a.*, trim(coalesce(c.clape,''))||' '||trim(coalesce(c.clnom,'')) AS clnombre
                          FROM autos a LEFT JOIN clientes c ON c.clcod = a.aucod WHERE {w}""", p)
    f.sort(key=lambda r: (r["clnombre"], r["aucod"] or 0))
    relacionar(f, "clientes", "clientes", "aucod", "clcod")
    relacionar(f, "tbautos", "tbautos", "aumodelo", "cod1")
    emitir(padre, a, "cliente2", f, v)


# Botón de imprimir de las fichas (asistente de FoxPro: REPORT FORM <tabla>)
_REPORTE_TABLA = {"deptos": "deptos", "marcas": "marcas", "tbautos": "modelos", "tblocal": "tblocal",
                  "recepcio": "recepcio", "odato": "odato", "clientes": "clientes", "autos": "autos",
                  "cia_seg": "cia_seg", "ordenes": "ordenes"}


def _pdialog(padre):
    """El PDIALOG del asistente de FoxPro: qué registros (el actual o todos) y adónde (impresora o pantalla)."""
    from PySide6.QtWidgets import QDialogButtonBox, QGroupBox, QHBoxLayout
    d = QDialog(padre)
    d.setWindowTitle(f"Imprimir — {TITULO}")
    lay = QHBoxLayout()
    grupos = []
    for titulo, opciones in (("Registros", ("Registro actual", "Todos")), ("Salida", ("Impresora", "Pantalla"))):
        caja = QGroupBox(titulo)
        v = QVBoxLayout(caja)
        g = QButtonGroup(d)
        for i, t in enumerate(opciones):
            rb = QRadioButton(t)
            rb.setChecked(i == 0)
            g.addButton(rb, i)
            v.addWidget(rb)
        grupos.append(g)
        lay.addWidget(caja)
    raiz = QVBoxLayout(d)
    raiz.addLayout(lay)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.accepted.connect(d.accept)
    bb.rejected.connect(d.reject)
    raiz.addWidget(bb)
    if d.exec() != QDialog.Accepted:
        return None
    return grupos[0].checkedId() == 0, (IMPRIMIR if grupos[1].checkedId() == 0 else VISTA)


def imprimir_tabla(ficha, opciones=None):
    nombre = _REPORTE_TABLA.get(ficha.tabla)
    if nombre is None:
        mensaje(ficha, "Esta tabla no tenía listado en el sistema original.")
        return
    opciones = opciones or _pdialog(ficha)
    if opciones is None:
        return
    solo_actual, accion = opciones
    if solo_actual:
        if not ficha.registro or ficha.agregando:
            return
        cond, p = ficha._uno_solo(ficha.registro[ficha.pk])
        f = db.consulta(f"SELECT * FROM {ficha.tabla} WHERE {cond}", p)
    else:
        where = f"WHERE {ficha.filtro}" if ficha.filtro else ""
        # El reporte de modelos agrupa por marca: ordenado solo por código repetía la marca en cada renglón.
        orden = "cod2, cod1" if ficha.tabla == "tbautos" else ficha.orden
        f = db.consulta(f"SELECT * FROM {ficha.tabla} {where} ORDER BY {orden}", ficha.params)
    if ficha.tabla == "autos":
        relacionar(f, "tbautos", "tbautos", "aumodelo", "cod1")
        relacionar(f, "marcas", "marcas", "aumarca", "cod2")
        relacionar(f, "clientes", "clientes", "aucod", "clcod")
    elif ficha.tabla == "clientes":
        relacionar(f, "tblocal", "tblocal", "cllocal", "cod1")
    elif ficha.tabla == "ordenes":
        estandar(f)
    for r in f:   # los reportes del asistente usan los campos relacionados sin alias
        for k, val in list(r.items()):
            if "." in k:
                r.setdefault(k.split(".", 1)[1], val)
    emitir(ficha, accion, nombre, f)
