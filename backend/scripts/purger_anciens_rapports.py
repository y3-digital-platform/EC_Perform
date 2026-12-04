"""Purge ponctuelle des rapports finaux de l'ancien format (rapport de restitution de 90 slides),
remplacé par la note de synthèse (Phase 6, décision Q12 du 04/12/2026).

Supprime les documents `rapports` qui ne sont pas au format « note_synthese », et tous leurs fichiers
du bucket GridFS `rapport_fichiers` (versions PPTX, PDF, médias : métadonnée `rapportId`). Les
restitutions client (`restitutions`) et les données des phases 1 à 5 ne sont pas touchées.

    python -m scripts.purger_anciens_rapports              # simulation : liste ce qui serait supprimé
    python -m scripts.purger_anciens_rapports --confirmer  # suppression effective
"""

import argparse

import gridfs

from app.db.session import db
from app.services.rapport_service import BUCKET


def anciens(base):
    return list(base.rapports.find({"format": {"$ne": "note_synthese"}}, {"missionId": 1, "statut": 1, "versions": 1}))


def purger(base, confirmer=False):
    bucket = gridfs.GridFSBucket(base, bucket_name=BUCKET)
    bilan = {"rapports": 0, "fichiers": 0}
    for rapport in anciens(base):
        fichiers = list(base[f"{BUCKET}.files"].find({"metadata.rapportId": str(rapport["_id"])}, {"_id": 1}))
        print(f"- mission {rapport.get('missionId')} : rapport {rapport['_id']} (statut {rapport.get('statut')}, "
              f"{len(rapport.get('versions') or [])} version(s), {len(fichiers)} fichier(s))")
        bilan["rapports"] += 1
        bilan["fichiers"] += len(fichiers)
        if confirmer:
            for f in fichiers:
                bucket.delete(f["_id"])
            base.rapports.delete_one({"_id": rapport["_id"]})
    return bilan


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--confirmer", action="store_true", help="Supprimer effectivement (sinon : simulation)")
    args = parser.parse_args()
    bilan = purger(db, args.confirmer)
    verbe = "supprimé(s)" if args.confirmer else "à supprimer (simulation, relancer avec --confirmer)"
    print(f"{bilan['rapports']} rapport(s) et {bilan['fichiers']} fichier(s) {verbe}.")


if __name__ == "__main__":
    main()
