"""Note de synthèse de fin de mission (Phase 6) : document `rapports` (un par mission), versions
stockées dans GridFS, saisie, génération et circuit de validation.

Circuit (statut) : brouillon -> preparee (collaborateur affecté) -> revue (un des managers de la
mission, autre que le préparateur) -> approuvee (associé désigné dans la note : version figée,
lecture seule, PDF). Un rejet, toujours commenté, ramène la note à l'étape précédente.
"""

import io
import logging
import re
import uuid
from datetime import datetime, timedelta, timezone

import gridfs
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from pydantic import ValidationError
from pymongo import ReturnDocument

from app.core.permissions import est_affecte, intervenants
from app.db.session import db
from app.models.rapport import SaisieNote
from app.services.balance_service import balance_candidates
from app.services.cycle_service import CYCLES
from app.services.mission_service import get_mission_or_404
from app.services.rapport import note
from app.services.rapport.donnees import collecter, constats_phase4, nom_employe
from app.services.rapport.remplissage import ZoneIntrouvable
from app.services.revision_service import auteur, now_iso

logger = logging.getLogger(__name__)

BUCKET = "rapport_fichiers"
MIME_PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
STATUTS = ("brouillon", "preparee", "revue", "approuvee")
ORIGINES = ("generation", "edition_onlyoffice", "circuit", "approbation")
GRADES_ASSOCIE = {"associé", "associe"}
# Une session d'édition ONLYOFFICE confirmée (callback statut 1) sans nouvelle de plus de cette
# durée est considérée comme abandonnée (Document Server arrêté, etc.).
SESSION_EXPIRATION = timedelta(hours=12)
# Une config d'éditeur délivrée mais jamais confirmée par le Document Server reste réutilisable
# (même clé pour les collègues qui ouvrent en même temps) pendant ce délai.
SESSION_ATTENTE = timedelta(minutes=10)


def fs():
    return gridfs.GridFSBucket(db, bucket_name=BUCKET)


def _maintenant():
    return datetime.now(timezone.utc)


def _date(valeur):
    try:
        return datetime.fromisoformat(valeur)
    except (TypeError, ValueError):
        return None


# --- Document ---------------------------------------------------------------------------------


def _nouveau(mission_id):
    return {
        "missionId": mission_id,
        "format": "note_synthese",
        "statut": "brouillon",
        "compteurVersion": 0,
        "versions": [],
        "saisie": SaisieNote().model_dump(),
        "saisieVersion": 0,
        "circuit": {"preparee": None, "revue": None, "approuvee": None},
        "historique": [],
        "session": None,
        "pdf": None,
        "createdAt": now_iso(),
    }


def get_rapport_doc(mission_id):
    return db.rapports.find_one_and_update(
        {"missionId": mission_id},
        {"$setOnInsert": _nouveau(mission_id)},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )


def get_rapport_by_id(rapport_id):
    try:
        doc = db.rapports.find_one({"_id": ObjectId(rapport_id)})
    except (InvalidId, TypeError):
        doc = None
    if doc is None:
        raise HTTPException(status_code=404, detail="Note de synthèse introuvable")
    return doc


def derniere_version(rapport):
    return rapport["versions"][-1] if rapport.get("versions") else None


def version_numero(rapport, numero):
    for v in rapport.get("versions") or []:
        if v["numero"] == numero:
            return v
    raise HTTPException(status_code=404, detail="Version introuvable")


def lecture_seule(rapport):
    """Fichier figé pour l'édition : toute étape au-delà du brouillon."""
    return (rapport.get("statut") or "brouillon") != "brouillon"


def session_active(rapport, maintenant=None):
    """Session d'édition en cours (confirmée par le Document Server et récente)."""
    session = rapport.get("session")
    if not session or not session.get("confirmee"):
        return None
    maj = _date(session.get("majLe"))
    if maj is None or (maintenant or _maintenant()) - maj > SESSION_EXPIRATION:
        return None
    return session


def session_reutilisable(rapport, maintenant=None):
    """Session à rejoindre par un nouvel éditeur : active, ou délivrée il y a peu."""
    maintenant = maintenant or _maintenant()
    if session_active(rapport, maintenant):
        return rapport["session"]
    session = rapport.get("session")
    if session and not session.get("confirmee"):
        ouverte = _date(session.get("ouverteLe"))
        if ouverte and maintenant - ouverte <= SESSION_ATTENTE:
            return session
    return None


