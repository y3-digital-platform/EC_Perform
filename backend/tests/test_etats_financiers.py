"""Tests du compte de résultat SYSCOHADA (fonctions pures, sans Mongo).

Balance fictive SAVEDO SA, montants en millions de FCFA, construite pour que chaque solde
intermédiaire tombe sur une valeur connue d'avance (les mêmes que la maquette des tableaux de bord).
"""

import pytest

from app.services.etats_financiers_engine import (
    MappingInvalide,
    compute_bilan,
    compute_compte_de_resultat,
    compute_etats_financiers,
    poste_du_compte,
    prefixes_bilan,
    prefixes_compte_de_resultat,
)
from app.services.etats_financiers_referentiel import charger_mapping


def compte(numero, debit=0.0, credit=0.0, libelle=""):
    return {
        "numero": numero,
        "libelle": libelle,
        "debitOuverture": 0.0,
        "creditOuverture": 0.0,
        "debitMouvement": debit,
        "creditMouvement": credit,
        "debitCloture": debit,
        "creditCloture": credit,
    }


BALANCE_SAVEDO = [
    # Comptes de bilan : ne doivent jamais entrer dans le compte de résultat.
    compte("101000", credit=500),
    compte("521100", debit=185),
    compte("411000", debit=400),
    # Activité commerciale
    compte("701100", credit=1850),
    compte("601100", debit=1300),
    compte("603100", credit=5),  # stock de marchandises en hausse : RB négatif
    # Production vendue et autres produits d'exploitation
    compte("705000", credit=500),
    compte("706000", credit=120),
    compte("707000", credit=30),
    compte("758000", credit=15),
    compte("781000", credit=5),
    # Consommations
    compte("602000", debit=100),
    compte("604000", debit=30),
    compte("605000", debit=10),
    compte("611000", debit=45),
    compte("622000", debit=150),
    compte("632000", debit=60),
    compte("641000", debit=38),
    compte("658000", debit=12),
    # Personnel, amortissements
    compte("661000", debit=410),
    compte("791000", credit=5),
    compte("681000", debit=95),
    # Financier
    compte("771000", credit=3),
    compte("671000", debit=45),
    # HAO et impôt (classe 8)
    compte("821000", credit=20),
    compte("812000", debit=14),
    compte("891000", debit=61),
]


def test_soldes_intermediaires():
    v = compute_compte_de_resultat(BALANCE_SAVEDO)["valeurs"]
    attendu = {
        "TA": 1850, "RA": 1300, "RB": -5, "XA": 555,
        "TC": 620, "TD": 30, "XB": 2500,
        "RC": 100, "RE": 40, "RG": 45, "RH": 210, "RI": 38, "RJ": 12, "XC": 780,
        "RK": 410, "XD": 370,
        "TJ": 5, "RL": 95, "XE": 280,
        "TK": 3, "RM": 45, "XF": -42,
        "XG": 238,
        "TN": 20, "RO": 14, "XH": 6,
        "RS": 61, "XI": 183,
    }
    for ref, montant in attendu.items():
        assert v[ref] == pytest.approx(montant), ref


def test_controle_resultat_par_classes():
    resultat = compute_compte_de_resultat(BALANCE_SAVEDO)
    assert resultat["controle"]["ok"] is True
    assert resultat["controle"]["resultatParClasses"] == pytest.approx(183)
    assert resultat["comptesNonAffectes"] == []
    assert resultat["avertissements"] == []


def test_ordre_et_detail_des_lignes():
    lignes = compute_compte_de_resultat(BALANCE_SAVEDO)["lignes"]
    refs = [ligne["ref"] for ligne in lignes]
    assert refs[:4] == ["TA", "RA", "RB", "XA"]
    assert refs[-1] == "XI"
    rh = next(ligne for ligne in lignes if ligne["ref"] == "RH")
    assert sorted(c["compte"] for c in rh["comptes"]) == ["622000", "632000"]
    xi = next(ligne for ligne in lignes if ligne["ref"] == "XI")
    assert xi["type"] == "solde" and xi["comptes"] == []


