<script setup>
import { computed, onMounted, ref } from 'vue'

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
const resultat = ref(null)
const loadingBalances = ref(true)
const loadingEtats = ref(false)
const error = ref('')
const onglet = ref('resultat')
const ouvertes = ref(new Set())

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
    if (balances.value.length) await fetchEtats(true)
  } catch {
    error.value = 'Impossible de contacter le serveur.'
  } finally {
    loadingBalances.value = false
  }
}

// Premier appel : le serveur choisit N (balance la plus récente) et N-1 (exercice précédent).
async function fetchEtats(premierAppel = false) {
  if (!premierAppel && selectedN.value && selectedN.value === selectedNMoins1.value) {
    resultat.value = null
    return
  }
  loadingEtats.value = true
  error.value = ''
  try {
    const params = new URLSearchParams()
    if (!premierAppel) {
      params.set('documentIdN', selectedN.value)
      params.set('documentIdNMoins1', selectedNMoins1.value)
    }
    const response = await fetch(`${apiUrl}/missions/${props.mission.id}/etats-financiers?${params}`, {
      headers: authHeaders(),
    })
    const data = await response.json()
    if (!response.ok) {
      error.value = data.detail ?? 'Une erreur est survenue.'
      resultat.value = null
      return
    }
    resultat.value = data
    selectedN.value = data.documentIdN
    selectedNMoins1.value = data.documentIdNMoins1 ?? ''
  } catch {
    error.value = 'Impossible de contacter le serveur.'
    resultat.value = null
  } finally {
    loadingEtats.value = false
  }
}

onMounted(fetchBalances)

const selectionInvalid = computed(() => selectedN.value && selectedN.value === selectedNMoins1.value)

const formatter = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 0 })
function montant(valeur) {
  if (valeur === null || valeur === undefined) return ''
  if (Math.abs(valeur) < 0.5) return '-'
  return formatter.format(valeur)
}

const etats = computed(() => resultat.value?.etats ?? null)
const etatsN1 = computed(() => resultat.value?.etatsNMoins1 ?? null)

// Lignes du compte de résultat avec la valeur N-1 en regard.
// Soldes et totaux toujours affichés, même à zéro : ce sont les chiffres clés de chaque état.
const TOUJOURS_AFFICHES = new Set(['XI', 'CP', 'BZ', 'DZ'])

function nonNul(valeur) {
  return valeur !== null && valeur !== undefined && Math.abs(valeur) >= 0.5
}

// Montant d'un compte dans la colonne « net » : un amortissement vient en déduction.
function netDuCompte(compte) {
  if (compte.colonne === undefined || compte.colonne === 'montant') return compte.montant
  return compte.colonne === 'amortDepr' ? -compte.montant : compte.montant
}

// Détail d'un poste : les comptes de N et ceux de N-1, réunis par numéro de compte, pour que
// chaque compte ait sa valeur N et sa valeur N-1 sur la même ligne.
function fusionnerComptes(comptesN = [], comptesN1 = []) {
  const parNumero = new Map()
  for (const c of comptesN) {
    parNumero.set(c.compte, { compte: c.compte, libelle: c.libelle, colonne: c.colonne, montant: c.montant, net: netDuCompte(c), n1: null })
  }
  for (const c of comptesN1) {
    const existant = parNumero.get(c.compte)
    if (existant) existant.n1 = netDuCompte(c)
    else parNumero.set(c.compte, { compte: c.compte, libelle: c.libelle, colonne: c.colonne, montant: null, net: null, n1: netDuCompte(c) })
  }
  return [...parNumero.values()].sort((a, b) => a.compte.localeCompare(b.compte))
}

// Un poste n'est affiché que s'il a au moins un compte en N ou en N-1 ; un solde ou un total,
// que s'il n'est pas nul sur l'un des deux exercices.
function preparer(lignesN, lignesN1, valeurN, valeurN1) {
  const n1ParRef = new Map((lignesN1 ?? []).map((l) => [l.ref, l]))
  return lignesN
    .map((l) => {
      const ligneN1 = n1ParRef.get(l.ref)
      return {
        ...l,
        n1: ligneN1 ? valeurN1(ligneN1) : null,
        detail: l.type === 'poste' ? fusionnerComptes(l.comptes, ligneN1?.comptes) : [],
      }
    })
    .filter((l) =>
      l.type === 'poste'
        ? l.detail.length > 0
        : TOUJOURS_AFFICHES.has(l.ref) || nonNul(valeurN(l)) || nonNul(l.n1),
    )
}

