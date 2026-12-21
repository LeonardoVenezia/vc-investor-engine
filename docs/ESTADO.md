# Estado del extractor de equipos (19 dic 2026)

Resumen para quien retome el proyecto. El recorrido completo, con cada medición y cada intento
revertido, está en `eval-history.md`; acá va lo que hay que saber antes de tocar nada.

## Qué hace hoy

Lee el texto pruned de la página de un fondo y devuelve las personas del equipo con su cargo cuando
la página lo imprime, más la cita exacta que lo prueba. Reglas estructurales, sin excepciones por
sitio. Camino sin IA ni llamadas a modelos.

## Números, con su error

| conjunto | qué mide | precisión | recall |
| --- | --- | --- | --- |
| páginas frescas del 19 (`post-real`, 5 páginas, 34 personas) | desempeño en páginas que no se usaron para ajustar | 62 % (49-74 %) | 97 % (85-99 %) |
| mismas páginas sin las 2 de etiqueta incompleta | ídem | 96 % (25 de 26) | 94 % |
| conjunto de auditoría (`fresh-real`, 12 páginas, 56 personas) | páginas que ya se usaron para encontrar defectos | 83 % (72-91 %) | 89 % (79-95 %) |
| sintético eval7 | regresión | 92 % | 79 % |
| sintético eval9 | regresión | 83 % | 68 % |

**El número que vale es el de páginas frescas, y hoy está contaminado por la etiqueta**: en 2 de las 5
páginas el revisor (yo) no etiquetó a todo el personal, así que sus "sobrantes" son en su mayoría
personas reales. El 52 % que se reportó el 19 antes de corregir dos defectos tampoco es el número del
proyecto: está explicado en `eval-history.md` y no hay que citarlo como desempeño.

## Cuánto valen estos números: el error del instrumento

Experimento del 21 dic: 10 páginas etiquetadas dos veces con un día de intervalo, la segunda a ciegas.
Resultado: la segunda pasada encontró **34 % más personas**, ningún nombre de la primera faltaba, y la
métrica del extractor se movió **16 puntos de precisión y 5 de recall** según contra cuál etiqueta se
mida (66 %/71 % contra la primera, 82 %/66 % contra la segunda).

Consecuencia: cualquier diferencia de 1 a 6 puntos entre versiones del extractor, como las que se
reportaron en este repo, está **por debajo del error del instrumento**. Los números de arriba sirven
para comparar órdenes de magnitud, no para decidir entre dos variantes parecidas.

## El eslabón débil es el etiquetado, no el extractor

Tres veces en tres días una etiqueta escrita de una sola pasada quedó incompleta o directamente mal
(Vertica: 0 cuando tenía 17 personas; Acre: 3 cuando tenía 9; MVP y Midwest: etiqueta incompleta). El
experimento en curso mide cuánto: 10 páginas etiquetadas dos veces, con un día de intervalo entre
pasadas, y se reporta el desvío entre las dos etiquetas. Hasta tenerlo, cualquier número de este repo
tiene un error de etiqueta que no está cuantificado.

## Filas sin cargo

Las filas pueden venir sin cargo, marcadas con `role: None` y `role_missing: True`. Es a propósito: no
se hereda el cargo de la fila de arriba ni se adivina. En los conjuntos de páginas nuevas ronda el
30-35 % de las filas. **Si alguien filtra el CSV por cargo, esas filas no aparecen.**

## Defectos abiertos, medidos

- Nombres de firma leídos como persona: en buena medida resuelto el 19 (filtro final), quedan casos.
- Nombres pegados (`BillHelman`): resuelto para mayúscula interna con dos mitades plausibles.
- Cargo de dos palabras pegado (`Matt FriedmanGeneral Counsel`): resuelto.
- Etiqueta de interfaz pegada (`MEET John Mickelson`): resuelto.
- Páginas con el roster entero en una línea larga (Slauson, Iolar, Galen): **sin resolver**, y es un
  problema de la captura más que del extractor.
- Un CEO de portafolio no entra al equipo desde el 17 (Max Ventures: 9 → 0), y las secciones de
  asesores, consejo y redes externas se excluyen desde el 17 y el 19.

## Cambios mergeados (PR #1 a #10)

Cada uno con su tabla de antes/después en `eval-history.md`. En orden: pares nombre/cargo en bloques
contiguos; fundador de portafolio fuera del equipo; secciones de consejo ganan sobre equipo; dos
nombres por línea con cargo compartido; secciones externas y nombre sin cargo bajo sección de equipo;
cargo desde la biografía sólo si está explícito; credenciales académicas fuera del nombre; `at
<empresa>`; `View Bio`; línea en blanco; vocabulario de cargos ampliado; una sección externa no se
reabre; nombre de firma nunca es persona; nombres pegados; `MEET` y cargos de dos palabras.

## Reglas de trabajo que quedaron

1. Reservar el conjunto **antes** de tocar código; no medir dos veces sobre el mismo conjunto.
2. Sellar la salida del extractor antes de etiquetar.
3. Preferir un faltante a un sobrante inventado, y una fila sin cargo a un cargo adivinado.
4. Si una regla necesita una excepción por sitio, no entra.
5. Todo intento revertido se documenta con su número.
