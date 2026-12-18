"""Convierte los reportes de FoxPro (.FRX/.FRT) a JSON para el motor de reportes de la app.

    python herramientas/frx_a_json.py <carpeta con FRX> app/reportes [NOMBRE ...]

Solo lee los registros de la plataforma WINDOWS. Unidades: 1/10000 de pulgada.
Se queda con: bandas (tipo, alto, expresión de grupo), etiquetas, campos, líneas, cajas,
imágenes y variables, con fuente, colores, alineación, totales y condiciones de impresión.
"""
import json
import os
import shutil
import struct
import sys
import tempfile

from dbfread import DBF

BANDAS = {0: "titulo", 1: "encabezado", 2: "enc_columna", 3: "enc_grupo", 4: "detalle", 5: "pie_grupo",
          6: "pie_columna", 7: "pie_pagina", 8: "resumen"}
TIPOS = {5: "etiqueta", 6: "linea", 7: "caja", 8: "campo", 17: "imagen", 18: "variable"}
MOVIDOS = []
BARRA = 2083.333   # alto de la barra de cada banda en el diseñador (las posiciones la incluyen)


def abrir(ruta):
    """dbfread necesita que el memo tenga extensión .FPT: se copia el par a un temporal."""
    base = os.path.splitext(ruta)[0]
    memo = next((base + e for e in (".FRT", ".frt", ".Frt") if os.path.exists(base + e)), None)
    tmp = tempfile.mkdtemp()
    shutil.copy(ruta, os.path.join(tmp, "r.dbf"))
    if memo:
        shutil.copy(memo, os.path.join(tmp, "r.fpt"))
    return DBF(os.path.join(tmp, "r.dbf"), encoding="cp1252", char_decode_errors="replace",
               ignore_missing_memofile=True, raw=False)


def txt(v):
    if v is None:
        return ""
    if isinstance(v, bytes):
        return v.decode("cp1252", "replace")
    return str(v).replace("\x00", "").strip()


def color(r, pre):
    v = [r.get(pre + c) for c in ("RED", "GREEN", "BLUE")]
    if any(x is None or x < 0 for x in v):
        return None
    return [int(x) for x in v]


def convertir(ruta):
    filas = [r for r in abrir(ruta) if txt(r.get("PLATFORM")).upper() == "WINDOWS"]
    if not filas:
        return None
    cab = filas[0]
    orient, papel = 1, 9
    t2 = cab.get("TAG2")
    if isinstance(t2, str):
        t2 = t2.encode("cp1252", "replace")
    if t2 and len(t2) >= 48:
        o, p = struct.unpack("<hh", t2[44:48])
        orient = o if o in (1, 2) else 1
        papel = p if p in (1, 5, 9) else 9
    bandas, y = [], 0.0
    for r in filas:
        if r["OBJTYPE"] == 9:
            b = dict(tipo=BANDAS.get(r["OBJCODE"], str(r["OBJCODE"])), alto=float(r["HEIGHT"] or 0),
                     expr=txt(r.get("EXPR")) or None, inicio=y, nueva_pagina=bool(r.get("PAGEBREAK")),
                     repetir_enc=bool(r.get("SWAPHEADER")), objetos=[])
            if b["tipo"] in ("enc_grupo", "pie_grupo"):
                b["nueva_pagina"] = bool(r.get("PAGEBREAK") or r.get("EJECTBEFOR"))
            bandas.append(b)
            y += b["alto"] + BARRA
    variables, maxx = [], 0
    for r in filas[1:]:
        t = TIPOS.get(r["OBJTYPE"])
        if t is None:
            continue
        if t == "variable":
            variables.append(dict(nombre=txt(r.get("NAME")).lower(), expr=txt(r.get("EXPR")),
                                  inicial=txt(r.get("TAG")) or None, total=r.get("TOTALTYPE") or 0,
                                  reinicio=r.get("RESETTOTAL") or 1))
            continue
        vpos = float(r["VPOS"] or 0)
        o = dict(tipo=t, x=float(r["HPOS"] or 0), w=float(r["WIDTH"] or 0), h=float(r["HEIGHT"] or 0),
                 expr=txt(r.get("EXPR")) or None)
        maxx = max(maxx, o["x"] + o["w"])
        if t in ("etiqueta", "campo"):
            o.update(fuente=[txt(r.get("FONTFACE")) or "Arial", r.get("FONTSIZE") or 10, r.get("FONTSTYLE") or 0],
                     alinear=r.get("OFFSET") or 0, color=color(r, "PEN"), fondo=color(r, "FILL"),
                     transparente=(r.get("MODE") or 0) == 1)
        if t == "campo":
            o.update(picture=txt(r.get("PICTURE")) or None, total=r.get("TOTALTYPE") or 0,
                     reinicio=r.get("RESETTOTAL") or 1, estirar=bool(r.get("STRETCH")),
                     flotar=bool(r.get("FLOAT")), cuando=txt(r.get("SUPEXPR")) or None,
                     sin_repetir=bool(r.get("SUPVALCHNG")))
        if t in ("linea", "caja"):
            o.update(pen=r.get("PENSIZE") or 0, patron_pen=r.get("PENPAT") or 0, color=color(r, "PEN"),
                     fondo=color(r, "FILL"), relleno=r.get("FILLPAT") or 0, curva=r.get("OFFSET") or 0)
        if t == "imagen":
            o.update(archivo=txt(r.get("NAME")).split("\\")[-1].lower() or None)
        # Banda a la que pertenece: la última que empieza antes (con su barra)
        banda = None
        for b in bandas:
            if vpos >= b["inicio"] - 1:
                banda = b
        if banda is None:
            continue
        # Arriba de todo en la barra de la banda (fuera de su área: pasa con bandas de alto 0):
        # FoxPro lo imprime con la banda siguiente.
        i = bandas.index(banda)
        if vpos > banda["inicio"] + banda["alto"] + 1 and i + 1 < len(bandas):
            MOVIDOS.append((os.path.basename(ruta), banda["tipo"], bandas[i + 1]["tipo"], o.get("expr"), round(vpos - banda["inicio"] - banda["alto"]), banda["alto"], o.get("h")))
            banda = bandas[i + 1]
            vpos = max(vpos, banda["inicio"])
        o["y"] = vpos - banda["inicio"]
        banda["objetos"].append(o)
    for b in bandas:
        del b["inicio"]
    if maxx > 82700 and orient == 1:
        orient = 2
    return dict(nombre=os.path.splitext(os.path.basename(ruta))[0].lower(), orientacion=orient, papel=papel,
                bandas=bandas, variables=variables)


def main():
    origen, destino = sys.argv[1], sys.argv[2]
    pedidos = {n.lower() for n in sys.argv[3:]}
    os.makedirs(destino, exist_ok=True)
    n = 0
    for f in sorted(os.listdir(origen)):
        base, ext = os.path.splitext(f)
        if ext.lower() != ".frx" or (pedidos and base.lower() not in pedidos):
            continue
        try:
            rep = convertir(os.path.join(origen, f))
        except Exception as e:   # noqa: BLE001
            print("ERROR", f, e)
            continue
        if rep:
            with open(os.path.join(destino, base.lower() + ".json"), "w", encoding="utf-8") as fh:
                json.dump(rep, fh, ensure_ascii=False, indent=0)
            n += 1
    print(f"{n} reportes convertidos")


if __name__ == "__main__":
    main()
