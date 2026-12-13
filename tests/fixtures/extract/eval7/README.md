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

## Estado (13 dic 2026)

- **40 páginas reales guardadas** en `pages/` con `manifest.json` (elegidas de la base por variedad:
  tamaños de equipo 0 a 58, 18 países, una página renderizada).
- **15 etiquetadas** (314 personas): 2749, 748, 2554, 2193, 1463, 2108, 1824, 530, 442, 2069,
  1589, 2040, 529, 1399, 1310.
- **25 guardadas sin etiquetar**, para un set posterior (eval8). Motivos: el texto guardado no
  trae el equipo (sólo JS/CSS: 2359, 2268, 818, 1910, 589, 1832, 2324), son directorios enormes
  de LPs o asesores donde la etiqueta completa no es práctica (1726, 3257, 2528), o el texto no
  permite asociar nombre y cargo sin adivinar.
- Esta muestra es chica y no representa al universo de fondos: 15 páginas reales, elegidas por
  variedad, no al azar.