def a_des_modifications_onlyoffice(rapport):
    """Une version enregistrée depuis ONLYOFFICE existe après la dernière génération."""
    for v in reversed(rapport.get("versions") or []):
        if v["origine"] == "generation":
            return False
        if v["origine"] == "edition_onlyoffice":
            return True
    return False


# --- Fichiers (GridFS) ------------------------------------------------------------------------


def stocker_fichier(contenu, nom, metadata, content_type=MIME_PPTX):
    return fs().upload_from_stream(nom, io.BytesIO(contenu), metadata={**metadata, "contentType": content_type})


def lire_fichier(file_id):
    try:
        flux = fs().open_download_stream(ObjectId(file_id) if not isinstance(file_id, ObjectId) else file_id)
    except (gridfs.errors.NoFile, InvalidId):
        raise HTTPException(status_code=404, detail="Fichier introuvable")
    return flux.read()


def reponse_fichier(contenu, nom, media_type=MIME_PPTX, inline=False):
    disposition = "inline" if inline else "attachment"
    nom_ascii = re.sub(r"[^\w.\-]+", "_", nom, flags=re.ASCII)
    return StreamingResponse(
        io.BytesIO(contenu),
        media_type=media_type,
        headers={"Content-Disposition": f'{disposition}; filename="{nom_ascii}"'},
    )


def nom_fichier(mission, numero, extension="pptx"):
    client = db.clients.find_one({"_id": ObjectId(mission["clientId"])}) if ObjectId.is_valid(mission.get("clientId", "")) else None
    nom = (client or {}).get("raisonSociale") or (client or {}).get("company_name") or "mission"
    return f"Note_synthese_{nom}_{mission.get('exercice', '')}_v{numero}.{extension}"


def ajouter_version(rapport_id, contenu, origine, employe_auteur, metadata_extra=None, statut=None, base=None):
    """Enregistre un fichier comme nouvelle version (numéro attribué atomiquement)."""
    assert origine in ORIGINES
    doc = db.rapports.find_one_and_update(
        {"_id": rapport_id}, {"$inc": {"compteurVersion": 1}}, return_document=ReturnDocument.AFTER
    )
    numero = doc["compteurVersion"]
    file_id = stocker_fichier(contenu, f"note_v{numero}.pptx", {"rapportId": str(rapport_id), "numero": numero})
    version = {
        "numero": numero,
        "date": now_iso(),
        "auteur": employe_auteur,
        "origine": origine,
        "fileId": file_id,
        "taille": len(contenu),
        "baseeSur": base,
        **(metadata_extra or {}),
    }
    sets = {"statut": statut} if statut else {}
    db.rapports.update_one({"_id": rapport_id}, {"$push": {"versions": version}, **({"$set": sets} if sets else {})})
    return version


# --- Droits -----------------------------------------------------------------------------------


def est_manager_mission(employee, mission):
    nom = nom_employe(employee).lower()
    return bool(nom) and nom in {n.lower() for n in intervenants(mission, "manager")}


def _preparateur_id(rapport):
    return (((rapport.get("circuit") or {}).get("preparee") or {}).get("par") or {}).get("id")


def peut_revoir(employee, mission, rapport):
    return est_manager_mission(employee, mission) and _preparateur_id(rapport) != str(employee["_id"])


def est_associe_designe(employee, rapport):
    return ((rapport.get("saisie") or {}).get("associeId") or None) == str(employee["_id"])


def droits(employee, mission, rapport):
    statut = rapport.get("statut") or "brouillon"
    affecte = est_affecte(employee, mission)
    brouillon = statut == "brouillon"
    revoir = statut == "preparee" and peut_revoir(employee, mission, rapport)
    approuver = statut == "revue" and est_associe_designe(employee, rapport)
    return {
        "editer": affecte and brouillon,
        "generer": affecte and brouillon,
        "soumettre": affecte and brouillon,
        "revoir": revoir,
        "approuver": approuver,
        "rejeter": revoir or approuver,
    }


def _cycles_non_clotures(mission_id):
    statuts = {r["code"]: r.get("statut") for r in db.cycle_revisions.find({"missionId": mission_id}, {"code": 1, "statut": 1})}
    return [{"code": c["code"], "libelle": c["libelle"]} for c in CYCLES if statuts.get(c["code"]) != "cloture"]


