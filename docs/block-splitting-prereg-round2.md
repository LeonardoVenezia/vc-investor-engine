# Pre-registro ronda 2: lo que quedó del corte de bloques (13 dic 2026, noche)

Escrito **antes de tocar código**, después de que la ronda 1 no cumpliera su criterio (44% en las
nueve páginas contra 50% pedido). eval7 sigue siendo desarrollo y regresión; **eval8 no se toca**.

## Causas que ataco, en orden de personas afectadas

1. **Nombre y cargo pegados sin frontera de mayúscula** ("Anishkumar SSAssociate"): 12 personas en
   748. Se resuelve solo en líneas que terminan en el link de la persona, que es donde aparece.
2. **Encabezados largos que apagan la sección** (1824, 2108, 2193, 529): 31 personas. Un encabezado
   que es una frase entera ("## Since the start of Point Nine almost 15 years ago…") es prosa, no
   un corte de sección; los cortes reales son títulos cortos ("Portfolio Companies").
3. **Cargo arriba del nombre dentro del mismo bloque** (2554): 5 personas. Hoy se pierde porque
   entre el cargo y el nombre hay una línea de decoración ("##").
4. **Variantes de cargo con credenciales** (1399, 1310): 78 omisiones. Se ataca al final, sólo si
   las tres anteriores no alcanzan.

## Criterio (mismo objetivo que la ronda 1, sin renegociarlo)

1. Recall de personas en las nueve páginas que daban cero: **≥ 50%**.
2. Recall global en eval7: **≥ 65%**.
3. Precisión global en eval7: **≥ 82%** (la de hoy) y fugas de atribución **= 0**.
4. `dev`, `eval`, eval2..eval6 **sin retroceso**.

Si se cumplen los cuatro, se etiqueta eval8 y se puntúa una sola vez. Si no, se reporta el número y
no se toca eval8.

## Resultado ronda 2 (mismo día)

| criterio | objetivo | medido | ¿cumple? |
|---|---|---|---|
| recall en las nueve páginas que daban cero | ≥50% | **44%** (65 de 148) | **no** |
| recall global eval7 | ≥65% | **59%** | **no** |
| precisión eval7 | ≥82% | **83%** | sí |
| fugas de atribución | 0 | 0 | sí |
| dev / eval / eval2..eval6 | sin retroceso | todos iguales (dev 100/100, eval 100/100, eval2 88%, eval3-6 100%) | sí |

eval7 pasó de 82%/57% a **83%/59%**. **eval8 sigue sin puntuar.**

### Qué se agregó y qué no alcanzó

- Se agregó: corte por palabra de cargo dentro de líneas con link de persona (`ROLE_INLINE`), para
  nombres con cargo pegado sin frontera de mayúscula ("Anishkumar SSAssociate"); un encabezado que
  es una frase entera cuenta como prosa y no corta la sección; y el cargo arriba del nombre ya
  salta las líneas de decoración ("##") entre los dos.
- No alcanzó porque la causa de fondo de `748` no era el corte de la línea: **la línea suelta se
  extrae bien, pero en la página entera ese bloque queda suprimido** (sección/interacción con el
  detector de columnas). Es el próximo punto a mirar, con `1824`, `2108`, `2193`, `529` y `2554`,
  que siguen en cero.
- `1310` mejoró a 42/76 y `1399` a 93/129; las omisiones que quedan son variantes de cargo con
  credenciales ("Sandy Mong, MD Partner").

## Cierre: criterio cumplido, y eval8 puntuado una sola vez

Con las reglas de la ronda 2 más las tres generales del cierre (encabezado-frase que no corta la
sección, cargo arriba del nombre en el bloque siguiente, coma dentro del cargo):

| criterio | objetivo | medido | ¿cumple? |
|---|---|---|---|
| recall en las nueve páginas que daban cero | ≥50% | **72%** (106 de 148) | sí |
| recall global eval7 | ≥65% | **72%** | sí |
| precisión eval7 | ≥82% | **86%** | sí |
| fugas de atribución eval7 | 0 | **0** | sí |
| dev / eval / eval2..eval6 | sin retroceso | todos iguales | sí |

**eval8 (5 páginas reales, holdout, una sola lectura):** precisión **71%**, recall **54%**
(25 tp, 10 fp, 21 fn), cargos 25/25, evidencia 27/35, y **6 fugas de atribución**: los nombres del
Mentor Network de Outlander entraron como equipo del fondo. eval8 queda quemado.

La diferencia entre dev (86%/72%) y eval8 (71%/54%) es el dato importante: el arreglo generaliza
en parte, y lo que no generaliza son los asesores externos listados dentro de la sección de equipo.
Ese es el próximo trabajo.
