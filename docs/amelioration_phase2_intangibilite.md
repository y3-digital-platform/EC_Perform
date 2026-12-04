# Amélioration à prévoir – Phase 2 : contrôle d'intangibilité et balance N-1 avant affectation

> Statut : **à prévoir**, non implémenté. Relevé le 04/12/2026 pendant la Phase 6 (note de synthèse).
> Code concerné : `backend/app/services/balance_engine.py`, `compute_intangibilite`.

## Constat

Le contrôle compare, compte par compte (classes 1 à 5), le solde d'**ouverture N** au solde de
**clôture N-1**. Il suppose que la balance N-1 est établie **après** affectation du résultat.

Chez la plupart des clients, la balance N-1 fournie est établie **avant** affectation :

- les comptes de gestion (classes 6, 7 et 8) portent encore leurs soldes de l'exercice ;
- le résultat N-1 ne figure dans aucun compte de bilan : le compte 13 est à 0 (ou absent).

À l'ouverture N, ce résultat apparaît en compte 13 (puis passe en 11 / 12 lors de l'affectation
votée en assemblée). Le contrôle signale alors un **faux écart** sur le compte 13, égal au résultat
N-1, et parfois sur les comptes 11 / 12 si l'affectation est déjà dans l'ouverture.

Exemple (démo SAVEDO SA, balance 2024 avant affectation) : clôture 2024 du compte 131 = 0 ;
ouverture 2025 = 41 500 000 créditeur, soit un écart de 41,5 M FCFA, alors que les comptes sont
cohérents.

## Correction proposée

1. Détecter une balance N-1 avant affectation : soldes de clôture non nuls en classes 6 à 8.
2. Dans ce cas, calculer le résultat N-1 = crédits − débits de clôture des classes 6 à 8, et
   l'ajouter au solde de clôture N-1 du compte 13 (sous-compte 131 si bénéfice, 139 si perte, ou
   le sous-compte présent à l'ouverture N), avant la comparaison.
3. Indiquer dans l'écran du contrôle que le résultat N-1 a été reporté sur le compte 13
   (montant et sens), pour que l'utilisateur sache d'où vient le solde comparé.
4. Les écarts restants sur 11 / 12 / 13 sont alors de vrais écarts ou l'affectation de l'exercice,
   à expliquer par le PV d'assemblée.

Tests à ajouter : balance N-1 avant affectation (bénéfice, puis perte), et balance N-1 déjà
affectée (aucun changement de comportement).

## Ce qui n'a pas été fait

La Phase 2 n'a pas été modifiée. La note de synthèse (Phase 6) n'utilise pas ce contrôle : ses
chiffres viennent du moteur des états financiers, qui traite correctement une balance N-1 avant
affectation (le résultat N-1 est recalculé à partir des classes 6 à 8).
