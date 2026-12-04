"""Budget annuel par poste du compte de résultat : comparaison au réalisé, lecture d'un Excel
importé, modèle Excel à remplir. Fonctions pures (pas de Mongo).

Le budget se saisit sur les POSTES (TA, RA, RK…), jamais sur les soldes (XA…XI) : les soldes
budgétés sont recalculés avec les mêmes formules que le compte de résultat réalisé, pour que les
deux soient toujours comparables.
"""

import io

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

from app.services.etats_financiers_referentiel import (
    ORDRE_COMPTE_DE_RESULTAT,
    POSTES_COMPTE_DE_RESULTAT,
    SOLDES_COMPTE_DE_RESULTAT,
)

SEUIL = 0.5
POSTES = {p["ref"]: p for p in POSTES_COMPTE_DE_RESULTAT}
SOLDES = {s["ref"]: s for s in SOLDES_COMPTE_DE_RESULTAT}
# Soldes repris dans les cartes de synthèse de l'onglet Budget.
SOLDES_CLES = ["XB", "XD", "XI"]


class BudgetInvalide(Exception):
    pass


def valider_postes(postes):
    """Garde les postes connus avec un montant numérique ; refuse les soldes et les inconnus."""
    propres = {}
    erreurs = []
    for ref, montant in (postes or {}).items():
        if ref in SOLDES:
            erreurs.append(f"{ref} est un solde : il est calculé, il ne se saisit pas.")
            continue
        if ref not in POSTES:
            erreurs.append(f"{ref} n'est pas un poste du compte de résultat.")
            continue
        if montant is None or montant == "":
            continue
        try:
            propres[ref] = float(montant)
        except (TypeError, ValueError):
            erreurs.append(f"{ref} : « {montant} » n'est pas un montant.")
    if erreurs:
        raise BudgetInvalide(" ".join(erreurs))
    return propres


def soldes_budgetes(postes):
    """Valeurs de tous les postes et soldes à partir des postes budgétés (0 pour ceux non saisis)."""
    valeurs = {ref: postes.get(ref, 0.0) for ref in POSTES}
    for solde in SOLDES_COMPTE_DE_RESULTAT:
        valeurs[solde["ref"]] = sum(signe * valeurs[ref] for signe, ref in solde["termes"])
    return valeurs


def _statut(ref, budget, realise):
    """Favorable / défavorable selon le sens du poste : un produit ou un solde au-dessus du budget
    est favorable, une charge au-dessus du budget est un dépassement."""
    ecart = realise - budget
    if ref in POSTES and abs(budget) < SEUIL:
        return "non_budgete"  # réalisé sans budget : ni favorable ni dépassement
    if abs(ecart) < SEUIL:
        return "conforme"
    charge = ref in POSTES and POSTES[ref]["nature"] == "charge"
    if charge:
        return "depassement" if ecart > 0 else "favorable"
    return "favorable" if ecart > 0 else "defavorable"


def comparer(postes_budget, valeurs_realisees):
    """Lignes budget / réalisé dans l'ordre du compte de résultat. Une ligne est retenue si le
    budget ou le réalisé n'est pas nul ; un solde, si l'un de ses termes est retenu."""
    budget = soldes_budgetes(postes_budget)
    lignes = []
    for ref in ORDRE_COMPTE_DE_RESULTAT:
        b, r = budget[ref], valeurs_realisees[ref]
        if abs(b) < SEUIL and abs(r) < SEUIL:
            continue
        ecart = r - b
        lignes.append({
            "ref": ref,
            "libelle": (POSTES.get(ref) or SOLDES[ref])["libelle"],
            "type": "solde" if ref in SOLDES else "poste",
            "budget": b,
            "realise": r,
            "ecart": ecart,
            "ecartPourcent": ecart / abs(b) if abs(b) >= SEUIL else None,
            "execution": r / b if abs(b) >= SEUIL else None,
            "statut": _statut(ref, b, r),
        })
    synthese = {
        ref: {
            "libelle": SOLDES[ref]["libelle"],
            "budget": budget[ref],
            "realise": valeurs_realisees[ref],
            "execution": valeurs_realisees[ref] / budget[ref] if abs(budget[ref]) >= SEUIL else None,
            "ecart": valeurs_realisees[ref] - budget[ref],
        }
        for ref in SOLDES_CLES
    }
    depassements = [l["ref"] for l in lignes if l["statut"] == "depassement"]
    return {"lignes": lignes, "synthese": synthese, "postesEnDepassement": depassements}


