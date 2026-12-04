"""Référentiel SYSCOHADA révisé (2017) : la STRUCTURE des états financiers (postes, soldes,
ordre de présentation). Données seulement, aucune logique de calcul.

L'affectation des comptes aux postes n'est pas ici : elle est dans
app/data/mapping_syscohada_revise.json, au même format que mapping_simple.json de CAC Perform
(clé = préfixe de compte ; valeur = grouping, nature, ref, libelle, libelle_groupe).

À FAIRE VALIDER PAR UN AUDITEUR DU CABINET avant usage en mission.

Règle d'affectation : un compte va à l'entrée du mapping dont la clé est le PLUS LONG préfixe de
son numéro (ex. 6031 va à RB avant que 601 ou 60 ne soient envisagés). Un compte des classes 6, 7
ou 8 qui ne correspond à aucune entrée n'est jamais deviné : il est listé dans les « comptes non
affectés » du résultat.
"""

import json
from pathlib import Path

MAPPING_PATH = Path(__file__).resolve().parent.parent / "data" / "mapping_syscohada_revise.json"
NATURE_COMPTE_DE_RESULTAT = "Compte de résultat"


def charger_mapping(path=MAPPING_PATH):
    with open(path, encoding="utf-8") as fichier:
        return json.load(fichier)


# Postes du compte de résultat, dans l'ordre de présentation officiel.
# nature "produit" : montant = solde créditeur (crédit - débit) ;
# nature "charge" : montant = solde débiteur (débit - crédit).
# Un montant peut être négatif (ex. déstockage en TE, variation de stock en RB/RD/RF).
POSTES_COMPTE_DE_RESULTAT = [
    {"ref": "TA", "libelle": "Ventes de marchandises", "nature": "produit"},
    {"ref": "RA", "libelle": "Achats de marchandises", "nature": "charge"},
    {"ref": "RB", "libelle": "Variation de stocks de marchandises", "nature": "charge"},
    {"ref": "TB", "libelle": "Ventes de produits fabriqués", "nature": "produit"},
    {"ref": "TC", "libelle": "Travaux, services vendus", "nature": "produit"},
    {"ref": "TD", "libelle": "Produits accessoires", "nature": "produit"},
    {"ref": "TE", "libelle": "Production stockée (ou déstockage)", "nature": "produit"},
    {"ref": "TF", "libelle": "Production immobilisée", "nature": "produit"},
    {"ref": "TG", "libelle": "Subventions d'exploitation", "nature": "produit"},
    {"ref": "TH", "libelle": "Autres produits", "nature": "produit"},
    {"ref": "TI", "libelle": "Transferts de charges d'exploitation", "nature": "produit"},
    {"ref": "RC", "libelle": "Achats de matières premières et fournitures liées", "nature": "charge"},
    {"ref": "RD", "libelle": "Variation de stocks de matières premières et fournitures liées", "nature": "charge"},
    {"ref": "RE", "libelle": "Autres achats", "nature": "charge"},
    {"ref": "RF", "libelle": "Variation de stocks d'autres approvisionnements", "nature": "charge"},
    {"ref": "RG", "libelle": "Transports", "nature": "charge"},
    {"ref": "RH", "libelle": "Services extérieurs", "nature": "charge"},
    {"ref": "RI", "libelle": "Impôts et taxes", "nature": "charge"},
    {"ref": "RJ", "libelle": "Autres charges", "nature": "charge"},
    {"ref": "RK", "libelle": "Charges de personnel", "nature": "charge"},
    {"ref": "TJ", "libelle": "Reprises d'amortissements, de provisions et dépréciations", "nature": "produit"},
    {"ref": "RL", "libelle": "Dotations aux amortissements, aux provisions et dépréciations", "nature": "charge"},
    {"ref": "TK", "libelle": "Revenus financiers et assimilés", "nature": "produit"},
    {"ref": "TL", "libelle": "Reprises de provisions et dépréciations financières", "nature": "produit"},
    {"ref": "TM", "libelle": "Transferts de charges financières", "nature": "produit"},
    {"ref": "RM", "libelle": "Frais financiers et charges assimilées", "nature": "charge"},
    {"ref": "RN", "libelle": "Dotations aux provisions et aux dépréciations financières", "nature": "charge"},
    {"ref": "TN", "libelle": "Produits des cessions d'immobilisations", "nature": "produit"},
    {"ref": "TO", "libelle": "Autres produits HAO", "nature": "produit"},
    {"ref": "RO", "libelle": "Valeurs comptables des cessions d'immobilisations", "nature": "charge"},
    {"ref": "RP", "libelle": "Autres charges HAO", "nature": "charge"},
    {"ref": "RQ", "libelle": "Participation des travailleurs", "nature": "charge"},
    {"ref": "RS", "libelle": "Impôts sur le résultat", "nature": "charge"},
]

