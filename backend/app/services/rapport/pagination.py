"""Mise en page des tableaux de longueur variable de la note (slides 4, 6 et 10). Pas de dépendance
pptx ni Mongo : les hauteurs sont des ESTIMATIONS volontairement prudentes (pas de moteur de
rendu), en pouces.

Ordre des solutions quand un tableau ne tient pas dans la slide :
1. hauteurs des lignes du modèle ;
2. lignes resserrées à la hauteur utile du texte ;
3. police réduite, par pas de 0,5 pt, jusqu'au plancher (9 pt, jamais au-dessous de la taille du
   modèle : les tableaux du modèle sont en 8,5 pt, ils ne sont donc pas réduits) ;
4. slides de continuation (en-tête répété, ligne Total sur la dernière seulement).
"""

import math

PLANCHER_PT = 9.0
LARGEUR_CARACTERE = 0.55  # largeur moyenne d'un caractère, en fraction de la taille de police (Work Sans)
INTERLIGNE = 1.2
MARGE_H_PO = 2 * 63500 / 914400  # marges gauche + droite des cellules du modèle
MARGE_V_PO = 2 * 38100 / 914400  # marges haut + bas
LIGNE_MIN_PO = 0.26


def lignes_texte(texte, largeur_po, pt):
    """Nombre de lignes d'un texte dans une largeur donnée (coupure aux espaces, prudente)."""
    largeur_car = LARGEUR_CARACTERE * pt / 72
    par_ligne = max(1, int(max(0.1, largeur_po - MARGE_H_PO) / largeur_car))
    total = 0
    for morceau in (texte or "").split("\n"):
        n, courant = 1, 0  # lignes utilisées, caractères sur la ligne en cours
        for mot in morceau.split():
            longueur = len(mot)
            if courant and courant + 1 + longueur <= par_ligne:
                courant += 1 + longueur
                continue
            if courant:
                n += 1  # le mot passe à la ligne suivante
            # Un mot plus long qu'une ligne occupe plusieurs lignes.
            n += math.ceil(longueur / par_ligne) - 1
            courant = longueur - (math.ceil(longueur / par_ligne) - 1) * par_ligne
        total += n
    return max(1, total)


def hauteur_utile(cellules, largeurs_po, pt):
    lignes = max(lignes_texte(t, l, pt) for t, l in zip(cellules, largeurs_po))
    return max(LIGNE_MIN_PO, lignes * pt * INTERLIGNE / 72 + MARGE_V_PO)


def hauteurs(lignes, largeurs_po, pt, minimums=None):
    """Hauteur de chaque ligne : la hauteur utile, au moins le minimum donné (hauteur du modèle)."""
    minimums = minimums or [0] * len(lignes)
    return [max(m, hauteur_utile(c, largeurs_po, pt)) for c, m in zip(lignes, minimums)]


def paginer(entete, corps, fin, largeurs_po, disponible_po, pt_modele, h_modele_po):
    """Choisit la mise en page d'un tableau. `entete` : hauteur fixe de l'en-tête (po) ; `corps`,
    `fin` : listes de lignes (textes des cellules) ; `disponible_po` : hauteur disponible sous le
    haut du tableau. Renvoie {pt, hauteurs (corps + fin), pages: [[index des lignes du corps]]}."""
    def total(hs):
        return entete + sum(hs)

    n = len(corps)
    tout = corps + fin
    # 1. Hauteurs du modèle.
    hs = hauteurs(tout, largeurs_po, pt_modele, [h_modele_po] * len(tout))
    if total(hs) <= disponible_po:
        return {"pt": pt_modele, "hauteurs": hs, "pages": [list(range(n))]}
    # 2. Lignes resserrées.
    hs = hauteurs(tout, largeurs_po, pt_modele)
    if total(hs) <= disponible_po:
        return {"pt": pt_modele, "hauteurs": hs, "pages": [list(range(n))]}
    # 3. Police réduite jusqu'au plancher.
    pt = pt_modele
    while pt - 0.5 >= PLANCHER_PT:
        pt -= 0.5
        hs = hauteurs(tout, largeurs_po, pt)
        if total(hs) <= disponible_po:
            return {"pt": pt, "hauteurs": hs, "pages": [list(range(n))]}
    # 4. Continuation : on remplit chaque page, la ligne Total ne figurant que sur la dernière.
    h_corps, h_fin = hs[:n], sum(hs[n:])
    pages, page, h = [], [], entete
    for i in range(n):
        derniere = i == n - 1
        besoin = h_corps[i] + (h_fin if derniere else 0)
        if page and h + besoin > disponible_po:
            pages.append(page)
            page, h = [], entete
        page.append(i)
        h += h_corps[i]
    pages.append(page)
    return {"pt": pt, "hauteurs": hs, "pages": pages}
