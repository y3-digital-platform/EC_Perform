"""Indicateurs des tableaux de bord (fonctions pures, sans Mongo).

Mêmes balances fictives que les tests des états financiers : SAVEDO 2025 (chiffres de la maquette)
comparé à une petite balance 2024.
"""

import pytest

from app.services.etats_financiers_engine import compute_etats_financiers
from app.services.tableaux_de_bord_engine import compute_indicateurs, ratio, variation
from test_etats_financiers import BALANCE_COMPLETE, COMPTES_DE_BILAN, compte

BALANCE_2024 = [compte("101000", credit=600), compte("521000", debit=650), compte("706000", credit=50)]


@pytest.fixture
def indicateurs():
    return compute_indicateurs(compute_etats_financiers(BALANCE_COMPLETE), compute_etats_financiers(BALANCE_2024))


def test_ratio_et_variation():
    assert ratio(1, 0) is None
    assert ratio(None, 5) is None
    assert variation(110, 100) == pytest.approx(0.1)
    assert variation(-50, -100) == pytest.approx(0.5)  # une perte qui se réduit est une amélioration
    assert variation(10, 0) is None
    assert variation(10, None) is None


def test_activite(indicateurs):
    a = indicateurs["activite"]
    assert a["chiffreAffaires"]["n"] == pytest.approx(2500)
    assert a["chiffreAffaires"]["n1"] == pytest.approx(50)
    assert a["chiffreAffaires"]["variation"] == pytest.approx(49)
    composantes = {c["ref"]: c for c in a["composantes"]}
    assert set(composantes) == {"TA", "TC", "TD"}  # TB vide sur les deux exercices : absent
    assert composantes["TA"]["part"] == pytest.approx(0.74)
    assert composantes["TC"]["partN1"] == pytest.approx(1.0)
    assert sum(c["part"] for c in a["composantes"]) == pytest.approx(1.0)


def test_marges(indicateurs):
    m = indicateurs["marges"]
    assert m["margeCommerciale"]["n"] == pytest.approx(555)
    assert m["tauxMargeCommerciale"]["n"] == pytest.approx(0.3)
    assert m["tauxMargeCommerciale"]["n1"] is None  # pas de ventes de marchandises en 2024
    assert m["valeurAjoutee"]["n"] == pytest.approx(780)
    assert m["tauxValeurAjoutee"]["n"] == pytest.approx(0.312)
    assert m["coutAchatMarchandises"]["n"] == pytest.approx(1295)
    assert m["consommations"]["n"] == pytest.approx(445)
    # La cascade retombe sur la valeur ajoutée.
    c = m["cascade"]
    assert c[2]["montant"] == pytest.approx(c[0]["montant"] + c[1]["montant"])
    assert c[5]["montant"] == pytest.approx(c[2]["montant"] + c[3]["montant"] + c[4]["montant"])
    poids = {p["ref"]: p for p in m["poidsCharges"]}
    assert poids["RH"]["part"] == pytest.approx(0.084)


def test_rentabilite(indicateurs):
    r = indicateurs["rentabilite"]
    assert r["ebe"]["n"] == pytest.approx(370)
    assert r["resultatExploitation"]["n"] == pytest.approx(280)
    assert r["resultatNet"]["n"] == pytest.approx(183)
    assert r["rentabiliteCapitauxPropres"]["n"] == pytest.approx(183 / 898)
    taux = {t["libelle"]: t for t in r["taux"]}
    assert taux["Excédent brut d'exploitation"]["n"] == pytest.approx(0.148)
    assert taux["Résultat net"]["n1"] == pytest.approx(1.0)
    # Chaque solde de la cascade est la somme des lignes qui le précèdent depuis le solde d'avant.
    c = [l["montant"] for l in r["cascade"]]
    assert c[2] == pytest.approx(c[0] + c[1])
    assert c[4] == pytest.approx(c[2] + c[3])
    assert c[6] == pytest.approx(c[4] + c[5])
    assert c[9] == pytest.approx(c[6] + c[7] + c[8])


def test_sans_n_moins1():
    i = compute_indicateurs(compute_etats_financiers(BALANCE_COMPLETE))
    assert i["activite"]["chiffreAffaires"]["n1"] is None
    assert i["activite"]["chiffreAffaires"]["variation"] is None
    assert i["rentabilite"]["rentabiliteCapitauxPropres"]["n1"] is None


def test_balance_apres_affectation_sans_compte_de_resultat():
    i = compute_indicateurs(compute_etats_financiers(COMPTES_DE_BILAN + [compte("131000", credit=183)]))
    assert i["activite"]["chiffreAffaires"]["n"] == pytest.approx(0)
    assert i["activite"]["composantes"] == []
    assert i["marges"]["tauxValeurAjoutee"]["n"] is None


# ---------------------------------------------------------------------------------------------
# TRÉSORERIE (bilan SAVEDO 2025 : FR = 1128 - 645, BFR = 728 - 370, TN = 185 - 60)
# ---------------------------------------------------------------------------------------------


def test_equilibre_financier(indicateurs):
    t = indicateurs["tresorerie"]
    assert t["fondsDeRoulement"]["n"] == pytest.approx(483)
    assert t["besoinFondsDeRoulement"]["n"] == pytest.approx(358)
    assert t["tresorerieNette"]["n"] == pytest.approx(125)
    # FR - BFR = TN (pas d'écart de conversion ici)
    assert t["fondsDeRoulement"]["n"] - t["besoinFondsDeRoulement"]["n"] == pytest.approx(t["tresorerieNette"]["n"])
    assert t["tresorerieNette"]["n1"] == pytest.approx(650)


def test_equilibre_avec_ecarts_de_conversion():
    balance = BALANCE_COMPLETE + [compte("478000", debit=12), compte("521100", credit=12)]
    t = compute_indicateurs(compute_etats_financiers(balance))["tresorerie"]
    assert t["ecartsConversion"]["n"] == pytest.approx(12)
    assert t["fondsDeRoulement"]["n"] - t["besoinFondsDeRoulement"]["n"] == pytest.approx(
        t["tresorerieNette"]["n"] + t["ecartsConversion"]["n"]
    )


def test_delais(indicateurs):
    t = indicateurs["tresorerie"]
    # Clients nets 400 / CA 2500 x 360 ; fournisseurs 250 / (1300 + 100 + 40 + 45 + 210) x 360
    assert t["delaiClients"]["n"] == pytest.approx(400 / 2500 * 360)
    assert t["delaiFournisseurs"]["n"] == pytest.approx(250 / 1695 * 360)
    assert t["delaiClients"]["n1"] == pytest.approx(0)  # aucun client en 2024


def test_composition_de_la_tresorerie(indicateurs):
    composition = {c["ref"]: c for c in indicateurs["tresorerie"]["composition"]}
    assert set(composition) == {"BS", "DR"}
    assert composition["BS"]["n"] == pytest.approx(185)
    assert composition["DR"]["n"] == pytest.approx(-60)  # découverts : en négatif
