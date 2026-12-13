# Pre-registro: arreglo del corte de bloques (13 dic 2026, noche)

Escrito **antes de tocar código**, como pidió main. eval7 ya está quemado y se usa como material de
desarrollo y como regresión; **eval8 (las 25 páginas guardadas sin etiquetar) no se mira hasta
cerrar el arreglo**.

## Qué está fallando (diagnóstico con las páginas reales de eval7)

1. **Bloques de una línea.** En páginas reales, el texto pruned llega con un salto de bloque por
   cada elemento: "## Seán Sebastian" es un bloque y "Partner" es otro. La regla de emparejamiento
   exige nombre y cargo **en el mismo bloque**, así que nunca se forma la pareja. Los bloques de
   `530` son 21, casi todos de una línea; los de `1589`, 41.
2. **Un encabezado que es una persona apaga la sección.** En `extract()`, si el primer bloque
   empieza con un encabezado que es un nombre y su cargo está en el bloque siguiente, la
   comprobación `len(block) > 1` falla, el encabezado se toma como "sección desconocida" y la
   sección pasa a `SUB_SECTION`: **todo lo que sigue se descarta**. Por eso 9 de 15 páginas dan
   cero personas.
3. Casos como `748` traen además nombre y cargo pegados en una línea
   ("LinkedInAshok RampalliChief of Staff / Analyst").

## Qué espero que cambie

- Las **nueve páginas que hoy dan cero** (1310, 2193, 1824, 1589, 748, 442, 2554, 530, 2108) pasan
  de 0 a una parte sustancial de sus personas etiquetadas.
- En eval7 (regresión, no objetivo): recall **29% → 55% o más**, precisión **no por debajo de 65%**,
  fugas de atribución **siguen en 0**.
- `dev`, `eval`, eval3, eval4, eval5 y eval6 **sin retroceso**. eval2 no se toca.

## Criterio para decir que mejoró

1. Recall de personas en las nueve páginas que hoy dan cero **≥ 50%** de sus etiquetas.
2. Precisión global en eval7 **≥ 65%** (la de hoy) y fugas de atribución **= 0**.
3. Ningún set de desarrollo o reservado retrocede.
4. Las reglas nuevas son estructurales (granularidad de bloque, encabezado-nombre, nombre y cargo
   pegados), **no por sitio**. Si hiciera falta una excepción por layout, se cuenta y se reporta.

Cumplido eso, se etiqueta eval8 a mano y se puntúa **una sola vez**, reportando los dos números
juntos (desarrollo y eval8).
