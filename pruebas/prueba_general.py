"""Prueba general de GESTOR CLS sobre una base recién instalada (solo catálogos).

Corre las pantallas reales (sin mostrarlas) y genera los reportes como PDF en pruebas\salida.
MODIFICA LA BASE: usar solo con la base de prueba que crea crear_base_prueba.py.

    python pruebas\crear_base_prueba.py CLAVE_DE_POSTGRES
    set PGPASSWORD=CLAVE_DE_POSTGRES
    python pruebas\prueba_general.py
"""
from arnes import *
if "dbname=gestor " in os.environ["GESTOR_DSN"] + " ":
    sys.exit("Esta prueba modifica datos: no se corre contra la base real «gestor».")
import datetime as dt
from decimal import Decimal
import db, seguridad, modulos, ordenes, listados, usuarios, companias, ficha, pantalla, reporte
from PySide6.QtWidgets import QPushButton, QLineEdit, QCheckBox, QPlainTextEdit, QLabel
from PySide6.QtCore import Qt

HOY = dt.date.today()
S = sesion()
assert S, "no entra SUPERVISOR"
X = {}   # estado compartido entre casos

def uno(sql, p=()):
    return db.uno(sql, p)

def poner(f, col, v):
    w = f.campos[col]
    if isinstance(w, list):
        for rb in w:
            rb.setChecked(rb.property("opcion") == str(v))
    elif isinstance(w, QCheckBox):
        w.setChecked(bool(v))
    elif isinstance(w, QPlainTextEdit):
        w.setPlainText(str(v))
    else:
        w.setText(str(v))

def abrir_tabla(n, ses=S):
    cap = {}
    guion(lambda d: isinstance(d, ficha.Ficha), lambda d: cap.__setitem__("f", d) or 0)
    modulos.abrir_tabla(None, ses, n)
    return cap["f"]

def errores():
    return [m for t, m in MENSAJES if t in ("warning", "critical")]

# =========================================================== 1. LOGIN Y USUARIOS
print("\n== Login y usuarios")

@caso("Login correcto por la pantalla CLAVE (minúsculas)")
def _():
    import main
    l = main.Login()
    l.usu.setText("supervisor"); l.pwd.setText("super")
    pantalla.hijo(l.ui, "mklave_1").click()
    assert l.sesion and l.sesion.usuario == "SUPERVISOR", "no aceptó"
_()

@caso("Login con clave incorrecta lo rechaza")
def _():
    import main
    l = main.Login()
    l.usu.setText("SUPERVISOR"); l.pwd.setText("mal")
    pantalla.hijo(l.ui, "mklave_1").click()
    assert l.sesion is None and "incorrectos" in (ultimo_msg() or ""), MENSAJES
_()

@caso("Menú principal: abre los 5 módulos y los 10 ítems del menú Tablas")
def _():
    import main
    v = main.VentanaPrincipal(S)
    for i in range(1, 6):
        pantalla.hijo(v.ui, f"main_{i}").click()
    acciones = [a for m in v.menuBar().actions() for a in m.menu().actions() if not a.isSeparator()]
    for a in acciones:
        if a.text().replace("&", "") in ("Salir", "Acerca de", "Cambiar mi clave…"):
            continue
        a.trigger()
    assert not errores(), errores()
    abiertos = set(DIALOGOS)
    for n in ("FichaAutos", "FichaClientes", "FichaOrdenes", "Listados", "Tablas", "FichaUsuarios", "FichaCompanias",
              "FichaLocalidad", "FichaModelo", "FichaParametros"):
        assert n in abiertos, f"no se abrió {n}"
    return f"{len(acciones)} ítems de menú"
_()

@caso("Usuarios: alta de MOSTRADOR con permisos limitados y clave")
def _():
    u = usuarios.FichaUsuarios(None, S)
    u.alta()
    poner(u, "usuario", "mostrador"); poner(u, "nusuario", "Mostrador")
    for p in ("uc_alt", "uc_mod", "ua_alt", "ua_mod", "uo_alt", "uo_mod", "uo_rep"):
        poner(u, p, True)
    poner(u, "uo_rec", 1); poner(u, "uh_p", 1)
    u.clave.setText("CLAVE1")
    u.grabar()
    assert not errores(), errores()
    r = uno("SELECT * FROM usuarios WHERE usuario='MOSTRADOR'")
    assert r and r["uc_alt"] and not r["uc_bor"] and r["uo_rec"] == 1, r
    s2 = seguridad.ingresar("mostrador", "clave1")
    assert s2 and s2.puede("uc_alt") and not s2.puede("uh_per"), "no entra con la clave nueva"
    X["mostrador"] = s2
_()

@caso("Usuarios: clave de menos de 4 caracteres y alta sin clave rechazadas")
def _():
    u = usuarios.FichaUsuarios(None, S)
    u.alta(); poner(u, "usuario", "X1"); u.grabar()
    assert "clave" in (ultimo_msg() or "").lower(), MENSAJES
    u.alta(); poner(u, "usuario", "X1"); u.clave.setText("AB"); u.grabar()
    assert "4 caracteres" in (ultimo_msg() or ""), MENSAJES
    assert not uno("SELECT 1 AS x FROM usuarios WHERE usuario='X1'")
_()

