"""Collecte, en LECTURE SEULE, des données de la note de synthèse.

Seule couche du générateur qui lit Mongo. Les chiffres viennent exclusivement de
etats_financiers_service.get_etats_financiers (même calcul que l'écran « États financiers »), avec,
pour la balance N, les lignes des écritures rattachées aux points « Ajustement passé ». Le résultat
est un dict consommé par note.py, testable sans base.
"""

import re

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException

from app.core.permissions import intervenants
from app.db.session import db
from app.services.client_service import serialize_client
from app.services.cycle_service import CYCLES
from app.services.etats_financiers_service import get_etats_financiers
from app.services.fiche_signaletique_service import _serialize as serialize_fiche
from app.services.rapport import chiffres
from app.services.revision_referentiel import STATUT_CLOTURE

SEVERITES_RETENUES = {"Moyen", "Élevé"}
LIBELLES_CYCLES = {c["code"]: c["libelle"] for c in CYCLES}
ORDRE_CYCLES = {c["code"]: i for i, c in enumerate(CYCLES)}


def nom_employe(e):
    return f"{e.get('prenoms', '')} {e.get('nom', '')}".strip()


def employe(employee_id):
    try:
        return db.employees.find_one({"_id": ObjectId(employee_id)}) if employee_id else None
    except (InvalidId, TypeError):
        return None


def _client(mission):
    try:
        doc = db.clients.find_one({"_id": ObjectId(mission.get("clientId"))})
    except (InvalidId, TypeError):
        doc = None
    return serialize_client(doc) if doc else {}


def _date_cloture(client, annee):
    """« 31/12/2025 » : jour et mois de fin de l'exercice du client (« 01/01 - 31/12 »), année N."""
    if not annee or not str(annee).isdigit():
        return None
    fins = re.findall(r"(\d{1,2})/(\d{1,2})", client.get("exerciceComptable") or "")
    jour, mois = fins[-1] if fins else ("31", "12")
    return f"{int(jour):02d}/{int(mois):02d}/{annee}"


def _document(mission, document_id):
    for categorie in (mission.get("documents") or {}).get("categories") or []:
        for doc in categorie.get("documents") or []:
            if doc.get("id") == document_id:
                return doc
    return {}


def ajustements_phase4(mission_id):
    """{id: ajustement + cycleCode} de toutes les conclusions de la Phase 4."""
    out = {}
    for rev in db.cycle_revisions.find({"missionId": mission_id}, {"code": 1, "conclusion.ajustements": 1}):
        for a in (rev.get("conclusion") or {}).get("ajustements") or []:
            out[a.get("id")] = {**a, "cycleCode": rev["code"]}
    return out


def constats_phase4(mission_id):
    out = []
    for rev in db.cycle_revisions.find({"missionId": mission_id}, {"code": 1, "constats": 1}):
        for c in rev.get("constats") or []:
            out.append({**c, "cycleCode": rev["code"]})
    out.sort(key=lambda c: ORDRE_CYCLES.get(c["cycleCode"], 99))
    return out


def points(saisie, constats, lignes_ecriture):
    """Points de la slide 10 retenus, dans l'ordre des cycles (points hors Phase 4 en fin de cycle,
    ceux sans cycle à la fin). Incidence : calculée depuis l'écriture rattachée, sinon saisie."""
    complements = saisie.get("constats") or {}
    out = []

    def incidence(item):
        if item.get("ecritureId") and item["ecritureId"] in lignes_ecriture:
            return chiffres.incidence_resultat(lignes_ecriture[item["ecritureId"]]), "ecriture"
        if item.get("incidence") is not None:
            return float(item["incidence"]), "saisie"
        return None, None

    for c in constats:
        comp = complements.get(c.get("id")) or {}
        retenu = comp.get("retenu")
        if retenu is None:
            retenu = c.get("severite") in SEVERITES_RETENUES
        if not retenu:
            continue
        montant, source = incidence(comp)
        out.append({
            "origine": "phase4", "id": c.get("id"), "cycleCode": c["cycleCode"],
            "constat": (comp.get("titre") or "").strip() or c.get("constat", ""),
            "type": comp.get("type") or "", "traitement": (comp.get("traitement") or "").strip(),
            "ecritureId": comp.get("ecritureId"), "incidence": montant, "incidenceSource": source,
        })
    for p in saisie.get("pointsAjoutes") or []:
        montant, source = incidence(p)
        out.append({
            "origine": "note", "id": p.get("id"), "cycleCode": p.get("cycleCode"),
            "constat": (p.get("constat") or "").strip(), "type": p.get("type") or "",
            "traitement": (p.get("traitement") or "").strip(), "ecritureId": p.get("ecritureId"),
            "incidence": montant, "incidenceSource": source,
        })
    out.sort(key=lambda p: (ORDRE_CYCLES.get(p["cycleCode"], 99), p["origine"] == "note"))
    return out


