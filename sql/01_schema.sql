-- Esquema GESTOR para PostgreSQL (generado por esquema.py; no editar a mano)
-- Nombres de tablas y campos conservados del sistema FoxPro original.
SET client_encoding = 'UTF8';
CREATE SCHEMA IF NOT EXISTS gestor;
SET search_path = gestor;

CREATE TABLE param (
    id smallint NOT NULL DEFAULT 1 CHECK (id = 1),
    camino varchar(50),
    camino1 varchar(50),
    f_sto date,
    mes1 smallint,
    nmes1 smallint,
    mes2 smallint,
    nmes2 smallint,
    mes3 smallint,
    nmes3 smallint,
    mes4 smallint,
    nmes4 smallint,
    mes5 smallint,
    nmes5 smallint,
    mes6 smallint,
    nmes6 smallint,
    mes7 smallint,
    nmes7 smallint,
    mes8 smallint,
    nmes8 smallint,
    mes9 smallint,
    nmes9 smallint,
    mes10 smallint,
    nmes10 smallint,
    mes11 smallint,
    nmes11 smallint,
    mes12 smallint,
    nmes12 smallint,
    mes13 smallint,
    nmes13 smallint,
    p_empre varchar(20),
    p_empdat varchar(50),
    p_emptel varchar(20),
    p_ta varchar(6),
    p_rm varchar(6),
    p_tll varchar(6),
    conecta boolean,
    PRIMARY KEY (id)
);

CREATE TABLE deptos (
    cod2 smallint,
    abr2 varchar(4),
    nom2 varchar(30),
    PRIMARY KEY (cod2)
);

CREATE TABLE tblocal (
    cod1 smallint,
    abr1 varchar(4),
    nom1 varchar(30),
    cod2 smallint,
    abr2 varchar(4),
    nom2 varchar(30),
    migrado_sin_origen boolean NOT NULL DEFAULT false,
    PRIMARY KEY (cod1)
);

CREATE TABLE marcas (
    nom2 varchar(30),
    cod2 smallint,
    abr2 varchar(4),
    migrado_sin_origen boolean NOT NULL DEFAULT false,
    PRIMARY KEY (cod2)
);

CREATE TABLE tbautos (
    cod1 smallint,
    abr1 varchar(4),
    nom1 varchar(30),
    cod2 smallint,
    abr2 varchar(4),
    nom2 varchar(30),
    migrado_sin_origen boolean NOT NULL DEFAULT false,
    PRIMARY KEY (cod1)
);

CREATE TABLE cia_seg (
    cia_seg smallint,
    abrev varchar(10),
    nombre varchar(30),
    migrado_sin_origen boolean NOT NULL DEFAULT false,
    PRIMARY KEY (cia_seg)
);

CREATE TABLE valor_hora (
    id serial,
    cia_seg smallint,
    rubro smallint NOT NULL DEFAULT 1,
    vigente_desde date NOT NULL,
    valor numeric(11,2) NOT NULL,
    PRIMARY KEY (id)
);

CREATE TABLE cbiomat (
    id bigserial,
    mat_vie varchar(10),
    mat_nue varchar(10),
    padron varchar(10),
    PRIMARY KEY (id)
);

CREATE TABLE recepcio (
    re_codigo varchar(2),
    re_nombre varchar(30),
    PRIMARY KEY (re_codigo)
);

CREATE TABLE acreeds (
    pr_codigo varchar(10),
    pr_nombre varchar(30),
    PRIMARY KEY (pr_codigo)
);

CREATE TABLE odato (
    lo_tipo smallint,
    st_codigo varchar(20),
    st_nombre varchar(50),
    lo_cant numeric(14,3),
    mo_codigo varchar(1),
    lo_precio numeric(14,3),
    lo_abrev varchar(10),
    PRIMARY KEY (lo_tipo, st_codigo)
);

CREATE TABLE compone (
    id bigserial,
    co_tipo smallint,
    st_codigo varchar(20),
    co_codigo varchar(20),
    co_cant numeric(15,4),
    PRIMARY KEY (id)
);

