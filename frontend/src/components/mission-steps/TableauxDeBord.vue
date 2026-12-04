<script setup>
import { computed, onMounted, ref, watch } from 'vue'

const props = defineProps({
  mission: { type: Object, required: true },
})

const apiUrl = import.meta.env.VITE_API_URL || `${window.location.protocol}//${window.location.hostname}:8000`

function authHeaders() {
  return { Authorization: `Bearer ${localStorage.getItem('access_token')}` }
}

const balances = ref([])
const selectedN = ref('')
const selectedNMoins1 = ref('')
const donnees = ref(null)
const loadingBalances = ref(true)
const loading = ref(false)
const error = ref('')
const onglet = ref('activite')

function balanceLabel(balance) {
  return balance.annee ? `${balance.annee} - ${balance.description}` : balance.description
}

async function fetchBalances() {
  loadingBalances.value = true
  error.value = ''
  try {
    const response = await fetch(`${apiUrl}/missions/${props.mission.id}/balances`, { headers: authHeaders() })
    const data = await response.json()
    if (!response.ok) {
      error.value = data.detail ?? 'Une erreur est survenue.'
      return
    }
    balances.value = data.balances
    if (balances.value.length) await fetchIndicateurs(true)
  } catch {
    error.value = 'Impossible de contacter le serveur.'
  } finally {
    loadingBalances.value = false
  }
}

// Premier appel : le serveur choisit N (balance la plus récente) et N-1 (exercice précédent).
async function fetchIndicateurs(premierAppel = false) {
  if (!premierAppel && selectedN.value && selectedN.value === selectedNMoins1.value) {
    donnees.value = null
    return
  }
  loading.value = true
  error.value = ''
  try {
    const params = new URLSearchParams()
    if (!premierAppel) {
      params.set('documentIdN', selectedN.value)
      params.set('documentIdNMoins1', selectedNMoins1.value)
    }
    const response = await fetch(`${apiUrl}/missions/${props.mission.id}/tableaux-de-bord?${params}`, {
      headers: authHeaders(),
    })
    const data = await response.json()
    if (!response.ok) {
      error.value = data.detail ?? 'Une erreur est survenue.'
      donnees.value = null
      return
    }
    donnees.value = data
    selectedN.value = data.documentIdN
    selectedNMoins1.value = data.documentIdNMoins1 ?? ''
  } catch {
    error.value = 'Impossible de contacter le serveur.'
    donnees.value = null
  } finally {
    loading.value = false
  }
}

onMounted(fetchBalances)

const selectionInvalid = computed(() => selectedN.value && selectedN.value === selectedNMoins1.value)

// ------------------------------------------------------------------ Formats
const formatMontant = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 0 })
const formatPourcent = new Intl.NumberFormat('fr-FR', { minimumFractionDigits: 1, maximumFractionDigits: 1 })

function montant(valeur) {
  if (valeur === null || valeur === undefined) return '–'
  return formatMontant.format(valeur)
}

function pourcent(taux) {
  if (taux === null || taux === undefined) return 'n.s.'
  return `${formatPourcent.format(taux * 100)} %`
}

function variationTexte(taux) {
  if (taux === null || taux === undefined) return ''
  return `${taux >= 0 ? '+' : ''}${formatPourcent.format(taux * 100)} %`
}

// Une hausse est favorable pour un produit ou un résultat, défavorable pour une charge.
function variationClasse(taux, charge = false) {
  if (taux === null || taux === undefined || Math.abs(taux) < 0.0005) return 'text-gray-500'
  const favorable = charge ? taux < 0 : taux > 0
  return favorable ? 'text-emerald-700' : 'text-red-600'
}

const ind = computed(() => donnees.value?.indicateurs ?? null)
const avecN1 = computed(() => !!donnees.value?.documentIdNMoins1)
const anneeN = computed(() => donnees.value?.annee ?? 'N')
const anneeN1 = computed(() => donnees.value?.anneeNMoins1 ?? 'N-1')

const controlesKo = computed(() => {
  if (!donnees.value) return false
  return Object.values(donnees.value.controles).some((ok) => !ok)
})

// ------------------------------------------------------------------ Cartes
function carteMontant(indicateur, sous, charge = false) {
  return {
    libelle: indicateur.libelle,
    valeur: montant(indicateur.n),
    variation: indicateur.variation,
    charge,
    sous: sous ?? (avecN1.value ? `${anneeN1.value} : ${montant(indicateur.n1)}` : ''),
  }
}

function carteTaux(taux) {
  return {
    libelle: taux.libelle,
    valeur: pourcent(taux.n),
    variation: null,
    sous: avecN1.value ? `${anneeN1.value} : ${pourcent(taux.n1)}` : '',
  }
}