DOMAINES_PERIMETRE = {"social": "le social", "fiscal": "le fiscal"}
STATUTS_DANS_MISSION = {"Fait", "En cours", "À faire"}


def coherence_perimetre(saisie):
    """Avertissements (non bloquants) quand le libellé de la mission (couverture) et la slide 4 se
    contredisent : libellé qui mentionne le social ou le fiscal alors que la ligne correspondante
    est « Hors mission », ou ligne dans la mission que le libellé ne mentionne pas. Une ligne sans
    statut n'est pas comparée."""
    libelle = (saisie.get("libelleMission") or "").lower()
    out = []
    for domaine, nom in DOMAINES_PERIMETRE.items():
        # social, sociale(s), sociaux ; fiscal, fiscale(s), fiscaux
        mentionne = re.search(rf"\b{domaine[:-1]}(l|ux)", libelle) is not None
        statuts = {(l.get("statut") or "") for l in saisie.get("livrables") or []
                   if (l.get("domaine") or "").strip().lower().startswith(domaine)}
        if mentionne and "Hors mission" in statuts and not statuts & STATUTS_DANS_MISSION:
            out.append(f"Le libellé de la mission (couverture) mentionne {nom}, mais la ligne « {domaine.capitalize()} » "
                       "de la slide 4 est « Hors mission ».")
        elif not mentionne and statuts & STATUTS_DANS_MISSION:
            out.append(f"La slide 4 inclut {nom} dans la mission, mais le libellé de la mission (couverture) ne le "
                       "mentionne pas.")
    return out


def _chiffres(mission_id, saisie, lignes_passees, avertissements):
    balances = saisie.get("balances") or {}
    doc_n, doc_n1 = balances.get("documentIdN"), balances.get("documentIdNMoins1")
    try:
        resultat = get_etats_financiers(mission_id, doc_n, doc_n1, ajustements=lignes_passees or None)
        base = get_etats_financiers(mission_id, doc_n, doc_n1) if lignes_passees else resultat
    except HTTPException as exc:
        avertissements.append(f"États financiers indisponibles : {exc.detail}")
        return None
    etats_n, etats_n1 = resultat["etats"], resultat["etatsNMoins1"]
    if etats_n1 is None:
        avertissements.append("Aucune balance N-1 retenue : colonnes N-1, variations et cascade non renseignées.")
    ctrl_n, msg_n = chiffres.controles(etats_n, "N")
    ctrl_n1, msg_n1 = chiffres.controles(etats_n1, "N-1")
    return {
        "documentIdN": resultat["documentIdN"],
        "documentIdNMoins1": resultat["documentIdNMoins1"],
        "annee": resultat["annee"],
        "anneeNMoins1": resultat["anneeNMoins1"],
        "agregats": chiffres.agregats(etats_n, etats_n1),
        "valeursN": chiffres.valeurs(etats_n),
        "valeursBase": chiffres.valeurs(base["etats"]),
        "ajustementsPasses": {"nbLignes": len(lignes_passees),
                              "incidence": chiffres.incidence_resultat(lignes_passees)},
        "cascade": chiffres.cascade(etats_n, etats_n1, saisie.get("causes")),
        "causesParDefaut": chiffres.causes_par_defaut(etats_n, etats_n1),
        "controles": ctrl_n + ctrl_n1,
        "messagesMoteur": msg_n + msg_n1,
    }


