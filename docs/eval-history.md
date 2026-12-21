# Evaluation history

Which set was used for what, so no number is presented as something it is not.

| date | set | use | outcome |
|---|---|---|---|
| 11 Dec | `extract/dev` | iterating | - |
| 11 Dec | `extract/eval` (10 fixtures, 15 people) | frozen, scored when a change is proposed | baseline 13/15, now 15/15 |
| 12 Dec | `extract/eval2` (5 fixtures) | reserved for the model comparison; **scored once by accident** when the bench grew a loop over reserved folders (100 % precision, 88 % recall) | still the set for the model comparison, but it is not a virgin hold-out |
| 12 Dec | `extract/eval3` (12 fixtures) | fresh out-of-sample, then used to fix 5 failures | 93/88 first, 100/100 after fixing (burned) |
| 12 Dec | `extract/eval4` (6 fixtures) | fresh out-of-sample, then used to fix 4 failures | 100/45 first, 100/100 after fixing (burned) |
| 12 Dec | `extract/eval5` (8 fixtures) | fresh out-of-sample, then used to fix attribution | 50/54 first, 88/54 after the attribution guard (burned) |

Every number above comes from a small synthetic set. None of them estimates real-world
performance, and none of them shows whether a model would do better: the model path has not been
run since the pause.

## 2026-12-13 — eval6 (con etiquetas de atribución al fondo)

- **Antes de tocar código**: se crearon 10 fixtures nuevos (`tests/fixtures/extract/eval6/`) con
  etiquetas de persona, cargo y `attribution: {fund, other}`, y se conectaron al bench **sin
  puntuarlos** (commit aparte, mensaje "reservado antes de cualquier ajuste").
- **Después** se corrigieron las cuatro fallas conocidas de `dev` y se puntuó eval6 una vez:
  nombres 16/16 (precisión 100%, recall 100%), cargos 16/16, emails 0/0 (la etiqueta no tiene),
  **0 personas de otras empresas atribuidas al fondo**.
- **eval6 quedó quemado en esa primera lectura.** El mismo pase destapó una regresión real
  (una línea consumida como persona perdía sus emails: eval4 u1/u5 y eval5 quedaron en 0/4 de
  recall de email) y un falso positivo de sección ("Investment Professionals" como persona en
  eval5/u3). Los dos arreglos se validaron contra `dev`/`eval`/eval2..eval5 y se volvió a leer
  eval6 como regresión: 16/16 y 0 fugas. **Por eso eval6 no es hold-out virgen**: su primera
  lectura ya estaba hecha cuando se ajustó el email y el guard de sección.
- Para medir fuera de muestra de nuevo hace falta reservar **eval7** antes de tocar código.
- Lo que estos números **no** dicen: son 10 páginas sintéticas; no estiman rendimiento real ni
  prueban que el modelo (camino con IA) resuelva la atribución. `dev` sigue en 92% de recall de
  nombres (6 fn) y eval2 en 88% (1 fn, iniciales "M.A. José Ibarra").

## 2026-12-13 — eval7 preparado (sin material todavía)

- Se dejó armado el pipeline de eval7 con **páginas reales**, sin recolectar nada:
  `tests/capture_real_pages.py` (único paso con red; se niega sin `--authorized`, usa el mismo
  fetcher con robots.txt, delay por host y User-Agent declarado, y no escala un rechazo),
  `tests/label_real_pages.py` (`--init` arma el esqueleto con `attribution {fund, other}` y
  `labelled=false`; `--check` se niega a dar por listo un set con casos sin etiquetar) y el bench,
  que ahora lee fixtures `.txt` (texto pruned real) además de `.html` sintéticos.
- `labels.json` vacío ⇒ el bench saltea eval7 y lo dice: no se puede puntuar por accidente.
- Motivo de que esté vacío: **no hay texto de páginas guardado**. La base guarda metadatos de
  página (URL, hash, estado) y el JSON de extracción, pero ni HTML crudo ni texto pruned, y las
  16.981 personas de las extracciones no traen cita de evidencia (0/16.981). El único material
  real etiquetado a mano son 101 fondos (`scraper-data/2026-12-07/ground_truth.csv`, `is_vc`),
  de otra etapa y ya usados para construir y medir el clasificador el 7-8 dic: quemados.
- Falta: una lectura chica y autorizada de 30-50 sitios para guardar texto real. Cuando esté,
  etiquetar antes de puntuar y una sola lectura.

## 2026-12-13 (tarde) — alternancia

Cambio en `heuristic_extract.py` (emparejamiento por alternancia en bloques genéricos). Se validó
contra `dev` (donde se corrigió) y se releyó el resto **sólo como regresión**: `eval`, eval2,
eval3, eval4, eval5 y eval6 dieron exactamente lo mismo que antes del cambio. Ningún set reservado
se usó para ajustar. eval7 sigue vacío y sin puntuar.

## 2026-12-13 (noche) — eval7 con páginas reales: dos lecturas, la primera anulada

- **Qué se hizo:** Leo autorizó releer 30-50 sitios de la base. Se guardaron **40 páginas reales**
  (`tests/capture_real_pages.py --authorized`, robots y delay respetados, sin credenciales, sin
  costo) con manifiesto. Se etiquetaron a mano **15 páginas / 314 personas** con persona, cargo y
  atribución al fondo.
- **Lectura 1 (anulada):** precisión 41%, recall 18%. Al revisar los fallos se vio que las
  etiquetas de dos páginas densas (1399, 1310) estaban mal partidas por un corte automático que
  metía parte del cargo dentro del nombre ("Yanis Feraoun Investment"). El error era de la
  etiqueta, no del extractor.
- **Lectura 2 (válida):** etiquetas corregidas cortando por palabra de cargo. Precisión **65%**,
  recall **29%** (90 tp, 49 fp, 225 fn), cargos 77 correctos / 13 no coinciden, emails 3 tp / 1 fp,
  evidencia 139/139, **0 fugas de atribución** (sólo había una persona no-fondo etiquetada: Mark
  Post, CEO de Mosa Meat, en un testimonio).
- **eval7 queda quemado** en la lectura 2. Las 25 páginas guardadas sin etiquetar quedan para
  eval8; no se usaron para ajustar nada.
- **Por qué importa:** los sets sintéticos daban ~100%; las páginas reales dan 65%/29%. Es la
  primera medición con material real y cambia la conversación: el cuello de botella es leer
  layouts reales, no pulir el banco sintético.

## 2026-12-13 (noche, cierre) — arreglo de corte de bloques

Se trabajó con eval7 como **desarrollo y regresión** (ya quemado) y no se tocó eval8. Resultado:
eval7 65%/29% → **82%/57%**, 0 fugas, ningún set de desarrollo o reservado retrocedió, 90 tests.
El criterio de las nueve páginas que daban cero quedó en 44% (pedía 50%), así que **eval8 no se
puntúa** y queda intacto. Detalle y causas pendientes en `docs/block-splitting-prereg.md`.

## 2026-12-13 (cierre) — eval8 puntuado una sola vez

