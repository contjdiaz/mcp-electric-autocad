"""Lectura y análisis de planos DXF con ezdxf (no necesita AutoCAD)."""

from __future__ import annotations

import math
import statistics
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Any

import ezdxf
from ezdxf import bbox
from ezdxf import path as ezpath
from ezdxf.document import Drawing

UNIDADES = {0: "sin unidad", 1: "pulgadas", 2: "pies", 4: "mm", 5: "cm", 6: "m"}
TIPOS_TEXTO = ("TEXT", "MTEXT")


def _validar_ruta(ruta: str) -> Path:
    p = Path(ruta).expanduser().resolve()
    if not p.exists():
        raise FileNotFoundError(f"No existe el archivo: {p}")
    if p.suffix.lower() == ".dwg":
        raise ValueError(
            f"{p.name} es un DWG. Conviértelo primero con la tool 'exportar_dxf' "
            "(usa AutoCAD 2027 abierto o el ODA File Converter) y analiza el DXF resultante."
        )
    if p.suffix.lower() != ".dxf":
        raise ValueError(f"Formato no soportado: {p.suffix}. Usa .dxf (o .dwg vía exportar_dxf).")
    return p


@lru_cache(maxsize=8)
def _leer(ruta: str, mtime: float) -> Drawing:  # mtime invalida la caché si el archivo cambia
    try:
        return ezdxf.readfile(ruta)
    except ezdxf.DXFStructureError:
        from ezdxf import recover

        doc, _auditor = recover.readfile(ruta)
        return doc


def cargar(ruta: str) -> Drawing:
    p = _validar_ruta(ruta)
    return _leer(str(p), p.stat().st_mtime)


def _texto_plano(e) -> str:
    if e.dxftype() == "MTEXT":
        return e.plain_text().strip()
    return (e.dxf.text or "").strip()


def _entidades(doc: Drawing, capa: str | None = None):
    msp = doc.modelspace()
    for e in msp:
        if capa and e.dxf.get("layer", "0").upper() != capa.upper():
            continue
        yield e


def _unidad(doc: Drawing) -> str:
    return UNIDADES.get(doc.header.get("$INSUNITS", 0), f"código {doc.header.get('$INSUNITS')}")


def resumen(ruta: str) -> dict[str, Any]:
    doc = cargar(ruta)
    msp = doc.modelspace()
    tipos = Counter(e.dxftype() for e in msp)
    bloques = Counter(
        e.dxf.name for e in msp.query("INSERT") if not e.dxf.name.startswith("*")
    )
    try:
        ext = bbox.extents(msp, fast=True)
        extension = {
            "min": [round(ext.extmin.x, 2), round(ext.extmin.y, 2)],
            "max": [round(ext.extmax.x, 2), round(ext.extmax.y, 2)],
            "ancho": round(ext.size.x, 2),
            "alto": round(ext.size.y, 2),
        } if ext.has_data else None
    except Exception:  # extensión es informativa; no debe tumbar el resumen
        extension = None
    return {
        "archivo": str(Path(ruta).name),
        "version_dxf": doc.dxfversion,
        "unidades": _unidad(doc),
        "capas": len(doc.layers),
        "entidades_por_tipo": dict(tipos.most_common()),
        "total_entidades": sum(tipos.values()),
        "bloques_mas_usados": dict(bloques.most_common(15)),
        "layouts": [l.name for l in doc.layouts],
        "extension_modelo": extension,
    }


def listar_capas(ruta: str) -> list[dict[str, Any]]:
    doc = cargar(ruta)
    conteo = Counter(e.dxf.get("layer", "0") for e in doc.modelspace())
    capas = []
    for layer in doc.layers:
        nombre = layer.dxf.name
        capas.append({
            "capa": nombre,
            "color": layer.color,
            "tipo_linea": layer.dxf.get("linetype", "Continuous"),
            "encendida": layer.is_on(),
            "congelada": layer.is_frozen(),
            "entidades": conteo.get(nombre, 0),
        })
    return sorted(capas, key=lambda c: -c["entidades"])