def _equipe(mission, saisie):
    managers = intervenants(mission, "manager")
    associe = employe(saisie.get("associeId"))
    exclus = {n.lower() for n in managers}
    if associe:
        exclus.add(nom_employe(associe).lower())
    ids = list(dict.fromkeys(
        list(mission.get("equipe") or [])
        + [a.get("assigneA") for a in (mission.get("cycleAssignments") or {}).values() if (a or {}).get("assigneA")]
    ))
    collaborateurs = []
    for employee_id in ids:
        e = employe(employee_id)
        if e and nom_employe(e).lower() not in exclus:
            collaborateurs.append(f"{nom_employe(e)}, {e.get('grade', '')}".strip(", "))
    return {"associe": nom_employe(associe) if associe else None, "chefs": managers, "collaborateurs": collaborateurs}


def _revue_manager(mission_id):
    dates = [((r.get("validations") or {}).get("manager") or {}).get("le")
             for r in db.cycle_revisions.find({"missionId": mission_id}, {"validations": 1})]
    dates = [d for d in dates if d]
    return max(dates) if dates else None


def collecter(mission_id, mission, rapport):
    avertissements = []
    saisie = (rapport or {}).get("saisie") or {}
    client = _client(mission)
    fiche = serialize_fiche(mission)["valeurs"]
    nom_client = (fiche.get("denomination") or "").strip() or client.get("raisonSociale") or ""

    ajustements = ajustements_phase4(mission_id)
    lignes_ecriture = {
        e["id"]: [ajustements[a] for a in e.get("ajustementIds") or [] if a in ajustements]
        for e in saisie.get("ecritures") or [] if e.get("id")
    }
    liste_points = points(saisie, constats_phase4(mission_id), lignes_ecriture)
    lignes_passees = [l for p in liste_points if p["type"] == "ajustement_passe" and p["ecritureId"]
                      for l in lignes_ecriture.get(p["ecritureId"], [])]
    for p in liste_points:
        if p["type"] == "ajustement_passe" and not p["ecritureId"]:
            avertissements.append(
                f"Point « {p['constat'][:60]} » : ajustement passé sans écriture rattachée, son incidence n'est pas "
                "reportée dans les chiffres de la note."
            )

    avertissements.extend(coherence_perimetre(saisie))
    donnees_chiffres = _chiffres(mission_id, saisie, lignes_passees, avertissements)
    annee = (donnees_chiffres or {}).get("annee") or mission.get("exercice", "")
    document_n = _document(mission, (donnees_chiffres or {}).get("documentIdN"))

    revisions = {r["code"]: r.get("statut") for r in db.cycle_revisions.find({"missionId": mission_id}, {"code": 1, "statut": 1})}
    restitution = db.restitutions.find_one({"missionId": mission_id}, {"reunion.date": 1}) or {}
    return {
        "missionId": mission_id,
        "client": nom_client,
        "dateCloture": _date_cloture(client, annee),
        "annee": annee,
        "saisie": saisie,
        "chiffres": donnees_chiffres,
        "points": liste_points,
        "equipe": _equipe(mission, saisie),
        "dates": {
            "receptionBalance": document_n.get("dateReception") if document_n.get("dateReception") not in ("", "-") else None,
            "documentN": document_n.get("description") or document_n.get("fileName") or "",
            "revueManager": _revue_manager(mission_id),
            "reunionRestitution": ((restitution.get("reunion") or {}).get("date")) or None,
        },
        "cyclesNonClotures": [c["code"] for c in CYCLES if revisions.get(c["code"]) != STATUT_CLOTURE],
        "circuit": (rapport or {}).get("circuit") or {},
        "avertissements": avertissements,
    }
