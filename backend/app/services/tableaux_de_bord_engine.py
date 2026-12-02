"""Indicateurs des tableaux de bord, calculés à partir des états financiers (compute_etats_financiers).
Fonctions pures, comme etats_financiers_engine.py : aucun accès à Mongo ni aux fichiers.

Chaque indicateur porte sa valeur N et, si une balance N-1 est disponible, sa valeur N-1.
Un taux dont le dénominateur est nul vaut None (affiché « n.s. ») plutôt qu'une division par zéro
ou un 0 trompeur.
"""

SEUIL = 0.5

# Postes de consommations déduits pour passer de la production à la valeur ajoutée.
CONSOMMATIONS = ["RC", "RD", "RE", "RF", "RG", "RH", "RI", "RJ"]
# Produits d'activité ajoutés à la marge commerciale pour arriver à la valeur ajoutée.
AUTRES_PRODUITS_ACTIVITE = ["TB", "TC", "TD", "TE", "TF", "TG", "TH", "TI"]
COMPOSANTES_CA = ["TA", "TB", "TC", "TD"]


def ratio(numerateur, denominateur):
    if numerateur is None or denominateur is None or abs(denominateur) < SEUIL:
        return None
    return numerateur / denominateur


def variation(valeur, valeur_n1):
    """Variation relative de N-1 à N (0,094 = +9,4 %), ou None si N-1 est absent ou nul."""
    if valeur_n1 is None:
        return None
    return ratio(valeur - valeur_n1, abs(valeur_n1))


def _indicateur(valeur, valeur_n1, libelle, ref=None):
    return {"ref": ref, "libelle": libelle, "n": valeur, "n1": valeur_n1, "variation": variation(valeur, valeur_n1)}


def _taux(numerateur_n, denominateur_n, numerateur_n1, denominateur_n1, libelle):
    return {
        "libelle": libelle,
        "n": ratio(numerateur_n, denominateur_n),
        "n1": ratio(numerateur_n1, denominateur_n1) if denominateur_n1 is not None else None,
    }


def _somme(valeurs, refs):
    return sum(valeurs[ref] for ref in refs)


