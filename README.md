# planos-mcp

MCP + skills de Claude Code para que un **ingeniero electricista recién graduado** se prepare para
entrevistas de trabajo en Colombia: estudia con un banco de preguntas que recuerda lo que fallaste,
aprende a **interpretar** planos eléctricos de AutoCAD y **diseña** planos con cuadro de cargas según
RETIE / NTC 2050.

Inspirado en la estructura de [spinecord](https://github.com/JairoTorregrosa/spinecord): un servidor
MCP con las capacidades y skills en `.claude/skills/` que guían el uso.

## Qué puedes hacer

| Comando en Claude Code | Qué hace |
|---|---|
| `/preguntas-estudio` | Sesión de preguntas una por una, con corrección y explicación. `simulacro` = entrevista de 10 preguntas con puntaje. `progreso` = tus temas débiles. |
| `/interpretacion-planos <ruta o URL>` | Lee un DWG/DXF, lo descarga si le das una URL (o `activo`: el plano abierto en AutoCAD 2027), cuenta salidas por circuito, reconstruye el cuadro de cargas, lo revisa contra RETIE / NTC 2050 y te hace preguntas sobre él. |
| `/investigar <duda>` | Cuando no entiendes algo: busca en tus PDF y en fuentes oficiales, explica por capas (intuición, técnica, norma, plano, entrevista) con fuentes, comprueba que entendiste y te ofrece guardarlo como pregunta o nota. |
| `/diseno-planos` | Diseñas paso a paso una vivienda: tú propones salidas y circuitos, el MCP calcula y corrige, y genera el plano DXF para abrir en AutoCAD. `ejemplo` = un apartamento resuelto. |

> El skill se llama `diseno-planos` (sin ñ) porque los nombres de skill solo admiten letras ASCII.

## Instalación (Windows)

Requisitos: [uv](https://docs.astral.sh/uv/) y Claude Code. AutoCAD 2027 es opcional: sin él se
analizan archivos DXF; con él también se leen DWG y el plano abierto.

```powershell
cd C:\Proyectos_Prueba\richard
uv sync
uv run --group dev pytest -q      # 11 pruebas
claude                             # acepta el servidor MCP "planos" cuando lo pregunte
```

`.mcp.json` registra el servidor con la ruta absoluta de esta carpeta. Si mueves el proyecto,
actualiza `--directory` en ese archivo.

## Cómo está hecho

```
src/planos_mcp/
  server.py        22 tools MCP (SDK mcp 2.x, MCPServer)
  dxf_reader.py    lee DXF con ezdxf: capas, bloques, atributos, textos, tablas, longitudes, revisión
  autocad_com.py   AutoCAD 2027 por COM (pywin32): estado, DWG→DXF sobre una copia, abrir planos
  calculos.py      corriente, protección, calibre, caída de tensión, cuadro de cargas y balance
  diseno.py        genera planos DXF: capas E-*, símbolos IEC con atributo CIRCUITO, cuadro, convenciones, rótulo
  estudio.py       banco YAML + repetición espaciada (Leitner) en SQLite
  recursos.py      catálogo curado + búsqueda dentro de tus PDF
  descargas.py     descarga planos públicos (DXF/DWG/PDF/ZIP) a descargas/ con verificaciones
data/
  preguntas/*.yaml 43 preguntas: fundamentos, normativa, planos, protecciones, puesta a tierra, cálculos, AutoCAD, entrevista
  recursos.yaml    normas y entidades (RETIE, NTC 2050, CONTE, ONAC, CREG...)
  progreso.db      tu progreso (se crea solo; no se sube al repositorio)
biblioteca/        pon aquí tus PDF (normas, apuntes, catálogos) para buscarlos con el MCP
ejemplos/          apartamento.json (especificación) y apartamento.dxf (plano generado)
salidas/           planos que generas con /diseno-planos
.claude/skills/    preguntas-estudio, interpretacion-planos, diseno-planos, investigar
```

### Lectura de DWG

ezdxf lee DXF, no DWG. Para un DWG el MCP:
1. Usa AutoCAD 2027 si está abierto: copia el DWG a una carpeta temporal, lo abre en solo lectura
   y lo guarda como DXF. **Nunca toca el original.**
2. Si AutoCAD está cerrado, usa el [ODA File Converter](https://www.opendesign.com/guestfiles/oda_file_converter) si está instalado.
3. Si no hay ninguno, guarda el plano como DXF desde AutoCAD (`GUARDARCOMO` → DXF).

### Planos descargados de internet

`descargar_plano` guarda cada descarga en su propia carpeta `descargas/<fecha>-<sitio>/` con un
`origen.json` (URL, fecha, SHA-256). Verifica el tipo real del archivo por su firma (una página de
login disfrazada de `.dwg` se rechaza), limita el tamaño a 50 MB, extrae de los ZIP solo DXF/DWG/PDF
sin rutas peligrosas, rechaza direcciones locales y nunca ejecuta nada. Los DWG descargados se
convierten con el ODA File Converter; AutoCAD solo se usa con ellos si lo autorizas.

## Agente de ofertas de empleo (Managed Agents)

`agents/ofertas-electricista/` es un agente alojado en Claude Managed Agents que **cada lunes a las
6:00 (Bogotá)** busca ofertas de ingeniero electricista junior en diseño, en Bogotá o remotas, las
puntúa contra tu perfil y escribe una carta por oferta. **No postula**: tú revisas y postulas.
Descarga el informe con `uv run --script scripts/descargar_informe.py`. Detalles, ficha y comandos
en [agents/ofertas-electricista/README.md](agents/ofertas-electricista/README.md).

## Agregar preguntas

Edita o crea un `.yaml` en `data/preguntas/`:

```yaml
- id: N09            # único en todo el banco
  tema: normativa
  nivel: 2           # 1 básico, 2 intermedio, 3 entrevista técnica
  pregunta: ...
  respuesta: ...
  explicacion: ...   # opcional
  fuente: NTC 2050 sección ...
```

Desde `/preguntas-estudio` también puedes pedir preguntas nuevas: Claude las redacta con fuente y
las guarda en `data/preguntas/generadas.yaml` solo si aceptas.

## Límites (léelos)

- Los cálculos son **didácticos**: cobre, ≤ 3 conductores en tubería, 30 °C, sin reactancia. No
  reemplazan el diseño firmado por un profesional con matrícula del CONTE según la norma vigente.
- Las preguntas de normativa citan el RETIE (Res. 40117 de 2024) y la NTC 2050; donde un valor
  depende de la edición, la pregunta lo dice. Verifica siempre contra la versión vigente.
- La revisión automática de planos busca palabras clave y geometría: lo que "no aparece" puede
  estar en otro plano, en un XREF o en el espacio papel.
