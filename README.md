# GESTOR para CLS Motores

Migración del sistema GESTOR (FoxPro 2.6) a Python + PySide6 + PostgreSQL.

## Etapa 1: base de datos y migración de datos

```
migracion/esquema.py      Definición del esquema (fuente única; genera sql/01_schema.sql)
migracion/migrar_dbf.py   Carga los DBF en PostgreSQL y escribe el informe
sql/01_schema.sql         Esquema generado, para revisar o crear la base a mano
```

### Cómo correrlo en Windows

1. Instalar PostgreSQL 18 (instalador de postgresql.org) y crear la base: `createdb -U postgres gestor`.
2. Instalar Python 3.13 y las dependencias: `pip install -r requirements.txt`.
3. Con GESTOR cerrado, copiar la carpeta `DUNIS\DATOS` a la PC y ejecutar:

```
python migracion\migrar_dbf.py --dbf "C:\copia\DUNIS\DATOS" --dsn "postgresql://postgres:CLAVE@localhost/gestor" --recrear
```

Por defecto **solo se cargan los catálogos** (marcas, modelos, localidades, departamentos, compañías y
valores hora, reclamos, tareas, servicios, recepcionistas, usuarios, parámetros, proveedores y la tabla de
cambio de matrícula IMM): CLS Motores arranca sin clientes, autos ni órdenes, y la primera orden es la 1
(`--primer-orden N` para empezar en otro número). `--historial` carga además los clientes, autos, órdenes,
renglones, cobros y llamadas de DUNIS 2010–2017; se usó solo para probar pantallas y listados con datos reales.

`--recrear` borra y vuelve a crear el esquema `gestor`, así que se puede repetir cuantas veces haga falta
(por ejemplo cuando lleguen las tablas que faltan). Al terminar deja `informe_migracion.md`.

Seis tablas vinieron vacías en esa copia (CIA_SEG, COMENTS, COMPONE, ODATO, TBLOCAL, USUARIOS).
Si hay otra copia más vieja que las tenga (por ejemplo `FoxPro\NGestor\Datos`, de 2003 a 2010),
se agrega con `--complemento "C:\copia\FoxPro\NGestor\Datos"`: solo se usa para las tablas que en
`--dbf` están vacías, y el informe indica de qué fecha es cada una.

Los usuarios de esa copia vieja (SUPERVISOR, SEGUROS, RECEPCION, COMPRAS) conservan su clave de entonces,
ahora guardada como hash. Para poner una clave nueva: `python app\seguridad.py SUPERVISOR`.

### Qué hace con los datos

- Lee en Windows-1252 (FoxPro para Windows; así salen bien Ñ y tildes) y guarda en UTF-8; omite los registros borrados (LINORD tenía 4,5 millones).
- Mismos nombres de tablas y campos que en FoxPro, con claves primarias, foráneas e índices.
- `ordenes.ca_numero` toma el siguiente número de una secuencia (reemplaza "último + 1").
- Columnas `version` y `modificado` en clientes, autos y ordenes para detectar ediciones simultáneas.
- Duplicados de clave (196 clientes viejos de DUNIS, entre otros): se carga el primero; los demás quedan en `gestor.migracion_incidencias` con el registro completo.
- Códigos inexistentes (marca, modelo, localidad, compañía, cliente o auto): se crea el registro con
  `migrado_sin_origen = true` para no perder la referencia.
- Compañías de seguro: como `CIA_SEG.DBF` vino vacía, se cargan las 15 de la pantalla de órdenes.
  Los valores hora fijos en el código quedan en la tabla `valor_hora`.
- Usa el campo `0` como "sin dato" en `cia_seg`, `cllocal`, `aumarca` y `aumodelo` (pasa a NULL).

### Tablas que vinieron vacías

`CIA_SEG`, `COMENTS`, `COMPONE`, `ODATO`, `TBLOCAL`, `USUARIOS`: su estructura se dedujo de pantallas y código.
Cuando se copien de nuevo, se vuelve a correr la migración y se cargan solas (salvo `COMPONE`, que no se usa).

## Etapa 2: esqueleto de la aplicación

