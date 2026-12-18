"""Migra los DBF de GESTOR (FoxPro) a PostgreSQL.

Uso:
    python migrar_dbf.py --dbf "F:\\DUNIS\\DATOS" --dsn "postgresql://postgres:clave@localhost/gestor" --recrear

Por defecto carga solo los catálogos (marcas, modelos, localidades, compañías, valores hora, reclamos,
tareas, servicios, recepcionistas, usuarios, parámetros...) y el taller arranca sin clientes, autos ni
órdenes, como decidió Fernando. Con --historial carga también los datos de DUNIS 2010–2017.

- Lee cada DBF en Windows-1252 (la página de FoxPro para Windows), ignora los registros marcados como borrados y convierte a UTF-8.
- Crea el esquema `gestor` (sql/01_schema.sql generado desde esquema.py).
- Duplicados de clave primaria: se carga el primero y el resto va a migracion_incidencias.
- Referencias a códigos inexistentes: se crea un registro "migrado_sin_origen" en el
  catálogo (marcas, modelos, localidades, compañías, clientes, autos) para no perder datos.
  Las líneas de repuestos de órdenes inexistentes se rechazan.
- Al final escribe informe_migracion.md con los totales y las incidencias.
"""
import argparse
import datetime as dt
import decimal
import json
import os
import sys
from collections import Counter, defaultdict

import psycopg
from dbfread import DBF, FieldParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import esquema  # noqa: E402

ERRORES_CAMPO = Counter()


class Parser(FieldParser):
    """Números como Decimal; un valor ilegible (p. ej. '**' por desborde) queda en NULL y se cuenta."""

    def parseN(self, field, data):
        s = data.strip().strip(b"\x00").decode("ascii", "replace")
        if not s or set(s) <= {"."}:
            return None
        try:
            return decimal.Decimal(s)
        except decimal.InvalidOperation:
            ERRORES_CAMPO[(self.table.name, field.name, "numero ilegible")] += 1
            return None

    parseF = parseN

    def parse(self, field, data):
        try:
            return super().parse(field, data)
        except Exception:
            ERRORES_CAMPO[(self.table.name, field.name, "valor ilegible")] += 1
            return None


MARCAS_RARAS = Counter()


class DBFCompleto(DBF):
    """Recorre exactamente `numrecords` registros.

    dbfread corta en el primer byte 0x1A, y en LINORD hay un registro dañado que empieza
    con 0x1A a mitad del archivo: sin esto se perderían ~32.000 líneas. Los registros con
    una marca distinta de ' ' (vivo) o '*' (borrado) se cuentan y se omiten.
    """

    def _iter_records(self, record_type=b" "):
        with open(self.filename, "rb") as infile, self._open_memofile() as memofile:
            infile.seek(self.header.headerlen, 0)
            parse = self.parserclass(self, memofile).parse
            for _ in range(self.header.numrecords):
                sep = infile.read(1)
                if not sep:
                    break
                if sep == record_type:
                    yield self.recfactory([(f.name, parse(f, infile.read(f.length))) for f in self.fields])
                else:
                    if sep != b"*" and record_type == b" ":
                        MARCAS_RARAS[(self.name, sep)] += 1
                    infile.seek(self.header.recordlen - 1, 1)


def buscar_archivo(carpeta, nombre):
    """Ruta del archivo en la carpeta sin importar mayúsculas/minúsculas."""
    for f in os.listdir(carpeta):
        if f.lower() == nombre.lower():
            return os.path.join(carpeta, f)
    return os.path.join(carpeta, nombre)


