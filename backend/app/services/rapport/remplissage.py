"""Primitives de remplissage du modèle de note de synthèse (python-pptx + lxml).

Les zones sont repérées par le NOM de leur forme (cf. scripts/preparer_modele_note.py). Le texte
est remplacé run par run : la mise en forme d'origine (`a:rPr` : police, taille, gras ; `a:pPr` :
alignement, espacement) est conservée, seule la couleur rouge des espaces à compléter change.
"""

import copy

from lxml import etree
from pptx.oxml.ns import qn

ROUGE = "D0021B"  # espaces à compléter du modèle
TEXTE = "1A2535"  # corps de texte du modèle
NAVY = "073E5D"
GRIS_ATTENTE = "8A94A6"
A_COMPLETER = "[à compléter]"


# --- Formes ------------------------------------------------------------------------------------


def forme(slide, nom):
    for shape in slide.shapes:
        if shape.name == nom:
            return shape
    return None


def forme_requise(slide, nom):
    shape = forme(slide, nom)
    if shape is None:
        raise ZoneIntrouvable(nom)
    return shape


class ZoneIntrouvable(Exception):
    def __init__(self, nom):
        super().__init__(f"Zone « {nom} » introuvable dans la note")
        self.nom = nom


def supprimer_forme(shape):
    shape._element.getparent().remove(shape._element)


# --- Couleurs ----------------------------------------------------------------------------------


def _rpr(r):
    """`a:rPr` d'un run (créé au besoin)."""
    rpr = r.find(qn("a:rPr"))
    if rpr is None:
        rpr = etree.SubElement(r, qn("a:rPr"))
        r.remove(rpr)
        r.insert(0, rpr)
    return rpr


def couleur(rpr):
    if rpr is None:
        return None
    clr = rpr.find(f"{qn('a:solidFill')}/{qn('a:srgbClr')}")
    return clr.get("val").upper() if clr is not None else None


def colorer(rpr, rrggbb):
    for fill in rpr.findall(qn("a:solidFill")):
        rpr.remove(fill)
    fill = etree.Element(qn("a:solidFill"))
    etree.SubElement(fill, qn("a:srgbClr")).set("val", rrggbb)
    # a:solidFill se place avant les éléments de police (a:latin, a:ea, a:cs, a:sym...).
    position = 0
    for i, enfant in enumerate(rpr):
        if enfant.tag in (qn("a:ln"),):
            position = i + 1
    rpr.insert(position, fill)


def est_rouge(r):
    return couleur(r.find(qn("a:rPr"))) == ROUGE


def _runs(p):
    return p.findall(qn("a:r"))


def couleur_normale(p, txbody, defaut=TEXTE):
    """Couleur du texte normal d'un paragraphe : celle d'un run non rouge du paragraphe, sinon du
    cadre de texte, sinon la couleur par défaut de la zone."""
    for cadre in (p, txbody):
        for r in cadre.iter(qn("a:r")):
            c = couleur(r.find(qn("a:rPr")))
            if c and c != ROUGE:
                return c
    return defaut


def _ecrire_run(r, texte):
    t = r.find(qn("a:t"))
    t.text = texte


# --- Texte -------------------------------------------------------------------------------------


def paragraphes(shape):
    return shape._element.findall(f".//{qn('a:p')}")


def remplir_crochets(p, valeurs, txbody=None, defaut=TEXTE):
    """Remplace, dans l'ordre, les runs rouges du paragraphe par `valeurs`. Une valeur None laisse
    l'espace à compléter (rouge, entre crochets). Renvoie le nombre d'espaces laissés."""
    rouges = [r for r in _runs(p) if est_rouge(r)]
    normale = couleur_normale(p, txbody if txbody is not None else p, defaut)
    restants = 0
    for r, valeur in zip(rouges, valeurs):
        if valeur is None:
            restants += 1
            continue
        _ecrire_run(r, str(valeur))
        colorer(_rpr(r), normale)
    return restants + max(0, len(rouges) - len(valeurs))


def remplacer_texte(shape, ancien, nouveau):
    """Remplace un extrait dans les runs non rouges (ex. « [Client] » du pied de page)."""
    for r in shape._element.iter(qn("a:r")):
        t = r.find(qn("a:t"))
        if t is not None and t.text and ancien in t.text:
            t.text = t.text.replace(ancien, nouveau)


