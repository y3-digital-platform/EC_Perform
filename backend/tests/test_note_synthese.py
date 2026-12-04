"""Phase 6 – note de synthèse de fin de mission (mission de démonstration SAVEDO SA, données
fictives) : génération, identité avec l'écran États financiers, continuation des tableaux, contrôles
bloquants, circuit Préparée → Revue → Approuvée avec rejet, ONLYOFFICE, saisie, restitution.
Cf. docs/phase6/mapping_note_synthese.md, § 6."""

import io

import jwt
import pytest
from bson import ObjectId
from pptx import Presentation

from app.db.session import db
from app.services import balance_service, onlyoffice_service
from app.services.rapport import chiffres as chiffres_module
from app.services.rapport import note
from scripts.demo_savedo import creer_mission_demo

OO_SECRET = "secret-onlyoffice-test"
NB_SLIDES = 13
MANAGER = "Manager MANAGER"
ASSOCIE = "Associe ASSOCIE"  # prénoms « Associe » (conftest)


@pytest.fixture
def oo_env(monkeypatch):
    monkeypatch.setenv("ONLYOFFICE_JWT_SECRET", OO_SECRET)
    monkeypatch.setenv("ONLYOFFICE_PUBLIC_URL", "http://localhost:8080")
    monkeypatch.setenv("ONLYOFFICE_INTERNAL_URL", "http://onlyoffice")
    monkeypatch.setenv("BACKEND_URL_FOR_ONLYOFFICE", "http://host.docker.internal:8000")


@pytest.fixture
def demo(api, employees, tmp_path, monkeypatch, oo_env):
    monkeypatch.setattr(balance_service, "UPLOADS_DIR", str(tmp_path))
    return creer_mission_demo(db, str(tmp_path), [employees["assistant"]["id"], employees["manager"]["id"]],
                              managers=[MANAGER], associe_id=employees["associe"]["id"])


def _h(employees, qui):
    return employees[qui]["headers"]


def _generer(api, employees, mid, qui="assistant", force=False):
    return api.post(f"/missions/{mid}/rapport/generer", params={"force": force} if force else None,
                    headers=_h(employees, qui))


def _action(api, employees, mid, action, qui, **kwargs):
    return api.post(f"/missions/{mid}/rapport/{action}", headers=_h(employees, qui), **kwargs)


def _pptx(api, employees, mid, numero):
    r = api.get(f"/missions/{mid}/rapport/versions/{numero}/fichier", headers=_h(employees, "manager"))
    assert r.status_code == 200
    return Presentation(io.BytesIO(r.content))


def _derniere(api, employees, mid):
    rapport = api.get(f"/missions/{mid}/rapport", headers=_h(employees, "manager")).json()
    return _pptx(api, employees, mid, rapport["derniereVersion"])


def _textes(prs):
    out = []
    for slide in prs.slides:
        for shape in slide.shapes:
            if shape.has_text_frame:
                out.append(shape.text_frame.text)
            if getattr(shape, "has_table", False) and shape.has_table:
                out.extend(c.text for row in shape.table.rows for c in row.cells)
    return "\n".join(out).replace(" ", " ")  # séparateur des milliers : espace insécable


def _forme(slide, nom):
    return next((s for s in slide.shapes if s.name == nom), None)


def _saisie(api, employees, mid, qui="assistant"):
    return api.get(f"/missions/{mid}/rapport/saisie", headers=_h(employees, qui)).json()


def _maj_saisie(api, employees, mid, modifier, qui="assistant"):
    s = _saisie(api, employees, mid, qui)
    modifier(s["saisie"])
    return api.put(f"/missions/{mid}/rapport/saisie", json={"saisie": s["saisie"], "version": s["version"]},
                   headers=_h(employees, qui))


def _rapport_id(mid):
    return str(db.rapports.find_one({"missionId": mid})["_id"])


def _callback(api, mid, corps, secret=OO_SECRET, jeton_api=None):
    rid = _rapport_id(mid)
    jeton_api = jeton_api or onlyoffice_service.url_callback(rid).split("jeton=")[1]
    return api.post(f"/onlyoffice/callback/{rid}", params={"jeton": jeton_api},
                    json={**corps, "token": jwt.encode(corps, secret, algorithm="HS256")})


# --- Génération -------------------------------------------------------------------------------


