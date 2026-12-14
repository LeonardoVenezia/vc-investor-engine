# Plan de la corrida larga (1.806 firmas) — preparado 14 dic 2026, noche

No se larga hasta que Leo mire el panel de SubQ y diga si el lote chico consumió créditos.
Todo lo de abajo está probado y commiteado; lo único que falta es la decisión de plata.

## Comando

```
PYTHONPATH=src python3 -m vc_engine.ai_scrape \
  --db ../scraper-data/backups/vc_engine-2026-12-10.db \
  --api-key-file ~/.vault/subq-savant-api-key-35b8fe/password \
  --out /tmp/ai_scrape.jsonl \
  --firms-csv ../scraper-data/2026-12-14/pending_firms.csv \
  --sequential --per-firm-seconds 25 --minutes 10 \
  --max-tokens 6000000 --save-text-dir /tmp/textos_largos
```

## Por qué así

- `--sequential`: el modo con hilos deja hilos abandonados y satura la salida del entorno
  (medido 8 de 9 y 2 de 2; ver `docs/research-scraping-2026.md` §52). Secuencial: ~45 s por firma,
  ≈22 h para 1.806.
- `--firms-csv`: usa la lista verificada de 1.806 pendientes, no la selección desde la base (que
  sólo alcanzaba a las firmas ya extraídas por el heurístico).
- `--max-tokens`: tope duro; corta limpio y se retoma. El lote es reanudable por diseño: cada
  firma se escribe al archivo apenas termina.
- `--save-text-dir`: guarda el texto podado de cada firma, para poder verificar después sin
  volver a recolectar.

## Cadencia y respaldo (el entorno se borra sin aviso)

Corridas de ~10 minutos por wake, no una sola de 22 horas. Después de cada corrida:

1. `cp /tmp/ai_scrape.jsonl ../scraper-data/2026-12-14/vc_ai_team_scrape.jsonl` y commit + push.
2. Cada 50 firmas nuevas, subir el JSONL a Drive (carpeta de respaldos) y verificar que volvió un id.
3. Anotar tokens acumulados y personas por firma del tramo.

## Cuándo parar

- Si el promedio del tramo supera 4.000 tokens por firma: parar y avisar antes de seguir.
- Si la tasa de vacías supera el 60%: parar; significa que la selección de página sigue fallando.
- Ante 429, 403 o 5xx repetidos de un mismo host: no insistir, ya está la regla de no rutear alrededor.

## Estado de la preparación

- Lista de pendientes: 1.806 verificadas (`2026-12-14/pending_firms.csv`), 67 fallos aparte para reintento.
- Reanudación probada por tests (saltea lo hecho, respeta orden y tope).
- Segunda página: rankeada sobre todos los enlaces del texto, por segmento y sin extensión, una sola
  página, sólo si la primera no dio ninguna persona. Medición parcial: firma 17 recuperó 3 de 3
  con 4.651 tokens; firma 52 no recuperó nada con 9.048. Faltan 8 de las 10.