def compute_indicateurs(etats, etats_n1=None):
    cr = etats["compteDeResultat"]["valeurs"]
    cr1 = etats_n1["compteDeResultat"]["valeurs"] if etats_n1 else None
    libelles = {l["ref"]: l["libelle"] for l in etats["compteDeResultat"]["lignes"]}
    capitaux_propres = etats["bilan"]["valeursPassif"]["CP"]
    capitaux_propres_n1 = etats_n1["bilan"]["valeursPassif"]["CP"] if etats_n1 else None

    def v1(ref):
        return cr1[ref] if cr1 else None

    def v1_somme(refs):
        return _somme(cr1, refs) if cr1 else None

    # ---------------------------------------------------------------- Activité
    composantes = []
    for ref in COMPOSANTES_CA:
        if abs(cr[ref]) >= SEUIL or (cr1 and abs(cr1[ref]) >= SEUIL):
            indicateur = _indicateur(cr[ref], v1(ref), libelles[ref], ref)
            indicateur["part"] = ratio(cr[ref], cr["XB"])
            indicateur["partN1"] = ratio(cr1[ref], cr1["XB"]) if cr1 else None
            composantes.append(indicateur)
    activite = {
        "chiffreAffaires": _indicateur(cr["XB"], v1("XB"), libelles["XB"], "XB"),
        "composantes": composantes,
    }

    # ---------------------------------------------------------------- Marges
    cout_achat = cr["RA"] + cr["RB"]
    cout_achat_n1 = cr1["RA"] + cr1["RB"] if cr1 else None
    consommations = _somme(cr, CONSOMMATIONS)
    consommations_n1 = v1_somme(CONSOMMATIONS)
    poids_charges = []
    for ref in CONSOMMATIONS:
        if abs(cr[ref]) >= SEUIL or (cr1 and abs(cr1[ref]) >= SEUIL):
            poids_charges.append({
                "ref": ref,
                "libelle": libelles[ref],
                "n": cr[ref],
                "n1": v1(ref),
                "part": ratio(cr[ref], cr["XB"]),
                "partN1": ratio(cr1[ref], cr1["XB"]) if cr1 else None,
            })
    marges = {
        "margeCommerciale": _indicateur(cr["XA"], v1("XA"), libelles["XA"], "XA"),
        "tauxMargeCommerciale": _taux(cr["XA"], cr["TA"], v1("XA"), v1("TA"), "Marge commerciale / ventes de marchandises"),
        "valeurAjoutee": _indicateur(cr["XC"], v1("XC"), libelles["XC"], "XC"),
        "tauxValeurAjoutee": _taux(cr["XC"], cr["XB"], v1("XC"), v1("XB"), "Valeur ajoutée / chiffre d'affaires"),
        "coutAchatMarchandises": _indicateur(cout_achat, cout_achat_n1, "Coût d'achat des marchandises vendues"),
        "consommations": _indicateur(consommations, consommations_n1, "Consommations et charges externes"),
        "cascade": [
            {"libelle": libelles["TA"], "montant": cr["TA"], "type": "solde"},
            {"libelle": "Coût d'achat des marchandises vendues", "montant": -cout_achat, "type": "deduction"},
            {"libelle": libelles["XA"], "montant": cr["XA"], "type": "solde"},
            {"libelle": "Autres produits d'activité", "montant": _somme(cr, AUTRES_PRODUITS_ACTIVITE), "type": "ajout"},
            {"libelle": "Consommations et charges externes", "montant": -consommations, "type": "deduction"},
            {"libelle": libelles["XC"], "montant": cr["XC"], "type": "solde"},
        ],
        "poidsCharges": poids_charges,
    }

    # ---------------------------------------------------------------- Rentabilité
    dotations_nettes = cr["RL"] - cr["TJ"]
    rentabilite = {
        "ebe": _indicateur(cr["XD"], v1("XD"), libelles["XD"], "XD"),
        "resultatExploitation": _indicateur(cr["XE"], v1("XE"), libelles["XE"], "XE"),
        "resultatNet": _indicateur(cr["XI"], v1("XI"), libelles["XI"], "XI"),
        "rentabiliteCapitauxPropres": _taux(
            cr["XI"], capitaux_propres, v1("XI"), capitaux_propres_n1, "Résultat net / capitaux propres"
        ),
        "taux": [
            _taux(cr["XC"], cr["XB"], v1("XC"), v1("XB"), "Valeur ajoutée"),
            _taux(cr["XD"], cr["XB"], v1("XD"), v1("XB"), "Excédent brut d'exploitation"),
            _taux(cr["XE"], cr["XB"], v1("XE"), v1("XB"), "Résultat d'exploitation"),
            _taux(cr["XI"], cr["XB"], v1("XI"), v1("XB"), "Résultat net"),
        ],
        "cascade": [
            {"libelle": libelles["XC"], "montant": cr["XC"], "type": "solde"},
            {"libelle": libelles["RK"], "montant": -cr["RK"], "type": "deduction"},
            {"libelle": libelles["XD"], "montant": cr["XD"], "type": "solde"},
            {"libelle": "Dotations nettes des reprises", "montant": -dotations_nettes, "type": "deduction" if dotations_nettes >= 0 else "ajout"},
            {"libelle": libelles["XE"], "montant": cr["XE"], "type": "solde"},
            {"libelle": libelles["XF"], "montant": cr["XF"], "type": "ajout" if cr["XF"] >= 0 else "deduction"},
            {"libelle": libelles["XG"], "montant": cr["XG"], "type": "solde"},
            {"libelle": libelles["XH"], "montant": cr["XH"], "type": "ajout" if cr["XH"] >= 0 else "deduction"},
            {"libelle": "Participation et impôt sur le résultat", "montant": -(cr["RQ"] + cr["RS"]), "type": "deduction"},
            {"libelle": libelles["XI"], "montant": cr["XI"], "type": "solde"},
        ],
    }

    return {
        "activite": activite,
        "marges": marges,
        "rentabilite": rentabilite,
        "tresorerie": compute_tresorerie(etats, etats_n1),
    }


# Achats et services consommés pris pour le délai fournisseurs (montants HT du compte de résultat).
ACHATS_FOURNISSEURS = ["RA", "RC", "RE", "RG", "RH"]
JOURS = 360


def equilibre_financier(etats):
    """Fonds de roulement, besoin en fonds de roulement et trésorerie nette, à partir du bilan.

    FR = ressources stables (DF) - actif immobilisé net (AZ)
    BFR = actif circulant net (BK) - passif circulant (DP)
    TN = trésorerie-actif (BT) - trésorerie-passif (DT)
    FR - BFR = TN + écart de conversion-actif (BU) - écart de conversion-passif (DV) : les écarts
    de conversion sont renvoyés à part pour que l'égalité se vérifie toujours."""
    actif = etats["bilan"]["valeursActif"]
    passif = etats["bilan"]["valeursPassif"]
    return {
        "fondsDeRoulement": passif["DF"] - actif["AZ"]["net"],
        "besoinFondsDeRoulement": actif["BK"]["net"] - passif["DP"],
        "tresorerieNette": actif["BT"]["net"] - passif["DT"],
        "ecartsConversion": actif["BU"]["net"] - passif["DV"],
    }


