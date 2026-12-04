"""Chiffres de la note de synthèse (slides 3, 8, 9 et 10). Fonctions pures, sans Mongo.

Aucun calcul comptable propre : les agrégats sont lus dans le résultat de
etats_financiers_engine.compute_etats_financiers (via etats_financiers_service.get_etats_financiers,
le même appel que l'écran « États financiers ») et dans tableaux_de_bord_engine.
"""

from app.services.etats_financiers_engine import TOLERANCE
from app.services.tableaux_de_bord_engine import equilibre_financier, variation

# Lignes de la slide 8, dans l'ordre du modèle : (ref, libellé).
AGREGATS = [
    ("XB", "Chiffre d'affaires"),
    ("XC", "Valeur ajoutée"),
    ("XD", "Excédent brut d'exploitation"),
    ("XE", "Résultat d'exploitation"),
    ("XI", "Résultat net"),
    ("CP", "Capitaux propres"),
    ("DD", "Dettes financières"),
    ("TN", "Trésorerie nette"),
]
CHARGES_EXTERNES = ["RG", "RH", "RI", "RJ"]
CLASSES_RESULTAT = ("6", "7", "8")
TYPES_POINT = {
    "ajustement_passe": "Ajustement passé",
    "ajustement_non_passe": "Ajustement non passé",
    "point_attention": "Point d'attention",
    "recommandation": "Recommandation",
}


def valeurs(etats):
    """{ref: montant FCFA} des agrégats d'une période, ou None sans états."""
    if not etats:
        return None
    cr = etats["compteDeResultat"]["valeurs"]
    passif = etats["bilan"]["valeursPassif"]
    out = {ref: cr[ref] for ref in ("XB", "XC", "XD", "XE", "XI")}
    out.update({"CP": passif["CP"], "DD": passif["DD"], "CA": passif["CA"]})
    out["TN"] = equilibre_financier(etats)["tresorerieNette"]
    return out


def agregats(etats_n, etats_n1):
    v, v1 = valeurs(etats_n), valeurs(etats_n1)
    lignes = []
    for ref, libelle in AGREGATS:
        n = v[ref] if v else None
        n1 = v1[ref] if v1 else None
        lignes.append({
            "ref": ref, "libelle": libelle, "n": n, "n1": n1,
            "ecart": (n - n1) if n is not None and n1 is not None else None,
            "variation": variation(n, n1) if n is not None else None,
        })
    return lignes


def controles(etats, periode):
    """Contrôles et avertissements du moteur pour une période (« N » ou « N-1 »)."""
    if not etats:
        return [], []
    out, messages = [], []
    cr, bilan = etats["compteDeResultat"], etats["bilan"]
    for nom, bloc in (("Compte de résultat", cr), ("Bilan", bilan)):
        ctrl = bloc["controle"]
        non_affectes = [c["compte"] for c in bloc.get("comptesNonAffectes") or []]
        detail = "; ".join(bloc.get("avertissements") or [])
        if not ctrl["ok"]:
            message = f"{nom} {periode} : contrôle en échec (écart {ctrl['ecart']:,.0f} FCFA)".replace(",", " ")
            if non_affectes:
                message += f" ; comptes sans poste : {', '.join(non_affectes)}"
            if detail:
                message += f". {detail}"
            out.append({"periode": periode, "etat": nom, "ok": False, "message": message})
        else:
            out.append({"periode": periode, "etat": nom, "ok": True, "message": f"{nom} {periode} : contrôle vérifié"})
        messages.extend(f"{nom} {periode} : {a}" for a in bloc.get("avertissements") or [])
    return out, messages


# --- Ajustements --------------------------------------------------------------------------------


def incidence_resultat(lignes):
    """Incidence sur le résultat d'un ensemble de lignes d'ajustement : crédit - débit des
    comptes des classes 6, 7 et 8."""
    total = 0.0
    for l in lignes:
        if str(l.get("compte", ""))[:1] in CLASSES_RESULTAT:
            montant = float(l.get("montant") or 0)
            total += montant if l.get("sens") == "Crédit" else -montant
    return total


# --- Cascade (slide 9) --------------------------------------------------------------------------


def causes_par_defaut(etats_n, etats_n1):
    """Six causes dont la somme vaut exactement XI N - XI N-1 (charges en positif dans le moteur :
    XI = XC - RK + TJ - RL + XF + XH - RQ - RS)."""
    if not etats_n or not etats_n1:
        return []
    a, b = etats_n["compteDeResultat"]["valeurs"], etats_n1["compteDeResultat"]["valeurs"]

    def d(*refs, signe=1):
        return signe * sum(a[r] - b[r] for r in refs)

    externes = d(*CHARGES_EXTERNES)
    return [
        {"libelle": "Marge sur activité", "montant": d("XC") + externes},
        {"libelle": "Charges de personnel", "montant": d("RK", signe=-1)},
        {"libelle": "Autres charges externes", "montant": -externes},
        {"libelle": "Dotations et provisions", "montant": d("TJ") - d("RL")},
        {"libelle": "Résultat financier et HAO", "montant": d("XF", "XH")},
        {"libelle": "Impôt sur le résultat", "montant": d("RQ", "RS", signe=-1)},
    ]


def cascade(etats_n, etats_n1, causes_saisies=None):
    """Causes retenues (saisies, sinon par défaut) et contrôle de l'équilibre."""
    if not etats_n or not etats_n1:
        return {"disponible": False, "causes": [], "parDefaut": True, "ecart": None, "ok": False,
                "message": "Cascade du résultat impossible sans balance N-1."}
    xi_n = etats_n["compteDeResultat"]["valeurs"]["XI"]
    xi_n1 = etats_n1["compteDeResultat"]["valeurs"]["XI"]
    par_defaut = not causes_saisies
    causes = causes_par_defaut(etats_n, etats_n1) if par_defaut else [
        {"libelle": (c.get("libelle") or "").strip(), "montant": float(c.get("montant") or 0)} for c in causes_saisies
    ]
    ecart = (xi_n - xi_n1) - sum(c["montant"] for c in causes)
    message = None
    if not 3 <= len(causes) <= 6:
        message = f"La cascade doit compter de 3 à 6 causes ({len(causes)} saisies)."
    elif any(not c["libelle"] for c in causes):
        message = "Chaque cause de la cascade doit avoir un libellé."
    elif abs(ecart) >= TOLERANCE:
        message = (f"La somme des causes n'explique pas la variation du résultat net : écart de "
                   f"{ecart:,.0f} FCFA (XI N - XI N-1 = {xi_n - xi_n1:,.0f} FCFA).").replace(",", " ")
    return {"disponible": True, "causes": causes, "parDefaut": par_defaut, "xiN": xi_n, "xiN1": xi_n1,
            "ecart": ecart, "ok": message is None, "message": message}


# --- Points relevés (slide 10) -------------------------------------------------------------------


def total_non_passes(points):
    return sum(p["incidence"] or 0 for p in points if p["type"] == "ajustement_non_passe")
