"""Definición única del esquema GESTOR en PostgreSQL.

Cada tabla conserva el nombre y los campos del DBF original (en minúsculas),
agrega claves primarias, foráneas e índices, y unas pocas columnas técnicas.
`generar_sql()` produce sql/01_schema.sql; migrar_dbf.py usa la misma definición.
"""

# Tablas que vinieron vacías (0 bytes) en la copia: su estructura se dedujo
# de las pantallas y del código y se declara a mano con `columnas`.

TABLAS = [
    dict(nombre="param", dbf="PARAM.DBF", pk=["id"],
         extra=["id smallint NOT NULL DEFAULT 1 CHECK (id = 1)"]),
    dict(nombre="deptos", dbf="DEPTOS.DBF", pk=["cod2"]),
    dict(nombre="tblocal", dbf="TBLOCAL.DBF", pk=["cod1"],
         columnas=[("cod1", "smallint"), ("abr1", "varchar(4)"), ("nom1", "varchar(30)"),
                   ("cod2", "smallint"), ("abr2", "varchar(4)"), ("nom2", "varchar(30)")],
         fks=[("cod2", "deptos", "cod2")], marca_placeholder=True),
    dict(nombre="marcas", dbf="MARCAS.DBF", pk=["cod2"], marca_placeholder=True),
    dict(nombre="tbautos", dbf="TBAUTOS.DBF", pk=["cod1"],
         fks=[("cod2", "marcas", "cod2")], cero_es_nulo=["cod2"], marca_placeholder=True),
    dict(nombre="cia_seg", dbf="CIA_SEG.DBF", pk=["cia_seg"],
         columnas=[("cia_seg", "smallint"), ("abrev", "varchar(10)"), ("nombre", "varchar(30)", "CIA_NOMBRE")],
         marca_placeholder=True),
    dict(nombre="valor_hora", dbf=None, pk=["id"],
         columnas=[("id", "serial"), ("cia_seg", "smallint"), ("rubro", "smallint NOT NULL DEFAULT 1"),
                   ("vigente_desde", "date NOT NULL"), ("valor", "numeric(11,2) NOT NULL")],
         fks=[("cia_seg", "cia_seg", "cia_seg")]),
    # Tabla de la IMM (Montevideo) para pasar matrículas viejas a nuevas (pantalla CBIOMAT).
    dict(nombre="cbiomat", dbf="CBIOMAT.DBF", pk=["id"],
         columnas=[("id", "bigserial"), ("mat_vie", "varchar(10)"), ("mat_nue", "varchar(10)"),
                   ("padron", "varchar(10)")],
         indices=[["mat_vie"], ["mat_nue"]]),
    dict(nombre="recepcio", dbf="RECEPCIO.DBF", pk=["re_codigo"]),
    dict(nombre="acreeds", dbf="ACREEDS.DBF", pk=["pr_codigo"]),
    dict(nombre="odato", dbf="ODATO.DBF", pk=["lo_tipo", "st_codigo"],
         columnas=[("lo_tipo", "smallint"), ("st_codigo", "varchar(20)"), ("st_nombre", "varchar(50)"),
                   ("lo_cant", "numeric(14,3)"), ("mo_codigo", "varchar(1)"), ("lo_precio", "numeric(14,3)"),
                   ("lo_abrev", "varchar(10)")]),
    dict(nombre="compone", dbf="COMPONE.DBF", pk=["id"],
         columnas=[("id", "bigserial"), ("co_tipo", "smallint"), ("st_codigo", "varchar(20)"),
                   ("co_codigo", "varchar(20)"), ("co_cant", "numeric(15,4)")]),
    dict(nombre="usuarios", dbf="USUARIOS.DBF", pk=["usuario"],
         columnas=[("usuario", "varchar(10)"), ("clave_hash", "text"), ("nusuario", "varchar(30)"),
                   ("uo_alt", "boolean"), ("uo_mod", "boolean"), ("uo_bor", "boolean"), ("uo_rep", "boolean"),
                   ("uo_rec", "smallint"), ("uo_ccal", "boolean"), ("uo_his", "boolean"),
                   ("ua_alt", "boolean"), ("ua_mod", "boolean"), ("ua_bor", "boolean"),
                   ("uc_alt", "boolean"), ("uc_mod", "boolean"), ("uc_bor", "boolean"),
                   ("ut_mar", "boolean"), ("ut_mod", "boolean"), ("ut_dep", "boolean"), ("ut_loc", "boolean"),
                   ("uh_per", "boolean"), ("uh_p", "smallint"), ("uh_arch", "boolean"),
                   # Permisos nuevos: en GESTOR estaban fijos por nombre de usuario en el código
                   ("u_horas", "boolean NOT NULL DEFAULT false", None),
                   ("u_recorrida", "boolean NOT NULL DEFAULT false", None),
                   ("u_cobros", "boolean NOT NULL DEFAULT false", None),
                   ("activo", "boolean NOT NULL DEFAULT true")]),
    dict(nombre="clientes", dbf="CLIENTES.DBF", pk=["clcod"],
         fks=[("cllocal", "tblocal", "cod1")], cero_es_nulo=["cllocal"], marca_placeholder=True,
         version=True, indices=[["clape", "clnom"], ["clnom", "clape"], ["clci"]]),
    dict(nombre="autos", dbf="AUTOS.DBF", pk=["aumat"],
         fks=[("aucod", "clientes", "clcod"), ("aumarca", "marcas", "cod2"), ("aumodelo", "tbautos", "cod1")],
         cero_es_nulo=["aumarca", "aumodelo"], marca_placeholder=True, version=True,
         indices=[["aucod"], ["auchasis"]]),
    dict(nombre="ordenes", dbf="ordenes.dbf", pk=["ca_numero"],
         fks=[("trmat", "autos", "aumat"), ("clcod", "clientes", "clcod"),
              ("cia_seg", "cia_seg", "cia_seg"), ("operador", "recepcio", "re_codigo")],
         cero_es_nulo=["cia_seg"], version=True,
         indices=[["ca_fecha"], ["trmat"], ["clcod"], ["cia_seg", "ca_fecha"],
                  ["status_s", "ca_fecha", "ca_numero"], ["cumplida"]]),
    dict(nombre="linord", dbf="linord.dbf", pk=["id"],
         extra=["id bigserial", "renglon integer NOT NULL"],
         fks=[("ca_numero", "ordenes", "ca_numero")], indices=[["ca_numero", "renglon"]]),
    dict(nombre="cobros", dbf="COBROS.DBF", pk=["id"], extra=["id bigserial"],
         indices=[["ca_numero"], ["ca_fecha"]]),
    dict(nombre="coments", dbf="COMENTS.DBF", pk=["id"],
         columnas=[("id", "bigserial"), ("orig", "smallint"), ("codigo", "smallint"), ("ca_fecha", "date"),
                   ("trmat", "varchar(10)"), ("clicod", "integer"), ("observa", "text"), ("operador", "varchar(2)"),
                   ("concreta", "boolean"),
                   ("ing_date", "date"), ("ing_time", "varchar(10)")],
         indices=[["ca_fecha"], ["trmat"], ["clicod"]]),
    dict(nombre="seccion", dbf="SECCION.DBF", pk=["seccion"]),
    dict(nombre="empleado", dbf="EMPLEADO.DBF", pk=["em_codigo"]),
    dict(nombre="movim", dbf="movim.dbf", pk=["id"], extra=["id bigserial"],
         indices=[["orden"], ["func", "hora1"]]),
]

