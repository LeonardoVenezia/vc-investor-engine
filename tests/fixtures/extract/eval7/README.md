# eval7 — páginas reales (reservado, sin material todavía)

Este set mide el extractor sobre **páginas reales**, no sintéticas. Está preparado pero vacío a
propósito: no hay texto de páginas guardado de las corridas anteriores, así que no se puede
armar sin una lectura nueva de sitios reales.

## Reglas del set

1. **Sólo páginas reales**, traídas por `tests/capture_real_pages.py` cuando la lectura esté
   autorizada. Nada generado a mano puede entrar acá; lo sintético vive en `dev/` y `evalN/`.
2. **Etiquetar antes de puntuar.** Cada caso lleva `people: [[nombre, cargo], ...]`,
   `attribution: {fund: [...], other: [...]}` y `labelled: true` sólo cuando una persona leyó el
   texto y decidió. `tests/label_real_pages.py --check` se niega a dar por listo un set con casos
   sin etiquetar.
3. **Una sola lectura.** El primer pase por el bench quema el set; queda anotado en
   `docs/eval-history.md`.
4. `attribution.other` es la lista de personas que aparecen en la página pero **no** son del
   fondo (fundadores del portfolio, testimonios, clientes). Si el extractor las devuelve como
   equipo, es fuga de atribución: el error más caro de este proyecto.

## Cómo se llena

```
python3 tests/capture_real_pages.py --authorized --urls-file urls.txt   # sólo con permiso
python3 tests/label_real_pages.py --init                                # esqueleto de labels.json
python3 tests/label_real_pages.py --check                               # exige etiquetas completas
PYTHONPATH=src python3 tests/bench_extract.py                           # una vez, y se anota
```

`labels.json` vacío hace que el bench saltee la carpeta y lo diga: no se puntúa nada por accidente.