def test_generation_savedo(api, employees, demo):
    mid = demo["missionId"]
    r = _generer(api, employees, mid)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["statut"] == "brouillon"
    gen = data["generation"]
    assert gen == {"nbSlides": NB_SLIDES, "avertissements": [], "zonesACompleter": [], "brouillon": False}
    assert data["versions"][0]["origine"] == "generation"

    prs = _pptx(api, employees, mid, 1)
    assert len(prs.slides) == NB_SLIDES
    assert note.crochets(prs) == []
    assert "[" not in _textes(prs)
    assert not any(slide.has_notes_slide for slide in prs.slides)

    # Pagination « n / total » et numéros du sommaire.
    for numero, slide in enumerate(prs.slides, start=1):
        pied = _forme(slide, "pied_page")
        if pied is not None:
            assert pied.text_frame.text == f"{numero} / {NB_SLIDES}"
    sommaire = prs.slides[1]
    assert [_forme(sommaire, n).text_frame.text for n in
            ("som_page_synthese", "som_page_1", "som_page_2", "som_page_3", "som_page_4")] == ["3", "4", "7", "10", "12"]

    texte = _textes(prs)
    for attendu in (
        "SAVEDO SA", "31/12/2025", "SAV-2025-EC",
        "1 185,0", "1 070,0", "+10,7 %",  # chiffre d'affaires N, N-1, variation
        "61,8", "41,5",  # résultat net N (après ajustements passés) et N-1
        "304,6", "171,0", "81,0",  # capitaux propres, dettes financières, trésorerie nette
        "balance N après ajustements passés (incidence sur le résultat : -5,6)",  # -4,9 - 0,7
        "-4,9", "-1,2", "-3,5", "-4,7",  # incidences des points et total des non passés
        "Seuil de signification : 10,0 – non dépassé",
        ASSOCIE, MANAGER, "Assistant ASSISTANT",  # équipe
        "115 %",  # taux de réalisation
        "Piste d'audit du logiciel", "Recommandation", "Lettre de recommandations au client : à émettre",
    ):
        assert attendu in texte, attendu
    # Cascade : graphique natif, causes calculées, somme = XI N - XI N-1.
    chart = _forme(prs.slides[8], "chart_cascade")
    assert chart is not None and chart.has_chart
    assert not [s for s in prs.slides[8].shapes if s.name.startswith("cascade_dessin_")]
    apercu = api.get(f"/missions/{mid}/rapport/apercu", headers=_h(employees, "assistant")).json()
    cascade = apercu["chiffres"]["cascade"]
    assert cascade["ok"] is True and len(cascade["causes"]) == 6
    assert sum(c["montant"] for c in cascade["causes"]) == pytest.approx(cascade["xiN"] - cascade["xiN1"])
    assert apercu["bloquants"] == []


def test_identite_avec_ecran_etats_financiers(api, employees, demo):
    mid = demo["missionId"]
    ef = api.get(f"/missions/{mid}/etats-financiers", headers=_h(employees, "assistant"))
    assert ef.status_code == 200
    ef = ef.json()
    apercu = api.get(f"/missions/{mid}/rapport/apercu", headers=_h(employees, "assistant")).json()
    ch = apercu["chiffres"]

    def ecran(etats):
        cr, actif, passif = etats["compteDeResultat"]["valeurs"], etats["bilan"]["valeursActif"], etats["bilan"]["valeursPassif"]
        return {**{k: cr[k] for k in ("XB", "XC", "XD", "XE", "XI")}, "CP": passif["CP"], "DD": passif["DD"],
                "CA": passif["CA"], "TN": actif["BT"]["net"] - passif["DT"]}

    # Sans ajustement : identique à l'écran pour la même balance.
    assert ch["valeursBase"] == pytest.approx(ecran(ef["etats"]))
    n1 = {a["ref"]: a["n1"] for a in ch["agregats"]}
    attendu_n1 = ecran(ef["etatsNMoins1"])
    assert n1 == pytest.approx({k: attendu_n1[k] for k in n1})
    # Avec les ajustements passés (écritures B et C) : l'écart sur le résultat est leur incidence.
    assert ch["ajustementsPasses"] == {"nbLignes": 4, "incidence": pytest.approx(-5_550_000)}
    assert ch["valeursN"]["XI"] - ch["valeursBase"]["XI"] == pytest.approx(-5_550_000)

    # Ajustements requalifiés en « non passés » : plus aucune différence avec l'écran.
    def non_passes(s):
        for c in s["constats"].values():
            if c["type"] == "ajustement_passe":
                c["type"] = "ajustement_non_passe"

    assert _maj_saisie(api, employees, mid, non_passes).status_code == 200
    ch = api.get(f"/missions/{mid}/rapport/apercu", headers=_h(employees, "assistant")).json()["chiffres"]
    assert {a["ref"]: a["n"] for a in ch["agregats"]} == pytest.approx(
        {k: v for k, v in ecran(ef["etats"]).items() if k != "CA"})
    assert ch["controles"] and all(c["ok"] for c in ch["controles"])


