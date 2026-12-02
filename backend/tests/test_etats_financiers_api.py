"""Route GET /missions/{id}/etats-financiers (avec Mongo, comme les autres tests d'API)."""

import os

import openpyxl
import pytest

from app.core.security import create_access_token
from app.db.session import db
from app.services import balance_service
from test_etats_financiers import BALANCE_COMPLETE, compte

COLONNES = ("debitOuverture", "creditOuverture", "debitMouvement", "creditMouvement", "debitCloture", "creditCloture")

BALANCE_2024 = [compte("101000", credit=600), compte("521000", debit=650), compte("706000", credit=50)]


def _deposer_balance(dossier, mission_id, annee, comptes):
    classeur = openpyxl.Workbook()
    feuille = classeur.active
    feuille.append(["Compte", "Intitulé", "Débit ouverture", "Crédit ouverture", "Débit mouvements",
                    "Crédit mouvements", "Débit clôture", "Crédit clôture"])
    for c in comptes:
        feuille.append([c["numero"], c["libelle"] or c["numero"], *(c[k] for k in COLONNES)])
    nom = f"balance_{annee}.xlsx"
    os.makedirs(os.path.join(dossier, mission_id), exist_ok=True)
    classeur.save(os.path.join(dossier, mission_id, nom))
    document_id = f"doc-{annee}"
    return {"id": document_id, "description": f"Balance générale {annee}", "fileName": nom,
            "fileUrl": f"/uploads/{mission_id}/{nom}"}


@pytest.fixture
def mission_avec_balances(mission, tmp_path, monkeypatch):
    monkeypatch.setattr(balance_service, "UPLOADS_DIR", str(tmp_path))
    documents = [
        _deposer_balance(str(tmp_path), mission, 2025, BALANCE_COMPLETE),
        _deposer_balance(str(tmp_path), mission, 2024, BALANCE_2024),
    ]
    db.missions.update_one({}, {"$set": {"documents": {"categories": [{"documents": documents}]}}})
    return mission


def test_etats_n_et_n_moins1_par_defaut(api, employees, mission_avec_balances):
    r = api.get(f"/missions/{mission_avec_balances}/etats-financiers", headers=employees["assistant"]["headers"])
    assert r.status_code == 200
    data = r.json()
    assert (data["annee"], data["anneeNMoins1"]) == ("2025", "2024")
    cr, bilan = data["etats"]["compteDeResultat"], data["etats"]["bilan"]
    assert cr["valeurs"]["XB"] == pytest.approx(2500)
    assert cr["valeurs"]["XI"] == pytest.approx(183)
    assert bilan["controle"]["ok"] is True
    assert bilan["valeursPassif"]["DZ"] == pytest.approx(1558)
    n1 = data["etatsNMoins1"]
    assert n1["compteDeResultat"]["valeurs"]["XB"] == pytest.approx(50)
    assert n1["bilan"]["controle"]["ok"] is True


def test_sans_comparaison_n_moins1(api, employees, mission_avec_balances):
    r = api.get(f"/missions/{mission_avec_balances}/etats-financiers", params={"documentIdNMoins1": ""},
                headers=employees["assistant"]["headers"])
    assert r.status_code == 200
    assert r.json()["etatsNMoins1"] is None


def test_meme_balance_en_n_et_n_moins1_refusee(api, employees, mission_avec_balances):
    r = api.get(f"/missions/{mission_avec_balances}/etats-financiers",
                params={"documentIdN": "doc-2025", "documentIdNMoins1": "doc-2025"},
                headers=employees["assistant"]["headers"])
    assert r.status_code == 400


def test_mission_sans_balance(api, employees, mission):
    r = api.get(f"/missions/{mission}/etats-financiers", headers=employees["assistant"]["headers"])
    assert r.status_code == 404


def test_refuse_au_non_affecte(api, employees, mission_avec_balances):
    db.employees.insert_one({"nom": "X", "prenoms": "Y", "grade": "Manager", "email": "x@test.ci", "password_hash": "x"})
    autre = {"Authorization": f"Bearer {create_access_token('x@test.ci')}"}
    assert api.get(f"/missions/{mission_avec_balances}/etats-financiers", headers=autre).status_code == 403


def test_tableaux_de_bord(api, employees, mission_avec_balances):
    r = api.get(f"/missions/{mission_avec_balances}/tableaux-de-bord", headers=employees["assistant"]["headers"])
    assert r.status_code == 200
    data = r.json()
    assert (data["annee"], data["anneeNMoins1"]) == ("2025", "2024")
    assert all(data["controles"].values())
    i = data["indicateurs"]
    assert i["activite"]["chiffreAffaires"]["n"] == pytest.approx(2500)
    assert i["marges"]["valeurAjoutee"]["n"] == pytest.approx(780)
    assert i["rentabilite"]["resultatNet"]["n1"] == pytest.approx(50)


