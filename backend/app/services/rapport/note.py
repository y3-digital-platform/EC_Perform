"""Génération de la note de synthèse à partir du modèle du cabinet (templates/note_synthese.pptx).

`generer(data)` remplit les zones nommées du modèle avec les données de donnees.collecter et
renvoie (octets PPTX, résumé). Une donnée manquante laisse la zone en rouge entre crochets : le
résumé la signale, et la soumission en revue est refusée tant qu'un « [ » subsiste.

`maj_circuit(contenu, circuit)` réécrit seulement les noms et dates du circuit de validation
(couverture et slide 13) dans un fichier existant, sans régénérer : les modifications faites dans
ONLYOFFICE sont conservées.
"""

import io
import os
from datetime import datetime

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

from app.services.rapport import arrondis, pagination
from app.services.rapport import cascade as cascade_graphique
from app.services.rapport.chiffres import TYPES_POINT, total_non_passes
from app.services.rapport.donnees import LIBELLES_CYCLES
from app.services.rapport.remplissage import (
    GRIS_ATTENTE,
    NAVY,
    ROUGE,
    TEXTE,
    Cellule,
    ZoneIntrouvable,
    _rpr,
    colorer,
    dupliquer_slide,
    ecrire_cellule,
    ecrire_liste,
    ecrire_paragraphe,
    ecrire_zone,
    fixer_hauteurs,
    fixer_police,
    forme,
    forme_requise,
    hauteurs_lignes,
    lignes_xml,
    paragraphes,
    remplacer_lignes,
    remplacer_texte,
    remplir_crochets,
    supprimer_forme,
    supprimer_notes,
    table,
    taille_police,
    textes_crochets,
)

MODELE = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "templates", "note_synthese.pptx"))
NBSP = " "
EMU_PO = 914400
BAS_TABLEAU_PO = 5.30  # au-dessus du pied de page (5,43 po)
COULEUR_COUVERTURE = "C9D1DA"
VARIATION = "00609C"
LIBELLES_STATUT = {
    "pret": "Comptes prêts à signer",
    "reserve": "Prêts sous réserve des points ouverts",
    "non": "Non prêts",
}
FORMES_STATUT = {"pret": "statut_pret", "reserve": "statut_reserve", "non": "statut_non"}
PROPOSITIONS = {
    "maintenir": "maintenir",
    "maintenir_conditions": "maintenir sous conditions",
    "ne_pas_maintenir": "ne pas maintenir",
}
# Slides du modèle (index) : première slide de chaque partie, pour le sommaire.
PARTIES = {"som_page_synthese": 2, "som_page_1": 3, "som_page_2": 6, "som_page_3": 9, "som_page_4": 11}


# --- Formats ----------------------------------------------------------------------------------


def _milliers(texte):
    return texte.replace(",", NBSP).replace(".", ",")


def m(montant, signe=False):
    """Montant FCFA -> millions à une décimale, arrondi commercial (« 1 185,0 », « +4,2 »)."""
    return arrondis.texte(arrondis.en_millions(montant), signe)


def ecart_affiche(a, b, signe=False):
    """Différence de deux montants FCFA calculée sur leurs valeurs affichées (M FCFA arrondis),
    pour qu'elle se vérifie à la lecture. None si l'un des deux manque."""
    if a is None or b is None:
        return None
    return arrondis.texte(arrondis.en_millions(a) - arrondis.en_millions(b), signe)


def pct(v):
    if v is None:
        return "n.s."
    x = arrondis.au_dixieme(arrondis.Decimal(str(v)) * 100)  # même arrondi commercial que les montants
    return f"{arrondis.texte(x, signe=True)}{NBSP}%"


def nombre(v):
    if v is None:
        return None
    return _milliers(f"{v:,.0f}") if float(v).is_integer() else _milliers(f"{v:,.1f}")


def date_fr(valeur):
    if not valeur:
        return None
    try:
        return datetime.fromisoformat(str(valeur)[:19]).strftime("%d/%m/%Y")
    except ValueError:
        return str(valeur)


