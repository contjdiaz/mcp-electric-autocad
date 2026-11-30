"""Genera un plano eléctrico DXF a partir de una especificación JSON (para /diseno-planos).

Se dibuja en metros (INSUNITS = 6). Los símbolos son una simplificación didáctica de la
simbología IEC 60617 que se usa en Colombia; cada proyecto define sus convenciones.
"""

from __future__ import annotations

import math
from datetime import date
from pathlib import Path
from typing import Any

import ezdxf
from ezdxf import bbox
from ezdxf.enums import TextEntityAlignment

from .calculos import cuadro_cargas

R = 0.15  # radio base de los símbolos, en metros
ALTURA_TEXTO = 0.12

CAPAS = {
    "E-MUROS": 8,
    "E-ILUMINACION": 2,
    "E-TOMAS": 5,
    "E-INTERRUPTORES": 3,
    "E-TABLEROS": 6,
    "E-CIRCUITOS": 1,
    "E-TEXTOS": 7,
    "E-CUADRO-CARGAS": 7,
    "E-CONVENCIONES": 7,
    "E-ROTULO": 7,
}

# tipo -> (nombre del bloque, capa, descripción para las convenciones)
SIMBOLOS = {
    "luminaria": ("E_LUMINARIA", "E-ILUMINACION", "Salida de iluminación en techo"),
    "luminaria_pared": ("E_APLIQUE", "E-ILUMINACION", "Salida de iluminación en pared (aplique)"),
    "toma": ("E_TOMA", "E-TOMAS", "Tomacorriente doble 120 V con polo a tierra"),
    "toma_gfci": ("E_TOMA_GFCI", "E-TOMAS", "Tomacorriente con protección GFCI"),
    "toma_220": ("E_TOMA_240", "E-TOMAS", "Tomacorriente 240 V (estufa, secadora)"),
    "salida_especial": ("E_SALIDA_ESP", "E-TOMAS", "Salida especial (calentador, aire, motobomba)"),
    "interruptor": ("E_INT_SENCILLO", "E-INTERRUPTORES", "Interruptor sencillo"),
    "interruptor_doble": ("E_INT_DOBLE", "E-INTERRUPTORES", "Interruptor doble"),
    "conmutable": ("E_INT_CONMUTABLE", "E-INTERRUPTORES", "Interruptor conmutable (3 vías)"),
    "tablero": ("E_TABLERO", "E-TABLEROS", "Tablero de distribución"),
    "medidor": ("E_MEDIDOR", "E-TABLEROS", "Medidor de energía"),
}


def _definir_bloques(doc) -> None:
    def nuevo(nombre: str):
        blk = doc.blocks.new(nombre)
        blk.add_attdef("CIRCUITO", (R * 1.2, R * 0.6), dxfattribs={"height": ALTURA_TEXTO * 0.8, "layer": "E-TEXTOS"})
        return blk

    b = nuevo("E_LUMINARIA")  # círculo con aspa (IEC 60617 lámpara)
    b.add_circle((0, 0), R)
    d = R * math.cos(math.radians(45))
    b.add_line((-d, -d), (d, d))
    b.add_line((-d, d), (d, -d))

    b = nuevo("E_APLIQUE")
    b.add_circle((0, 0), R * 0.8)
    b.add_line((-R * 0.56, -R * 0.56), (R * 0.56, R * 0.56))
    b.add_line((-R * 0.56, R * 0.56), (R * 0.56, -R * 0.56))
    b.add_line((0, -R * 0.8), (0, -R * 1.4))

    for nombre, extra in (("E_TOMA", None), ("E_TOMA_GFCI", "GFCI"), ("E_TOMA_240", "240")):
        b = nuevo(nombre)
        b.add_circle((0, 0), R)
        b.add_line((-R * 0.35, -R * 0.5), (-R * 0.35, R * 0.5))
        b.add_line((R * 0.35, -R * 0.5), (R * 0.35, R * 0.5))
        if extra:
            b.add_text(extra, height=ALTURA_TEXTO * 0.6, dxfattribs={"layer": "E-TEXTOS"}).set_placement(
                (0, -R * 1.6), align=TextEntityAlignment.MIDDLE_CENTER)
        if nombre == "E_TOMA_240":
            b.add_line((0, -R * 0.5), (0, R * 0.5))

    b = nuevo("E_SALIDA_ESP")
    b.add_lwpolyline([(-R, -R), (R, -R), (R, R), (-R, R)], close=True)
    b.add_text("E", height=ALTURA_TEXTO).set_placement((0, 0), align=TextEntityAlignment.MIDDLE_CENTER)

    def interruptor(nombre: str, marcas: int, conmutable: bool = False):
        b = nuevo(nombre)
        b.add_circle((0, 0), R * 0.35)
        ang = math.radians(60)
        fin = (R * 1.6 * math.cos(ang), R * 1.6 * math.sin(ang))
        b.add_line((R * 0.35 * math.cos(ang), R * 0.35 * math.sin(ang)), fin)
        for i in range(marcas):
            t = 1 - 0.25 * i
            px, py = fin[0] * t, fin[1] * t
            b.add_line((px, py), (px + R * 0.45, py - R * 0.26))
        if conmutable:
            b.add_line((-R * 0.35 * math.cos(ang), -R * 0.35 * math.sin(ang)), (-fin[0], -fin[1]))
            b.add_line((-fin[0], -fin[1]), (-fin[0] - R * 0.45, -fin[1] + R * 0.26))

    interruptor("E_INT_SENCILLO", 1)
    interruptor("E_INT_DOBLE", 2)
    interruptor("E_INT_CONMUTABLE", 1, conmutable=True)

    b = nuevo("E_TABLERO")
    w, h = R * 4, R * 1.6
    b.add_lwpolyline([(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)], close=True)
    b.add_solid([(-w / 2, -h / 2), (w / 2, -h / 2), (-w / 2, h / 2)])  # mitad rellena

    b = nuevo("E_MEDIDOR")
    b.add_circle((0, 0), R * 1.3)
    b.add_text("kWh", height=ALTURA_TEXTO * 0.8).set_placement((0, 0), align=TextEntityAlignment.MIDDLE_CENTER)