def ecrire_paragraphe(p, texte, rrggbb=None):
    """Remplace tout le paragraphe par un seul run (format du premier run conservé)."""
    runs = _runs(p)
    if not runs:
        r = etree.SubElement(p, qn("a:r"))
        end = p.find(qn("a:endParaRPr"))
        rpr = copy.deepcopy(end) if end is not None else etree.Element(qn("a:rPr"))
        rpr.tag = qn("a:rPr")
        r.append(rpr)
        etree.SubElement(r, qn("a:t"))
        if end is not None:
            p.remove(r)
            end.addprevious(r)
        runs = [r]
    for r in runs[1:]:
        p.remove(r)
    for br in p.findall(qn("a:br")):
        p.remove(br)
    _ecrire_run(runs[0], texte)
    if rrggbb:
        colorer(_rpr(runs[0]), rrggbb)


def ecrire_zone(shape, texte, rrggbb=None):
    """Zone d'un seul paragraphe : texte complet, couleur donnée ou couleur normale."""
    ps = paragraphes(shape)
    txbody = shape._element
    couleur_p = rrggbb or couleur_normale(ps[0], txbody)
    for p in ps[1:]:
        p.getparent().remove(p)
    ecrire_paragraphe(ps[0], texte, couleur_p)


def ecrire_liste(shape, elements, defaut=TEXTE):
    """Liste à puces ou à paragraphes : un paragraphe par élément, sur le modèle du premier
    paragraphe de la zone. Liste vide : la zone garde ses espaces à compléter (renvoie False)."""
    elements = [e for e in elements if e and str(e).strip()]
    if not elements:
        return False
    ps = paragraphes(shape)
    modele = copy.deepcopy(ps[0])
    normale = couleur_normale(ps[0], shape._element, defaut)
    parent = ps[0].getparent()
    position = parent.index(ps[0])
    for p in ps:
        parent.remove(p)
    for i, element in enumerate(elements):
        p = copy.deepcopy(modele)
        ecrire_paragraphe(p, str(element).strip(), normale)
        parent.insert(position + i, p)
    return True


def textes_crochets(slide):
    """Textes contenant un « [ » sur la slide (zones de texte et cellules de tableau)."""
    trouves = []
    for shape in slide.shapes:
        cadres = []
        if shape.has_text_frame:
            cadres.append(shape.text_frame.text)
        if getattr(shape, "has_table", False) and shape.has_table:
            cadres.extend(c.text for row in shape.table.rows for c in row.cells)
        for texte in cadres:
            if "[" in texte:
                trouves.append((shape.name, texte))
    return trouves


# --- Tableaux ----------------------------------------------------------------------------------


class Cellule:
    """Contenu d'une cellule : texte (None = à compléter), couleur du texte, couleur de fond."""

    def __init__(self, texte, couleur=None, fond=None, gras=None):
        self.texte, self.couleur, self.fond, self.gras = texte, couleur, fond, gras


def table(shape):
    return shape._element.graphic.graphicData.tbl


def lignes_xml(tbl):
    return tbl.findall(qn("a:tr"))


def ecrire_cellule(tc, contenu):
    if not isinstance(contenu, Cellule):
        contenu = Cellule(contenu)
    txbody = tc.find(qn("a:txBody"))
    ps = txbody.findall(qn("a:p"))
    for p in ps[1:]:
        txbody.remove(p)
    if contenu.texte is None:
        ecrire_paragraphe(ps[0], A_COMPLETER, ROUGE)
    else:
        ecrire_paragraphe(ps[0], str(contenu.texte), contenu.couleur or TEXTE)
    run = ps[0].find(qn("a:r"))
    if contenu.gras is not None:
        _rpr(run).set("b", "1" if contenu.gras else "0")
    if contenu.fond:
        tcpr = tc.find(qn("a:tcPr"))
        for fill in tcpr.findall(qn("a:solidFill")) + tcpr.findall(qn("a:noFill")):
            tcpr.remove(fill)
        fill = etree.Element(qn("a:solidFill"))
        etree.SubElement(fill, qn("a:srgbClr")).set("val", contenu.fond)
        # Dans a:tcPr, le remplissage suit les bordures (lnL, lnR, lnT, lnB...).
        bordures = [e for e in tcpr if e.tag in {qn(f"a:{b}") for b in ("lnL", "lnR", "lnT", "lnB", "lnTlToBr", "lnBlToTr", "cell3D")}]
        if bordures:
            bordures[-1].addnext(fill)
        else:
            tcpr.insert(0, fill)


