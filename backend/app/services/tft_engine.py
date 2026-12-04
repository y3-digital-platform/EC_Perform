"""Tableau des flux de trésorerie (TFT), SYSCOHADA révisé, reconstitué à partir de la balance.
Fonctions pures, comme etats_financiers_engine.py.

À FAIRE VALIDER PAR UN AUDITEUR DU CABINET : un TFT ne se lit pas dans une balance, il se
reconstitue. Les règles retenues sont écrites ligne par ligne ci-dessous, et un contrôle compare la
trésorerie de fin calculée par le TFT (ZH) à celle du bilan : tout écart est affiché, jamais caché.

Sources :
- bilan d'ouverture : colonnes d'ouverture de la balance N (mêmes comptes que les mouvements de
  l'exercice) ; à défaut, clôture de la balance N-1 ;
- bilan de clôture et compte de résultat : balance N ;
- flux d'investissement et de financement : mouvements de l'exercice (colonnes débit / crédit).
"""

from app.services.etats_financiers_engine import compute_bilan, compute_compte_de_resultat

TOLERANCE = 1.0

LIBELLES = {
    "ZA": "Trésorerie nette au 1er janvier",
    "FA": "Capacité d'autofinancement globale (CAFG)",
    "FB": "Variation de l'actif circulant HAO",
    "FC": "Variation des stocks",
    "FD": "Variation des créances",
    "FE": "Variation du passif circulant",
    "ZB": "Flux de trésorerie provenant des activités opérationnelles",
    "FF": "Décaissements liés aux acquisitions d'immobilisations incorporelles",
    "FG": "Décaissements liés aux acquisitions d'immobilisations corporelles",
    "FH": "Décaissements liés aux acquisitions d'immobilisations financières",
    "FI": "Encaissements liés aux cessions d'immobilisations incorporelles et corporelles",
    "FJ": "Encaissements liés aux cessions d'immobilisations financières",
    "ZC": "Flux de trésorerie provenant des activités d'investissement",
    "FK": "Augmentations de capital par apports nouveaux",
    "FL": "Subventions d'investissement reçues",
    "FM": "Prélèvements sur le capital",
    "FN": "Dividendes versés",
    "ZD": "Flux de trésorerie provenant des capitaux propres",
    "FO": "Emprunts",
    "FP": "Autres dettes financières diverses",
    "FQ": "Remboursements des emprunts et autres dettes financières",
    "ZE": "Flux de trésorerie provenant des capitaux étrangers",
    "ZF": "Flux de trésorerie provenant des activités de financement",
    "ZG": "Variation de la trésorerie nette de la période",
    "ZH": "Trésorerie nette au 31 décembre",
}

ORDRE = [
    "ZA",
    "FA", "FB", "FC", "FD", "FE", "ZB",
    "FF", "FG", "FH", "FI", "FJ", "ZC",
    "FK", "FL", "FM", "FN", "ZD",
    "FO", "FP", "FQ", "ZE",
    "ZF", "ZG", "ZH",
]
SOUS_TOTAUX = {"ZB", "ZC", "ZD", "ZE", "ZF"}
TOTAUX = {"ZA", "ZG", "ZH"}

# Comptes d'immobilisations « en cours » et avances : leurs crédits de l'exercice sont, pour
# l'essentiel, des transferts vers le compte définitif (déjà compté au débit), pas des cessions.
EN_COURS_INCORPORELLES = ("219",)
EN_COURS_CORPORELLES = ("229", "239", "249", "25")


def _commence(numero, prefixes):
    return any(numero.startswith(p) for p in prefixes)


def _mouvements(comptes, sens, prefixes):
    cle = "debitMouvement" if sens == "debit" else "creditMouvement"
    return sum(c[cle] for c in comptes if _commence(c["numero"], prefixes))


def _solde(comptes, prefixes, colonne="Cloture"):
    """Solde débiteur (débit - crédit) des comptes commençant par l'un des préfixes."""
    return sum(c[f"debit{colonne}"] - c[f"credit{colonne}"] for c in comptes if _commence(c["numero"], prefixes))