def delais(etats):
    """Délais moyens en jours, sur montants HT (la TVA n'est pas connue à partir de la balance) :
    clients nets / chiffre d'affaires x 360 ; fournisseurs / achats et services extérieurs x 360."""
    actif = etats["bilan"]["valeursActif"]
    passif = etats["bilan"]["valeursPassif"]
    cr = etats["compteDeResultat"]["valeurs"]
    achats = _somme(cr, ACHATS_FOURNISSEURS)
    jours_clients = ratio(actif["BI"]["net"], cr["XB"])
    jours_fournisseurs = ratio(passif["DJ"], achats)
    return {
        "clients": jours_clients * JOURS if jours_clients is not None else None,
        "fournisseurs": jours_fournisseurs * JOURS if jours_fournisseurs is not None else None,
    }


def compute_tresorerie(etats, etats_n1=None):
    eq = equilibre_financier(etats)
    eq1 = equilibre_financier(etats_n1) if etats_n1 else None
    d = delais(etats)
    d1 = delais(etats_n1) if etats_n1 else None
    actif = etats["bilan"]["valeursActif"]
    passif = etats["bilan"]["valeursPassif"]
    actif1 = etats_n1["bilan"]["valeursActif"] if etats_n1 else None
    passif1 = etats_n1["bilan"]["valeursPassif"] if etats_n1 else None
    libelles_actif = {l["ref"]: l["libelle"] for l in etats["bilan"]["actif"]}
    libelles_passif = {l["ref"]: l["libelle"] for l in etats["bilan"]["passif"]}

    composition = []
    for ref in ("BQ", "BR", "BS"):
        n, n1 = actif[ref]["net"], actif1[ref]["net"] if actif1 else None
        if abs(n) >= SEUIL or (n1 is not None and abs(n1) >= SEUIL):
            composition.append({"ref": ref, "libelle": libelles_actif[ref], "n": n, "n1": n1, "sens": "actif"})
    for ref in ("DQ", "DR"):
        n, n1 = passif[ref], passif1[ref] if passif1 else None
        if abs(n) >= SEUIL or (n1 is not None and abs(n1) >= SEUIL):
            composition.append({"ref": ref, "libelle": libelles_passif[ref], "n": -n, "n1": -n1 if n1 is not None else None, "sens": "passif"})

    def ind(cle, libelle):
        return _indicateur(eq[cle], eq1[cle] if eq1 else None, libelle)

    return {
        "flux": _flux_tft(etats.get("tft"), etats_n1.get("tft") if etats_n1 else None),
        "tresorerieNette": ind("tresorerieNette", "Trésorerie nette"),
        "fondsDeRoulement": ind("fondsDeRoulement", "Fonds de roulement"),
        "besoinFondsDeRoulement": ind("besoinFondsDeRoulement", "Besoin en fonds de roulement"),
        "ecartsConversion": {"n": eq["ecartsConversion"], "n1": eq1["ecartsConversion"] if eq1 else None},
        "delaiClients": {"libelle": "Délai clients (jours)", "n": d["clients"], "n1": d1["clients"] if d1 else None},
        "delaiFournisseurs": {"libelle": "Délai fournisseurs (jours)", "n": d["fournisseurs"], "n1": d1["fournisseurs"] if d1 else None},
        "composition": composition,
    }


FLUX_TFT = ["ZB", "ZC", "ZF", "ZG"]


def _flux_tft(tft, tft_n1=None):
    """Les grands flux du TFT pour le tableau de bord, ou None si le TFT n'est pas disponible."""
    if not tft or not tft.get("disponible"):
        return None
    libelles = {l["ref"]: l["libelle"] for l in tft["lignes"]}
    v1 = tft_n1["valeurs"] if tft_n1 and tft_n1.get("disponible") else None
    return {
        "lignes": [
            {"ref": ref, "libelle": libelles[ref], "n": tft["valeurs"][ref], "n1": v1[ref] if v1 else None}
            for ref in FLUX_TFT
        ],
        "tresorerieDebut": tft["valeurs"]["ZA"],
        "tresorerieFin": tft["valeurs"]["ZH"],
        "controle": tft["controle"],
    }