# Compañías tal como figuran en la lista fija de la pantalla ORDENES (posición = código).
CIAS = ["BSE (C.T.M.A.)", "REAL", "PORTO", "CUS", "RSA", "CHARTIS", "FAR", "MAPFRE", "L'UNION",
        "BSE (YA!)", "SANCOR", "BSE (R.M.)", "BSE (NETO)", "BERKLEY", "SURCO"]

# Valores hora fijos en ORDENES.SPR (VALID de mobra1..4). None = particular.
# Rubro 1 = renglones 1, 3 y 4 (chapa, pisos, mecánica); rubro 2 = renglón 2 (pintura).
VALOR_HORA = {6: 460, 5: 469, 8: 470, 9: 470, 11: 470, None: 450}
VALOR_HORA_RESTO = 430
VALOR_HORA_PINTURA = {6: 510, None: 600}
VALOR_HORA_PINTURA_RESTO = 430


def tipo_pg(f):
    t, n, d = f.type, f.length, f.decimal_count
    if t in "NF":
        if d:
            # FoxPro admite hasta n dígitos enteros si el valor no usa decimales
            return f"numeric({n + d},{d})"
        return "smallint" if n <= 4 else "integer" if n <= 9 else "bigint"
    if t == "C":
        return f"varchar({n})"
    if t == "D":
        return "date"
    if t == "T":
        return "timestamp"
    if t == "L":
        return "boolean"
    if t == "M":
        return "text"
    if t == "I":
        return "integer"
    if t == "Y":
        return "numeric(19,4)"
    return None  # G, B, etc.: no se migran


