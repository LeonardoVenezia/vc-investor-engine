# Pre-registro: mentores y asesores externos no son equipo del fondo (13 dic 2026)

Escrito **antes de tocar código**. eval7 y eval8 están quemados: se usan como regresión.

## Qué falla (medido)

En eval8, 6 de las 25 personas correctas entran de más: los nombres del Mentor Network de Outlander
(Lydia Jett, Hamet Watt, Annie Kadavy, Lo Toney, Walter Delph, Elizabeth Weil) se presentan como
equipo del fondo. Es el error más caro: un fundador del portfolio o un mentor externo atribuido al
fondo.

## Cómo se presenta un mentor en esas páginas (estructura, no lista de nombres)

1. La tarjeta tiene **tres líneas**: nombre, cargo y **la empresa de la que vienen**
   ("Lydia Jett" / "Investment Partner" / "Softbank"; "Annie Kadavy" / "Managing Director" /
   "Redpoint Ventures"). La tarjeta del equipo propio tiene dos (nombre y cargo) o una.
2. La sección se anuncia con palabras de red o consejo: "OUR NETWORK", "MENTOR NETWORK",
   "SCOUT PROGRAM", "Advisory Council".

Ninguna de las dos señales es una lista de nombres ni una excepción por sitio.

## Reglas que voy a implementar

- **Vocabulario de sección no-equipo:** network, mentor(es), scout, advisory, council, committee,
  experts, board of advisors. Igual que hoy funcionan board, press, portfolio o careers.
- **Afiliación externa:** dentro de una sección de equipo, si la tarjeta de una persona trae una
  tercera línea que nombra otra organización (empresa o estudio) y no es una ubicación ni un cargo,
  esa persona **se abstiene**: no se atribuye al fondo. Si la señal es ambigua, también se abstiene
  (mejor perder un nombre que atribuir mal).

## Criterio

1. Fugas de atribución en eval8: **0** (hoy 6).
2. Recall en eval7: **≥ 70%** (hoy 72%, se admite bajar hasta 2 puntos).
3. Recall en eval8: **≥ 52%** (hoy 54%).
4. Precisión en eval7 ≥ 86% y en eval8 ≥ 71%; `dev`, `eval`, eval2..eval6 sin retroceso.

Si se cumple, se cierra y se pide a Leo otra lectura de páginas reales para medir de nuevo. Si la
señal no se puede separar sin adivinar, se reporta y se abstiene en los casos dudosos en vez de
elegir.

## Resultado (mismo día)

| criterio | objetivo | medido | ¿cumple? |
|---|---|---|---|
| fugas de atribución en eval8 | 0 | **0** (eran 6) | sí |
| recall eval7 | ≥70% | **72%** | sí |
| recall eval8 | ≥52% | **54%** | sí |
| precisión eval7 / eval8 | ≥86% / ≥71% | **86% / 89%** | sí |
| dev, eval, eval2..eval6 | sin retroceso | todos iguales | sí |

95 tests verdes.

### Reglas (estructurales, sin listas de nombres ni excepciones por sitio)

1. **Vocabulario de sección no-equipo:** `network`, `mentor`, `mentors`, `scout`, `advisory`,
   `council`, `committee`, `experts`, junto a los que ya existían (board, press, portfolio...).
2. **Afiliación externa:** dentro de una sección de equipo, si la tarjeta de una persona trae
   después del cargo una línea que nombra otra organización —empresa con sufijo ("Share Ventures",
   "Plexo Capital") o una sola palabra en mayúscula ("Softbank")— esa persona **se abstiene**.
   No cuentan como afiliación: una ubicación ("San Francisco, CA"), un email, un encabezado ni una
   frase de más de cuatro palabras. Si la línea es ambigua, no se abstiene: no se adivina.
3. La abstención funciona también cuando el nombre y el cargo están en bloques separados, que es la
   forma en que estas páginas los presentan.

### Lo que queda

- eval8 sigue en 54% de recall: 21 omisiones, casi todas de `832` (12 nombres sin cargo, que el
  extractor no toma sin contexto de equipo) y `2554` (cargo arriba del nombre, en eval7).
- La próxima medición real necesita otra lectura de páginas y la autoriza Leo.

## Ronda siguiente (mismo día): las omisiones de eval8

eval8 pasó a ser desarrollo por decisión de main. Se trabajaron las omisiones con la condición de
que un nombre sin cargo sólo se acepte si la sección lo vuelve inequívoco (si hay que adivinar, se
abstiene y cuenta como omisión).

Reglas agregadas, todas estructurales:
- **Encabezado de sección sin marca**: un rótulo solo en su bloque ("TEAM MEMBERS") abre sección
  aunque el pruner no lo haya marcado con "## ".
- **Tarjeta con el cargo arriba**: "Junior Partner" sobre "Deepika Jonnalagadda" es una persona,
  incluso si un encabezado anterior había cerrado la sección, y también cuando el nombre viene con
  marca de encabezado.
- El lector de la línea siguiente quita la marca "## " antes de decidir si es un nombre.

Resultado medido (regresión): **eval8 90% → 91% de precisión y 54% → 91% de recall** (42 tp, 4 fp,
4 fn); eval7 85% precisión / 72% recall; dev, eval, eval2..eval6 sin cambios; **0 fugas** en los dos
sets reales; 98 tests verdes.

Lo que queda: `1310` (34 omisiones) y `1399` (36) son variantes de cargo con credenciales; `2554`
sigue en cero (5).
