"""Módulos de la etapa 3: pantalla Tablas y sus fichas, Clientes y Autos."""
from PySide6.QtWidgets import QDialog, QVBoxLayout

import datetime as dt

import db
import pantalla
from ficha import Buscar, Ficha, mensaje

PROXIMA = "Esta función llega en una etapa siguiente."


def _nombre(tabla, col_pk, col_nom, valor):
    if valor is None:
        return ""
    f = db.uno(f"SELECT {col_nom} AS n FROM {tabla} WHERE {col_pk} = %s", (valor,))
    return (f or {}).get("n") or ""


def buscar_cliente(padre):
    return Buscar.elegir(padre, "Buscar cliente", "clientes", "clcod",
                         [("clcod", "Código"), ("clape", "Apellido"), ("clnom", "Nombre"), ("clempre", "Empresa"),
                          ("cltel1", "Teléfono"), ("clci", "C.I.")], "clape, clnom")


def buscar_auto(padre, filtro=None, params=()):
    return Buscar.elegir(padre, "Buscar auto", "autos", "aumat",
                         [("aumat", "Matrícula"), ("auchasis", "Chasis"), ("aumotor", "Motor"),
                          ("aucolor", "Color"), ("auano", "Año"), ("aucod", "Cliente")], "aumat", filtro, params)


def buscar_localidad(padre):
    return Buscar.elegir(padre, "Localidades", "tblocal", "cod1",
                         [("cod1", "Código"), ("nom1", "Localidad"), ("nom2", "Departamento")], "nom1")


def buscar_modelo(padre):
    return Buscar.elegir(padre, "Modelos", "tbautos", "cod1",
                         [("cod1", "Código"), ("nom1", "Modelo"), ("nom2", "Marca")], "nom2, nom1")


# ---------------- Tablas ----------------

def ficha_simple(padre, sesion, ui, tabla, pk, titulo, nombre_col, permiso=None, autonumero=False, **k):
    perm = {"alta": permiso, "mod": permiso, "baja": permiso} if permiso else {}
    f = Ficha(padre, sesion, ui, tabla, pk, pk, titulo, autonumero=autonumero, permisos=perm,
              busqueda=([(pk, "Código"), (nombre_col, "Nombre")], nombre_col), **k)
    f.boton("main_1", f.buscar)  # botón "busca" con lupa
    return f


class FichaLocalidad(Ficha):
    def __init__(self, padre, sesion):
        super().__init__(padre, sesion, "local", "tblocal", "cod1", "cod1", "Localidades", autonumero=True,
                         permisos={"alta": "ut_loc", "mod": "ut_loc", "baja": "ut_loc"},
                         busqueda=([("cod1", "Código"), ("nom1", "Localidad"), ("nom2", "Departamento")], "nom1"))
        self.boton("main_1", self.buscar)
        self.campos["cod2"].editingFinished.connect(self.copiar_depto)

    def copiar_depto(self):
        # Al elegir el departamento se copian su abreviatura y nombre (como en FoxPro).
        cod = self.campos["cod2"].text().strip()
        d = db.uno("SELECT abr2, nom2 FROM deptos WHERE cod2 = %s", (int(cod),)) if cod.isdigit() else None
        if d:
            self.registro = {**self.registro, **self.leer(), **d}
            self.mostrar()

    def validar(self, datos):
        if datos.get("cod2") and not db.uno("SELECT 1 AS x FROM deptos WHERE cod2 = %s", (datos["cod2"],)):
            return "Ese departamento no existe."
        if datos.get("cod2"):
            datos.update(db.uno("SELECT abr2, nom2 FROM deptos WHERE cod2 = %s", (datos["cod2"],)))
        return None


class FichaModelo(Ficha):
    def __init__(self, padre, sesion):
        super().__init__(padre, sesion, "modelos", "tbautos", "cod1", "cod1", "Modelos",
                         permisos={"alta": "ut_mod", "mod": "ut_mod", "baja": "ut_mod"},
                         busqueda=([("cod1", "Código"), ("nom1", "Modelo"), ("nom2", "Marca")], "nom2, nom1"))
        self.boton("main_1", self.buscar)
        self.tecla("F2", self.elegir_marca, self.campos["cod2"])

    def elegir_marca(self):
        k = Buscar.elegir(self, "Marcas", "marcas", "cod2", [("cod2", "Código"), ("nom2", "Marca")], "nom2")
        if k is not None:
            self.campos["cod2"].setText(str(k))

    def validar(self, datos):
        m = db.uno("SELECT abr2, nom2 FROM marcas WHERE cod2 = %s", (datos.get("cod2"),)) if datos.get("cod2") else None
        if not m:
            return "La marca no existe (F2 para elegir)."
        datos.update(m)
        return None