# Soldes intermédiaires, calculés dans cet ordre. Chaque terme : (signe, référence d'un poste ou
# d'un solde déjà calculé). Les postes « charge » sont des montants positifs : on les soustrait.
SOLDES_COMPTE_DE_RESULTAT = [
    {"ref": "XA", "libelle": "Marge commerciale", "termes": [(1, "TA"), (-1, "RA"), (-1, "RB")]},
    {"ref": "XB", "libelle": "Chiffre d'affaires", "termes": [(1, "TA"), (1, "TB"), (1, "TC"), (1, "TD")]},
    {
        "ref": "XC",
        "libelle": "Valeur ajoutée",
        "termes": [
            (1, "XA"), (1, "TB"), (1, "TC"), (1, "TD"), (1, "TE"), (1, "TF"), (1, "TG"), (1, "TH"), (1, "TI"),
            (-1, "RC"), (-1, "RD"), (-1, "RE"), (-1, "RF"), (-1, "RG"), (-1, "RH"), (-1, "RI"), (-1, "RJ"),
        ],
    },
    {"ref": "XD", "libelle": "Excédent brut d'exploitation", "termes": [(1, "XC"), (-1, "RK")]},
    {"ref": "XE", "libelle": "Résultat d'exploitation", "termes": [(1, "XD"), (1, "TJ"), (-1, "RL")]},
    {"ref": "XF", "libelle": "Résultat financier", "termes": [(1, "TK"), (1, "TL"), (1, "TM"), (-1, "RM"), (-1, "RN")]},
    {"ref": "XG", "libelle": "Résultat des activités ordinaires", "termes": [(1, "XE"), (1, "XF")]},
    {"ref": "XH", "libelle": "Résultat hors activités ordinaires", "termes": [(1, "TN"), (1, "TO"), (-1, "RO"), (-1, "RP")]},
    {"ref": "XI", "libelle": "Résultat net", "termes": [(1, "XG"), (1, "XH"), (-1, "RQ"), (-1, "RS")]},
]

# Ordre d'affichage officiel : chaque solde apparaît juste après les postes qui le précèdent.
ORDRE_COMPTE_DE_RESULTAT = [
    "TA", "RA", "RB", "XA",
    "TB", "TC", "TD", "XB",
    "TE", "TF", "TG", "TH", "TI", "RC", "RD", "RE", "RF", "RG", "RH", "RI", "RJ", "XC",
    "RK", "XD",
    "TJ", "RL", "XE",
    "TK", "TL", "TM", "RM", "RN", "XF",
    "XG",
    "TN", "TO", "RO", "RP", "XH",
    "RQ", "RS", "XI",
]

# Classes de comptes qui forment le résultat : tout compte de ces classes doit trouver un poste.
CLASSES_DE_GESTION = ("6", "7", "8")

# ---------------------------------------------------------------------------------------------
# BILAN (SYSCOHADA révisé, système normal)
# ---------------------------------------------------------------------------------------------

NATURE_ACTIF = "Actif"
NATURE_PASSIF = "Passif"
COLONNE_AMORTISSEMENT = "amortissement"

# Postes de l'actif : brut (comptes de valeur), amortissements et dépréciations (comptes 28, 29,
# 39, 49, 59), net = brut - amortissements.
POSTES_ACTIF = [
    {"ref": "AE", "libelle": "Frais de développement et de prospection"},
    {"ref": "AF", "libelle": "Brevets, licences, logiciels et droits similaires"},
    {"ref": "AG", "libelle": "Fonds commercial et droit au bail"},
    {"ref": "AH", "libelle": "Autres immobilisations incorporelles"},
    {"ref": "AJ", "libelle": "Terrains"},
    {"ref": "AK", "libelle": "Bâtiments"},
    {"ref": "AL", "libelle": "Aménagements, agencements et installations"},
    {"ref": "AM", "libelle": "Matériel, mobilier et actifs biologiques"},
    {"ref": "AN", "libelle": "Matériel de transport"},
    {"ref": "AP", "libelle": "Avances et acomptes versés sur immobilisations"},
    {"ref": "AR", "libelle": "Titres de participation"},
    {"ref": "AS", "libelle": "Autres immobilisations financières"},
    {"ref": "BA", "libelle": "Actif circulant HAO"},
    {"ref": "BB", "libelle": "Stocks et encours"},
    {"ref": "BH", "libelle": "Fournisseurs, avances versées"},
    {"ref": "BI", "libelle": "Clients"},
    {"ref": "BJ", "libelle": "Autres créances"},
    {"ref": "BQ", "libelle": "Titres de placement"},
    {"ref": "BR", "libelle": "Valeurs à encaisser"},
    {"ref": "BS", "libelle": "Banques, chèques postaux, caisse et assimilés"},
    {"ref": "BU", "libelle": "Écart de conversion-Actif"},
]