@caso("Usuarios: SUPERVISOR no puede quitarse el permiso de administrar ni borrarse")
def _():
    u = usuarios.FichaUsuarios(None, S)
    u.ir_a("SUPERVISOR"); poner(u, "uh_per", False); u.grabar()
    assert "sí mismo" in (ultimo_msg() or ""), MENSAJES
    u.ir_a("SUPERVISOR"); u.borrar()
    assert "entró" in (ultimo_msg() or ""), MENSAJES
    assert uno("SELECT uh_per FROM usuarios WHERE usuario='SUPERVISOR'")["uh_per"]
_()

@caso("Usuarios: con «solo cambia clave» solo ve su usuario y cambia su clave")
def _():
    db.ejecutar("UPDATE usuarios SET uh_per = true WHERE usuario='MOSTRADOR'")
    s2 = seguridad.ingresar("MOSTRADOR", "CLAVE1")
    u = usuarios.FichaUsuarios(None, s2)
    assert u.pks == ["MOSTRADOR"], u.pks
    u.alta()
    assert "propia clave" in (ultimo_msg() or ""), MENSAJES
    u.clave.setText("NUEVA2"); u.grabar()
    assert seguridad.ingresar("MOSTRADOR", "nueva2"), "no cambió la clave"
    db.ejecutar("UPDATE usuarios SET uh_per = false WHERE usuario='MOSTRADOR'")
    X["mostrador"] = seguridad.ingresar("MOSTRADOR", "NUEVA2")
_()

@caso("Usuarios: sin permiso UH_PER no entra a la pantalla")
def _():
    usuarios.abrir(None, X["mostrador"])
    assert "No tiene permisos" in (ultimo_msg() or ""), MENSAJES
_()

@caso("Usuarios: alta y baja de un usuario descartable")
def _():
    u = usuarios.FichaUsuarios(None, S)
    u.alta(); poner(u, "usuario", "BORRAME"); u.clave.setText("1234"); u.grabar()
    assert uno("SELECT 1 AS x FROM usuarios WHERE usuario='BORRAME'"), MENSAJES
    u.ir_a("BORRAME"); u.borrar()
    assert not uno("SELECT 1 AS x FROM usuarios WHERE usuario='BORRAME'"), MENSAJES
_()

@caso("Cambiar mi clave (menú Archivo)")
def _():
    import main
    resp = ["super", "otra1", "otra1"]
    QInputDialog.getText = staticmethod(lambda *a, **k: (resp.pop(0), True))
    v = main.VentanaPrincipal(S)
    v.cambiar_clave()
    assert seguridad.ingresar("SUPERVISOR", "OTRA1"), MENSAJES
    seguridad.cambiar_clave("SUPERVISOR", "super")
_()

# =========================================================== 2. TABLAS
print("\n== Tablas y parámetros")

@caso("Departamentos: alta (código automático), modificación y baja")
def _():
    f = abrir_tabla("deptos")
    n0 = len(f.pks)
    f.alta(); cod = f.registro["cod2"]
    poner(f, "abr2", "PRB"); poner(f, "nom2", "PRUEBA DEPTO"); f.grabar()
    assert uno("SELECT nom2 FROM deptos WHERE cod2=%s", (cod,))["nom2"] == "PRUEBA DEPTO", MENSAJES
    poner(f, "nom2", "PRUEBA DEPTO 2"); f.grabar()
    assert uno("SELECT nom2 FROM deptos WHERE cod2=%s", (cod,))["nom2"] == "PRUEBA DEPTO 2"
    X["depto"] = cod
    return f"código {cod}, había {n0}"
_()

@caso("Localidades: alta copia abreviatura y nombre del departamento")
def _():
    f = abrir_tabla("localidades")
    f.alta(); cod = f.registro["cod1"]
    poner(f, "nom1", "PUEBLO PRUEBA"); poner(f, "abr1", "PPR"); poner(f, "cod2", X["depto"])
    f.copiar_depto(); f.grabar()
    r = uno("SELECT * FROM tblocal WHERE cod1=%s", (cod,))
    assert r and r["nom2"] == "PRUEBA DEPTO 2" and r["abr2"] == "PRB", (r, MENSAJES)
    f.alta(); poner(f, "nom1", "X"); poner(f, "cod2", 9999); f.grabar()
    assert "no existe" in (ultimo_msg() or ""), MENSAJES
    X["local"] = cod
_()

@caso("Departamentos: no deja borrar uno con localidades; sí uno libre")
def _():
    f = abrir_tabla("deptos")
    f.ir_a(X["depto"]); f.borrar()
    assert "asociados" in (ultimo_msg() or ""), MENSAJES
    f.alta(); cod = f.registro["cod2"]; poner(f, "nom2", "BORRAR"); f.grabar()
    f.ir_a(cod); f.borrar()
    assert not uno("SELECT 1 AS x FROM deptos WHERE cod2=%s", (cod,))
_()

@caso("Marcas: alta con código manual, duplicado rechazado")
def _():
    f = abrir_tabla("marcas")
    f.alta(); poner(f, "cod2", 990); poner(f, "nom2", "MARCA PRUEBA"); f.grabar()
    assert uno("SELECT 1 AS x FROM marcas WHERE cod2=990"), MENSAJES
    f.alta(); poner(f, "cod2", 990); poner(f, "nom2", "DUP"); f.grabar()
    assert "ya existe" in (ultimo_msg() or ""), MENSAJES
_()

@caso("Modelos: alta valida la marca y copia su nombre")
def _():
    f = abrir_tabla("modelos")
    f.alta(); poner(f, "cod1", 9901); poner(f, "nom1", "MODELO X"); poner(f, "cod2", 12345); f.grabar()
    assert "marca no existe" in (ultimo_msg() or ""), MENSAJES
    poner(f, "cod2", 990); f.grabar()
    r = uno("SELECT * FROM tbautos WHERE cod1=9901")
    assert r and r["nom2"] == "MARCA PRUEBA", (r, MENSAJES)