def columnas_de(tabla, dir_dbf):
    """[(columna, tipo_pg, campo_dbf)] en el orden del DBF."""
    if "columnas" in tabla:
        # (columna, tipo) o (columna, tipo, campo_dbf) cuando el nombre en el DBF es otro
        return [(c[0], c[1], c[2] if len(c) > 2 else c[0].upper()) for c in tabla["columnas"]]
    import os
    from dbfread import DBF
    t = DBF(os.path.join(dir_dbf, tabla["dbf"]), load=False, ignore_missing_memofile=True)
    cols = []
    for f in t.fields:
        tp = tipo_pg(f)
        if tp:
            cols.append((f.name.lower(), tp, f.name))
    return cols


def generar_sql(dir_dbf):
    out = ["-- Esquema GESTOR para PostgreSQL (generado por esquema.py; no editar a mano)",
           "-- Nombres de tablas y campos conservados del sistema FoxPro original.",
           "SET client_encoding = 'UTF8';", "CREATE SCHEMA IF NOT EXISTS gestor;", "SET search_path = gestor;", ""]
    for tb in TABLAS:
        cols = [f"    {c} {t}" for c, t, _ in columnas_de(tb, dir_dbf)]
        extra = [f"    {e}" for e in tb.get("extra", [])]
        tec = []
        if tb.get("marca_placeholder"):
            tec.append("    migrado_sin_origen boolean NOT NULL DEFAULT false")
        if tb.get("version"):
            tec.append("    version integer NOT NULL DEFAULT 1")
            tec.append("    modificado timestamp NOT NULL DEFAULT now()")
        cons = [f"    PRIMARY KEY ({', '.join(tb['pk'])})"]
        out.append(f"CREATE TABLE {tb['nombre']} (")
        out.append(",\n".join(extra + cols + tec + cons))
        out.append(");")
        out.append("")
    out.append("-- Claves foráneas")
    for tb in TABLAS:
        for col, ref, refcol in tb.get("fks", []):
            out.append(f"ALTER TABLE {tb['nombre']} ADD CONSTRAINT fk_{tb['nombre']}_{col} "
                       f"FOREIGN KEY ({col}) REFERENCES {ref} ({refcol}) ON UPDATE CASCADE;")
    out.append("")
    out.append("-- Índices (equivalentes a los tags CDX usados por el código)")
    for tb in TABLAS:
        for cols in tb.get("indices", []):
            out.append(f"CREATE INDEX ix_{tb['nombre']}_{'_'.join(cols)} ON {tb['nombre']} ({', '.join(cols)});")
    out += ["",
            "-- Numeración de órdenes: reemplaza 'último ca_numero + 1'.",
            "CREATE SEQUENCE ordenes_ca_numero_seq OWNED BY ordenes.ca_numero;",
            "ALTER TABLE ordenes ALTER COLUMN ca_numero SET DEFAULT nextval('ordenes_ca_numero_seq');",
            "",
            "-- Registro de lo que la migración no pudo cargar tal cual.",
            "CREATE TABLE migracion_incidencias (",
            "    id bigserial PRIMARY KEY,",
            "    tabla text NOT NULL,",
            "    clave text,",
            "    motivo text NOT NULL,",
            "    registro jsonb,",
            "    creado timestamp NOT NULL DEFAULT now()",
            ");",
            "",
            "-- Control optimista: cada UPDATE incrementa version.",
            "CREATE FUNCTION tg_version() RETURNS trigger LANGUAGE plpgsql AS $$",
            "BEGIN NEW.version := OLD.version + 1; NEW.modificado := now(); RETURN NEW; END $$;"]
    for tb in TABLAS:
        if tb.get("version"):
            out.append(f"CREATE TRIGGER tg_{tb['nombre']}_version BEFORE UPDATE ON {tb['nombre']} "
                       f"FOR EACH ROW EXECUTE FUNCTION tg_version();")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    import sys
    sys.stdout.write(generar_sql(sys.argv[1]))