def _vide(texte):
    texte = (texte or "").strip()
    return texte or None


# --- Circuit -----------------------------------------------------------------------------------

ETAPES = [("preparee", "Préparée par"), ("revue", "Revue par"), ("approuvee", "Approuvée par")]


def _etape(circuit, cle):
    etape = (circuit or {}).get(cle) or {}
    nom = (etape.get("par") or {}).get("nom")
    return (nom, date_fr(etape.get("le"))) if nom else (None, None)


def ecrire_circuit(prs, circuit):
    """Couverture (couv_circuit) et tableau de validation (tab_validation). Étape non franchie : « — »."""
    couverture = forme_requise(prs.slides[0], "couv_circuit")
    ps = paragraphes(couverture)
    if len(ps) < 3:
        raise ZoneIntrouvable("couv_circuit")
    for p, (cle, _) in zip(ps, ETAPES):
        runs = p.findall(qn("a:r"))
        if len(runs) < 4:
            raise ZoneIntrouvable("couv_circuit")
        nom, date = _etape(circuit, cle)
        for r, valeur in ((runs[1], nom), (runs[3], date)):
            r.find(qn("a:t")).text = valeur or "—"
            colorer(_rpr(r), COULEUR_COUVERTURE)
    tableau = next((s for slide in prs.slides if (s := forme(slide, "tab_validation")) is not None), None)
    if tableau is None:
        raise ZoneIntrouvable("tab_validation")
    trs = lignes_xml(table(tableau))
    for tr, (cle, _) in zip(trs[1:4], ETAPES):
        nom, date = _etape(circuit, cle)
        tcs = tr.findall(qn("a:tc"))
        ecrire_cellule(tcs[1], Cellule(nom or "—", TEXTE if nom else GRIS_ATTENTE))
        ecrire_cellule(tcs[2], Cellule(date or "—", TEXTE if date else GRIS_ATTENTE))


def maj_circuit(contenu, circuit):
    prs = Presentation(io.BytesIO(contenu))
    ecrire_circuit(prs, circuit)
    sortie = io.BytesIO()
    prs.save(sortie)
    return sortie.getvalue()


def crochets(prs_ou_contenu):
    """Zones contenant encore un « [ » : liste de « Slide n – zone »."""
    prs = Presentation(io.BytesIO(prs_ou_contenu)) if isinstance(prs_ou_contenu, bytes) else prs_ou_contenu
    out = []
    for numero, slide in enumerate(prs.slides, start=1):
        for nom, _ in textes_crochets(slide):
            out.append(f"Slide {numero} – {nom}")
    return list(dict.fromkeys(out))


# --- Slides ------------------------------------------------------------------------------------