_()

@caso("Recepcionistas: alta, modificación y baja")
def _():
    f = abrir_tabla("recepcio")
    f.alta(); poner(f, "re_codigo", "ZZ"); poner(f, "re_nombre", "PRUEBA"); f.grabar()
    poner(f, "re_nombre", "PRUEBA2"); f.grabar()
    assert uno("SELECT re_nombre FROM recepcio WHERE re_codigo='ZZ'")["re_nombre"] == "PRUEBA2", MENSAJES
    f.borrar()
    assert not uno("SELECT 1 AS x FROM recepcio WHERE re_codigo='ZZ'")
_()

for nombre, tipo in (("reclamos", 7), ("tareas", 6), ("servicios", 8)):
    @caso(f"{nombre.capitalize()}: alta/modificación/baja en ODATO (lo_tipo {tipo})")
    def _(nombre=nombre, tipo=tipo):
        f = abrir_tabla(nombre)
        f.alta(); poner(f, "st_codigo", "T99"); poner(f, "st_nombre", f"PRUEBA {nombre}"); f.grabar()
        assert uno("SELECT 1 AS x FROM odato WHERE lo_tipo=%s AND st_codigo='T99'", (tipo,)), MENSAJES
        f.ir_a("T99"); poner(f, "st_nombre", "CAMBIADO"); f.grabar()
        assert uno("SELECT st_nombre FROM odato WHERE lo_tipo=%s AND st_codigo='T99'", (tipo,))["st_nombre"] == "CAMBIADO"
        f.ir_a("T99"); f.borrar()
        assert not uno("SELECT 1 AS x FROM odato WHERE lo_tipo=%s AND st_codigo='T99'", (tipo,))
    _()

@caso("Reclamos: un código repetido en Tareas (p. ej. 8) muestra el reclamo y no toca la tarea")
def _():
    tarea = uno("SELECT st_nombre FROM odato WHERE lo_tipo=6 AND st_codigo='8'")["st_nombre"]
    recl = uno("SELECT st_nombre FROM odato WHERE lo_tipo=7 AND st_codigo='8'")["st_nombre"]
    f = abrir_tabla("reclamos")
    f.ir_a("8")
    visto = f.campos["st_nombre"].text()
    poner(f, "st_nombre", recl + " X"); f.grabar()
    t2 = uno("SELECT st_nombre FROM odato WHERE lo_tipo=6 AND st_codigo='8'")["st_nombre"]
    r2 = uno("SELECT st_nombre FROM odato WHERE lo_tipo=7 AND st_codigo='8'")["st_nombre"]
    # dejar como estaba
    db.ejecutar("UPDATE odato SET st_nombre=%s WHERE lo_tipo=6 AND st_codigo='8'", (tarea,))
    db.ejecutar("UPDATE odato SET st_nombre=%s WHERE lo_tipo=7 AND st_codigo='8'", (recl,))
    assert visto == recl, f"muestra «{visto}» en vez del reclamo «{recl}» (tarea «{tarea}»)"
    assert t2 == tarea, f"al grabar el reclamo cambió también la tarea: «{t2}»"
    assert r2 == recl + " X", r2
_()

@caso("Parámetros generales: modificar nombre de empresa (FIGARO deshabilitado)")
def _():
    f = abrir_tabla("param")
    ant = f.campos["p_empre"].text()
    assert not f.campos["camino1"].isEnabled() and not f.campos["conecta"].isEnabled()
    poner(f, "p_empre", "CLS PRUEBA"); f.grabar()
    assert uno("SELECT p_empre FROM param")["p_empre"] == "CLS PRUEBA", MENSAJES
    poner(f, "p_empre", ant); f.grabar()
    f.alta()
    return f"empresa: {ant!r}; alta en param -> {MENSAJES[-1:] }"
_()

@caso("Compañías: alta con valores hora (mano de obra y pintura) y valor vigente")
def _():
    f = abrir_tabla("companias")
    f.alta(); cod = f.registro["cia_seg"]
    poner(f, "nombre", "SEGUROS PRUEBA")
    f.valores.agregar(1); f.valores.grilla.item(0, 0).setText("01/01/2020"); f.valores.grilla.item(0, 2).setText("500")
    f.valores.agregar(2); f.valores.grilla.item(1, 0).setText("01/01/2020"); f.valores.grilla.item(1, 2).setText("700")
    f.valores.agregar(1); f.valores.grilla.item(2, 0).setText(HOY.strftime("%d/%m/%Y")); f.valores.grilla.item(2, 2).setText("550,50")
    f.grabar()
    filas = db.consulta("SELECT * FROM valor_hora WHERE cia_seg=%s", (cod,))
    X["cia"] = cod
    vh1, vh2 = ordenes.valor_hora(cod, 1), ordenes.valor_hora(cod, 2)
    viejo = ordenes.valor_hora(cod, 1, dt.date(2021, 1, 1))
    assert len(filas) == 3, (filas, MENSAJES)
    assert (vh1, vh2, viejo) == (Decimal("550.50"), Decimal("700"), Decimal("500")), (vh1, vh2, viejo)
    return f"cía {cod}: hoy MO {vh1}, pintura {vh2}"
_()

