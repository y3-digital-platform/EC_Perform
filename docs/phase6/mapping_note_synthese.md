# Phase 6 – Note de synthèse de fin de mission : mapping et plan

> Statut : **v2, à valider avant implémentation**. Elle intègre les états financiers et les tableaux de bord, ainsi que
> les réponses du 04/12/2026 aux questions de la v1. Seule la Q9 reste en attente.
> Remplace `mapping_rapport.md` (rapport de 90 slides, abandonné).
> Modèle analysé : `docs/phase6/Y3_EC_Note_de_synthese_modele_v1.pptx`, 13 slides 16:9 (10 × 5,625 po), toutes sur la
> disposition « Vide ». Les zones à compléter sont en rouge `#D0021B`, entre crochets. Couleur du texte normal : `#1A2535`
> (corps), ou la couleur non rouge déjà présente dans la même zone (`#FFFFFF` sur la couverture, `#00609C` pour les
> variations de la slide 3).

Légende des sources :
- **EF** : moteur des états financiers et des tableaux de bord (§ 2) ;
- **EC** : autre donnée d'EC Perform (phases 1 à 5), lue sans écriture ;
- **Calc** : calculé à la génération, jamais saisi ;
- **Circuit** : enregistré par le circuit de validation de la note (§ 3) ;
- **Saisie** : saisi dans l'écran de préparation de la note (bloc `saisie` du document `rapports`) ;
- **Fixe** : texte du modèle, conservé tel quel.

---

## 0. Identification des zones dans le template

Le modèle est copié dans `backend/templates/note_synthese.pptx`. Un script versionné
(`backend/scripts/preparer_modele_note.py`) renomme les formes, ce qui permet de refaire l'opération sur une v2 du
modèle. Il ne change rien d'autre que les noms. Le générateur ne repère les zones **que par nom de forme** (et par
ligne et colonne dans les tableaux), jamais par position ni par texte.

Règles de remplissage :
- On remplace le texte des **runs** sans toucher à `<a:rPr>` (police, taille, gras) ni à `<a:pPr>` (alignement,
  espacement). Seul `solidFill` passe de `D0021B` à la couleur normale de la zone.
- Pour une liste (un paragraphe par élément), on duplique le premier paragraphe, puis on supprime les paragraphes en trop.
- Donnée manquante : le run reste **rouge entre crochets** dans le brouillon, et un avertissement nommant la zone
  s'affiche à l'écran. **La soumission en revue et l'approbation sont refusées tant que la dernière version contient un
  `[`** (Q5).
- Les notes de l'orateur sont supprimées (`notesSlide` et relations).

Pied de page des slides 2 à 13 : `pied_texte` = « Y3 Audit & Conseils · Note de synthèse · {client} · Exercice clos le
{date de clôture} · Document interne » (EC) ; `pied_page` = « {n} / {total} » (Calc, slides de continuation comprises).

---

## 1. Mapping par slide

### Slide 1 – Couverture

| Zone (nom proposé) | Contenu du modèle | Source | Détail |
|---|---|---|---|
| `couv_titre` (ZoneTexte 6) | [Client] / Comptes de l'exercice clos le [31/12/N] | EC | Client : `fiche.denomination`, sinon `client.raisonSociale`. Date de clôture : année de la balance N retenue (§ 2.1) + jour et mois de fin de `client.exerciceComptable` (« 31/12 - 31/12 ») ; à défaut « 31/12 ». |
| `couv_mission` (ZoneTexte 7) | Mission de tenue et de présentation… | Saisie | **Q9 en attente du référent métier.** Champ modifiable, pré-rempli avec le libellé du modèle. |
| `couv_circuit` (ZoneTexte 9), 3 paragraphes | Préparée par / Revue par / Approuvée par : [nom], le [date] | Circuit | Nom de l'employé et date de chaque étape. Étape non franchie : « — » en gris, ce qui ne bloque pas le contrôle des crochets. |
| `couv_ref` (ZoneTexte 11) | Réf. dossier : [code client] | Saisie | Q8. |
| ZoneTexte 5, 10 ; logo | Mentions et logo | Fixe | |