class _Note:
    def __init__(self, prs, data):
        self.prs = prs
        self.data = data
        self.s = data["saisie"]
        self.slides = list(prs.slides)
        self.avertissements = list(data.get("avertissements") or [])
        ch = data.get("chiffres") or {}
        self.agregats = {a["ref"]: a for a in ch.get("agregats") or []}
        self.ch = ch

    # Couverture
    def couverture(self):
        slide = self.slides[0]
        titre = forme_requise(slide, "couv_titre")
        ps = paragraphes(titre)
        remplir_crochets(ps[0], [_vide(self.data["client"])], titre._element)
        remplir_crochets(ps[1], [self.data["dateCloture"]], titre._element)
        ecrire_zone(forme_requise(slide, "couv_mission"), _vide(self.s.get("libelleMission")) or "[Libellé de la mission]")
        ref = forme_requise(slide, "couv_ref")
        remplir_crochets(paragraphes(ref)[0], [_vide(self.s.get("refDossier"))], ref._element)
        ecrire_circuit(self.prs, self.data.get("circuit"))

    # Synthèse en une page
    def synthese(self):
        slide = self.slides[2]
        statut = self.s.get("statut") or ""
        if statut in FORMES_STATUT:
            for cle, nom in FORMES_STATUT.items():
                shape = forme_requise(slide, nom)
                fill = shape._element.spPr.find(f"{qn('a:solidFill')}/{qn('a:srgbClr')}")
                teinte = fill.get("val") if fill is not None else "80C342"
                if cle == statut:
                    tf = shape.text_frame
                    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
                    tf.text = "✓"
                    run = tf.paragraphs[0].runs[0]
                    run.font.size, run.font.bold = Pt(9), True
                    run.font.color.rgb = RGBColor.from_string("FFFFFF")
                    tf.paragraphs[0].alignment = PP_ALIGN.CENTER
                else:
                    shape.fill.background()
                    shape.line.fill.solid()
                    shape.line.fill.fore_color.rgb = RGBColor.from_string(teinte)
                    shape.line.width = Pt(1.25)
            consigne = forme_requise(slide, "statut_consigne")
            p = paragraphes(consigne)[0]
            p.findall(qn("a:r"))[0].find(qn("a:t")).text = "Statut retenu : "
            remplir_crochets(p, [LIBELLES_STATUT[statut]], consigne._element)
        kpis = (("kpi_ca", "XB"), ("kpi_rn", "XI"), ("kpi_cp", "CP"), ("kpi_treso", "TN"))
        for nom, ref in kpis:
            a = self.agregats.get(ref) or {}
            shape = forme_requise(slide, nom)
            remplir_crochets(paragraphes(shape)[0], [m(a.get("n"))], shape._element, defaut=NAVY)
        for nom, ref in (("kpi_ca_var", "XB"), ("kpi_rn_var", "XI")):
            a = self.agregats.get(ref) or {}
            shape = forme_requise(slide, nom)
            valeur = pct(a.get("variation")) if a.get("n1") is not None else None
            remplir_crochets(paragraphes(shape)[0], [valeur], shape._element, defaut=VARIATION)
        a = self.agregats.get("TN") or {}
        shape = forme_requise(slide, "kpi_treso_var")
        remplir_crochets(paragraphes(shape)[0], [ecart_affiche(a.get("n"), a.get("n1"), signe=True)], shape._element,
                         defaut=VARIATION)
        cp, capital = (self.agregats.get("CP") or {}).get("n"), (self.ch.get("valeursN") or {}).get("CA")
        shape = forme_requise(slide, "kpi_cp_moitie")
        if cp is not None and capital:
            sous_moitie = cp < capital / 2
            texte = "< ½ du capital social" if sous_moitie else "≥ ½ du capital social"
            remplir_crochets(paragraphes(shape)[0], [texte], shape._element, defaut=ROUGE if sous_moitie else VARIATION)
        else:
            self.avertissements.append("Capital social (poste CA) nul ou indisponible : comparaison des capitaux propres impossible.")
        self._liste(slide, "points_cles", self.s.get("pointsCles"), "Synthèse – trois points clés")
        self._liste(slide, "decisions", self.s.get("decisions"), "Synthèse – décisions attendues")

    def _liste(self, slide, nom, elements, libelle):
        if not ecrire_liste(forme_requise(slide, nom), [e for e in elements or []]):
            self.avertissements.append(f"{libelle} : à compléter.")

    # Partie 1
    def livrables(self):
        lignes = []
        for l in self.s.get("livrables") or []:
            hors = l.get("statut") == "Hors mission"
            lignes.append([_vide(l.get("domaine")), _vide(l.get("prestation")),
                           _vide(l.get("volume")) or ("—" if hors else None), _vide(l.get("statut"))])
        return lignes

    def intervention(self):
        slide = self.slides[4]
        eq = self.data["equipe"]
        equipe = forme_requise(slide, "equipe")
        ps = paragraphes(equipe)
        remplir_crochets(ps[0], [eq.get("associe")], equipe._element)
        remplir_crochets(ps[1], [", ".join(eq.get("chefs") or []) or None], equipe._element)
        remplir_crochets(ps[2], ["; ".join(eq.get("collaborateurs") or []) or None], equipe._element)
        hors = [h for h in self.s.get("horsPerimetre") or [] if h and h.strip()]
        ecrire_liste(forme_requise(slide, "hors_perimetre"), hors or ["Néant"])
        d, dates = self.data["dates"], self.s.get("dates") or {}
        cal = forme_requise(slide, "calendrier")
        ps = paragraphes(cal)
        remplir_crochets(ps[0], [date_fr(d.get("receptionBalance"))], cal._element)
        remplir_crochets(ps[1], [date_fr(d.get("revueManager"))], cal._element)
        remplir_crochets(ps[2], [date_fr(dates.get("reunionPrevue"))], cal._element)
        remplir_crochets(ps[3], [date_fr(dates.get("depotDsf")), date_fr(dates.get("limiteDsf"))], cal._element)
        ecart = forme_requise(slide, "ecart_calendrier")
        remplir_crochets(paragraphes(ecart)[0], [_vide(self.s.get("ecartCalendrier"))], ecart._element)

    def difficultes(self):
        lignes = []
        for d in self.s.get("difficultes") or []:
            reunion = d.get("enReunion")
            lignes.append([_vide(d.get("domaine")), _vide(d.get("difficulte")), _vide(d.get("amelioration")),
                           None if reunion is None else ("Oui" if reunion else "Non")])
        return lignes

    # Partie 2
    def faits(self):
        slide = self.slides[6]
        self._liste(slide, "faits_marquants", self.s.get("faitsMarquants"), "Faits marquants")
        suffixes = {"post_cloture_ajuster": " (à ajuster)", "post_cloture_annexe": " (à mentionner en notes annexes)"}
        perspectives = [f"{p['texte'].strip()}{suffixes.get(p.get('nature'), '')}"
                        for p in self.s.get("perspectives") or [] if (p.get("texte") or "").strip()]
        self._liste(slide, "perspectives", perspectives, "Perspectives et événements post-clôture")

    def _mention_base(self):
        aj = self.ch.get("ajustementsPasses") or {}
        if aj.get("nbLignes"):
            return f"balance N après ajustements passés (incidence sur le résultat : {m(aj['incidence'], signe=True)})"
        return "balance N, sans ajustement passé"

    def chiffres_cles(self):
        slide = self.slides[7]
        ecrire_zone(forme_requise(slide, "sous_titre"),
                    f"En M FCFA. SIG du SYSCOHADA révisé · {self._mention_base()}.")
        tab = forme_requise(slide, "tab_chiffres")
        seuil = float(self.s.get("seuilVariation") or 10) / 100
        explications = self.s.get("explications") or {}
        trs = lignes_xml(table(tab))
        for tr, ref in zip(trs[1:], ("XB", "XC", "XD", "XE", "XI", "CP", "DD", "TN")):
            a = self.agregats.get(ref) or {}
            n, n1 = a.get("n"), a.get("n1")
            var = a.get("variation")
            requise = n1 is not None and (var is None or abs(var) > seuil)
            explication = _vide(explications.get(ref))
            tcs = tr.findall(qn("a:tc"))
            # Variation = N affiché - N-1 affiché ; « Var. % » et seuil d'explication : montants exacts.
            for tc, valeur in zip(tcs[1:], (m(n), m(n1), ecart_affiche(n, n1, signe=True),
                                            pct(var) if n1 is not None else None,
                                            explication if explication or requise else "")):
                ecrire_cellule(tc, valeur)

    def cascade(self):
        slide = self.slides[8]
        c = self.ch.get("cascade") or {}
        if not c.get("disponible"):
            self.avertissements.append(c.get("message") or "Cascade du résultat indisponible.")
            return
        ecrire_zone(forme_requise(slide, "sous_titre"),
                    f"Du résultat N-1 au résultat N, par grandes causes. En M FCFA · {self._mention_base()}.")
        dessin = [s for s in slide.shapes if s.name.startswith("cascade_dessin_")]
        for s in dessin:
            supprimer_forme(s)
        causes = [{"libelle": x["libelle"], "montant": x["montant"] / 1e6} for x in c["causes"]]
        # Barres aux montants exacts ; étiquettes arrondies qui s'additionnent (N-1 + causes = N).
        n1, libelles, n = arrondis.etiquettes_cascade(c["xiN1"], [x["montant"] for x in c["causes"]], c["xiN"],
                                                     bool(c.get("ok")))
        textes = [arrondis.texte(n1)] + [arrondis.texte(x, signe=True) for x in libelles] + [arrondis.texte(n)]
        cascade_graphique.ajouter_graphique(
            slide, Inches(0.5), Inches(1.3), Inches(9.0), Inches(3.95),
            c["xiN1"] / 1e6, causes, c["xiN"] / 1e6, textes,
        )
        if not c.get("ok"):
            self.avertissements.append(c["message"])

    # Partie 3
    def points(self):
        legendes = {}
        for cle in TYPES_POINT:
            shape = forme(self.slides[9], f"leg_{cle}")
            fill = shape._element.spPr.find(f"{qn('a:solidFill')}/{qn('a:srgbClr')}") if shape is not None else None
            legendes[cle] = fill.get("val") if fill is not None else TEXTE
        lignes = []
        for i, p in enumerate(self.data["points"], start=1):
            type_ = p["type"]
            if p["incidence"] is not None:
                incidence = m(p["incidence"], signe=True)
            elif type_ in ("point_attention", "recommandation"):
                incidence = "n.a."
            else:
                incidence = None
            cycle = LIBELLES_CYCLES.get(p["cycleCode"]) if p["cycleCode"] else "—"
            lignes.append([str(i), cycle, _vide(p["constat"]), incidence,
                           Cellule(TYPES_POINT[type_], legendes[type_]) if type_ else None, _vide(p["traitement"])])
        # Total affiché = somme des lignes affichées ; la comparaison au seuil reste au franc près.
        non_passes = [p["incidence"] for p in self.data["points"]
                      if p["type"] == "ajustement_non_passe" and p["incidence"] is not None]
        total_affiche = sum((arrondis.en_millions(x) for x in non_passes), arrondis.Decimal(0))
        total = total_non_passes(self.data["points"])
        seuil = self.s.get("seuilSignification")
        if seuil is None:
            texte_seuil = None
        else:
            texte_seuil = f"Seuil de signification : {m(seuil)} – {'dépassé' if abs(total) > seuil else 'non dépassé'}"
        fin = ["", "Total des ajustements non passés", "", arrondis.texte(total_affiche, signe=True), "", texte_seuil]
        return lignes, fin

    def social(self):
        slide = self.slides[10]
        self._liste(slide, "social", self.s.get("social"), "Social")
        self._liste(slide, "fiscal", self.s.get("fiscal"), "Fiscal")
        self._liste(slide, "suivi_n1", self.s.get("suiviN1"), "À suivre en N+1")
        docs = forme_requise(slide, "docs_cloture")
        ps = paragraphes(docs)
        manquants = self.data["cyclesNonClotures"]
        remplir_crochets(ps[0], ["oui" if not manquants else f"non, cycles manquants : {', '.join(manquants)}"], docs._element)
        la = self.s.get("lettreAffirmation") or {}
        if la.get("statut") == "recue":
            texte = f"reçue le {date_fr(la.get('date'))}" if la.get("date") else None
        elif la.get("statut") == "a_obtenir":
            texte = "à obtenir"
        else:
            texte = None
        remplir_crochets(ps[1], [texte], docs._element)
        lr = {"a_emettre": "à émettre", "sans_objet": "sans objet"}.get(self.s.get("lettreRecommandations") or "")
        remplir_crochets(ps[2], [lr], docs._element)

    # Partie 4
    def temps(self):
        slide = self.slides[11]
        t = self.s.get("temps") or {}
        tab = forme_requise(slide, "tab_temps")
        trs = lignes_xml(table(tab))
        cles = ("associe", "manager", "collaborateurs")
        budgets = [(t.get(k) or {}).get("budget") for k in cles]
        passes = [(t.get(k) or {}).get("passe") for k in cles]
        for tr, b, p in zip(trs[1:4], budgets, passes):
            tcs = tr.findall(qn("a:tc"))
            ecart = (p - b) if b is not None and p is not None else None
            for tc, v in zip(tcs[1:], (nombre(b), nombre(p), None if ecart is None else _signe(nombre(ecart), ecart))):
                ecrire_cellule(tc, v)
        complet_b, complet_p = None not in budgets, None not in passes
        tb, tp = (sum(budgets) if complet_b else None), (sum(passes) if complet_p else None)
        tcs = trs[4].findall(qn("a:tc"))
        ecart = (tp - tb) if tb is not None and tp is not None else None
        for tc, v in zip(tcs[1:], (nombre(tb), nombre(tp), None if ecart is None else _signe(nombre(ecart), ecart))):
            ecrire_cellule(tc, v)

        h = self.s.get("honoraires") or {}
        tab = forme_requise(slide, "tab_honoraires")
        trs = lignes_xml(table(tab))
        # Reste à encaisser = facturés affichés - encaissés affichés.
        valeurs = (m(h.get("prevus")), m(h.get("factures")), m(h.get("encaisses")),
                   ecart_affiche(h.get("factures"), h.get("encaisses")))
        for tr, v in zip(trs[1:5], valeurs):
            ecrire_cellule(tr.findall(qn("a:tc"))[1], v)

        valeur_temps = 0.0
        taux_complets = True
        for k in cles:
            ligne = t.get(k) or {}
            if ligne.get("passe"):
                if ligne.get("taux") is None:
                    taux_complets = False
                else:
                    valeur_temps += ligne["passe"] * ligne["taux"]
        taux = None
        if h.get("factures") is not None and complet_p and taux_complets and valeur_temps > 0:
            taux = f"{round(h['factures'] / valeur_temps * 100):d}{NBSP}%"
        rent = forme_requise(slide, "rentabilite")
        ps = paragraphes(rent)
        remplir_crochets(ps[0], [taux], rent._element)
        depassement = tp is not None and tb is not None and tp > tb
        causes = _vide(self.s.get("causesDepassement")) or (None if depassement or tp is None else "sans objet")
        remplir_crochets(ps[1], [causes], rent._element)
        remplir_crochets(ps[2], [_vide(self.s.get("horsLettre"))], rent._element)

    def maintien(self):
        slide = self.slides[12]
        mt = self.s.get("maintien") or {}
        zone = forme_requise(slide, "maintien")
        ps = paragraphes(zone)
        remplir_crochets(ps[0], [PROPOSITIONS.get(mt.get("proposition") or "")], zone._element)
        remplir_crochets(ps[1], [_vide(mt.get("lbcft"))], zone._element)
        remplir_crochets(ps[2], [_vide(mt.get("independance"))], zone._element)
        remplir_crochets(ps[3], [_vide(mt.get("comportement"))], zone._element)
        lm = self.s.get("lettreMission") or {}
        zone = forme_requise(slide, "lettre_mission")
        ps = paragraphes(zone)
        decision = lm.get("decision")
        if decision == "reconduire":
            ecrire_paragraphe(ps[0], "À reconduire sans changement", TEXTE)
            ps[1].getparent().remove(ps[1])
            remplir_crochets(ps[2], [date_fr(lm.get("dateEnvoi")) or "sans objet"], zone._element)
        elif decision == "reviser":
            ps[0].getparent().remove(ps[0])
            revision = _vide(lm.get("revision"))
            ecrire_paragraphe(ps[1], f"À réviser : {revision}" if revision else "À réviser : [périmètre, honoraires, calendrier]",
                              TEXTE if revision else ROUGE)
            remplir_crochets(ps[2], [date_fr(lm.get("dateEnvoi"))], zone._element)

    # Tableaux de longueur variable (slides 4, 6, 10)
    def tableau_pagine(self, index, nom, lignes, fin=None):
        """Remplit le tableau, en resserrant les lignes ou en créant des slides de continuation."""
        slide = self.slides[index]
        shape = forme_requise(slide, nom)
        tbl = table(shape)
        largeurs = [int(g.get("w")) / EMU_PO for g in tbl.find(qn("a:tblGrid")).findall(qn("a:gridCol"))]
        h = [x / EMU_PO for x in hauteurs_lignes(shape)]
        pt = taille_police(shape) or 9
        texte = lambda c: (c.texte if isinstance(c, Cellule) else c) or "[à compléter]"  # noqa: E731
        corps = [[texte(c) for c in l] for l in lignes]
        lignes_fin = [[texte(c) for c in fin]] if fin else []
        disponible = BAS_TABLEAU_PO - shape.top / EMU_PO
        plan = pagination.paginer(h[0], corps, lignes_fin, largeurs, disponible, pt, h[1])
        pages = plan["pages"]
        # Slides de continuation, copiées avant remplissage.
        suites = []
        courante = slide
        for _ in pages[1:]:
            courante = dupliquer_slide(self.prs, courante)
            suites.append(courante)
        for k, (cible, indices) in enumerate(zip([slide] + suites, pages)):
            derniere = k == len(pages) - 1
            tab = forme_requise(cible, nom)
            garder = 1 if fin else 0
            remplacer_lignes(tab, [lignes[i] for i in indices], garder_fin=garder)
            if fin:
                trs = lignes_xml(table(tab))
                if derniere:
                    for tc, valeur in zip(trs[-1].findall(qn("a:tc")), fin):
                        if valeur != "":
                            ecrire_cellule(tc, valeur)
                else:
                    table(tab).remove(trs[-1])
            hauteurs = [h[0]] + [plan["hauteurs"][i] for i in indices]
            if fin and derniere:
                hauteurs += plan["hauteurs"][len(lignes):]
            fixer_hauteurs(tab, [x * EMU_PO for x in hauteurs])
            if plan["pt"] != pt:
                fixer_police(tab, plan["pt"])
            if k:
                titre = forme(cible, "titre")
                if titre is not None:
                    ecrire_zone(titre, f"{titre.text_frame.text} (suite)")
        return [slide] + suites

    # Pied de page, pagination, sommaire
    def pied(self, debuts):
        slides = list(self.prs.slides)
        total = len(slides)
        for numero, slide in enumerate(slides, start=1):
            texte = forme(slide, "pied_texte")
            if texte is not None:
                if self.data["client"]:
                    remplacer_texte(texte, "[Client]", self.data["client"])
                if self.data["dateCloture"]:
                    remplacer_texte(texte, "[31/12/N]", self.data["dateCloture"])
            page = forme(slide, "pied_page")
            if page is not None:
                ecrire_zone(page, f"{numero} / {total}")
        sommaire = slides[1]
        for nom, slide in debuts.items():
            ecrire_zone(forme_requise(sommaire, nom), str(slides.index(slide) + 1))


def _signe(texte, valeur):
    return f"+{texte}" if valeur > 0 else texte


def generer(data, modele=MODELE):
    """Note complète : (octets PPTX, résumé {nbSlides, avertissements, zonesACompleter, brouillon})."""
    prs = Presentation(modele)
    note = _Note(prs, data)
    debuts = {nom: note.slides[i] for nom, i in PARTIES.items()}

    note.couverture()
    note.synthese()
    note.intervention()
    note.faits()
    note.chiffres_cles()
    note.cascade()
    note.social()
    note.temps()
    note.maintien()
    lignes, fin = note.points()
    # Du dernier au premier : les slides de continuation s'insèrent sans décaler les précédentes.
    note.tableau_pagine(9, "tab_points", lignes, fin)
    note.tableau_pagine(5, "tab_difficultes", note.difficultes())
    note.tableau_pagine(3, "tab_livrables", note.livrables())
    note.pied(debuts)
    supprimer_notes(prs)

    zones = crochets(prs)
    sortie = io.BytesIO()
    prs.save(sortie)
    resume = {
        "nbSlides": len(prs.slides),
        "avertissements": note.avertissements,
        "zonesACompleter": zones,
        "brouillon": bool(zones),
    }
    return sortie.getvalue(), resume