CREATE TABLE usuarios (
    usuario varchar(10),
    clave_hash text,
    nusuario varchar(30),
    uo_alt boolean,
    uo_mod boolean,
    uo_bor boolean,
    uo_rep boolean,
    uo_rec smallint,
    uo_ccal boolean,
    uo_his boolean,
    ua_alt boolean,
    ua_mod boolean,
    ua_bor boolean,
    uc_alt boolean,
    uc_mod boolean,
    uc_bor boolean,
    ut_mar boolean,
    ut_mod boolean,
    ut_dep boolean,
    ut_loc boolean,
    uh_per boolean,
    uh_p smallint,
    uh_arch boolean,
    u_horas boolean NOT NULL DEFAULT false,
    u_recorrida boolean NOT NULL DEFAULT false,
    u_cobros boolean NOT NULL DEFAULT false,
    activo boolean NOT NULL DEFAULT true,
    PRIMARY KEY (usuario)
);

CREATE TABLE clientes (
    clci varchar(12),
    clnom varchar(20),
    clape varchar(30),
    cldir varchar(40),
    cltel1 varchar(16),
    cltel2 varchar(16),
    clfax varchar(16),
    email varchar(50),
    clfecing date,
    clfecult date,
    cllocal smallint,
    clcp integer,
    clruc bigint,
    clcod integer,
    clempre varchar(50),
    perfil varchar(50),
    contacto varchar(40),
    fcontac date,
    clase1 varchar(5),
    clase2 varchar(5),
    clase3 varchar(5),
    clase4 varchar(5),
    clase5 varchar(5),
    migrado_sin_origen boolean NOT NULL DEFAULT false,
    version integer NOT NULL DEFAULT 1,
    modificado timestamp NOT NULL DEFAULT now(),
    PRIMARY KEY (clcod)
);

CREATE TABLE autos (
    aucod integer,
    aumarca smallint,
    aumodelo smallint,
    aucolor varchar(12),
    aumat varchar(10),
    aumat1 varchar(10),
    auano smallint,
    auchasis varchar(25),
    aumotor varchar(25),
    aufecult date,
    aufecvta date,
    comb smallint,
    puertas smallint,
    cilindro smallint,
    observa text,
    migrado_sin_origen boolean NOT NULL DEFAULT false,
    version integer NOT NULL DEFAULT 1,
    modificado timestamp NOT NULL DEFAULT now(),
    PRIMARY KEY (aumat)
);

CREATE TABLE ordenes (
    comenta1 text,
    hstallp numeric(8,2),
    hsrealar numeric(8,2),
    hsrealch numeric(8,2),
    hssegchm numeric(8,2),
    hstallchm numeric(8,2),
    ca_serie varchar(1),
    ca_numero integer,
    ca_fecha date,
    operador varchar(2),
    trmat varchar(10),
    clcod integer,
    observa text,
    status smallint,
    status2 smallint,
    status3 smallint,
    statusl boolean,
    seccion smallint,
    cumplida date,
    cumplids date,
    trcomb smallint,
    trkms integer,
    observa1 text,
    trfecent date,
    trhorent varchar(8),
    trfecrec date,
    trhorrec varchar(8),
    servicio bigint,
    sniestro varchar(10),
    cia_seg smallint,
    vtobno boolean,
    orig smallint,
    horas1 numeric(8,2),
    horas2 numeric(8,2),
    horas3 numeric(8,2),
    horas4 numeric(8,2),
    horast numeric(8,2),
    cant2 numeric(6,1),
    mobra1 numeric(15,2),
    mobra2 numeric(15,2),
    mobra3 numeric(15,2),
    mobra4 numeric(15,2),
    mobra numeric(17,2),
    reptos numeric(17,2),
    importe numeric(17,2),
    mo_monto varchar(1),
    monto numeric(17,2),
    fcob boolean,
    facturas varchar(15),
    sec_1 boolean,
    sec_2 boolean,
    sec_3 boolean,
    sec_4 boolean,
    ccalidad varchar(10),
    ing_date date,
    ing_time varchar(10),
    phoras1 numeric(9,2),
    phoras2 numeric(9,2),
    phoras3 numeric(9,2),
    phoras4 numeric(9,2),
    phorast numeric(9,2),
    status_s smallint,
    s_fecha1 date,
    s_fecha2 date,
    s_fecha3 date,
    s_fecha4 date,
    s_fecha5 date,
    s_fecha6 date,
    s_fecha7 date,
    comenta text,
    deprec numeric(13,2),
    m_deduc smallint,
    deduc numeric(13,2),
    factura varchar(15),
    m_sinies numeric(13,2),
    s_hora1 smallint,
    s_hora2 smallint,
    s_hora5 smallint,
    s_hora4 smallint,
    s_hora3 smallint,
    version integer NOT NULL DEFAULT 1,
    modificado timestamp NOT NULL DEFAULT now(),
    PRIMARY KEY (ca_numero)
);