### Slide 2 – Sommaire

| Zone | Source | Détail |
|---|---|---|
| `som_page_synthese`, `som_page_1` à `som_page_4` | Calc | Première slide de chaque partie, recalculée après l'insertion des slides de continuation. |
| Autres textes | Fixe | |

### Slide 3 – Synthèse en une page

| Zone | Source | Détail |
|---|---|---|
| `statut_pret`, `statut_reserve`, `statut_non` (ellipses 9, 11, 13) | Saisie | Statut choisi parmi les trois. L'ellipse retenue est remplie en vert Y3 `80C342`, avec une coche ; les autres restent vides. |
| `statut_consigne` (ZoneTexte 15) | Saisie | Remplacée par « Statut retenu : {libellé} ». Avertissement non bloquant si « Comptes prêts à signer » est retenu alors que des cycles ne sont pas clôturés, qu'un contrôle du moteur est en échec ou que les ajustements non passés dépassent le seuil. |
| `kpi_ca` | EF | `valeurs["XB"]` du compte de résultat N. |
| `kpi_rn` | EF | `valeurs["XI"]` N. |
| `kpi_cp` | EF | `valeursPassif["CP"]` N (total capitaux propres et ressources assimilées). |
| `kpi_treso` | EF | `equilibre_financier(etats)["tresorerieNette"]` N (BT − DT). |
| `kpi_ca_var`, `kpi_rn_var` | Calc | `tableaux_de_bord_engine.variation(n, n1)` (base \|N-1\|). « n.s. » quand il renvoie `None`. |
| `kpi_treso_var` | Calc | Variation **en valeur** (« +4,2 vs N-1 »), comme dans le modèle. |
| `kpi_cp_moitie` | Calc | CP N ≥ CA N / 2 → « ≥ ½ du capital social », sinon « < ½ du capital social » en rouge d'alerte, et un point est proposé dans « Décisions attendues ». |
| `points_cles` | Saisie | De 1 à 3 points. |
| `decisions` | Saisie, pré-remplie | Proposé à la première ouverture : une ligne par ajustement non passé, plus l'alerte sur les capitaux propres. Modifiable ensuite. |

Montants en M FCFA, arrondis à 1 décimale (consigne de la slide). L'arrondi est fait à l'affichage seulement : les
calculs et les contrôles portent sur les montants en FCFA.

### Slide 4 – Rappels de la mission et livrables (tableau `tab_livrables`)

| Colonne | Source | Détail |
|---|---|---|
| Domaine, Prestation prévue, Volume ou livrable, Statut | Saisie | Tableau pré-rempli avec les 6 lignes du modèle, nombre de lignes libre. Statut : Fait / En cours / À faire / Hors mission. |

### Slide 5 – Intervention et déroulement

| Zone | Source | Détail |
|---|---|---|
| `equipe` – Associé signataire | Saisie | Désigné dans la note, parmi les employés de grade Associé. **Seul lui peut approuver** (Q3). |
| – Chef de mission | EC | `intervenants(mission, "manager")`. |
| – Collaborateur(s) | EC | `mission.equipe` + affectés aux cycles, hors managers et associé : « Prénom Nom, grade ». |
| `hors_perimetre` | Saisie | Liste ; les 2 exemples du modèle sont proposés. |
| `calendrier` – Réception de la balance | EC | `dateReception` du document de la balance N retenue. |
| – Revue du chef de mission | EC | Dernière validation de niveau Manager sur les cycles (`cycle_revisions.validations.manager.le`). |
| – Réunion de synthèse | Saisie | Date **prévue** ; la date de la restitution est proposée si elle est déjà saisie. |
| – Dépôt de la DSF, limite légale | Saisie | |
| Chevrons « Déroulement » | Fixe | |
| `ecart_calendrier` | Saisie | « aucun » par défaut. |

### Slide 6 – Difficultés et améliorations (tableau `tab_difficultes`)

