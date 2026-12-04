from typing import Literal

from pydantic import BaseModel, Field

# --- Phase 6 : note de synthèse de fin de mission ---------------------------------------------
# Tout ce que la note contient sans source dans EC Perform. Les éléments rattachés à des objets
# existants le sont par leur id (constat, ajustement de la Phase 4) : les modèles des phases 1 à 5
# ne sont pas modifiés. Cf. docs/phase6/mapping_note_synthese.md.

LIBELLE_MISSION_DEFAUT = (
    "Mission de tenue et de présentation des comptes annuels SYSCOHADA, avec assistance sociale et fiscale"
)
StatutDossier = Literal["pret", "reserve", "non", ""]
TypePoint = Literal["ajustement_passe", "ajustement_non_passe", "point_attention", "recommandation", ""]


class Balances(BaseModel):
    """Balances retenues (ids de documents de la Phase 1). None = choix par défaut, comme l'écran
    « États financiers »."""

    documentIdN: str | None = None
    documentIdNMoins1: str | None = None


class Livrable(BaseModel):
    domaine: str = ""
    prestation: str = ""
    volume: str = ""
    statut: Literal["Fait", "En cours", "À faire", "Hors mission", ""] = ""


class Difficulte(BaseModel):
    domaine: str = ""
    difficulte: str = ""
    amelioration: str = ""
    enReunion: bool | None = None


class Perspective(BaseModel):
    texte: str = ""
    # Événement postérieur à la clôture : à ajuster ou à mentionner en notes annexes.
    nature: Literal["post_cloture_ajuster", "post_cloture_annexe", "autre"] = "autre"


class Dates(BaseModel):  # AAAA-MM-JJ
    reunionPrevue: str = ""
    depotDsf: str = ""
    limiteDsf: str = ""


class ComplementConstat(BaseModel):
    """Compléments d'un constat de la Phase 4 pour la slide 10 (indexé par id de constat)."""

    retenu: bool | None = None  # None : retenu si sévérité Moyen ou Élevé
    titre: str = ""  # titre court ; vide = texte du constat
    type: TypePoint = ""
    ecritureId: str | None = None
    incidence: float | None = None  # FCFA, saisie quand aucune écriture n'est rattachée
    traitement: str = ""


class PointAjoute(BaseModel):
    """Point relevé hors Phase 4 (marqué comme tel)."""

    id: str | None = None
    cycleCode: str | None = None
    constat: str = ""
    type: TypePoint = ""
    ecritureId: str | None = None
    incidence: float | None = None
    traitement: str = ""


class Ecriture(BaseModel):
    """Écriture : regroupement équilibré d'ajustements de la Phase 4."""

    id: str | None = None
    cycleCode: str
    libelle: str = ""
    ajustementIds: list[str] = Field(default_factory=list)


class Cause(BaseModel):
    libelle: str = ""
    montant: float = 0  # FCFA


class LigneTemps(BaseModel):
    budget: float | None = None  # heures
    passe: float | None = None
    taux: float | None = None  # FCFA HT par heure (non affiché sur la slide)


class Temps(BaseModel):
    associe: LigneTemps = Field(default_factory=LigneTemps)
    manager: LigneTemps = Field(default_factory=LigneTemps)
    collaborateurs: LigneTemps = Field(default_factory=LigneTemps)


class Honoraires(BaseModel):  # FCFA HT
    prevus: float | None = None
    factures: float | None = None
    encaisses: float | None = None


class LettreAffirmation(BaseModel):
    statut: Literal["recue", "a_obtenir", ""] = ""
    date: str = ""


class Maintien(BaseModel):
    proposition: Literal["maintenir", "maintenir_conditions", "ne_pas_maintenir", ""] = ""
    lbcft: str = ""
    independance: str = ""
    comportement: str = ""


class LettreMission(BaseModel):
    decision: Literal["reconduire", "reviser", ""] = ""
    revision: str = ""
    dateEnvoi: str = ""