class FichaParametros(Ficha):
    def __init__(self, padre, sesion):
        super().__init__(padre, sesion, "param", "param", "id", "id", "Parámetros generales",
                         permisos={"mod": "uh_per"})
        # Enlace con FIGARO (facturación de DUNIS): no se usa en CLS Motores.
        for n in ("camino1", "conecta"):
            for w in (self.campos.get(n),):
                if w is not None:
                    w.setEnabled(False)
                    w.setToolTip("Enlace con FIGARO: no se usa")


def abrir_tabla(padre, sesion, n):
    fichas = {
        "deptos": lambda: ficha_simple(padre, sesion, "depto", "deptos", "cod2", "Departamentos", "nom2", "ut_dep", True),
        "localidades": lambda: FichaLocalidad(padre, sesion),
        "marcas": lambda: ficha_simple(padre, sesion, "marcas", "marcas", "cod2", "Marcas", "nom2", "ut_mar"),
        "modelos": lambda: FichaModelo(padre, sesion),
        "recepcio": lambda: ficha_simple(padre, sesion, "recepcio", "recepcio", "re_codigo", "Recepcionistas", "re_nombre"),
        "reclamos": lambda: ficha_simple(padre, sesion, "reclamos", "odato", "st_codigo", "Reclamos", "st_nombre",
                                         filtro="lo_tipo = %s", params=(7,), por_defecto={"lo_tipo": 7}),
        "tareas": lambda: ficha_simple(padre, sesion, "tareas", "odato", "st_codigo", "Tareas", "st_nombre",
                                       filtro="lo_tipo = %s", params=(6,), por_defecto={"lo_tipo": 6}),
        "servicios": lambda: ficha_simple(padre, sesion, "servicio", "odato", "st_codigo", "Servicios", "st_nombre",
                                          filtro="lo_tipo = %s", params=(8,), por_defecto={"lo_tipo": 8}),
        "param": lambda: FichaParametros(padre, sesion),
        "companias": lambda: __import__("companias").FichaCompanias(padre, sesion),
    }
    fichas[n]().exec()


class Tablas(QDialog):
    """Pantalla TABLAS original: dos grupos de botones, Parámetros, Usuarios y Salida."""

    def __init__(self, padre, sesion):
        super().__init__(padre)
        self.setWindowTitle("Tablas — GESTOR · CLS Motores")
        self.ui = pantalla.cargar("tablas", self)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.ui)
        self.setFixedSize(self.ui.size())
        mapa = {"tabla_1": "deptos", "tabla_2": "localidades", "tabla_3": "marcas", "tabla_4": "modelos",
                "tabla_5": "recepcio", "tabla_1_3": "reclamos", "tabla_2_2": "tareas", "tabla_3_2": "servicios",
                "main_1": "param"}
        for boton, n in mapa.items():
            pantalla.hijo(self.ui, boton).clicked.connect(lambda _=False, n=n: abrir_tabla(self, sesion, n))
        pantalla.hijo(self.ui, "tabla_1_2").clicked.connect(self.close)  # SALIDA A MENU
        pantalla.hijo(self.ui, "main_1_2").clicked.connect(lambda: __import__("usuarios").abrir(self, sesion))
        # VALIDAR no tenía acción en GESTOR: ese lugar abre ahora las compañías y sus valores hora.
        b = pantalla.hijo(self.ui, "main_1_3")
        b.setText("Compañías / valores")
        b.clicked.connect(lambda: abrir_tabla(self, sesion, "companias"))


# ---------------- Clientes ----------------