const lignesResultat = computed(() => {
  if (!etats.value) return []
  return preparer(
    etats.value.compteDeResultat.lignes,
    etatsN1.value?.compteDeResultat.lignes,
    (l) => l.montant,
    (l) => l.montant,
  )
})

const lignesActif = computed(() => {
  if (!etats.value) return []
  return preparer(etats.value.bilan.actif, etatsN1.value?.bilan.actif, (l) => l.net, (l) => l.net)
})

const lignesPassif = computed(() => {
  if (!etats.value) return []
  return preparer(etats.value.bilan.passif, etatsN1.value?.bilan.passif, (l) => l.montant, (l) => l.montant)
})

// Contrôles : un bandeau par état, vert si tout est affecté et équilibré.
const controles = computed(() => {
  if (!etats.value) return []
  const cr = etats.value.compteDeResultat
  const bilan = etats.value.bilan
  return [
    {
      titre: 'Compte de résultat',
      ok: cr.controle.ok,
      message: cr.controle.ok
        ? `Résultat net ${montant(cr.controle.resultatParPostes)} : identique au solde des classes 6, 7 et 8.`
        : cr.avertissements.join(' '),
      nonAffectes: cr.comptesNonAffectes,
    },
    {
      titre: 'Bilan',
      ok: bilan.controle.ok,
      message: bilan.controle.ok
        ? `Total actif = total passif = ${montant(bilan.controle.totalActif)}.`
        : `${bilan.avertissements.join(' ')} Écart actif - passif : ${montant(bilan.controle.ecart)}.`,
      nonAffectes: bilan.comptesNonAffectes,
    },
    controleTft.value,
  ]
})

// Le TFT est reconstitué : son contrôle compare la trésorerie de fin calculée à celle du bilan.
const controleTft = computed(() => {
  const tft = etats.value.tft
  if (!tft?.disponible) {
    return { titre: 'TFT', ok: false, message: tft?.avertissements.join(' ') ?? 'TFT non disponible.', nonAffectes: [] }
  }
  return {
    titre: 'TFT',
    ok: tft.controle.ok,
    message: tft.controle.ok
      ? `Trésorerie de fin calculée = trésorerie du bilan = ${montant(tft.controle.tresorerieBilan)}.`
      : `${tft.avertissements.join(' ')} Écart TFT - bilan : ${montant(tft.controle.ecart)}.`,
    nonAffectes: [],
  }
})

// Lignes du TFT avec la valeur N-1 en regard ; les flux nuls sur les deux exercices sont masqués.
const lignesTft = computed(() => {
  const tft = etats.value?.tft
  if (!tft?.disponible) return []
  const n1 = etatsN1.value?.tft?.disponible ? etatsN1.value.tft.valeurs : {}
  return tft.lignes
    .map((l) => ({ ...l, n1: n1[l.ref] ?? null }))
    .filter((l) => l.type !== 'flux' || nonNul(l.montant) || nonNul(l.n1))
})

const onglets = [
  { id: 'resultat', label: 'Compte de résultat' },
  { id: 'actif', label: 'Bilan – Actif' },
  { id: 'passif', label: 'Bilan – Passif' },
  { id: 'tft', label: 'Flux de trésorerie (TFT)' },
]

function basculer(cle) {
  const suivant = new Set(ouvertes.value)
  if (suivant.has(cle)) suivant.delete(cle)
  else suivant.add(cle)
  ouvertes.value = suivant
}

function estSolde(ligne) {
  return ligne.type !== 'poste'
}
</script>