const cartes = computed(() => {
  if (!ind.value) return []
  const { activite, marges, rentabilite } = ind.value
  if (onglet.value === 'activite') {
    return [carteMontant(activite.chiffreAffaires), ...activite.composantes.map((c) => carteMontant(c))]
  }
  if (onglet.value === 'marges') {
    const tauxN1 = (taux) => (avecN1.value ? ` (${anneeN1.value} : ${pourcent(taux.n1)})` : '')
    return [
      carteMontant(
        marges.margeCommerciale,
        `Taux : ${pourcent(marges.tauxMargeCommerciale.n)} des ventes de marchandises${tauxN1(marges.tauxMargeCommerciale)}`,
      ),
      carteMontant(
        marges.valeurAjoutee,
        `${pourcent(marges.tauxValeurAjoutee.n)} du chiffre d'affaires${tauxN1(marges.tauxValeurAjoutee)}`,
      ),
      carteMontant(marges.coutAchatMarchandises, null, true),
      carteMontant(marges.consommations, null, true),
    ]
  }
  if (onglet.value === 'budget') {
    const comparaison = budget.value?.comparaison
    if (!comparaison) return []
    const execution = (ref_) => {
      const s = comparaison.synthese[ref_]
      return {
        libelle: `${s.libelle} réalisé`,
        valeur: pourcent(s.execution),
        variation: null,
        sous: `du budget · ${montant(s.realise)} sur ${montant(s.budget)}`,
      }
    }
    const depassements = comparaison.postesEnDepassement
    return [
      execution('XB'),
      execution('XD'),
      execution('XI'),
      {
        libelle: 'Postes de charges en dépassement',
        valeur: String(depassements.length),
        variation: null,
        sous: depassements.length ? depassements.join(', ') : 'Aucun',
      },
    ]
  }
  if (onglet.value === 'tresorerie') {
    const t = ind.value.tresorerie
    const jours = (v) => (v === null || v === undefined ? 'n.s.' : `${Math.round(v)} j`)
    return [
      carteMontant(t.tresorerieNette),
      carteMontant(t.fondsDeRoulement),
      carteMontant(t.besoinFondsDeRoulement, null, true),
      {
        libelle: 'Délais clients / fournisseurs',
        valeur: `${jours(t.delaiClients.n)} / ${jours(t.delaiFournisseurs.n)}`,
        variation: null,
        sous: avecN1.value
          ? `${anneeN1.value} : ${jours(t.delaiClients.n1)} / ${jours(t.delaiFournisseurs.n1)}`
          : 'Sur montants hors taxes',
      },
    ]
  }
  return [
    carteMontant(rentabilite.ebe),
    carteMontant(rentabilite.resultatExploitation),
    carteMontant(rentabilite.resultatNet),
    { ...carteTaux(rentabilite.rentabiliteCapitauxPropres), libelle: 'Rentabilité des capitaux propres' },
  ]
})

// ------------------------------------------------------------------ Graphiques
const COULEURS_COMPOSANTES = ['#0d3b56', '#7cb342', '#5b8fb0', '#c5d86d']

const composition = computed(() => {
  if (!ind.value) return []
  return ind.value.activite.composantes.map((c, index) => ({ ...c, couleur: COULEURS_COMPOSANTES[index % 4] }))
})

// Barres horizontales d'une cascade : largeur proportionnelle au plus grand montant affiché.
function barres(cascade) {
  const max = Math.max(...cascade.map((l) => Math.abs(l.montant)), 1)
  return cascade.map((l) => ({
    ...l,
    largeur: `${Math.max((Math.abs(l.montant) / max) * 100, l.montant ? 0.8 : 0)}%`,
    couleur: l.type === 'solde' ? (l.montant < 0 ? '#dc2626' : '#0d3b56') : l.type === 'ajout' ? '#7cb342' : '#e0a100',
  }))
}

const cascadeMarges = computed(() => (ind.value ? barres(ind.value.marges.cascade) : []))
const cascadeRentabilite = computed(() => (ind.value ? barres(ind.value.rentabilite.cascade) : []))

const poidsCharges = computed(() => {
  if (!ind.value) return []
  const lignes = ind.value.marges.poidsCharges
  const max = Math.max(...lignes.map((l) => Math.abs(l.part ?? 0)), 0.0001)
  return lignes.map((l) => ({ ...l, largeur: `${(Math.abs(l.part ?? 0) / max) * 100}%` }))
})

// Taux de rentabilité : barres verticales N-1 (gris) et N (vert), hauteur relative au plus grand taux.
const HAUTEUR_TAUX = 160
const tauxRentabilite = computed(() => {
  if (!ind.value) return []
  const taux = ind.value.rentabilite.taux
  const max = Math.max(...taux.flatMap((t) => [Math.abs(t.n ?? 0), Math.abs(t.n1 ?? 0)]), 0.0001)
  const hauteur = (v) => `${Math.round((Math.abs(v ?? 0) / max) * HAUTEUR_TAUX)}px`
  return taux.map((t) => ({ ...t, hauteurN: hauteur(t.n), hauteurN1: hauteur(t.n1) }))
})

// Barres de part et d'autre d'un axe : à gauche les valeurs négatives, à droite les positives.
function barresCentrees(lignes) {
  const max = Math.max(...lignes.flatMap((l) => [Math.abs(l.n ?? 0), Math.abs(l.n1 ?? 0)]), 1)
  const demi = (v) => `${(Math.abs(v ?? 0) / max) * 50}%`
  return lignes.map((l) => ({ ...l, largeurN: demi(l.n), largeurN1: demi(l.n1) }))
}

const equilibre = computed(() => {
  if (!ind.value) return []
  const t = ind.value.tresorerie
  return barresCentrees([t.fondsDeRoulement, t.besoinFondsDeRoulement, t.tresorerieNette])
})

const flux = computed(() => {
  const f = ind.value?.tresorerie.flux
  return f ? { ...f, lignes: barresCentrees(f.lignes) } : null
})

const compositionTresorerie = computed(() => (ind.value ? barresCentrees(ind.value.tresorerie.composition) : []))