def test_tableaux_de_bord_refuses_au_non_affecte(api, employees, mission_avec_balances):
    db.employees.insert_one({"nom": "X", "prenoms": "Y", "grade": "Manager", "email": "x@test.ci", "password_hash": "x"})
    autre = {"Authorization": f"Bearer {create_access_token('x@test.ci')}"}
    assert api.get(f"/missions/{mission_avec_balances}/tableaux-de-bord", headers=autre).status_code == 403


def test_tft_renvoye_avec_les_etats(api, employees, mission_avec_balances):
    r = api.get(f"/missions/{mission_avec_balances}/etats-financiers", headers=employees["assistant"]["headers"])
    tft = r.json()["etats"]["tft"]
    # Balances de test sans colonnes d'ouverture : le bilan d'ouverture vient de la balance 2024.
    assert tft["disponible"] is True and tft["source"] == "n-1"
    assert tft["valeurs"]["ZA"] == pytest.approx(650)
    assert tft["controle"]["tresorerieBilan"] == pytest.approx(125)


def test_tft_indisponible_sans_ouverture_ni_n_moins1(api, employees, mission_avec_balances):
    r = api.get(f"/missions/{mission_avec_balances}/tableaux-de-bord", params={"documentIdNMoins1": ""},
                headers=employees["assistant"]["headers"])
    assert r.json()["indicateurs"]["tresorerie"]["flux"] is None


# ---------------------------------------------------------------------------------------------
# BUDGET
# ---------------------------------------------------------------------------------------------


def test_budget_vide_puis_enregistre_et_compare(api, employees, mission_avec_balances):
    url = f"/missions/{mission_avec_balances}/budget"
    h = employees["assistant"]["headers"]
    vide = api.get(url, headers=h).json()
    assert vide["budget"]["postes"] == {} and vide["comparaison"] is None
    assert len(vide["postesReferentiel"]) == 33

    r = api.put(url, json={"postes": {"TA": 1850, "RA": 1280, "RK": 400, "RH": None}}, headers=h)
    assert r.status_code == 200
    assert r.json()["postes"] == {"TA": 1850, "RA": 1280, "RK": 400}
    assert r.json()["misAJourPar"]

    data = api.get(url, headers=h).json()
    assert data["annee"] == "2025"
    lignes = {l["ref"]: l for l in data["comparaison"]["lignes"]}
    assert lignes["RK"]["realise"] == pytest.approx(410)
    assert lignes["RK"]["statut"] == "depassement"


def test_budget_refuse_un_solde(api, employees, mission_avec_balances):
    r = api.put(f"/missions/{mission_avec_balances}/budget", json={"postes": {"XI": 100}},
                headers=employees["assistant"]["headers"])
    assert r.status_code == 400
    assert "solde" in r.json()["detail"]


def test_modele_puis_import(api, employees, mission_avec_balances):
    h = employees["assistant"]["headers"]
    api.put(f"/missions/{mission_avec_balances}/budget", json={"postes": {"TA": 1000}}, headers=h)
    modele = api.get(f"/missions/{mission_avec_balances}/budget/modele", headers=h)
    assert modele.status_code == 200
    assert "spreadsheetml" in modele.headers["content-type"]
    r = api.post(f"/missions/{mission_avec_balances}/budget/import", headers=h,
                 files={"fichier": ("budget.xlsx", modele.content)})
    assert r.status_code == 200
    assert r.json()["postes"] == {"TA": 1000.0}
    # L'import n'enregistre rien : le budget enregistré est inchangé.
    assert api.get(f"/missions/{mission_avec_balances}/budget", headers=h).json()["budget"]["postes"] == {"TA": 1000}


def test_import_fichier_illisible(api, employees, mission_avec_balances):
    r = api.post(f"/missions/{mission_avec_balances}/budget/import", headers=employees["assistant"]["headers"],
                 files={"fichier": ("budget.xlsx", b"pas un excel")})
    assert r.status_code == 400


def test_budget_sans_balance(api, employees, mission):
    data = api.get(f"/missions/{mission}/budget", headers=employees["assistant"]["headers"]).json()
    assert data["comparaison"] is None and data["documentIdN"] is None


def test_budget_refuse_au_non_affecte(api, employees, mission_avec_balances):
    db.employees.insert_one({"nom": "X", "prenoms": "Y", "grade": "Manager", "email": "x@test.ci", "password_hash": "x"})
    autre = {"Authorization": f"Bearer {create_access_token('x@test.ci')}"}
    assert api.put(f"/missions/{mission_avec_balances}/budget", json={"postes": {"TA": 1}}, headers=autre).status_code == 403