@pytest.mark.parametrize(
    "numero, ref",
    [
        ("603100", "RB"), ("603200", "RD"), ("603300", "RF"), ("601000", "RA"),
        ("691000", "RL"), ("681200", "RL"), ("697000", "RN"),
        ("791000", "TJ"), ("797000", "TL"), ("798000", "TJ"), ("781000", "TI"), ("787000", "TM"),
        ("641000", "RI"), ("658000", "RJ"), ("871000", "RQ"), ("891000", "RS"), ("881000", "TO"),
        # Écarts corrigés par rapport à mapping_simple.json (plan OHADA 2000) :
        ("701100", "TA"), ("705000", "TC"), ("707000", "TD"), ("602100", "RC"), ("604000", "RE"),
    ],
)
def test_prefixe_le_plus_long(numero, ref):
    assert poste_du_compte(numero)["ref"] == ref


def test_compte_non_affecte_est_signale_pas_devine():
    balance = BALANCE_SAVEDO + [compte("709000", debit=7)]  # 709 : absent du référentiel
    resultat = compute_compte_de_resultat(balance)
    assert [c["compte"] for c in resultat["comptesNonAffectes"]] == ["709000"]
    assert resultat["controle"]["ok"] is False
    assert resultat["controle"]["ecart"] == pytest.approx(7)
    assert resultat["valeurs"]["XI"] == pytest.approx(183)
    assert len(resultat["avertissements"]) == 1


def test_balance_apres_affectation_du_resultat():
    balance = [compte("101000", credit=500), compte("521100", debit=500)]
    resultat = compute_compte_de_resultat(balance)
    assert resultat["controle"]["ok"] is False
    assert "après affectation du résultat" in resultat["avertissements"][0]


def test_format_du_mapping_identique_a_cac_perform():
    mapping = charger_mapping()
    assert {"version", "source", "comptes", "grands_groupes", "groupings"} <= mapping.keys()
    obligatoires = {"grouping", "nature", "ref", "libelle", "libelle_groupe"}
    optionnels = {"colonne", "ref_sens_contraire"}
    for prefixe, entree in mapping["comptes"].items():
        assert obligatoires <= set(entree) <= obligatoires | optionnels, prefixe
        assert entree["grouping"] == int(prefixe[:2]), prefixe
        assert prefixe in mapping["groupings"][prefixe[:2]], prefixe


def test_mapping_avec_poste_inconnu_refuse():
    mapping = {"comptes": {"701": {"nature": "Compte de résultat", "ref": "ZZ"}}}
    with pytest.raises(MappingInvalide):
        prefixes_compte_de_resultat(mapping)


def test_entrees_de_bilan_ignorees_par_le_compte_de_resultat():
    mapping = {"comptes": {"411": {"nature": "Actif", "ref": "BI"}, "701": {"nature": "Compte de résultat", "ref": "TA"}}}
    assert [p for p, _ in prefixes_compte_de_resultat(mapping)] == ["701"]



# ---------------------------------------------------------------------------------------------
# BILAN
# ---------------------------------------------------------------------------------------------

COMPTES_DE_GESTION = [c for c in BALANCE_SAVEDO if c["numero"][0] in "678"]

# Comptes de bilan de SAVEDO, choisis pour que la balance complète soit équilibrée
# (débits - crédits des classes 1 à 5 = résultat net de 183).
COMPTES_DE_BILAN = [
    compte("101000", credit=600),
    compte("111000", credit=100),
    compte("121000", credit=15),
    compte("162000", credit=200),
    compte("196000", credit=30),
    compte("213000", debit=50), compte("281300", credit=20),
    compte("220000", debit=150),
    compte("231000", debit=400), compte("283100", credit=120),
    compte("244100", debit=180), compte("284400", credit=80),
    compte("245100", debit=120), compte("284500", credit=50),
    compte("275000", debit=15),
    compte("311000", debit=300), compte("391100", credit=20),
    compte("411100", debit=420),
    compte("411200", credit=15),  # client créditeur : avance reçue → DI
    compte("491000", credit=20),
    compte("401100", credit=250),
    compte("401200", debit=10),  # fournisseur débiteur → BH
    compte("409000", debit=5),
    compte("422000", credit=30),
    compte("431000", credit=20),
    compte("441000", debit=25),  # créance sur l'État → BJ
    compte("443000", credit=40),
    compte("476000", debit=8),
    compte("477000", credit=6),
    compte("471000", credit=4),
    compte("499000", credit=5),
    compte("521000", debit=160),
    compte("522000", credit=35),  # banque créditrice (découvert) → DR
    compte("571000", debit=25),
    compte("561000", credit=25),
]

BALANCE_COMPLETE = COMPTES_DE_GESTION + COMPTES_DE_BILAN


