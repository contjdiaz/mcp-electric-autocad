# ofertas-electricista

Cada lunes a las 6:00 (Bogotá) busca ofertas nuevas de ingeniero electricista junior en diseño,
en Bogotá o remotas, las puntúa contra tu perfil y escribe una carta por cada oferta con 60 puntos
o más. **No postula**: tú lees `informe.md`, completas `[TU NOMBRE]`, `[TU TELÉFONO]`, `[TU CORREO]`
y los `[pendiente: ...]`, y postulas.

- **Costo medido por ejecución:** USD 0,41 (2 pruebas en seco, 30 nov 2026; ~3 min trabajando).
- **Estado:** activo. Primera ejecución real: lunes 7 dic 2026, 6:00 a. m. Bogotá.

## Cada lunes

```sh
uv run --script scripts/descargar_informe.py     # baja informe.md y cartas/ a informes/<fecha>/
```

Computrabajo bloquea el lector de Anthropic: el informe lista los avisos de Computrabajo que
vio en la búsqueda para que los revises a mano.

## Ficha

| Capa | Valor | Por qué |
|---|---|---|
| Modelo | `claude-sonnet-5-5` · effort `medium` | Comparar ofertas y redactar cartas es trabajo intermedio; un error cuesta poco porque tú revisas. |
| Disparador | `0 6 * * 1` `America/Bogota` (lunes 6:00 a. m.) | El informe está listo al empezar la semana. |
| Entrega | `user.message`, sin rúbrica | La verificación está en la sección Goal del prompt; la rúbrica se escribe después de ver resultados reales. |
| Tope | USD 5 por ejecución (`amount: "500"`) | Estimado USD 0,50-2; se ajusta con el costo medido. |
| Tools | read, write, edit, glob, grep (`auto`); bash (`auto`, solo `date`); web_search y web_fetch | Las ofertas están en la web; el servidor niega comandos riesgosos, como enviar un formulario. |
| MCP | no usa | Ningún sistema tuyo necesita conexión. |
| Skills | `ofertas-junior-electrico` (propia, `skills/`) | Filtros, puntaje en 5 partes, formato del informe y de la carta. |
| Subagentes | ninguno | Unos 11 sitios caben en el contexto de un solo agente. |
| Environment | `cloud`, red `limited`, sin MCP ni gestores de paquetes | Solo llega a los sitios de empleo de `criterios.md` (`environment.yaml`). |
| Memoria | `perfil-electricista` (`read_only`): perfil.md, criterios.md · `ofertas-vistas` (`read_write`): vistas.md | Una página maliciosa no puede cambiar tu perfil; el agente sí anota lo que ya reportó. |
| Credenciales | no usa | No inicia sesión en ningún portal. |
| Compuerta | El agente escribe solo en `outputs/` y en `vistas.md`; tú postulas. | Una postulación es irreversible y habla por ti. |
| Fuera | LinkedIn (exige sesión), postular, Gmail | Gmail se puede agregar después para recibir el informe como borrador. |

## Archivos

| Archivo | Qué es |
|---|---|
| `model.yaml` | Nombre, descripción, modelo y effort |
| `system_prompt.md` | El system prompt, en inglés técnico simplificado |
| `tools.yaml` | Tools del contenedor y sus permisos |
| `skills.yaml` | Skill propia (`../../skills/ofertas-junior-electrico`) |
| `environment.yaml` | El contenedor: red limitada a los sitios de empleo |
| `memory_store-perfil.yaml` + `memory/perfil/` | Tu perfil y criterios (solo lectura para el agente) |
| `memory_store-ofertas.yaml` + `memory/ofertas/` | Ofertas ya reportadas (el agente escribe) |
| `schedule.yaml` + `kickoff.md` | El Deployment: cuándo y con qué mensaje |
| `tests/basico.json` | Prueba en seco para `scripts/probar.py` |
| `agent.md`, `deployment-lunes.yaml` | Generados por `scripts/ensamblar.py`. No los edites a mano |

## Cambiar tu perfil o tus criterios

`perfil.md` y `criterios.md` no están en el repositorio (tienen datos personales; ver `.gitignore`).
Si clonas el proyecto, copia `perfil.ejemplo.md` → `perfil.md` y `criterios.ejemplo.md` → `criterios.md`,
llénalos y cárgalos en la memoria con `ant beta:memory-stores:memories create` (la primera vez) o `update`.

Edita `memory/perfil/perfil.md` o `criterios.md` y súbelo a la memoria (el ID está en la tabla de IDs):

```sh
ant beta:memory-stores:memories list --memory-store-id memstore_01LfyvhffZnD9LPnsmo74GGb      # ver el memory_id de cada archivo
ant beta:memory-stores:memories update --memory-store-id memstore_01LfyvhffZnD9LPnsmo74GGb --memory-id <mem_...> \
  --content "$(cat agents/ofertas-electricista/memory/perfil/perfil.md)"
```

Si agregas un sitio a `criterios.md`, agrega también su dominio a `environment.yaml` y aplica.

## Cambiar algo del agente

```sh
uv run --script scripts/ensamblar.py agents/ofertas-electricista
F=(agents/ofertas-electricista/agent.md agents/ofertas-electricista/environment.yaml \
   agents/ofertas-electricista/memory_store-perfil.yaml agents/ofertas-electricista/memory_store-ofertas.yaml \
   agents/ofertas-electricista/deployment-lunes.yaml skills/ofertas-junior-electrico)
ant apply --dry-run -v "${F[@]}"
ant apply --yes "${F[@]}"     # solo después de leer el plan
```

## Probar, revisar y depurar

```sh
uv run --script scripts/probar.py agents/ofertas-electricista/tests/basico.json   # prueba en seco, tope USD 5
uv run --script scripts/trazas.py <session_id>        # qué hizo, evento por evento
uv run --script scripts/inspeccionar.py <session_id>  # por qué falló
ant beta:deployment-runs list --deployment-id <depl_...> --format json   # ejecuciones de cada lunes
```

## IDs

| Recurso | ID |
|---|---|
| Agent | `agent_01HXeiWDxsD7dAjGmNT4JLnF` (v1) |
| Environment | `env_0171RmDoPSeTXMQK8hfvJA69` |
| Skill `ofertas-junior-electrico` | `skill_01PbW5MBuDKFVMXEL1nmXiRC` |
| Memory store `perfil-electricista` | `memstore_01LfyvhffZnD9LPnsmo74GGb` (perfil.md = `mem_016Avehnv3r4G1buJWyai976`) |
| Memory store `ofertas-vistas` | `memstore_01NHt4Y94YBmgQwRioEuzPFR` |
| Deployment `ofertas-electricista lunes` | `depl_01Vgb7YwaWSLnUyGuFJFy4dc` (activo) |

En Git Bash (Windows), antepone `MSYS_NO_PATHCONV=1` a los comandos de memoria: si no, Git Bash
convierte `/perfil.md` en una ruta de Windows y la API responde 400.

Pausar: `ant beta:deployments pause --deployment-id depl_01Vgb7YwaWSLnUyGuFJFy4dc`