```
app/main.py               Login + menú principal (pantallas CLAVE y SEGUROS) con barra de menú
app/pantalla.py           Carga los .ui y traduce PICTURE de FoxPro (mayúsculas, largo, números)
app/seguridad.py          Usuarios, claves con hash scrypt, permisos de la tabla usuarios
app/db.py                 Conexión a PostgreSQL (config.ini o variable GESTOR_DSN)
app/pantallas/*.ui        Las 119 pantallas convertidas desde los .SCX (se editan en Qt Designer)
app/recursos/             BMP originales y logos de CLS Motores
herramientas/scx_a_ui.py  Regenera los .ui desde analisis/pantallas_layout.json
```

### Cómo abrirla

1. `pip install -r requirements.txt`
2. Copiar `app/config.ini.ejemplo` como `app/config.ini` y poner la cadena de conexión.
3. `python app\main.py`

La primera vez, como `USUARIOS.DBF` vino vacía, pide la clave para crear el usuario SUPERVISOR.
Usuario y clave se comparan en mayúsculas, igual que en GESTOR.

El menú principal es la pantalla SEGUROS original: mismos botones, mismas posiciones; el título
"GESTOR" se reemplazó por el logo de CLS Motores. Arriba se agregó la barra de menú
(Archivo, Módulos con Ctrl+1 a Ctrl+5, Ayuda). Autos, Clientes, Tablas y Órdenes ya funcionan
(etapas 3 y 4); Listados muestra un aviso hasta la etapa 5.

Para retocar una pantalla: abrir `app/pantallas/<nombre>.ui` en Qt Designer (`pyside6-designer`).
Los nombres de los controles salen de las variables de FoxPro (`clnom`, `trmat`, `main_1`…), y cada
control guarda su PICTURE, VALID y WHEN originales como propiedades, para portar la lógica.

## Etapa 3: fichas de Tablas, Clientes y Autos

Las fichas usan la pantalla original y se enlazan a la base por nombre de control (`app/ficha.py`).
Botones como en GESTOR: `<<` `<` `Alta` `Graba` `Borra` `>` `>>` y salir. También: RePág/AvPág para
moverse, Ctrl+S para grabar, Esc para salir.

- **Clientes**: código autonumerado; F2 elige localidad, F3 busca cliente; el botón de auto lista sus autos.
- **Autos**: escribir la matrícula y Enter la busca; F4 busca autos, F3 elige el dueño, F2 elige el
  modelo (la marca se completa sola); "Ficha cli" abre el cliente; también busca por chasis.
- **Tablas**: departamentos, localidades, marcas, modelos, recepción, reclamos, tareas, servicios y
  parámetros. Reclamos, tareas y servicios se guardan en ODATO (tipos 7, 6 y 8).
- Si dos personas modifican el mismo registro, la segunda recibe un aviso y se recarga (columna `version`).
- No deja borrar un cliente con autos, ni un auto con órdenes.
- Permisos: alta/modificación/borrado según el usuario (`uc_*`, `ua_*`).

Capturas en `capturas/e3_*.png`.

## Etapa 4: Órdenes

`app/ordenes.py` reproduce ORDENES.SPR y las ventanas que abre:

- **Ficha de la orden**: abre en la última orden. Número + Enter (abajo a la izquierda) va a esa orden;
  F2 lista las órdenes por matrícula (historial); F4 en la matrícula busca el auto; "..." junto al
  siniestro busca por número de siniestro; "todas" lista todas. Al escribir la matrícula se completan
  el auto y el cliente. "REING." pone la fecha de hoy.
- **Alta**: el número lo da la base (secuencia), así no se repiten aunque haya varias PC.
- **Mano de obra y horas**: como en GESTOR, las horas de cada renglón salen de las horas presupuestadas o
  de la mano de obra dividida por el valor hora de la compañía. Los valores ya no están escritos en el
  código: están en la tabla `valor_hora` (por compañía, renglón y fecha de vigencia), cargada con los
  mismos valores de GESTOR (460, 469, 470, 450, 430 y para pintura 510, 600, 430).
- **rptos**: grilla de repuestos (F2 proveedor, F4 borra, F5 recupera, F6 agrega, Enter al final crea
  una línea). Con UO_REC = 3 muestra precio, tres descuentos y costo; con 1 o 2, la versión corta.
  Al cerrar se graban las líneas y se actualiza el total de repuestos.