<template>
  <div>
    <h1 class="mt-4 text-lg font-extrabold text-[#0d3b56]">États financiers</h1>
    <p class="mt-1 text-sm text-gray-500">
      Compte de résultat et bilan établis à partir de la balance, selon le SYSCOHADA révisé. Cliquez sur un poste
      pour voir les comptes qui le composent.
    </p>

    <p v-if="loadingBalances" class="mt-6 text-sm text-gray-400">Chargement des balances...</p>

    <p
      v-else-if="!balances.length"
      class="mt-4 rounded-lg bg-amber-50 px-4 py-3 text-sm font-semibold text-amber-700"
    >
      Aucune balance n'a été déposée pour cette mission. Déposez-la depuis la Phase 1 – Ouverture et collecte : tout
      document dont le nom ou la description contient « balance » est automatiquement détecté.
    </p>

    <template v-else>
      <div class="mt-4 flex flex-wrap items-center gap-3">
        <label for="ef-balance-n" class="text-sm font-bold text-[#0d3b56]">Exercice N :</label>
        <select
          id="ef-balance-n"
          v-model="selectedN"
          class="rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm text-[#0d3b56] outline-none focus:ring-2 focus:ring-[#7cb342]"
          @change="fetchEtats()"
        >
          <option v-for="balance in balances" :key="balance.documentId" :value="balance.documentId">
            {{ balanceLabel(balance) }}
          </option>
        </select>

        <label for="ef-balance-n-1" class="text-sm font-bold text-[#0d3b56]">Comparer à (N-1) :</label>
        <select
          id="ef-balance-n-1"
          v-model="selectedNMoins1"
          class="rounded-lg border border-gray-200 bg-white px-3 py-2 text-sm text-[#0d3b56] outline-none focus:ring-2 focus:ring-[#7cb342]"
          @change="fetchEtats()"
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
      <p v-if="loadingEtats" class="mt-4 text-sm text-gray-400">Calcul des états financiers...</p>

      <template v-if="etats && !loadingEtats">
        <div class="mt-5 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          <div
            v-for="c in controles"
            :key="c.titre"
            class="rounded-lg px-4 py-3 text-sm"
            :class="c.ok ? 'bg-emerald-50 text-emerald-800' : 'bg-red-50 text-red-700'"
          >
            <p class="font-bold">{{ c.titre }} : {{ c.ok ? 'contrôle OK' : 'à vérifier' }}</p>
            <p class="mt-1">{{ c.message }}</p>
            <ul v-if="c.nonAffectes.length" class="mt-2 space-y-0.5 text-xs">
              <li v-for="n in c.nonAffectes" :key="n.compte">
                Compte non affecté : <span class="font-semibold">{{ n.compte }}</span> {{ n.libelle }} ({{
                  montant(n.solde)
                }})
              </li>
            </ul>
          </div>
        </div>

        <div class="mt-6 flex gap-2 border-b border-gray-200" role="tablist">
          <button
            v-for="o in onglets"
            :key="o.id"
            type="button"
            role="tab"
            :aria-selected="onglet === o.id"
            class="-mb-px border-b-2 px-4 py-2 text-sm font-semibold transition"
            :class="
              onglet === o.id
                ? 'border-[#7cb342] text-[#0d3b56]'
                : 'border-transparent text-gray-400 hover:text-[#0d3b56]'
            "
            @click="onglet = o.id"
          >
            {{ o.label }}
          </button>
        </div>

        <!-- Compte de résultat -->
        <div v-if="onglet === 'resultat'" class="mt-4 overflow-x-auto rounded-lg shadow-sm">
          <table class="w-full text-left text-sm text-[#0d3b56]">
            <thead>
              <tr class="bg-[#0d3b56] text-xs font-semibold uppercase text-white">
                <th class="w-16 px-4 py-3">Réf.</th>
                <th class="px-4 py-3">Libellé</th>
                <th class="px-4 py-3 text-right">Exercice {{ resultat.annee }}</th>
                <th v-if="etatsN1" class="px-4 py-3 text-right">Exercice {{ resultat.anneeNMoins1 }}</th>
              </tr>
            </thead>
            <tbody class="bg-white">
              <template v-for="ligne in lignesResultat" :key="ligne.ref">
                <tr
                  class="border-t border-gray-100"
                  :class="estSolde(ligne) ? 'bg-[#e2f0e7] font-bold text-[#0d3b56]' : 'cursor-pointer hover:bg-gray-50'"
                  @click="!estSolde(ligne) && ligne.detail.length && basculer(`r-${ligne.ref}`)"
                >
                  <td class="px-4 py-2 font-mono text-xs">{{ ligne.ref }}</td>
                  <td class="px-4 py-2">
                    {{ ligne.libelle }}
                    <span v-if="ligne.detail.length" class="ml-1 text-xs text-gray-400">
                      ({{ ligne.detail.length }} compte{{ ligne.detail.length > 1 ? 's' : '' }})
                    </span>
                  </td>
                  <td class="px-4 py-2 text-right tabular-nums">{{ montant(ligne.montant) }}</td>
                  <td v-if="etatsN1" class="px-4 py-2 text-right tabular-nums text-gray-500">{{ montant(ligne.n1) }}</td>
                </tr>
                <template v-if="ouvertes.has(`r-${ligne.ref}`)">
                  <tr v-for="c in ligne.detail" :key="`r-${ligne.ref}-${c.compte}`" class="bg-gray-50 text-xs text-gray-500">
                    <td class="px-4 py-1"></td>
                    <td class="px-4 py-1 pl-8">{{ c.compte }}<template v-if="c.libelle"> – {{ c.libelle }}</template></td>
                    <td class="px-4 py-1 text-right tabular-nums">{{ montant(c.montant) }}</td>
                    <td v-if="etatsN1" class="px-4 py-1 text-right tabular-nums">{{ montant(c.n1) }}</td>
                  </tr>
                </template>
              </template>
            </tbody>
          </table>
        </div>

        <!-- Bilan actif -->
        <div v-if="onglet === 'actif'" class="mt-4 overflow-x-auto rounded-lg shadow-sm">
          <table class="w-full text-left text-sm text-[#0d3b56]">
            <thead>
              <tr class="bg-[#0d3b56] text-xs font-semibold uppercase text-white">
                <th class="w-16 px-4 py-3">Réf.</th>
                <th class="px-4 py-3">Actif</th>
                <th class="px-4 py-3 text-right">Brut</th>
                <th class="px-4 py-3 text-right">Amort. / Dépréc.</th>
                <th class="px-4 py-3 text-right">Net {{ resultat.annee }}</th>
                <th v-if="etatsN1" class="px-4 py-3 text-right">Net {{ resultat.anneeNMoins1 }}</th>
              </tr>
            </thead>
            <tbody class="bg-white">
              <template v-for="ligne in lignesActif" :key="ligne.ref">
                <tr
                  class="border-t border-gray-100"
                  :class="estSolde(ligne) ? 'bg-[#e2f0e7] font-bold text-[#0d3b56]' : 'cursor-pointer hover:bg-gray-50'"
                  @click="!estSolde(ligne) && ligne.detail.length && basculer(`a-${ligne.ref}`)"
                >
                  <td class="px-4 py-2 font-mono text-xs">{{ ligne.ref }}</td>
                  <td class="px-4 py-2">
                    {{ ligne.libelle }}
                    <span v-if="ligne.detail.length" class="ml-1 text-xs text-gray-400">
                      ({{ ligne.detail.length }} compte{{ ligne.detail.length > 1 ? 's' : '' }})
                    </span>
                  </td>
                  <td class="px-4 py-2 text-right tabular-nums">{{ montant(ligne.brut) }}</td>
                  <td class="px-4 py-2 text-right tabular-nums">{{ montant(ligne.amortDepr) }}</td>
                  <td class="px-4 py-2 text-right tabular-nums">{{ montant(ligne.net) }}</td>
                  <td v-if="etatsN1" class="px-4 py-2 text-right tabular-nums text-gray-500">{{ montant(ligne.n1) }}</td>
                </tr>
                <template v-if="ouvertes.has(`a-${ligne.ref}`)">
                  <tr v-for="c in ligne.detail" :key="`a-${ligne.ref}-${c.compte}`" class="bg-gray-50 text-xs text-gray-500">
                    <td class="px-4 py-1"></td>
                    <td class="px-4 py-1 pl-8">{{ c.compte }}<template v-if="c.libelle"> – {{ c.libelle }}</template></td>
                    <td class="px-4 py-1 text-right tabular-nums">{{ c.colonne === 'brut' ? montant(c.montant) : '' }}</td>
                    <td class="px-4 py-1 text-right tabular-nums">{{ c.colonne === 'amortDepr' ? montant(c.montant) : '' }}</td>
                    <td class="px-4 py-1 text-right tabular-nums">{{ montant(c.net) }}</td>
                    <td v-if="etatsN1" class="px-4 py-1 text-right tabular-nums">{{ montant(c.n1) }}</td>
                  </tr>
                </template>
              </template>
            </tbody>
          </table>
        </div>

        <!-- Bilan passif -->
        <div v-if="onglet === 'passif'" class="mt-4 overflow-x-auto rounded-lg shadow-sm">
          <table class="w-full text-left text-sm text-[#0d3b56]">
            <thead>
              <tr class="bg-[#0d3b56] text-xs font-semibold uppercase text-white">
                <th class="w-16 px-4 py-3">Réf.</th>
                <th class="px-4 py-3">Passif</th>
                <th class="px-4 py-3 text-right">Exercice {{ resultat.annee }}</th>
                <th v-if="etatsN1" class="px-4 py-3 text-right">Exercice {{ resultat.anneeNMoins1 }}</th>
              </tr>
            </thead>
            <tbody class="bg-white">
              <template v-for="ligne in lignesPassif" :key="ligne.ref">
                <tr
                  class="border-t border-gray-100"
                  :class="estSolde(ligne) ? 'bg-[#e2f0e7] font-bold text-[#0d3b56]' : 'cursor-pointer hover:bg-gray-50'"
                  @click="!estSolde(ligne) && ligne.detail.length && basculer(`p-${ligne.ref}`)"
                >
                  <td class="px-4 py-2 font-mono text-xs">{{ ligne.ref }}</td>
                  <td class="px-4 py-2">
                    {{ ligne.libelle }}
                    <span v-if="ligne.detail.length" class="ml-1 text-xs text-gray-400">
                      ({{ ligne.detail.length }} compte{{ ligne.detail.length > 1 ? 's' : '' }})
                    </span>
                  </td>
                  <td class="px-4 py-2 text-right tabular-nums">{{ montant(ligne.montant) }}</td>
                  <td v-if="etatsN1" class="px-4 py-2 text-right tabular-nums text-gray-500">{{ montant(ligne.n1) }}</td>
                </tr>
                <template v-if="ouvertes.has(`p-${ligne.ref}`)">
                  <tr v-for="c in ligne.detail" :key="`p-${ligne.ref}-${c.compte}`" class="bg-gray-50 text-xs text-gray-500">
                    <td class="px-4 py-1"></td>
                    <td class="px-4 py-1 pl-8">{{ c.compte }}<template v-if="c.libelle"> – {{ c.libelle }}</template></td>
                    <td class="px-4 py-1 text-right tabular-nums">{{ montant(c.montant) }}</td>
                    <td v-if="etatsN1" class="px-4 py-1 text-right tabular-nums">{{ montant(c.n1) }}</td>
                  </tr>
                </template>
              </template>
            </tbody>
          </table>
        </div>

        <!-- TFT -->
        <template v-if="onglet === 'tft'">
          <p v-if="!etats.tft?.disponible" class="mt-4 rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-700">
            {{ etats.tft?.avertissements.join(' ') }}
          </p>
          <template v-else>
            <p class="mt-4 text-xs text-gray-500">
              TFT reconstitué à partir de la balance (bilan d'ouverture :
              {{ etats.tft.source === 'ouverture' ? "colonnes d'ouverture de la balance" : 'balance N-1' }}). Les flux
              d'investissement et de financement viennent des mouvements de l'exercice. À valider par l'auditeur.
            </p>
            <div class="mt-3 overflow-x-auto rounded-lg shadow-sm">
              <table class="w-full text-left text-sm text-[#0d3b56]">
                <thead>
                  <tr class="bg-[#0d3b56] text-xs font-semibold uppercase text-white">
                    <th class="w-16 px-4 py-3">Réf.</th>
                    <th class="px-4 py-3">Libellé</th>
                    <th class="px-4 py-3 text-right">Exercice {{ resultat.annee }}</th>
                    <th v-if="etatsN1?.tft?.disponible" class="px-4 py-3 text-right">Exercice {{ resultat.anneeNMoins1 }}</th>
                  </tr>
                </thead>
                <tbody class="bg-white">
                  <tr
                    v-for="ligne in lignesTft"
                    :key="ligne.ref"
                    class="border-t border-gray-100"
                    :class="
                      ligne.type === 'total'
                        ? 'bg-[#0d3b56]/10 font-bold'
                        : ligne.type === 'sous-total'
                          ? 'bg-[#e2f0e7] font-bold'
                          : ''
                    "
                  >
                    <td class="px-4 py-2 font-mono text-xs">{{ ligne.ref }}</td>
                    <td class="px-4 py-2" :class="ligne.type === 'flux' ? 'pl-8' : ''">{{ ligne.libelle }}</td>
                    <td class="px-4 py-2 text-right tabular-nums">{{ montant(ligne.montant) }}</td>
                    <td v-if="etatsN1?.tft?.disponible" class="px-4 py-2 text-right tabular-nums text-gray-500">
                      {{ montant(ligne.n1) }}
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
