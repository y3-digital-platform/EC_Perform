"""États financiers d'une mission : lit les balances déposées (Phase 1) et les passe au moteur
etats_financiers_engine. Lecture seule : rien n'est enregistré, les états sont recalculés à chaque
appel à partir des fichiers de balance."""

from fastapi import HTTPException

from app.services.balance_service import _detect_annee, balance_candidates, parse_balance_document
from app.services.etats_financiers_engine import compute_etats_financiers
from app.services.mission_service import get_mission_or_404
from app.services.tableaux_de_bord_engine import compute_indicateurs
from app.services.tft_engine import compute_tft


def _annee(document):
    return _detect_annee(document.get("description", ""), document.get("fileName", ""))


def _choisir_n_moins1(candidates, document_id_n, annee_n):
    """Balance N-1 par défaut : l'exercice précédant N s'il est identifiable, sinon aucune
    (mieux vaut ne pas comparer que comparer à la mauvaise année)."""
    if annee_n is None:
        return None
    for candidate in candidates:
        if candidate["documentId"] != document_id_n and candidate["annee"] == annee_n - 1:
            return candidate["documentId"]
    return None


def appliquer_ajustements(comptes, ajustements):
    """Comptes de la balance après ajustements : chaque ligne {compte, libelle, sens, montant}
    s'ajoute aux mouvements et au solde de clôture du compte (créé s'il est absent de la balance).
    Les comptes d'origine ne sont pas modifiés."""
    par_numero = {}
    resultat = []
    for compte in comptes:
        copie = dict(compte)
        par_numero[copie["numero"]] = copie
        resultat.append(copie)
    for ligne in ajustements:
        numero = str(ligne["compte"]).strip()
        compte = par_numero.get(numero)
        if compte is None:
            compte = {"numero": numero, "libelle": ligne.get("libelle", ""), "debitOuverture": 0.0,
                      "creditOuverture": 0.0, "debitMouvement": 0.0, "creditMouvement": 0.0,
                      "debitCloture": 0.0, "creditCloture": 0.0}
            par_numero[numero] = compte
            resultat.append(compte)
        montant = float(ligne["montant"])
        debit = ligne["sens"] == "Débit"
        compte["debitMouvement" if debit else "creditMouvement"] += montant
        solde = compte["debitCloture"] - compte["creditCloture"] + (montant if debit else -montant)
        compte["debitCloture"], compte["creditCloture"] = max(solde, 0.0), max(-solde, 0.0)
    return resultat


def get_etats_financiers(mission_id: str, document_id_n: str | None, document_id_n_moins1: str | None,
                         ajustements=None):
    """`ajustements` (note de synthèse) : lignes appliquées aux comptes de la balance N avant le
    calcul. Sans ce paramètre, le résultat est celui de l'écran « États financiers »."""
    _, mission = get_mission_or_404(mission_id)
    candidates = balance_candidates(mission)

    if not document_id_n:
        if not candidates:
            raise HTTPException(status_code=404, detail="Aucune balance trouvée pour cette mission")
        document_id_n = candidates[0]["documentId"]

    comptes_n, document_n = parse_balance_document(mission_id, mission, document_id_n, "N")
    if ajustements:
        comptes_n = appliquer_ajustements(comptes_n, ajustements)
    annee_n = _annee(document_n)

    if document_id_n_moins1 is None:
        document_id_n_moins1 = _choisir_n_moins1(candidates, document_id_n, annee_n)
    if document_id_n_moins1 == document_id_n:
        raise HTTPException(status_code=400, detail="Les balances N et N-1 doivent être deux fichiers différents")

    etats_n = compute_etats_financiers(comptes_n)
    resultat = {
        "documentIdN": document_id_n,
        "annee": str(annee_n) if annee_n else document_n.get("description", ""),
        "etats": etats_n,
        "documentIdNMoins1": None,
        "anneeNMoins1": None,
        "etatsNMoins1": None,
    }
    if document_id_n_moins1:
        comptes_n_moins1, document_n_moins1 = parse_balance_document(
            mission_id, mission, document_id_n_moins1, "N-1"
        )
        annee_n_moins1 = _annee(document_n_moins1)
        resultat["documentIdNMoins1"] = document_id_n_moins1
        resultat["anneeNMoins1"] = str(annee_n_moins1) if annee_n_moins1 else document_n_moins1.get("description", "")
        resultat["etatsNMoins1"] = compute_etats_financiers(comptes_n_moins1)
        # TFT N-1 : à partir des colonnes d'ouverture de la balance N-1 elle-même.
        resultat["etatsNMoins1"]["tft"] = compute_tft(comptes_n_moins1)
    else:
        comptes_n_moins1 = None
    # TFT N : colonnes d'ouverture de la balance N, ou à défaut clôture de la balance N-1.
    etats_n["tft"] = compute_tft(comptes_n, comptes_n_moins1)
    return resultat


def get_tableaux_de_bord(mission_id: str, document_id_n: str | None, document_id_n_moins1: str | None):
    """Indicateurs des tableaux de bord, calculés sur les mêmes états financiers que l'écran
    « États financiers ». Les contrôles sont renvoyés avec : un tableau de bord bâti sur une balance
    déséquilibrée ou incomplète doit le dire."""
    resultat = get_etats_financiers(mission_id, document_id_n, document_id_n_moins1)
    etats, etats_n1 = resultat["etats"], resultat["etatsNMoins1"]
    controles = {
        "compteDeResultat": etats["compteDeResultat"]["controle"]["ok"],
        "bilan": etats["bilan"]["controle"]["ok"],
    }
    # Un écart du TFT est signalé dans l'onglet Trésorerie, sans bloquer les autres indicateurs.
    if etats_n1:
        controles["compteDeResultatNMoins1"] = etats_n1["compteDeResultat"]["controle"]["ok"]
        controles["bilanNMoins1"] = etats_n1["bilan"]["controle"]["ok"]
    return {
        "documentIdN": resultat["documentIdN"],
        "annee": resultat["annee"],
        "documentIdNMoins1": resultat["documentIdNMoins1"],
        "anneeNMoins1": resultat["anneeNMoins1"],
        "controles": controles,
        "indicateurs": compute_indicateurs(etats, etats_n1),
    }
