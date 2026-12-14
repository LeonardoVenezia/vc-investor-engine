"""El texto de <script> y <style> no puede sobrevivir dentro de un bloque en búfer ni de una celda.

Caso real: la portada de kayyakventures.com (Squarespace) salió con 234.148 caracteres de CSS y
JS, el bloque del equipo quedó más allá del carácter 221.000 y el modelo no vio a nadie.
"""
from vc_engine.prune import prune_html


def test_style_inside_buffered_block_is_dropped():
    html = (
        '<html><body><div class="sidebar">'
        '<style>@media (max-width:600px){.a{color:red}} .b{color:blue}</style>'
        '<p>Our Team</p><p>Ana Ruiz, Partner</p><p>Beto Sosa, Principal</p>'
        '</div></body></html>'
    )
    text = prune_html(html, base_url="https://example.test/")
    assert "@media" not in text and "color:red" not in text
    assert "Ana Ruiz" in text and "Beto Sosa" in text


def test_script_inside_table_cell_is_dropped():
    html = (
        '<html><body><table><tr><td>'
        '<script>var x = document.querySelector(".gallery"); slides.forEach(s => s.style.width = "100%");</script>'
        'Ana Ruiz | Partner'
        '</td></tr></table></body></html>'
    )
    text = prune_html(html, base_url="https://example.test/")
    assert "querySelector" not in text and "forEach" not in text
    assert "Ana Ruiz" in text


def test_normal_page_still_keeps_its_people():
    html = (
        '<html><body><nav>menu</nav><h2>Team</h2>'
        '<div class="member"><h3>Ana Ruiz</h3><p>Partner</p></div>'
        '<div class="member"><h3>Beto Sosa</h3><p>Principal</p></div></body></html>'
    )
    text = prune_html(html, base_url="https://example.test/")
    assert "Ana Ruiz" in text and "Beto Sosa" in text and "menu" not in text