# ---------- revisión de seguridad del origen ----------
# En el equipo de DUNIS hay archivos cifrados por el ransomware Dharma (*.id-XXXX.[correo].wallet).
# La migración solo abre DBF/FPT como datos y nunca ejecuta nada, pero se niega a leer una carpeta
# con marcas de cifrado y avisa de los ejecutables que encuentra.
MARCAS_RANSOMWARE = (".wallet", ".dharma", ".arena", ".java", ".combo", ".gamma", ".bip", ".adobe")
EJECUTABLES = (".exe", ".com", ".dll", ".bat", ".cmd", ".pif", ".scr", ".vbs", ".vbe", ".js", ".jse",
               ".wsf", ".hta", ".lnk", ".ps1", ".msi", ".app", ".fxp")
NOTAS_RESCATE = ("info.hta", "files encrypted.txt", "readme.txt", "how to decrypt", "restore_files")


def revisar_origen(carpeta):
    """Devuelve (marcas_de_cifrado, ejecutables) encontrados en la carpeta (sin subcarpetas)."""
    cifrados, ejec = [], []
    for f in sorted(os.listdir(carpeta)):
        low = f.lower()
        if low.endswith(MARCAS_RANSOMWARE) or ".id-" in low or any(n in low for n in NOTAS_RESCATE):
            cifrados.append(f)
        elif low.endswith(EJECUTABLES) or low in ("thumbs.db", "desktop.ini", "autorun.inf"):
            ejec.append(f)
    return cifrados, ejec


def codificacion(ruta):
    """Página de códigos del DBF según el byte 29 de la cabecera.

    GESTOR corría en FoxPro para Windows: casi todas las tablas son Windows-1252 (0x03).
    Las que no traen marca (0x00) o dicen 1250 (0xC8, AUTOS.DBF) también se escribieron
    en 1252, así que solo se respetan las páginas DOS explícitas.
    """
    with open(ruta, "rb") as fh:
        cab = fh.read(32)
    return {0x01: "cp437", 0x02: "cp850", 0x64: "cp852"}.get(cab[29] if len(cab) > 29 else 0, "cp1252")


def leer_dbf(ruta):
    if not os.path.exists(ruta) or os.path.getsize(ruta) == 0:
        return None
    t = DBFCompleto(ruta, encoding=codificacion(ruta), char_decode_errors="replace", parserclass=Parser,
                    ignore_missing_memofile=True, load=False)
    return t


def limpiar(v, tipo):
    if v is None:
        return None
    if isinstance(v, str):
        v = v.replace("\x00", "").rstrip()
        return v or None
    if isinstance(v, bytes):
        return None
    if isinstance(v, (dt.date, dt.datetime)) and v.year < 1900:
        return None
    if tipo in ("smallint", "integer", "bigint") and isinstance(v, decimal.Decimal):
        return int(v)
    return v


def hash_clave(clave):
    import hashlib
    import secrets
    sal = secrets.token_bytes(16)
    h = hashlib.scrypt(clave.encode("utf-8"), salt=sal, n=2**14, r=8, p=1)
    return f"scrypt$16384$8$1${sal.hex()}${h.hex()}"


def a_json(fila):
    def conv(v):
        if isinstance(v, (dt.date, dt.datetime)):
            return v.isoformat()
        if isinstance(v, decimal.Decimal):
            return str(v)
        return v
    return json.dumps({k: conv(v) for k, v in fila.items()}, ensure_ascii=False)