def _comptes_ouverture(comptes):
    return [{**c, "debitCloture": c["debitOuverture"], "creditCloture": c["creditOuverture"]} for c in comptes]


def _ouverture_disponible(comptes):
    return any(
        abs(c["debitOuverture"]) >= TOLERANCE or abs(c["creditOuverture"]) >= TOLERANCE
        for c in comptes
        if c["numero"][:1] in "12345"
    )


def _tresorerie_nette(bilan):
    return bilan["valeursActif"]["BT"]["net"] - bilan["valeursPassif"]["DT"]


def _passif_circulant_exploitation(bilan, dividendes_a_payer):
    """Passif circulant hors dettes HAO (fournisseurs d'investissement : flux d'investissement),
    hors provisions à court terme (sans effet sur la trésorerie) et hors dividendes à payer
    (flux de financement)."""
    p = bilan["valeursPassif"]
    return p["DI"] + p["DJ"] + p["DK"] + p["DM"] - dividendes_a_payer


def _reserves_et_resultat(bilan):
    p = bilan["valeursPassif"]
    return p["CF"] + p["CG"] + p["CH"] + p["CJ"]


def compute_tft(comptes, comptes_n_moins1=None):
    cr = compute_compte_de_resultat(comptes)
    v = cr["valeurs"]
    bilan_c = compute_bilan(comptes, v["XI"])

    avertissements = []
    if _ouverture_disponible(comptes):
        source = "ouverture"
        comptes_o = _comptes_ouverture(comptes)
    elif comptes_n_moins1:
        source = "n-1"
        comptes_o = comptes_n_moins1
        avertissements.append(
            "Les colonnes d'ouverture de la balance sont vides : le bilan d'ouverture est pris dans la balance N-1."
        )
    else:
        return {
            "disponible": False,
            "source": None,
            "lignes": [],
            "valeurs": {},
            "controle": None,
            "avertissements": [
                "Le TFT ne peut pas être établi : la balance n'a pas de colonnes d'ouverture et aucune balance N-1 "
                "n'est sélectionnée."
            ],
        }

    bilan_o = compute_bilan(comptes_o)
    if not bilan_o["controle"]["ok"]:
        avertissements.append(
            "Le bilan d'ouverture n'est pas équilibré (écart de "
            f"{bilan_o['controle']['ecart']:,.0f}) : le TFT en hérite.".replace(",", " ")
        )

    a_c, a_o = bilan_c["valeursActif"], bilan_o["valeursActif"]
    p_c, p_o = bilan_c["valeursPassif"], bilan_o["valeursPassif"]

    # Produits et charges HAO encaissables / décaissables, lus compte par compte (classe 8).
    produits = lambda prefixes: -_solde(comptes, prefixes)  # noqa: E731
    charges = lambda prefixes: _solde(comptes, prefixes)  # noqa: E731

    f = {}
    f["ZA"] = _tresorerie_nette(bilan_o)

    # --- Activités opérationnelles
    # CAFG = EBE + produits encaissables - charges décaissables (hors dotations, reprises, cessions).
    f["FA"] = (
        v["XD"] + v["TK"] + v["TM"] + produits(("84", "88"))
        - v["RM"] - charges(("83",)) - v["RQ"] - v["RS"]
    )
    f["FB"] = -(a_c["BA"]["brut"] - a_o["BA"]["brut"])
    f["FC"] = -(a_c["BB"]["brut"] - a_o["BB"]["brut"])
    f["FD"] = -(a_c["BG"]["brut"] - a_o["BG"]["brut"])
    dividendes_a_payer_c = -_solde(comptes, ("465",))
    dividendes_a_payer_o = -_solde(comptes_o, ("465",)) if source == "n-1" else -_solde(comptes, ("465",), "Ouverture")
    f["FE"] = _passif_circulant_exploitation(bilan_c, dividendes_a_payer_c) - _passif_circulant_exploitation(
        bilan_o, dividendes_a_payer_o
    )
    f["ZB"] = f["FA"] + f["FB"] + f["FC"] + f["FD"] + f["FE"]

    # --- Activités d'investissement
    acquisitions_incorporelles = _mouvements(comptes, "debit", ("21",)) - _mouvements(
        comptes, "credit", EN_COURS_INCORPORELLES
    )
    acquisitions_corporelles = _mouvements(comptes, "debit", ("22", "23", "24", "25")) - _mouvements(
        comptes, "credit", EN_COURS_CORPORELLES
    )
    # Une hausse des dettes sur fournisseurs d'investissement (DH) = acquisitions pas encore payées.
    variation_dettes_investissement = p_c["DH"] - p_o["DH"]
    f["FF"] = -acquisitions_incorporelles
    f["FG"] = -(acquisitions_corporelles - variation_dettes_investissement)
    f["FH"] = -_mouvements(comptes, "debit", ("26", "27"))
    f["FI"] = produits(("82",)) - produits(("826",))
    f["FJ"] = produits(("826",)) + _mouvements(comptes, "credit", ("27",))
    f["ZC"] = f["FF"] + f["FG"] + f["FH"] + f["FI"] + f["FJ"]

    # --- Financement par les capitaux propres
    capital_c = p_c["CA"] + p_c["CB"] + p_c["CD"]
    capital_o = p_o["CA"] + p_o["CB"] + p_o["CD"]
    variation_capital = capital_c - capital_o
    f["FK"] = max(variation_capital, 0.0)
    f["FM"] = min(variation_capital, 0.0)
    f["FL"] = _mouvements(comptes, "credit", ("14",))
    # Dividendes attribués = baisse des réserves, report et résultat antérieur (hors résultat N) ;
    # versés = attribués - hausse des dividendes restant à payer (465).
    reserves_o = _reserves_et_resultat(bilan_o)
    reserves_c = _reserves_et_resultat(bilan_c) - v["XI"]
    dividendes_attribues = reserves_o - reserves_c
    f["FN"] = -(dividendes_attribues - (dividendes_a_payer_c - dividendes_a_payer_o))
    f["ZD"] = f["FK"] + f["FL"] + f["FM"] + f["FN"]

    # --- Financement par les capitaux étrangers
    f["FO"] = _mouvements(comptes, "credit", ("16",))
    f["FP"] = _mouvements(comptes, "credit", ("17", "18"))
    f["FQ"] = -_mouvements(comptes, "debit", ("16", "17", "18"))
    f["ZE"] = f["FO"] + f["FP"] + f["FQ"]

    f["ZF"] = f["ZD"] + f["ZE"]
    f["ZG"] = f["ZB"] + f["ZC"] + f["ZF"]
    f["ZH"] = f["ZG"] + f["ZA"]

    tresorerie_bilan = _tresorerie_nette(bilan_c)
    ecart = f["ZH"] - tresorerie_bilan
    if abs(ecart) >= TOLERANCE:
        avertissements.append(
            "La trésorerie de fin calculée par le TFT ne correspond pas à celle du bilan. Causes possibles : "
            "virements internes entre comptes d'immobilisations, incorporation de réserves au capital, opérations "
            "non monétaires (réévaluation, conversion), ou balance déséquilibrée. À analyser avant validation."
        )

    lignes = [
        {
            "ref": ref,
            "libelle": LIBELLES[ref],
            "type": "total" if ref in TOTAUX else "sous-total" if ref in SOUS_TOTAUX else "flux",
            "montant": f[ref],
        }
        for ref in ORDRE
    ]
    return {
        "disponible": True,
        "source": source,
        "lignes": lignes,
        "valeurs": f,
        "controle": {
            "tresorerieCalculee": f["ZH"],
            "tresorerieBilan": tresorerie_bilan,
            "ecart": ecart,
            "ok": abs(ecart) < TOLERANCE,
        },
        "avertissements": avertissements,
    }