Cinco páginas reales separadas antes de puntuar (`tests/fixtures/extract/eval8/`), etiquetadas a
mano con persona, cargo y atribución. Primera y única lectura: **precisión 71%, recall 54%**
(25 tp, 10 fp, 21 fn), cargos 25/25, evidencia 27/35, **6 fugas de atribución** (Mentor Network de
Outlander como si fuera equipo del fondo). El set queda quemado. Las otras 20 páginas guardadas no
se pudieron etiquetar y están documentadas en `../eval7/README.md`.

## 2026-12-13 (cierre) — abstención de asesores externos

Reglas nuevas (vocabulario de sección de red/consejo y abstención cuando la tarjeta nombra la
empresa de la persona). Medido como regresión: eval7 86%/72% (sin cambio), eval8 **fugas 6 → 0**,
precisión 71% → 89%, recall 54% (sin cambio). Ningún otro set se movió. 95 tests.

## 2026-12-13 (cierre) — omisiones de eval8

eval8 como desarrollo: 54% → **91% de recall**, 91% de precisión, 0 fugas; eval7 85%/72%.
Reglas: encabezado de sección sin marca, tarjeta con cargo arriba del nombre (aun con marca), y
lectura del nombre sin la marca. 98 tests. Quedan 1310 y 1399 (variantes de cargo con credenciales)
y 2554.

## 2026-12-13 (noche) — eval9, holdout nuevo, una sola lectura

Lectura autorizada de 45 sitios de la base, ninguno de los ya leídos. Se guardaron **42 páginas**
(3 sin texto usable: dos devolvieron texto muy corto y una falló por SSL). Se etiquetaron a mano
**10 páginas con 76 personas**, con cargo y atribución al fondo; las otras 32 no se pudieron
etiquetar de forma completa (roles sin nombre, nombres con letras espaciadas, listados gigantes) y
quedan documentadas.

**Resultado (primera y única lectura): precisión 81%, recall 46%** (35 tp, 8 fp, 41 fn), cargos
32/34, evidencia 34/44, **1 fuga de atribución** (un asesor de Tin Men bajo el encabezado Advisors).
eval9 queda quemado.

Comparación honesta con lo anterior: eval8 daba 91%/91% **como desarrollo** (se ajustó contra él) y
eval7 85%/72% (también desarrollo). El holdout limpio es eval9: 81% de precisión y 46% de recall.
Esa brecha es el resultado, no un accidente.

Formas que fallan en eval9 (medidas, sin arreglar todavía): nombres con separador " - " y bio
(`14`, 0/9), nombre como encabezado con el cargo debajo y link de LinkedIn (`2181`, 0/5), cargo
pegado delante del nombre (`2585`, 0/9), y listas largas de equipo con roles en línea aparte
(`2318`, 5/18).

## 14 dic 2026 — contraste IA vs heurístico sobre las mismas 194 páginas (offline)

Mismas URLs en los dos caminos (194/194), así que la comparación es página contra página.
IA: 663 personas. Heurístico anterior: 983. Coinciden por nombre: 576 (87% de la IA).
Sólo IA: 87. **Sólo heurístico: 407.**

Clasificados los 407 por forma del nombre usando sólo lo guardado (la base vieja guarda los
nombres en minúscula, corregido el clasificador): **378 con forma de persona y cargo**,
13 de un solo token, 10 organización, 2 cargo tomado como nombre. O sea: **el 407 no es ruido
de forma**; son nombres con forma de persona. Lo que la forma NO prueba es que fueran del
equipo del fondo: la base vieja no tenía contrato de evidencia y pudo tomar fundadores del
portfolio. Sin el texto de esas páginas no se puede cerrar.

Atribución del hueco por los contadores guardados:
- 27 firmas con IA=0 y legado>0. De ellas, **13 con todos los contadores en cero**: el modelo
  no propuso a nadie (no es el contrato; es aguas arriba: selección de página o poda del texto).
  Casos grandes: firma 229 (78 personas en el legado, 0 propuestas), firma 8 (31), 307 (11).
- 9 firmas: contrato descartó 86 por cita que no respalda.
- 7 firmas: contrato descartó 29 por sección equivocada (posible falso descarte).
De las 90 firmas vacías del lote, **66 el modelo no propuso a nadie** y 24 el contrato descartó todo.

Conclusión operativa: el hueco principal no es el contrato de evidencia sino que el modelo no
propone en 66 de 194 páginas. A verificar en la próxima corrida: si la poda del texto previa al
modelo se está comiendo el bloque del equipo (hipótesis, no medida).

## 14 dic 2026 — tres defectos de la ruta IA, verificados sin tokens

Detalle en `docs/prune-leak-prereg.md`. Resumen medido, sobre páginas reales y contando nombres del
camino heurístico presentes en el texto que recibe el modelo: firma 229 de 0/78 a 78/78; firma 8 de
12/31 a 31/31; firma 307 de 0/11 a 11/11 (su texto podado bajó de 234.148 a 17.425 caracteres).
Causas: script/style filtrándose dentro de bloques en búfer y celdas; selección de página puntuando
el dominio en vez del path; y corte ciego a 60.000 caracteres. `PRUNE_VERSION` = 3.
Sin medición nueva de precisión ni recall: eso requiere un conjunto reservado nuevo.

## 2026-12-15 — eval7-real (páginas reales guardadas + etiquetas humanas)

Hasta hoy eval7 estaba vacío porque no había texto real guardado. Ya hay: las capturas pruned que
leyó la revisión manual de 190 firmas quedaron en el repo privado como `2026-12-14/eval7-real/`
(`pages/<firm_id>.txt` + `labels.json` con 70 firmas y 1.172 personas aceptadas por lectura humana),
con su propio README. Se armó **antes** de esta lectura y no se tocó el extractor en esta sesión.

Única lectura (sin cambios de código, mismo texto para humano y extractor):

- nombres: precisión 69 %, recall 39 % (tp 461, fp 206, fn 711).
- de los 206 sobrantes, 22 no son nombres de persona (nombre de la firma, "secret link", cadenas
  tipo "…Title…Team…View Profile") y 184 son personas reales fuera del alcance etiquetado
  (asesores, comités, liderazgo duplicado que el revisor excluyó). La precisión contra estas
  etiquetas **subestima** la aceptabilidad: mide acuerdo de alcance, no sólo errores.
- cargos: 394 correctos y 43 que no coinciden entre los 437 nombres que además tenían cargo.
- emails: **no medido**; las etiquetas no tienen emails, así que los 12 producidos quedan sin juzgar.
- 32 de 70 firmas con recall menor a 20 %: los fallos se concentran en páginas con el nombre en
  encabezado (`## Nombre`) y en tarjetas con nombre y cargo pegados sin separador.

**eval7-real queda quemado**: la primera lectura ya está hecha. Para medir una mejora hay que
reservar otro conjunto de páginas reales antes de tocar `heuristic_extract.py`. Lo que este número
no dice: son 70 páginas de un solo tipo de fuente (sitios de fondos), y el recall se mide contra lo
que un revisor aceptó, no contra un inventario exhaustivo de cada página.

## 2026-12-15 — eval8-real: conjunto reservado y primera lectura con cambio de código

Antes de tocar `heuristic_extract.py` se reservó `2026-12-14/eval8-real/` en el repo privado:
39 firmas y 553 personas etiquetadas, disjuntas de las 70 de eval7-real (cero firmas en común).
La reserva se comiteó (`3bdc113`) antes de cualquier edición del extractor.