def test_tableau_long_slide_de_continuation(api, employees, demo):
    mid = demo["missionId"]

    def vingt_points(s):
        s["pointsAjoutes"] += [
            {"cycleCode": "G", "constat": f"Point d'attention n° {i} relevé sur les stocks lors de la revue analytique",
             "type": "point_attention", "traitement": "Justification demandée au client"}
            for i in range(1, 21)
        ]

    assert _maj_saisie(api, employees, mid, vingt_points).status_code == 200
    r = _generer(api, employees, mid)
    assert r.status_code == 200, r.text
    prs = _pptx(api, employees, mid, 1)
    total = len(prs.slides)
    assert total > NB_SLIDES and r.json()["generation"]["nbSlides"] == total
    assert note.crochets(prs) == []

    points = [s for s in prs.slides if (t := _forme(s, "titre")) is not None
              and t.text_frame.text.startswith("Points relevés")]
    assert len(points) == total - NB_SLIDES + 1
    assert all(_forme(s, "titre").text_frame.text.endswith("(suite)") for s in points[1:])
    numeros = []
    for k, slide in enumerate(points):
        rows = list(_forme(slide, "tab_points").table.rows)
        assert rows[0].cells[0].text == "N°"  # en-tête répété
        a_total = any(c.text == "Total des ajustements non passés" for c in rows[-1].cells)
        assert a_total == (k == len(points) - 1)  # ligne Total sur la dernière page seulement
        numeros += [r.cells[0].text for r in rows[1:] if r.cells[0].text]
    assert numeros == [str(i) for i in range(1, 27)]  # 6 points SAVEDO + 20
    # Police jamais réduite sous la taille du modèle.
    tailles = {run.font.size.pt for s in points for row in _forme(s, "tab_points").table.rows
               for c in row.cells for p in c.text_frame.paragraphs for run in p.runs if run.font.size}
    assert min(tailles) >= 8.5

    for numero, slide in enumerate(prs.slides, start=1):
        pied = _forme(slide, "pied_page")
        if pied is not None:
            assert pied.text_frame.text == f"{numero} / {total}"
    sommaire = prs.slides[1]
    extra = total - NB_SLIDES
    assert _forme(sommaire, "som_page_3").text_frame.text == "10"
    assert _forme(sommaire, "som_page_4").text_frame.text == str(12 + extra)


# --- Contrôles bloquants ----------------------------------------------------------------------


def test_cascade_desequilibree_bloque_la_soumission(api, employees, demo):
    mid = demo["missionId"]

    def causes(s):
        s["causes"] = [{"libelle": "Marge", "montant": 30_000_000}, {"libelle": "Charges", "montant": -5_000_000},
                       {"libelle": "Impôt", "montant": -1_000_000}]

    assert _maj_saisie(api, employees, mid, causes).status_code == 200
    r = _generer(api, employees, mid)
    assert r.status_code == 200 and r.json()["generation"]["avertissements"]  # brouillon générable
    r = _action(api, employees, mid, "soumettre", "assistant")
    assert r.status_code == 409
    motifs = r.json()["detail"]["motifs"]
    assert any("cascade" in m.lower() or "écart" in m.lower() for m in motifs), motifs


def test_crochets_et_saisie_modifiee_bloquent_la_soumission(api, employees, demo):
    mid = demo["missionId"]
    assert _maj_saisie(api, employees, mid, lambda s: s.update(refDossier="", pointsCles=[])).status_code == 200
    r = _generer(api, employees, mid)
    zones = r.json()["generation"]["zonesACompleter"]
    assert "Slide 1 – couv_ref" in zones and any(z.startswith("Slide 3 – ") for z in zones)
    r = _action(api, employees, mid, "soumettre", "assistant")
    assert r.status_code == 409
    assert any("Zones encore à compléter" in m and "Slide 1 – couv_ref" in m for m in r.json()["detail"]["motifs"])

    assert _maj_saisie(api, employees, mid, lambda s: s.update(refDossier="SAV-2025-EC", pointsCles=["Un point"])).status_code == 200
    r = _action(api, employees, mid, "soumettre", "assistant")
    assert r.status_code == 409
    assert any("régénérez" in m for m in r.json()["detail"]["motifs"])
    _generer(api, employees, mid)
    assert _action(api, employees, mid, "soumettre", "assistant").status_code == 200


def test_controle_du_moteur_en_echec_bloque_la_soumission(api, employees, demo, monkeypatch):
    mid = demo["missionId"]
    _generer(api, employees, mid)
    vrai = chiffres_module.controles

    def bilan_desequilibre(etats, periode):
        ctrl, messages = vrai(etats, periode)
        if periode == "N":
            ctrl = [{**c, "ok": False, "message": "Bilan N : écart actif / passif de 1 000 FCFA"} if c["etat"] == "Bilan" else c
                    for c in ctrl]
        return ctrl, messages

    monkeypatch.setattr(chiffres_module, "controles", bilan_desequilibre)
    r = _action(api, employees, mid, "soumettre", "assistant")
    assert r.status_code == 409
    assert "Bilan N : écart actif / passif de 1 000 FCFA" in r.json()["detail"]["motifs"]


# --- Circuit ----------------------------------------------------------------------------------