LIVRABLES_DEFAUT = [
    Livrable(domaine="Comptabilité", prestation="Saisie de la comptabilité courante"),
    Livrable(domaine="Comptes annuels", prestation="États financiers SYSCOHADA : bilan, compte de résultat, "
             "tableau des flux de trésorerie, notes annexes"),
    Livrable(domaine="Comptes annuels", prestation="Attestation de l'expert-comptable sur les comptes présentés"),
    Livrable(domaine="Fiscal", prestation="DSF annuelle et télédéclaration ; déclarations courantes (TVA, ITS, "
             "retenues à la source, acomptes d'IS ou IMF, patente)"),
    Livrable(domaine="Social", prestation="Bulletins de paie ; déclarations CNPS ; DISA annuelle"),
    Livrable(domaine="Juridique", prestation="Assemblée d'approbation des comptes ; dépôt au greffe du RCCM"),
]
DIFFICULTES_DEFAUT = [
    Difficulte(domaine="Comptabilité", difficulte="Pièces transmises tardivement ou non classées selon nos accords"),
    Difficulte(domaine="Comptes annuels",
               difficulte="Informations d'inventaire reçues tardivement (stocks, factures non parvenues)"),
    Difficulte(domaine="Paie et social", difficulte="Variables de paie transmises après la date de paie ; bulletins refaits"),
    Difficulte(domaine="Fiscal"),
    Difficulte(domaine="Organisation"),
]
HORS_PERIMETRE_DEFAUT = [
    "Inventaire physique des stocks (état détaillé fourni par le client)",
    "Lettrage des comptes de tiers",
]


class SaisieNote(BaseModel):
    # Général
    balances: Balances = Field(default_factory=Balances)
    refDossier: str = ""
    libelleMission: str = LIBELLE_MISSION_DEFAUT  # Q9 en attente : libellé modifiable
    associeId: str | None = None
    statut: StatutDossier = ""
    pointsCles: list[str] = Field(default_factory=list)
    decisions: list[str] = Field(default_factory=list)
    # 1. La mission
    livrables: list[Livrable] = Field(default_factory=lambda: [l.model_copy() for l in LIVRABLES_DEFAUT])
    horsPerimetre: list[str] = Field(default_factory=lambda: list(HORS_PERIMETRE_DEFAUT))
    dates: Dates = Field(default_factory=Dates)
    ecartCalendrier: str = "aucun"
    difficultes: list[Difficulte] = Field(default_factory=lambda: [d.model_copy() for d in DIFFICULTES_DEFAUT])
    # 2. Synthèse économique
    faitsMarquants: list[str] = Field(default_factory=list)
    perspectives: list[Perspective] = Field(default_factory=list)
    seuilVariation: float = 10  # %
    explications: dict[str, str] = Field(default_factory=dict)  # par ref d'agrégat (XB, XC... TN)
    causes: list[Cause] | None = None  # None : 6 causes calculées
    # 3. Synthèse technique
    constats: dict[str, ComplementConstat] = Field(default_factory=dict)
    pointsAjoutes: list[PointAjoute] = Field(default_factory=list)
    ecritures: list[Ecriture] = Field(default_factory=list)
    seuilSignification: float | None = None  # FCFA
    social: list[str] = Field(default_factory=list)
    fiscal: list[str] = Field(default_factory=list)
    suiviN1: list[str] = Field(default_factory=list)
    lettreAffirmation: LettreAffirmation = Field(default_factory=LettreAffirmation)
    lettreRecommandations: Literal["a_emettre", "sans_objet", ""] = ""
    # 4. Synthèse administrative
    temps: Temps = Field(default_factory=Temps)
    honoraires: Honoraires = Field(default_factory=Honoraires)
    causesDepassement: str = ""
    horsLettre: str = ""
    maintien: Maintien = Field(default_factory=Maintien)
    lettreMission: LettreMission = Field(default_factory=LettreMission)


class SaisieUpdate(BaseModel):
    saisie: SaisieNote
    version: int


class Rejet(BaseModel):
    commentaire: str


# --- Phase 6 : restitution client -----------------------------------------------------------


class ParticipantClient(BaseModel):
    nom: str = ""
    fonction: str = ""


class Reunion(BaseModel):
    date: str = ""  # AAAA-MM-JJ
    lieu: str = ""
    participantsCabinet: list[str] = Field(default_factory=list)  # ids d'employés
    participantsClient: list[ParticipantClient] = Field(default_factory=list)


class CommentaireConstat(BaseModel):
    commentaireClient: str = ""
    reponseManagement: str = ""


class RestitutionUpdate(BaseModel):
    reunion: Reunion
    commentaires: dict[str, CommentaireConstat] = Field(default_factory=dict)  # par id de constat
    version: int
