#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10"
# dependencies = ["anthropic>=0.80"]
# ///
"""Descarga el informe y las cartas de la última ejecución del agente ofertas-electricista.

Uso (desde la raíz del proyecto, con la sesión de `ant` iniciada):
  uv run --script scripts/descargar_informe.py            # la última ejecución
  uv run --script scripts/descargar_informe.py --todas    # todas las que no hayas descargado

Guarda los archivos en informes/<fecha>/ y no vuelve a bajar una ejecución que ya está ahí.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import anthropic

BETA = "managed-agents-2026-04-01"
DEPLOYMENT = "./agents/ofertas-electricista/deployment-lunes.yaml"


def main() -> int:
    lock = json.loads(Path("claude-lock.json").read_text(encoding="utf-8"))["resources"]
    deployment_id = lock[DEPLOYMENT]["id"]
    client = anthropic.Anthropic()
    runs = list(client.beta.deployment_runs.list(deployment_id=deployment_id, limit=20))
    runs.sort(key=lambda r: r.created_at, reverse=True)
    if not runs:
        print("El agente todavía no ha corrido. Primera ejecución: lunes 6:00 a. m. (Bogotá).")
        return 0
    if "--todas" not in sys.argv:
        runs = runs[:1]

    for run in runs:
        fecha = run.created_at.astimezone().strftime("%Y-%m-%d")
        if run.error or not run.session_id:
            print(f"{fecha}: la ejecución falló ({run.error}). Revisa con scripts/inspeccionar.py")
            continue
        destino = Path("informes") / f"{fecha}_{run.session_id[-6:]}"
        if destino.exists():
            print(f"{fecha}: ya descargado en {destino}")
            continue
        sesion = client.beta.sessions.retrieve(run.session_id)
        if sesion.status == "running":
            print(f"{fecha}: la ejecución sigue corriendo; intenta en unos minutos.")
            continue
        archivos = client.beta.files.list(scope_id=run.session_id, betas=[BETA]).data
        # files.list también devuelve copias de lo montado; nos quedamos con lo que escribió el agente
        archivos = [f for f in archivos if f.filename.endswith(".md")]
        if not archivos:
            print(f"{fecha}: la ejecución no dejó archivos. Revisa con scripts/inspeccionar.py {run.session_id}")
            continue
        destino.mkdir(parents=True)
        for f in archivos:
            sub = destino if f.filename == "informe.md" else destino / "cartas"
            sub.mkdir(exist_ok=True)
            client.beta.files.download(f.id).write_to_file(sub / f.filename)
        primera = (destino / "informe.md").read_text(encoding="utf-8").splitlines()[0] if (destino / "informe.md").exists() else ""
        print(f"{fecha}: {len(archivos)} archivos en {destino}\n  {primera}")
        print(f"  traza: https://platform.claude.com/workspaces/default/sessions/{run.session_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