@caso("Compañías: modificar sin perder los valores hora; fila inválida avisa")
def _():
    f = abrir_tabla("companias")
    f.ir_a(X["cia"]); poner(f, "abrev", "SPRU"); f.grabar()
    assert len(db.consulta("SELECT 1 FROM valor_hora WHERE cia_seg=%s", (X["cia"],))) == 3, MENSAJES
    f.valores.agregar(1); f.valores.grilla.item(3, 2).setText("abc"); f.grabar()
    assert "número" in (ultimo_msg() or ""), MENSAJES
_()

@caso("Valores hora de particulares (botón)")
def _():
    def h(d):
        t = d.findChild(companias.TablaValores)
        n0 = t.grilla.rowCount()
        t.agregar(1); t.grilla.item(t.grilla.rowCount() - 1, 0).setText(HOY.strftime("%d/%m/%Y"))
        t.grilla.item(t.grilla.rowCount() - 1, 2).setText("777")
        [b for b in d.findChildren(QPushButton) if b.text() == "Graba"][0].click()
        return 0
    guion(lambda d: d.findChild(companias.TablaValores) is not None and type(d).__name__ == "QDialog", h)
    companias.valores_particulares(None, S)
    v = ordenes.valor_hora(None, 1)
    assert v == Decimal(777), (v, MENSAJES)
    db.ejecutar("DELETE FROM valor_hora WHERE cia_seg IS NULL AND valor = 777")
_()

@caso("Tablas con usuario sin permisos (MOSTRADOR): alta de marca rechazada")
def _():
    f = abrir_tabla("marcas", X["mostrador"])
    f.alta()
    assert "No tiene permisos" in (ultimo_msg() or ""), MENSAJES
_()

# =========================================================== 3. CLIENTES Y AUTOS
print("\n== Clientes y autos")

@caso("Clientes: alta con localidad (código automático) y validaciones")
def _():
    f = modulos.FichaClientes(None, S)
    f.alta(); cod = f.registro["clcod"]
    f.grabar()
    assert "Falta el nombre" in (ultimo_msg() or ""), MENSAJES
    poner(f, "clape", "PEREZ"); poner(f, "clnom", "JUAN"); poner(f, "cldir", "AV. ITALIA 1234")
    poner(f, "cltel1", "099123456"); poner(f, "cllocal", 999999); f.grabar()
    assert "localidad no existe" in (ultimo_msg() or ""), MENSAJES
    poner(f, "cllocal", X["local"]); f.grabar()
    r = uno("SELECT * FROM clientes WHERE clcod=%s", (cod,))
    assert r and r["clape"] == "PEREZ" and r["cllocal"] == X["local"], (r, MENSAJES)
    says = {w.property("expr"): w.text() for w in f.says}
    assert says.get("Tblocal.nom1") == "PUEBLO PRUEBA", says
    X["cli"] = cod
    f.alta(); X["cli2"] = f.registro["clcod"]; poner(f, "clempre", "EMPRESA SA"); f.grabar()
    return f"clientes {cod} y {X['cli2']}"
_()

@caso("Clientes: modificación y baja; el usuario sin UC_BOR no puede borrar")
def _():
    f = modulos.FichaClientes(None, S, X["cli"])
    poner(f, "email", "juan@example.com"); f.grabar()
    assert uno("SELECT email FROM clientes WHERE clcod=%s", (X["cli"],))["email"] == "juan@example.com", MENSAJES
    g = modulos.FichaClientes(None, X["mostrador"], X["cli2"]); g.borrar()
    assert "No tiene permisos" in (ultimo_msg() or "")
    f.alta(); c3 = f.registro["clcod"]; poner(f, "clnom", "BORRAR"); f.grabar(); f.ir_a(c3); f.borrar()
    assert not uno("SELECT 1 AS x FROM clientes WHERE clcod=%s", (c3,))
_()

@caso("Autos: alta valida cliente y modelo; la marca sale del modelo")
def _():
    f = modulos.FichaAutos(None, S)
    f.alta(); poner(f, "aumat", "sbc1234"); f.grabar()
    assert "cliente no existe" in (ultimo_msg() or ""), MENSAJES
    poner(f, "aucod", X["cli"]); poner(f, "aumodelo", 424242); f.grabar()
    assert "modelo no existe" in (ultimo_msg() or ""), MENSAJES
    poner(f, "aumodelo", 9901); f.actualizar_marca()
    poner(f, "aucolor", "ROJO"); poner(f, "auano", 2019); poner(f, "auchasis", "CH123"); poner(f, "aumotor", "MO456")
    f.grabar()
    r = uno("SELECT * FROM autos WHERE aumat='SBC1234'")
    assert r and r["aumarca"] == 990 and r["aucod"] == X["cli"], (r, MENSAJES)
    says = {w.property("expr"): w.text() for w in f.says}
    assert says.get("Clientes.clape") == "PEREZ" and says.get("Tbautos.nom1") == "MODELO X", says
    f.alta(); poner(f, "aumat", "SBC1234"); poner(f, "aucod", X["cli"]); f.grabar()
    assert "ya existe" in (ultimo_msg() or ""), MENSAJES
    f.alta(); poner(f, "aumat", "AAA0001"); poner(f, "aucod", X["cli2"]); poner(f, "aumodelo", 9901); f.actualizar_marca(); f.grabar()
    assert uno("SELECT 1 AS x FROM autos WHERE aumat='AAA0001'"), MENSAJES
_()