def test_circuit_avec_rejets(api, employees, demo, monkeypatch):
    mid = demo["missionId"]
    _generer(api, employees, mid)
    monkeypatch.setattr(onlyoffice_service, "convertir_pdf", lambda rapport, version: b"%PDF-1.7 note")

    # Préparée : collaborateur affecté uniquement.
    assert _action(api, employees, mid, "soumettre", "senior").status_code == 403
    r = _action(api, employees, mid, "soumettre", "assistant")
    assert r.status_code == 200, r.text
    assert r.json()["statut"] == "preparee"
    assert r.json()["circuit"]["preparee"]["par"]["id"] == employees["assistant"]["id"]
    texte = _textes(_derniere(api, employees, mid))
    assert "Assistant ASSISTANT" in texte and "[" not in texte

    # Figée : plus de génération, de saisie ni d'édition.
    assert _generer(api, employees, mid, force=True).status_code == 409
    s = _saisie(api, employees, mid)
    assert s["modifiable"] is False
    assert api.put(f"/missions/{mid}/rapport/saisie", json={"saisie": s["saisie"], "version": s["version"]},
                   headers=_h(employees, "assistant")).status_code == 409
    assert api.get(f"/missions/{mid}/rapport/editeur", headers=_h(employees, "assistant")).json()["mode"] == "view"

    # Revue : manager de la mission seulement ; rejet commenté obligatoire.
    assert _action(api, employees, mid, "reviser", "assistant").status_code == 403
    assert _action(api, employees, mid, "reviser", "associe").status_code == 403
    assert _action(api, employees, mid, "rejeter", "manager", json={"commentaire": "  "}).status_code == 400
    r = _action(api, employees, mid, "rejeter", "manager", json={"commentaire": "Expliquer la hausse des achats."})
    assert r.status_code == 200 and r.json()["statut"] == "brouillon"
    assert r.json()["circuit"]["preparee"] is None
    rejet = r.json()["historique"][0]
    assert rejet["action"] == "rejet" and rejet["commentaire"] == "Expliquer la hausse des achats."
    assert (rejet["de"], rejet["vers"]) == ("preparee", "brouillon")
    couverture = _forme(_derniere(api, employees, mid).slides[0], "couv_circuit").text_frame.text
    assert "Préparée par : —, le —" in couverture

    assert _action(api, employees, mid, "soumettre", "assistant").status_code == 200
    r = _action(api, employees, mid, "reviser", "manager")
    assert r.status_code == 200 and r.json()["statut"] == "revue"
    assert r.json()["circuit"]["revue"]["par"]["nom"] == MANAGER

    # Approbation : associé désigné dans la note seulement ; rejet vers la revue.
    assert _action(api, employees, mid, "approuver", "manager").status_code == 403
    r = _action(api, employees, mid, "rejeter", "associe", json={"commentaire": "Compléter les décisions."})
    assert r.status_code == 200 and r.json()["statut"] == "preparee"
    assert r.json()["circuit"]["revue"] is None and r.json()["circuit"]["preparee"] is not None
    assert _action(api, employees, mid, "reviser", "manager").status_code == 200

    r = _action(api, employees, mid, "approuver", "associe")
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["statut"] == "approuvee" and data["pdf"] is True
    assert data["versions"][0]["origine"] == "approbation"
    assert [h["action"] for h in reversed(data["historique"])] == [
        "soumission", "rejet", "soumission", "revue", "rejet", "revue", "approbation"]
    prs = _derniere(api, employees, mid)
    assert note.crochets(prs) == []
    validation = [[c.text for c in row.cells] for row in _forme(prs.slides[-1], "tab_validation").table.rows]
    assert [ligne[1] for ligne in validation[1:4]] == ["Assistant ASSISTANT", MANAGER, ASSOCIE]
    assert all(ligne[2] != "—" for ligne in validation[1:4])
    assert f"Approuvée par : {ASSOCIE}" in _forme(prs.slides[0], "couv_circuit").text_frame.text
    assert api.get(f"/missions/{mid}/rapport/pdf", headers=_h(employees, "assistant")).content.startswith(b"%PDF")

    # Approuvée : lecture seule, aucun retour possible, callback ONLYOFFICE ignoré.
    assert _action(api, employees, mid, "rejeter", "associe", json={"commentaire": "x"}).status_code == 409
    assert _generer(api, employees, mid, force=True).status_code == 409
    nb = len(db.rapports.find_one({"missionId": mid})["versions"])
    cle = api.get(f"/missions/{mid}/rapport/editeur", headers=_h(employees, "assistant")).json()["config"]["document"]["key"]
    _callback(api, mid, {"key": cle, "status": 2, "url": "http://localhost:8080/cache/c.pptx", "users": []})
    assert len(db.rapports.find_one({"missionId": mid})["versions"]) == nb

    # La restitution n'est jamais verrouillée ; elle sait que la note est approuvée.
    restitution = api.get(f"/missions/{mid}/restitution", headers=_h(employees, "assistant")).json()
    assert restitution["noteApprouvee"] is True and restitution["modifiable"] is True


def test_preparateur_ne_peut_pas_revoir(api, employees, demo):
    mid = demo["missionId"]
    _generer(api, employees, mid, "manager")
    assert _action(api, employees, mid, "soumettre", "manager").status_code == 200
    r = _action(api, employees, mid, "reviser", "manager")
    assert r.status_code == 403 and "préparé" in r.json()["detail"]
    # Un autre manager de la mission peut faire la revue.
    db.missions.update_one({"_id": ObjectId(mid)}, {"$set": {"managers": [MANAGER, "Senior SENIOR"]}})
    assert _action(api, employees, mid, "reviser", "senior").status_code == 200