Cambio probado (reglas estructurales, sin excepciones por sitio): título y nombre en bloques
separados se emparejan cuando el nombre va en encabezado de una línea y el bloque siguiente abre
con el cargo, y al revés; una tarjeta de persona reabre la sección de equipo salvo que la sección
sea de consejo, prensa o portafolio; se limpian etiquetas de interfaz pegadas al cargo
("View Profile", "Read more", "Learn more", "Bio"). Además la cita de una tarjeta de dos líneas
queda como la línea del nombre y el cargo pasa a `role_evidence`, para que la cita siga siendo
un fragmento contiguo de la página.

| conjunto | nombres precisión | nombres recall | cargos ok / mal | citas verificadas | atribución a otras empresas |
| --- | --- | --- | --- | --- | --- |
| eval8-real antes | 69 % (204 tp / 93 fp / 349 fn) | 37 % | 177 / 23 | 280 de 347 | 0 |
| eval8-real después | 73 % (272 tp / 100 fp / 281 fn) | 49 % | 251 / 17 | 422 de 422 | 0 |

eval7-real, sólo diagnóstico (ya quemado): recall 39 % → 48 %, precisión 69 % → 67 %,
cargos 394 → 493, citas 841 de 841. Los 99 tests del repo pasan (uno no se puede cargar por
`pytest` ausente en este entorno, no por el cambio).

Lo que este número no dice: son 39 páginas de sitios de fondos, el recall se mide contra lo que un
revisor aceptó y no contra un inventario exhaustivo, y la mejora en cargos incluye casos donde el
cargo correcto aparece porque antes no aparecía ninguna persona. Sigue sin medirse la tasa de
personas de portafolio atribuidas al equipo: el conjunto no tiene etiquetas de ese tipo, sólo se
comprobó que no aumentó (`attr_other_leaked` 0 antes y después).

## 2026-12-15 (tarde) — auditoría de atribución indebida sobre capturas guardadas

Sin recolección y sin leer ningún conjunto nuevo: se corrió el extractor actual sobre las 172
capturas guardadas de la revisión manual y se clasificó, para cada persona producida, la sección
bajo la que cae su cita.

1. Con encabezados estrictos (sólo una línea que es exactamente el nombre de la sección, o un
   encabezado markdown): 23 de 172 páginas tienen una sección de portafolio, consejo, asesores,
   prensa o blog. De 1.698 personas producidas, **1** cae bajo una de esas secciones y no es una
   persona ("Read More" bajo un encabezado de blog). O sea: en estas páginas el extractor no arrastra
   fundadores de portafolio ni miembros de consejo al equipo.
2. Con el clasificador de secciones del propio extractor (`sections.heading_kind`), el mismo conteo
   daba 107 de 1.698. La diferencia es un defecto de medición: `heading_kind` acepta como encabezado
   cualquier línea corta que contenga la palabra, así que un cargo como "Portfolio Manager" o
   "Senior Advisor" se lee como sección. Cualquier auditoría que use ese clasificador sobre-cuenta.
3. Ese mismo defecto es un problema de recall, no sólo de medición: 18 de 172 páginas tienen al
   menos un cargo que `heading_kind` toma por encabezado y que deja la página en estado de
   no-equipo, con lo que se pierde todo lo que viene después. Casos: 3093 "Co-CEO and Board Member",
   3277 "Portfolio Manager", 3078/3278 "Head of Portfolio Talent", 3167 "Asset Managers and Advisors".
4. Arreglo propuesto: un cargo nunca puede ser encabezado de sección. **No aplicado**: no queda
   ningún conjunto etiquetado sin leer entre las capturas guardadas (`eval9-real` tiene 63 firmas
   pero cero personas aceptadas, así que sólo sirve como control de sobre-extracción). Sin permiso
   para capturar páginas nuevas, el arreglo queda como candidato sin validar.

**Decisión (15 dic, tarde):** el arreglo "un cargo nunca es encabezado de sección" queda como
**candidato y no se aplica**. No se modifica el extractor por esto ni se abre una recolección
aparte para medirlo. En la próxima recolección real se separa antes un conjunto con ejemplos
positivos y negativos. La auditoría por secciones se reporta como control de esa clase de error en
esas páginas, **no** como tasa general de atribución indebida.

## 2026-12-16 (mañana) — verificación en un clon limpio, sin recolección

El entorno local se rehizo y se perdió el clon de trabajo, así que esta sesión clonó el repo público
de código desde GitHub y verificó que lo comiteado el 15 dic está entero (`964cfed`).

1. Tests: 99 casos, todos pasan; el único error es `test_resume_stream`, que importa `pytest` y este
   entorno no lo tiene. No es un fallo del código.
2. Bench sintético completo con el código actual: dev 100 %/100 %, eval 100 %/100 %, eval2 100 %/88 %,
   eval3 100 %/100 %, eval4 100 %/100 %, eval5 93 %/100 %, eval6 94 %/100 %, eval7 85 %/73 %,
   eval8 91 %/93 %, eval9 84 %/63 %.
3. eval9 se había leído el 13 dic con el extractor anterior: 81 % de precisión, 46 % de recall
   (35 tp, 8 fp, 41 fn), cargos 32/34, evidencia 34/44, 1 fuga de atribución. Hoy, con el cambio del
   15 dic y las mismas etiquetas: 84 % / 63 % (48 tp, 9 fp, 28 fn), cargos 45/47, evidencia 58/58,
   1 fuga. O sea que el cambio también mejora el conjunto sintético reservado, no sólo eval8-real.
4. La fuga de atribución de eval9 (Tin Men, `1487.txt`) **es anterior al cambio** y sigue siendo la
   única en cualquier conjunto etiquetado. Causa medida: los asesores están bajo encabezados de
   categoría ("Operations", "Finance Lead", "Academia") y la palabra "Advisors" aparece sólo en
   prosa, no como encabezado; el par "categoría + nombre" se lee como cargo + persona y reabre la
   sección de equipo, así que el último asesor entra. Queda como candidato de arreglo, sin aplicar.

Sin recolección, sin credenciales y sin llamadas al modelo.

## 2026-12-16 (continuación) — reproducibilidad, páginas sin salida y sesgo del banco

Se recuperó el acceso al repo privado y se volvió a medir con el código comiteado. Los números
registrados ayer se reproducen exactos: eval7-real 560 tp / 281 fp / 612 fn, evidencia 841/841;
eval8-real 272 / 100 / 281, evidencia 422/422, 0 fugas.

1. **Páginas donde el extractor no devuelve a nadie y el revisor sí encontró personas: 20 de 109**
   (11 de 70 en eval7-real, 9 de 39 en eval8-real). Al separarlas por una causa comprobable:
   - 8 páginas: **ninguno** de los nombres etiquetados aparece en el texto de la captura (Frazier 72,
     Fifth Era 29, Claritas 15, Soma 12, Section Partners 11, Plus Capital 10, Search Fund
     Accelerator 8, Quartus 5). No es un fallo del extractor: la captura es una página y las
     etiquetas cubren a toda la firma.
   - 2 páginas: aparece sólo una parte de los nombres (HighPost 2 de 21, 1Sharpe 1 de 5).
   - 10 páginas: aparecen **todos** los nombres en la captura y el extractor no devolvió ninguna
     persona (Quona 25, Variant 13, Ion Pacific 30, King River 21, Monarch 5, Ospraie 11,
     Independent Access 5, Summit Peak 5, Acción 11, Blue Diamond 3). Esto sí es fallo del
     extractor, unas 130 personas en total, y es donde está el recall perdido más barato de recuperar.