def _serialize_version(v):
    return {k: (str(val) if isinstance(val, ObjectId) else val) for k, val in v.items() if k != "fileId"} | {
        "fichier": True
    }


def serialize(rapport, mission, employee):
    session = session_active(rapport)
    associe = (rapport.get("saisie") or {}).get("associeId")
    return {
        "id": str(rapport["_id"]),
        "missionId": rapport["missionId"],
        "statut": rapport.get("statut") or "brouillon",
        "versions": [_serialize_version(v) for v in reversed(rapport.get("versions") or [])],
        "derniereVersion": (derniere_version(rapport) or {}).get("numero"),
        "modificationsOnlyoffice": a_des_modifications_onlyoffice(rapport),
        "sessionEdition": {"utilisateurs": session.get("utilisateurs") or [], "depuis": session.get("ouverteLe")}
        if session
        else None,
        "cyclesNonClotures": _cycles_non_clotures(rapport["missionId"]),
        "circuit": rapport.get("circuit") or {},
        "historique": list(reversed(rapport.get("historique") or [])),
        "managers": intervenants(mission, "manager"),
        "associeDesigne": associe,
        "pdf": bool((rapport.get("pdf") or {}).get("fileId")),
        "pdfErreur": (rapport.get("pdf") or {}).get("erreur"),
        "derniereGeneration": rapport.get("derniereGeneration"),
        "saisieMajLe": rapport.get("saisieMajLe"),
        "droits": droits(employee, mission, rapport),
    }


def get_rapport(mission_id, employee):
    _, mission = get_mission_or_404(mission_id)
    return serialize(get_rapport_doc(mission_id), mission, employee)


# --- Génération -------------------------------------------------------------------------------


def construire(mission_id, mission, rapport):
    """Génère le PPTX sans l'enregistrer : (octets, résumé)."""
    return note.generer(collecter(mission_id, mission, rapport))


def generer(mission_id, employee, force=False):
    _, mission = get_mission_or_404(mission_id)
    rapport = get_rapport_doc(mission_id)
    if lecture_seule(rapport):
        raise HTTPException(status_code=409, detail="La note est soumise au circuit de validation : elle ne peut plus être régénérée.")
    if not droits(employee, mission, rapport)["generer"]:
        raise HTTPException(status_code=403, detail="Réservé aux collaborateurs affectés à la mission.")
    session = session_active(rapport)
    if session:
        noms = ", ".join(u.get("name", "") for u in session.get("utilisateurs") or []) or "un collaborateur"
        raise HTTPException(
            status_code=409,
            detail={
                "code": "edition_en_cours",
                "message": f"La note est ouverte dans l'éditeur ({noms}). Fermez l'éditeur pour que les "
                "modifications soient enregistrées avant de régénérer.",
            },
        )
    if a_des_modifications_onlyoffice(rapport) and not force:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "modifications_onlyoffice",
                "message": "Des modifications ont été faites dans l'éditeur depuis la dernière génération. "
                "Régénérer crée une nouvelle version à partir des données d'EC Perform : ces modifications "
                "n'y figureront pas (elles restent consultables dans les versions précédentes).",
            },
        )

    contenu, resume = construire(mission_id, mission, rapport)
    base = (derniere_version(rapport) or {}).get("numero")
    version = ajouter_version(
        rapport["_id"], contenu, "generation", auteur(employee),
        {"brouillon": resume["brouillon"], "nbSlides": resume["nbSlides"], "force": bool(force)},
        base=base,
    )
    db.rapports.update_one(
        {"_id": rapport["_id"]},
        {"$set": {"session": None, "derniereGeneration": {
            "le": version["date"], "par": version["auteur"], "avertissements": resume["avertissements"],
            "saisieVersion": rapport.get("saisieVersion", 0),
            "zonesACompleter": resume["zonesACompleter"], "nbSlides": resume["nbSlides"]}}},
    )
    rapport = db.rapports.find_one({"_id": rapport["_id"]})
    return {**serialize(rapport, mission, employee), "generation": resume}


def telecharger(mission_id, numero, employee):
    _, mission = get_mission_or_404(mission_id)
    rapport = get_rapport_doc(mission_id)
    version = version_numero(rapport, numero)
    return reponse_fichier(lire_fichier(version["fileId"]), nom_fichier(mission, numero))


# --- Contrôles bloquants et aperçu ------------------------------------------------------------