def contar_bloques(ruta: str, capa: str | None = None) -> list[dict[str, Any]]:
    doc = cargar(ruta)
    datos: dict[str, dict[str, Any]] = {}
    for e in _entidades(doc, capa):
        if e.dxftype() != "INSERT" or e.dxf.name.startswith("*"):
            continue
        d = datos.setdefault(e.dxf.name, {"cantidad": 0, "capas": Counter(), "atributos": defaultdict(Counter)})
        d["cantidad"] += 1
        d["capas"][e.dxf.get("layer", "0")] += 1
        for att in e.attribs:
            if att.dxf.text:
                d["atributos"][att.dxf.tag][att.dxf.text] += 1
    salida = []
    for nombre, d in sorted(datos.items(), key=lambda kv: -kv[1]["cantidad"]):
        salida.append({
            "bloque": nombre,
            "cantidad": d["cantidad"],
            "capas": dict(d["capas"]),
            # p. ej. {"CIRCUITO": {"C1": 6, "C2": 4}} -> cuántos de este símbolo hay por circuito
            "atributos": {tag: dict(vals.most_common(20)) for tag, vals in d["atributos"].items()},
        })
    return salida


def extraer_textos(
    ruta: str, capa: str | None = None, contiene: str | None = None, limite: int = 400
) -> dict[str, Any]:
    doc = cargar(ruta)
    filtro = contiene.upper() if contiene else None
    textos = []
    for e in _entidades(doc, capa):
        items = []
        if e.dxftype() in TIPOS_TEXTO:
            items.append((e.dxftype(), _texto_plano(e), e.dxf.insert, e.dxf.get("layer", "0")))
        elif e.dxftype() == "INSERT":
            for att in e.attribs:
                items.append((f"ATTRIB {att.dxf.tag}", (att.dxf.text or "").strip(), att.dxf.insert, att.dxf.get("layer", "0")))
        for tipo, txt, pos, lay in items:
            if not txt or (filtro and filtro not in txt.upper()):
                continue
            textos.append({"texto": txt, "tipo": tipo, "capa": lay, "x": round(pos.x, 3), "y": round(pos.y, 3)})
    return {"total": len(textos), "truncado": len(textos) > limite, "textos": textos[:limite]}


def _textos_con_altura(doc: Drawing, capa: str | None):
    for e in _entidades(doc, capa):
        if e.dxftype() == "TEXT":
            yield _texto_plano(e), e.dxf.insert, e.dxf.get("height", 1.0)
        elif e.dxftype() == "MTEXT":
            yield _texto_plano(e), e.dxf.insert, e.dxf.get("char_height", 1.0)
        elif e.dxftype() == "ACAD_TABLE":
            try:
                for v in e.virtual_entities():
                    if v.dxftype() == "MTEXT":
                        yield _texto_plano(v), v.dxf.insert, v.dxf.get("char_height", 1.0)
            except Exception:
                continue


def extraer_tablas(ruta: str, capa: str | None = None, tolerancia: float | None = None, max_filas: int = 120) -> dict[str, Any]:
    """Reconstruye tablas (cuadros de carga, rótulos) agrupando textos por fila (misma Y)."""
    doc = cargar(ruta)
    textos = [(t, p, h) for t, p, h in _textos_con_altura(doc, capa) if t]
    if not textos:
        return {"filas": [], "nota": "No hay textos en esa capa."}
    if tolerancia is None:
        tolerancia = statistics.median(h for _, _, h in textos) * 0.6
    textos.sort(key=lambda t: -t[1].y)
    filas: list[list[tuple[str, Any]]] = []
    y_fila = None
    for t, p, _h in textos:
        if y_fila is None or abs(p.y - y_fila) > tolerancia:
            filas.append([])
            y_fila = p.y
        filas[-1].append((t, p))
    tabla = [[t for t, p in sorted(f, key=lambda tp: tp[1].x)] for f in filas]
    return {
        "tolerancia_y": round(tolerancia, 4),
        "total_filas": len(tabla),
        "filas": tabla[:max_filas],
        "nota": "Filas reconstruidas por posición; revisa columnas combinadas o textos multilínea.",
    }


