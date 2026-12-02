from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel

from app.core.deps import get_current_employee
from app.services import balance_service, budget_service, etats_financiers_service

router = APIRouter(prefix="/missions/{mission_id}", tags=["balances"])


@router.get("/balances")
def get_mission_balances(mission_id: str, employee=Depends(get_current_employee)):
    return balance_service.get_mission_balances(mission_id)


@router.get("/controles/intangibilite")
def get_controle_intangibilite(
    mission_id: str,
    documentIdN: str | None = None,
    documentIdNMoins1: str | None = None,
    employee=Depends(get_current_employee),
):
    return balance_service.get_controle_intangibilite(mission_id, documentIdN, documentIdNMoins1)


@router.get("/controles/coherence")
def get_controle_coherence(
    mission_id: str,
    documentId: str | None = None,
    employee=Depends(get_current_employee),
):
    return balance_service.get_controle_coherence(mission_id, documentId)


@router.get("/etats-financiers")
def get_etats_financiers(
    mission_id: str,
    documentIdN: str | None = None,
    documentIdNMoins1: str | None = None,
    employee=Depends(get_current_employee),
):
    """Compte de résultat et bilan SYSCOHADA révisé de la balance N (et de N-1 si disponible).
    documentIdNMoins1="" : pas de comparaison avec N-1."""
    return etats_financiers_service.get_etats_financiers(mission_id, documentIdN, documentIdNMoins1)


@router.get("/tableaux-de-bord")
def get_tableaux_de_bord(
    mission_id: str,
    documentIdN: str | None = None,
    documentIdNMoins1: str | None = None,
    employee=Depends(get_current_employee),
):
    """Indicateurs Activité, Marges et Rentabilité de la balance N (et de N-1 si disponible)."""
    return etats_financiers_service.get_tableaux_de_bord(mission_id, documentIdN, documentIdNMoins1)



class BudgetUpdate(BaseModel):
    postes: dict[str, float | None]


@router.get("/budget")
def get_budget(mission_id: str, documentIdN: str | None = None, employee=Depends(get_current_employee)):
    """Budget de la mission et, si une balance existe, sa comparaison au réalisé de la balance N."""
    return budget_service.get_budget(mission_id, documentIdN)


@router.put("/budget")
def save_budget(mission_id: str, payload: BudgetUpdate, employee=Depends(get_current_employee)):
    return budget_service.save_budget(mission_id, payload.postes, employee)


@router.get("/budget/modele")
def get_modele_budget(mission_id: str, employee=Depends(get_current_employee)):
    """Modèle Excel à remplir (prérempli avec le budget déjà enregistré)."""
    return budget_service.modele(mission_id)


@router.post("/budget/import")
def import_budget(mission_id: str, fichier: UploadFile = File(...), employee=Depends(get_current_employee)):
    """Lit un budget Excel et renvoie les postes trouvés, sans les enregistrer."""
    return budget_service.importer(mission_id, fichier)
