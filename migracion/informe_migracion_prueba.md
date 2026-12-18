# Informe de migración GESTOR → PostgreSQL

Fecha: 2026-12-04 19:13  ·  Origen: `/home/claude/gestor_all/DUNIS/DATOS`

| Tabla | DBF | Leídos | Cargados | Duplicados | Rechazados | Creados sin origen | Nota |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| param | PARAM.DBF | 1 | 1 | 0 | 0 | 0 |  |
| deptos | DEPTOS.DBF | 21 | 21 | 0 | 0 | 0 |  |
| marcas | MARCAS.DBF | 124 | 122 | 2 | 0 | 4 |  |
| recepcio | RECEPCIO.DBF | 3 | 3 | 0 | 0 | 0 |  |
| acreeds | ACREEDS.DBF | 534 | 534 | 0 | 0 | 0 |  |
| seccion | SECCION.DBF | 0 | 0 | 0 | 0 | 0 |  |
| empleado | EMPLEADO.DBF | 185 | 177 | 0 | 8 | 0 |  |
| tblocal | TBLOCAL.DBF | 97 | 97 | 0 | 0 | 1 | vacío en el origen: tomado de la copia complementaria (2006-04-05) |
| tbautos | TBAUTOS.DBF | 2.106 | 2.100 | 6 | 0 | 43 |  |
| cia_seg | CIA_SEG.DBF | 28 | 10 | 0 | 18 | 0 | vacío en el origen: tomado de la copia complementaria (2006-03-17) |
| odato | ODATO.DBF | 98 | 98 | 0 | 0 | 0 | vacío en el origen: tomado de la copia complementaria (2004-03-09) |
| usuarios | USUARIOS.DBF | 4 | 4 | 0 | 0 | 0 | vacío en el origen: tomado de la copia complementaria (2008-06-03) |
| coments | COMENTS.DBF | 348 | 348 | 0 | 0 | 0 | vacío en el origen: tomado de la copia complementaria (2008-06-03) |
| compone | COMPONE.DBF | 1 | 0 | 0 | 0 | 0 | vacío en el origen: tomado de la copia complementaria (2003-12-08) |
| clientes | CLIENTES.DBF | 19.058 | 18.849 | 196 | 13 | 41 |  |
| autos | AUTOS.DBF | 22.680 | 22.635 | 45 | 0 | 42 |  |
| ordenes | ordenes.dbf | 17.450 | 17.447 | 3 | 0 | 0 |  |
| linord | linord.dbf | 227.211 | 227.112 | 0 | 99 | 0 |  |
| cobros | COBROS.DBF | 29.488 | 29.488 | 0 | 0 | 0 |  |
| movim | movim.dbf | 127.938 | 127.938 | 0 | 0 | 0 |  |
| cbiomat | CBIOMAT.DBF | 112.810 | 112.810 | 0 | 0 | 0 | vacío en el origen: tomado de la copia complementaria (2002-02-15) |

## Incidencias por motivo

| Tabla | Motivo | Cantidad |
| --- | --- | ---: |
| autos | campo OBSERVA: 64 valores ilegibles quedaron vacíos | 1 |
| autos | clave primaria duplicada (se cargó el primero) | 45 |
| autos | cliente inexistente: se creó sin datos | 40 |
| cia_seg | clave primaria vacía | 18 |
| clientes | clave primaria duplicada (se cargó el primero) | 196 |
| clientes | clave primaria vacía | 13 |
| empleado | clave primaria vacía | 8 |
| linord | 1 registros dañados (marca b'\x1a') omitidos | 1 |
| linord | línea de una orden inexistente | 99 |
| marcas | clave primaria duplicada (se cargó el primero) | 2 |
| movim | 6 registros dañados (marca b'\x00') omitidos | 1 |
| movim | campo FECHA: 1 valores ilegibles quedaron vacíos | 1 |
| ordenes | campo SECCION: 30 valores ilegibles quedaron vacíos | 1 |
| ordenes | clave primaria duplicada (se cargó el primero) | 3 |
| ordenes | cliente inexistente: se creó sin datos | 1 |
| ordenes | matrícula sin ficha de auto: se creó el auto sin datos | 42 |
| tbautos | clave primaria duplicada (se cargó el primero) | 6 |

El detalle (con el registro original) está en la tabla `gestor.migracion_incidencias`.
