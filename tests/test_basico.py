import json
from pathlib import Path

import pytest

from planos_mcp import calculos, diseno, dxf_reader
from planos_mcp.estudio import Estudio

RAIZ = Path(__file__).resolve().parents[1]


def test_calculo_15a_30m_sube_a_8awg():
    r = calculos.calcular_circuito(carga_w=1800, tension_v=120, longitud_m=30)
    assert r["corriente_a"] == 15.0
    assert r["interruptor_a"] == 15
    assert r["calibre_por_ampacidad"] == "14"
    assert any("7.72 %" in paso for paso in r["procedimiento"])  # 14 AWG: 2·15·10.3·0.03/120
    assert r["calibre_awg"] == "8"  # 12 AWG 4.9 %, 10 AWG 3.05 %, 8 AWG 1.9 %
    assert r["caida_tension_pct"] < 3 and r["cumple_caida"]


def test_pregunta_c01_12awg_15m():
    r = calculos.calcular_circuito(carga_w=1800, tension_v=120, longitud_m=15)
    dv12 = 2 * 15 * calculos.RESISTENCIA_OHM_KM["12"] * 0.015
    assert 100 * dv12 / 120 == pytest.approx(2.4, abs=0.1)


def test_carga_continua_y_conductor_pequeno():
    r = calculos.calcular_circuito(carga_w=2000, tension_v=120, continua=True)
    # 16.67 A × 1.25 = 20.8 A -> 25 A -> 10 AWG (12 AWG limitado a 20 A)
    assert r["interruptor_a"] == 25
    assert r["calibre_awg"] == "10"




def test_trifasico_pregunta_f03():
    r = calculos.calcular_circuito(carga_w=10000, tension_v=208, fases=3, fp=0.8)
    assert r["corriente_a"] == pytest.approx(34.7, abs=0.05)


def test_generar_y_leer_plano(tmp_path):
    espec = json.loads((RAIZ / "ejemplos" / "apartamento.json").read_text(encoding="utf-8"))
    salida = tmp_path / "apto.dxf"
    res = diseno.generar_plano(espec, str(salida))
    assert salida.exists()
    assert res["tipos_desconocidos_omitidos"] == []

    resumen = dxf_reader.resumen(str(salida))
    assert resumen["unidades"] == "m"

    bloques = {b["bloque"]: b for b in dxf_reader.contar_bloques(str(salida), capa="E-TOMAS")}
    assert bloques["E_TOMA"]["cantidad"] == 5
    assert bloques["E_TOMA"]["atributos"]["CIRCUITO"] == {"C2": 5}
    assert bloques["E_TOMA_GFCI"]["cantidad"] == 3

    tabla = dxf_reader.extraer_tablas(str(salida), capa="E-CUADRO-CARGAS")
    assert any("C4" in fila for fila in tabla["filas"])

    revision = dxf_reader.revisar_plano(str(salida))
    assert revision["elementos_detectados"]["cuadro_de_cargas"]["aparece"]
    assert revision["elementos_detectados"]["convenciones"]["aparece"]

    longitudes = dxf_reader.longitudes_por_capa(str(salida))
    assert longitudes["longitud_por_capa"]["E-CIRCUITOS"] > 0


def test_dwg_pide_conversion(tmp_path):
    f = tmp_path / "x.dwg"
    f.write_bytes(b"AC1032")
    with pytest.raises(ValueError, match="exportar_dxf"):
        dxf_reader.resumen(str(f))


def test_estudio_ciclo(tmp_path):
    e = Estudio(RAIZ / "data" / "preguntas", tmp_path / "p.db")
    temas = e.temas()
    assert "normativa" in temas
    p = e.siguiente(tema="normativa")
    assert p["motivo"] == "nueva"
    r = e.registrar(p["id"], "incorrecta")
    assert r["caja"] == 1
    p2 = e.siguiente(tema="normativa")
    assert p2["id"] == p["id"] and p2["motivo"].startswith("repaso")
    e.registrar(p["id"], "correcta")
    prog = e.progreso()
    assert prog["por_tema"]["normativa"]["respuestas"] == 2
    assert prog["por_tema"]["normativa"]["acierto_pct"] == 50
