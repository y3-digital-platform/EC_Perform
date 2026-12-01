"""États financiers d'une mission : lit les balances déposées (Phase 1) et les passe au moteur
etats_financiers_engine. Lecture seule : rien n'est enregistré, les états sont recalculés à chaque
appel à partir des fichiers de balance."""

from fastapi import HTTPException

from app.services.balance_service import _detect_annee, balance_candidates, parse_balance_document
from app.services.etats_financiers_engine import compute_etats_financiers
from app.services.mission_service import get_mission_or_404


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


def get_etats_financiers(mission_id: str, document_id_n: str | None, document_id_n_moins1: str | None):
    _, mission = get_mission_or_404(mission_id)
    candidates = balance_candidates(mission)

    if not document_id_n:
        if not candidates:
            raise HTTPException(status_code=404, detail="Aucune balance trouvée pour cette mission")
        document_id_n = candidates[0]["documentId"]

    comptes_n, document_n = parse_balance_document(mission_id, mission, document_id_n, "N")
    annee_n = _annee(document_n)

    if document_id_n_moins1 is None:
        document_id_n_moins1 = _choisir_n_moins1(candidates, document_id_n, annee_n)
    if document_id_n_moins1 == document_id_n:
        raise HTTPException(status_code=400, detail="Les balances N et N-1 doivent être deux fichiers différents")

    resultat = {
        "documentIdN": document_id_n,
        "annee": str(annee_n) if annee_n else document_n.get("description", ""),
        "etats": compute_etats_financiers(comptes_n),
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
    return resultat