@caso("Autos: ir por matrícula (campo kmat) y botones de búsqueda")
def _():
    f = modulos.FichaAutos(None, S)
    f.kmat.setText("sbc1234"); f.ir_matricula()
    assert f.registro.get("aumat") == "SBC1234"
    f.kmat.setText("NOEXISTE"); f.ir_matricula()
    assert "No está" in (ultimo_msg() or "")
    MENSAJES.clear()
    for b in ("b_auto_1", "b_chasis_1", "ficha_1"):
        pantalla.hijo(f.ui, b).click()
    assert not errores(), errores()
_()

@caso("Clientes: no deja borrar un cliente con autos")
def _():
    f = modulos.FichaClientes(None, S, X["cli"]); f.borrar()
    assert "asociados" in (ultimo_msg() or ""), MENSAJES
_()

@caso("Comentarios del auto: alta de dos comentarios")
def _():
    def h(d):
        poner(d, "observa", "CAMBIAR PASTILLAS EN LA PROXIMA"); d.grabar()
        d.alta(); poner(d, "observa", "CLIENTE AVISA RUIDO"); d.grabar()
        return 0
    guion(lambda d: isinstance(d, ficha.Ficha) and d.tabla == "coments", h)
    f = modulos.FichaAutos(None, S, "SBC1234")
    pantalla.hijo(f.ui, "main_1_2").click()
    n = db.consulta("SELECT * FROM coments WHERE trmat='SBC1234' AND orig=8")
    assert len(n) == 2, (n, MENSAJES)
_()

@caso("Llamadas al cliente (COMENT9) con resultado")
def _():
    def h(d):
        poner(d, "observa", "SE LLAMO PARA AVISAR QUE ESTA PRONTO")
        assert "concreta" in d.campos, "falta la casilla Concretada"
        poner(d, "concreta", True)
        d.grabar(); return 0
    guion(lambda d: isinstance(d, ficha.Ficha) and d.tabla == "coments", h)
    f = modulos.FichaClientes(None, S, X["cli"])
    pantalla.hijo(f.ui, "main_1").click()
    r = db.consulta("SELECT * FROM coments WHERE clicod=%s AND orig=9", (X["cli"],))
    assert len(r) == 1 and r[0]["concreta"], (r, MENSAJES)
_()

# =========================================================== 4. ÓRDENES
print("\n== Órdenes")

def nueva_orden(mat, orig=2, cia=None, **campos):
    f = ordenes.FichaOrdenes(None, S)
    f.alta()
    poner(f, "trmat", mat); f.validar_matricula()
    poner(f, "orig", orig)
    if cia is not None:
        f.cia.setCurrentIndex(f.cia.findData(cia))
    for k, v in campos.items():
        poner(f, k, v)
    f.grabar()
    return f

@caso("Orden: alta de seguros, cliente desde la matrícula, número por secuencia")
def _():
    f = ordenes.FichaOrdenes(None, S)
    f.alta(); poner(f, "trmat", "XXX999"); f.validar_matricula()
    assert "MATRICULA NO ESTA" in (ultimo_msg() or "")
    f = nueva_orden("sbc1234", 2, X["cia"], trkms="45000", sniestro="S-001", observa="CHOQUE TRASERO")
    n = f.registro.get("ca_numero")
    r = uno("SELECT * FROM ordenes WHERE ca_numero=%s", (n,))
    assert r and r["clcod"] == X["cli"] and r["cia_seg"] == X["cia"] and r["orig"] == 2, (r, MENSAJES)
    X["ord"] = n
    return f"orden {n}, comenta={r['comenta'][:5]!r}"
_()

@caso("Orden: mano de obra -> horas según valor hora de la compañía (MO y pintura) y totales")
def _():
    f = ordenes.FichaOrdenes(None, S, X["ord"])
    poner(f, "mobra1", "1101"); f.cambio_mobra(1)
    poner(f, "mobra2", "1400"); f.cambio_mobra(2)
    poner(f, "phoras3", "3"); f.cambio_phoras(3)
    f.grabar()
    r = uno("SELECT * FROM ordenes WHERE ca_numero=%s", (X["ord"],))
    assert r["horas1"] == Decimal("2.00") and r["horas2"] == Decimal("2.00"), (r["horas1"], r["horas2"], MENSAJES)
    assert r["mobra"] == Decimal("2501") and r["horas3"] == 3 and r["phorast"] == 3, (r["mobra"], r["horas3"], r["phorast"])
    return f"horas1={r['horas1']} horas2={r['horas2']} mobra={r['mobra']} horast={r['horast']}"
_()

@caso("Orden: repuestos (pantalla completa UO_REC=3) con descuentos en cascada")
def _():
    def h(g):
        t = g.t
        cols = [c[0] for c in g.columnas]
        def put(i, col, v): t.item(i, cols.index(col)).setText(v)
        put(0, "st_nombre", "PARAGOLPE TRASERO"); put(0, "pr_nombre", "PROV 1")
        put(0, "lo_precio", "1000"); put(0, "lo_dto1", "10"); put(0, "lo_dto2", "10"); put(0, "lo_venta", "1500")
        g._agregar(dict(g.nueva))
        put(1, "st_nombre", "FARO"); put(1, "lo_precio", "200"); put(1, "lo_venta", "300"); put(1, "campo1", "X")
        g._agregar(dict(g.nueva)); put(2, "st_nombre", "BORRADA"); put(2, "lo_venta", "99")
        t.setCurrentCell(2, 0); g.borrar()
        X["costo"] = g.datos[0].get("lo_costo")
        return 1
    guion("Repuestos", h)
    f = ordenes.FichaOrdenes(None, S, X["ord"])
    pantalla.hijo(f.ui, "repp_1").click()
    f.grabar()
    l = db.consulta("SELECT * FROM linord WHERE ca_numero=%s ORDER BY renglon", (X["ord"],))
    r = uno("SELECT reptos, importe, mobra FROM ordenes WHERE ca_numero=%s", (X["ord"],))
    assert len(l) == 2 and l[0]["lo_costo"] == Decimal("810.00"), (l, MENSAJES)
    assert r["reptos"] == Decimal("1800") and r["importe"] == Decimal("4301"), r
    return f"2 renglones, costo {l[0]['lo_costo']}, reptos {r['reptos']}, importe {r['importe']}"
