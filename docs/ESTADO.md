# Estado del extractor de equipos (19 dic 2026)

Resumen para quien retome el proyecto. El recorrido completo, con cada medición y cada intento
revertido, está en `eval-history.md`; acá va lo que hay que saber antes de tocar nada.

## Qué hace hoy

Lee el texto pruned de la página de un fondo y devuelve las personas del equipo con su cargo cuando
la página lo imprime, más la cita exacta que lo prueba. Reglas estructurales, sin excepciones por
sitio. Camino sin IA ni llamadas a modelos.

## El número del proyecto

**Precisión 82 %, recall 66 %**, medido sobre 10 páginas frescas (no usadas para ajustar nada), con la
salida del extractor sellada antes de etiquetar y etiqueta completa en dos pasadas a ciegas
(130 personas). Intervalo de confianza al 95 %: precisión 73-88 %, recall 58-74 %.

Al lado va el error del instrumento medido en el mismo conjunto: **16 puntos de precisión y 5 de
recall** es lo que se mueve la métrica según contra cuál de las dos pasadas se compare. O sea: 82/66
significa "ocho de cada diez filas son buenas y dos de cada tres personas están", con un margen que no
permite distinguir 82 de 76.

## Los otros conjuntos, para contexto

| conjunto | qué mide | precisión | recall |
| --- | --- | --- | --- |
| páginas frescas del 19 (`post-real`, 5 páginas, 34 personas) | desempeño en páginas que no se usaron para ajustar, etiqueta de una sola pasada e incompleta en 2 páginas | 62 % (49-74 %) | 97 % (85-99 %) |
| las mismas sin las 2 páginas de etiqueta incompleta (26 personas) | ídem, etiqueta completa | 96 % (25 de 26) | 94 % |
| conjunto de auditoría (`fresh-real`, 12 páginas, 56 personas) | páginas que ya se usaron para encontrar defectos | 83 % (72-91 %) | 89 % (79-95 %) |
| sintético eval7 | regresión | 92 % | 79 % |
| sintético eval9 | regresión | 83 % | 68 % |

El **52 %** que se reportó el 19 sobre las 5 páginas frescas, antes de corregir dos defectos concretos
(prefijo `MEET` y cargo pegado `Matt FriedmanGeneral Counsel`), **no es el número del proyecto**: mide
una versión del extractor que ya no existe. Se deja escrito porque está en el historial de mensajes y
alguien lo va a encontrar; corregidos los dos defectos, esas mismas páginas dieron 62 % / 97 %, y
sacando las 2 de etiqueta incompleta, **96 % / 94 %**. Ese 96/94 tampoco es el número: es sobre 26
personas de 3 páginas, con etiqueta de una sola pasada, elegidas después de ver los resultados. El
número es 82/66 con su desvío, y el desvío es más grande que la diferencia entre 52 y 96.

## Cuánto valen estos números: el error del instrumento

Experimento del 21 dic: 10 páginas etiquetadas dos veces con un día de intervalo, la segunda a ciegas.
Resultado: la segunda pasada encontró **34 % más personas**, ningún nombre de la primera faltaba, y la
métrica del extractor se movió **16 puntos de precisión y 5 de recall** según contra cuál etiqueta se
mida (66 %/71 % contra la primera, 82 %/66 % contra la segunda).

Consecuencia: cualquier diferencia de 1 a 6 puntos entre versiones del extractor, como las que se
reportaron en este repo, está **por debajo del error del instrumento**. Los números de arriba sirven
para comparar órdenes de magnitud, no para decidir entre dos variantes parecidas.

## Con IA: sin número todavía

El 21 se intentó correr el camino con IA sobre las mismas 10 páginas frescas para comparar contra la
misma etiqueta. Se cortó: el sitio de la primera página bloquea con Cloudflare (403 en cuatro
intentos) y forzarlo no es una opción. Corrieron 3 de las 10 páginas (2, 2 y 22 personas). Gasto:
US$0,0038. Sin número de precisión ni recall con IA: con 3 páginas no dice nada. Ver `eval-history.md`.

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
