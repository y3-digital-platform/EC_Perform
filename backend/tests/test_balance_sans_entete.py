"""Lecture des balances SANS ligne de titres (fonctions pures, sans Mongo).

Avant correction : le premier compte était sauté (données supposées commencer à la 2e ligne) et,
quand une colonne « classe » précédait le numéro de compte, c'est elle qui était lue comme numéro.
"""

import openpyxl
import pytest

from app.services.balance_engine import parse_balance_file


def _ecrire(tmp_path, lignes, nom="balance.xlsx"):
    classeur = openpyxl.Workbook()
    feuille = classeur.active
    for ligne in lignes:
        feuille.append(ligne)
    chemin = tmp_path / nom
    classeur.save(chemin)
    return str(chemin)


def test_premier_compte_conserve_sans_entete(tmp_path):
    chemin = _ecrire(
        tmp_path,
        [
            ["10130000", "Capital souscrit", None, 10000000, None, None, None, 10000000, -10000000],
            ["12100000", "Report à nouveau", None, 300, None, None, None, 300, -300],
            ["52100000", "Banque", 10000300, None, None, None, 10000300, None, 10000300],
        ],
    )
    comptes = parse_balance_file(chemin)
    assert [c["numero"] for c in comptes] == ["10130000", "12100000", "52100000"]
    assert comptes[0]["creditCloture"] == pytest.approx(10000000)
    assert comptes[2]["debitCloture"] == pytest.approx(10000300)


def test_colonne_classe_avant_le_numero_de_compte(tmp_path):
    chemin = _ecrire(
        tmp_path,
        [
            ["AA", "AA", "AA", "AA", "AA", "AA", "AA", "AA", "AA", "AA"],
            ["1", "10", "10130000", "Capital souscrit", None, 10000000, None, None, None, 10000000],
            ["5", "52", "52100000", "Banque", 9000000, None, 1000000, None, 10000000, None],
            ["7", "70", "70610000", "Prestations de services", None, None, None, 5000, None, 5000],
            ["6", "62", "62200000", "Locations", None, None, 5000, None, 5000, None],
        ],
    )
    comptes = parse_balance_file(chemin)
    assert [c["numero"] for c in comptes] == ["10130000", "52100000", "70610000", "62200000"]
    banque = comptes[1]
    assert banque["libelle"] == "Banque"
    assert banque["debitOuverture"] == pytest.approx(9000000)
    assert banque["debitMouvement"] == pytest.approx(1000000)
    assert banque["debitCloture"] == pytest.approx(10000000)