_()

@caso("Orden: repuestos con usuario UO_REC=1 (pantalla reducida, sin precios)")
def _():
    def h(g):
        cols = [c[0] for c in g.columnas]
        X["cols_red"] = cols
        return 1
    guion("Repuestos", h)
    f = ordenes.FichaOrdenes(None, X["mostrador"], X["ord"])
    pantalla.hijo(f.ui, "repp_1").click()
    l = db.consulta("SELECT * FROM linord WHERE ca_numero=%s", (X["ord"],))
    assert "lo_precio" not in X["cols_red"] and len(l) == 2 and l[0]["lo_precio"] == Decimal("1000"), (X["cols_red"], l)
_()

@caso("Orden: cobros (permiso u_cobros) y sin permiso no abre")
def _():
    def h(g):
        g.t.item(0, 0).setText(HOY.strftime("%d/%m/%Y")); g.t.item(0, 1).setText("1000")
        g._agregar(dict(g.nueva)); g.t.item(1, 0).setText(HOY.strftime("%d/%m/%Y")); g.t.item(1, 1).setText("500,5")
        return 1
    guion("Cobros", h)
    f = ordenes.FichaOrdenes(None, S, X["ord"])
    pantalla.hijo(f.ui, "immi_1_2").click()
    c = db.consulta("SELECT * FROM cobros WHERE ca_numero=%s", (X["ord"],))
    assert sum(x["ca_monto"] for x in c) == Decimal("1500.5"), (c, MENSAJES)
    n = len(DIALOGOS)
    g = ordenes.FichaOrdenes(None, X["mostrador"], X["ord"])
    pantalla.hijo(g.ui, "immi_1_2").click()
    assert "Cobros" not in DIALOGOS[n:], DIALOGOS[n:]
_()

@caso("Orden: detalle de seguros, control de horas y recorrida se graban con la orden")
def _():
    def hs(s):
        s.campos["s_fecha1"].setText(HOY.strftime("%d/%m/%Y")); s.campos["s_hora1"].setText("10:30"); return 1
    def hh(s):
        s.campos["hstallchm"].setText("5"); return 1
    def hr(s):
        s.campos["comenta"].setText("PINTURA LISTA"); return 1
    guion(lambda d: isinstance(d, ordenes.Subventana) and "seguros" in d.windowTitle(), hs)
    guion(lambda d: isinstance(d, ordenes.Subventana) and "horas" in d.windowTitle(), hh)
    guion(lambda d: isinstance(d, ordenes.Subventana) and "Recorrida" in d.windowTitle(), hr)
    f = ordenes.FichaOrdenes(None, S, X["ord"])
    for b in ("xmain_1", "xmain_1_2", "xmain_1_3"):
        pantalla.hijo(f.ui, b).click()
    f.grabar()
    r = uno("SELECT s_fecha1, s_hora1, hstallchm, comenta FROM ordenes WHERE ca_numero=%s", (X["ord"],))
    assert r["s_fecha1"] == HOY and r["s_hora1"] == 1030 and r["hstallchm"] == 5 and r["comenta"].startswith("PINTURA"), (r, MENSAJES)
    g = ordenes.FichaOrdenes(None, X["mostrador"], X["ord"])
    pantalla.hijo(g.ui, "xmain_1_2").click()
    assert "NO AUTORIZADO" in (ultimo_msg() or "")
_()

@caso("Orden: más órdenes (taller, garantía, reclamo, particular) con fechas variadas")
def _():
    hoy = HOY.strftime("%d/%m/%Y")
    a = nueva_orden("AAA0001", 1, None, trkms="1000", observa="SERVICE 10000", trfecent=hoy)
    b = nueva_orden("SBC1234", 3, None, observa="GARANTIA")
    c = nueva_orden("SBC1234", 4, None, observa="RECLAMO")
    d = nueva_orden("AAA0001", 2, X["cia"], sniestro="S-002", status_s=7, s_fecha7=hoy)
    X["ords"] = [x.registro["ca_numero"] for x in (a, b, c, d)]
    # una orden cumplida (salida) y una con reclamo en linord para el listado de reclamos
    db.ejecutar("UPDATE ordenes SET cumplida = ca_fecha, monto = 2000 WHERE ca_numero = %s", (X["ords"][0],))
    db.ejecutar("INSERT INTO linord (ca_numero, renglon, lo_tipo, st_codigo, st_nombre) VALUES (%s, 1, 7, '8', 'RECLAMO 8')", (X["ords"][2],))
    db.ejecutar("UPDATE ordenes SET monto = 5000 WHERE ca_numero = %s", (X["ord"],))
    assert all(X["ords"]), (X["ords"], MENSAJES)
    return f"órdenes {X['ords']}"
_()

