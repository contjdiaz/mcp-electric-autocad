---
name: ofertas-junior-electrico
description: Score and filter job offers for a junior electrical design engineer in Colombia, and write the cover letter and the report entry for each offer. Use it for every offer you find, before you write the report.
---

# Score, filter and write: junior electrical design offers

## 1. Hard filters

Drop the offer, and do not report it, when one of these is true:

- The location is not Bogota or the metropolitan area, and the offer is not remote for Colombia.
- The offer asks for more than 4 years of experience, or for a senior, lead, manager or director role.
- The offer is not about electrical engineering. Examples to drop: electronics only, sales on commission only, technician or electrician (non-engineer) roles.
- The closing date is in the past, or the page says the offer is closed.
- The offer is already in `vistas.md` (same URL, or same company and same role).
- The offer matches an exclusion in `criterios.md`.

## 2. Score (0-100)

| Part | Points | How to give them |
|---|---|---|
| Design work | 30 | 30: electrical design is the main task (installations, MV/LV networks, lighting, lightning protection, substations, RETIE design). 15: design is one task among others (works supervision, inspection, maintenance). 0: no design. |
| Experience asked | 20 | 20: 0 to 2 years. 10: 3 to 4 years. |
| Requirements met | 20 | Count the requirements in the offer that `perfil.md` shows (professional license, AutoCAD, RETIE, NTC 2050, years). 20 × met / total. Count a requirement as met only when the profile states it. |
| Salary | 15 | 15: published and at or above the minimum in `criterios.md`. 8: not published. 0: published and below the minimum. |
| Location | 15 | 15: remote or Bogota. 10: hybrid in Bogota. |

Write the score as a number and one line for each part, so that the engineer can see why.

## 3. Report entry

For each offer that passes the filters, in this order:

```
### <NN>. <Company> — <Role>  (<score>)
- Link: <URL that you opened>
- Location: <city / remote / hybrid> · Salary: <amount or "no publicado"> · Closes: <date or "sin fecha">
- Published: <date or "sin fecha">
- Score: design <x>/30 · experience <x>/20 · requirements <x>/20 · salary <x>/15 · location <x>/15
- Requirements the profile does not show: <list, or "ninguno">
- Letter: cartas/<file>.md   (or "sin carta: puntaje < 60")
```

## 4. Cover letter

Write a letter only for offers with a score of 60 or more. File name:
`<NN>-<company-slug>-<role-slug>.md`, lowercase, hyphens, no accents. `NN` is the order in the report.

Language: Spanish, formal Colombian style, one page (about 250 to 350 words). Structure:

1. `Bogotá, <fecha de hoy en palabras>`
2. `Señores` / `<Empresa>` / `Ref.: Postulación al cargo de <cargo>`
3. Paragraph 1: the role, where you saw it, and one sentence on why this company and this role.
4. Paragraph 2: two or three requirements of the offer, each one matched to a real fact from
   `perfil.md`. Use the words of the offer when the fact is the same. If the profile does not
   show a requirement, write `[pendiente: <requisito>]` and do not invent it.
5. Paragraph 3: the professional license (matrícula profesional), the immediate availability, and
   the salary only if the offer asks for an expectation.
6. Closing: `Cordialmente,` / `[TU NOMBRE]` / `Ingeniero Electricista` / `[TU TELÉFONO] · [TU CORREO]`

Do not copy one letter into another. Each letter names this company and this role.

## 5. `vistas.md` line

One line for each reported offer:

`<YYYY-MM-DD> | <company> | <role> | <URL> | <score>`
