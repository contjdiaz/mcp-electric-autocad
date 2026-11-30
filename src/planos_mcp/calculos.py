"""Cálculos didácticos de circuitos ramales: corriente, protección, calibre y caída de tensión.

Base: NTC 2050 (que sigue al NEC). Valores para conductor de cobre, máx. 3 conductores
portadores de corriente en tubería, temperatura ambiente 30 °C. Es una herramienta de
estudio: el diseño real se verifica contra la norma vigente y lo firma un profesional matriculado.
"""

from __future__ import annotations

import math
from typing import Any

# Calibre -> (ampacidad 60 °C, ampacidad 75 °C) cobre. NTC 2050 Tabla 310-16 / NEC 310.16.
AMPACIDAD_CU = {
    "14": (15, 20), "12": (20, 25), "10": (30, 35), "8": (40, 50), "6": (55, 65),
    "4": (70, 85), "3": (85, 100), "2": (95, 115), "1": (110, 130),
    "1/0": (125, 150), "2/0": (145, 175), "3/0": (165, 200), "4/0": (195, 230),
}
# Protección máxima para conductores pequeños (NTC 2050 240-3 / NEC 240.4(D)).
LIMITE_CONDUCTOR_PEQUENO = {"14": 15, "12": 20, "10": 30}
# Resistencia DC a 75 °C, cobre trenzado sin recubrir, Ω/km (NEC Cap. 9 Tabla 8, Ω/kft × 3.281).
# Ignora la reactancia: suficiente para circuitos ramales de baja tensión.
RESISTENCIA_OHM_KM = {
    "14": 10.3, "12": 6.50, "10": 4.07, "8": 2.55, "6": 1.61, "4": 1.01, "3": 0.804,
    "2": 0.636, "1": 0.505, "1/0": 0.400, "2/0": 0.317, "3/0": 0.251, "4/0": 0.199,
}
CALIBRES = list(AMPACIDAD_CU)
# Capacidades nominales normalizadas de interruptores (NTC 2050 240-6 / NEC 240.6).
INTERRUPTORES = [15, 20, 25, 30, 35, 40, 45, 50, 60, 70, 80, 90, 100, 110, 125, 150, 175, 200, 225, 250]
CAIDA_MAX_RAMAL = 3.0  # % recomendado para circuitos ramales (nota de NTC 2050 210-19)


def _ampacidad(calibre: str, corriente_protecion: float) -> int:
    # 110-14(c): terminales de equipos ≤ 100 A se evalúan con la columna de 60 °C.
    a60, a75 = AMPACIDAD_CU[calibre]
    return a60 if corriente_protecion <= 100 else a75


def calcular_circuito(
    carga_w: float,
    tension_v: float = 120,
    fases: int = 1,
    fp: float = 1.0,
    longitud_m: float = 0,
    continua: bool = False,
    caida_max_pct: float = CAIDA_MAX_RAMAL,
) -> dict[str, Any]:
    if carga_w <= 0 or tension_v <= 0 or not 0 < fp <= 1 or fases not in (1, 3):
        raise ValueError("carga_w y tension_v > 0, 0 < fp ≤ 1, fases 1 o 3.")
    pasos = []
    if fases == 1:
        corriente = carga_w / (tension_v * fp)
        pasos.append(f"I = P / (V·fp) = {carga_w} / ({tension_v}·{fp}) = {corriente:.2f} A")
    else:
        corriente = carga_w / (math.sqrt(3) * tension_v * fp)
        pasos.append(f"I = P / (√3·V·fp) = {carga_w} / (1.732·{tension_v}·{fp}) = {corriente:.2f} A")
    i_diseno = corriente * (1.25 if continua else 1.0)
    if continua:
        pasos.append(f"Carga continua (≥ 3 h): I_diseño = 1.25·I = {i_diseno:.2f} A (210-19/210-20)")

    proteccion = next((p for p in INTERRUPTORES if p >= i_diseno), None)
    if proteccion is None:
        raise ValueError(f"I_diseño {i_diseno:.1f} A supera la tabla de este cálculo didáctico (250 A).")
    pasos.append(f"Interruptor: menor capacidad normalizada ≥ {i_diseno:.2f} A → {proteccion} A (240-6)")

    calibre = None
    for c in CALIBRES:
        amp = _ampacidad(c, proteccion)
        limite = LIMITE_CONDUCTOR_PEQUENO.get(c, amp)
        if min(amp, limite) >= proteccion:
            calibre = c
            break
    if calibre is None:
        raise ValueError("No hay calibre en la tabla para esa protección.")
    pasos.append(
        f"Conductor: {calibre} AWG Cu, ampacidad {_ampacidad(calibre, proteccion)} A "
        f"(columna {'60' if proteccion <= 100 else '75'} °C) ≥ {proteccion} A"
    )

    caida_pct = None
    calibre_por_caida = None
    if longitud_m > 0:
        factor = 2 if fases == 1 else math.sqrt(3)

        def caida(cal: str) -> float:
            dv = factor * corriente * RESISTENCIA_OHM_KM[cal] * longitud_m / 1000
            return 100 * dv / tension_v

        caida_pct = caida(calibre)
        pasos.append(
            f"Caída: ΔV% = {'2' if fases == 1 else '√3'}·I·R·L / V = "
            f"{'2' if fases == 1 else '1.732'}·{corriente:.2f}·{RESISTENCIA_OHM_KM[calibre]}Ω/km·{longitud_m / 1000:.3f}km / {tension_v} = {caida_pct:.2f} %"
        )
        if caida_pct > caida_max_pct:
            for c in CALIBRES[CALIBRES.index(calibre) + 1:]:
                if caida(c) <= caida_max_pct:
                    calibre_por_caida = c
                    break
            pasos.append(
                f"Supera {caida_max_pct} % → subir a {calibre_por_caida} AWG "
                f"({caida(calibre_por_caida):.2f} %)" if calibre_por_caida else
                f"Supera {caida_max_pct} % incluso con 4/0: revisa la longitud o la tensión."
            )
    calibre_final = calibre_por_caida or calibre
    if calibre_por_caida:
        caida_pct = caida(calibre_por_caida)
    return {
        "corriente_a": round(corriente, 2),
        "corriente_diseno_a": round(i_diseno, 2),
        "interruptor_a": proteccion,
        "calibre_awg": calibre_final,
        "calibre_por_ampacidad": calibre,
        "caida_tension_pct": round(caida_pct, 2) if caida_pct is not None else None,
        "cumple_caida": None if caida_pct is None else caida_pct <= caida_max_pct,
        "procedimiento": pasos,
        "advertencia": "Cálculo didáctico: Cu, ≤ 3 conductores en tubo, 30 °C, sin reactancia. Verifica factores de corrección, calibre mínimo exigido por RETIE para el uso, y la norma vigente.",
    }