@caso("Orden: fecha de cumplida anterior a hoy es rechazada")
def _():
    f = ordenes.FichaOrdenes(None, S, X["ord"])
    poner(f, "cumplida", "01/01/2020"); f.validar_cumplida()
    assert "FECHA INCORRECTA" in (ultimo_msg() or ""), MENSAJES
_()

@caso("Orden: navegación, ir por número, búsqueda por matrícula y por siniestro, IMM")
def _():
    f = ordenes.FichaOrdenes(None, S)
    assert f.registro["ca_numero"] == max(f.pks)
    f.kmat.setText(str(X["ord"])); f.ir_numero()
    assert f.registro["ca_numero"] == X["ord"]
    for b in ("top_btn_1", "next_btn_1", "prev_btn_1", "end_btn_1", "bsin_1", "loc_btn_1"):
        pantalla.hijo(f.ui, b).click()
    f.ordenes_por_matricula("SBC")
    def imm(d):
        v = uno("SELECT mat_vie, mat_nue FROM cbiomat WHERE mat_vie IS NOT NULL AND mat_nue IS NOT NULL LIMIT 1")
        d.vieja.setText(v["mat_vie"]); pantalla.hijo(d.ui, "main1_1").click()
        X["imm"] = (v["mat_nue"], d.nueva.text()); return 1
    guion("CambioIMM", imm)
    pantalla.hijo(f.ui, "immi_1").click()
    assert X["imm"][0] == X["imm"][1], X["imm"]
    assert not errores(), errores()
_()

@caso("Orden: los 8 botones de hojas de ruta / reportes de la orden generan PDF")
def _():
    f = ordenes.FichaOrdenes(None, S, X["ord"])
    hechos = []
    for b in ("xhr_1", "xhr_2", "xhr_3", "hr_1", "hr_1_2", "hr_1_3", "xhr_1_2", "extr_btn_1"):
        n = len(PDFS)
        pantalla.hijo(f.ui, b).click()
        hechos.append((b, len(PDFS) - n, ultimo_msg()))
    malos = [h for h in hechos if h[1] != 1]
    assert not malos and not errores(), (malos, errores())
    return f"{len(hechos)} PDFs"
_()

@caso("Historial del auto (botón ÓRDENES de Autos)")
def _():
    cap = {}
    guion(lambda d: type(d).__name__ == "QDialog" and "Órdenes de este auto" in d.windowTitle(),
          lambda d: cap.__setitem__("t", pantalla.hijo(d, "ventana_campo").toPlainText()) or 0)
    f = modulos.FichaAutos(None, S, "SBC1234")
    pantalla.hijo(f.ui, "ordenes_1").click()
    assert str(X["ord"]) in cap.get("t", ""), (cap, MENSAJES)
_()

@caso("Cambio de matrícula: órdenes y comentarios siguen al auto; la vieja queda en AUMAT1")
def _():
    def h(d):
        pantalla.hijo(d, "xxmat").setText("aaa0001"); pantalla.hijo(d, "main_1").click()
        X["dup"] = ultimo_msg()
        pantalla.hijo(d, "xxmat").setText("sbd5678"); pantalla.hijo(d, "main_1").click()
        return d.result()
    guion(lambda d: "Cambio de matrícula" in d.windowTitle(), h)
    f = modulos.FichaAutos(None, S, "SBC1234")
    pantalla.hijo(f.ui, "main_1").click()
    a = uno("SELECT aumat, aumat1 FROM autos WHERE aumat='SBD5678'")
    no = uno("SELECT count(*) AS n FROM ordenes WHERE trmat='SBC1234'")["n"]
    si = uno("SELECT count(*) AS n FROM ordenes WHERE trmat='SBD5678'")["n"]
    co = uno("SELECT count(*) AS n FROM coments WHERE trmat='SBD5678'")["n"]
    assert "YA EXISTE" in (X["dup"] or ""), X["dup"]
    assert a and a["aumat1"] == "SBC1234" and no == 0 and si >= 3 and co == 2, (a, no, si, co)
    assert f.registro.get("aumat") == "SBD5678"
    return f"{si} órdenes y {co} comentarios pasaron a SBD5678"
_()

@caso("Orden: baja solo para seguros; borra repuestos y cobros")
def _():
    f = ordenes.FichaOrdenes(None, S, X["ords"][0]); f.borrar()
    assert "Solo se pueden borrar órdenes de seguros" in (ultimo_msg() or "")
    tmp = nueva_orden("AAA0001", 2, X["cia"])
    n = tmp.registro["ca_numero"]
    db.ejecutar("INSERT INTO linord (ca_numero, renglon, st_nombre) VALUES (%s, 1, 'X')", (n,))
    db.ejecutar("INSERT INTO cobros (ca_numero, ca_fecha, ca_monto) VALUES (%s, current_date, 1)", (n,))
    tmp.ir_a(n); tmp.borrar()
    assert not uno("SELECT 1 AS x FROM ordenes WHERE ca_numero=%s", (n,)) and \
        not uno("SELECT 1 AS x FROM linord WHERE ca_numero=%s", (n,))
_()

@caso("Usuario sin UO_BOR no puede dar de baja órdenes")
def _():
    f = ordenes.FichaOrdenes(None, X["mostrador"], X["ord"]); f.borrar()
    assert "No tiene permisos" in (ultimo_msg() or "")
_()

# =========================================================== 5. LISTADOS
print("\n== Listados")

EXTRA_PARAM = {}