Toutes les colonnes sont saisies. Le tableau est pré-rempli avec les 5 lignes du modèle, comme suggestions. Le nombre de
lignes est libre.

### Slide 7 – Faits marquants et post-clôture

`faits_marquants` et `perspectives` : listes saisies. Chaque événement post-clôture est qualifié « à ajuster » ou « à
mentionner en notes annexes ».

### Slide 8 – Chiffres clés N / N-1 (tableau `tab_chiffres`, 8 lignes fixes)

| Agrégat | Source N et N-1 (EF) |
|---|---|
| Chiffre d'affaires | `compteDeResultat.valeurs["XB"]` |
| Valeur ajoutée | `valeurs["XC"]` |
| Excédent brut d'exploitation | `valeurs["XD"]` |
| Résultat d'exploitation | `valeurs["XE"]` |
| Résultat net | `valeurs["XI"]` |
| Capitaux propres | `bilan.valeursPassif["CP"]` |
| Dettes financières | `bilan.valeursPassif["DD"]` = DA + DB + DC, provisions pour risques et charges comprises (Q10) |
| Trésorerie nette | `equilibre_financier(etats)["tresorerieNette"]` |

| Colonne | Source | Détail |
|---|---|---|
| Variation | Calc | N − N-1. |
| Var. % | Calc | `variation()` du moteur des tableaux de bord ; « n.s. » si `None`. |
| Explication | Saisie | **Obligatoire** quand \|Var. %\| dépasse le seuil de variation (Saisie, 10 % par défaut) : sans explication, la zone reste rouge. |

Sans balance N-1, les colonnes N-1, Variation et Var. % restent en zones signalées, avec un avertissement.

### Slide 9 – Cascade du résultat net (graphique natif)

Les formes dessinées (rectangles 9 à 33, ZoneTexte 34 « Schéma indicatif ») sont supprimées et remplacées par un
graphique en **barres empilées** (`chart_cascade`), avec 3 séries :
- `Base`, invisible ;
- `Favorable` en vert `80C342` ;
- `Défavorable` en rouge `D0021B`.

« Résultat N-1 » et « Résultat N » sont des barres pleines en navy `073E5D`. Les étiquettes sont en position `ctr`, et
les libellés en 8 pt, gris `4A5568`.

Les 6 causes sont calculées par défaut à partir des valeurs du moteur (charges en positif, comme dans le moteur), puis
restent modifiables : libellé, fusion, montant (Q6).

| Cause par défaut | Calcul (Δ = N − N-1) |
|---|---|
| Marge sur activité | Δ(XC + RG + RH + RI + RJ), soit la valeur ajoutée avant charges externes, impôts et taxes |
| Charges de personnel | −ΔRK |
| Autres charges externes | −Δ(RG + RH + RI + RJ) |
| Dotations et provisions | Δ(TJ − RL) |
| Résultat financier et HAO | Δ(XF + XH) |
| Impôt sur le résultat | −Δ(RQ + RS) |

Par construction, la somme vaut XI N − XI N-1, puisque XI = XC − RK + TJ − RL + XF + XH − RQ − RS. Il faut de 3 à 6
causes. **Contrôle bloquant pour la soumission et l'approbation** : Σ causes = XI N − XI N-1, au FCFA près (tolérance
`TOLERANCE` du moteur). L'écran affiche l'écart ; le brouillon reste générable, avec un avertissement.

### Slide 10 – Points relevés (tableau `tab_points`, ligne Total en dernier)

Deux origines (Q2) :
- **constats de la Phase 4** (`cycle_revisions.constats`), complétés dans la note et indexés par id, sans modifier la
  Phase 4 ;
- **points ajoutés dans la note**, marqués « Hors Phase 4 » à l'écran. Dans le fichier, la colonne Cycle porte le
  cycle choisi, ou « — ».