def controles_bloquants(mission_id, mission, rapport, data=None):
    """Motifs qui interdisent la soumission en revue (et l'approbation). Liste vide = rien ne bloque."""
    motifs = []
    derniere = derniere_version(rapport)
    if derniere is None:
        return ["Aucune version de la note : générez-la avant de la soumettre."]
    if session_active(rapport):
        motifs.append("La note est ouverte dans l'éditeur : fermez-le pour enregistrer les dernières modifications.")
    generation = rapport.get("derniereGeneration") or {}
    if generation.get("saisieVersion", 0) != rapport.get("saisieVersion", 0):
        motifs.append("La saisie a été modifiée depuis la dernière génération : régénérez la note.")
    zones = note.crochets(lire_fichier(derniere["fileId"]))
    if zones:
        motifs.append(f"Zones encore à compléter (« [ ») : {', '.join(zones)}.")
    data = data or collecter(mission_id, mission, rapport)
    ch = data.get("chiffres")
    if ch is None:
        motifs.append("États financiers indisponibles : aucune balance N exploitable.")
    else:
        motifs.extend(c["message"] for c in ch["controles"] if not c["ok"])
        if not ch["cascade"]["ok"]:
            motifs.append(ch["cascade"]["message"])
    return motifs


def _propositions_decisions(data):
    out = []
    for p in data["points"]:
        if p["type"] == "ajustement_non_passe":
            montant = note.m(p["incidence"], signe=True) if p["incidence"] is not None else "montant à préciser"
            out.append(f"Ajustement non passé à arbitrer : {p['constat']} ({montant} M FCFA sur le résultat)")
    ch = data.get("chiffres") or {}
    cp = next((a["n"] for a in ch.get("agregats") or [] if a["ref"] == "CP"), None)
    capital = (ch.get("valeursN") or {}).get("CA")
    if cp is not None and capital and cp < capital / 2:
        out.append("Capitaux propres inférieurs à la moitié du capital social : point à porter au compte rendu au client "
                   "(art. 664 et s. de l'AUSCGIE pour la SA, art. 371 pour la SARL).")
    return out


def apercu(mission_id, employee):
    """Ce que la note contiendra, et ce qui bloque : chiffres, contrôles du moteur, cascade, points."""
    _, mission = get_mission_or_404(mission_id)
    rapport = get_rapport_doc(mission_id)
    data = collecter(mission_id, mission, rapport)
    return {
        "chiffres": data["chiffres"],
        "points": data["points"],
        "equipe": data["equipe"],
        "dates": data["dates"],
        "client": data["client"],
        "dateCloture": data["dateCloture"],
        "avertissements": data["avertissements"] + ((data["chiffres"] or {}).get("messagesMoteur") or []),
        "propositionsDecisions": _propositions_decisions(data),
        "bloquants": controles_bloquants(mission_id, mission, rapport, data) if rapport.get("versions") else [],
    }


# --- Circuit de validation --------------------------------------------------------------------


def _ecrire_circuit_fichier(rapport, circuit, employee, origine, statut):
    """Nouvelle version : la dernière, avec les noms et dates du circuit réécrits."""
    derniere = derniere_version(rapport)
    try:
        contenu = note.maj_circuit(lire_fichier(derniere["fileId"]), circuit)
    except ZoneIntrouvable as exc:
        raise HTTPException(
            status_code=409,
            detail=f"{exc} : elle a été supprimée ou renommée dans l'éditeur. Régénérez la note ou rétablissez la zone.",
        )
    return ajouter_version(rapport["_id"], contenu, origine, auteur(employee), statut=statut, base=derniere["numero"])


def _transition(rapport, de, vers, sets, historique):
    updated = db.rapports.find_one_and_update(
        {"_id": rapport["_id"], "statut": de},
        {"$set": {"statut": vers, **sets}, "$push": {"historique": historique}},
        return_document=ReturnDocument.AFTER,
    )
    if updated is None:
        raise HTTPException(status_code=409, detail="La note a changé d'étape entre-temps : rechargez la page.")
    return updated


