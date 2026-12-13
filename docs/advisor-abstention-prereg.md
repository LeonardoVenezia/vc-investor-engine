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
