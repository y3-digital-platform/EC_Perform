"""Tests du compte de résultat SYSCOHADA (fonctions pures, sans Mongo).

Balance fictive SAVEDO SA, montants en millions de FCFA, construite pour que chaque solde
intermédiaire tombe sur une valeur connue d'avance (les mêmes que la maquette des tableaux de bord).
"""

import pytest

from app.services.etats_financiers_engine import (
    MappingInvalide,
    compute_compte_de_resultat,
    poste_du_compte,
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
    for prefixe, entree in mapping["comptes"].items():
        assert set(entree) == {"grouping", "nature", "ref", "libelle", "libelle_groupe"}, prefixe
        assert entree["grouping"] == int(prefixe[:2]), prefixe
        assert prefixe in mapping["groupings"][prefixe[:2]], prefixe


def test_mapping_avec_poste_inconnu_refuse():
    mapping = {"comptes": {"701": {"nature": "Compte de résultat", "ref": "ZZ"}}}
    with pytest.raises(MappingInvalide):
        prefixes_compte_de_resultat(mapping)


def test_entrees_de_bilan_ignorees_par_le_compte_de_resultat():
    mapping = {"comptes": {"411": {"nature": "Actif", "ref": "BI"}, "701": {"nature": "Compte de résultat", "ref": "TA"}}}
    assert [p for p, _ in prefixes_compte_de_resultat(mapping)] == ["701"]