def soumettre(mission_id, employee):
    _, mission = get_mission_or_404(mission_id)
    rapport = get_rapport_doc(mission_id)
    if (rapport.get("statut") or "brouillon") != "brouillon":
        raise HTTPException(status_code=409, detail="La note n'est pas au stade du brouillon.")
    if not est_affecte(employee, mission):
        raise HTTPException(status_code=403, detail="Réservé aux collaborateurs affectés à la mission.")
    motifs = controles_bloquants(mission_id, mission, rapport)
    if motifs:
        raise HTTPException(status_code=409, detail={"code": "controles", "message": "La note ne peut pas être soumise en revue.",
                                                     "motifs": motifs})
    etape = {"par": auteur(employee), "le": now_iso()}
    circuit = {**(rapport.get("circuit") or {}), "preparee": etape, "revue": None, "approuvee": None}
    _ecrire_circuit_fichier(rapport, circuit, employee, "circuit", None)
    _transition(rapport, "brouillon", "preparee", {"circuit": circuit},
                {"action": "soumission", "par": etape["par"], "le": etape["le"], "de": "brouillon", "vers": "preparee"})
    return get_rapport(mission_id, employee)


def valider_revue(mission_id, employee):
    _, mission = get_mission_or_404(mission_id)
    rapport = get_rapport_doc(mission_id)
    if rapport.get("statut") != "preparee":
        raise HTTPException(status_code=409, detail="La note n'est pas en attente de revue.")
    if not est_manager_mission(employee, mission):
        raise HTTPException(status_code=403, detail="La revue est réservée aux managers désignés sur la mission.")
    if _preparateur_id(rapport) == str(employee["_id"]):
        raise HTTPException(status_code=403, detail="La personne qui a préparé la note ne peut pas la revoir.")
    etape = {"par": auteur(employee), "le": now_iso()}
    circuit = {**rapport["circuit"], "revue": etape}
    _ecrire_circuit_fichier(rapport, circuit, employee, "circuit", None)
    _transition(rapport, "preparee", "revue", {"circuit": circuit},
                {"action": "revue", "par": etape["par"], "le": etape["le"], "de": "preparee", "vers": "revue"})
    return get_rapport(mission_id, employee)


def approuver(mission_id, employee, convertir_pdf=None):
    """Fige la note (lecture seule) ; `convertir_pdf(rapport, version) -> octets` : export PDF
    (ONLYOFFICE). Un échec du PDF n'empêche pas l'approbation : il est signalé et peut être relancé."""
    _, mission = get_mission_or_404(mission_id)
    rapport = get_rapport_doc(mission_id)
    if rapport.get("statut") != "revue":
        raise HTTPException(status_code=409, detail="La note n'est pas en attente d'approbation.")
    if not est_associe_designe(employee, rapport):
        raise HTTPException(status_code=403, detail="L'approbation est réservée à l'associé signataire désigné dans la note.")
    motifs = controles_bloquants(mission_id, mission, rapport)
    if motifs:
        raise HTTPException(status_code=409, detail={"code": "controles", "message": "La note ne peut pas être approuvée.",
                                                     "motifs": motifs})
    etape = {"par": auteur(employee), "le": now_iso()}
    circuit = {**rapport["circuit"], "approuvee": etape}
    version = _ecrire_circuit_fichier(rapport, circuit, employee, "approbation", None)
    _transition(rapport, "revue", "approuvee", {"circuit": circuit, "session": None, "approbation": {
        "le": etape["le"], "par": etape["par"], "version": version["numero"]}},
        {"action": "approbation", "par": etape["par"], "le": etape["le"], "de": "revue", "vers": "approuvee"})
    rapport = db.rapports.find_one({"_id": rapport["_id"]})
    if convertir_pdf:
        exporter_pdf(rapport, mission, convertir_pdf)
    return get_rapport(mission_id, employee)


def rejeter(mission_id, employee, commentaire):
    _, mission = get_mission_or_404(mission_id)
    rapport = get_rapport_doc(mission_id)
    commentaire = (commentaire or "").strip()
    if not commentaire:
        raise HTTPException(status_code=400, detail="Un commentaire est obligatoire pour rejeter la note.")
    statut = rapport.get("statut")
    if statut == "preparee":
        if not peut_revoir(employee, mission, rapport):
            raise HTTPException(status_code=403, detail="Le rejet en revue est réservé aux managers de la mission (hors préparateur).")
        vers, circuit = "brouillon", {**rapport["circuit"], "preparee": None, "revue": None}
    elif statut == "revue":
        if not est_associe_designe(employee, rapport):
            raise HTTPException(status_code=403, detail="Le rejet à l'approbation est réservé à l'associé signataire désigné.")
        vers, circuit = "preparee", {**rapport["circuit"], "revue": None}
    else:
        raise HTTPException(status_code=409, detail="Aucune étape du circuit à rejeter.")
    par, le = auteur(employee), now_iso()
    _ecrire_circuit_fichier(rapport, circuit, employee, "circuit", None)
    _transition(rapport, statut, vers, {"circuit": circuit},
                {"action": "rejet", "par": par, "le": le, "de": statut, "vers": vers, "commentaire": commentaire})
    return get_rapport(mission_id, employee)