| Colonne | Source | Détail |
|---|---|---|
| Retenu | Saisie | Par défaut : constats de sévérité Moyen ou Élevé, et tous les points ajoutés. |
| N° | Calc | Numérotation continue. |
| Cycle | EC ou Saisie | |
| Constat | EC + Saisie | Texte de la Phase 4, ou titre court saisi. |
| Incidence résultat | Calc ou Saisie | Constat rattaché à une **écriture** (regroupement équilibré d'ajustements de la Phase 4, mécanisme `saisie.ecritures` repris) : Σ(crédit − débit) des lignes en classes 6, 7 et 8. Sinon : montant saisi, ou « n.a. ». |
| Type | Saisie | Ajustement passé / Ajustement non passé / Point d'attention / Recommandation, avec la pastille de la légende du modèle. |
| Traitement retenu | Saisie | |
| **Total des ajustements non passés** | Calc | Σ incidences « Ajustement non passé ». |
| Seuil de signification | Saisie | « Seuil de signification : {seuil} – {dépassé / non dépassé} ». |

Un « Ajustement passé » rattaché à une écriture **modifie les comptes de la balance N avant le moteur** (§ 2.2). Un
ajustement passé sans écriture (montant saisi) ne le peut pas : il fait l'objet d'un avertissement (« incidence non
reportée dans les chiffres »).

### Slide 11 – Social, fiscal, N+1

| Zone | Source | Détail |
|---|---|---|
| `social`, `fiscal`, `suivi_n1` | Saisie | Listes. |
| `docs_cloture` – Dossier de travail complet | Calc | « oui » si les 13 cycles sont `cloture`, sinon « non, cycles manquants : … ». |
| – Lettre d'affirmation | Saisie | Reçue le {date} / à obtenir. |
| – Lettre de recommandations | Saisie | « À émettre » est proposé quand un point est de type Recommandation. |

### Slide 12 – Temps, honoraires, rentabilité

| Zone | Source | Détail |
|---|---|---|
| `tab_temps` : heures budgétées / passées, **taux horaire** par ligne | Saisie | Q7. Les taux sont saisis dans la note (V1) et ne sont pas affichés sur la slide. |
| Écart, ligne Total | Calc | |
| `tab_honoraires` : prévus, facturés, encaissés | Saisie | M FCFA HT. |
| Reste à encaisser | Calc | Facturés − encaissés. |
| Taux de réalisation | Calc | Facturés / Σ(heures passées × taux horaire). |
| Causes du dépassement, travaux hors lettre | Saisie | |

### Slide 13 – Maintien de la mission et validation

| Zone | Source | Détail |
|---|---|---|
| `maintien` (proposition, LBC-FT, indépendance, comportement du client) | Saisie | Proposition : liste fermée. |
| `lettre_mission` (à reconduire / à réviser, date d'envoi) | Saisie | |
| `tab_validation` : Nom et Date | Circuit | Visa laissé vide. |

---

## 2. Chiffres financiers : moteur des états financiers

La table de correspondance des comptes aux postes de la v1 est **supprimée**. La note n'a pas de calcul propre : elle
appelle les mêmes fonctions que les écrans « États financiers » et « Tableaux de bord ».

### 2.1 Balances retenues

- Choix des balances : même règle que `etats_financiers_service.get_etats_financiers`. Par défaut, N = la balance la
  plus récente ; N-1 = celle de l'exercice précédent si son année est identifiable, sinon aucune.
- L'écran de préparation affiche les deux balances retenues et permet d'en choisir d'autres, comme l'écran États
  financiers. Le choix est enregistré dans `saisie.balances = {documentIdN, documentIdNMoins1}` (vide = choix par
  défaut).
- Refactorisation, **sans changement de comportement** pour les écrans existants : `get_etats_financiers` reçoit un
  paramètre optionnel `ajustements` (liste de lignes `{compte, sens, montant}`), appliqué aux comptes N après
  `parse_balance_document` et **avant** `compute_etats_financiers` / `compute_tft`. Sans ce paramètre, le résultat est
  identique à celui d'aujourd'hui.

### 2.2 Ajustements passés (Q1)

- Les lignes des écritures rattachées aux points « Ajustement passé » (slide 10) sont appliquées aux soldes de clôture N.
  Débit : `debitCloture += montant` ; crédit : `creditCloture += montant`, puis le solde est renetté. Un compte absent de
  la balance est créé avec le libellé de l'ajustement.
- La note l'indique sous le titre des slides 8 et 9 : « Balance N du {date} après ajustements passés (n écritures,
  incidence sur le résultat : x M FCFA) ». Sans ajustement passé : « Balance N du {date}, sans ajustement ».
- Conséquence : **sans ajustement passé, les chiffres de la note sont strictement ceux de l'écran États financiers pour
  la même balance.** C'est vérifié par un test (§ 6). Avec des ajustements passés, ils s'en écartent exactement de ces
  ajustements, et l'écran de la note affiche les deux colonnes (balance / après ajustements) pour XB, XI, CP et la
  trésorerie nette.

### 2.3 Agrégats

| Note | Moteur |
|---|---|
| CA, VA, EBE, RE, RN | `compteDeResultat.valeurs` : XB, XC, XD, XE, XI |
| Capitaux propres | `bilan.valeursPassif["CP"]` |
| Capital social (test du ½) | `bilan.valeursPassif["CA"]` |
| Dettes financières | `bilan.valeursPassif["DD"]` (DA + DB + DC) |
| Trésorerie nette | `tableaux_de_bord_engine.equilibre_financier(etats)["tresorerieNette"]` |
| Variations % | `tableaux_de_bord_engine.variation` |

### 2.4 Contrôles et avertissements repris du moteur

Ils sont affichés dans l'écran de la note, pour N et pour N-1 :
- `compteDeResultat.avertissements` : balance après affectation, comptes de gestion sans poste ;
- `bilan.avertissements` : comptes de bilan sans poste, balance déséquilibrée ;
- `controle.ok` du compte de résultat et du bilan, avec les écarts ;
- `comptesNonAffectes` (liste des numéros).

Un contrôle en échec n'empêche pas de générer le brouillon. **Il bloque la soumission en revue**, avec le message du
moteur. Je propose ce blocage, parce qu'une note bâtie sur des états financiers faux ne doit pas partir en revue ; dis-moi
si tu préfères un simple avertissement.

### 2.5 Démo SAVEDO (point 3)

Vérifié : dans `scripts/demo_savedo.py`, la balance **2024 (N-1) n'a aucun compte de gestion**. Tous les comptes des
classes 6 et 7 ont un solde de clôture N-1 à 0, et le moteur renvoie « balance établie après affectation ». Correction
prévue :
- ajouter un jeu `GESTION_N1` de soldes N-1 pour les comptes des classes 6, 7 et 8. Leur somme donne un bénéfice de
  41 500 000, égal au 131 actuel ;
- dans le fichier 2024, le compte 131 passe à 0, puisque la balance N-1 est avant détermination du résultat. Sans cela,
  la balance serait déséquilibrée et le bilan N-1 compterait le résultat deux fois. Le fichier 2025 ne change pas
  (ouverture 131 = −41 500 000, puis affectation) ;
- effet de bord à connaître : le contrôle d'intangibilité de la Phase 2 signalera un écart sur le 131 (clôture N-1 à 0,
  ouverture N à −41,5 M). C'est le comportement attendu de ce contrôle pour une balance N-1 avant affectation. Je ne
  modifie pas la Phase 2.

