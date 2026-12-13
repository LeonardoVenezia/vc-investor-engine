# Pre-registro: las cuatro formas que fallaron en eval9 (13 dic 2026)

Escrito **antes de tocar código**. eval7 y eval8 son desarrollo (se ajusta contra ellos). **eval9
queda como registro**: no se usa para afinar por página y no se vuelve a presentar como holdout
nuevo; se lee sólo como regresión, y así se va a reportar.

## Las formas (medidas en eval9, generalizadas)

1. **Encabezado con "Nombre - Cargo"** (`14`): la línea es un encabezado y además trae nombre y
   cargo separados por guion; hoy se descarta entera.
2. **Nombre como encabezado con el cargo en la línea de abajo y un link de LinkedIn después**
   (`2181`): la tarjeta tiene tres líneas y el link no debe romper la pareja.
3. **Cargo pegado delante del nombre** (`2585`: "PartnerDavid Waxman"): el cargo va primero y el
   nombre pegado, sin espacio.
4. **Listas largas con el cargo en la línea siguiente** (`2318`): muchas personas seguidas, cada
   una con su cargo debajo, sin encabezado entre medio que corte la sección.

## Criterio (medido sobre desarrollo, eval9 sólo como regresión)

1. `eval7` recall **≥ 72%** y `eval8` recall **≥ 91%** (no perder).
2. Precisión `eval7` **≥ 85%** y `eval8` **≥ 91%**; fugas de atribución **0** en los dos.
3. `dev`, `eval`, eval2..eval6 **sin retroceso**.
4. En eval9 (regresión, no objetivo) se reporta el número que salga; si sube, bien, y si no, queda
   igual: no se ajusta contra él.

Sin excepciones por sitio: las cuatro reglas son de forma, no de dominio.

## Resultado del primer intento: no alcanzó, y se revirtió

Implementé dos de las cuatro formas (encabezado "Nombre - Cargo" y cargo pegado delante del
nombre). En aislamiento funcionan, pero en las páginas reales no cambian el resultado: eval9 quedó
igual en recall (46%) y la precisión bajó de 81% a 78%. El código se **revirtió** al estado
anterior (`eval7` 85%/72%, `eval8` 91%/91%, `eval9` 81%/46%, 98 tests).

Motivo medido: en `14` la línea se descarta más arriba (la sección no llega como equipo cuando el
encabezado trae guion), y en `2585` el cargo pegado delante convive con el nombre en el mismo token,
así que la regla de línea no alcanza sin tocar cómo se parte el bloque. Es el mismo tipo de problema
que ya resolvimos una vez: hay que arreglar el corte, no la línea.

Queda pendiente para la próxima sesión: forma 1 y 3 por la vía del bloque, forma 2 (`2181`) y forma
4 (`2318`). eval9 no se vuelve a puntuar como nuevo; se reporta como regresión.