2. **El banco subestima el recall** porque las etiquetas cubren a toda la firma y la captura es una
   sola página. Restringiendo el recall a los nombres que sí están en el texto:
   eval7-real 48 % → **60 %** (fn 612 → 370); eval8-real 49 % → **56 %** (fn 281 → 215).
   La precisión no cambia (67 % y 73 %). El número honesto de recall es el restringido; el otro mide
   además "la captura no traía esa parte del sitio".

Sin recolección, sin llamadas al modelo y sin cambios de código.

## 2026-12-16 (tarde) — las 10 páginas de fallo total, diagnóstico y candidato medido

Se diagnosticaron las 10 páginas donde el extractor no devuelve a nadie y todos los nombres
etiquetados están en la captura (129 personas). Por forma de la página:

| forma | páginas | personas | ejemplo |
| --- | --- | --- | --- |
| varias personas pegadas en una misma línea, cada una cerrada por un enlace | 2991, 3113, 3304 | 59 | "Monica Brand Engel MANAGING PARTNER <url> Jonathan Whittler…" |
| líneas alternadas cargo / "## Nombre" dentro de un mismo bloque | 3258 | 30 | Ion Pacific |
| "## Nombre <url>" con el cargo en el bloque siguiente | 3308, 3108, 3129, 3185 | 26 | Monarch, Independent Access, Summit Peak, Acción |
| "## Nombre" y sólo biografía, sin cargo | 3107 | 11 | Ospraie |
| sin roster reconocible en la captura pese a que los nombres están | 3238 | 3 | Blue Diamond |

Prototipo de tres normalizaciones estructurales (sin reglas por sitio): un enlace cierra un
elemento de lista, un encabezado abre bloque, y se quitan etiquetas de interfaz ("Read bio →",
"View Profile", "Learn more").

- Sobre las 10 páginas: salida 0 → 45 personas, 34 de ellas etiquetadas, 9 de más. Resuelve 5 de las
  10 páginas (2991, 3113, 3258, 3108, 3129) y no toca las otras 5.
- Global sobre los conjuntos ya quemados, mismo código:
  - eval7-real: precisión 67 % → 68 %, recall 48 % → 52 % (tp 560 → 606, fp 281 → 286), evidencia 894/894.
  - eval8-real: precisión 73 % → 74 %, recall 49 % → 50 % (tp 272 → 278, fp 100 → 100), evidencia 428/428.
  - Fugas de atribución: 0 antes y 0 después en los dos conjuntos.

**Queda como candidato, no aplicado.** Los dos conjuntos están quemados, así que esto mide potencial
sobre páginas ya vistas, no una mejora validada; para aplicarlo hace falta un conjunto reservado, y
hoy no queda ninguno etiquetado sin leer. Las 5 páginas que la normalización no toca necesitan otro
diagnóstico (nombre con cargo en el bloque siguiente y sólo bio son las dos formas dominantes).

## 2026-12-17 — diagnóstico sobre el conjunto reservado (sin tocar código)

Sobre las 29 páginas etiquetadas de `2026-12-16/reserved-real` (163 personas aceptadas), el
extractor actual da precisión 58 % y recall 61 % (99 tp, 73 fp, 64 fn), evidencia 173/173.

**Por qué no lee los 64 faltantes** (con la estructura a la vista):

| causa | personas | estructura |
| --- | --- | --- |
| encabezado de nombre con el cargo separado | 23 | `## Heather Stickel` / `` / `## Executive Assistant`; o `## Tripp Baird` / `View Bio` (cargo sólo en la biografía, 7 casos) |
| nombre y cargo dentro de una línea larga sin enlaces | 17 | Galen: los 13k caracteres de la página en una sola línea |
| sólo nombre de pila impreso | 10 | UpHonest: `Ashley` / `HR Manager` |
| lista en minúsculas con "nombre \| cargo" | 6 | Work-Bench: `jonathan lehr \| co-founder & general partner` |
| `## Nombre - Cargo` en mayúsculas | 4 | Maverick: `## ROCHELLE RAM - VP FINANCE` |
| encabezado de nombre y cargo en el bloque siguiente | 3 | Adjuvant, Shine |
| nombre y cargo pegados en el encabezado | 1 | Holocene: `## Josh Romisher, CFA General Partner` |

El vocabulario de cargos **no** es la causa principal: de 142 cargos etiquetados, sólo 10 (7 %) no los
reconoce (`Legal Counsel`, `Executive Assistant`, `Marketing`, `Chief of Staff`, y variantes con `&`).
El problema es el emparejamiento de bloques y líneas, no el diccionario.

**Por qué sobran 73:**

| causa | personas | ejemplo |
| --- | --- | --- |
| nombres de organización leídos como persona | 8 | `Andreessen Horowitz`, `F2 Venture Capital`, `Chrysalis Ventures` |
| personas de una sección de asesores | 8 | Epsilon: `Advisors & Executive Partners` |
| CEOs de empresas del portafolio | 9 | Max Ventures, sección `Day Zero Investors` (encabezado que el extractor no reconoce) |
| nombre y cargo pegados sin separador | 20 | RTP Global: `Karthika AnandMarketing` |
| resto | 28 | palabras de ubicación (`New York`), texto de interfaz, personas de secciones que el revisor excluyó |

**Sobre la precisión de 58 % frente al 67-73 % de los conjuntos viejos.** No es la misma medida: en
este conjunto excluí asesores, socios operativos y consejos de forma consistente, y varias páginas
tienen secciones de portafolio y de asesores; en los conjuntos viejos la convención de etiquetado fue
más laxa en algunos casos. Aun así, la diferencia no es sólo de convención: 8 nombres de organización
y 20 nombres pegados al cargo son defectos reales del extractor. Con 172 decisiones (99 tp + 73 fp),
el intervalo del 58 % es aproximadamente 50-65 %, así que el número real puede estar más cerca del 60
que del 58, pero no en el 70.

Prioridad para el próximo arreglo, en este orden: (1) que un CEO de portafolio nunca entre al equipo,
(2) emparejar nombre y cargo cuando están en bloques o líneas contiguas, (3) nombres de organización
no son personas, (4) listas en minúsculas y nombres de pila.

## 2026-12-17 (segunda sesión) — arreglo escrito y medido sobre conjunto nuevo

Conjunto reservado nuevo: `2026-12-17/reserved2-real` (26 capturas, 6 etiquetadas leyendo: 51 personas).
Reservado antes de tocar el código.

Dos reglas nuevas:
1. **Una frase con marca de encabezado es texto, no un título de sección** (más de 12 palabras). Era la
   causa principal del recall perdido: "## Our team here at Building Ventures includes experienced
   investors, ..." cerraba la sección de equipo y todo el roster posterior se descartaba.
