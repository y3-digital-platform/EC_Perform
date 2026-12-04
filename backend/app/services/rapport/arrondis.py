"""Arrondis des montants affichés en M FCFA (une décimale), sans dépendance pptx ni Mongo.

- Arrondi commercial (Decimal, ROUND_HALF_UP : 5 arrondi en s'éloignant de zéro), et non round(),
  qui arrondit au pair et subit la représentation binaire des flottants (-5,55 donnait -5,5).
- Un total ou une cascade affichés doivent se lire juste : le total d'un tableau est la somme des
  lignes affichées ; les étiquettes de la cascade s'additionnent pour donner le résultat N affiché
  (écart d'arrondi réparti par la méthode du plus fort reste). Les montants exacts, eux, ne
  changent pas : graphique, contrôles et seuils restent calculés au franc près.
"""

from decimal import ROUND_HALF_UP, Decimal

DIXIEME = Decimal("0.1")
MILLION = Decimal(1_000_000)
NBSP = " "


def millions_exacts(montant):
    """FCFA -> millions, sans arrondi (Decimal)."""
    return Decimal(str(montant)) / MILLION


def au_dixieme(valeur):
    return Decimal(valeur).quantize(DIXIEME, rounding=ROUND_HALF_UP)


def en_millions(montant):
    """FCFA -> millions arrondis au dixième (Decimal), ou None."""
    return None if montant is None else au_dixieme(millions_exacts(montant))


def texte(valeur, signe=False):
    """Decimal au dixième -> « 1 185,0 », « -5,6 », « +4,2 » (signe=True)."""
    if valeur is None:
        return None
    entier, decimale = f"{abs(valeur):.1f}".split(".")
    groupes = []
    while len(entier) > 3:
        groupes.insert(0, entier[-3:])
        entier = entier[:-3]
    corps = NBSP.join([entier] + groupes) + "," + decimale
    if valeur < 0:
        return f"-{corps}"
    return f"+{corps}" if signe and valeur > 0 else corps


def repartir(exacts, cible):
    """Arrondis au dixième des valeurs `exacts` (millions, Decimal) dont la somme vaut `cible`
    (Decimal au dixième), par la méthode du plus fort reste : l'écart d'arrondi est porté, par pas
    de 0,1, par les valeurs dont le reste (exact - arrondi) va le plus dans son sens ; à reste égal,
    par la plus grande valeur absolue."""
    arrondis = [au_dixieme(x) for x in exacts]
    ecart = cible - sum(arrondis, Decimal(0))
    if not arrondis or ecart == 0:
        return arrondis
    sens = 1 if ecart > 0 else -1
    ordre = sorted(range(len(exacts)), key=lambda i: (-sens * (exacts[i] - arrondis[i]), -abs(exacts[i])))
    pas = DIXIEME * sens
    for k in range(int(abs(ecart) / DIXIEME)):
        arrondis[ordre[k % len(ordre)]] += pas
    return arrondis


def etiquettes_cascade(resultat_n1, causes, resultat_n, equilibree):
    """Étiquettes (Decimal) de la cascade : résultat N-1, causes, résultat N. Cascade équilibrée :
    les causes arrondies sont ajustées pour que N-1 + causes = N à l'affichage. Cascade
    déséquilibrée (soumission bloquée) : arrondi simple, pour ne pas masquer l'écart."""
    n1, n = en_millions(resultat_n1), en_millions(resultat_n)
    exacts = [millions_exacts(c) for c in causes]
    libelles = repartir(exacts, n - n1) if equilibree else [au_dixieme(x) for x in exacts]
    return n1, libelles, n