# --- PDF --------------------------------------------------------------------------------------


def exporter_pdf(rapport, mission, convertir_pdf):
    version = derniere_version(rapport)
    try:
        contenu = convertir_pdf(rapport, version)
        file_id = stocker_fichier(contenu, f"note_v{version['numero']}.pdf",
                                  {"rapportId": str(rapport["_id"]), "numero": version["numero"]}, "application/pdf")
        pdf = {"fileId": file_id, "version": version["numero"], "le": now_iso(), "erreur": None}
    except Exception as exc:  # conversion indisponible : l'approbation reste valable
        logger.exception("Export PDF de la note %s impossible", rapport["_id"])
        pdf = {"fileId": None, "version": version["numero"], "le": now_iso(), "erreur": f"Export PDF impossible : {exc}"}
    db.rapports.update_one({"_id": rapport["_id"]}, {"$set": {"pdf": pdf}})


def relancer_pdf(mission_id, employee, convertir_pdf):
    _, mission = get_mission_or_404(mission_id)
    rapport = get_rapport_doc(mission_id)
    if rapport.get("statut") != "approuvee":
        raise HTTPException(status_code=409, detail="Le PDF est produit à l'approbation de la note.")
    if not est_affecte(employee, mission) and not est_associe_designe(employee, rapport):
        raise HTTPException(status_code=403, detail="Action réservée aux collaborateurs affectés à la mission.")
    exporter_pdf(rapport, mission, convertir_pdf)
    return serialize(db.rapports.find_one({"_id": rapport["_id"]}), mission, employee)


def telecharger_pdf(mission_id, employee):
    _, mission = get_mission_or_404(mission_id)
    rapport = get_rapport_doc(mission_id)
    pdf = rapport.get("pdf") or {}
    if not pdf.get("fileId"):
        raise HTTPException(status_code=404, detail="Aucun PDF disponible")
    return reponse_fichier(lire_fichier(pdf["fileId"]), nom_fichier(mission, pdf["version"], "pdf"), "application/pdf")


# --- Saisie -----------------------------------------------------------------------------------


def _referentiels(mission_id, mission):
    constats = [{k: c.get(k) for k in ("id", "famille", "constat", "severite", "recommandation")} | {"cycleCode": c["cycleCode"]}
                for c in constats_phase4(mission_id)]
    ajustements = []
    ordre = {c["code"]: i for i, c in enumerate(CYCLES)}
    for rev in db.cycle_revisions.find({"missionId": mission_id}, {"code": 1, "conclusion.ajustements": 1}):
        for a in (rev.get("conclusion") or {}).get("ajustements") or []:
            ajustements.append({k: a.get(k) for k in ("id", "compte", "libelle", "sens", "montant")} | {"cycleCode": rev["code"]})
    ajustements.sort(key=lambda a: ordre.get(a["cycleCode"], 99))
    associes = [{"id": str(e["_id"]), "nom": nom_employe(e)}
                for e in db.employees.find({"grade": {"$regex": "^associ[ée]$", "$options": "i"}}, {"nom": 1, "prenoms": 1})]
    return {
        "cycles": [{"code": c["code"], "libelle": c["libelle"]} for c in CYCLES],
        "constats": constats,
        "ajustements": ajustements,
        "balances": balance_candidates(mission),
        "associes": sorted(associes, key=lambda a: a["nom"]),
    }


def get_saisie(mission_id, employee):
    _, mission = get_mission_or_404(mission_id)
    rapport = get_rapport_doc(mission_id)
    return {
        "saisie": SaisieNote.model_validate(rapport.get("saisie") or {}).model_dump(),
        "version": rapport.get("saisieVersion", 0),
        "modifiable": not lecture_seule(rapport) and est_affecte(employee, mission),
        "referentiels": _referentiels(mission_id, mission),
    }


def _avec_ids(items):
    return [{**i, "id": i.get("id") or uuid.uuid4().hex} for i in items]