def test_approbation_pdf_en_echec_ne_bloque_pas(api, employees, demo, monkeypatch):
    mid = demo["missionId"]
    _generer(api, employees, mid)
    assert _action(api, employees, mid, "soumettre", "assistant").status_code == 200
    assert _action(api, employees, mid, "reviser", "manager").status_code == 200

    def echec(rapport, version):
        raise RuntimeError("Document Server injoignable")

    monkeypatch.setattr(onlyoffice_service, "convertir_pdf", echec)
    r = _action(api, employees, mid, "approuver", "associe")
    assert r.status_code == 200 and r.json()["statut"] == "approuvee"
    assert r.json()["pdf"] is False and "injoignable" in r.json()["pdfErreur"]
    monkeypatch.setattr(onlyoffice_service, "convertir_pdf", lambda rapport, version: b"%PDF-1.7")
    r = _action(api, employees, mid, "pdf", "assistant")
    assert r.json()["pdf"] is True and r.json()["pdfErreur"] is None


# --- ONLYOFFICE -------------------------------------------------------------------------------


def test_config_editeur_mode_et_jwt(api, employees, demo):
    mid = demo["missionId"]
    assert api.get(f"/missions/{mid}/rapport/editeur", headers=_h(employees, "assistant")).status_code == 400
    _generer(api, employees, mid)
    rid = _rapport_id(mid)
    data = api.get(f"/missions/{mid}/rapport/editeur", headers=_h(employees, "assistant")).json()
    config = data["config"]
    assert data["mode"] == "edit" and config["document"]["key"] == f"{rid}-v1"
    assert config["editorConfig"]["callbackUrl"].startswith(f"http://host.docker.internal:8000/onlyoffice/callback/{rid}")
    assert jwt.decode(config["token"], OO_SECRET, algorithms=["HS256"])["document"]["key"] == config["document"]["key"]
    assert api.get(f"/missions/{mid}/rapport/editeur", headers=_h(employees, "senior")).status_code == 403
    url = config["document"]["url"].replace("http://host.docker.internal:8000", "")
    assert api.get(url).status_code == 200
    assert api.get(url.replace("jeton=", "jeton=x")).status_code == 403


def test_callback_jwt_invalide_refuse(api, employees, demo):
    mid = demo["missionId"]
    _generer(api, employees, mid)
    corps = {"key": f"{_rapport_id(mid)}-v1", "status": 2, "url": "http://localhost:8080/cache/f.pptx", "users": []}
    assert _callback(api, mid, corps, secret="mauvais-secret").status_code == 403
    assert _callback(api, mid, corps, jeton_api="faux").status_code == 403
    assert len(db.rapports.find_one({"missionId": mid})["versions"]) == 1


def test_edition_onlyoffice_et_regeneration(api, employees, demo, monkeypatch):
    mid = demo["missionId"]
    _generer(api, employees, mid)
    rid = _rapport_id(mid)
    k1 = api.get(f"/missions/{mid}/rapport/editeur", headers=_h(employees, "assistant")).json()["config"]["document"]["key"]
    k2 = api.get(f"/missions/{mid}/rapport/editeur", headers=_h(employees, "manager")).json()["config"]["document"]["key"]
    assert k1 == k2 == f"{rid}-v1"  # co-édition

    assert _callback(api, mid, {"key": k1, "status": 1, "users": [employees["assistant"]["id"]]}).json() == {"error": 0}
    r = _generer(api, employees, mid, force=True)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "edition_en_cours"
    # Soumission bloquée tant que l'éditeur est ouvert.
    assert any("éditeur" in m for m in _action(api, employees, mid, "soumettre", "assistant").json()["detail"]["motifs"])

    modifie = _pptx(api, employees, mid, 1)
    _forme(modifie.slides[6], "faits_marquants").text_frame.text = "Fait marquant ajouté dans l'éditeur"
    buffer = io.BytesIO()
    modifie.save(buffer)
    monkeypatch.setattr(onlyoffice_service, "telecharger_depuis_document_server", lambda url: buffer.getvalue())
    u = [employees["assistant"]["id"]]
    assert _callback(api, mid, {"key": k1, "status": 2, "url": "http://localhost:8080/cache/b.pptx", "users": u}).json() == {"error": 0}

    rapport = api.get(f"/missions/{mid}/rapport", headers=_h(employees, "manager")).json()
    assert rapport["statut"] == "brouillon" and rapport["modificationsOnlyoffice"] is True
    assert [v["origine"] for v in rapport["versions"]] == ["edition_onlyoffice", "generation"]
    assert rapport["sessionEdition"] is None
    assert "Fait marquant ajouté dans l'éditeur" in _textes(_pptx(api, employees, mid, 2))

    r = _generer(api, employees, mid)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "modifications_onlyoffice"
    r = _generer(api, employees, mid, force=True)
    assert r.status_code == 200 and r.json()["versions"][0]["numero"] == 3