def ecrire_ligne(tr, cellules):
    for tc, contenu in zip(tr.findall(qn("a:tc")), cellules):
        ecrire_cellule(tc, contenu)


def remplacer_lignes(shape, lignes, modele=1, garder_fin=0):
    """Remplace les lignes de données du tableau par `lignes` (listes de contenus de cellules),
    chacune copiée sur la ligne modèle `modele`. Les `garder_fin` dernières lignes du modèle (ligne
    Total) sont conservées en dernier. Renvoie les éléments a:tr créés."""
    tbl = table(shape)
    trs = lignes_xml(tbl)
    gabarit = copy.deepcopy(trs[modele])
    fin = trs[len(trs) - garder_fin:] if garder_fin else []
    for tr in trs[1:len(trs) - garder_fin]:
        tbl.remove(tr)
    nouvelles = []
    for cellules in lignes:
        tr = copy.deepcopy(gabarit)
        ecrire_ligne(tr, cellules)
        if fin:
            fin[0].addprevious(tr)
        else:
            tbl.append(tr)
        nouvelles.append(tr)
    ajuster_hauteur_cadre(shape)
    return nouvelles


def hauteurs_lignes(shape):
    return [int(tr.get("h")) for tr in lignes_xml(table(shape))]


def fixer_hauteurs(shape, hauteurs_emu):
    for tr, h in zip(lignes_xml(table(shape)), hauteurs_emu):
        tr.set("h", str(int(h)))
    ajuster_hauteur_cadre(shape)


def ajuster_hauteur_cadre(shape):
    shape.height = sum(int(tr.get("h")) for tr in lignes_xml(table(shape)))


def textes_lignes(shape):
    """Textes des cellules, ligne par ligne (pour l'estimation des hauteurs)."""
    out = []
    for tr in lignes_xml(table(shape)):
        out.append(["".join(t.text or "" for t in tc.iter(qn("a:t"))) for tc in tr.findall(qn("a:tc"))])
    return out


def taille_police(shape, debut=1):
    """Taille (pt) des runs du corps du tableau, à partir de la ligne `debut`."""
    for tr in lignes_xml(table(shape))[debut:]:
        for rpr in tr.iter(qn("a:rPr"), qn("a:endParaRPr")):
            if rpr.get("sz"):
                return int(rpr.get("sz")) / 100
    return None


def fixer_police(shape, pt, debut=1):
    for tr in lignes_xml(table(shape))[debut:]:
        for rpr in tr.iter(qn("a:rPr"), qn("a:endParaRPr")):
            rpr.set("sz", str(int(round(pt * 100))))


# --- Slides ------------------------------------------------------------------------------------

R_EMBED = qn("r:embed")
R_ID = qn("r:id")
NOTES = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide"


def dupliquer_slide(prs, source):
    """Copie une slide (formes et relations d'images) juste après la source. Les notes ne sont
    pas copiées."""
    nouvelle = prs.slides.add_slide(source.slide_layout)
    for shape in list(nouvelle.shapes):
        supprimer_forme(shape)
    correspondance = {}
    for rid, rel in source.part.rels.items():
        if rel.reltype == NOTES or rel.is_external:
            continue
        if rel.reltype.endswith("/slideLayout"):
            continue
        correspondance[rid] = nouvelle.part.relate_to(rel.target_part, rel.reltype)
    arbre = nouvelle.shapes._spTree
    for element in source.shapes._spTree.iterchildren():
        if element.tag in (qn("p:nvGrpSpPr"), qn("p:grpSpPr")):
            continue
        copie = copy.deepcopy(element)
        for noeud in copie.iter():
            for attr in (R_EMBED, R_ID):
                if noeud.get(attr) in correspondance:
                    noeud.set(attr, correspondance[noeud.get(attr)])
        arbre.append(copie)
    # Position : juste après la source dans la liste des slides.
    liste = prs.slides._sldIdLst
    element_nouveau = list(liste)[-1]
    index_source = prs.slides.index(source)
    liste.remove(element_nouveau)
    liste.insert(index_source + 1, element_nouveau)
    return nouvelle


def supprimer_notes(prs):
    for slide in prs.slides:
        for rid, rel in list(slide.part.rels.items()):
            if rel.reltype == NOTES:
                slide.part.drop_rel(rid)
