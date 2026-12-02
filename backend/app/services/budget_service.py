"""Budget annuel d'une mission : enregistré dans la mission (champ « budget »), comparé au compte
de résultat de la balance N. Saisi par l'équipe Y3, à l'écran ou par import d'un Excel."""

from datetime import datetime, timezone

from fastapi import HTTPException, UploadFile
from fastapi.responses import Response

from app.db.session import db
from app.services.budget_engine import BudgetInvalide, comparer, lire_excel, modele_excel, valider_postes
from app.services.etats_financiers_referentiel import POSTES_COMPTE_DE_RESULTAT
from app.services.etats_financiers_service import get_etats_financiers
from app.services.mission_service import get_mission_or_404

TAILLE_MAX_IMPORT = 5 * 1024 * 1024


def _nom(employee):
    return f"{employee.get('prenoms', '')} {employee.get('nom', '')}".strip() or employee.get("email", "")


def get_budget(mission_id: str, document_id_n: str | None):
    _, mission = get_mission_or_404(mission_id)
    budget = mission.get("budget") or {"postes": {}}
    resultat = {
        "budget": budget,
        "postesReferentiel": [
            {"ref": p["ref"], "libelle": p["libelle"], "nature": p["nature"]} for p in POSTES_COMPTE_DE_RESULTAT
        ],
        "documentIdN": None,
        "annee": None,
        "comparaison": None,
    }
    try:
        etats = get_etats_financiers(mission_id, document_id_n, "")
    except HTTPException as exc:
        if exc.status_code != 404:
            raise
        return resultat  # pas encore de balance : on peut déjà saisir le budget
    resultat["documentIdN"] = etats["documentIdN"]
    resultat["annee"] = etats["annee"]
    if budget["postes"]:
        resultat["comparaison"] = comparer(budget["postes"], etats["etats"]["compteDeResultat"]["valeurs"])
    return resultat


def save_budget(mission_id: str, postes: dict, employee):
    object_id, _ = get_mission_or_404(mission_id)
    try:
        propres = valider_postes(postes)
    except BudgetInvalide as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    budget = {
        "postes": propres,
        "misAJourLe": datetime.now(timezone.utc).isoformat(),
        "misAJourPar": _nom(employee),
    }
    db.missions.update_one({"_id": object_id}, {"$set": {"budget": budget}})
    return budget


def modele(mission_id: str):
    _, mission = get_mission_or_404(mission_id)
    contenu = modele_excel((mission.get("budget") or {}).get("postes"))
    return Response(
        content=contenu,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="modele_budget.xlsx"'},
    )


def importer(mission_id: str, fichier: UploadFile):
    """Lit l'Excel et renvoie les postes trouvés SANS les enregistrer : l'écran les affiche dans le
    formulaire, l'utilisateur vérifie puis enregistre."""
    get_mission_or_404(mission_id)
    contenu = fichier.file.read(TAILLE_MAX_IMPORT + 1)
    if len(contenu) > TAILLE_MAX_IMPORT:
        raise HTTPException(status_code=400, detail="Fichier trop volumineux (5 Mo maximum).")
    try:
        postes, avertissements = lire_excel(contenu)
    except BudgetInvalide as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"postes": postes, "avertissements": avertissements}