---

## 3. Circuit de validation

Statuts du document `rapports` : `brouillon` → `preparee` → `revue` → `approuvee`. Le statut `approuvee` remplace
`emis` : version figée et lecture seule.

| Action | Qui | Contrôles bloquants | Effet |
|---|---|---|---|
| Générer, régénérer, éditer, saisir | Collaborateur affecté (`est_affecte`) | Statut `brouillon` | Blocage actuel de la régénération conservé (session ONLYOFFICE ouverte ; modifications ONLYOFFICE à écraser seulement avec confirmation). |
| Soumettre (« Préparée ») | Collaborateur affecté | Aucun `[` dans la dernière version (Q5) ; cascade équilibrée (Q6) ; contrôles du moteur au vert (§ 2.4) | Enregistre `preparee = {par, le}`. |
| Valider la revue (« Revue ») | Un des **managers désignés sur la mission** (`intervenants(mission, "manager")`, comparaison sur le nom complet comme `est_affecte`), **différent de celui qui a préparé** (Q4) | — | Enregistre `revue = {par, le}`. |
| Approuver (« Approuvée ») | **L'associé désigné dans la note**, et lui seul (Q3) | Les contrôles de la soumission, refaits | Enregistre `approuvee = {par, le}`, fige la version, lance l'export PDF (mécanisme existant). |
| Rejeter | L'acteur de l'étape suivante | **Commentaire obligatoire** | Rejet en revue : retour à `brouillon`. Rejet à l'approbation : retour à `preparee`, visa « Revue » effacé. Les rejets sont conservés dans un `historique`. |