class Migrador:
    def __init__(self, conn, dir_dbf, dir_complemento=None, historial=False, primer_orden=1):
        self.conn = conn
        self.historial = historial             # False: solo catálogos (clientes, autos y órdenes vacíos)
        self.primer_orden = primer_orden
        self.dir = dir_dbf
        self.complemento = dir_complemento     # copia vieja para las tablas que vinieron vacías
        self.tablas = {t["nombre"]: t for t in esquema.TABLAS}
        self.claves = defaultdict(set)        # tabla -> claves PK cargadas
        self.inc = []                          # (tabla, clave, motivo, registro_json)
        self.resumen = {}                      # tabla -> dict de totales
        self.placeholders = Counter()

    # ---------- utilidades ----------
    def incidencia(self, tabla, clave, motivo, fila=None):
        self.inc.append((tabla, None if clave is None else str(clave), motivo, a_json(fila) if fila else None))

    def copiar(self, tabla, cols, filas):
        if not filas:
            return
        with self.conn.cursor() as cur:
            with cur.copy(f"COPY gestor.{tabla} ({', '.join(cols)}) FROM STDIN") as cp:
                for f in filas:
                    cp.write_row([f.get(c) for c in cols])

    def placeholder(self, tabla, clave, datos):
        if clave in self.claves[tabla]:
            return
        fila = dict(datos)
        fila["migrado_sin_origen"] = True
        cols = list(fila)
        with self.conn.cursor() as cur:
            cur.execute(f"INSERT INTO gestor.{tabla} ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(cols))})",
                        [fila[c] for c in cols])
        self.claves[tabla].add(clave)
        self.placeholders[tabla] += 1

    def asegurar(self, tabla, clave):
        """Crea en el catálogo `tabla` la clave que falta, como registro migrado sin origen."""
        if clave is None or clave in self.claves[tabla]:
            return
        if tabla == "marcas":
            self.placeholder("marcas", clave, {"cod2": clave, "nom2": f"(MARCA {clave} SIN DATOS)"})
        elif tabla == "tbautos":
            self.placeholder("tbautos", clave, {"cod1": clave, "nom1": f"(MODELO {clave} SIN DATOS)"})
        elif tabla == "tblocal":
            self.placeholder("tblocal", clave, {"cod1": clave, "nom1": f"(LOCALIDAD {clave} SIN DATOS)"})
        elif tabla == "cia_seg":
            self.placeholder("cia_seg", clave, {"cia_seg": clave, "nombre": f"(COMPAÑIA {clave})"})
        elif tabla == "clientes":
            self.placeholder("clientes", clave, {"clcod": clave, "clnom": "(CLIENTE SIN DATOS)"})
        else:
            raise ValueError(tabla)

    # ---------- carga genérica ----------
    def cargar(self, nombre, transformar=None):
        tb = self.tablas[nombre]
        cols_def = esquema.columnas_de(tb, self.dir)
        ruta = os.path.join(self.dir, tb["dbf"])
        t = leer_dbf(ruta)
        r = dict(dbf=tb["dbf"], leidos=0, cargados=0, duplicados=0, rechazados=0)
        self.resumen[nombre] = r
        if t is None and self.complemento:
            t = leer_dbf(buscar_archivo(self.complemento, tb["dbf"]))
            if t is not None:
                r["nota"] = f"falta o vino vacío en el origen: tomado de la copia complementaria ({t.date or 'fecha desconocida'})"
        if t is None:
            r["nota"] = "DBF vacío o ausente"
            return []
        pk = tb["pk"]
        filas = []
        for reg in t:
            r["leidos"] += 1
            fila = {c: limpiar(reg.get(campo), tp) for c, tp, campo in cols_def}
            for c in tb.get("cero_es_nulo", []):
                if fila.get(c) == 0:
                    fila[c] = None
            if transformar:
                fila = transformar(fila, reg)
                if fila is None:
                    r["rechazados"] += 1
                    continue
            if pk != ["id"]:
                clave = tuple(fila[c] for c in pk)
                clave = clave[0] if len(clave) == 1 else clave
                if clave is None or (isinstance(clave, tuple) and None in clave):
                    r["rechazados"] += 1
                    self.incidencia(nombre, None, "clave primaria vacía", fila)
                    continue
                if clave in self.claves[nombre]:
                    r["duplicados"] += 1
                    self.incidencia(nombre, clave, "clave primaria duplicada (se cargó el primero)", fila)
                    continue
                self.claves[nombre].add(clave)
            filas.append(fila)
        return filas

    def volcar(self, nombre, filas, cols_extra=()):
        tb = self.tablas[nombre]
        cols = [c for c, tp, _ in esquema.columnas_de(tb, self.dir) if "serial" not in tp] + list(cols_extra)
        self.copiar(nombre, cols, filas)
        self.resumen[nombre]["cargados"] = len(filas)

    # ---------- tablas ----------
    def run(self):
        R = self.resumen

        f = self.cargar("param", lambda fila, reg: {**fila, "id": 1})
        self.volcar("param", f[:1], ["id"])

        for n in ("deptos", "marcas", "recepcio", "acreeds", "seccion", "empleado"):
            self.volcar(n, self.cargar(n))

        # Localidades (en la copia recibida vino vacía): lo que falte se crea desde clientes.
        self.volcar("tblocal", self.cargar("tblocal"))

        # Modelos (pueden apuntar a marcas inexistentes)
        f = self.cargar("tbautos")
        for x in f:
            if x["cod2"] is not None and x["cod2"] not in self.claves["marcas"]:
                self.asegurar("marcas", x["cod2"])
        self.volcar("tbautos", f)

        # Compañías: las del DBF si vino con datos; las que falten, de la lista fija de la pantalla ORDENES
        def cia(fila, reg):
            return {**fila, "nombre": fila.get("nombre") or fila.get("abrev")}
        f = self.cargar("cia_seg", cia)
        self.volcar("cia_seg", f)
        with self.conn.cursor() as cur:
            for i, nom in enumerate(esquema.CIAS, start=1):
                if i in self.claves["cia_seg"]:
                    continue
                cur.execute("INSERT INTO gestor.cia_seg (cia_seg, nombre, abrev) VALUES (%s, %s, %s)",
                            (i, nom, nom[:10]))
                self.claves["cia_seg"].add(i)
            hoy = dt.date(2000, 1, 1)
            for cia in range(1, len(esquema.CIAS) + 1):
                cur.execute("INSERT INTO gestor.valor_hora (cia_seg, vigente_desde, valor) VALUES (%s, %s, %s)",
                            (cia, hoy, esquema.VALOR_HORA.get(cia, esquema.VALOR_HORA_RESTO)))
            cur.execute("INSERT INTO gestor.valor_hora (cia_seg, vigente_desde, valor) VALUES (NULL, %s, %s)",
                        (hoy, esquema.VALOR_HORA[None]))
            for cia in list(range(1, len(esquema.CIAS) + 1)) + [None]:
                cur.execute("INSERT INTO gestor.valor_hora (cia_seg, rubro, vigente_desde, valor) VALUES (%s, 2, %s, %s)",
                            (cia, hoy, esquema.VALOR_HORA_PINTURA.get(cia, esquema.VALOR_HORA_PINTURA_RESTO)))
        if not f:
            R["cia_seg"].update(cargados=len(esquema.CIAS), nota="DBF vacío: se cargaron las 15 compañías de la pantalla ORDENES")

        self.volcar("odato", self.cargar("odato"))

        def usuario(fila, reg):
            # La clave estaba en texto plano: se guarda solo su hash (scrypt).
            fila["clave_hash"] = hash_clave((reg.get("CLAVE") or "").strip().upper())
            fila["activo"] = True
            # Los permisos que GESTOR tenía fijos por nombre (ORDEN_H, ORDEN_RE, cobros y RCOBRO)
            nombre = (reg.get("USUARIO") or "").strip().upper()
            fila["u_horas"] = nombre in ("SUPERVISOR", "THENET", "TALLER")
            fila["u_recorrida"] = nombre in ("SUPERVISOR", "THENET")
            fila["u_cobros"] = nombre in ("SUPERVISOR", "THENET")
            return fila
        self.volcar("usuarios", self.cargar("usuarios", usuario))
        if self.historial:
            self.volcar("coments", self.cargar("coments"))
        self.volcar("compone", [x for x in self.cargar("compone") if x.get("st_codigo") or x.get("co_codigo")])

        if self.historial:
            self.run_historial()
        self.volcar("cbiomat", self.cargar("cbiomat"))
        self.cerrar()

    def run_historial(self):
        """Clientes, autos, órdenes, líneas, cobros, movimientos y comentarios de DUNIS."""
        # Clientes
        f = self.cargar("clientes")
        for x in f:
            if x["cllocal"] is not None:
                self.asegurar("tblocal", x["cllocal"])
        self.volcar("clientes", f)

        # Autos
        f = self.cargar("autos")
        for x in f:
            if x["aucod"] is not None and x["aucod"] not in self.claves["clientes"]:
                self.incidencia("autos", x["aumat"], f"cliente {x['aucod']} inexistente: se creó sin datos")
                self.asegurar("clientes", x["aucod"])
            if x["aumarca"] is not None and x["aumarca"] not in self.claves["marcas"]:
                self.asegurar("marcas", x["aumarca"])
            if x["aumodelo"] is not None and x["aumodelo"] not in self.claves["tbautos"]:
                self.asegurar("tbautos", x["aumodelo"])
        self.volcar("autos", f)

        # Órdenes
        f = self.cargar("ordenes")
        autos_faltantes = {}
        for x in f:
            if x["clcod"] is not None and x["clcod"] not in self.claves["clientes"]:
                self.incidencia("ordenes", x["ca_numero"], f"cliente {x['clcod']} inexistente: se creó sin datos")
                self.asegurar("clientes", x["clcod"])
            if x["trmat"] is not None and x["trmat"] not in self.claves["autos"]:
                autos_faltantes.setdefault(x["trmat"], x["clcod"])
            if x["cia_seg"] is not None and x["cia_seg"] not in self.claves["cia_seg"]:
                self.asegurar("cia_seg", x["cia_seg"])
            if x["operador"] is not None and x["operador"] not in self.claves["recepcio"]:
                self.incidencia("ordenes", x["ca_numero"], f"recepcionista {x['operador']} inexistente: se dejó vacío")
                x["operador"] = None
        for mat, clcod in autos_faltantes.items():
            self.placeholder("autos", mat, {"aumat": mat, "aucod": clcod, "observa": "AUTO CREADO EN LA MIGRACION"})
            self.incidencia("ordenes", mat, "matrícula sin ficha de auto: se creó el auto sin datos")
        self.volcar("ordenes", f)

        # Líneas de repuestos: renglón por orden, en el orden del DBF
        ren = Counter()

        def linea(fila, reg):
            if fila["ca_numero"] not in self.claves["ordenes"]:
                self.incidencia("linord", fila["ca_numero"], "línea de una orden inexistente", fila)
                return None
            ren[fila["ca_numero"]] += 1
            fila["renglon"] = ren[fila["ca_numero"]]
            return fila
        self.volcar("linord", self.cargar("linord", linea), ["renglon"])

        self.volcar("cobros", self.cargar("cobros"))
        self.volcar("movim", self.cargar("movim"))

    def cerrar(self):
        with self.conn.cursor() as cur:
            cur.execute("SELECT setval('gestor.ordenes_ca_numero_seq', GREATEST(COALESCE(max(ca_numero), 0) + 1, %s), false) "
                        "FROM gestor.ordenes", (self.primer_orden,))
            for (t, c, m), n in ERRORES_CAMPO.items():
                self.inc.append((t, c, f"campo {c}: {n} valores ilegibles quedaron vacíos", None))
            for (t, sep), n in MARCAS_RARAS.items():
                self.inc.append((t, None, f"{n} registros dañados (marca {sep!r}) omitidos", None))
            with cur.copy("COPY gestor.migracion_incidencias (tabla, clave, motivo, registro) FROM STDIN") as cp:
                for row in self.inc:
                    cp.write_row(row)

    def informe(self):
        lin = ["# Informe de migración GESTOR → PostgreSQL", "",
               f"Fecha: {dt.datetime.now():%Y-%m-%d %H:%M}  ·  Origen: `{self.dir}`", "",
               ("Modo: con historial de DUNIS (clientes, autos y órdenes)." if self.historial else
                "Modo: solo catálogos; clientes, autos y órdenes arrancan vacíos "
                f"(la primera orden será la {self.primer_orden})."), "",
               "| Tabla | DBF | Leídos | Cargados | Duplicados | Rechazados | Creados sin origen | Nota |",
               "| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |"]
        for t, r in self.resumen.items():
            lin.append(f"| {t} | {r['dbf']} | {r['leidos']:,} | {r['cargados']:,} | {r['duplicados']:,} | "
                       f"{r['rechazados']:,} | {self.placeholders.get(t, 0):,} | {r.get('nota', '')} |".replace(",", "."))
        lin += ["", "## Incidencias por motivo", "", "| Tabla | Motivo | Cantidad |", "| --- | --- | ---: |"]
        cnt = Counter((t, m if not m.startswith(("cliente ", "recepcionista ")) else m.split(" ")[0] + " inexistente:" + m.split(":")[-1])
                      for t, _, m, _ in self.inc)
        for (t, m), n in sorted(cnt.items()):
            lin.append(f"| {t} | {m} | {n:,} |".replace(",", "."))
        lin += ["", "El detalle (con el registro original) está en la tabla `gestor.migracion_incidencias`."]
        return "\n".join(lin) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dbf", required=True, help="carpeta con los DBF (DUNIS\\DATOS)")
    ap.add_argument("--dsn", required=True, help="cadena de conexión PostgreSQL")
    ap.add_argument("--recrear", action="store_true", help="borra y recrea el esquema gestor")
    ap.add_argument("--informe", default="informe_migracion.md")
    ap.add_argument("--complemento", help="carpeta con otra copia de los DBF; se usa solo para las tablas "
                    "que en --dbf vinieron vacías (p. ej. NGestor\\Datos de la copia FoxPro)")
    ap.add_argument("--historial", action="store_true", help="carga también clientes, autos, órdenes, líneas, "
                    "cobros y llamadas de DUNIS (por defecto solo catálogos)")
    ap.add_argument("--primer-orden", type=int, default=1, help="número de la primera orden nueva (por defecto 1)")
    a = ap.parse_args()

    for carpeta in filter(None, (a.dbf, a.complemento)):
        cifrados, ejec = revisar_origen(carpeta)
        if cifrados:
            sys.exit(f"ATENCIÓN: {carpeta} tiene archivos cifrados o notas de rescate de un ransomware:\n  "
                     + "\n  ".join(cifrados) + "\nNo se migra desde ahí. Copie solo los .DBF/.FPT/.CDX a una "
                     "carpeta limpia y repita (ver README, sección Seguridad).")
        if ejec:
            print(f"Aviso: {carpeta} tiene {len(ejec)} ejecutables/accesos directos; la migración no los usa "
                  f"ni los copia ({', '.join(ejec[:8])}{'…' if len(ejec) > 8 else ''})", file=sys.stderr)

    with psycopg.connect(a.dsn) as conn:
        with conn.cursor() as cur:
            if a.recrear:
                cur.execute("DROP SCHEMA IF EXISTS gestor CASCADE")
            cur.execute(esquema.generar_sql(a.dbf))
        m = Migrador(conn, a.dbf, a.complemento, a.historial, a.primer_orden)
        m.run()
        with conn.cursor() as cur:
            # Si ya existe el usuario de la aplicación (sql/03_rol_aplicacion.sql), --recrear le quitó
            # los permisos al borrar el esquema: se le vuelven a dar.
            cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'gestor_app'")
            if cur.fetchone():
                cur.execute("GRANT USAGE ON SCHEMA gestor TO gestor_app;"
                            "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA gestor TO gestor_app;"
                            "GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA gestor TO gestor_app;")
        conn.commit()
    with open(a.informe, "w", encoding="utf-8") as fh:
        fh.write(m.informe())
    print(m.informe())


if __name__ == "__main__":
    main()
