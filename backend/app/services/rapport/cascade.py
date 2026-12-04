"""Slide 9 : cascade du résultat net en graphique natif (barres empilées).

Chaque barre flottante repose sur une série « base » invisible. PowerPoint empile séparément les
valeurs positives (vers le haut depuis 0) et négatives (vers le bas) : chaque série existe donc en
partie positive et en partie négative, ce qui gère aussi un résultat déficitaire ou une barre qui
traverse le zéro. Couleurs : vert (effet favorable), rouge (défavorable), navy (résultats).
"""

from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_TICK_LABEL_POSITION
from pptx.util import Emu, Pt

VERT = "80C342"
ROUGE = "D0021B"
NAVY = "073E5D"
GRIS = "4A5568"
POLICE = "Work Sans"

SERIES = [  # (nom, couleur ; None = invisible)
    ("Base +", None), ("Base -", None),
    ("Favorable +", VERT), ("Favorable -", VERT),
    ("Défavorable +", ROUGE), ("Défavorable -", ROUGE),
    ("Résultat +", NAVY), ("Résultat -", NAVY),
]


def _segments(debut, fin):
    """Décompose une barre allant de `debut` à `fin` en (base+, base-, plein+, plein-)."""
    bas, haut = min(debut, fin), max(debut, fin)
    if bas >= 0:
        return bas, 0.0, haut - bas, 0.0
    if haut <= 0:
        return 0.0, haut, 0.0, bas - haut
    return 0.0, 0.0, haut, bas


def donnees(resultat_n1, causes, resultat_n):
    """Catégories et valeurs des 8 séries (montants en M FCFA), plus le libellé de chaque barre."""
    categories = ["Résultat N-1"] + [c["libelle"] for c in causes] + ["Résultat N"]
    series = {nom: [] for nom, _ in SERIES}
    etiquettes = []

    def ajouter(base_p, base_n, fav_p, fav_n, def_p, def_n, res_p, res_n):
        for nom, v in zip([n for n, _ in SERIES], (base_p, base_n, fav_p, fav_n, def_p, def_n, res_p, res_n)):
            series[nom].append(v)

    _, _, plein_p, plein_n = _segments(0, resultat_n1)
    ajouter(0, 0, 0, 0, 0, 0, plein_p, plein_n)
    etiquettes.append(resultat_n1)
    niveau = resultat_n1
    for c in causes:
        b_p, b_n, p_p, p_n = _segments(niveau, niveau + c["montant"])
        if c["montant"] >= 0:
            ajouter(b_p, b_n, p_p, p_n, 0, 0, 0, 0)
        else:
            ajouter(b_p, b_n, 0, 0, p_p, p_n, 0, 0)
        etiquettes.append(c["montant"])
        niveau += c["montant"]
    _, _, plein_p, plein_n = _segments(0, resultat_n)
    ajouter(0, 0, 0, 0, 0, 0, plein_p, plein_n)
    etiquettes.append(resultat_n)
    return categories, series, etiquettes


def _police(font, taille, couleur=GRIS, gras=False):
    font.size = Pt(taille)
    font.name = POLICE
    font.bold = gras
    font.color.rgb = RGBColor.from_string(couleur)


def ajouter_graphique(slide, x, y, cx, cy, resultat_n1, causes, resultat_n, textes):
    """Insère le graphique (barres aux montants exacts) ; `textes` : étiquette de chaque barre
    (résultat N-1, causes, résultat N), déjà arrondie par l'appelant."""
    categories, series, etiquettes = donnees(resultat_n1, causes, resultat_n)
    chart_data = CategoryChartData()
    chart_data.categories = categories
    for nom, _ in SERIES:
        chart_data.add_series(nom, series[nom])
    cadre = slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_STACKED, Emu(x), Emu(y), Emu(cx), Emu(cy), chart_data)
    cadre.name = "chart_cascade"
    chart = cadre.chart
    chart.has_legend = False
    chart.has_title = False
    plot = chart.plots[0]
    plot.gap_width = 45
    plot.overlap = 100

    for serie, (nom, couleur) in zip(plot.series, SERIES):
        fmt = serie.format
        if couleur is None:
            fmt.fill.background()
        else:
            fmt.fill.solid()
            fmt.fill.fore_color.rgb = RGBColor.from_string(couleur)
        fmt.line.fill.background()

    # Étiquette de chaque barre (une seule) : au centre du segment visible le plus grand, en blanc.
    # Barre trop fine pour la contenir : texte sombre posé sur la base invisible, contre la barre
    # (extrémité de la base, côté barre) ; à défaut de base assez haute, au centre en sombre.
    visibles = [(i, s) for i, s in enumerate(plot.series) if SERIES[i][1] is not None]
    niveaux = [0.0]
    hauts = [sum(series[n][j] for n, _ in SERIES if n.endswith("+")) for j in range(len(categories))]
    bas = [sum(series[n][j] for n, _ in SERIES if n.endswith("-")) for j in range(len(categories))]
    etendue = max(max(hauts + niveaux) - min(bas + niveaux), 1e-9)
    seuil = 0.08 * etendue
    for j in range(len(etiquettes)):
        i, serie = max(visibles, key=lambda t: abs(series[SERIES[t[0]][0]][j]))
        lisible = abs(series[SERIES[i][0]][j]) >= seuil
        position, couleur = XL_LABEL_POSITION.CENTER, "FFFFFF"
        if not lisible:
            couleur = "1A2535"
            base = next((k for k in (0, 1) if abs(series[SERIES[k][0]][j]) >= seuil), None)
            if base is not None:
                serie, position = plot.series[base], XL_LABEL_POSITION.INSIDE_END
        etiquette = serie.points[j].data_label
        etiquette.position = position
        tf = etiquette.text_frame
        tf.text = textes[j]
        _police(tf.paragraphs[0].runs[0].font, 8, couleur, gras=True)

    axe_cat = chart.category_axis
    axe_cat.has_major_gridlines = False
    axe_cat.format.line.color.rgb = RGBColor.from_string("C9D1DA")
    axe_cat.tick_label_position = XL_TICK_LABEL_POSITION.LOW  # libellés en bas, même avec un déficit
    _police(axe_cat.tick_labels.font, 8)
    axe_val = chart.value_axis
    axe_val.visible = False
    axe_val.has_major_gridlines = False
    return cadre