// ------------------------------------------------------------------ Budget
const budget = ref(null)
const budgetLoading = ref(false)
const budgetError = ref('')
const saisieOuverte = ref(false)
const saisie = ref({})
const saving = ref(false)
const importAvertissements = ref([])
const fichierImport = ref(null)

async function fetchBudget() {
  budgetLoading.value = true
  budgetError.value = ''
  try {
    const params = new URLSearchParams()
    if (selectedN.value) params.set('documentIdN', selectedN.value)
    const response = await fetch(`${apiUrl}/missions/${props.mission.id}/budget?${params}`, { headers: authHeaders() })
    const data = await response.json()
    if (!response.ok) {
      budgetError.value = data.detail ?? 'Une erreur est survenue.'
      return
    }
    budget.value = data
  } catch {
    budgetError.value = 'Impossible de contacter le serveur.'
  } finally {
    budgetLoading.value = false
  }
}

// Le budget est chargé quand on ouvre l'onglet, puis à chaque changement de balance N.
watch(onglet, (valeur) => {
  if (valeur === 'budget' && !budget.value) fetchBudget()
})
watch(selectedN, () => {
  if (onglet.value === 'budget') fetchBudget()
})

const budgetVide = computed(() => !budget.value || !Object.keys(budget.value.budget.postes).length)

function ouvrirSaisie(postes = budget.value?.budget.postes ?? {}) {
  saisie.value = Object.fromEntries(
    (budget.value?.postesReferentiel ?? []).map((p) => [p.ref, postes[p.ref] ?? '']),
  )
  saisieOuverte.value = true
}

function annulerSaisie() {
  saisieOuverte.value = false
  importAvertissements.value = []
}

async function enregistrerBudget() {
  saving.value = true
  budgetError.value = ''
  try {
    const postes = Object.fromEntries(
      Object.entries(saisie.value).map(([ref, v]) => [ref, v === '' || v === null ? null : Number(v)]),
    )
    const response = await fetch(`${apiUrl}/missions/${props.mission.id}/budget`, {
      method: 'PUT',
      headers: { ...authHeaders(), 'Content-Type': 'application/json' },
      body: JSON.stringify({ postes }),
    })
    const data = await response.json()
    if (!response.ok) {
      budgetError.value = data.detail ?? 'Une erreur est survenue.'
      return
    }
    saisieOuverte.value = false
    importAvertissements.value = []
    await fetchBudget()
  } catch {
    budgetError.value = 'Impossible de contacter le serveur.'
  } finally {
    saving.value = false
  }
}

async function telechargerModele() {
  budgetError.value = ''
  try {
    const response = await fetch(`${apiUrl}/missions/${props.mission.id}/budget/modele`, { headers: authHeaders() })
    if (!response.ok) {
      budgetError.value = 'Le modèle n\'a pas pu être téléchargé.'
      return
    }
    const url = URL.createObjectURL(await response.blob())
    const lien = document.createElement('a')
    lien.href = url
    lien.download = 'modele_budget.xlsx'
    lien.click()
    URL.revokeObjectURL(url)
  } catch {
    budgetError.value = 'Impossible de contacter le serveur.'
  }
}

// L'import ne fait que remplir le formulaire : rien n'est enregistré avant « Enregistrer ».
async function importerExcel(event) {
  const fichier = event.target.files?.[0]
  event.target.value = ''
  if (!fichier) return
  budgetError.value = ''
  const formData = new FormData()
  formData.append('fichier', fichier)
  try {
    const response = await fetch(`${apiUrl}/missions/${props.mission.id}/budget/import`, {
      method: 'POST',
      headers: authHeaders(),
      body: formData,
    })
    const data = await response.json()
    if (!response.ok) {
      budgetError.value = data.detail ?? 'Le fichier n\'a pas pu être lu.'
      return
    }
    ouvrirSaisie(data.postes)
    importAvertissements.value = [
      `${Object.keys(data.postes).length} poste(s) lu(s) dans « ${fichier.name} ». Vérifiez puis enregistrez.`,
      ...data.avertissements,
    ]
  } catch {
    budgetError.value = 'Impossible de contacter le serveur.'
  }
}

const STATUTS = {
  favorable: { label: 'Favorable', classe: 'bg-emerald-50 text-emerald-700' },
  defavorable: { label: 'Défavorable', classe: 'bg-red-50 text-red-600' },
  depassement: { label: 'Dépassement', classe: 'bg-amber-50 text-amber-800' },
  conforme: { label: 'Conforme', classe: 'bg-gray-100 text-gray-500' },
  non_budgete: { label: 'Non budgété', classe: 'bg-gray-100 text-gray-400' },
}

const dateMaj = computed(() => {
  const iso = budget.value?.budget.misAJourLe
  return iso ? new Date(iso).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' }) : ''
})

const onglets = [
  { id: 'activite', label: 'Activité' },
  { id: 'marges', label: 'Marges' },
  { id: 'rentabilite', label: 'Rentabilité' },
  { id: 'tresorerie', label: 'Trésorerie' },
  { id: 'budget', label: 'Budget' },
]
</script>