def _normaliser(saisie: SaisieNote, mission_id):
    """Ids manquants, références valides (cycles, associé, écritures), écritures équilibrées."""
    data = saisie.model_dump()
    codes = {c["code"] for c in CYCLES}
    if data["associeId"]:
        e = db.employees.find_one({"_id": ObjectId(data["associeId"])}) if ObjectId.is_valid(data["associeId"]) else None
        if e is None or (e.get("grade") or "").strip().lower() not in GRADES_ASSOCIE:
            raise HTTPException(status_code=400, detail="L'associé signataire doit être un employé de grade Associé.")
    for p in data["pointsAjoutes"]:
        if p["cycleCode"] and p["cycleCode"] not in codes:
            raise HTTPException(status_code=400, detail=f"Cycle inconnu : {p['cycleCode']}")
    data["pointsAjoutes"] = _avec_ids(data["pointsAjoutes"])

    ajustements = {}
    for rev in db.cycle_revisions.find({"missionId": mission_id}, {"code": 1, "conclusion.ajustements": 1}):
        for a in (rev.get("conclusion") or {}).get("ajustements") or []:
            ajustements[a.get("id")] = {**a, "cycleCode": rev["code"]}
    deja = set()
    for e in data["ecritures"]:
        if e["cycleCode"] not in codes:
            raise HTTPException(status_code=400, detail=f"Cycle inconnu : {e['cycleCode']}")
        if not e["ajustementIds"]:
            raise HTTPException(status_code=400, detail=f"L'écriture « {e['libelle']} » ne contient aucune ligne.")
        debit = credit = 0.0
        for aid in e["ajustementIds"]:
            a = ajustements.get(aid)
            if a is None or a["cycleCode"] != e["cycleCode"]:
                raise HTTPException(status_code=400, detail=f"Ajustement introuvable dans le cycle {e['cycleCode']}.")
            if aid in deja:
                raise HTTPException(status_code=400, detail="Un ajustement ne peut appartenir qu'à une seule écriture.")
            deja.add(aid)
            if a.get("sens") == "Débit":
                debit += float(a.get("montant") or 0)
            else:
                credit += float(a.get("montant") or 0)
        if abs(debit - credit) >= 0.5:
            raise HTTPException(
                status_code=400,
                detail=f"L'écriture « {e['libelle'] or 'sans libellé'} » n'est pas équilibrée "
                f"(débit {debit:,.0f}, crédit {credit:,.0f}).".replace(",", " "),
            )
    data["ecritures"] = _avec_ids(data["ecritures"])

    ids_ecritures = {e["id"] for e in data["ecritures"]}
    rattachees = [c["ecritureId"] for c in data["constats"].values() if c["ecritureId"]] + [
        p["ecritureId"] for p in data["pointsAjoutes"] if p["ecritureId"]]
    if any(eid not in ids_ecritures for eid in rattachees):
        raise HTTPException(status_code=400, detail="Un point est rattaché à une écriture inexistante.")
    if len(rattachees) != len(set(rattachees)):
        raise HTTPException(status_code=400, detail="Une écriture ne peut être rattachée qu'à un seul point.")
    return data


def update_saisie(mission_id, saisie_brute, version, employee):
    _, mission = get_mission_or_404(mission_id)
    rapport = get_rapport_doc(mission_id)
    if lecture_seule(rapport):
        raise HTTPException(status_code=409, detail="La note est dans le circuit de validation : la saisie n'est plus modifiable.")
    if not est_affecte(employee, mission):
        raise HTTPException(status_code=403, detail="Réservé aux collaborateurs affectés à la mission.")
    try:
        saisie = SaisieNote.model_validate(saisie_brute)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=[{"loc": e["loc"], "msg": e["msg"]} for e in exc.errors()])
    data = _normaliser(saisie, mission_id)
    updated = db.rapports.find_one_and_update(
        {"_id": rapport["_id"], "saisieVersion": version, "statut": "brouillon"},
        {"$set": {"saisie": data, "saisieMajLe": now_iso(), "saisieMajPar": auteur(employee)},
         "$inc": {"saisieVersion": 1}},
        return_document=ReturnDocument.AFTER,
    )
    if updated is None:
        raise HTTPException(
            status_code=409,
            detail="La saisie a été modifiée entre-temps par un autre utilisateur. Rechargez pour récupérer la dernière version.",
        )
    return get_saisie(mission_id, employee)