class FichaClientes(Ficha):
    def __init__(self, padre, sesion, clcod=None):
        super().__init__(padre, sesion, "clientes", "clientes", "clcod", "clape, clnom, clcod", "Clientes",
                         autonumero=True, permisos={"alta": "uc_alt", "mod": "uc_mod", "baja": "uc_bor"},
                         busqueda=([("clcod", "Código"), ("clape", "Apellido"), ("clnom", "Nombre"),
                                    ("clempre", "Empresa"), ("cltel1", "Teléfono")], "clape, clnom"))
        self.calculados = {"tblocal.nom1": lambda r: _nombre("tblocal", "cod1", "nom1", r.get("cllocal")),
                           "tblocal.nom2": lambda r: _nombre("tblocal", "cod1", "nom2", r.get("cllocal"))}
        self.boton("loc_btn_1_2", self.buscar)          # monitor: buscar
        self.boton("bclie_1", self.buscar)              # imagen "? CLIENTE"
        self.boton("aboton_1", self.autos_del_cliente)  # imagen "? AUTO"
        self.boton("loc_btn_1", self.ficha_impresa)
        self.boton("loc_btn_1_3", lambda: __import__("listados").lcliente(self))
        self.boton("main_1", self.llamadas)
        self.tecla("F3", self.buscar)
        self.tecla("F2", self.elegir_localidad, self.campos["cllocal"])
        if clcod is not None:
            self.ir_a(clcod)
        self.mostrar()

    def elegir_localidad(self):
        k = buscar_localidad(self)
        if k is not None:
            self.campos["cllocal"].setText(str(k))
            self.registro = {**self.registro, **self.leer()}
            self.mostrar()

    def llamadas(self):
        if self.registro.get("clcod") is not None and not self.agregando:
            llamadas_cliente(self, self.sesion, self.registro["clcod"])

    def ficha_impresa(self):
        if self.registro.get("clcod") is not None and not self.agregando:
            __import__("listados").fcliente(self, self.registro["clcod"])

    def autos_del_cliente(self):
        if self.registro.get("clcod") is not None:
            buscar_auto(self, "aucod = %s", (self.registro["clcod"],))

    def validar(self, datos):
        if not (datos.get("clnom") or datos.get("clape") or datos.get("clempre")):
            return "Falta el nombre, el apellido o la empresa."
        if datos.get("cllocal") and not db.uno("SELECT 1 AS x FROM tblocal WHERE cod1 = %s", (datos["cllocal"],)):
            return "Esa localidad no existe (F2 para elegir)."
        return None


# ---------------- Autos ----------------