def test_zone_du_circuit_supprimee_dans_l_editeur(api, employees, demo, monkeypatch):
    mid = demo["missionId"]
    _generer(api, employees, mid)
    k = api.get(f"/missions/{mid}/rapport/editeur", headers=_h(employees, "assistant")).json()["config"]["document"]["key"]
    modifie = _pptx(api, employees, mid, 1)
    tab = _forme(modifie.slides[-1], "tab_validation")
    tab._element.getparent().remove(tab._element)
    buffer = io.BytesIO()
    modifie.save(buffer)
    monkeypatch.setattr(onlyoffice_service, "telecharger_depuis_document_server", lambda url: buffer.getvalue())
    _callback(api, mid, {"key": k, "status": 2, "url": "http://localhost:8080/cache/x.pptx", "users": []})
    r = _action(api, employees, mid, "soumettre", "assistant")
    assert r.status_code == 409 and "tab_validation" in r.json()["detail"]
    assert db.rapports.find_one({"missionId": mid})["statut"] == "brouillon"


# --- Saisie & restitution ---------------------------------------------------------------------


def test_saisie_controles_et_verrou(api, employees, demo):
    mid = demo["missionId"]
    s = _saisie(api, employees, mid)
    assert s["modifiable"] is True
    assert {c["cycleCode"] for c in s["referentiels"]["constats"]} == {"A", "B", "C", "E", "K"}
    assert [a["nom"] for a in s["referentiels"]["associes"]] == [ASSOCIE]

    def put(modifier, qui="assistant"):
        return _maj_saisie(api, employees, mid, modifier, qui)

    aj_e = demo["ajustements"]["E"]

    def demi_ecriture(x):
        x["ecritures"] = [e for e in x["ecritures"] if e["cycleCode"] != "E"]
        x["ecritures"].append({"cycleCode": "E", "libelle": "Moitié d'écriture", "ajustementIds": aj_e[:1]})
        for c in x["constats"].values():
            if c["ecritureId"] == demo["ecritures"]["E"]:
                c["ecritureId"] = None

    r = put(demi_ecriture)
    assert r.status_code == 400 and "pas équilibrée" in r.json()["detail"]
    r = put(lambda x: x["pointsAjoutes"][0].update(ecritureId="inexistante"))
    assert r.status_code == 400 and "inexistante" in r.json()["detail"]
    r = put(lambda x: x.update(associeId=employees["manager"]["id"]))
    assert r.status_code == 400 and "Associé" in r.json()["detail"]
    r = put(lambda x: x["pointsAjoutes"].append({"cycleCode": "B", "constat": "Nouveau", "type": "point_attention"}))
    assert r.status_code == 200, r.text
    assert all(p["id"] for p in r.json()["saisie"]["pointsAjoutes"])
    # Version périmée : conflit ; non affecté : refusé.
    assert api.put(f"/missions/{mid}/rapport/saisie", json={"saisie": s["saisie"], "version": s["version"]},
                   headers=_h(employees, "assistant")).status_code == 409
    v = r.json()["version"]
    assert api.put(f"/missions/{mid}/rapport/saisie", json={"saisie": s["saisie"], "version": v},
                   headers=_h(employees, "senior")).status_code == 403


def test_generation_reservee_aux_affectes(api, employees, demo):
    assert _generer(api, employees, demo["missionId"], "senior").status_code == 403


def test_restitution_jamais_verrouillee(api, employees, demo):
    mid = demo["missionId"]
    h = _h(employees, "assistant")
    r = api.get(f"/missions/{mid}/restitution", headers=h).json()
    assert r["modifiable"] is True and r["noteApprouvee"] is False and len(r["constats"]) == 5
    constat_k = demo["constats"]["K"][0]
    payload = {
        "reunion": {"date": "2026-04-12", "lieu": "Visioconférence", "participantsCabinet": [employees["manager"]["id"]],
                    "participantsClient": [{"nom": "Marie YAO", "fonction": "DAF"}, {"nom": "", "fonction": ""}]},
        "commentaires": {constat_k: {"commentaireClient": "Accord.", "reponseManagement": "Piste d'audit activée en mai."}},
        "version": r["version"],
    }
    r = api.put(f"/missions/{mid}/restitution", json=payload, headers=h)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["reunion"]["participantsCabinet"] == [{"id": employees["manager"]["id"], "nom": MANAGER}]
    assert data["reunion"]["participantsClient"] == [{"nom": "Marie YAO", "fonction": "DAF"}]
    assert api.put(f"/missions/{mid}/restitution", json=payload, headers=h).status_code == 409  # version périmée
    payload["version"] = data["version"]
    assert api.put(f"/missions/{mid}/restitution", json=payload, headers=_h(employees, "senior")).status_code == 403


# --- Purge de l'ancien format (Q12) -----------------------------------------------------------


