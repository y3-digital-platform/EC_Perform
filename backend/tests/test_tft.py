"""Tableau des flux de trésorerie (fonctions pures, sans Mongo).

Petite entreprise fictive dont chaque opération de l'exercice est connue, pour que chaque ligne du
TFT ait une valeur attendue calculée à la main :
- ventes 1000 (clients), encaissées 900 ; achats 400 (fournisseurs), payés 350 ;
- salaires 300, intérêts 30 payés ; dotation aux amortissements 100 ; impôt 40 dû à l'État ;
- stock de 200 à 250 ; machine achetée 200 ; emprunt 100 reçu, 50 remboursés.
Résultat net 180, banque de 450 à 520.
"""

import pytest

from app.services.tft_engine import compute_tft


def ligne(numero, ouverture=0.0, debit=0.0, credit=0.0):
    """ouverture : solde d'ouverture signé (positif = débiteur)."""
    cloture = ouverture + debit - credit
    return {
        "numero": numero,
        "libelle": "",
        "debitOuverture": max(ouverture, 0.0),
        "creditOuverture": max(-ouverture, 0.0),
        "debitMouvement": debit,
        "creditMouvement": credit,
        "debitCloture": max(cloture, 0.0),
        "creditCloture": max(-cloture, 0.0),
    }


BALANCE = [
    ligne("101000", ouverture=-1000),
    ligne("162000", ouverture=-300, debit=50, credit=100),
    ligne("241000", ouverture=600, debit=200),
    ligne("284100", ouverture=-100, credit=100),
    ligne("311000", ouverture=200, debit=50),
    ligne("603100", credit=50),
    ligne("411000", ouverture=300, debit=1000, credit=900),
    ligne("706000", credit=1000),
    ligne("401000", ouverture=-150, debit=350, credit=400),
    ligne("601000", debit=400),
    ligne("661000", debit=300),
    ligne("681000", debit=100),
    ligne("671000", debit=30),
    ligne("891000", debit=40),
    ligne("441000", credit=40),
    ligne("521000", ouverture=450, debit=1000, credit=930),
]


def test_lignes_du_tft():
    tft = compute_tft(BALANCE)
    assert tft["disponible"] is True and tft["source"] == "ouverture"
    attendu = {
        "ZA": 450,
        "FA": 280,  # résultat 180 + dotations 100
        "FC": -50, "FD": -100, "FE": 90,  # fournisseurs +50, État +40
        "ZB": 220,
        "FG": -200, "ZC": -200,
        "FO": 100, "FQ": -50, "ZE": 50, "ZF": 50,
        "ZG": 70, "ZH": 520,
    }
    for ref, montant in attendu.items():
        assert tft["valeurs"][ref] == pytest.approx(montant), ref
    assert tft["controle"]["ok"] is True
    assert tft["avertissements"] == []


def test_dividendes_et_augmentation_de_capital():
    """Résultat N-1 de 100 : 20 en réserve, 80 en dividendes dont 50 payés ; capital +200 en espèces."""
    balance = [l for l in BALANCE if l["numero"] not in ("521000", "101000")] + [
        ligne("101000", ouverture=-1000, credit=200),
        ligne("131000", ouverture=-100, debit=100),
        ligne("111000", credit=20),
        ligne("465000", debit=50, credit=80),
        ligne("521000", ouverture=550, debit=1200, credit=980),
    ]
    tft = compute_tft(balance)
    v = tft["valeurs"]
    assert v["FK"] == pytest.approx(200)
    assert v["FN"] == pytest.approx(-50)
    assert v["ZD"] == pytest.approx(150)
    assert v["ZH"] == pytest.approx(770)
    assert tft["controle"]["ok"] is True


def test_cession_et_transfert_d_en_cours():
    """Machine en cours (2491) passée en service (2441) : pas une acquisition de plus.
    Cession d'un terrain au prix de 60, encaissé."""
    balance = [l for l in BALANCE if l["numero"] != "521000"] + [
        ligne("249100", ouverture=80, credit=80),
        ligne("244100", debit=80),
        ligne("220000", ouverture=40, credit=40),
        ligne("812000", debit=40),
        ligne("822000", credit=60),
        ligne("521000", ouverture=330, debit=1060, credit=930),
    ]
    tft = compute_tft(balance)
    v = tft["valeurs"]
    assert v["FG"] == pytest.approx(-200)  # le transfert 2491 → 2441 est neutralisé
    assert v["FI"] == pytest.approx(60)
    assert v["FA"] == pytest.approx(280)  # la plus-value de cession n'entre pas dans la CAFG
    assert tft["controle"]["ok"] is True


def test_sans_ouverture_utilise_n_moins1():
    sans_ouverture = [
        {**l, "debitOuverture": 0.0, "creditOuverture": 0.0} for l in BALANCE
    ]
    n_moins1 = [
        {**l, "debitCloture": l["debitOuverture"], "creditCloture": l["creditOuverture"]} for l in BALANCE
    ]
    tft = compute_tft(sans_ouverture, n_moins1)
    assert tft["source"] == "n-1"
    assert tft["valeurs"]["ZH"] == pytest.approx(520)
    assert len(tft["avertissements"]) == 1


def test_indisponible_sans_ouverture_ni_n_moins1():
    sans_ouverture = [{**l, "debitOuverture": 0.0, "creditOuverture": 0.0} for l in BALANCE]
    tft = compute_tft(sans_ouverture)
    assert tft["disponible"] is False
    assert tft["lignes"] == []


def test_ecart_signale():
    """Une opération non monétaire (réévaluation d'un terrain, +500 en 22 et en 106) n'a pas de
    contrepartie en trésorerie : le TFT compte une acquisition de 500 qui n'a pas été payée."""
    balance = BALANCE + [ligne("220000", debit=500), ligne("106000", credit=500)]
    tft = compute_tft(balance)
    assert tft["controle"]["ok"] is False
    assert tft["controle"]["ecart"] == pytest.approx(-500)
    assert "ne correspond pas" in tft["avertissements"][-1]
