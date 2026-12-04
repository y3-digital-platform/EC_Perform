"""Budget annuel (fonctions pures, sans Mongo).

Budget SAVEDO de la maquette, comparé au réalisé de la balance fictive SAVEDO 2025.
"""

import io

import openpyxl
import pytest

from app.services.budget_engine import (
    BudgetInvalide,
    comparer,
    lire_excel,
    modele_excel,
    soldes_budgetes,
    valider_postes,
)
from app.services.etats_financiers_engine import compute_compte_de_resultat
from test_etats_financiers import BALANCE_SAVEDO

BUDGET = {
    "TA": 1850, "RA": 1280, "TC": 620, "TD": 30, "TH": 15, "TI": 5,
    "RC": 100, "RE": 40, "RG": 50, "RH": 200, "RI": 38, "RJ": 12,
    "RK": 400, "TJ": 5, "RL": 95, "TK": 3, "RM": 45, "TN": 20, "RO": 14, "RS": 61,
}


@pytest.fixture
def realise():
    return compute_compte_de_resultat(BALANCE_SAVEDO)["valeurs"]


def test_soldes_budgetes():
    v = soldes_budgetes(BUDGET)
    assert v["XA"] == pytest.approx(570)
    assert v["XB"] == pytest.approx(2500)
    # XC = XA 570 + TC 620 + TD 30 + TH 15 + TI 5 - consommations 440 = 800 ; XD = 800 - RK 400
    assert v["XC"] == pytest.approx(800)
    assert v["XD"] == pytest.approx(400)  # recalculé, jamais saisi
    assert v["RB"] == 0  # poste non budgété


def test_comparaison_et_statuts(realise):
    c = comparer(BUDGET, realise)
    lignes = {l["ref"]: l for l in c["lignes"]}
    assert lignes["RH"]["statut"] == "depassement"  # charge : 210 réalisé pour 200 budgété
    assert lignes["RG"]["statut"] == "favorable"  # charge : 45 pour 50
    assert lignes["RI"]["statut"] == "conforme"
    assert lignes["XA"]["statut"] == "defavorable"  # solde : 555 pour 570
    assert lignes["RH"]["ecartPourcent"] == pytest.approx(0.05)
    assert lignes["RK"]["execution"] == pytest.approx(410 / 400)
    # Achats 1300 pour 1280, services extérieurs 210 pour 200, personnel 410 pour 400.
    assert set(c["postesEnDepassement"]) == {"RA", "RH", "RK"}
    assert "TB" not in lignes  # ni budget ni réalisé
    assert c["synthese"]["XI"]["realise"] == pytest.approx(183)


def test_poste_realise_sans_budget(realise):
    c = comparer({"TA": 1850}, realise)
    rk = next(l for l in c["lignes"] if l["ref"] == "RK")
    assert rk["budget"] == 0
    assert rk["execution"] is None and rk["ecartPourcent"] is None
    assert rk["statut"] == "non_budgete"
    assert "RK" not in c["postesEnDepassement"]
    # Un solde reste comparé, même si une partie de ses postes n'est pas budgétée.
    xa = next(l for l in c["lignes"] if l["ref"] == "XA")
    # Budget : ventes 1850 sans achats, donc XA budgété 1850 ; réalisé 1850 - 1300 + 5 = 555.
    assert xa["statut"] == "defavorable"


def test_validation_des_postes():
    assert valider_postes({"TA": "1500", "RK": 200, "RA": ""}) == {"TA": 1500.0, "RK": 200.0}
    with pytest.raises(BudgetInvalide, match="solde"):
        valider_postes({"XB": 100})
    with pytest.raises(BudgetInvalide, match="ZZ"):
        valider_postes({"ZZ": 1})
    with pytest.raises(BudgetInvalide, match="montant"):
        valider_postes({"TA": "beaucoup"})


def test_modele_se_relit_tel_quel():
    postes, avertissements = lire_excel(modele_excel(BUDGET))
    assert postes == pytest.approx({k: float(v) for k, v in BUDGET.items()})
    assert avertissements == []


def _classeur(lignes):
    classeur = openpyxl.Workbook()
    for ligne in lignes:
        classeur.active.append(ligne)
    flux = io.BytesIO()
    classeur.save(flux)
    return flux.getvalue()


def test_fichier_client_organise_autrement():
    contenu = _classeur([
        ["Budget 2025 - SAVEDO SA"],
        [],
        ["Libellé", "Code", "T1", "Total annuel"],
        ["Ventes", "ta", 400, "1 850 000"],
        ["Personnel", "RK", 100, 400000],
        ["EBE", "XD", None, 999],
        ["Loyers", "RH", None, "à définir"],  # pas de montant : poste non budgété sur cette ligne
        ["Loyers bureaux", "RH", None, 1000],
        ["Loyers dépôt", "RH", None, 500],
    ])
    postes, avertissements = lire_excel(contenu)
    assert postes == {"TA": 1850000.0, "RK": 400000.0, "RH": 1500.0}
    assert any("XD est un solde" in a for a in avertissements)
    assert any("RH apparaît plusieurs fois" in a for a in avertissements)


def test_fichier_sans_poste_reconnu():
    with pytest.raises(BudgetInvalide, match="Aucun poste"):
        lire_excel(_classeur([["Rien", 1], ["Encore rien", 2]]))
    with pytest.raises(BudgetInvalide, match="lisible"):
        lire_excel(b"pas un excel")