def test_purge_anciens_rapports(api, capsys):
    import gridfs

    from scripts.purger_anciens_rapports import BUCKET, purger

    bucket = gridfs.GridFSBucket(db, bucket_name=BUCKET)
    ancien = db.rapports.insert_one({"missionId": "m1", "statut": "emis", "versions": [{"numero": 1}]}).inserted_id
    note_id = db.rapports.insert_one({"missionId": "m2", "format": "note_synthese", "statut": "brouillon"}).inserted_id
    f_ancien = bucket.upload_from_stream("rapport_v1.pptx", io.BytesIO(b"x"), metadata={"rapportId": str(ancien)})
    f_note = bucket.upload_from_stream("note_v1.pptx", io.BytesIO(b"y"), metadata={"rapportId": str(note_id)})

    assert purger(db) == {"rapports": 1, "fichiers": 1}  # simulation : rien n'est supprimé
    assert db.rapports.count_documents({}) == 2
    assert purger(db, confirmer=True) == {"rapports": 1, "fichiers": 1}
    assert [r["_id"] for r in db.rapports.find()] == [note_id]
    ids = {f["_id"] for f in db[f"{BUCKET}.files"].find()}
    assert f_note in ids and f_ancien not in ids


# --- Arrondis (M FCFA) ------------------------------------------------------------------------


def _dec(texte):
    from decimal import Decimal

    return Decimal(texte.replace(" ", "").replace(" ", "").replace(",", ".").replace("+", ""))


def test_arrondi_commercial_des_montants():
    m = note.m
    assert m(-5_550_000, signe=True) == "-5,6"  # round() donnait -5,5
    assert m(-4_900_000) == "-4,9" and m(-650_000) == "-0,7"  # -4,9 - 0,7 = -5,6
    assert m(1_250_000) == "1,3" and m(-1_250_000) == "-1,3"  # 5 : on s'éloigne de zéro
    assert m(79_350_000, signe=True) == "+79,4" and m(-35_755_000) == "-35,8"
    assert m(1_185_000_000) == "1 185,0" and m(0, signe=True) == "0,0" and m(None) is None
    assert note.pct(0.10747663551401869) == "+10,7 %" and note.pct(-0.1381) == "-13,8 %"


def test_etiquettes_de_la_cascade_s_additionnent():
    from app.services.rapport.arrondis import etiquettes_cascade

    causes = [79_350_000, -20_770_000, -35_755_000, -1_960_000, 1_640_000, -2_240_000]  # SAVEDO
    n1, etiquettes, n = etiquettes_cascade(41_500_000, causes, 61_765_000, equilibree=True)
    assert n1 + sum(etiquettes) == n == _dec("61,8")
    # Arrondi simple : 41,5 + 79,4 - 20,8 - 35,8 - 2,0 + 1,6 - 2,2 = 61,7 ; l'écart de 0,1 va au plus
    # fort reste (-35,755 -> -35,7), les autres étiquettes sont l'arrondi commercial.
    assert [str(x) for x in etiquettes] == ["79.4", "-20.8", "-35.7", "-2.0", "1.6", "-2.2"]
    # Cascade déséquilibrée : arrondi simple, l'écart n'est pas masqué.
    _, brutes, _ = etiquettes_cascade(41_500_000, causes, 61_765_000, equilibree=False)
    assert brutes[2] == _dec("-35,8") and n1 + sum(brutes) != n


def test_cascade_generee_lisible_au_dixieme_pres(api, employees, demo):
    from pptx.oxml.ns import qn

    mid = demo["missionId"]
    _generer(api, employees, mid)
    chart = _forme(_pptx(api, employees, mid, 1).slides[8], "chart_cascade").chart
    etiquettes = [_dec(t.text) for t in chart._chartSpace.iter(qn("a:t"))]
    assert len(etiquettes) == 8  # résultat N-1, 6 causes, résultat N
    # N-1 + causes = N, donc la somme des 8 étiquettes vaut deux fois le résultat N affiché.
    assert sum(etiquettes) == 2 * _dec("61,8")
    # Les montants exacts (barres, contrôle d'équilibre) ne changent pas.
    cascade = api.get(f"/missions/{mid}/rapport/apercu", headers=_h(employees, "assistant")).json()["chiffres"]["cascade"]
    assert cascade["ok"] is True and cascade["causes"][2]["montant"] == pytest.approx(-35_755_000)


