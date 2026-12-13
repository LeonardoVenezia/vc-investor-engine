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

## Resultado (mismo día, al cerrar)

| criterio | objetivo | medido | ¿cumple? |
|---|---|---|---|
| recall en las nueve páginas que daban cero | ≥ 50% | **44%** (65 de 148) | **no** |
| precisión global eval7 | ≥ 65% | **82%** | sí |
| fugas de atribución en eval7 | 0 | **0** | sí |
| dev / eval / eval2..eval6 sin retroceso | sin cambios | dev 100/100, eval 100/100, eval2 88%, eval3-6 100% | sí |

Recall global en eval7: **29% → 57%** (tp 90 → 178), precisión **65% → 82%**, sobre las mismas 15
páginas y las mismas 314 etiquetas. 90 tests verdes.

**Como el criterio de las nueve páginas no se cumplió, eval8 NO se puntúa**: queda intacto.

### Reglas agregadas (todas estructurales, ninguna por sitio)

1. Un nombre en un bloque y su cargo en el bloque siguiente se leen juntos (las páginas reales ponen
   cada elemento en su propio bloque).
2. La cita de evidencia se verifica línea por línea, porque una pareja puede cruzar dos bloques.
3. "Nombre Cargo <https://.../persona>" en una línea: el link marca la tarjeta y el texto de
   adelante es nombre + cargo.
4. "LinkedIn" pegado al nombre y el cargo pegado al nombre: se separan en la frontera de mayúscula.
5. Un encabezado vacío ("##") es decoración, no corta la sección.
6. Un encabezado corto y no-empresa dentro de la sección de equipo ("Filter", "Our Crew") no la
   termina, pero en ese estado solo cuentan parejas nombre+cargo, nunca un nombre suelto.
7. Palabras de sufijo de empresa ("Robotics", "Labs", "Technologies"...) no son apellidos.

### Qué sigue sin resolverse (medido)

- `748` (12 personas): el cargo viene pegado al nombre sin frontera de mayúscula
  ("Anishkumar SSAssociate"). Probé cortar por palabra de cargo y empeoró todo (79%/54%), así que
  lo revertí.
- `1824` (14): un encabezado largo de la página corta la sección antes del equipo.
- `2554` (5): cargo arriba del nombre, no abajo.
- `2108` (2), `2193` (14 de 17), `529` (3): el equipo aparece después de encabezados que hoy
  apagan la sección.
- `1399` (44 fn) y `1310` (34 fn): faltan variantes de cargo y nombres con credenciales.
