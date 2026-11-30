"""Banco de preguntas (YAML) + progreso con repetición espaciada (sistema Leitner) en SQLite."""

from __future__ import annotations

import random
import sqlite3
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Iterator

import yaml

# Caja Leitner -> días hasta volver a preguntar. Fallar devuelve la pregunta a la caja 1.
INTERVALO_DIAS = {1: 0, 2: 1, 3: 3, 4: 7, 5: 16}
CAMPOS = ("id", "tema", "nivel", "pregunta", "respuesta")


class Estudio:
    def __init__(self, dir_preguntas: Path, ruta_db: Path):
        self.dir_preguntas = dir_preguntas
        self.ruta_db = ruta_db
        ruta_db.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS estado (
                    pregunta_id TEXT PRIMARY KEY, caja INTEGER NOT NULL, proxima TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS respuestas (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, pregunta_id TEXT NOT NULL,
                    resultado TEXT NOT NULL, nota TEXT, fecha TEXT NOT NULL);
                """
            )

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        con = sqlite3.connect(self.ruta_db)
        try:
            with con:  # commit o rollback
                yield con
        finally:
            con.close()

    def banco(self) -> dict[str, dict[str, Any]]:
        preguntas: dict[str, dict[str, Any]] = {}
        for archivo in sorted(self.dir_preguntas.glob("*.yaml")):
            for p in yaml.safe_load(archivo.read_text(encoding="utf-8")) or []:
                if all(k in p for k in CAMPOS):
                    preguntas[str(p["id"])] = p | {"archivo": archivo.name}
        return preguntas

    def temas(self) -> dict[str, Any]:
        conteo: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
        for p in self.banco().values():
            conteo[p["tema"]][int(p["nivel"])] += 1
        return {t: {"total": sum(n.values()), "por_nivel": dict(sorted(n.items()))} for t, n in sorted(conteo.items())}

    def siguiente(self, tema: str | None = None, nivel: int | None = None) -> dict[str, Any]:
        banco = self.banco()
        candidatas = [
            p for p in banco.values()
            if (not tema or p["tema"].lower() == tema.lower()) and (not nivel or int(p["nivel"]) == nivel)
        ]
        if not candidatas:
            return {"pregunta": None, "detalle": "No hay preguntas con ese filtro.", "temas": self.temas()}
        with self._db() as db:
            estado = {r[0]: (r[1], r[2]) for r in db.execute("SELECT pregunta_id, caja, proxima FROM estado")}
        ahora = datetime.now().isoformat()
        nuevas = [p for p in candidatas if p["id"] not in estado]
        vencidas = sorted(
            (p for p in candidatas if p["id"] in estado and estado[p["id"]][1] <= ahora),
            key=lambda p: estado[p["id"]][0],
        )
        # Primero lo que fallaste y ya toca repasar; luego preguntas nuevas, de menor a mayor nivel.
        if vencidas:
            p, motivo = vencidas[0], f"repaso (caja {estado[vencidas[0]['id']][0]})"
        elif nuevas:
            nivel_min = min(int(x["nivel"]) for x in nuevas)
            p, motivo = random.choice([x for x in nuevas if int(x["nivel"]) == nivel_min]), "nueva"
        else:
            p = min(candidatas, key=lambda x: estado[x["id"]][1])
            motivo = "adelantada: todas las de este filtro están al día"
        return {
            "motivo": motivo,
            "pendientes_repaso": len(vencidas),
            "nuevas_restantes": len(nuevas),
            "id": p["id"], "tema": p["tema"], "nivel": p["nivel"], "pregunta": p["pregunta"],
            "respuesta_modelo_NO_MOSTRAR_ANTES": p["respuesta"],
            "explicacion": p.get("explicacion"),
            "fuente": p.get("fuente"),
        }

    def registrar(self, pregunta_id: str, resultado: str, nota: str | None = None) -> dict[str, Any]:
        if resultado not in ("correcta", "parcial", "incorrecta"):
            raise ValueError("resultado debe ser: correcta, parcial o incorrecta")
        if pregunta_id not in self.banco():
            raise ValueError(f"No existe la pregunta {pregunta_id}")
        with self._db() as db:
            fila = db.execute("SELECT caja FROM estado WHERE pregunta_id = ?", (pregunta_id,)).fetchone()
            caja = fila[0] if fila else 1
            caja = {"correcta": min(caja + 1, 5), "parcial": caja, "incorrecta": 1}[resultado]
            proxima = (datetime.now() + timedelta(days=INTERVALO_DIAS[caja])).isoformat()
            db.execute(
                "INSERT INTO estado VALUES (?, ?, ?) ON CONFLICT(pregunta_id) DO UPDATE SET caja = excluded.caja, proxima = excluded.proxima",
                (pregunta_id, caja, proxima),
            )
            db.execute(
                "INSERT INTO respuestas (pregunta_id, resultado, nota, fecha) VALUES (?, ?, ?, ?)",
                (pregunta_id, resultado, nota, datetime.now().isoformat()),
            )
        return {"pregunta_id": pregunta_id, "caja": caja, "proximo_repaso": proxima[:16]}

    def progreso(self) -> dict[str, Any]:
        banco = self.banco()
        with self._db() as db:
            filas = db.execute("SELECT pregunta_id, resultado FROM respuestas").fetchall()
            cajas = dict(db.execute("SELECT pregunta_id, caja FROM estado").fetchall())
        por_tema: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for pid, res in filas:
            if pid in banco:
                por_tema[banco[pid]["tema"]][res] += 1
        resumen = {}
        for tema, info in self.temas().items():
            r = por_tema.get(tema, {})
            total = sum(r.values())
            puntaje = (r.get("correcta", 0) + 0.5 * r.get("parcial", 0)) / total if total else None
            vistas = sum(1 for pid, p in banco.items() if p["tema"] == tema and pid in cajas)
            dominadas = sum(1 for pid, p in banco.items() if p["tema"] == tema and cajas.get(pid, 0) >= 4)
            resumen[tema] = {
                "preguntas": info["total"], "vistas": vistas, "dominadas": dominadas,
                "respuestas": total, "acierto_pct": round(100 * puntaje) if puntaje is not None else None,
            }
        debiles = sorted(
            (t for t, v in resumen.items() if v["acierto_pct"] is not None and v["acierto_pct"] < 70),
            key=lambda t: resumen[t]["acierto_pct"],
        )
        sin_empezar = [t for t, v in resumen.items() if v["vistas"] == 0]
        return {"por_tema": resumen, "temas_debiles": debiles, "temas_sin_empezar": sin_empezar, "total_respuestas": len(filas)}

    def agregar(self, tema: str, nivel: int, pregunta: str, respuesta: str, explicacion: str = "", fuente: str = "") -> dict[str, Any]:
        archivo = self.dir_preguntas / "generadas.yaml"
        existentes = yaml.safe_load(archivo.read_text(encoding="utf-8")) if archivo.exists() else []
        existentes = existentes or []
        nuevo_id = f"G{len(existentes) + 1:03d}"
        existentes.append({
            "id": nuevo_id, "tema": tema, "nivel": int(nivel), "pregunta": pregunta,
            "respuesta": respuesta, "explicacion": explicacion, "fuente": fuente,
        })
        archivo.write_text(yaml.safe_dump(existentes, allow_unicode=True, sort_keys=False), encoding="utf-8")
        return {"id": nuevo_id, "archivo": str(archivo)}