Report des noms et dates dans le fichier : à chaque étape, le serveur **ne met à jour que** `couv_circuit` et
`tab_validation` dans la dernière version, en les retrouvant par leurs noms de forme, puis enregistre une nouvelle
version (origine `circuit`). Il ne régénère pas : les modifications faites dans ONLYOFFICE sont conservées. Si une forme
nommée a disparu après une édition dans ONLYOFFICE, l'étape est refusée avec un message.

---

## 4. Code existant : supprimé, réutilisé, adapté

### Réutilisé tel quel
- `etats_financiers_engine`, `tableaux_de_bord_engine` (fonctions `variation`, `equilibre_financier`), `balance_service`.
- `onlyoffice_service.py` (config JWT, callback, co-édition, `convertir_pdf`). Seul le test `statut == "emis"` devient
  `approuvee`.
- `EditeurOnlyoffice.vue`.
- Dans `rapport_service.py` : GridFS, versions, sessions, blocage de la régénération, téléchargement, export PDF.
- `restitution_service.py`, `RestitutionClient.vue`.

### Adapté
- `etats_financiers_service.get_etats_financiers` : paramètre optionnel `ajustements` (§ 2.1), sans effet s'il est absent.
- `rapport_service.py` : droits et circuit à la place de `emettre()`, sérialisation (circuit, contrôles, avertissements
  du moteur), `nom_fichier` (`Note_synthese_…`).
- `restitution_service.py` : le verrou `statut == "emis"` est supprimé. La restitution n'est plus jamais verrouillée
  par la note ; elle renvoie un drapeau `noteApprouvee` (Q11).
- `models/rapport.py` : `SaisieRapport` remplacé par `SaisieNote`. Réutilisés : `Ecriture` et sa validation d'équilibre,
  `ConstatSaisie.titre` (étendu).
- `services/rapport/donnees.py` : collecte limitée à la note, chiffres via le moteur (`get_etats_financiers`).
- `services/rapport/pagination.py` : estimation de hauteur des lignes de tableau, pour la réduction de police jusqu'à
  9 pt puis la slide de continuation.
- `core/permissions.py` : `peut_emettre_rapport` / `RANG_EMISSION_RAPPORT` remplacés par les droits du circuit.
  `peut_ouvrir_mission` est conservé à l'identique.
- `MissionWorkspaceModal.vue`, Phase 6 : sous-étapes **« Note de synthèse (interne) »** puis **« Restitution client »**
  (Q11). La restitution affiche un bandeau d'avertissement tant que la note n'est pas approuvée.
