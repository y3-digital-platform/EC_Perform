"""Prépare backend/templates/note_synthese.pptx à partir du modèle du cabinet
(docs/phase6/Y3_EC_Note_de_synthese_modele_v1.pptx) : copie le fichier et donne aux formes à remplir
un nom explicite (`couv_titre`, `kpi_ca`, `tab_points`...). Rien d'autre n'est modifié.

Le générateur (app/services/rapport/note.py) ne repère les zones que par ces noms. Pour une
nouvelle version du modèle, relancer ce script : il échoue si une forme attendue a disparu ou si
son texte ne correspond plus (contrôle par un extrait du texte du modèle).

Usage (depuis backend/, venv actif) :
    python -m scripts.preparer_modele_note [chemin/du/modele.pptx]
"""

import os
import sys

from pptx import Presentation

ICI = os.path.dirname(os.path.abspath(__file__))
SOURCE_DEFAUT = os.path.join(ICI, "..", "..", "docs", "phase6", "Y3_EC_Note_de_synthese_modele_v1.pptx")
SORTIE = os.path.join(ICI, "..", "templates", "note_synthese.pptx")

# Par slide (numérotée à partir de 1) : nom d'origine -> (nouveau nom, extrait attendu du texte ou None).
RENOMMAGES = {
    1: {
        "ZoneTexte 6": ("couv_titre", "[Client]"),
        "ZoneTexte 7": ("couv_mission", "Mission de tenue"),
        "ZoneTexte 9": ("couv_circuit", "Préparée par"),
        "ZoneTexte 11": ("couv_ref", "Réf. dossier"),
    },
    2: {
        "ZoneTexte 12": ("som_page_synthese", "3"),
        "ZoneTexte 17": ("som_page_1", "4"),
        "ZoneTexte 22": ("som_page_2", "7"),
        "ZoneTexte 27": ("som_page_3", "10"),
        "ZoneTexte 32": ("som_page_4", "12"),
    },
    3: {
        "Ellipse 9": ("statut_pret", None),
        "Ellipse 11": ("statut_reserve", None),
        "Ellipse 13": ("statut_non", None),
        "ZoneTexte 15": ("statut_consigne", "Cocher le statut"),
        "ZoneTexte 18": ("kpi_ca", "[XXX]"),
        "ZoneTexte 20": ("kpi_ca_var", "vs N-1"),
        "ZoneTexte 23": ("kpi_rn", "[XXX]"),
        "ZoneTexte 25": ("kpi_rn_var", "vs N-1"),
        "ZoneTexte 28": ("kpi_cp", "[XXX]"),
        "ZoneTexte 30": ("kpi_cp_moitie", "capital social"),
        "ZoneTexte 33": ("kpi_treso", "[XXX]"),
        "ZoneTexte 35": ("kpi_treso_var", "vs N-1"),
        "ZoneTexte 39": ("points_cles", "[Point clé 1"),
        "ZoneTexte 43": ("decisions", "[Ajustement non passé"),
    },
    4: {"Tableau 9": ("tab_livrables", None)},
    5: {
        "ZoneTexte 12": ("equipe", "Associé signataire"),
        "ZoneTexte 16": ("hors_perimetre", "Inventaire physique"),
        "ZoneTexte 20": ("calendrier", "Réception de la balance"),
        "ZoneTexte 27": ("ecart_calendrier", "Écart au calendrier"),
    },
    6: {"Tableau 9": ("tab_difficultes", None)},
    7: {
        "ZoneTexte 12": ("faits_marquants", "[Gain ou perte"),
        "ZoneTexte 16": ("perspectives", "[Événement postérieur"),
    },
    8: {"Tableau 9": ("tab_chiffres", None), "ZoneTexte 8": ("sous_titre", "En millions de FCFA")},
    9: {"ZoneTexte 8": ("sous_titre", "Du résultat N-1")},
    10: {
        "Tableau 13": ("tab_points", None),
        "Rectangle 9": ("leg_ajustement_passe", "AJUSTEMENT PASSÉ"),
        "Rectangle 10": ("leg_ajustement_non_passe", "AJUSTEMENT NON PASSÉ"),
        "Rectangle 11": ("leg_point_attention", "POINT D'ATTENTION"),
        "Rectangle 12": ("leg_recommandation", "RECOMMANDATION"),
    },
    11: {
        "ZoneTexte 12": ("social", "[Rapprochement livre de paie"),
        "ZoneTexte 16": ("fiscal", "[Rapprochement CA"),
        "ZoneTexte 20": ("suivi_n1", "[Point non résolu"),
        "ZoneTexte 23": ("docs_cloture", "Dossier de travail"),
    },
    12: {
        "Tableau 9": ("tab_temps", None),
        "Tableau 10": ("tab_honoraires", None),
        "ZoneTexte 14": ("rentabilite", "Taux de réalisation"),
    },
    13: {
        "ZoneTexte 12": ("maintien", "Proposition"),
        "ZoneTexte 16": ("lettre_mission", "[À reconduire"),
        "Tableau 17": ("tab_validation", None),
    },
}
# Slides 4 à 13 : titre de la slide (« (suite) » sur une slide de continuation).
TITRE = "ZoneTexte 3"
# Slide 9 : formes du schéma dessiné, remplacées par un graphique natif à la génération.
CASCADE_FORMES = {f"Rectangle {i}" for i in (9, 12, 15, 18, 21, 24, 27, 30, 33)} | {
    f"ZoneTexte {i}" for i in (10, 11, 13, 14, 16, 17, 19, 20, 22, 23, 25, 26, 28, 29, 31, 32, 34)
}
PIED_TEXTE = "Y3 Audit & Conseils"


def _texte(shape):
    return shape.text_frame.text if shape.has_text_frame else ""


def preparer(source=SOURCE_DEFAUT, sortie=SORTIE):
    prs = Presentation(source)
    if len(prs.slides) != 13:
        raise SystemExit(f"Le modèle doit compter 13 slides ({len(prs.slides)} trouvées).")
    for numero, slide in enumerate(prs.slides, start=1):
        attendus = dict(RENOMMAGES.get(numero, {}))
        if numero >= 4:
            attendus[TITRE] = ("titre", None)
        vus = set()
        pied = []
        for shape in slide.shapes:
            if shape.name in attendus:
                nom, extrait = attendus[shape.name]
                if extrait and extrait not in _texte(shape):
                    raise SystemExit(f"Slide {numero}, {shape.name} : texte inattendu ({_texte(shape)[:60]!r}).")
                vus.add(shape.name)
                shape.name = nom
            elif numero == 9 and shape.name in CASCADE_FORMES:
                shape.name = f"cascade_dessin_{shape.shape_id}"
            elif numero >= 2 and shape.has_text_frame and shape.top > prs.slide_height * 0.9:
                pied.append(shape)
        manquants = set(attendus) - vus
        if manquants:
            raise SystemExit(f"Slide {numero} : formes introuvables {sorted(manquants)}.")
        if numero >= 2:
            textes = [s for s in pied if PIED_TEXTE in _texte(s)]
            pages = [s for s in pied if "/ 13" in _texte(s)]
            if len(textes) != 1 or len(pages) != 1:
                raise SystemExit(f"Slide {numero} : pied de page introuvable.")
            textes[0].name, pages[0].name = "pied_texte", "pied_page"
    os.makedirs(os.path.dirname(sortie), exist_ok=True)
    prs.save(sortie)
    return sortie


if __name__ == "__main__":
    chemin = preparer(*(sys.argv[1:2] or [SOURCE_DEFAUT]))
    print(f"Modèle préparé : {os.path.normpath(chemin)}")