CREATE TABLE linord (
    id bigserial,
    renglon integer NOT NULL,
    lo_tipo smallint,
    lo_tas varchar(1),
    lo_grupo varchar(1),
    st_codigo varchar(20),
    ca_numero integer,
    st_nombre varchar(50),
    mo_codigo varchar(1),
    sugerido numeric(13,2),
    lo_precio numeric(13,2),
    lo_costo numeric(13,2),
    lo_venta numeric(13,2),
    lo_dto1 numeric(7,2),
    lo_dto2 numeric(7,2),
    lo_dto3 numeric(7,2),
    pr_codigo varchar(10),
    pr_nombre varchar(40),
    lo_cant numeric(14,3),
    ok varchar(1),
    ok2 varchar(1),
    campo1 varchar(1),
    campo2 varchar(1),
    numero1 numeric(12,2),
    fecha date,
    PRIMARY KEY (id)
);

CREATE TABLE cobros (
    id bigserial,
    ca_numero integer,
    ca_fecha date,
    co_codigo smallint,
    co_basico smallint,
    mo_monto varchar(1),
    ca_monto numeric(13,2),
    PRIMARY KEY (id)
);

CREATE TABLE coments (
    id bigserial,
    orig smallint,
    codigo smallint,
    ca_fecha date,
    trmat varchar(10),
    clicod integer,
    observa text,
    operador varchar(2),
    concreta boolean,
    ing_date date,
    ing_time varchar(10),
    PRIMARY KEY (id)
);

CREATE TABLE seccion (
    seccion smallint,
    sec_nom varchar(20),
    sec_abrev varchar(4),
    PRIMARY KEY (seccion)
);

CREATE TABLE empleado (
    em_codigo integer,
    em_nom1 varchar(12),
    em_nom2 varchar(12),
    em_ape1 varchar(12),
    em_ape2 varchar(12),
    em_seccion smallint,
    em_area smallint,
    egreso date,
    hora numeric(8,2),
    tipo_ren smallint,
    PRIMARY KEY (em_codigo)
);

CREATE TABLE movim (
    id bigserial,
    func integer,
    orden integer,
    sector smallint,
    hora1 timestamp,
    hora2 timestamp,
    demora numeric(12,2),
    status smallint,
    fecha date,
    PRIMARY KEY (id)
);

-- Claves foráneas
ALTER TABLE tblocal ADD CONSTRAINT fk_tblocal_cod2 FOREIGN KEY (cod2) REFERENCES deptos (cod2) ON UPDATE CASCADE;
ALTER TABLE tbautos ADD CONSTRAINT fk_tbautos_cod2 FOREIGN KEY (cod2) REFERENCES marcas (cod2) ON UPDATE CASCADE;
ALTER TABLE valor_hora ADD CONSTRAINT fk_valor_hora_cia_seg FOREIGN KEY (cia_seg) REFERENCES cia_seg (cia_seg) ON UPDATE CASCADE;
ALTER TABLE clientes ADD CONSTRAINT fk_clientes_cllocal FOREIGN KEY (cllocal) REFERENCES tblocal (cod1) ON UPDATE CASCADE;
ALTER TABLE autos ADD CONSTRAINT fk_autos_aucod FOREIGN KEY (aucod) REFERENCES clientes (clcod) ON UPDATE CASCADE;
ALTER TABLE autos ADD CONSTRAINT fk_autos_aumarca FOREIGN KEY (aumarca) REFERENCES marcas (cod2) ON UPDATE CASCADE;
ALTER TABLE autos ADD CONSTRAINT fk_autos_aumodelo FOREIGN KEY (aumodelo) REFERENCES tbautos (cod1) ON UPDATE CASCADE;
ALTER TABLE ordenes ADD CONSTRAINT fk_ordenes_trmat FOREIGN KEY (trmat) REFERENCES autos (aumat) ON UPDATE CASCADE;
ALTER TABLE ordenes ADD CONSTRAINT fk_ordenes_clcod FOREIGN KEY (clcod) REFERENCES clientes (clcod) ON UPDATE CASCADE;
ALTER TABLE ordenes ADD CONSTRAINT fk_ordenes_cia_seg FOREIGN KEY (cia_seg) REFERENCES cia_seg (cia_seg) ON UPDATE CASCADE;
ALTER TABLE ordenes ADD CONSTRAINT fk_ordenes_operador FOREIGN KEY (operador) REFERENCES recepcio (re_codigo) ON UPDATE CASCADE;
ALTER TABLE linord ADD CONSTRAINT fk_linord_ca_numero FOREIGN KEY (ca_numero) REFERENCES ordenes (ca_numero) ON UPDATE CASCADE;