def demanda_vivienda(carga_va: float) -> dict[str, Any]:
    """Factores de demanda de alumbrado general en vivienda (NTC 2050 220-11 / NEC 220.42)."""
    tramos = [(3000, 1.0), (117000, 0.35), (math.inf, 0.25)]
    restante, demanda, detalle = carga_va, 0.0, []
    for tam, f in tramos:
        parte = min(restante, tam)
        if parte <= 0:
            break
        demanda += parte * f
        detalle.append(f"{parte:.0f} VA × {int(f * 100)} %")
        restante -= parte
    return {"carga_va": carga_va, "demanda_va": round(demanda, 1), "detalle": detalle}


def cuadro_cargas(circuitos: list[dict[str, Any]], sistema: str = "120/240 1F") -> dict[str, Any]:
    """Cuadro de cargas con balance de fases.

    Cada circuito: id, descripcion, carga_w, tension_v (120 o 240), fp, longitud_m, continua, fase (opcional: A, B, C, AB...).
    sistema: "120/240 1F" (fases A, B) o "208/120 3F" (fases A, B, C).
    """
    fases_sistema = ["A", "B"] if sistema.startswith("120/240") else ["A", "B", "C"]
    carga_fase = {f: 0.0 for f in fases_sistema}
    filas = []
    for c in circuitos:
        tension = c.get("tension_v", 120)
        trifasico = c.get("fases", 1) == 3
        res = calcular_circuito(
            carga_w=c["carga_w"], tension_v=tension, fases=3 if trifasico else 1,
            fp=c.get("fp", 1.0), longitud_m=c.get("longitud_m", 0), continua=c.get("continua", False),
        )
        fase = c.get("fase")
        if not fase:
            if trifasico:
                fase = "".join(fases_sistema)
            elif tension > 130:  # carga bifásica (240 V o 208 V)
                fase = "".join(sorted(sorted(fases_sistema, key=lambda f: carga_fase[f])[:2]))
            else:
                fase = min(fases_sistema, key=lambda f: carga_fase[f])
        for f in fase:
            if f in carga_fase:
                carga_fase[f] += c["carga_w"] / len(fase)
        filas.append({
            "circuito": c["id"], "descripcion": c.get("descripcion", ""), "salidas": c.get("salidas"),
            "carga_w": c["carga_w"], "tension_v": tension, "fase": fase,
            "corriente_a": res["corriente_a"], "interruptor": f"{len(fase)}x{res['interruptor_a']} A",
            "calibre_awg": res["calibre_awg"], "caida_pct": res["caida_tension_pct"],
        })
    total = sum(c["carga_w"] for c in circuitos)
    maxf, minf = max(carga_fase.values()), min(carga_fase.values())
    desbalance = 100 * (maxf - minf) / maxf if maxf else 0
    return {
        "sistema": sistema,
        "circuitos": filas,
        "carga_instalada_w": round(total, 1),
        "carga_por_fase_w": {k: round(v, 1) for k, v in carga_fase.items()},
        "desbalance_pct": round(desbalance, 1),
        "demanda_vivienda_estimada": demanda_vivienda(total),
        "notas": [
            "Desbalance = (fase mayor − fase menor) / fase mayor. Muchos diseñadores buscan ≤ 10 %; usa el criterio del proyecto.",
            "La demanda aplica los factores de alumbrado general de vivienda a toda la carga: es una simplificación didáctica.",
        ],
    }
