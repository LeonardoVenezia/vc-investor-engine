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