def _longitud(e) -> float:
    t = e.dxftype()
    if t == "LINE":
        return e.dxf.start.distance(e.dxf.end)
    if t == "ARC":
        ang = (e.dxf.end_angle - e.dxf.start_angle) % 360
        return math.radians(ang) * e.dxf.radius
    if t in ("LWPOLYLINE", "POLYLINE", "SPLINE"):
        pts = list(ezpath.make_path(e).flattening(0.01))
        return sum(a.distance(b) for a, b in zip(pts, pts[1:]))
    return 0.0


def longitudes_por_capa(ruta: str, capa: str | None = None) -> dict[str, Any]:
    """Suma de longitudes de líneas/polilíneas/arcos por capa (útil para estimar tubería y cable)."""
    doc = cargar(ruta)
    total: Counter = Counter()
    for e in _entidades(doc, capa):
        if e.dxftype() in ("LINE", "ARC", "LWPOLYLINE", "POLYLINE", "SPLINE"):
            try:
                total[e.dxf.get("layer", "0")] += _longitud(e)
            except Exception:
                continue
    return {
        "unidades": _unidad(doc),
        "longitud_por_capa": {k: round(v, 3) for k, v in total.most_common()},
        "nota": "Longitud en planta, en unidades del dibujo. No incluye bajantes/subidas verticales ni reservas.",
    }


PALABRAS_CLAVE = {
    "cuadro_de_cargas": ["CUADRO DE CARGA", "CUADRO DE CARGAS", "CTO", "CIRCUITO"],
    "diagrama_unifilar": ["UNIFILAR"],
    "convenciones": ["CONVENCION", "CONVENCIÓN", "SIMBOLOG", "LEYENDA"],
    "rotulo": ["ESCALA", "PLANO", "FECHA", "DISEÑ", "DISEN", "REVIS"],
    "matricula_profesional": ["MATRICULA", "MATRÍCULA", "M.P.", "MP."],
    "tablero": ["TABLERO", "TAB.", "TP", "TG"],
    "acometida_o_medidor": ["ACOMETIDA", "MEDIDOR", "CONTADOR"],
    "puesta_a_tierra": ["TIERRA", "SPT", "VARILLA", "ELECTRODO"],
    "notas": ["NOTA"],
}


def revisar_plano(ruta: str) -> dict[str, Any]:
    """Hechos verificables para una revisión: qué elementos aparecen y qué problemas de dibujo hay."""
    doc = cargar(ruta)
    textos = [t.upper() for t, _p, _h in _textos_con_altura(doc, None) if t]
    for e in doc.modelspace().query("INSERT"):
        textos.extend((a.dxf.text or "").upper() for a in e.attribs)
    encontrados = {}
    for clave, palabras in PALABRAS_CLAVE.items():
        hits = [t for t in textos if any(p in t for p in palabras)]
        encontrados[clave] = {"aparece": bool(hits), "ejemplos": hits[:3]}

    capas = listar_capas(ruta)
    en_capa_0 = sum(1 for e in doc.modelspace() if e.dxf.get("layer", "0") == "0")
    alturas = [round(h, 3) for _t, _p, h in _textos_con_altura(doc, None)]
    bloques_sin_atributos = [
        b["bloque"] for b in contar_bloques(ruta) if not b["atributos"]
    ]
    problemas = []
    if doc.header.get("$INSUNITS", 0) == 0:
        problemas.append("INSUNITS sin definir: no se sabe si el dibujo está en m, cm o mm.")
    if en_capa_0:
        problemas.append(f"{en_capa_0} entidades en la capa 0 (mala práctica: dificulta filtrar e imprimir).")
    vacias = [c["capa"] for c in capas if c["entidades"] == 0 and c["capa"] not in ("0", "Defpoints")]
    if vacias:
        problemas.append(f"Capas vacías: {', '.join(vacias[:15])}.")
    if alturas and len(set(alturas)) > 8:
        problemas.append(f"{len(set(alturas))} alturas de texto distintas: falta estandarizar estilos de texto.")
    for clave, info in encontrados.items():
        if not info["aparece"]:
            problemas.append(f"No se encontró texto que indique: {clave.replace('_', ' ')}.")
    return {
        "elementos_detectados": encontrados,
        "bloques_sin_atributos": bloques_sin_atributos,
        "problemas_de_dibujo": problemas,
        "nota": "Detección por palabras clave y geometría. Lo que no aparece puede estar en otro plano, en un XREF o en el layout (paper space).",
    }