# ------------------------------------------------------------------------------------------
# Excel : modèle à remplir et lecture d'un fichier importé
# ------------------------------------------------------------------------------------------

ENTETE = ["Réf.", "Poste du compte de résultat", "Nature", "Budget (FCFA)"]


def modele_excel(postes_existants=None):
    """Classeur à remplir : une ligne par poste du compte de résultat, budget actuel prérempli."""
    postes_existants = postes_existants or {}
    classeur = openpyxl.Workbook()
    feuille = classeur.active
    feuille.title = "Budget"
    feuille.append(ENTETE)
    for cellule in feuille[1]:
        cellule.font = Font(bold=True, color="FFFFFF")
        cellule.fill = PatternFill("solid", fgColor="0D3B56")
        cellule.alignment = Alignment(vertical="center")
    for poste in POSTES_COMPTE_DE_RESULTAT:
        feuille.append([
            poste["ref"],
            poste["libelle"],
            "Produit" if poste["nature"] == "produit" else "Charge",
            postes_existants.get(poste["ref"]),
        ])
    for ligne in feuille.iter_rows(min_row=2, min_col=4, max_col=4):
        ligne[0].number_format = "#,##0"
    feuille.column_dimensions["A"].width = 8
    feuille.column_dimensions["B"].width = 62
    feuille.column_dimensions["C"].width = 10
    feuille.column_dimensions["D"].width = 18
    feuille.freeze_panes = "A2"
    flux = io.BytesIO()
    classeur.save(flux)
    return flux.getvalue()


def _nombre(valeur):
    """Montant d'une cellule, ou None si elle n'en contient pas (vide, libellé, « Charge »…)."""
    if valeur is None or valeur == "" or isinstance(valeur, bool):
        return None
    if isinstance(valeur, (int, float)):
        return float(valeur)
    texte = str(valeur).replace(" ", "").replace("\xa0", "").replace(" ", "").replace(",", ".")
    try:
        return float(texte)
    except ValueError:
        return None


def lire_excel(contenu: bytes):
    """Lit un budget Excel : la colonne des références (TA, RA…) est repérée d'elle-même, le
    montant est la dernière valeur numérique de la ligne (les textes sont ignorés ; une ligne sans
    montant est un poste non budgété). Le modèle fourni par EC Perform se
    relit donc tel quel, mais un fichier du client organisé autrement aussi, tant qu'il porte
    les références SYSCOHADA. Renvoie (postes, avertissements)."""
    try:
        classeur = openpyxl.load_workbook(io.BytesIO(contenu), data_only=True, read_only=True)
    except Exception as exc:  # fichier illisible ou pas un .xlsx
        raise BudgetInvalide("Le fichier n'est pas un classeur Excel (.xlsx) lisible.") from exc
    feuille = classeur.worksheets[0]
    postes, avertissements = {}, []
    for numero, ligne in enumerate(feuille.iter_rows(values_only=True), start=1):
        cellules = list(ligne)
        ref_index = next(
            (i for i, v in enumerate(cellules) if isinstance(v, str) and v.strip().upper() in POSTES | SOLDES),
            None,
        )
        if ref_index is None:
            continue
        ref = cellules[ref_index].strip().upper()
        nombres = [(i, _nombre(v)) for i, v in enumerate(cellules) if i > ref_index]
        nombres = [(i, n) for i, n in nombres if n is not None]
        if not nombres:
            continue
        montant = nombres[-1][1]
        if ref in SOLDES:
            avertissements.append(f"Ligne {numero} : {ref} est un solde, il est recalculé et a été ignoré.")
            continue
        if ref in postes:
            avertissements.append(f"Ligne {numero} : {ref} apparaît plusieurs fois, les montants sont additionnés.")
            postes[ref] += montant
        else:
            postes[ref] = montant
    if not postes:
        raise BudgetInvalide(
            "Aucun poste reconnu : le fichier doit contenir une colonne avec les références du compte de résultat "
            "(TA, RA, RK…) et une colonne de montants. Téléchargez le modèle pour partir d'un fichier au bon format."
        )
    return postes, avertissements
