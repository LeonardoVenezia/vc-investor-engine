# Experimento preparado: camino con IA sobre las 10 páginas de eval9

**Preparado, no corrido.** El gasto lo decide Leo; este documento dice qué se mediría, cómo y
cuánto costaría aproximadamente.

## Qué se mide

El mismo bench, las mismas 10 páginas y **las mismas etiquetas** de eval9 (76 personas), para que el
número sea comparable con el heurístico:

- `bench_extract.py --model --api-key-file <archivo> --folder eval9 --provider subq`
- Métricas idénticas: precisión y recall de nombres, cargos correctos, emails, evidencia
  verificada, fugas de atribución.
- Línea base a batir: **precisión 81%, recall 46%** (heurístico, eval9, primera lectura).

Advertencia de método: eval9 ya está quemado como holdout. Si se corre el camino con IA sobre él, el
resultado se compara contra el heurístico **en el mismo conjunto**, y no sirve como estimación
fuera de muestra para el modelo. Para eso haría falta otra lectura.

## Cómo

- **Una página por llamada** (el bench ya lo hace así), texto pruned de cada página, no HTML.
- **Prompt:** el de `src/vc_engine/extract.py` (`build_prompt`), que pide `name`, `role`, `email` y
  `evidence` (la línea textual que respalda la persona), temperatura 0, salida JSON estricta, con
  un reintento de reparación si el JSON no valida.
- **Filtro posterior:** `keep_evidenced`, el mismo del heurístico, que descarta toda persona cuya
  cita no aparezca en el texto de la página. Así la comparación mide extracción, no indulgencia.
- **Modelo:** SubQ Savant 1.4 (proveedor ya aprobado para extracción). No se ejecuta nada sin
  `--api-key-file` explícito; el harness se niega sin eso.

## Cuánto costaría (estimación, no medición)

- Texto de las 10 páginas: **44.575 caracteres** en total.
- Con una proporción declarada de ~4 caracteres por token, eso son **~11.100 tokens de entrada**
  por corrida completa, más el prompt de sistema (~1.200 tokens) repetido 10 veces (~12.000) y la
  salida (unas 76 personas con cita, del orden de 3.000 tokens).
- Total del orden de **~26.000 tokens** por corrida. **Esto es una estimación por caracteres, no
  una medición de tokens ni de costo**: el número real sólo lo da la respuesta del proveedor.
- Con la ventana gratuita de Savant 1.4 documentada hoy, la corrida probablemente entra sin cargo;
  si la ventana se cerró, el costo se calcula con la tarifa del proveedor y se informa antes de
  correr. El consumo real se lee en la consola del proveedor, no acá.

## Qué decidiría el resultado

- Si el camino con IA supera claramente el 46% de recall manteniendo precisión y sin fugas, la
  última milla se resuelve con modelo y el heurístico queda como filtro y respaldo barato.
- Si no lo supera, el problema no es el extractor sino la calidad del texto pruned que recibe, y el
  trabajo pasa a `prune.py`.
- En cualquiera de los dos casos se reporta con el mismo formato: medido vs estimado, y qué no
  prueba el número.

## Primera corrida (13 dic, autorizada por Leo): resultado y lo que destapó

- **Medido:** 10 páginas de eval9, SubQ Savant 1.4, una llamada por página, sin reintentos de
  reparación en ninguna.
- **Consumo real:** **15.647 tokens de entrada + 26.411 de salida = 42.058 tokens** (no estimado:
  leído del campo `usage` de cada respuesta). ~10 minutos de reloj, entre 25 y 67 s por página.
- **Resultado con el contrato de evidencia tal como estaba: precisión 75%, recall 39%**
  (30 tp, 10 fp, 46 fn), 0 fugas. **Por debajo del heurístico (81% / 46%).**
- **Por qué, y esto es lo importante:** el modelo encontró a las personas; lo que falló fue la
  cita. Devuelve como evidencia sólo la línea del nombre ("## Carter Weiss"), y el contrato exigía
  que la cita contuviera nombre **y** cargo, así que descartó a casi todos
  (`dropped_quote_mismatch` 5 de 5 en 2750, 6 de 6 en 726, 18 de 21 en 2318).
- **Arreglo aplicado al contrato:** si la cita trae el nombre y el cargo aparece en la línea
  inmediatamente siguiente de la página, se acepta y se registra `role_evidence`. Es la misma regla
  que ya usa el heurístico. Verificado: `2750` pasa de 0 a **5 de 5** conservados; `1487` sigue
  perdiendo 4 (sus asesores bajo el encabezado Advisors, que corresponde).
- **Consecuencia:** el 75/39 **no es todavía un número comparable**; hay que volver a correr las 10
  páginas con el contrato corregido. Queda pendiente y es lo primero de la próxima corrida.
- **No se hizo scraping masivo** (no superó al heurístico en la medición que existe) y **no se
  escribió nada en la cuenta de Leo**.
