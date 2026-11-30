"""Recursos de estudio: catálogo curado (data/recursos.yaml) + búsqueda en tu biblioteca local.

La biblioteca es la carpeta biblioteca/: pon ahí tus PDF (normas que compraste, apuntes,
catálogos de fabricantes), .md o .txt, y el MCP busca dentro de ellos.
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

EXTENSIONES = {".pdf", ".md", ".txt"}


def _normalizar(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def _terminos(consulta: str) -> list[str]:
    return [t for t in re.findall(r"\w+", _normalizar(consulta)) if len(t) > 2]


def buscar_catalogo(ruta_catalogo: Path, consulta: str = "") -> list[dict[str, Any]]:
    catalogo = yaml.safe_load(ruta_catalogo.read_text(encoding="utf-8")) or []
    terminos = _terminos(consulta)
    if not terminos:
        return catalogo
    puntuados = []
    for r in catalogo:
        texto = _normalizar(" ".join([r.get("titulo", ""), r.get("descripcion", ""), " ".join(r.get("temas", []))]))
        puntos = sum(texto.count(t) for t in terminos)
        if puntos:
            puntuados.append((puntos, r))
    return [r for _p, r in sorted(puntuados, key=lambda x: -x[0])]


@lru_cache(maxsize=64)
def _paginas(ruta: str, mtime: float) -> list[str]:
    p = Path(ruta)
    if p.suffix.lower() == ".pdf":
        from pypdf import PdfReader

        try:
            return [(pg.extract_text() or "") for pg in PdfReader(p).pages]
        except Exception as e:
            return [f"[No se pudo leer el PDF: {e}]"]
    return [p.read_text(encoding="utf-8", errors="ignore")]


def buscar_biblioteca(dir_biblioteca: Path, consulta: str, max_resultados: int = 12) -> dict[str, Any]:
    terminos = _terminos(consulta)
    if not terminos:
        raise ValueError("Escribe al menos una palabra de 3 letras o más.")
    archivos = [a for a in dir_biblioteca.rglob("*") if a.suffix.lower() in EXTENSIONES]
    if not archivos:
        return {"resultados": [], "nota": f"La biblioteca está vacía. Copia tus PDF, .md o .txt en {dir_biblioteca}"}
    resultados = []
    for a in archivos:
        for n, texto in enumerate(_paginas(str(a), a.stat().st_mtime), start=1):
            norm = _normalizar(texto)
            puntos = sum(norm.count(t) for t in terminos)
            if not puntos:
                continue
            pos = min((norm.find(t) for t in terminos if t in norm), default=0)
            fragmento = " ".join(texto[max(0, pos - 250): pos + 450].split())
            resultados.append({"archivo": str(a.relative_to(dir_biblioteca)), "pagina": n if a.suffix.lower() == ".pdf" else None,
                               "puntos": puntos, "fragmento": fragmento})
    resultados.sort(key=lambda r: -r["puntos"])
    return {"archivos_revisados": len(archivos), "resultados": resultados[:max_resultados]}