def test_bilan_postes_et_totaux():
    bilan = compute_bilan(BALANCE_COMPLETE)
    a, p = bilan["valeursActif"], bilan["valeursPassif"]
    assert a["AF"] == pytest.approx({"brut": 50, "amortDepr": 20, "net": 30})
    assert a["AK"]["net"] == pytest.approx(280)
    assert a["AN"]["net"] == pytest.approx(70)
    assert a["AZ"] == pytest.approx({"brut": 915, "amortDepr": 270, "net": 645})
    assert a["BB"]["net"] == pytest.approx(280)
    assert a["BH"]["net"] == pytest.approx(15)
    assert a["BI"] == pytest.approx({"brut": 420, "amortDepr": 20, "net": 400})
    assert a["BJ"]["net"] == pytest.approx(33)
    assert a["BK"]["net"] == pytest.approx(728)
    assert a["BT"]["net"] == pytest.approx(185)
    assert a["BZ"]["net"] == pytest.approx(1558)
    attendu_passif = {
        "CA": 600, "CF": 100, "CH": 15, "CJ": 183, "CP": 898,
        "DA": 200, "DC": 30, "DD": 230, "DF": 1128,
        "DI": 15, "DJ": 250, "DK": 90, "DM": 10, "DN": 5, "DP": 370,
        "DR": 60, "DT": 60, "DZ": 1558,
    }
    for ref, montant in attendu_passif.items():
        assert p[ref] == pytest.approx(montant), ref


def test_bilan_equilibre():
    bilan = compute_bilan(BALANCE_COMPLETE)
    assert bilan["controle"]["ok"] is True
    assert bilan["controle"]["ecart"] == pytest.approx(0)
    assert bilan["comptesNonAffectes"] == []
    assert bilan["avertissements"] == []


def test_sens_du_solde_decide_du_poste():
    bilan = compute_bilan(BALANCE_COMPLETE)
    detail_actif = {l["ref"]: [c["compte"] for c in l["comptes"]] for l in bilan["actif"]}
    detail_passif = {l["ref"]: [c["compte"] for c in l["comptes"]] for l in bilan["passif"]}
    assert "401200" in detail_actif["BH"] and "401100" in detail_passif["DJ"]
    assert "411200" in detail_passif["DI"] and "411100" in detail_actif["BI"]
    assert "522000" in detail_passif["DR"] and "521000" in detail_actif["BS"]
    assert "441000" in detail_actif["BJ"] and "443000" in detail_passif["DK"]


def test_capital_non_appele_vient_en_deduction():
    balance = BALANCE_COMPLETE + [compte("109000", debit=50), compte("101100", credit=50)]
    p = compute_bilan(balance)["valeursPassif"]
    assert p["CB"] == pytest.approx(-50)
    assert p["CA"] == pytest.approx(650)


def test_balance_apres_affectation_reste_equilibree():
    """Après clôture, les classes 6 à 8 sont soldées et le résultat est déjà au compte 13."""
    balance = COMPTES_DE_BILAN + [compte("131000", credit=183)]
    resultat = compute_etats_financiers(balance)
    bilan = resultat["bilan"]
    assert bilan["valeursPassif"]["CJ"] == pytest.approx(183)
    assert bilan["controle"]["ok"] is True
    assert resultat["compteDeResultat"]["valeurs"]["XI"] == pytest.approx(0)


def test_balance_desequilibree_signalee():
    balance = BALANCE_COMPLETE + [compte("521100", debit=10)]
    bilan = compute_bilan(balance)
    assert bilan["controle"]["ok"] is False
    assert bilan["controle"]["ecart"] == pytest.approx(10)
    assert "pas équilibrée" in bilan["avertissements"][0]


def test_compte_de_bilan_non_affecte_signale():
    balance = BALANCE_COMPLETE + [compte("108000", credit=7), compte("521100", debit=7)]
    bilan = compute_bilan(balance)
    assert [c["compte"] for c in bilan["comptesNonAffectes"]] == ["108000"]
    assert bilan["controle"]["ok"] is False


def test_mapping_bilan_incoherent_refuse():
    with pytest.raises(MappingInvalide):
        prefixes_bilan({"comptes": {"411": {"nature": "Actif", "ref": "DJ"}}})
    with pytest.raises(MappingInvalide):
        prefixes_bilan({"comptes": {"411": {"nature": "Actif", "ref": "BI", "ref_sens_contraire": "BJ"}}})
