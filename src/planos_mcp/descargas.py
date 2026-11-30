"""Descarga de planos públicos (DXF, DWG, PDF o ZIP con esos archivos) a descargas/.

Los archivos de internet son de origen desconocido: cada descarga va a su propia carpeta nueva,
se verifica el tipo real por su firma (no por la extensión), hay límite de tamaño, los ZIP se
extraen solo con archivos permitidos y sin rutas peligrosas, y nunca se ejecuta nada.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import socket
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import unquote, urlparse

import httpx

MAX_BYTES = 50 * 1024 * 1024
MAX_ZIP_TOTAL = 200 * 1024 * 1024
MAX_ZIP_ARCHIVOS = 50
PERMITIDAS = {".dxf", ".dwg", ".pdf"}


def _tipo_real(cabecera: bytes) -> str | None:
    if cabecera.startswith(b"AC10"):
        return ".dwg"
    if cabecera.startswith(b"%PDF"):
        return ".pdf"
    if cabecera.startswith(b"PK\x03\x04"):
        return ".zip"
    if cabecera.startswith(b"AutoCAD Binary DXF"):
        return ".dxf"
    texto = cabecera[:200].lstrip(b"\xef\xbb\xbf").decode("latin-1", errors="ignore")
    if re.match(r"\s*(999\s*\r?\n.*\r?\n\s*)?0\s*\r?\nSECTION", texto, re.S):
        return ".dxf"
    return None


def _validar_url(url: str) -> str:
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError("Solo se aceptan URL http(s).")
    try:
        direcciones = {info[4][0] for info in socket.getaddrinfo(u.hostname, None)}
    except socket.gaierror:
        raise ValueError(f"No se pudo resolver el dominio {u.hostname}.") from None
    for d in direcciones:
        ip = ipaddress.ip_address(d.split("%")[0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise ValueError("La URL apunta a una dirección local o privada: no se descarga.")
    return u.hostname


def _nombre_seguro(nombre: str, extension: str) -> str:
    base = re.sub(r"[^\w\-. ]", "_", Path(unquote(nombre)).stem, flags=re.UNICODE).strip(" .")[:80]
    return f"{base or 'plano'}{extension}"


def _extraer_zip(zip_path: Path, destino: Path) -> tuple[list[str], list[str]]:
    extraidos, omitidos, total = [], [], 0
    with zipfile.ZipFile(zip_path) as z:
        miembros = [m for m in z.infolist() if not m.is_dir()]
        if len(miembros) > 200:
            raise ValueError("El ZIP tiene demasiados archivos.")
        for m in miembros:
            ruta = PurePosixPath(m.filename.replace("\\", "/"))
            ext = ruta.suffix.lower()
            if ext not in PERMITIDAS or ruta.is_absolute() or ".." in ruta.parts:
                omitidos.append(m.filename)
                continue
            if len(extraidos) >= MAX_ZIP_ARCHIVOS or total + m.file_size > MAX_ZIP_TOTAL:
                omitidos.append(f"{m.filename} (límite de tamaño o cantidad)")
                continue
            with z.open(m) as f:
                datos = f.read(MAX_BYTES + 1)
            if len(datos) > MAX_BYTES or _tipo_real(datos[:256]) != ext:
                omitidos.append(f"{m.filename} (contenido no coincide o es muy grande)")
                continue
            salida = destino / _nombre_seguro(ruta.name, ext)
            n = 1
            while salida.exists():
                salida = destino / _nombre_seguro(f"{ruta.stem}_{n}", ext)
                n += 1
            salida.write_bytes(datos)
            total += len(datos)
            extraidos.append(str(salida))
    return extraidos, omitidos


def descargar(url: str, dir_descargas: Path, nombre: str | None = None) -> dict[str, Any]:
    host = _validar_url(url)
    carpeta = dir_descargas / f"{datetime.now():%Y%m%d-%H%M%S}-{re.sub(r'[^a-z0-9]+', '-', host.lower())[:40]}"
    carpeta.mkdir(parents=True, exist_ok=False)
    temporal = carpeta / "descarga.part"
    sha = hashlib.sha256()
    tamano = 0
    try:
        with httpx.stream("GET", url, follow_redirects=True, timeout=60,
                          headers={"User-Agent": "planos-mcp/0.1 (estudio)"}) as r:
            r.raise_for_status()
            _validar_url(str(r.url))  # el destino final de las redirecciones también debe ser público
            declarado = int(r.headers.get("content-length") or 0)
            if declarado > MAX_BYTES:
                raise ValueError(f"El archivo pesa {declarado / 1e6:.0f} MB; el límite es {MAX_BYTES // 1_000_000} MB.")
            disp = r.headers.get("content-disposition", "")
            m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)', disp)
            nombre_origen = m.group(1) if m else PurePosixPath(urlparse(str(r.url)).path).name
            with temporal.open("wb") as f:
                for bloque in r.iter_bytes():
                    tamano += len(bloque)
                    if tamano > MAX_BYTES:
                        raise ValueError(f"El archivo supera {MAX_BYTES // 1_000_000} MB.")
                    sha.update(bloque)
                    f.write(bloque)
        with temporal.open("rb") as f:
            tipo = _tipo_real(f.read(256))
        if tipo is None:
            raise ValueError("Lo descargado no es DXF, DWG, PDF ni ZIP (¿una página web o un login?).")
        final = carpeta / _nombre_seguro(nombre or nombre_origen or "plano", tipo)
        temporal.rename(final)
    except Exception:
        for p in carpeta.iterdir():
            p.unlink()
        carpeta.rmdir()
        raise

    archivos, omitidos = [str(final)], []
    if tipo == ".zip":
        archivos, omitidos = _extraer_zip(final, carpeta)
    (carpeta / "origen.json").write_text(json.dumps({
        "url": url, "url_final": str(r.url), "fecha": datetime.now().isoformat(timespec="seconds"),
        "sha256": sha.hexdigest(), "bytes": tamano, "tipo": tipo, "archivos": archivos,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    pasos = []
    for a in archivos:
        ext = Path(a).suffix.lower()
        if ext == ".dxf":
            pasos.append(f"{Path(a).name}: listo para resumen_plano / revisar_plano.")
        elif ext == ".dwg":
            pasos.append(f"{Path(a).name}: conviértelo con exportar_dxf (origen_externo=true, prefiere ODA).")
        else:
            pasos.append(f"{Path(a).name}: PDF; las tools de planos no leen geometría de PDF. Cópialo a biblioteca/ si tiene texto útil.")
    return {"carpeta": str(carpeta), "tipo_descargado": tipo, "bytes": tamano, "sha256": sha.hexdigest(),
            "archivos": archivos, "omitidos_del_zip": omitidos, "siguientes_pasos": pasos}
