import functools
import http.server
import threading
import zipfile
from pathlib import Path

import pytest

from planos_mcp import descargas

RAIZ = Path(__file__).resolve().parents[1]


@pytest.fixture
def servidor(tmp_path, monkeypatch):
    web = tmp_path / "web"
    web.mkdir()
    (web / "plano.dxf").write_bytes((RAIZ / "ejemplos" / "apartamento.dxf").read_bytes())
    (web / "falso.dwg").write_text("<html>inicia sesión</html>")
    with zipfile.ZipFile(web / "paquete.zip", "w") as z:
        z.write(web / "plano.dxf", "planos/plano.dxf")
        z.writestr("../../escape.dxf", (web / "plano.dxf").read_bytes())
        z.writestr("virus.exe", b"MZ")
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(web))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    # El servidor de prueba es local; en uso real las direcciones locales se rechazan.
    monkeypatch.setattr(descargas, "_validar_url", lambda url: "prueba")
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def test_descarga_dxf(servidor, tmp_path):
    r = descargas.descargar(f"{servidor}/plano.dxf", tmp_path / "descargas")
    assert r["tipo_descargado"] == ".dxf"
    assert Path(r["archivos"][0]).exists()
    assert (Path(r["carpeta"]) / "origen.json").exists()


def test_rechaza_html_disfrazado(servidor, tmp_path):
    with pytest.raises(ValueError, match="no es DXF"):
        descargas.descargar(f"{servidor}/falso.dwg", tmp_path / "descargas")
    assert not any((tmp_path / "descargas").iterdir())  # no deja basura


def test_zip_seguro(servidor, tmp_path):
    r = descargas.descargar(f"{servidor}/paquete.zip", tmp_path / "descargas")
    assert [Path(a).name for a in r["archivos"]] == ["plano.dxf"]
    assert any("escape" in o for o in r["omitidos_del_zip"])
    assert any("virus.exe" in o for o in r["omitidos_del_zip"])
    assert not (tmp_path / "escape.dxf").exists()


def test_bloquea_red_local():
    with pytest.raises(ValueError, match="local o privada"):
        descargas._validar_url("http://127.0.0.1:8000/x.dxf")
    with pytest.raises(ValueError, match="http"):
        descargas._validar_url("file:///C:/Windows/win.ini")