def test_total_slide_10_egal_somme_des_lignes_affichees(api, employees, demo):
    mid = demo["missionId"]

    def deux_points(s):  # -1,25 M chacun : lignes -1,3 ; total exact -7,19 M, affiché -7,3
        s["pointsAjoutes"] += [{"cycleCode": "G", "constat": f"Stock à déprécier n° {i}", "type": "ajustement_non_passe",
                                "incidence": -1_250_000, "traitement": "Refusé"} for i in (1, 2)]

    assert _maj_saisie(api, employees, mid, deux_points).status_code == 200
    _generer(api, employees, mid)
    prs = _pptx(api, employees, mid, 1)
    lignes, total = [], None
    for slide in prs.slides:
        tab = _forme(slide, "tab_points")
        if tab is None:
            continue
        for row in list(tab.table.rows)[1:]:
            cells = [c.text for c in row.cells]
            if cells[1] == "Total des ajustements non passés":
                total = _dec(cells[3])
            elif cells[4] == "Ajustement non passé":
                lignes.append(_dec(cells[3]))
    assert lignes == [_dec("-1,2"), _dec("-3,5"), _dec("-1,3"), _dec("-1,3")]
    assert total == sum(lignes) == _dec("-7,3")


# --- Cohérence couverture / slide 4 -----------------------------------------------------------


def test_coherence_libelle_et_livrables():
    from app.services.rapport.donnees import coherence_perimetre

    livrables = [{"domaine": "Fiscal", "statut": "Fait"}, {"domaine": "Social", "statut": "Hors mission"}]
    assert coherence_perimetre({"libelleMission": "Tenue des comptes, avec assistance fiscale", "livrables": livrables}) == []
    avec_social = coherence_perimetre({"libelleMission": "Tenue, avec assistance sociale et fiscale", "livrables": livrables})
    assert len(avec_social) == 1 and "mentionne le social" in avec_social[0] and "Hors mission" in avec_social[0]
    sans_fiscal = coherence_perimetre({"libelleMission": "Tenue des comptes annuels", "livrables": livrables})
    assert len(sans_fiscal) == 1 and "inclut le fiscal" in sans_fiscal[0]
    # Ligne sans statut : non comparée ; « sociaux » compte comme une mention du social.
    assert coherence_perimetre({"libelleMission": "Travaux sociaux", "livrables": [{"domaine": "Social", "statut": ""}]}) == []


def test_incoherence_perimetre_avertit_sans_bloquer(api, employees, demo):
    mid = demo["missionId"]
    libelle = "Mission de tenue des comptes annuels SYSCOHADA, avec assistance sociale et fiscale"
    assert _maj_saisie(api, employees, mid, lambda s: s.update(libelleMission=libelle)).status_code == 200
    r = _generer(api, employees, mid)
    assert any("mentionne le social" in a for a in r.json()["generation"]["avertissements"])
    apercu = api.get(f"/missions/{mid}/rapport/apercu", headers=_h(employees, "assistant")).json()
    assert any("mentionne le social" in a for a in apercu["avertissements"])
    assert apercu["bloquants"] == []
    assert _action(api, employees, mid, "soumettre", "assistant").status_code == 200


# --- Écarts calculés sur les valeurs affichées ------------------------------------------------


def test_ecart_affiche():
    # 1,25 M - 1,14 M : exact 0,11 -> 0,1 ; affiché 1,3 - 1,1 = 0,2.
    assert note.ecart_affiche(1_250_000, 1_140_000, signe=True) == "+0,2"
    assert note.m(1_250_000 - 1_140_000, signe=True) == "+0,1"
    assert note.ecart_affiche(None, 1_000_000) is None and note.ecart_affiche(9_140_000, 12_250_000) == "-3,2"


def test_variations_slides_3_et_8_sur_valeurs_affichees(api, employees, demo, monkeypatch):
    from app.services.rapport import donnees

    vrai = donnees.chiffres.agregats

    def tresorerie_a_arrondir(etats_n, etats_n1):  # TN : 81,25 M / 73,14 M
        lignes = vrai(etats_n, etats_n1)
        for a in lignes:
            if a["ref"] == "TN":
                a.update(n=81_250_000, n1=73_140_000, ecart=8_110_000, variation=8_110_000 / 73_140_000)
        return lignes

    monkeypatch.setattr(donnees.chiffres, "agregats", tresorerie_a_arrondir)
    mid = demo["missionId"]
    _generer(api, employees, mid)
    prs = _pptx(api, employees, mid, 1)
    ligne_tn = [c.text.replace(" ", " ") for c in list(_forme(prs.slides[7], "tab_chiffres").table.rows)[-1].cells]
    assert ligne_tn[1:5] == ["81,3", "73,1", "+8,2", "+11,1 %"]  # variation affichée ; Var. % sur l'exact (11,09 %)
    assert _forme(prs.slides[2], "kpi_treso_var").text_frame.text.startswith("+8,2")


def test_reste_a_encaisser_sur_valeurs_affichees(api, employees, demo):
    mid = demo["missionId"]
    honoraires = {"prevus": 12_000_000, "factures": 12_250_000, "encaisses": 9_140_000}  # exact 3,11 M
    assert _maj_saisie(api, employees, mid, lambda s: s.update(honoraires=honoraires)).status_code == 200
    _generer(api, employees, mid)
    lignes = [[c.text for c in row.cells] for row in _forme(_pptx(api, employees, mid, 1).slides[11], "tab_honoraires").table.rows]
    assert [l[1] for l in lignes[1:5]] == ["12,0", "12,3", "9,1", "3,2"]