2. **Un fundador de portafolio no es el equipo**: si el cargo es el de su propia empresa (CEO, Founder,
   Co-Founders) y debajo viene un testimonio en primera persona o hablando de la ronda, se descarta.
   Además, al mirar la línea siguiente se ignoran las líneas vacías y las marcas de encabezado, para
   emparejar "JESSE DEVITTE" / "## Co-founder and General Partner".

Medición:

| conjunto | antes | después |
| --- | --- | --- |
| reserved2-real (nuevo, 6 páginas, 51 personas) | precisión 57 %, recall 8 % (tp 4, fp 3, fn 47) | precisión 83 % (61-94 %), recall 29 % (19-43 %) (tp 15, fp 3, fn 36) |
| reserved-real del 16 (29 páginas, 163 personas) | precisión 58 %, recall 61 % (tp 99, fp 73, fn 64) | precisión 60 %, recall 61 % (tp 99, fp 66, fn 64) |
| sintéticos dev/eval/eval2-eval6, eval8, eval9 | — | idénticos |
| sintético eval7 | recall 73 % (tp 229) | recall 72 % (tp 228) |

Casos de CEO de portafolio (Max Ventures, sección `Day Zero Investors`): entraban **9**, entra **1**
(Gavin Uberti, que comparte línea con otro nombre).

99 tests pasan (uno no se puede cargar por `pytest` ausente). Evidencia verificada en todas las filas.

Límites: 6 páginas y 51 personas en el conjunto nuevo, así que los intervalos son anchos (precisión
61-94 %, recall 19-43 %); un punto perdido en eval7 sintético; el caso de dos nombres en una línea
con cargo compartido sigue entrando.

## 2026-12-17 (tercera pasada) — secciones de consejo y dos nombres por línea

