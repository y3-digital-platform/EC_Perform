"""Calcul des états financiers SYSCOHADA révisé à partir d'une balance. Fonctions pures : pas de
dépendance FastAPI / Mongo, comme balance_engine.py.

Entrée : la liste de comptes que renvoie balance_engine.parse_balance_file (clés numero, libelle,
debitCloture, creditCloture, ...). Sortie : des montants NUMÉRIQUES (non formatés), pour que le
même résultat serve à l'écran des états financiers et aux futurs tableaux de bord.
"""

from app.services.etats_financiers_referentiel import (
    CLASSES_DE_GESTION,
    NATURE_COMPTE_DE_RESULTAT,
    ORDRE_COMPTE_DE_RESULTAT,
    POSTES_COMPTE_DE_RESULTAT,
    SOLDES_COMPTE_DE_RESULTAT,
    charger_mapping,
)

TOLERANCE = 1.0


class MappingInvalide(Exception):
    pass


def prefixes_compte_de_resultat(mapping):
    """(préfixe, poste) pour chaque entrée « Compte de résultat » du mapping, du plus long au plus
    court. Refuse un mapping qui cite un poste absent du référentiel : mieux vaut une erreur au
    démarrage qu'un montant rangé dans un poste qui n'existe pas."""
    postes = {poste["ref"]: poste for poste in POSTES_COMPTE_DE_RESULTAT}
    prefixes = []
    for prefixe, entree in mapping["comptes"].items():
        if entree.get("nature") != NATURE_COMPTE_DE_RESULTAT:
            continue
        if entree["ref"] not in postes:
            raise MappingInvalide(f"Compte {prefixe} : poste {entree['ref']} inconnu du compte de résultat")
        prefixes.append((prefixe, postes[entree["ref"]]))
    return sorted(prefixes, key=lambda item: len(item[0]), reverse=True)


_PREFIXES = prefixes_compte_de_resultat(charger_mapping())


def poste_du_compte(numero):
    """Poste du compte de résultat auquel va un compte (préfixe le plus long), ou None."""
    for prefixe, poste in _PREFIXES:
        if numero.startswith(prefixe):
            return poste
    return None


def _solde_cloture(compte):
    return compte["debitCloture"] - compte["creditCloture"]


def compute_compte_de_resultat(comptes):
    montants = {poste["ref"]: 0.0 for poste in POSTES_COMPTE_DE_RESULTAT}
    detail = {poste["ref"]: [] for poste in POSTES_COMPTE_DE_RESULTAT}
    non_affectes = []
    resultat_par_classes = 0.0
    nb_comptes_gestion_mouvementes = 0

    for compte in comptes:
        numero = compte["numero"]
        if not numero or numero[0] not in CLASSES_DE_GESTION:
            continue
        solde = _solde_cloture(compte)
        if abs(solde) < TOLERANCE:
            continue
        nb_comptes_gestion_mouvementes += 1
        # Résultat net vu globalement : produits (créditeurs) moins charges (débiteurs).
        resultat_par_classes -= solde

        poste = poste_du_compte(numero)
        if poste is None:
            non_affectes.append({"compte": numero, "libelle": compte.get("libelle", ""), "solde": solde})
            continue
        montant = -solde if poste["nature"] == "produit" else solde
        montants[poste["ref"]] += montant
        detail[poste["ref"]].append({"compte": numero, "libelle": compte.get("libelle", ""), "montant": montant})

    valeurs = dict(montants)
    for solde_intermediaire in SOLDES_COMPTE_DE_RESULTAT:
        valeurs[solde_intermediaire["ref"]] = sum(
            signe * valeurs[ref] for signe, ref in solde_intermediaire["termes"]
        )

    libelles = {p["ref"]: p["libelle"] for p in POSTES_COMPTE_DE_RESULTAT}
    libelles.update({s["ref"]: s["libelle"] for s in SOLDES_COMPTE_DE_RESULTAT})
    refs_soldes = {s["ref"] for s in SOLDES_COMPTE_DE_RESULTAT}
    lignes = [
        {
            "ref": ref,
            "libelle": libelles[ref],
            "type": "solde" if ref in refs_soldes else "poste",
            "montant": valeurs[ref],
            "comptes": [] if ref in refs_soldes else detail[ref],
        }
        for ref in ORDRE_COMPTE_DE_RESULTAT
    ]

    # Contrôle : le résultat net reconstitué poste par poste doit égaler le solde global des
    # classes 6, 7 et 8. Un écart vient toujours de comptes non affectés.
    ecart = valeurs["XI"] - resultat_par_classes
    avertissements = []
    if nb_comptes_gestion_mouvementes == 0:
        avertissements.append(
            "Aucun compte des classes 6, 7 ou 8 n'a de solde : la balance semble avoir été établie après "
            "affectation du résultat. Le compte de résultat ne peut pas être établi à partir de cette balance."
        )
    if non_affectes:
        avertissements.append(
            f"{len(non_affectes)} compte(s) des classes 6, 7 ou 8 n'ont pas de poste dans le référentiel : "
            "ils sont exclus du compte de résultat et doivent être affectés avant validation."
        )

    return {
        "lignes": lignes,
        "valeurs": valeurs,
        "comptesNonAffectes": non_affectes,
        "controle": {
            "resultatParPostes": valeurs["XI"],
            "resultatParClasses": resultat_par_classes,
            "ecart": ecart,
            "ok": abs(ecart) < TOLERANCE and not non_affectes and nb_comptes_gestion_mouvementes > 0,
        },
        "avertissements": avertissements,
    }