def parametros_amplios(d):
    """Fechas desde 2020 hasta 2030 y la compañía de prueba; deja el resto como viene."""
    for var, w in d.edits.items():
        if var.startswith("d") and "fecha" in var:
            w.setText("01/01/2020")
        elif "fecha" in var:
            w.setText("31/12/2030")
    for var, w in d.combos.items():
        if "cia" in var and w.findData(X["cia"]) >= 0:
            w.setCurrentIndex(w.findData(X["cia"]))
    for var, val in EXTRA_PARAM.items():
        d.edits[var].setText(val)
    EXTRA_PARAM.clear()
    import listados as L
    d.elegir(L.VISTA)
    return d.result()

LISTA = listados.Listados(None, S)
for boton, funcion in listados.LISTADOS.items():
    @caso(f"Listado {funcion.__name__} (botón {boton})")
    def _(boton=boton, funcion=funcion):
        guion("Parametros", parametros_amplios)
        if funcion.__name__ == "cl01mar":
            EXTRA_PARAM["cod1"] = "990"
        if funcion.__name__ == "cl01mod":
            EXTRA_PARAM["cod1"] = "9901"   # código de 4 dígitos (hay 1147 modelos > 999)
        if funcion.__name__ == "xciaya":   # egresos: necesita una orden cumplida otro día que su entrada
            db.ejecutar("UPDATE ordenes SET cumplida = ca_fecha + 1 WHERE ca_numero = %s", (X["ord"],))
        n = len(PDFS)
        if funcion.__name__ == "xaig":
            db.ejecutar("UPDATE cia_seg SET cia_seg = cia_seg WHERE false")
        pantalla.hijo(LISTA.ui, boton).click()
        db.ejecutar("UPDATE ordenes SET cumplida = NULL WHERE ca_numero = %s", (X["ord"],))
        nuevos = PDFS[n:]
        tam = [os.path.getsize(p) for p in nuevos]
        if funcion.__name__ == "xaig":
            return f"mensaje: {ultimo_msg()}"
        assert not errores(), errores()
        assert nuevos, f"no generó reporte; mensaje: {ultimo_msg()}"
        return f"PDF {os.path.basename(nuevos[0])} {tam[0]//1024} KB"
    _()

@caso("Listado de clientes (LCLIENTE): por código, alfabético y con vehículos")
def _():
    out = []
    for fmt in (1, 2, 3):
        def h(d, fmt=fmt):
            for rb in d.radios.get("xformato", []):
                rb.setChecked(rb.property("opcion") == str(fmt))
            for rb in d.radios.get("xcual", []):
                rb.setChecked(rb.property("opcion") == "2")
            d.elegir(listados.VISTA); return d.result()
        guion("Parametros", h)
        n = len(PDFS)
        listados.lcliente(None, S)
        out.append(len(PDFS) - n)
    assert out == [1, 1, 1], (out, MENSAJES)
    import subprocess
    try:
        for p in PDFS[-3:-1]:   # código y alfabético: tienen que mostrar al cliente de prueba
            t = subprocess.run(["pdftotext", p, "-"], capture_output=True, text=True).stdout
            assert "PEREZ, JUAN" in t and "Total de clientes" in t, t[:300]
    except FileNotFoundError:
        pass   # sin pdftotext (Windows) no se revisa el texto
_()

@caso("Ficha impresa del cliente (FCLIENTE) a impresora")
def _():
    n = len(PDFS)
    f = modulos.FichaClientes(None, S, X["cli"])
    pantalla.hijo(f.ui, "loc_btn_1").click()
    assert len(PDFS) == n + 1, MENSAJES
_()

@caso("Imprimir de las fichas (registro actual y todos) en cada tabla")
def _():
    hechas = []
    fichas = [modulos.FichaClientes(None, S, X["cli"]), modulos.FichaAutos(None, S, "SBD5678"),
              ordenes.FichaOrdenes(None, S, X["ord"])] + \
             [abrir_tabla(n) for n in ("deptos", "localidades", "marcas", "modelos", "recepcio", "reclamos", "companias")]
    for f in fichas:
        for opc in ((True, listados.VISTA), (False, listados.VISTA)):
            n = len(PDFS)
            listados.imprimir_tabla(f, opc)
            hechas.append((f.tabla, opc[0], len(PDFS) - n))
    malas = [h for h in hechas if h[2] != 1]
    assert not malas and not errores(), (malas, errores())
    return f"{len(hechas)} impresiones"
_()

@caso("Vista previa real (QPrintPreviewDialog) y exportación AIG a Excel")
def _():
    db.ejecutar("UPDATE ordenes SET cia_seg = 6, status_s = 1 WHERE ca_numero = %s", (X["ords"][3],))
    ruta = os.path.join(SALIDA, "INF-AIG.xlsx")
    GUARDAR.append(ruta)
    guion("Parametros", parametros_amplios)
    listados.xaig(None, S)
    import openpyxl
    filas = list(openpyxl.load_workbook(ruta).active.values)
    db.ejecutar("UPDATE ordenes SET cia_seg = %s, status_s = 7 WHERE ca_numero = %s", (X["cia"], X["ords"][3]))
    assert len(filas) == 2, filas
    return f"{len(filas)-1} orden exportada"
_()

# =========================================================== resumen
print("\n== Resumen")
ok = sum(1 for r in RES if r[1] == "OK")
print(f"{ok}/{len(RES)} OK")
for r in RES:
    if r[1] != "OK":
        print(" -", r[0], "→", r[1], r[2][:300])
import json
json.dump(RES, open(os.path.join(SALIDA, "resultados.json"), "w"), ensure_ascii=False, indent=1)