def _texto(msp, txt: str, pos, capa: str, h: float = ALTURA_TEXTO, align=TextEntityAlignment.LEFT):
    msp.add_text(str(txt), height=h, dxfattribs={"layer": capa}).set_placement(pos, align=align)


def _tabla(msp, x0: float, y0: float, encabezado: list[str], filas: list[list[Any]], anchos: list[float], capa: str, titulo: str) -> float:
    """Dibuja una tabla con líneas y textos. Devuelve la Y inferior."""
    fila_h = ALTURA_TEXTO * 2.4
    _texto(msp, titulo, (x0, y0 + fila_h * 0.5), capa, h=ALTURA_TEXTO * 1.4)
    todas = [encabezado] + [[("" if v is None else v) for v in f] for f in filas]
    ancho_total = sum(anchos)
    y = y0
    for i, fila in enumerate(todas):
        msp.add_line((x0, y), (x0 + ancho_total, y), dxfattribs={"layer": capa})
        x = x0
        for valor, ancho in zip(fila, anchos):
            _texto(msp, valor, (x + 0.05, y - fila_h * 0.65), capa, h=ALTURA_TEXTO * (0.9 if i else 1.0))
            x += ancho
        y -= fila_h
    msp.add_line((x0, y), (x0 + ancho_total, y), dxfattribs={"layer": capa})
    x = x0
    for ancho in [0] + anchos:
        x += ancho
        msp.add_line((x, y0), (x, y), dxfattribs={"layer": capa})
    return y


