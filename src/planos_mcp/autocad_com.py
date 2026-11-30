"""Puente con AutoCAD (2027 en este equipo) por COM en Windows.

Solo lee y abre archivos: convierte DWG -> DXF trabajando sobre una COPIA del archivo,
para no tocar nunca el original ni el documento que el usuario tiene abierto.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

AC2013_DXF = 61  # AcSaveAsType.ac2013_dxf
RPC_E_CALL_REJECTED = -2147418111  # AutoCAD ocupado (un comando en curso o un diálogo abierto)


def _reintentar(fn: Callable[[], Any], intentos: int = 10, espera: float = 0.5) -> Any:
    for i in range(intentos):
        try:
            return fn()
        except Exception as e:  # pywintypes.com_error
            if getattr(e, "hresult", None) == RPC_E_CALL_REJECTED and i < intentos - 1:
                time.sleep(espera)
                continue
            raise


def _app(iniciar: bool = False):
    if sys.platform != "win32":
        raise RuntimeError("La conexión con AutoCAD solo funciona en Windows.")
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    try:
        return win32com.client.GetActiveObject("AutoCAD.Application")
    except Exception:
        if not iniciar:
            raise RuntimeError(
                "AutoCAD no está abierto. Ábrelo (o llama la tool con iniciar=true) y vuelve a intentar."
            ) from None
    app = win32com.client.Dispatch("AutoCAD.Application")  # arranca AutoCAD: puede tardar ~30 s
    app.Visible = True
    return app


def estado() -> dict[str, Any]:
    try:
        app = _app()
    except RuntimeError as e:
        return {"conectado": False, "detalle": str(e), "odafc_instalado": _odafc_instalado()}
    docs = _reintentar(lambda: app.Documents)
    abiertos = [{"nombre": d.Name, "ruta": d.FullName, "guardado": bool(d.Saved)} for d in docs]
    activo = _reintentar(lambda: app.ActiveDocument.FullName) if docs.Count else None
    return {
        "conectado": True,
        "version": _reintentar(lambda: app.Version),
        "producto": _reintentar(lambda: app.Name),
        "documentos_abiertos": abiertos,
        "documento_activo": activo,
    }


def _odafc_instalado() -> bool:
    try:
        from ezdxf.addons import odafc

        return odafc.is_installed()
    except Exception:
        return False


def _destino(origen: Path, salida: str | None) -> Path:
    if salida:
        destino = Path(salida).expanduser().resolve()
    else:
        destino = origen.with_suffix(".dxf")
        if destino.exists():
            destino = origen.with_name(f"{origen.stem}_planos-mcp.dxf")
    if destino.suffix.lower() != ".dxf":
        raise ValueError("La salida debe terminar en .dxf")
    return destino


def _con_oda(origen: Path, destino: Path) -> dict[str, Any]:
    from ezdxf.addons import odafc

    odafc.convert(str(origen), str(destino), version="R2013", replace=True)
    return {"dxf": str(destino), "metodo": "ODA File Converter"}


def exportar_dxf(ruta_dwg: str, salida: str | None = None, motor: str = "auto", origen_externo: bool = False) -> dict[str, Any]:
    """motor: 'auto' (AutoCAD si está abierto, si no ODA), 'oda' o 'autocad'.
    origen_externo: el DWG viene de internet. En 'auto' se prefiere ODA, y AutoCAD solo se usa
    si se pide explícitamente con motor='autocad' (no abrir archivos desconocidos en AutoCAD sin permiso)."""
    if motor not in ("auto", "oda", "autocad"):
        raise ValueError("motor debe ser 'auto', 'oda' o 'autocad'")
    origen = Path(ruta_dwg).expanduser().resolve()
    if not origen.exists():
        raise FileNotFoundError(f"No existe: {origen}")
    if origen.suffix.lower() == ".dxf":
        return {"dxf": str(origen), "metodo": "ya era DXF"}
    destino = _destino(origen, salida)

    if motor == "oda" or (motor == "auto" and origen_externo):
        if _odafc_instalado():
            return _con_oda(origen, destino)
        if motor == "oda":
            raise RuntimeError("El ODA File Converter no está instalado (es gratuito).")
        raise RuntimeError(
            "Este DWG viene de internet y el ODA File Converter no está instalado. Opciones: instalar ODA "
            "(recomendado), o pedir permiso al usuario y repetir con motor='autocad'."
        )

    try:
        app = _app()
    except RuntimeError as e:
        if motor == "auto" and _odafc_instalado():
            return _con_oda(origen, destino)
        raise RuntimeError(f"{e} Alternativa: instala el ODA File Converter (gratuito).") from None

    with tempfile.TemporaryDirectory() as tmp:
        copia = Path(tmp) / origen.name
        shutil.copy2(origen, copia)
        doc = _reintentar(lambda: app.Documents.Open(str(copia), True))  # solo lectura
        try:
            _reintentar(lambda: doc.SaveAs(str(destino), AC2013_DXF))
        finally:
            _reintentar(lambda: doc.Close(False))
    return {"dxf": str(destino), "metodo": f"AutoCAD {app.Version} (COM, sobre una copia)"}


def plano_activo_dxf(salida: str | None = None) -> dict[str, Any]:
    app = _app()
    if not _reintentar(lambda: app.Documents.Count):
        raise RuntimeError("AutoCAD no tiene ningún plano abierto.")
    doc = _reintentar(lambda: app.ActiveDocument)
    ruta = doc.FullName
    if not ruta:
        raise RuntimeError("El plano activo nunca se ha guardado. Guárdalo (Ctrl+S) y vuelve a intentar.")
    aviso = None if doc.Saved else "El plano tiene cambios sin guardar: se analiza la última versión guardada."
    res = exportar_dxf(ruta, salida)
    res["origen"] = ruta
    if aviso:
        res["aviso"] = aviso
    return res


def abrir_en_autocad(ruta: str, iniciar: bool = True) -> dict[str, Any]:
    p = Path(ruta).expanduser().resolve()
    if not p.exists():
        raise FileNotFoundError(f"No existe: {p}")
    app = _app(iniciar=iniciar)
    doc = _reintentar(lambda: app.Documents.Open(str(p)))
    _reintentar(lambda: app.ZoomExtents())
    return {"abierto": doc.FullName, "version_autocad": app.Version}