- **$$**: cobros de la orden. **IMM**: consulta de matrículas viejas/nuevas de la IMM (tabla `cbiomat`,
  112.810 registros de la copia vieja).
- **Det. Seguros**, **Control De Horas** y **Recorrida Taller**: las mismas ventanas; lo que se cambia
  ahí se graba con Graba, igual que antes. Control de horas, recorrida y cobros siguen limitados a los
  usuarios que tenía GESTOR (SUPERVISOR, THENET, TALLER), ahora en una lista al comienzo de `ordenes.py`;
  en la etapa 6 pasan a ser permisos.
- **Baja**: como en GESTOR, solo órdenes de seguros; ahora también borra sus repuestos y cobros.
- Hojas de ruta, consulta de repuestos entregados y extras: etapa 5 (listados).

Desde la ficha de **Autos**: ÓRDENES muestra el historial del auto, CAMBIO MATRÍCULA cambia la
matrícula (la vieja queda en `aumat1` y las órdenes la siguen) y "coments" abre los comentarios del auto.

### Cambios técnicos de esta etapa

- Las pantallas se regeneraron: en FoxPro el tamaño de cada campo se mide con **su** fuente, no con la de
  la ventana. Ahora los campos con letra grande (número de orden, matrícula) se ven completos.
- Si la PC no tiene Arial Narrow (viene con Office), se usa Arial comprimida para que los textos entren.
- Conexión a la base en modo autocommit: cada grabación se confirma en el momento.

Capturas en `capturas/e4_*.png`.

## Etapa 5: listados y reportes

- **Menú LISTADOS** (`app/listados.py`, botón Listados o Ctrl+4): los 25 listados de la pantalla LISTADO, cada uno con
  su diálogo de parámetros original (MEDIO*.SPR) y su reporte original. Botones: pantalla = vista previa,
  impresora = imprimir (con elección de impresora; desde la vista previa también se puede guardar en PDF), cruz = salir.
- **Pantalla Órdenes**: los botones de hojas de ruta y reportes (hoja BSE / compañías, interna, orden de reparación,
  reclamo, particular, consulta y extras) emiten el reporte de la orden en pantalla. La orden tiene que estar grabada.
- **Reportes**: los 107 `.FRX` se convierten con `python herramientas/frx_a_json.py <carpeta FRX> app/reportes`
  y los dibuja `app/reporte.py` con las mismas posiciones, fuentes, cajas, líneas, grupos y totales.
  Las expresiones FoxPro de los reportes las evalúa `app/foxexpr.py`.
- El informe semanal AIG, que en FoxPro exportaba a XLS, ahora pide dónde guardar un `.xlsx` (requiere `openpyxl`,
  agregado a `requirements.txt`).
- Diferencias deliberadas con el original:
  - En los listados por compañía, la opción «TODAS» lista todas las compañías (en FoxPro no listaba nada).
  - Las hojas de ruta que se completan con renglones vacíos ya no agregan una hoja en blanco cuando la cantidad
    de renglones coincide justo con la hoja.
  - En los listados anuales se descartan las órdenes sin fecha de salida en vez de sumarlas a un mes vacío.
- Datos que no se pudieron probar con datos reales: el listado de reclamos (no hay reclamos cargados en las
  órdenes de la copia recibida) se probó con datos de prueba.

Capturas: `capturas/e5_listados.png`, `e5_parametros.png`, `e5_entregas.png`, `e5_situacion.png`, `e5_hoja_ruta.png`.

## Etapa 6: usuarios, permisos, red local y copias de seguridad

### Usuarios y permisos

- **Tablas → Usuarios** (o menú Archivo → Usuarios): la pantalla USUARIOS original. Entra quien tiene
  «Permisos»; con «solo cambia clave» ve solo su usuario y solo puede cambiar su clave, con «acceso total»
  administra a todos. La clave nunca se muestra: se escribe una nueva (mínimo 4 caracteres) y se guarda su hash.
- Fila nueva **ESPECIALES** al pie de la pantalla: *Control de horas*, *Recorrida* y *Cobros*. En GESTOR estas
  funciones estaban atadas en el código a los nombres SUPERVISOR, THENET y TALLER; la migración les da esos
  permisos a esos mismos usuarios y desde ahora se asignan a quien corresponda. *Cobros* también habilita el
  listado «Órdenes al cobro».