-- Índices (equivalentes a los tags CDX usados por el código)
CREATE INDEX ix_cbiomat_mat_vie ON cbiomat (mat_vie);
CREATE INDEX ix_cbiomat_mat_nue ON cbiomat (mat_nue);
CREATE INDEX ix_clientes_clape_clnom ON clientes (clape, clnom);
CREATE INDEX ix_clientes_clnom_clape ON clientes (clnom, clape);
CREATE INDEX ix_clientes_clci ON clientes (clci);
CREATE INDEX ix_autos_aucod ON autos (aucod);
CREATE INDEX ix_autos_auchasis ON autos (auchasis);
CREATE INDEX ix_ordenes_ca_fecha ON ordenes (ca_fecha);
CREATE INDEX ix_ordenes_trmat ON ordenes (trmat);
CREATE INDEX ix_ordenes_clcod ON ordenes (clcod);
CREATE INDEX ix_ordenes_cia_seg_ca_fecha ON ordenes (cia_seg, ca_fecha);
CREATE INDEX ix_ordenes_status_s_ca_fecha_ca_numero ON ordenes (status_s, ca_fecha, ca_numero);
CREATE INDEX ix_ordenes_cumplida ON ordenes (cumplida);
CREATE INDEX ix_linord_ca_numero_renglon ON linord (ca_numero, renglon);
CREATE INDEX ix_cobros_ca_numero ON cobros (ca_numero);
CREATE INDEX ix_cobros_ca_fecha ON cobros (ca_fecha);
CREATE INDEX ix_coments_ca_fecha ON coments (ca_fecha);
CREATE INDEX ix_coments_trmat ON coments (trmat);
CREATE INDEX ix_coments_clicod ON coments (clicod);
CREATE INDEX ix_movim_orden ON movim (orden);
CREATE INDEX ix_movim_func_hora1 ON movim (func, hora1);

-- Numeración de órdenes: reemplaza 'último ca_numero + 1'.
CREATE SEQUENCE ordenes_ca_numero_seq OWNED BY ordenes.ca_numero;
ALTER TABLE ordenes ALTER COLUMN ca_numero SET DEFAULT nextval('ordenes_ca_numero_seq');

-- Registro de lo que la migración no pudo cargar tal cual.
CREATE TABLE migracion_incidencias (
    id bigserial PRIMARY KEY,
    tabla text NOT NULL,
    clave text,
    motivo text NOT NULL,
    registro jsonb,
    creado timestamp NOT NULL DEFAULT now()
);

-- Control optimista: cada UPDATE incrementa version.
CREATE FUNCTION tg_version() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN NEW.version := OLD.version + 1; NEW.modificado := now(); RETURN NEW; END $$;
CREATE TRIGGER tg_clientes_version BEFORE UPDATE ON clientes FOR EACH ROW EXECUTE FUNCTION tg_version();
CREATE TRIGGER tg_autos_version BEFORE UPDATE ON autos FOR EACH ROW EXECUTE FUNCTION tg_version();
CREATE TRIGGER tg_ordenes_version BEFORE UPDATE ON ordenes FOR EACH ROW EXECUTE FUNCTION tg_version();
