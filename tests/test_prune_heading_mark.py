"""La marca de encabezado va una vez por encabezado, no una vez por trozo de texto.

Un nombre partido por etiquetas en línea salía "## Daniel## Portillo"; el modelo lo citaba como
"Daniel Portillo", la cita no coincidía con la página y el contrato de evidencia descartaba a la
persona. Es lo que hacía que varias firmas caras devolvieran cero.
"""
from vc_engine.prune import prune_html


def test_split_name_in_heading_keeps_one_mark():
    html = '<h2><span>Daniel</span><span>Portillo</span></h2><p>Cofundador</p>'
    text = prune_html(html, base_url="https://example.test/")
    assert text.count("##") == 1
    assert "Daniel Portillo" in text.replace("##", "").replace("\n", " ")


def test_heading_mark_resets_between_headings():
    html = '<h2>Equipo</h2><p>texto</p><h2>Contacto</h2><p>más texto</p>'
    text = prune_html(html, base_url="https://example.test/")
    assert text.count("##") == 2
