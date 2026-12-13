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