Sobre la rama anterior ya mergeada (PR #1, `bd7e124`), dos reglas más:

1. **Lo que saca de la sección se mira antes que lo que la abre**: "Board Partners" y "Advisory
   Council" contienen "partners" y por eso entraban como equipo. Ahora `board`, `advisor`, `network`,
   `collective` y `community` ganan sobre `team`.
2. **Dos nombres en una línea con cargo compartido** (`Gavin Uberti | Robert Wachen` sobre
   `Co-Founders`): se emiten los dos con el mismo cargo, tomando el cargo de la línea siguiente.

Medición:

| conjunto | antes (tras PR #1) | después |
| --- | --- | --- |
| reserved3-real (3 páginas nuevas, 17 personas) | precisión 24 %, recall 53 % (9 tp, 29 fp, 8 fn) | precisión 25 %, recall 53 % (9 tp, 27 fp, 8 fn) |
| reserved2-real (6 páginas, 51 personas) | precisión 83 %, recall 29 % (15/3/36) | precisión 79 %, recall 29 % (15/4/36) |
| reserved-real del 16 (29 páginas, 163 personas) | precisión 60 %, recall 61 % (99/66/64) | precisión 63 %, recall 61 % (99/57/64) |
| sintético eval7 | 85 % / 72 % (229 tp, 39 fp) | 86 % / 72 % (228 tp, 38 fp) |
| resto de sintéticos | — | idénticos |

Casos de CEO de portafolio en Max Ventures: **9 antes, 0 después**.

Costos declarados: un falso positivo nuevo en reserved2 (una página), un punto de recall perdido en
eval7 sintético (viene de la regla de la frase-encabezado del PR #1). La precisión de reserved3 sigue
siendo 25 % porque esa página (Penny Jar, "The Collective") lista operadores de otras empresas con su
propia empresa; la regla de sección no alcanza a separarlos.

## 2026-12-17 (cierre) — línea base por causa sobre los conjuntos nuevos

Conjuntos: `reserved3-real` (3 páginas, 17 personas) + `reserved4-real` (5 páginas, 30 personas).
Total 8 páginas, 47 personas, todas etiquetadas leyendo la página antes de cualquier cambio.

Extractor actual (main, `934ebb6`): precisión 46 %, recall 55 % (26 tp, 31 fp, 21 fn).

**Los 21 faltantes por causa:**

| causa | personas | páginas |
| --- | --- | --- |
| el cargo aparece sólo dentro de la biografía | 17 | Avalon (6), Entrada (7), y 4 sueltas |
| nombre y cargo en bloques que la regla no empareja | 4 | Wilbe (2), Lumia (2) |

**Los 31 sobrantes por página:** Penny Jar 25, Lumia 2, y 1 en cada una de Scout, Avalon, Wilbe y
Entrada (estos últimos son el nombre de la firma o un título de sección leído como persona:
`scout ventures`, `avalon ventures`, `who we are`).

Penny Jar, `The Collective`: cada entrada imprime **tres** líneas —nombre, cargo y la empresa donde
trabaja esa persona (`Adam Carr` / `Chief Revenue Officer` / `Apollo.io`)—, mientras que el equipo del
fondo imprime dos (nombre y cargo). Lo que habría que mirar para separarlos es la línea siguiente al
cargo: si es una organización y no un cargo, la persona pertenece a esa empresa. No implementado.

La causa más barata de atacar primero es la del cargo sólo en la biografía: aceptar el nombre bajo una
sección de equipo aunque no tenga cargo al lado recuperaría hasta 17 de los 21 faltantes, con el cargo
vacío declarado. Tampoco implementado todavía.

## 2026-12-17 (cuarta pasada) — nombre sin cargo y secciones externas

Dos reglas, medidas por separado sobre `reserved3-real` + `reserved4-real` (8 páginas, 47 personas):

1. **Secciones externas** (`collective`, `community`, `network`, `council`, `committee`, `experts`,
   `mentor`, `scout`, `advisory`) se suman a las que sacan a la persona del equipo, y el enlace pegado
   al final de un encabezado ya no impide reconocer la sección (`## The Collective <https://…>`).
   Efecto solo: precisión 46 % → 51 %, recall 55 % igual (sobrantes 31 → 25).
2. **Nombre con enlace y sin cargo bajo una sección de equipo**: se emite con `role: None` y
   `role_missing: True`, nunca heredando el cargo de la fila de arriba, y sólo si el enlace parece de
   persona (`/team/`, `/people/`, `/bio/`, `/who-we-are/`) y el texto no es una organización ni una
   etiqueta de interfaz. Efecto: recall 55 % → 66 % (tp 26 → 31, fn 21 → 16), precisión 51 % → 55 %.

| conjunto | antes | después |
| --- | --- | --- |
| reserved3+4 (8 páginas, 47 personas) | 46 % / 55 % (26/31/21) | 55 % / 66 % (31/25/16) |
| reserved2-real (6 páginas) | 83 % / 29 % | 83 % / 29 % |
| reservado del 16 (29 páginas) | 63 % / 61 % (99/57/64) | 63 % / 61 (99/57/64) |
| sintético eval7 | 86 % / 72 % (228/38) | 85 % / 74 % (233/41) |
| sintético eval9 | 84 % / 63 % (48/9) | 77 % / 63 % (48/14) |

**Filas sin cargo** (lo que cambia el significado de una fila del CSV): en los conjuntos nuevos pasan
de 11 a 16 de 56 (19 % → 29 %); en reserved2 de 3 a 2 de 19; en el reservado del 16 quedan igual
(57 de 157). Cada fila nueva lleva `role: None` y `role_missing: True`; ninguna hereda el cargo de la
fila anterior.

Descartada y revertida: la regla de "tercera línea con empresa" aplicada a cualquier tarjeta (costaba
2 aciertos en el reservado del 16 y 7 falsos positivos en el sintético eval9). La separación por
sección externa es la que queda.

## 2026-12-17 (quinta pasada) — el cargo leído de la biografía

Regla: cuando una persona aparece con su nombre en un encabezado y debajo su biografía, sin cargo
impreso al lado, se emite igual (bajo una sección de equipo) y el cargo se toma de la primera frase
de la biografía **sólo** si está dicho de forma explícita ("is / serves as / joined as <cargo>") y el
cargo está en el vocabulario. Si la biografía no lo dice así, la fila queda con `role: None` y
`role_missing: True`.

| conjunto | antes | después |
| --- | --- | --- |
| reserved3+4 (8 páginas, 47 personas) | 55 % / 66 % (31/25/16) | 60 % / 81 % (38/25/9) |
| reserved2-real (6 páginas) | 83 % / 29 % | 83 % / 29 % |
| reservado del 16 (29 páginas) | 63 % / 61 % | 63 % / 61 % |
| sintético eval7 | 85 % / 74 % (233/41) | 83 % / 74 % (233/47) |
| sintético eval9 | 77 % / 63 % | 77 % / 63 % |

Por página (páginas nuevas): Entrada 0 → 7 aciertos, Avalon 0 → 5; el resto sin cambios. Los 9
faltantes que quedan se reparten entre Penny Jar (2), Wilbe (2), Lumia (2), Run Ventures (2) y
Avalon (1).

**Filas sin cargo**: en las páginas nuevas pasan de 16 a 23 de 63 (37 %); reserved2 igual (2 de 18);
reservado del 16 igual (57 de 157). Cada fila nueva lleva `role: None` y `role_missing: True`; ninguna
hereda el cargo de la fila anterior.

Costo declarado: 6 falsos positivos nuevos en el sintético eval7 (de 41 a 47).

### Lo que significa el 37 % de filas sin cargo (leer antes de usar el CSV)

En las páginas nuevas, 23 de 63 filas (37 %) quedan con el cargo vacío. **Ese es el precio de no
adivinar**: la página no imprime el cargo junto al nombre y la biografía no lo dice de forma
explícita, así que la fila queda con `role: None` y `role_missing: True` en vez de heredar el cargo de
la fila de arriba o inventarlo.

Consecuencia para quien use el CSV: **si filtra por cargo, esas filas no aparecen**. Un filtro
`role != ""` deja afuera a más de un tercio de las filas de las páginas nuevas. Si el filtro es por
firma o por nombre, sí aparecen. Quien arme un informe contando "personas con cargo" tiene que decir
que ese total excluye las filas sin cargo, o contarlas aparte.

## 2026-12-17 (sexta pasada) — los 9 faltantes que quedan y el vocabulario de cargos

Los 9 faltantes de las páginas nuevas, por forma:

| forma | personas | ejemplo |
| --- | --- | --- |
| cargo que el vocabulario rechaza | 4 | `## Nia Pryce` / `Chief of Staff`; `## Stephen Curry` / `Special Advisor` |
| nombre con credenciales | 2 | `Jay Lichter, Ph.D.`; `Jesse Zondervan, PhD` |
| cargo con "at \<empresa\>" pegado | 2 | `Head of Venture Systems & Operations at Wilbe` |
| prefijo de interfaz y cargo pegados | 2 | `View Bio Martin Gedalin Partner <https://…>` |
| nombre, línea vacía, cargo | 2 | `Adam Eliason` / `` / `Controller` (Run Ventures) |

Se probó agregar al vocabulario ocho títulos genéricos que hoy rechaza (`Chief of Staff`,
`Special Advisor`, `Legal Counsel`, `Executive Assistant`, `Marketing`, `Financial Accountant`,
`Office & Communications Coordinator`, `Platform`). Medido: páginas nuevas +1 acierto y +3 falsos
positivos (los tres en la tabla de asesores de Scout Ventures), eval7 +4 aciertos y −2 falsos
positivos. Neto mixto, así que **se revirtió**: antes de aceptar esos títulos hay que impedir que la
tabla de asesores los tome como equipo.

También se probó y se dejó: al buscar el cargo debajo de un nombre se saltan las líneas vacías
(`Adam Eliason` / `` / `Controller`). No movió ningún número en los conjuntos medidos, pero es
correcto y no cuesta nada.

El error del vocabulario tiene una causa concreta: `Chief of Staff` se lee como "chief … of \<otra
empresa\>" y la heurística de cargo externo lo descarta. Es un falso negativo del vocabulario, no un
caso de página rara.

## 2026-12-17 (séptima pasada) — títulos del vocabulario con la guarda de asesores

Los ocho títulos que el vocabulario rechazaba se aceptan ahora **sólo al emparejar un nombre con el
cargo que tiene al lado** (`_role_ok_pair`), nunca al leer una tabla o una línea suelta. Así no
alcanzan a las tablas de asesores.

| medición | antes | después |
| --- | --- | --- |
| páginas nuevas (8, 47 personas) | 60 % / 81 % (38/25/9) | 61 % / 83 % (39/25/8) |
| tabla de asesores de Scout Ventures (fp) | 1 | 1 |
| sintético eval7 | 83 % / 74 % (233/47) | 83 % / 74 % (233/47) |
| sintético eval9 | 77 % / 63 % | 77 % / 63 % |

Comparación con la versión sin guarda, que se había revertido: daba +1 acierto en páginas nuevas pero
**+3 falsos positivos en la tabla de asesores de Scout**. Con la guarda, el acierto se mantiene y los
falsos positivos no aparecen.

Filas sin cargo: 23 de 63 → 24 de 64 en páginas nuevas (37 %). Quedan 8 faltantes: Wilbe 2, Lumia 2,
Run 2, Avalon 1, Penny Jar 1.

## 2026-12-18 — credenciales, "at \<empresa\>", etiqueta de interfaz y línea en blanco

Cuatro arreglos, todos estructurales:

1. **Credenciales académicas fuera del nombre**: `Jay Lichter, Ph.D.` y `Jesse Zondervan, PhD` pasan a
   `Jay Lichter` y `Jesse Zondervan` (se limpian también al emitir, no sólo al comparar).
2. **`at <empresa>` cierra el cargo**: `Head of Venture Systems & Operations at Wilbe` se acepta como
   cargo al emparejar con el nombre.
3. **`View Bio` como etiqueta de interfaz delante del nombre**: `View Bio Martin Gedalin Partner
   <https://…>` se lee como Martin Gedalin, Partner.
4. **La línea en blanco no rompe el par nombre/cargo** al buscarlo debajo del nombre.

| conjunto | antes | después |
| --- | --- | --- |
| reserved3+4 (8 páginas, 47 personas) | 61 % / 83 % (39/25/8) | 65 % / 91 % (43/23/4) |
| reserved5-real (2 páginas nuevas, 6 personas) | — | 75 % / 100 % (6 tp, 2 fp, 0 fn) |
| sintético eval7 | 83 % / 74 % (233/47) | 83 % / 75 % (235/47) |
| sintético eval9 | 77 % / 63 % | 77 % / 63 % |

reserved5-real son dos páginas que reservé y etiqueté hoy (Asymmetric y Rogue Women's Fund): 3 personas
cada una, con las 6 recuperadas y 2 falsos positivos (`who think`, `rogue venture fellows`, que son un
eslogan y un programa). La primera etiqueta que escribí para esas dos páginas decía "0 personas" y
estaba mal: las leí de nuevo y tienen su sección de equipo. Queda anotado porque es el error de
etiquetado que hay que evitar.

Filas sin cargo: reserved3+4 pasan de 24 de 64 a 22 de 66 (33 %); reservado del 16 de 57 a 63 de 164
(38 %); reserved2 igual.

Quedan 4 faltantes en las páginas nuevas: Run Ventures 2 (nombre, línea vacía, cargo, pero en bloques
separados) y uno en Penny Jar y otro en Wilbe.

## 2026-12-18 (tarde) — los 4 faltantes que quedan: dos intentos, los dos revertidos

Los 4 faltantes de las páginas nuevas: Run Ventures 2 (`Adam Eliason` / `Controller`, `Scott Petty` /
`Senior Advisor`) y uno en Penny Jar y otro en Wilbe.

Intento 1 — **filtrar los bloques vacíos** antes de emparejar nombre y cargo (una línea en blanco entre
los dos no debería romper el par). No movió ningún número: el par no se armaba por el bloque vacío.

Intento 2 — **usar el vocabulario ampliado al emparejar bloques** (`_role_ok_pair` en
`_merge_name_role_blocks`) para que `Controller` y `Senior Advisor` se aceptaran como cargo. Resultado:
páginas nuevas 65 % / 91 % → 62 % / 89 %, y los falsos positivos de la tabla de asesores de Scout
volvieron de 1 a 4. Revertido.

Causa real de esos dos casos: `Controller` y `Senior Advisor` no están en `ROLE_WORDS`, y la única vía
para aceptarlos sin ensuciar las tablas de asesores es distinguir el bloque de una tarjeta del bloque de
una tabla. Eso es trabajo de otra sesión, no un cambio de una línea.

Estado tras revertir: sin cambios respecto de `d478276`. Páginas nuevas 65 % / 91 % (43/23/4);
reserved5 75 % / 100 %; eval7 83 % / 75 %; eval9 77 % / 63 %.

## 2026-12-19 — el vocabulario de cargos, esta vez bien

El intento del 18 falló porque se cambió el emparejamiento de bloques (`_role_ok_pair` en
`_merge_name_role_blocks`), no el vocabulario. Esta vez se agregan los títulos que faltaban
directamente a `ROLE_WORDS` (`controller`, `bookkeeper`, `chief of staff`, `special advisor`,
`senior advisor`, `legal counsel`, `executive assistant`, `marketing`, `financial accountant`), sin
tocar el emparejamiento.

| conjunto | antes | después |
| --- | --- | --- |
| reserved3+4 (8 páginas, 47 personas) | 65 % / 91 % (43/23/4) | 67 % / 98 % (46/23/1) |
| reservado del 16 (29 páginas, 163 personas) | 63 % / 61 % (99/57/64) | 65 % / 66 % (107/58/56) |
| reserved2 (6 páginas) | 83 % / 29 % | 88 % / 29 % |
| reserved5 (2 páginas, 6 personas) | 75 % / 100 % | 75 % / 100 % |
| sintético eval7 | 83 % / 75 % (235/47) | 87 % / 79 % (249/36) |
| sintético eval9 | 77 % / 63 % (48/14) | 81 % / 68 % (52/12) |

Sube en los seis conjuntos, incluidos los dos sintéticos, sin un solo retroceso. La tabla de asesores
de Scout Ventures sigue con 1 falso positivo (antes y después), así que la guarda del 17 sigue haciendo
su trabajo.

Queda 1 faltante en las páginas nuevas (Wilbe) y los 19 sobrantes de Penny Jar, que son otro problema:
no son cargos, son personas de otras empresas en una sección que la página no rotula como externa.

Filas sin cargo: 81 de 252 en los tres conjuntos de páginas nuevas (32 %).

## 2026-12-19 (segunda pasada) — una sección externa no se reabre

Causa encontrada: la regla del 15 dic que reabre la sección de equipo cuando aparece una tarjeta de
persona (`## Arjun Sethi` sobre su cargo) también disparaba dentro de secciones externas que habían
degradado a `sub`. En Penny Jar, cada operador de "The Collective" es una tarjeta nombre/cargo, así que
la primera reabría la sección y las siguientes entraban como equipo: 19 sobrantes de una sola página.

Arreglo: la reapertura sólo ocurre si el último encabezado reconocido **no** es una sección externa
(`board`, `advisor`, `collective`, `network`, …).

| conjunto | antes | después |
| --- | --- | --- |
| reserved3+4 (8 páginas, 47 personas) | 67 % / 98 % (46/23/1) | 90 % / 98 % (46/5/1) |
| reservado del 16 (29 páginas) | 65 % / 66 % (107/58/56) | 66 % / 66 % (107/56/56) |
| reserved2 (6 páginas) | 88 % / 29 % | 88 % / 29 % |
| reserved5 (2 páginas, 6 personas) | 75 % / 100 % | 75 % / 100 % |
| sintético eval7 | 87 % / 79 % | 87 % / 79 % |
| sintético eval9 | 81 % / 68 % | 81 % / 68 % |

Penny Jar pasa de 19 falsos positivos a 1. Queda 1 faltante en las páginas nuevas (Wilbe). Filas sin
cargo: 80 de 232 (34 %).

## 2026-12-19 (cierre) — nombres de firma y nombres pegados

Dos arreglos inspirados en los errores del conjunto fresco del 19, que a partir de acá queda
**congelado como conjunto de auditoría** y no se usa para medir desempeño en páginas nuevas.

1. **Un nombre de firma nunca es persona**: se agregan `venture` (singular), `seed`, `equity` y
   `advisory` a las palabras de firma, y al final del extractor se descarta cualquier fila cuyo nombre
   tenga forma de firma, aunque la página la ponga en una tarjeta con cargo al lado. También se
   descartan los nombres que empiezan con "your/our/the/we/my".
2. **Nombres pegados** (`BillHelman`, `GarethAsten`): una sola palabra con mayúscula interna se parte
   sólo si las dos mitades tienen 3 letras o más, empiezan en mayúscula y son sólo letras. Si no,
   se deja como está: se prefiere un faltante a un sobrante inventado.

Sobre el conjunto de auditoría (12 páginas, 56 personas, etiquetas corregidas releyendo):

| medición | antes | después |
| --- | --- | --- |
| auditoría del 19 | 73 % / 82 % (41/15/9) | 83 % / 89 % (50/10/6) |
| sintético eval7 | 87 % / 79 % (249/36) | 92 % / 79 % (248/23) |
| sintético eval9 | 81 % / 68 % (52/12) | 83 % / 68 % (52/11) |

Dos etiquetas del conjunto estaban incompletas y se corrigieron releyendo: Vertica (0 → 17 personas,
tiene sección OUR TEAM) y Acre (3 → 9, la lista sigue debajo). Tercera vez en tres días que una
etiqueta escrita de apuro estaba mal; el método de etiquetado es el eslabón débil.

## 2026-12-19 — medición post-arreglo sobre conjunto nuevo

Conjunto `2026-12-19/post-real`: 22 páginas recolectadas después de los arreglos, salida del extractor
sellada antes de etiquetar, 5 páginas etiquetadas (34 personas).

**Precisión 52 % (39-64 %), recall 94 % (81-98 %).** 32 aciertos, 30 sobrantes, 2 faltantes.

Pero el número no se sostiene con esta etiqueta, y hay que decirlo: en 2 de las 5 páginas (MVP
Ventures y Midwest Growth Partners) la etiqueta quedó **incompleta**. Los 29 sobrantes de esas dos
páginas son en su mayoría personas reales impresas en la página que no alcancé a etiquetar, más dos
defectos concretos:
- `MEET John Mickelson`: la etiqueta de interfaz "MEET" pegada delante del nombre (13 de los 16 de
  Midwest).
- `Matt FriedmanGeneral Counsel`: nombre y cargo pegados cuando el cargo tiene un espacio.

Sin esas dos páginas: precisión 96 % (25 de 26), recall 94 %.

Estado del método: tercera vez en tres días que una etiqueta escrita de apuro está incompleta. El
extractor ya no es el eslabón débil; el etiquetado sí.

## 2026-12-19 (final) — prefijo MEET y cargo de dos palabras

Dos defectos concretos del conjunto post-arreglo:

1. **`MEET John Mickelson`**: la etiqueta de interfaz "MEET" quedaba pegada delante del nombre en la
   regla de nombre solo (no se filtraba ahí, sólo en la de tarjeta con enlace). Ahora se quita antes
   de decidir si el texto es un nombre.
2. **`Matt FriedmanGeneral Counsel`**: nombre y cargo pegados cuando el cargo tiene dos palabras. La
   causa era que `General Counsel` se descartaba como cargo externo ("general … of \<otra empresa\>");
   los títulos conocidos se aceptan antes de esa heurística.

| conjunto | antes | después |
| --- | --- | --- |
| post-real (5 páginas, 34 personas, etiqueta incompleta en 2) | 52 % / 94 % (32/30/2) | 62 % / 97 % (33/20/1) |
| sintético eval7 | 92 % / 79 % (248/23) | 92 % / 79 % (249/23) |
| sintético eval9 | 83 % / 68 % | 83 % / 68 % |

El 62 % sigue contaminado por la etiqueta incompleta de MVP Ventures y Midwest: sus sobrantes son
personas reales que no etiqueté. El número limpio de esas 5 páginas no está disponible hasta que la
etiqueta esté completa, y completarla es el experimento de doble etiquetado que quedó pendiente.

## 2026-12-21 — experimento de doble etiquetado: cuánto vale cada número de este repo

10 páginas del conjunto `post-real`, etiquetadas dos veces con un día de intervalo, la segunda a
ciegas (registro del intervalo en `pass1-start.txt` y `pass2-end.txt` del repo privado).

| página | pass 1 | pass 2 | comunes | sólo pass 1 | sólo pass 2 | Jaccard |
| --- | --- | --- | --- | --- | --- | --- |
| 369 | 2 | 2 | 2 | 0 | 0 | 1,00 |
| 389 | 2 | 2 | 2 | 0 | 0 | 1,00 |
| 395 | 9 | 22 | 9 | 0 | 13 | 0,41 |
| 400 | 9 | 12 | 9 | 0 | 3 | 0,75 |
| 405 | 12 | 12 | 12 | 0 | 0 | 1,00 |
| 418 | 4 | 5 | 4 | 0 | 1 | 0,80 |
| 420 | 25 | 25 | 25 | 0 | 0 | 1,00 |
| 424 | 8 | 21 | 8 | 0 | 13 | 0,38 |
| 431 | 19 | 19 | 19 | 0 | 0 | 1,00 |
| 437 | 7 | 10 | 7 | 0 | 3 | 0,70 |

- Pass 1: 97 personas. Pass 2: 130. **Ningún nombre de la pass 1 falta en la pass 2**; la pass 2
  agrega 33.
- Coincidencia global (Jaccard): **75 %**. La segunda pasada encontró **34 % más personas**.
- Efecto sobre la métrica del extractor, con la misma salida sellada:
  - contra pass 1: precisión 66 %, recall 71 % (tp 69, fp 36, fn 28)
  - contra pass 2: precisión **82 %**, recall **66 %** (tp 86, fp 19, fn 44)

**Esto es el resultado más importante del repo**: la etiqueta mueve la precisión 16 puntos y el recall
5. Cualquier mejora de 1 a 6 puntos que se haya reportado antes está por debajo del error del
instrumento. El error va en una dirección clara: la primera pasada fue incompleta, no inventó gente
(0 nombres sólo en pass 1), así que la precisión medida contra una etiqueta de una sola pasada está
**subestimada** y el recall **sobreestimado**.

Las páginas donde las dos pasadas coinciden son las que tienen el roster como lista limpia de enlaces
(420, 431, 405, 369, 389); las que difieren son las que lo tienen partido en encabezados y líneas
sueltas (395, 424, 437, 400, 418).

## 2026-12-21 — comparación con IA: intentada, no completada (bloqueo del proveedor de la página)

Objetivo: correr el camino con IA (SubQ Savant 1.4, el mismo `extract_page` del repo) sobre las mismas
10 páginas frescas etiquetadas, para tener precisión y recall con IA medidos contra la misma etiqueta.

Estado: **no se completó y no se va a reintentar**. El sitio de la primera página de la corrida
(advancitcapital.com) contestó HTTP 403 con el desafío de Cloudflare ("Just a moment...") en cuatro
intentos. Un 403 repetido de Cloudflare es un bloqueo del sitio: reintentar, cambiar de IP, de
user-agent o de cadencia es exactamente lo que lo convierte en un bloqueo más largo, así que se paró.

Lo que sí corrió, sobre el texto ya guardado (sin volver a pedirle nada a los sitios):

| página | firm | personas que devolvió la IA |
| --- | --- | --- |
| 369 | Creative Ventures | 2 |
| 389 | Zelkova Ventures | 2 |
| 395 | MVP Ventures | 22 |

Quedaron sin correr 7 de las 10 páginas etiquetadas (400, 405, 418, 420, 424, 431, 437) y la página 360.

Gasto: 3.334 tokens de entrada y 7.022 de salida en total (incluye cuatro llamadas de diagnóstico de
menos de 100 tokens). A los precios publicados de SubQ (0,10 y 0,50 por millón) son **US$0,0038**, menos
de medio centavo. Los tokens son exactos, del campo `usage` de la API; el cargo real solo se ve en la
consola de SubQ, que no tiene API de facturación.

No se calculó precisión ni recall con IA: con 3 de 10 páginas el número no dice nada y presentarlo
como comparación sería peor que no tenerlo.