- Menú Archivo → **Cambiar mi clave**: cualquier usuario cambia la suya (pide la actual).
- No se puede borrar el usuario con el que se entró ni quedarse sin nadie que administre usuarios.
- GESTOR tenía en `NCLAVE.PRG` una clave maestra escrita en el código que entraba como SUPERVISOR. **No se migró.**
  Conviene cambiar la clave de SUPERVISOR después de migrar (`python app\seguridad.py SUPERVISOR`).
- Bases migradas antes de esta etapa: `psql -U postgres -d gestor -f sql\02_permisos_etapa6.sql`.

### Red local

Una PC hace de servidor (tiene PostgreSQL y la base); las demás solo tienen Python y la aplicación.

**En el servidor** (una sola vez):

1. Darle IP fija (en el router o en Windows), por ejemplo `192.168.1.10`.
2. Crear el usuario de la aplicación, que no es administrador de PostgreSQL:
   `psql -U postgres -d gestor -v clave='UNA_CLAVE' -f sql\03_rol_aplicacion.sql`
3. En `C:\Program Files\PostgreSQL\18\data\postgresql.conf`: `listen_addresses = '*'`.
4. En `pg_hba.conf`, al final (ajustando la red a la del taller):
   `host  gestor  gestor_app  192.168.1.0/24  scram-sha-256`
5. Abrir el puerto solo para la red local (PowerShell como administrador):
   `New-NetFirewallRule -DisplayName "PostgreSQL GESTOR" -Direction Inbound -Protocol TCP -LocalPort 5432 -RemoteAddress LocalSubnet -Action Allow`
6. Reiniciar el servicio `postgresql-x64-18` (Servicios de Windows).

**En cada puesto**:

1. Copiar la carpeta del programa e instalar las dependencias (`pip install -r requirements.txt`).
2. `app\config.ini` (a partir de `config.ini.ejemplo`): `dsn = host=192.168.1.10 port=5432 dbname=gestor user=gestor_app`
3. La clave de `gestor_app` va en `%APPDATA%\postgresql\pgpass.conf` (crear la carpeta si no existe), una línea:
   `192.168.1.10:5432:gestor:gestor_app:UNA_CLAVE`. Así no queda escrita en la carpeta del programa.

Varios puestos a la vez: cada orden toma su número de una secuencia, los códigos «último + 1» (clientes, tablas)
se reintentan si otro puesto tomó el mismo, y si dos personas modifican el mismo registro, la segunda recibe el
aviso «Otro usuario modificó este registro» en vez de pisar el cambio. Si se corta la red, la aplicación se
reconecta sola en la siguiente operación; si al abrir no encuentra el servidor, lo dice en vez de cerrarse.

### Copias de seguridad

`herramientas\copia_seguridad.py` hace la copia con `pg_dump`, la verifica, guarda las últimas 30 y
opcionalmente la copia a otro lugar:

```
python herramientas\copia_seguridad.py --carpeta D:\Copias\GESTOR --extra E:\GESTOR
```

Para que corra todas las noches, en el servidor (cmd como administrador, con la ruta real del programa):

```
schtasks /Create /TN "Copia GESTOR" /SC DAILY /ST 21:00 /RU SYSTEM /TR "\"C:\Program Files\Python313\python.exe\" C:\GESTOR\herramientas\copia_seguridad.py --carpeta D:\Copias\GESTOR --extra E:\GESTOR"
```

