"""Calcul des états financiers SYSCOHADA révisé à partir d'une balance. Fonctions pures : pas de
dépendance FastAPI / Mongo, comme balance_engine.py.

Entrée : la liste de comptes que renvoie balance_engine.parse_balance_file (clés numero, libelle,
debitCloture, creditCloture, ...). Sortie : des montants NUMÉRIQUES (non formatés), pour que le
même résultat serve à l'écran des états financiers et aux futurs tableaux de bord.
"""

from app.services.etats_financiers_referentiel import (
    CLASSES_DE_BILAN,
    CLASSES_DE_GESTION,
    COLONNE_AMORTISSEMENT,
    NATURE_ACTIF,
    NATURE_COMPTE_DE_RESULTAT,
    NATURE_PASSIF,
    ORDRE_ACTIF,
    ORDRE_COMPTE_DE_RESULTAT,
    ORDRE_PASSIF,
    POSTES_ACTIF,
    POSTES_COMPTE_DE_RESULTAT,
    POSTES_PASSIF,
    SOLDES_COMPTE_DE_RESULTAT,
    TOTAUX_ACTIF,
    TOTAUX_PASSIF,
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


def prefixes_bilan(mapping):
    """(préfixe, entrée) pour chaque entrée Actif / Passif du mapping, du plus long au plus court.
    Même contrôle que pour le compte de résultat : un poste inconnu, ou un poste d'actif utilisé
    comme passif (et inversement), est refusé au démarrage."""
    refs = {NATURE_ACTIF: {p["ref"] for p in POSTES_ACTIF}, NATURE_PASSIF: {p["ref"] for p in POSTES_PASSIF}}
    oppose = {NATURE_ACTIF: NATURE_PASSIF, NATURE_PASSIF: NATURE_ACTIF}
    prefixes = []
    for prefixe, entree in mapping["comptes"].items():
        nature = entree.get("nature")
        if nature not in refs:
            continue
        if entree["ref"] not in refs[nature]:
            raise MappingInvalide(f"Compte {prefixe} : poste {entree['ref']} inconnu à l'{nature.lower()}")
        contraire = entree.get("ref_sens_contraire")
        if contraire and contraire not in refs[oppose[nature]]:
            raise MappingInvalide(f"Compte {prefixe} : poste de sens contraire {contraire} inconnu")
        if entree.get("colonne") == COLONNE_AMORTISSEMENT and nature != NATURE_ACTIF:
            raise MappingInvalide(f"Compte {prefixe} : un amortissement se déduit d'un poste d'actif")
        prefixes.append((prefixe, entree))
    return sorted(prefixes, key=lambda item: len(item[0]), reverse=True)


_MAPPING = charger_mapping()
_PREFIXES = prefixes_compte_de_resultat(_MAPPING)
_PREFIXES_BILAN = prefixes_bilan(_MAPPING)


def entree_bilan_du_compte(numero):
    """Entrée du mapping (Actif / Passif) d'un compte de bilan (préfixe le plus long), ou None."""
    for prefixe, entree in _PREFIXES_BILAN:
        if numero.startswith(prefixe):
            return entree
    return None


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


def _affecter_bilan(entree, solde):
    """(nature, ref, colonne, montant) pour un compte de bilan, selon le sens de son solde.
    solde = débit - crédit. Actif : montant = solde ; passif : montant = -solde."""
    nature, ref = entree["nature"], entree["ref"]
    if entree.get("colonne") == COLONNE_AMORTISSEMENT:
        return NATURE_ACTIF, ref, "amortDepr", -solde
    contraire = entree.get("ref_sens_contraire")
    if contraire:
        if nature == NATURE_ACTIF and solde < 0:
            return NATURE_PASSIF, contraire, "montant", -solde
        if nature == NATURE_PASSIF and solde > 0:
            return NATURE_ACTIF, contraire, "brut", solde
    if nature == NATURE_ACTIF:
        return NATURE_ACTIF, ref, "brut", solde
    return NATURE_PASSIF, ref, "montant", -solde


def compute_bilan(comptes, resultat_net=None):
    """Bilan à partir de la balance. Le résultat net (XI du compte de résultat) vient s'ajouter au
    poste CJ, à côté d'un éventuel solde du compte 13 : ainsi le bilan s'établit aussi bien sur une
    balance avant affectation (classes 6 à 8 soldées dans le résultat) qu'après."""
    if resultat_net is None:
        resultat_net = compute_compte_de_resultat(comptes)["valeurs"]["XI"]

    actif = {p["ref"]: {"brut": 0.0, "amortDepr": 0.0, "comptes": []} for p in POSTES_ACTIF}
    passif = {p["ref"]: {"montant": 0.0, "comptes": []} for p in POSTES_PASSIF}
    non_affectes = []

    for compte in comptes:
        numero = compte["numero"]
        if not numero or numero[0] not in CLASSES_DE_BILAN:
            continue
        solde = _solde_cloture(compte)
        if abs(solde) < TOLERANCE:
            continue
        entree = entree_bilan_du_compte(numero)
        if entree is None:
            non_affectes.append({"compte": numero, "libelle": compte.get("libelle", ""), "solde": solde})
            continue
        nature, ref, colonne, montant = _affecter_bilan(entree, solde)
        cible = actif[ref] if nature == NATURE_ACTIF else passif[ref]
        cible[colonne] += montant
        cible["comptes"].append(
            {"compte": numero, "libelle": compte.get("libelle", ""), "colonne": colonne, "montant": montant}
        )

    passif["CJ"]["montant"] += resultat_net
    passif["CJ"]["comptes"].append(
        {"compte": "XI", "libelle": "Résultat net du compte de résultat", "colonne": "montant", "montant": resultat_net}
    )

    valeurs_actif = {
        ref: {"brut": v["brut"], "amortDepr": v["amortDepr"], "net": v["brut"] - v["amortDepr"]}
        for ref, v in actif.items()
    }
    for total in TOTAUX_ACTIF:
        valeurs_actif[total["ref"]] = {
            col: sum(valeurs_actif[t][col] for t in total["termes"]) for col in ("brut", "amortDepr", "net")
        }
    valeurs_passif = {ref: v["montant"] for ref, v in passif.items()}
    for total in TOTAUX_PASSIF:
        valeurs_passif[total["ref"]] = sum(valeurs_passif[t] for t in total["termes"])

    libelles_actif = {p["ref"]: p["libelle"] for p in POSTES_ACTIF + TOTAUX_ACTIF}
    libelles_passif = {p["ref"]: p["libelle"] for p in POSTES_PASSIF + TOTAUX_PASSIF}
    lignes_actif = [
        {
            "ref": ref,
            "libelle": libelles_actif[ref],
            "type": "poste" if ref in actif else "total",
            **valeurs_actif[ref],
            "comptes": actif[ref]["comptes"] if ref in actif else [],
        }
        for ref in ORDRE_ACTIF
    ]
    lignes_passif = [
        {
            "ref": ref,
            "libelle": libelles_passif[ref],
            "type": "poste" if ref in passif else "total",
            "montant": valeurs_passif[ref],
            "comptes": passif[ref]["comptes"] if ref in passif else [],
        }
        for ref in ORDRE_PASSIF
    ]

    total_actif = valeurs_actif["BZ"]["net"]
    total_passif = valeurs_passif["DZ"]
    ecart = total_actif - total_passif
    avertissements = []
    if non_affectes:
        avertissements.append(
            f"{len(non_affectes)} compte(s) des classes 1 à 5 n'ont pas de poste dans le référentiel : "
            "ils sont exclus du bilan et doivent être affectés avant validation."
        )
    if abs(ecart) >= TOLERANCE and not non_affectes:
        avertissements.append(
            "Le total de l'actif ne correspond pas au total du passif alors que tous les comptes sont affectés : "
            "la balance elle-même n'est probablement pas équilibrée (total des débits différent du total des crédits)."
        )

    return {
        "actif": lignes_actif,
        "passif": lignes_passif,
        "valeursActif": valeurs_actif,
        "valeursPassif": valeurs_passif,
        "comptesNonAffectes": non_affectes,
        "controle": {
            "totalActif": total_actif,
            "totalPassif": total_passif,
            "ecart": ecart,
            "ok": abs(ecart) < TOLERANCE and not non_affectes,
        },
        "avertissements": avertissements,
    }


def compute_etats_financiers(comptes):
    """Compte de résultat et bilan d'une même balance, le résultat net du premier alimentant le
    second. C'est le point d'entrée prévu pour la future route API."""
    compte_de_resultat = compute_compte_de_resultat(comptes)
    bilan = compute_bilan(comptes, compte_de_resultat["valeurs"]["XI"])
    return {"compteDeResultat": compte_de_resultat, "bilan": bilan}