<template>
  <div class="text-[#0d3b56]">
    <h1 class="mt-4 text-lg font-extrabold">Tableaux de bord</h1>
    <p class="mt-1 text-sm text-gray-500">
      Indicateurs calculés à partir des états financiers SYSCOHADA de la balance (même calcul que l'étape « États
      financiers »).
    </p>

    <p v-if="loadingBalances" class="mt-6 text-sm text-gray-400">Chargement des balances...</p>

    <p
      v-else-if="!balances.length"
      class="mt-4 rounded-lg bg-amber-50 px-4 py-3 text-sm font-semibold text-amber-700"
    >
      Aucune balance n'a été déposée pour cette mission. Déposez-la depuis la Phase 1 – Ouverture et collecte.
    </p>

    <template v-else>
      <div class="mt-4 flex flex-wrap items-center gap-3">
        <label for="tdb-balance-n" class="text-sm font-bold">Exercice N :</label>
        <select
          id="tdb-balance-n"
          v-model="selectedN"
          class="rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-[#7cb342]"
          @change="fetchIndicateurs()"
        >
          <option v-for="balance in balances" :key="balance.documentId" :value="balance.documentId">
            {{ balanceLabel(balance) }}
          </option>
        </select>

        <label for="tdb-balance-n-1" class="text-sm font-bold">Comparer à (N-1) :</label>
        <select
          id="tdb-balance-n-1"
          v-model="selectedNMoins1"
          class="rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm outline-none focus:ring-2 focus:ring-[#7cb342]"
          @change="fetchIndicateurs()"
        >
          <option value="">Aucune comparaison</option>
          <option v-for="balance in balances" :key="balance.documentId" :value="balance.documentId">
            {{ balanceLabel(balance) }}
          </option>
        </select>
      </div>

      <p v-if="selectionInvalid" class="mt-3 text-sm text-red-600">
        Les balances N et N-1 doivent être deux fichiers différents.
      </p>
      <p v-if="error" class="mt-3 text-sm text-red-600">{{ error }}</p>
      <p v-if="loading" class="mt-4 text-sm text-gray-400">Calcul des indicateurs...</p>

      <template v-if="ind && !loading">
        <p v-if="controlesKo" class="mt-4 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">
          <span class="font-bold">Attention :</span> les états financiers de cette balance présentent des écarts
          (comptes non affectés ou balance déséquilibrée). Les indicateurs ci-dessous peuvent être faux : voir l'étape
          « États financiers ».
        </p>

        <div class="mt-6 flex flex-wrap gap-2 border-b border-gray-200" role="tablist">
          <button
            v-for="o in onglets"
            :key="o.id"
            type="button"
            role="tab"
            :aria-selected="onglet === o.id"
            :disabled="o.bientot"
            class="-mb-px border-b-2 px-4 py-2 text-sm font-semibold transition"
            :class="
              o.bientot
                ? 'cursor-not-allowed border-transparent text-gray-300'
                : onglet === o.id
                  ? 'border-[#7cb342]'
                  : 'border-transparent text-gray-400 hover:text-[#0d3b56]'
            "
            @click="onglet = o.id"
          >
            {{ o.label }}
            <span v-if="o.bientot" class="ml-1 rounded bg-gray-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-gray-400">
              bientôt
            </span>
          </button>
        </div>

        <!-- Cartes d'indicateurs -->
        <div class="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <div v-for="carte in cartes" :key="carte.libelle" class="rounded-xl border border-gray-200 bg-white p-5">
            <p class="text-sm text-gray-500">{{ carte.libelle }}</p>
            <p class="mt-1.5 text-2xl font-bold tabular-nums">{{ carte.valeur }}</p>
            <p class="mt-1 text-sm text-gray-500">
              <span v-if="carte.variation !== null && carte.variation !== undefined" class="font-semibold" :class="variationClasse(carte.variation, carte.charge)">
                {{ variationTexte(carte.variation) }}
              </span>
              {{ carte.sous }}
            </p>
          </div>
        </div>

        <!-- ACTIVITÉ -->
        <template v-if="onglet === 'activite'">
          <div v-if="composition.length" class="mt-5 rounded-xl border border-gray-200 bg-white p-5">
            <p class="font-semibold">Composition du chiffre d'affaires</p>
            <p class="text-xs text-gray-500">Part de chaque composante dans le chiffre d'affaires</p>
            <div v-for="exercice in avecN1 ? ['n', 'n1'] : ['n']" :key="exercice" class="mt-4">
              <p class="mb-1.5 text-sm font-semibold">{{ exercice === 'n' ? anneeN : anneeN1 }}</p>
              <div class="flex h-7 overflow-hidden rounded-md bg-gray-100">
                <div
                  v-for="c in composition"
                  :key="c.ref"
                  :style="{ width: `${((exercice === 'n' ? c.part : c.partN1) ?? 0) * 100}%`, background: c.couleur }"
                  :title="`${c.libelle} : ${pourcent(exercice === 'n' ? c.part : c.partN1)}`"
                ></div>
              </div>
            </div>
            <div class="mt-4 flex flex-wrap gap-x-5 gap-y-1.5 text-sm text-gray-600">
              <span v-for="c in composition" :key="c.ref" class="inline-flex items-center gap-1.5">
                <span class="h-3 w-3 rounded-sm" :style="{ background: c.couleur }"></span>
                {{ c.libelle }} {{ pourcent(c.part) }}<template v-if="avecN1"> ({{ pourcent(c.partN1) }})</template>
              </span>
            </div>
          </div>
          <p v-else class="mt-5 rounded-lg bg-gray-50 px-4 py-3 text-sm text-gray-500">
            Aucun chiffre d'affaires dans cette balance.
          </p>

          <div class="mt-5 rounded-xl border-2 border-dashed border-gray-300 bg-gray-50 p-5">
            <p class="font-semibold">Évolution mensuelle du chiffre d'affaires</p>
            <p class="mt-1 text-sm text-gray-500">
              Disponible si les clients fournissent des balances mensuelles. Avec une balance annuelle, on n'a qu'une
              valeur par exercice.
            </p>
          </div>
        </template>

        <!-- MARGES -->
        <div v-if="onglet === 'marges'" class="mt-5 grid gap-4 lg:grid-cols-2">
          <div class="rounded-xl border border-gray-200 bg-white p-5">
            <p class="font-semibold">Des ventes à la valeur ajoutée – {{ anneeN }}</p>
            <p class="text-xs text-gray-500">Bleu : soldes · vert : ajouts · ambre : déductions</p>
            <div class="mt-4 space-y-2.5">
              <div v-for="l in cascadeMarges" :key="l.libelle" class="grid grid-cols-[minmax(130px,220px)_1fr_110px] items-center gap-3 text-sm">
                <span :class="l.type === 'solde' ? 'font-semibold' : ''">{{ l.libelle }}</span>
                <div class="h-5 overflow-hidden rounded bg-gray-100">
                  <div class="h-full" :style="{ width: l.largeur, background: l.couleur }"></div>
                </div>
                <span class="text-right font-semibold tabular-nums">{{ montant(l.montant) }}</span>
              </div>
            </div>
          </div>

          <div class="rounded-xl border border-gray-200 bg-white p-5">
            <p class="font-semibold">Poids des charges dans le chiffre d'affaires – {{ anneeN }}</p>
            <p class="text-xs text-gray-500">Consommations déduites pour calculer la valeur ajoutée</p>
            <div class="mt-4 space-y-2.5">
              <div v-for="l in poidsCharges" :key="l.ref" class="grid grid-cols-[minmax(130px,220px)_1fr_110px] items-center gap-3 text-sm">
                <span>{{ l.libelle }}</span>
                <div class="h-5 overflow-hidden rounded bg-gray-100">
                  <div class="h-full bg-[#7cb342]" :style="{ width: l.largeur }"></div>
                </div>
                <span class="text-right font-semibold tabular-nums">
                  {{ pourcent(l.part) }}<span v-if="avecN1" class="block text-xs font-normal text-gray-400">{{ anneeN1 }} : {{ pourcent(l.partN1) }}</span>
                </span>
              </div>
              <p v-if="!poidsCharges.length" class="text-sm text-gray-500">Aucune consommation dans cette balance.</p>
            </div>
            <p class="mt-4 rounded-lg border border-[#cfe6b8] bg-[#f3f9ec] px-3 py-2.5 text-xs leading-relaxed">
              <span class="font-bold">Valeur ajoutée (SYSCOHADA révisé) :</span> marge commerciale + autres produits
              d'activité (production vendue, stockée et immobilisée, subventions d'exploitation, autres produits,
              transferts de charges) − achats consommés, transports, services extérieurs, impôts et taxes, autres
              charges.
            </p>
          </div>
        </div>

        <!-- RENTABILITÉ -->
        <div v-if="onglet === 'rentabilite'" class="mt-5 grid gap-4 lg:grid-cols-2">
          <div class="rounded-xl border border-gray-200 bg-white p-5">
            <p class="font-semibold">De la valeur ajoutée au résultat net – {{ anneeN }}</p>
            <p class="text-xs text-gray-500">Bleu : soldes · vert : ajouts · ambre : déductions</p>
            <div class="mt-4 space-y-2.5">
              <div v-for="l in cascadeRentabilite" :key="l.libelle" class="grid grid-cols-[minmax(130px,230px)_1fr_110px] items-center gap-3 text-sm">
                <span :class="l.type === 'solde' ? 'font-semibold' : ''">{{ l.libelle }}</span>
                <div class="h-5 overflow-hidden rounded bg-gray-100">
                  <div class="h-full" :style="{ width: l.largeur, background: l.couleur }"></div>
                </div>
                <span class="text-right font-semibold tabular-nums">{{ montant(l.montant) }}</span>
              </div>
            </div>
          </div>

          <div class="rounded-xl border border-gray-200 bg-white p-5">
            <p class="font-semibold">Taux de rentabilité<template v-if="avecN1">, {{ anneeN1 }} et {{ anneeN }}</template></p>
            <p class="text-xs text-gray-500">En % du chiffre d'affaires</p>
            <div class="mt-4 flex items-end gap-4">
              <div v-for="t in tauxRentabilite" :key="t.libelle" class="flex flex-1 flex-col items-center gap-2">
                <div class="flex items-end gap-1.5" :style="{ height: `${HAUTEUR_TAUX}px` }">
                  <div v-if="avecN1" class="w-7 rounded-t bg-[#b8c4d2]" :style="{ height: t.hauteurN1 }" :title="`${anneeN1} : ${pourcent(t.n1)}`"></div>
                  <div
                    class="w-7 rounded-t"
                    :class="(t.n ?? 0) < 0 ? 'bg-red-500' : 'bg-[#7cb342]'"
                    :style="{ height: t.hauteurN }"
                    :title="`${anneeN} : ${pourcent(t.n)}`"
                  ></div>
                </div>
                <p class="text-center text-xs text-gray-600">
                  {{ t.libelle }}<br />
                  <span class="font-semibold text-[#0d3b56]">
                    <template v-if="avecN1">{{ pourcent(t.n1) }} → </template>{{ pourcent(t.n) }}
                  </span>
                </p>
              </div>
            </div>
            <div v-if="avecN1" class="mt-4 flex gap-5 text-sm text-gray-600">
              <span class="inline-flex items-center gap-1.5"><span class="h-3 w-3 rounded-sm bg-[#b8c4d2]"></span>{{ anneeN1 }}</span>
              <span class="inline-flex items-center gap-1.5"><span class="h-3 w-3 rounded-sm bg-[#7cb342]"></span>{{ anneeN }}</span>
            </div>
            <p class="mt-4 rounded-lg border border-[#cfe6b8] bg-[#f3f9ec] px-3 py-2.5 text-xs leading-relaxed">
              <span class="font-bold">Classe 8 prise en compte :</span> résultat HAO (comptes 81 à 86 et 88),
              participation des travailleurs (87) et impôt sur le résultat (89), entre le résultat des activités
              ordinaires et le résultat net.
            </p>
          </div>
        </div>

        <!-- TRÉSORERIE -->
        <template v-if="onglet === 'tresorerie'">
          <div class="mt-5 grid gap-4 lg:grid-cols-2">
            <div class="rounded-xl border border-gray-200 bg-white p-5">
              <p class="font-semibold">Équilibre financier</p>
              <p class="text-xs text-gray-500">Trésorerie nette = fonds de roulement − besoin en fonds de roulement</p>
              <div class="mt-4 space-y-4">
                <div v-for="l in equilibre" :key="l.libelle">
                  <p class="mb-1 text-sm font-semibold">{{ l.libelle }}</p>
                  <div
                    v-for="exercice in avecN1 ? ['n1', 'n'] : ['n']"
                    :key="exercice"
                    class="grid grid-cols-[48px_1fr_120px] items-center gap-2 text-sm"
                  >
                    <span class="text-xs text-gray-500">{{ exercice === 'n' ? anneeN : anneeN1 }}</span>
                    <div class="relative h-4 rounded bg-gray-100">
                      <div class="absolute inset-y-0 left-1/2 w-px bg-gray-400"></div>
                      <div
                        class="absolute inset-y-0 rounded"
                        :class="exercice === 'n' ? ((l.n ?? 0) < 0 ? 'bg-red-500' : 'bg-[#0d3b56]') : 'bg-[#b8c4d2]'"
                        :style="
                          (exercice === 'n' ? l.n : l.n1) < 0
                            ? { right: '50%', width: exercice === 'n' ? l.largeurN : l.largeurN1 }
                            : { left: '50%', width: exercice === 'n' ? l.largeurN : l.largeurN1 }
                        "
                      ></div>
                    </div>
                    <span class="text-right tabular-nums" :class="exercice === 'n' ? 'font-semibold' : 'text-gray-500'">
                      {{ montant(exercice === 'n' ? l.n : l.n1) }}
                    </span>
                  </div>
                </div>
              </div>
              <p v-if="Math.abs(ind.tresorerie.ecartsConversion.n) >= 0.5" class="mt-3 text-xs text-gray-500">
                Écarts de conversion (actif − passif) : {{ montant(ind.tresorerie.ecartsConversion.n) }}, à ajouter à la
                trésorerie nette pour retrouver FR − BFR.
              </p>
            </div>

            <div class="rounded-xl border border-gray-200 bg-white p-5">
              <p class="font-semibold">Composition de la trésorerie</p>
              <p class="text-xs text-gray-500">Disponibilités à droite, concours bancaires (découverts, escompte) à gauche</p>
              <div class="mt-4 space-y-4">
                <div v-for="l in compositionTresorerie" :key="l.ref">
                  <p class="mb-1 text-sm">{{ l.libelle }}</p>
                  <div
                    v-for="exercice in avecN1 ? ['n1', 'n'] : ['n']"
                    :key="exercice"
                    class="grid grid-cols-[48px_1fr_120px] items-center gap-2 text-sm"
                  >
                    <span class="text-xs text-gray-500">{{ exercice === 'n' ? anneeN : anneeN1 }}</span>
                    <div class="relative h-4 rounded bg-gray-100">
                      <div class="absolute inset-y-0 left-1/2 w-px bg-gray-400"></div>
                      <div
                        class="absolute inset-y-0 rounded"
                        :class="exercice === 'n' ? (l.sens === 'passif' ? 'bg-[#e0a100]' : 'bg-[#7cb342]') : 'bg-[#b8c4d2]'"
                        :style="
                          (exercice === 'n' ? l.n : l.n1) < 0
                            ? { right: '50%', width: exercice === 'n' ? l.largeurN : l.largeurN1 }
                            : { left: '50%', width: exercice === 'n' ? l.largeurN : l.largeurN1 }
                        "
                      ></div>
                    </div>
                    <span class="text-right tabular-nums" :class="exercice === 'n' ? 'font-semibold' : 'text-gray-500'">
                      {{ montant(exercice === 'n' ? l.n : l.n1) }}
                    </span>
                  </div>
                </div>
                <p v-if="!compositionTresorerie.length" class="text-sm text-gray-500">Aucun compte de trésorerie.</p>
              </div>
              <p class="mt-4 rounded-lg border border-[#cfe6b8] bg-[#f3f9ec] px-3 py-2.5 text-xs leading-relaxed">
                <span class="font-bold">Délais :</span> clients nets ÷ chiffre d'affaires × 360 ; fournisseurs
                d'exploitation ÷ (achats + transports + services extérieurs) × 360. Montants hors taxes : la TVA n'est
                pas connue à partir de la balance.
              </p>
            </div>
          </div>

          <div class="mt-5 grid items-start gap-4 lg:grid-cols-2">
            <div v-if="flux" class="rounded-xl border border-gray-200 bg-white p-5">
              <p class="font-semibold">Flux de trésorerie – {{ anneeN }}</p>
              <p class="text-xs text-gray-500">
                Du TFT : trésorerie au 1er janvier {{ montant(flux.tresorerieDebut) }} → au 31 décembre
                {{ montant(flux.tresorerieFin) }}
              </p>
              <div class="mt-4 space-y-4">
                <div v-for="l in flux.lignes" :key="l.ref">
                  <p class="mb-1 text-sm" :class="l.ref === 'ZG' ? 'font-semibold' : ''">{{ l.libelle }}</p>
                  <div
                    v-for="exercice in avecN1 && l.n1 !== null ? ['n1', 'n'] : ['n']"
                    :key="exercice"
                    class="grid grid-cols-[48px_1fr_120px] items-center gap-2 text-sm"
                  >
                    <span class="text-xs text-gray-500">{{ exercice === 'n' ? anneeN : anneeN1 }}</span>
                    <div class="relative h-4 rounded bg-gray-100">
                      <div class="absolute inset-y-0 left-1/2 w-px bg-gray-400"></div>
                      <div
                        class="absolute inset-y-0 rounded"
                        :class="exercice === 'n' ? ((l.n ?? 0) < 0 ? 'bg-[#e0a100]' : 'bg-[#7cb342]') : 'bg-[#b8c4d2]'"
                        :style="
                          (exercice === 'n' ? l.n : l.n1) < 0
                            ? { right: '50%', width: exercice === 'n' ? l.largeurN : l.largeurN1 }
                            : { left: '50%', width: exercice === 'n' ? l.largeurN : l.largeurN1 }
                        "
                      ></div>
                    </div>
                    <span class="text-right tabular-nums" :class="exercice === 'n' ? 'font-semibold' : 'text-gray-500'">
                      {{ montant(exercice === 'n' ? l.n : l.n1) }}
                    </span>
                  </div>
                </div>
              </div>
              <p v-if="!flux.controle.ok" class="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">
                Écart de {{ montant(flux.controle.ecart) }} entre la trésorerie de fin du TFT et celle du bilan : voir
                l'onglet TFT de l'étape « États financiers ».
              </p>
            </div>
            <div v-else class="rounded-xl border-2 border-dashed border-gray-300 bg-gray-50 p-5">
              <p class="font-semibold">Tableau des flux de trésorerie (TFT)</p>
              <p class="mt-1 text-sm text-gray-500">
                Non disponible : la balance n'a pas de colonnes d'ouverture et aucune balance N-1 n'est sélectionnée.
              </p>
            </div>
            <div class="rounded-xl border-2 border-dashed border-gray-300 bg-gray-50 p-5">
              <p class="font-semibold">Évolution mensuelle de la trésorerie</p>
              <p class="mt-1 text-sm text-gray-500">
                Disponible si les clients fournissent des balances mensuelles.
              </p>
            </div>
          </div>
        </template>

        <!-- BUDGET -->
        <template v-if="onglet === 'budget'">
          <p v-if="budgetLoading" class="mt-4 text-sm text-gray-400">Chargement du budget...</p>
          <p v-if="budgetError" class="mt-4 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">{{ budgetError }}</p>

          <input ref="fichierImport" type="file" accept=".xlsx" class="hidden" @change="importerExcel" />

          <template v-if="budget && !budgetLoading">
            <div class="mt-5 flex flex-wrap items-center justify-between gap-3">
              <p class="text-sm text-gray-500">
                <template v-if="!budgetVide">
                  Budget {{ budget.annee ?? '' }} saisi par l'équipe Y3<template v-if="budget.budget.misAJourPar">
                    · mis à jour le {{ dateMaj }} par {{ budget.budget.misAJourPar }}</template>
                </template>
                <template v-else>Aucun budget n'a encore été saisi pour cette mission.</template>
              </p>
              <div v-if="!saisieOuverte" class="flex flex-wrap gap-2">
                <button
                  type="button"
                  class="rounded-lg border border-gray-200 bg-white px-4 py-2 text-sm font-semibold hover:bg-gray-50"
                  @click="telechargerModele"
                >
                  Télécharger le modèle Excel
                </button>
                <button
                  type="button"
                  class="rounded-lg border border-gray-200 bg-white px-4 py-2 text-sm font-semibold hover:bg-gray-50"
                  @click="fichierImport.click()"
                >
                  Importer un Excel
                </button>
                <button
                  type="button"
                  class="rounded-lg bg-[#0d3b56] px-4 py-2 text-sm font-semibold text-white hover:bg-[#0a2f45]"
                  @click="ouvrirSaisie()"
                >
                  {{ budgetVide ? 'Saisir le budget' : 'Modifier le budget' }}
                </button>
              </div>
            </div>

            <!-- Saisie -->
            <div v-if="saisieOuverte" class="mt-4 rounded-xl border border-gray-200 bg-white p-5">
              <p class="font-semibold">Budget annuel par poste du compte de résultat (FCFA)</p>
              <p class="text-xs text-gray-500">
                Laissez vide un poste non budgété. Les soldes (marge, valeur ajoutée, EBE, résultat…) sont recalculés.
              </p>
              <ul
                v-if="importAvertissements.length"
                class="mt-3 space-y-1 rounded-lg bg-[#f3f9ec] px-4 py-3 text-xs text-[#0d3b56]"
              >
                <li v-for="a in importAvertissements" :key="a">{{ a }}</li>
              </ul>
              <div class="mt-4 grid gap-x-6 gap-y-2 md:grid-cols-2">
                <label
                  v-for="p in budget.postesReferentiel"
                  :key="p.ref"
                  :for="`budget-${p.ref}`"
                  class="grid grid-cols-[34px_1fr_150px] items-center gap-2 text-sm"
                >
                  <span class="font-mono text-xs text-gray-500">{{ p.ref }}</span>
                  <span :class="p.nature === 'charge' ? 'text-gray-600' : ''">{{ p.libelle }}</span>
                  <input
                    :id="`budget-${p.ref}`"
                    v-model="saisie[p.ref]"
                    type="number"
                    step="any"
                    class="rounded-lg border border-gray-200 px-3 py-1.5 text-right tabular-nums outline-none focus:ring-2 focus:ring-[#7cb342]"
                  />
                </label>
              </div>
              <div class="mt-5 flex flex-wrap justify-end gap-2">
                <button
                  type="button"
                  class="rounded-lg border border-gray-200 bg-white px-4 py-2 text-sm font-semibold hover:bg-gray-50"
                  @click="annulerSaisie"
                >
                  Annuler
                </button>
                <button
                  type="button"
                  :disabled="saving"
                  class="rounded-lg bg-[#7cb342] px-4 py-2 text-sm font-semibold text-white hover:bg-[#6a9c36] disabled:opacity-60"
                  @click="enregistrerBudget"
                >
                  {{ saving ? 'Enregistrement...' : 'Enregistrer' }}
                </button>
              </div>
            </div>

            <!-- Comparaison -->
            <p
              v-if="!budgetVide && !budget.comparaison && !saisieOuverte"
              class="mt-4 rounded-lg bg-gray-50 px-4 py-3 text-sm text-gray-500"
            >
              Aucune balance déposée : la comparaison au réalisé apparaîtra dès qu'une balance sera disponible.
            </p>
            <div v-if="budget.comparaison && !saisieOuverte" class="mt-4 overflow-x-auto rounded-xl border border-gray-200 bg-white">
              <div class="px-5 pb-3 pt-5">
                <p class="font-semibold">Budget contre réalisé – {{ budget.annee }}</p>
                <p class="text-xs text-gray-500">Réalisé issu de la balance · budget saisi dans EC Perform</p>
              </div>
              <table class="w-full min-w-[760px] text-left text-sm">
                <thead>
                  <tr class="border-y border-gray-200 bg-gray-50 text-xs font-semibold text-gray-500">
                    <th class="w-14 px-4 py-2.5">Réf.</th>
                    <th class="px-4 py-2.5">Poste</th>
                    <th class="px-4 py-2.5 text-right">Budget</th>
                    <th class="px-4 py-2.5 text-right">Réalisé</th>
                    <th class="px-4 py-2.5 text-right">Écart</th>
                    <th class="px-4 py-2.5 text-right">Écart %</th>
                    <th class="px-4 py-2.5">Exécution</th>
                    <th class="px-4 py-2.5">Statut</th>
                  </tr>
                </thead>
                <tbody>
                  <tr
                    v-for="l in budget.comparaison.lignes"
                    :key="l.ref"
                    class="border-t border-gray-100"
                    :class="l.type === 'solde' ? 'bg-[#e2f0e7] font-semibold' : ''"
                  >
                    <td class="px-4 py-2 font-mono text-xs">{{ l.ref }}</td>
                    <td class="px-4 py-2">{{ l.libelle }}</td>
                    <td class="px-4 py-2 text-right tabular-nums">{{ montant(l.budget) }}</td>
                    <td class="px-4 py-2 text-right tabular-nums">{{ montant(l.realise) }}</td>
                    <td class="px-4 py-2 text-right tabular-nums">{{ montant(l.ecart) }}</td>
                    <td class="px-4 py-2 text-right tabular-nums">{{ variationTexte(l.ecartPourcent) || 'n.s.' }}</td>
                    <td class="px-4 py-2">
                      <div v-if="l.execution !== null" class="flex items-center gap-2">
                        <div class="h-2 w-24 overflow-hidden rounded bg-gray-100">
                          <div
                            class="h-full"
                            :class="l.statut === 'depassement' ? 'bg-[#e0a100]' : 'bg-[#7cb342]'"
                            :style="{ width: `${Math.min(Math.abs(l.execution), 1) * 100}%` }"
                          ></div>
                        </div>
                        <span class="text-xs tabular-nums text-gray-500">{{ pourcent(l.execution) }}</span>
                      </div>
                      <span v-else class="text-xs text-gray-400">non budgété</span>
                    </td>
                    <td class="px-4 py-2">
                      <span class="rounded-full px-2.5 py-0.5 text-xs font-semibold" :class="STATUTS[l.statut].classe">
                        {{ STATUTS[l.statut].label }}
                      </span>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
          </template>
        </template>
      </template>
    </template>
  </div>
</template>