(La tarea corre como SYSTEM: su `pgpass.conf` va en `C:\Windows\System32\config\systemprofile\AppData\Roaming\postgresql\`.)

Restaurar una copia (reemplaza lo que haya en la base):

```
pg_restore --clean --if-exists -U postgres -d gestor D:\Copias\GESTOR\gestor_20261204_2100.dump
```

Por el antecedente de ransomware, al menos una copia por semana debería quedar **fuera** de la red
(un disco USB que se desconecta, o un servicio en la nube con historial de versiones).

### Otros cambios de esta etapa

- Botón de imprimir de cada ficha (Departamentos, Localidades, Marcas, Modelos, Recepcionistas, Reclamos, Tareas,
  Clientes, Autos): pregunta registro actual o todos, y pantalla o impresora, como el asistente de FoxPro.
- Clientes: botones de ficha impresa del cliente (con sus vehículos) y listado de clientes (por código,
  alfabético o con vehículos por marca).
- Clientes: botón de llamadas (COMENT9), con la fecha, el comentario y el resultado de cada llamada.
- Las casillas y botones de opción sin marcar no se veían en ninguna pantalla (un detalle de las hojas de estilo
  generadas): corregido en `app/pantalla.py`, sin cambiar las pantallas.

Captura: `capturas/e6_usuarios.png`.

## Compañías y valores hora

Tablas → **Compañías / valores** (el lugar del botón VALIDAR, que no hacía nada) o menú Tablas → Compañías y
valores hora (Ctrl+6). Es la pantalla CIA_SEG original con la tabla de valores hora debajo:

- Cada valor tiene rubro (mano de obra, que se aplica a chapa, armado y mecánica, o pintura) y una fecha
  «vigente desde». Un aumento se carga como fila nueva (F6) con la fecha desde la que rige: las órdenes
  calculan con el valor vigente y las de antes no cambian. Arriba a la derecha se ve qué valor rige hoy.
- El botón «Valores hora de particulares» edita los de las órdenes sin compañía.
- Los cambios los hace quien tiene el permiso «Permisos» (administradores); los demás solo los ven.
- No se puede borrar una compañía que tenga órdenes. Las compañías nuevas aparecen en la pantalla de
  órdenes y en los listados por compañía (antes esas listas eran fijas en las pantallas).
- Los valores cargados en la migración son los que estaban fijos en el código de GESTOR: hay que revisarlos.

FIGARO (el sistema de facturación de DUNIS) no se usa: la aplicación no lo lee ni escribe, y en Parámetros
los campos de ruta y enlace con FIGARO quedan deshabilitados.

## Estética moderna

Todas las pantallas (las 119 generadas desde FoxPro) usan por defecto una estética nueva, la de la sección de
valores hora, sin mover nada: cada campo, botón, caja y etiqueta queda en la misma posición, con el mismo
tamaño, fuente y orden. Lo aplica `app/tema.py` al abrir cada pantalla:

- Fondo gris claro (las ventanas que eran blancas, como el menú principal, siguen blancas) y campos blancos con
  borde fino y esquinas redondeadas; el campo activo se marca con el color de acento.
- El color original de cada ventana queda como acento: una franja arriba, los títulos y los textos que antes
  iban claros sobre fondo oscuro. Las cajas de color conservan un tinte suave de ese color.
- Los datos que se muestran (los SAY) van sobre un fondo gris suave, como campos de solo lectura.
- Las etiquetas «en relieve» de FoxPro (dos textos iguales desplazados) se muestran una sola vez.
- Los botones usan el estilo del sistema; los íconos originales se conservan.

Para volver a los colores de FoxPro: en `app/config.ini`, sección `[apariencia]`, `estilo = clasico`.

Capturas antes / después: `capturas/estilo_*.png`.

## Instalador para Windows

Un solo archivo, `GESTOR-Instalador-1.0.6.exe`, deja el sistema listo: no hace falta instalar Python ni
PostgreSQL a mano, ni copiar los DBF originales.

### Cómo generar el instalador (una vez, en cualquier PC con Windows 10/11 de 64 bits)

1. Copiar la carpeta `gestor-cls` a esa PC.
2. Doble clic en `instalador\construir.bat`.
3. Al terminar queda `instalador\salida\GESTOR-Instalador-1.0.6.exe` (unos 400 MB).

`construir.bat` hace todo: si faltan instala Python 3.12 e Inno Setup con `winget`, arma un entorno de
Python aparte (`instalador\build\venv`), empaqueta el programa con PyInstaller (`gestor.spec`), descarga
una sola vez el instalador oficial de PostgreSQL 18 de EnterpriseDB a `instalador\descargas` (comprueba
su firma digital) y compila `gestor.iss` con Inno Setup. Si la descarga de PostgreSQL falla, bajarlo a mano
de <https://www.enterprisedb.com/downloads/postgres-postgresql-downloads> (Windows x86-64), dejarlo en
`instalador\descargas` y volver a correr `construir.bat`. La versión sale de `app\version.py` (se ve en el título del menú principal, en la barra de abajo y en Ayuda → Acerca de; en Windows, también en Configuración → Aplicaciones).

### Qué hace el instalador en la PC del taller

1. Copia el programa a `C:\Program Files\GESTOR` (GESTOR.exe, Configurar.exe, CopiaSeguridad.exe y
   `datos\catalogos.dump`) y crea los accesos en el menú Inicio y el escritorio.
2. Abre **Configurar GESTOR**, que pregunta si esta PC es el **servidor** (o la única PC) o un **puesto**.
   - Servidor: si falta PostgreSQL lo instala sin preguntas (solo el servidor y sus herramientas, puerto
     5432, clave de `postgres` generada al azar y guardada en `C:\ProgramData\GESTOR\admin\postgres_clave.txt`,
     que solo leen los administradores). Crea la base `gestor` con los catálogos migrados de DUNIS (compañías,
     marcas, modelos, departamentos, localidades, tareas/reclamos/servicios, empleados, parámetros…, sin
     historial), el usuario de conexión `gestor_app` con clave al azar, y pide la **clave de SUPERVISOR** y el
     **número de la primera orden**. Opcional: abrir la base a la red local (escucha en la red, regla
     `samenet` en pg_hba.conf, puerto 5432 del firewall solo para la subred local) y la **copia de seguridad
     diaria** a las 21:00 (tarea programada de Windows, 30 copias en `C:\ProgramData\GESTOR\copias` u otra
     carpeta). Al final muestra la clave de conexión para los puestos.
   - Puesto: pide el nombre o IP del servidor y esa clave de conexión, prueba la conexión y listo.
3. La configuración queda en `C:\ProgramData\GESTOR\config.ini` y `pgpass.conf` (comunes a todos los usuarios
   de Windows de esa PC; el programa la busca ahí antes que junto al .exe).

Si la base `gestor` ya existe (reinstalación o versión nueva del programa) no se toca su contenido y se
conserva la clave de conexión. **Configurar GESTOR** queda en el menú Inicio para repetirlo (por ejemplo,
para cambiar el servidor de un puesto). Desinstalar quita el programa y la tarea de copia, pero **no** borra
PostgreSQL, la base ni las copias.

### Actualizar a una versión nueva (sin perder la base)

1. Cerrar GESTOR en todas las PC.
2. Por las dudas, una copia: menú Inicio → GESTOR → **Copia de seguridad ahora**.
3. Ejecutar el instalador nuevo (`GESTOR-Instalador-1.0.6.exe`) en la misma PC, con las opciones de siempre.
   Reemplaza el programa en `C:\Program Files\GESTOR`; como ya existe `C:\ProgramData\GESTOR\config.ini`,
   **no** abre Configurar GESTOR: la base, los usuarios, la clave de conexión y la copia diaria quedan como estaban.
4. En los puestos de la red, lo mismo (paso 3).

No hace falta desinstalar antes. Si alguna vez se desinstala, la base tampoco se pierde (PostgreSQL y
`C:\ProgramData\GESTOR` no se borran) y al volver a instalar se configura como "servidor" dejando la clave de
SUPERVISOR vacía.

### Cambios

- **1.0.6** (2026-12-10), pedidos de Fernando tras la prueba general:
  - Llamadas al cliente: casilla **Concretada** (columna `coments.concreta`). El Listado de llamadas muestra solo
    las concretadas y antes no había forma de marcarlas (tampoco en el FoxPro), así que salía siempre vacío.
  - Listado de clientes "por código" y "alfabético": reporte nuevo `reportes/lclientes.json` (código, nombre
    con empresa, dirección, teléfonos, localidad y total). El CLIENTE1.FRX original era un esqueleto sin datos.
    El formato "con vehículos" sigue con el CLIENTE2 original.
- **1.0.5** (2026-12-10), correcciones de la prueba general (`pruebas/`):
  - Reclamos, Tareas y Servicios comparten la tabla ODATO y hay códigos repetidos entre ellas (8, 13, 16, 19
    y 20 son reclamo y tarea a la vez). La ficha mostraba, grababa y **borraba** por código sin mirar el tipo,
    así que en Reclamos se veía la tarea y al grabar o borrar se cambiaban las dos. Ahora la ficha usa su
    filtro también para leer, grabar, borrar e imprimir el registro (`Ficha._uno_solo`).
  - Clientes por modelo: el código aceptaba 3 cifras (PICTURE 999 del original) y hay 1147 modelos con
    código de 4 cifras; al elegirlo de la lista se cortaba y se listaba otro modelo. Ahora acepta 4 cifras.
  - Hojas de ruta (orden de reparación, presupuesto a compañías) y planilla de reclamos: "CLS MOTORES" no
    entraba en el recuadro del nombre de la empresa (estaba medido para "DUNIS"); se achicó la letra.
  - Impresión de las fichas de Autos, Modelos y Órdenes: los códigos de modelo de 4 cifras salían como `***`
    y el año como `2,019`. El listado de todos los modelos sale ordenado por marca (agrupa por marca).
  - `pruebas/`: prueba general automática (76 casos: usuarios y permisos, tablas, clientes, autos, órdenes,
    repuestos, cobros, los listados y las impresiones). Ver «Prueba general».
- **1.0.4** (2026-12-10):
  - Agrandadas un 20%, como Órdenes: Autos, Comentarios, Clientes, Listados, Tablas, Departamentos, Localidades,
    Marcas, Modelos, Recepcionistas, Reclamos, Tareas, Servicios, Usuarios y Parámetros (`pantalla.ESCALAS`;
    la fila ESPECIALES de Usuarios usa `pantalla.escala_de`).
  - Reclamos y Servicios: se quitó la etiqueta "Marcas" que quedaba debajo del título (en FoxPro la tapaba el
    título); Servicios ahora dice "Servicios" (el original decía "Reclamos").
  - Los textos DUNIS y CASEY de pantallas y reportes pasan a CLS MOTORES (por ejemplo el estado
    "PRIMARIA CLS MOTORES"). Los textos que ya no entran en su lugar se achican hasta 2 puntos.
  - Parámetros de la empresa: el instalador trae "CLS MOTORES" y carpetas sin DUNIS. Para una base ya instalada,
    `sql/04_cls_motores.sql` (o cambiarlo a mano en Tablas → Parametros Grales.).
- **1.0.3** (2026-12-09): pantalla **Órdenes** más legible. Se muestra un 20% más grande (756 × 640) con la
  misma disposición (`pantalla.ESCALAS`): posiciones, cajas, fuentes e íconos crecen en la misma proporción y
  ningún texto queda por debajo de 9 puntos (si no entra en su lugar, se achica hasta su tamaño original).
  En todas las pantallas: los botones chicos cuyo texto no entraba con el margen de Windows (cha/pin/pis/mec,
  rptos) usan un estilo liso sin margen (`pantalla.botones_compactos`), y la fuente Small Fonts (de mapa de
  bits) se reemplaza por Arial.
- **1.0.2** (2026-12-09): la versión se muestra en el título del menú principal, la barra de estado y Ayuda → Acerca de.
- **1.0.1** (2026-12-09, primera prueba de Fernando):
  - Los botones de la izquierda de TABLAS no respondían: el recuadro dibujado encima se quedaba con el clic.
    Corregido en general (`pantalla.ordenar_capas`): las cajas y líneas pasan al fondo y no reciben clics.
    Pasaba lo mismo en otras pantallas en uso: el campo de la **matrícula** en la ficha de Autos, las
    opciones de resultado de las Llamadas y las de un listado (MEDIO10).
  - Alta de clientes y autos: con la tabla vacía, lo escrito y grabado sin apretar antes **Alta** se ignoraba
    sin aviso; ahora se graba como alta. Además, cualquier error inesperado se muestra en pantalla y queda en
    `%LOCALAPPDATA%\GESTOR\errores.log` (antes, en el .exe, no se veía nada).
  - Estética: botones del menú principal dibujados como texto (Segoe UI, negro/blanco/rojo de CLS) en lugar
    de las imágenes cian; textos que se leen sobre lo que tienen debajo (líneas de color, recuadros, imágenes),
    con contraste mínimo 4,5:1; la trama de fondo detrás de los botones de las fichas pasa a un panel liso.
    Todo con `estilo = moderno`; `estilo = clasico` deja lo original.

### Usuarios de la base que trae el instalador

Del catálogo de usuarios solo viene **SUPERVISOR** (con todos los permisos y la clave que se elige al
configurar). Los usuarios de DUNIS (SEGUROS, RECEPCION, COMPRAS) no se copian: se crean los nuevos desde
Archivo → Usuarios.

### Archivos

| Archivo | Para qué |
|---|---|
| `app/configurar.py` | Configurador (Configurar.exe); la lógica se puede usar sin pantalla |
| `app/rutas.py` | Dónde buscar config.ini (`GESTOR_CONFIG`, `C:\ProgramData\GESTOR`, junto al programa) |
| `herramientas/exportar_catalogos.py` | Regenera `instalador/datos/catalogos.dump` desde una base migrada solo con catálogos |
| `instalador/gestor.spec` | PyInstaller: los tres .exe en una carpeta |
| `instalador/gestor.iss` | Inno Setup |
| `instalador/construir.ps1` / `construir.bat` | Todo lo anterior en un paso |

Si se cambian los catálogos de origen: migrar a una base vacía con `migrar_dbf.py` (modo por defecto) y
correr `python herramientas\exportar_catalogos.py --dsn "host=localhost dbname=esa_base user=postgres"`.

## Seguridad: rastro de ransomware en el equipo de DUNIS

En la copia de `DUNIS` hay archivos `Thumbs.db.id-8658776F.[mk.goro@aol.com].wallet`. Ese nombre es el
que deja el ransomware **Dharma/CrySiS** al cifrar un archivo: el equipo de origen fue atacado en algún
momento. Qué se hizo aquí:

- Nada de lo recibido se ejecutó. La migración solo abre `.DBF`/`.FPT` como datos.
- La app nueva no copia ningún archivo del sistema viejo salvo imágenes (`app\recursos`: BMP, ICO, JPG
  y los logos), verificadas una por una.
- `migrar_dbf.py` revisa las carpetas antes de leerlas: si encuentra archivos cifrados o notas de
  rescate (`.wallet`, `.id-…`, `info.hta`, etc.) se detiene; si encuentra ejecutables (`.EXE`, `.BAT`,
  `.LNK`, `.FXP`…) avisa y no los usa.

Qué conviene revisar en el equipo físico (no tenemos acceso a esa PC):

1. **No conectarlo a la red del taller nuevo** ni enchufarle pendrives que después se usen en otras PC,
   hasta revisarlo.
2. Pasar un antivirus actualizado desde fuera de Windows (disco de rescate de Kaspersky, ESET o
   Windows Defender sin conexión) y buscar archivos `*.wallet`, `*.id-*` e `info.hta` en todos los discos.
3. Revisar las carpetas de inicio (`shell:startup`, `shell:common startup`) y el Programador de tareas:
   Dharma suele dejar una copia de sí mismo ahí para volver a cifrar.
4. Si es posible, **no reutilizar ese Windows**: formatear y reinstalar. Para sacar datos, copiar solo
   `.DBF`, `.FPT`, `.CDX` (nunca `.EXE`, `.BAT`, `.LNK`, `.FXP`, `.APP`) a un pendrive recién formateado.
5. Cambiar las claves de cualquier cuenta que se haya usado en ese equipo (correo, banco, Windows,
   escritorio remoto). Dharma suele entrar por escritorio remoto (RDP) con una clave débil, así que en
   la PC nueva conviene no exponer RDP a Internet.
6. En la PC del taller nuevo: Windows actualizado con Defender activo, usuario sin permisos de
   administrador para el trabajo diario, y una **copia de seguridad diaria de PostgreSQL**
   (`pg_dump`) a un disco que no quede conectado todo el tiempo. La etapa 6 incluye un script para esto.


## Prueba general

`pruebas/prueba_general.py` abre las pantallas reales sin mostrarlas, carga datos como lo haría un usuario
(clientes, autos, órdenes con repuestos y cobros, comentarios, llamadas, cambio de matrícula...), verifica
lo grabado en la base y genera todos los listados e impresiones como PDF en `pruebas\salida`.
**Modifica la base**, por eso trabaja sobre una base aparte, `gestor_prueba`, que crea el primer paso
(no toca la base `gestor` ni la clave de `gestor_app`):

    python pruebas\crear_base_prueba.py CLAVE_DE_POSTGRES
    set PGPASSWORD=CLAVE_DE_POSTGRES
    python pruebas\prueba_general.py

Al final muestra cuántos casos dieron bien y el detalle de los que no (también en `pruebas\salida\resultados.json`).