TOTAUX_ACTIF = [
    {"ref": "AD", "libelle": "Immobilisations incorporelles", "termes": ["AE", "AF", "AG", "AH"]},
    {"ref": "AI", "libelle": "Immobilisations corporelles", "termes": ["AJ", "AK", "AL", "AM", "AN"]},
    {"ref": "AQ", "libelle": "Immobilisations financières", "termes": ["AR", "AS"]},
    {"ref": "AZ", "libelle": "Total actif immobilisé", "termes": ["AD", "AI", "AP", "AQ"]},
    {"ref": "BG", "libelle": "Créances et emplois assimilés", "termes": ["BH", "BI", "BJ"]},
    {"ref": "BK", "libelle": "Total actif circulant", "termes": ["BA", "BB", "BG"]},
    {"ref": "BT", "libelle": "Total trésorerie-actif", "termes": ["BQ", "BR", "BS"]},
    {"ref": "BZ", "libelle": "Total général", "termes": ["AZ", "BK", "BT", "BU"]},
]

ORDRE_ACTIF = [
    "AD", "AE", "AF", "AG", "AH",
    "AI", "AJ", "AK", "AL", "AM", "AN",
    "AP",
    "AQ", "AR", "AS",
    "AZ",
    "BA", "BB", "BG", "BH", "BI", "BJ", "BK",
    "BQ", "BR", "BS", "BT",
    "BU",
    "BZ",
]

# Postes du passif : montant = solde créditeur (crédit - débit). Il peut être négatif : apporteurs
# capital non appelé (CB), report à nouveau débiteur (CH), perte (CJ).
POSTES_PASSIF = [
    {"ref": "CA", "libelle": "Capital"},
    {"ref": "CB", "libelle": "Apporteurs capital non appelé (-)"},
    {"ref": "CD", "libelle": "Primes liées au capital social"},
    {"ref": "CE", "libelle": "Écarts de réévaluation"},
    {"ref": "CF", "libelle": "Réserves indisponibles"},
    {"ref": "CG", "libelle": "Réserves libres"},
    {"ref": "CH", "libelle": "Report à nouveau (+ ou -)"},
    {"ref": "CJ", "libelle": "Résultat net de l'exercice (bénéfice + ou perte -)"},
    {"ref": "CL", "libelle": "Subventions d'investissement"},
    {"ref": "CM", "libelle": "Provisions réglementées"},
    {"ref": "DA", "libelle": "Emprunts et dettes financières diverses"},
    {"ref": "DB", "libelle": "Dettes de location-acquisition"},
    {"ref": "DC", "libelle": "Provisions pour risques et charges"},
    {"ref": "DH", "libelle": "Dettes circulantes HAO"},
    {"ref": "DI", "libelle": "Clients, avances reçues"},
    {"ref": "DJ", "libelle": "Fournisseurs d'exploitation"},
    {"ref": "DK", "libelle": "Dettes fiscales et sociales"},
    {"ref": "DM", "libelle": "Autres dettes"},
    {"ref": "DN", "libelle": "Provisions pour risques à court terme"},
    {"ref": "DQ", "libelle": "Banques, crédits d'escompte"},
    {"ref": "DR", "libelle": "Banques, établissements financiers et crédits de trésorerie"},
    {"ref": "DV", "libelle": "Écart de conversion-Passif"},
]

TOTAUX_PASSIF = [
    {"ref": "CP", "libelle": "Total capitaux propres et ressources assimilées",
     "termes": ["CA", "CB", "CD", "CE", "CF", "CG", "CH", "CJ", "CL", "CM"]},
    {"ref": "DD", "libelle": "Total dettes financières et ressources assimilées", "termes": ["DA", "DB", "DC"]},
    {"ref": "DF", "libelle": "Total ressources stables", "termes": ["CP", "DD"]},
    {"ref": "DP", "libelle": "Total passif circulant", "termes": ["DH", "DI", "DJ", "DK", "DM", "DN"]},
    {"ref": "DT", "libelle": "Total trésorerie-passif", "termes": ["DQ", "DR"]},
    {"ref": "DZ", "libelle": "Total général", "termes": ["DF", "DP", "DT", "DV"]},
]

ORDRE_PASSIF = [
    "CA", "CB", "CD", "CE", "CF", "CG", "CH", "CJ", "CL", "CM", "CP",
    "DA", "DB", "DC", "DD",
    "DF",
    "DH", "DI", "DJ", "DK", "DM", "DN", "DP",
    "DQ", "DR", "DT",
    "DV",
    "DZ",
]

CLASSES_DE_BILAN = ("1", "2", "3", "4", "5")
