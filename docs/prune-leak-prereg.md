# Preregistro — tres defectos que dejaban al modelo sin ver el equipo (14 dic 2026)

Escrito antes de volver a medir precisión/recall con la ruta IA. Los tres defectos se verificaron
mecánicamente sobre páginas reales, sin llamadas al modelo (coste 0 tokens).

## Lo que se midió y cómo

Para cada firma se bajó la página, se podó y se contó cuántos de los nombres que el camino
heurístico había encontrado en esa misma firma aparecen en el texto que **se le manda al modelo**.

| firma | antes | después |
| --- | --- | --- |
| 229 sofinnovapartners.com | 0 de 78 (se pedía la portada) | 78 de 78 (página /team) |
| 8 team8.vc | 12 de 31 (se pedía la portada) | 31 de 31 (página /team/) |
| 307 kayyakventures.com | 0 de 11 (texto podado 234.148 chars, casi todo CSS/JS) | 11 de 11 (podado 17.425) |

## Defecto 1 — script y style sobrevivían dentro de un bloque en búfer o una celda

`prune.py`: `handle_data` revisaba `_cell` y `_buf` **antes** que la supresión, así que el texto de
`<script>`/`<style>` dentro de un bloque con clase filtrada o de un `<td>` se guardaba. Una portada
de Squarespace salió con 234.148 caracteres, de los cuales ~93% era CSS y JS (`@media` 527 veces).
Arreglo: contador `_drop` que se incrementa en `starttag` de `DROP_TAGS` y corta `handle_data` antes
que nada. `PRUNE_VERSION` sube a 3.

## Defecto 2 — la selección de página puntuaba la URL entera, no el path

`ai_scrape.candidates` buscaba palabras de equipo en `url.lower()`, así que "partners" o "team"
dentro del **dominio** (sofinnovapartners.com, team8.vc, a4partners.vc) hacían que la portada
empatara con la página de equipo y ganara por orden de fila. 6 de las 194 firmas pidieron la portada
teniendo la página de equipo guardada; 5 quedaron vacías, con 133 personas en el legado.
Arreglo: puntuar por `urlparse(url).path`, desempate por path más profundo.

## Defecto 3 — corte ciego a 60.000 caracteres

`extract.py` mandaba `text[:60000]`. Con el defecto 1 el bloque del equipo quedaba más allá del
carácter 221.000. Arreglo: `select_text` reserva 20.000 de cabeza y agrega ventanas de 12.000 desde
cada encabezado de equipo, y rellena el resto para no mandar nunca menos texto que antes.

## Lo que esto NO prueba

No hay medición nueva de precisión ni de recall. Lo verificado es que el equipo está en el texto
que recibe el modelo, no que el modelo lo extraiga bien. Para eso hace falta una lectura sobre un
conjunto reservado nuevo: eval9 ya está quemado para la ruta IA y eval7 también (desarrollo).
Criterio, a fijar antes de esa lectura: precisión y recall sobre las personas del conjunto, con la
misma vara del contrato de evidencia; y se registra acá antes de correr.

## Efecto sobre la corrida larga

`ai_scrape` ahora guarda por firma `pruned_chars` y `text_chars` (lo que realmente vio el modelo) y
`--save-text-dir` deja el texto podado en disco. Así, la frecuencia de estos tres defectos se mide
en la corrida misma, sin volver a recolectar.