def generar_plano(espec: dict[str, Any], ruta_salida: str) -> dict[str, Any]:
    """espec: titulo, proyecto, disenador, matricula, sistema, muros, tablero, elementos, circuitos."""
    salida = Path(ruta_salida).expanduser().resolve()
    if salida.suffix.lower() != ".dxf":
        raise ValueError("La salida debe terminar en .dxf")
    salida.parent.mkdir(parents=True, exist_ok=True)

    doc = ezdxf.new("R2013", setup=True)
    doc.header["$INSUNITS"] = 6  # metros
    for nombre, color in CAPAS.items():
        doc.layers.add(nombre, color=color)
    _definir_bloques(doc)
    msp = doc.modelspace()

    for muro in espec.get("muros", []):
        msp.add_lwpolyline([tuple(p) for p in muro], dxfattribs={"layer": "E-MUROS", "const_width": 0.1})

    tablero = espec.get("tablero", {"nombre": "TP", "x": 0, "y": 0})
    pos_tablero = (tablero["x"], tablero["y"])
    msp.add_blockref("E_TABLERO", pos_tablero, dxfattribs={"layer": "E-TABLEROS"}).add_auto_attribs({"CIRCUITO": tablero.get("nombre", "TP")})
    if "medidor" in espec:
        m = espec["medidor"]
        msp.add_blockref("E_MEDIDOR", (m["x"], m["y"]), dxfattribs={"layer": "E-TABLEROS"}).add_auto_attribs({"CIRCUITO": "M"})
        msp.add_line((m["x"], m["y"]), pos_tablero, dxfattribs={"layer": "E-CIRCUITOS", "linetype": "DASHED"})
        _texto(msp, "ACOMETIDA", ((m["x"] + tablero["x"]) / 2, (m["y"] + tablero["y"]) / 2 + 0.1), "E-TEXTOS")

    usados: set[str] = {"tablero"}
    por_circuito: dict[str, list[tuple[float, float]]] = {}
    desconocidos = []
    for el in espec.get("elementos", []):
        tipo = el["tipo"]
        if tipo not in SIMBOLOS:
            desconocidos.append(tipo)
            continue
        bloque, capa, _desc = SIMBOLOS[tipo]
        circuito = el.get("circuito", "")
        ref = msp.add_blockref(bloque, (el["x"], el["y"]), dxfattribs={"layer": capa, "rotation": el.get("rotacion", 0)})
        ref.add_auto_attribs({"CIRCUITO": circuito})
        if el.get("etiqueta"):
            _texto(msp, el["etiqueta"], (el["x"] - R, el["y"] - R * 2.2), "E-TEXTOS", h=ALTURA_TEXTO * 0.7)
        usados.add(tipo)
        if circuito:
            por_circuito.setdefault(circuito, []).append((el["x"], el["y"]))

    # Recorrido de cada circuito: tablero -> salidas en el orden dado (trazo esquemático, no ruta real).
    for cid, puntos in por_circuito.items():
        msp.add_lwpolyline([pos_tablero] + puntos, dxfattribs={"layer": "E-CIRCUITOS"})
        _texto(msp, cid, (pos_tablero[0] + 0.1, pos_tablero[1] + R * 2 + 0.18 * list(por_circuito).index(cid)), "E-CIRCUITOS", h=ALTURA_TEXTO * 0.8)

    ext = bbox.extents(msp, fast=True)
    x_der = (ext.extmax.x if ext.has_data else 10) + 1.5
    y_sup = ext.extmax.y if ext.has_data else 10

    sistema = espec.get("sistema", "120/240 1F")
    resultado = None
    y = y_sup
    if espec.get("circuitos"):
        resultado = cuadro_cargas(espec["circuitos"], sistema)
        filas = [[f["circuito"], f["descripcion"][:24], f["salidas"], f["carga_w"], f["tension_v"], f["fase"],
                  f["corriente_a"], f["interruptor"], f"{f['calibre_awg']} AWG", f["caida_pct"]] for f in resultado["circuitos"]]
        filas.append(["TOTAL", "", "", resultado["carga_instalada_w"], "", "", "", "", "", ""])
        y = _tabla(msp, x_der, y_sup, ["CTO", "DESCRIPCION", "SAL.", "W", "V", "FASE", "I (A)", "PROT.", "CALIBRE", "ΔV %"],
                   filas, [0.6, 2.6, 0.5, 0.8, 0.5, 0.6, 0.7, 0.9, 0.9, 0.6], "E-CUADRO-CARGAS",
                   f"CUADRO DE CARGAS - TABLERO {tablero.get('nombre', 'TP')} - {sistema}")
        balance = ", ".join(f"{k}: {v} W" for k, v in resultado["carga_por_fase_w"].items())
        _texto(msp, f"Carga por fase: {balance}. Desbalance {resultado['desbalance_pct']} %", (x_der, y - 0.3), "E-CUADRO-CARGAS")
        y -= 1.0

    # Convenciones
    _texto(msp, "CONVENCIONES", (x_der, y), "E-CONVENCIONES", h=ALTURA_TEXTO * 1.4)
    y -= 0.5
    for tipo in SIMBOLOS:
        if tipo not in usados:
            continue
        bloque, _capa, desc = SIMBOLOS[tipo]
        msp.add_blockref(bloque, (x_der + 0.3, y), dxfattribs={"layer": "E-CONVENCIONES"})
        _texto(msp, desc, (x_der + 0.9, y), "E-CONVENCIONES", align=TextEntityAlignment.MIDDLE_LEFT)
        y -= 0.5

    # Rótulo
    y -= 0.4
    alto, ancho = 2.0, 9.2
    msp.add_lwpolyline([(x_der, y), (x_der + ancho, y), (x_der + ancho, y - alto), (x_der, y - alto)], close=True, dxfattribs={"layer": "E-ROTULO"})
    lineas = [
        f"PROYECTO: {espec.get('proyecto', espec.get('titulo', 'SIN NOMBRE'))}",
        f"PLANO: {espec.get('titulo', 'INSTALACIONES ELECTRICAS')}   ESCALA: {espec.get('escala', '1:50')}",
        f"DISEÑÓ: {espec.get('disenador', 'ESTUDIANTE')}   MATRICULA: {espec.get('matricula', 'N/A (ejercicio)')}",
        f"FECHA: {espec.get('fecha', date.today().isoformat())}   REV: {espec.get('revision', '0')}   NORMA: RETIE / NTC 2050",
    ]
    for i, l in enumerate(lineas):
        _texto(msp, l, (x_der + 0.15, y - 0.35 - i * 0.45), "E-ROTULO")
    msp.add_text("NOTA: Plano didáctico generado por planos-mcp. No apto para construcción.", height=ALTURA_TEXTO * 0.8,
                 dxfattribs={"layer": "E-TEXTOS"}).set_placement((x_der, y - alto - 0.3))

    doc.saveas(salida)
    return {
        "archivo": str(salida),
        "elementos_dibujados": sum(len(v) for v in por_circuito.values()),
        "circuitos": list(por_circuito),
        "tipos_desconocidos_omitidos": sorted(set(desconocidos)),
        "tipos_validos": sorted(SIMBOLOS),
        "cuadro_de_cargas": resultado,
        "siguiente_paso": "Ábrelo en AutoCAD con la tool abrir_en_autocad, o analízalo con revisar_plano.",
    }