- `useRapport.js`, `EmissionRapport.vue` → `NoteSynthese.vue` (génération, avertissements, versions, éditeur, circuit).
- `PreparationRapport.vue` → `PreparationNote.vue`, un onglet par partie, sur le squelette existant (autosave avec
  verrou optimiste, éditeur d'écritures).
- `scripts/demo_savedo.py` (§ 2.5), plus une saisie complète de la note, des points typés et un ajustement non passé.
- `tests/test_rapport.py` → `tests/test_note_synthese.py`.
- `CLAUDE.md`, section Phase 6.

### Supprimé
- `scripts/construire_modele.py`, `templates/rapport_template.pptx`, `templates/assets/`. *À vérifier avant suppression :
  depuis, `origin/main` copie `templates/` dans l'image backend (correctif de déploiement). Je contrôlerai que rien
  d'autre n'utilise ces fichiers.*
- `services/rapport/builders.py`, `assembleur.py`, `textes.py`, `formules.py`. Ils sont remplacés par
  `remplissage.py` (formes nommées, tableaux, couleurs), `cascade.py` (graphique) et `note.py` (assemblage,
  continuation, pagination, sommaire).
- Modèle et écran : `points` et `blocs` par cycle, grand livre, `LettreMission`, `contexteComplement`, `actionnariat`,
  `intangibiliteCommentaire`, `dateRapport`, `risques` / `retenirCI`, `medias` et leurs 3 routes.
- `mapping_rapport.md` : conservé, marqué « remplacé ».
- **Script ponctuel** `scripts/purger_anciens_rapports.py` (Q12) : supprime les documents `rapports` à l'ancien format
  et leurs fichiers GridFS (`rapport_fichiers`). Il fonctionne en simulation par défaut et ne supprime qu'avec
  `--confirmer`.
- Phases 1 à 5 : aucune modification.

---

## 5. Décisions (réponses du 04/12/2026)

| Q | Décision |
|---|---|
| Q1 | Balance N + écritures « Ajustement passé », appliquées aux comptes avant le moteur ; la note l'indique (§ 2.2). |
| Q2 | Points hors Phase 4 autorisés, marqués comme tels. |
| Q3 | Seul l'associé désigné dans la note approuve. |
| Q4 | Revue par un des managers de la mission ; préparer et revoir par la même personne est interdit. |
| Q5 | Aucun `[` dès la soumission en revue. |
| Q6 | 6 causes calculées par défaut, modifiables ; blocage si Σ ≠ XI N − XI N-1. |
| Q7 | Taux horaires saisis dans la note (V1). |
| Q8 | Réf. dossier saisie dans la note (V1). |
| Q9 | **En attente du référent métier.** Libellé fixe pré-rempli, champ modifiable. |
| Q10 | DD du moteur (provisions comprises). |
| Q11 | « Note de synthèse (interne) » puis « Restitution client » ; restitution non verrouillée, avertissement tant que la note n'est pas approuvée. |
| Q12 | Script ponctuel de suppression des anciens rapports. |

Point nouveau à valider : le blocage de la soumission quand un contrôle du moteur est en échec (§ 2.4).

---

## 6. Vérification

1. Génération sur SAVEDO SA : 13 slides, aucun `[` (saisie complète), aucune note de l'orateur, cascade équilibrée.
2. **Identité avec l'écran États financiers** : sans ajustement passé, XB, XC, XD, XE, XI, CP, DD et la trésorerie
   nette de la note sont égaux, en N et en N-1, aux valeurs de `get_etats_financiers` et de `equilibre_financier` pour
   les mêmes balances. Avec un ajustement passé, l'écart vaut exactement son incidence.
3. Tableau long (slide 10 avec 25 points) : réduction de police jusqu'à 9 pt, puis slide de continuation « (suite) »,
   avec en-tête répété et Total en dernière ligne, pagination « n / 14 » et sommaire mis à jour.
4. Cascade déséquilibrée, et `[` restant : brouillon généré, soumission refusée avec le message.
5. Rendu LibreOffice des slides, comparé au rendu du modèle slide par slide.
6. Circuit : préparée → revue → rejet commenté → brouillon → préparée → revue → approuvée. Pour chaque étape :
   couverture et slide 13 renseignées ; refus pour un non-manager, pour le préparateur qui voudrait revoir, et pour un
   associé non désigné ; lecture seule et PDF après l'approbation.
7. Non-régression : `test_etats_financiers`, `test_tableaux_de_bord`, `test_tft` passent sans modification.