class FichaAutos(Ficha):
    def __init__(self, padre, sesion, matricula=None):
        super().__init__(padre, sesion, "autos", "autos", "aumat", "aumat", "Autos",
                         permisos={"alta": "ua_alt", "mod": "ua_mod", "baja": "ua_bor"},
                         busqueda=([("aumat", "Matrícula"), ("auchasis", "Chasis"), ("aumotor", "Motor"),
                                    ("aucolor", "Color"), ("aucod", "Cliente")], "aumat"))
        cli = lambda col: (lambda r: _nombre("clientes", "clcod", col, r.get("aucod")))
        self.calculados = {"tbautos.nom1": lambda r: _nombre("tbautos", "cod1", "nom1", r.get("aumodelo")),
                           "tbautos.nom2": lambda r: _nombre("marcas", "cod2", "nom2", r.get("aumarca")),
                           "clientes.clape": cli("clape"), "clientes.clnom": cli("clnom"),
                           "clientes.clempre": cli("clempre")}
        self.kmat = pantalla.hijo(self.ui, "kmat")
        self.kmat.setEnabled(True)
        self.kmat.returnPressed.connect(self.ir_matricula)
        self.boton("b_auto_1", lambda: self._ir(buscar_auto(self)))
        self.boton("b_chasis_1", self.por_chasis)
        self.boton("b_clie_1", self.elegir_cliente)
        self.boton("ficha_1", self.ficha_cliente)
        self.boton("ordenes_1", self.historial)        # ORDENES: historial del auto
        self.boton("main_1", self.cambiar_matricula)   # CAMBIO MATRICULA
        self.boton("main_1_2", self.comentarios)       # coments
        self.tecla("F4", lambda: self._ir(buscar_auto(self)))
        self.tecla("F3", self.elegir_cliente)
        self.tecla("F2", self.elegir_modelo, self.campos["aumodelo"])
        self.campos["aumodelo"].editingFinished.connect(self.actualizar_marca)
        self.campos["aucod"].editingFinished.connect(lambda: self._refrescar_says())
        if not (matricula and self.ir_a(matricula)):
            self.mostrar()

    def _ir(self, k):
        if k is not None:
            self.ir_a(k)

    def ir_matricula(self):
        mat = self.kmat.text().strip().upper()
        if not self.ir_a(mat):
            mensaje(self, f"No está la matrícula {mat}.", True)
        self.kmat.clear()

    def por_chasis(self):
        self._ir(Buscar.elegir(self, "Buscar por chasis / motor", "autos", "aumat",
                               [("auchasis", "Chasis"), ("aumotor", "Motor"), ("aumat", "Matrícula")], "auchasis"))

    def _refrescar_says(self):
        try:
            self.registro = {**self.registro, **self.leer()}
        except Exception:
            return
        self.mostrar()

    def elegir_cliente(self):
        k = buscar_cliente(self)
        if k is not None:
            self.campos["aucod"].setText(str(k))
            self._refrescar_says()

    def elegir_modelo(self):
        k = buscar_modelo(self)
        if k is not None:
            self.campos["aumodelo"].setText(str(k))
            self.actualizar_marca()

    def actualizar_marca(self):
        # La marca sale del modelo, como en f_modelo.prg
        txt = self.campos["aumodelo"].text().strip()
        m = db.uno("SELECT cod2 FROM tbautos WHERE cod1 = %s", (int(txt),)) if txt.isdigit() else None
        self.registro["aumarca"] = m["cod2"] if m else None
        self._refrescar_says()

    def historial(self):
        import ordenes
        if self.registro.get("aumat"):
            ordenes.historial(self, self.registro["aumat"])

    def cambiar_matricula(self):
        import ordenes
        if not self.registro.get("aumat") or self.agregando or not self.puede("mod"):
            return
        nueva = ordenes.cambiar_matricula(self, self.registro["aumat"])
        if nueva:
            self.refrescar_lista()
            self.ir_a(nueva)

    def comentarios(self):
        import ordenes
        if self.registro.get("aumat") and not self.agregando:
            ordenes.comentarios(self, self.sesion, self.registro["aumat"])

    def ficha_cliente(self):
        if self.registro.get("aucod") is not None:
            FichaClientes(self, self.sesion, self.registro["aucod"]).exec()
            self.mostrar()

    def leer(self):
        d = super().leer()
        d["aumarca"] = self.registro.get("aumarca")
        return d

    def validar(self, datos):
        if not datos.get("aumat"):
            return "Falta la matrícula."
        datos["aumat"] = datos["aumat"].upper()
        if datos.get("aucod") is None or not db.uno("SELECT 1 AS x FROM clientes WHERE clcod = %s", (datos["aucod"],)):
            return "El cliente no existe (F3 para buscar)."
        if datos.get("aumodelo") and not db.uno("SELECT 1 AS x FROM tbautos WHERE cod1 = %s", (datos["aumodelo"],)):
            return "El modelo no existe (F2 para elegir)."
        return None


class _FichaLlamadas(Ficha):
    """COMENT9.PRG: llamadas al cliente (COMENTS con ORIG = 9), con el resultado de la llamada."""

    def __init__(self, padre, sesion, clcod):
        self.clcod = clcod
        ahora = dt.datetime.now()
        super().__init__(padre, sesion, "coment9", "coments", "id", "ca_fecha, id", "Llamadas",
                         filtro="clicod = %s AND orig = 9", params=(clcod,),
                         por_defecto={"orig": 9, "clicod": clcod, "ca_fecha": ahora.date(), "concreta": False,
                                      "ing_date": ahora.date(), "ing_time": ahora.strftime("%H:%M:%S")},
                         busqueda=([("ca_fecha", "Fecha"), ("observa", "Comentario")], "ca_fecha"))

    def mostrar(self):
        self.registro.setdefault("clcod", self.clcod)
        super().mostrar()

    def contexto(self, registro):
        c = db.uno("SELECT * FROM clientes WHERE clcod = %s", (self.clcod,)) or {}
        return {f"clientes.{k}": v for k, v in c.items()}


def llamadas_cliente(padre, sesion, clcod):
    f = _FichaLlamadas(padre, sesion, clcod)
    if not f.pks:
        f.alta()
    f.exec()
