<script setup>
import { computed, provide, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import logo from '../assets/logo2.y3.png'
import { resetRevisionCache } from '../composables/useCycleRevision'
import ConclusionCycle from './mission-steps/ConclusionCycle.vue'
import ConstatsRisques from './mission-steps/ConstatsRisques.vue'
import ControleCoherence from './mission-steps/ControleCoherence.vue'
import ControleIntangibilite from './mission-steps/ControleIntangibilite.vue'
import ControlesDetailles from './mission-steps/ControlesDetailles.vue'
import DecoupageCycles from './mission-steps/DecoupageCycles.vue'
import EmissionRapport from './mission-steps/EmissionRapport.vue'
import EnDeveloppement from './mission-steps/EnDeveloppement.vue'
import EtatsFinanciers from './mission-steps/EtatsFinanciers.vue'
import TableauxDeBord from './mission-steps/TableauxDeBord.vue'
import GenerationLeads from './mission-steps/GenerationLeads.vue'
import JustificationSolde from './mission-steps/JustificationSolde.vue'
import LeadCycle from './mission-steps/LeadCycle.vue'
import OuvertureCollecte from './mission-steps/OuvertureCollecte.vue'
import PriseConnaissance from './mission-steps/PriseConnaissance.vue'
import RepartitionCycles from './mission-steps/RepartitionCycles.vue'
import RestitutionClient from './mission-steps/RestitutionClient.vue'
import RevueNiveau from './mission-steps/RevueNiveau.vue'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  client: { type: Object, default: null },
  mission: { type: Object, default: null },
  // Synchronise mission / étape / cycle avec l'URL (rafraîchissement de page).
  syncRoute: { type: Boolean, default: false },
})
const emit = defineEmits(['update:modelValue'])

const apiUrl = import.meta.env.VITE_API_URL || `${window.location.protocol}//${window.location.hostname}:8000`

function authHeaders() {
  return {
    'Content-Type': 'application/json',
    Authorization: `Bearer ${localStorage.getItem('access_token')}`,
  }
}

const closing = ref(false)
const closeError = ref('')

async function closeMission() {
  if (!props.mission?.id) return
  closing.value = true
  closeError.value = ''
  try {
    const response = await fetch(`${apiUrl}/missions/${props.mission.id}/cloturer`, {
      method: 'PATCH',
      headers: authHeaders(),
      body: JSON.stringify({}),
    })
    const data = await response.json()
    if (!response.ok) {
      closeError.value = data.detail ?? 'Une erreur est survenue.'
      return
    }
    props.mission.statut = data.statut
  } catch {
    closeError.value = 'Impossible de contacter le serveur.'
  } finally {
    closing.value = false
  }
}

const employee = JSON.parse(localStorage.getItem('employee') ?? '{}')

const initials = computed(() => {
  const first = (employee.prenoms ?? '').trim().charAt(0)
  const last = (employee.nom ?? '').trim().charAt(0)
  return `${first}${last}`.toUpperCase()
})

const phaseGroups = [
  {
    title: 'Phase 1 – Ouverture',
    steps: [{ id: 'ouverture-collecte', label: 'Ouverture et collecte' }],
  },
  {
    title: 'Phase 2 – Contrôle',
    steps: [
      { id: 'controle-intangibilite', label: "Contrôle d'intangibilité" },
      { id: 'controle-coherence', label: 'Contrôle de cohérence' },
      { id: 'etats-financiers', label: 'États financiers' },
      { id: 'tableaux-de-bord', label: 'Tableaux de bord' },
    ],
  },
  {
    title: 'Phase 3 – Organisation',
    steps: [
      { id: 'decoupage-cycles', label: 'Découpage en 13 cycles' },
      { id: 'repartition-cycles', label: 'Répartition des cycles' },
      { id: 'generation-leads', label: 'Génération des leads' },
    ],
  },
  {
    title: 'Phase 4 – Révision',
    steps: [
      { id: 'prise-connaissance', label: 'Prise de connaissance' },
      { id: 'lead-cycle', label: 'Lead du cycle' },
      { id: 'justification-solde', label: 'Justification du solde' },
      { id: 'controle-detaille', label: 'Contrôle détaillé' },
      { id: 'constats-risques', label: 'Constats / risques' },
      { id: 'conclusion-cycle', label: 'Conclusion du cycle' },
    ],
  },
  {
    title: 'Phase 5 – Revue',
    steps: [
      { id: 'revue-senior', label: 'Revue Senior' },
      { id: 'revue-manager', label: 'Revue Manager' },
      { id: 'revue-associe', label: 'Revue Associé' },
    ],
  },
  {
    title: 'Phase 6 – Restitution client',
    steps: [
      { id: 'restitution-client', label: 'Restitution client' },
      { id: 'emission-rapport-final', label: 'Émission du rapport final' },
    ],
  },
  {
    title: 'Phase 7 – Archivage',
    steps: [{ id: 'archivage', label: 'Archivage' }],
  },
]

const stepComponents = {
  'ouverture-collecte': OuvertureCollecte,
  'controle-intangibilite': ControleIntangibilite,
  'controle-coherence': ControleCoherence,
  'etats-financiers': EtatsFinanciers,
  'tableaux-de-bord': TableauxDeBord,
  'decoupage-cycles': DecoupageCycles,
  'repartition-cycles': RepartitionCycles,
  'generation-leads': GenerationLeads,
  'prise-connaissance': PriseConnaissance,
  'lead-cycle': LeadCycle,
  'justification-solde': JustificationSolde,
  'controle-detaille': ControlesDetailles,
  'constats-risques': ConstatsRisques,
  'conclusion-cycle': ConclusionCycle,
  'revue-senior': RevueNiveau,
  'revue-manager': RevueNiveau,
  'revue-associe': RevueNiveau,
  'restitution-client': RestitutionClient,
  'emission-rapport-final': EmissionRapport,
}

const stepProps = {
  'revue-senior': { niveau: 'senior' },
  'revue-manager': { niveau: 'manager' },
  'revue-associe': { niveau: 'associe' },
}

const activeStepId = ref(phaseGroups[0].steps[0].id)
const activeStepComponent = computed(() => stepComponents[activeStepId.value] ?? EnDeveloppement)

// Phases 4 et 5 : cycle en cours de révision/revue, partagé par tous les écrans du cycle.
const selectedCycle = ref(null)
const mainEl = ref(null)

function goToStep(stepId, cycleCode) {
  if (cycleCode) selectedCycle.value = cycleCode
  activeStepId.value = stepId
  mainEl.value?.scrollTo({ top: 0 })
}

provide('revisionNav', { selectedCycle, activeStepId, goToStep })

const router = useRouter()
const route = useRoute()
const stepIds = new Set(phaseGroups.flatMap((group) => group.steps.map((step) => step.id)))

watch(
  () => props.modelValue,
  (open) => {
    if (open) {
      // Après un rafraîchissement, reprendre l'étape et le cycle mémorisés dans l'URL.
      const fromUrl = props.syncRoute && route.query.mission === props.mission?.id
      const etape = fromUrl ? route.query.etape : null
      activeStepId.value = stepIds.has(etape) ? etape : phaseGroups[0].steps[0].id
      selectedCycle.value = fromUrl && route.query.cycle ? String(route.query.cycle) : null
      // Repartir de l'état serveur : un collègue a pu valider, renvoyer ou modifier un cycle.
      resetRevisionCache()
    }
  },
  { immediate: true },
)

// Mémorise mission / étape / cycle dans l'URL pour survivre à un rafraîchissement.
watch([() => props.modelValue, activeStepId, selectedCycle], ([open]) => {
  if (!props.syncRoute || !open || !props.mission?.id) return
  const query = { ...route.query, mission: props.mission.id, etape: activeStepId.value }
  if (selectedCycle.value) query.cycle = selectedCycle.value
  else delete query.cycle
  router.replace({ query })
})

function clearRouteState() {
  if (!props.syncRoute) return
  const { mission, etape, cycle, ...rest } = route.query
  router.replace({ query: rest })
}

function close() {
  clearRouteState()
  emit('update:modelValue', false)
}

function goHome() {
  close()
  router.push('/')
}

function goProfile() {
  close()
  router.push('/profil')
}
</script>

<template>
  <div v-if="modelValue && client && mission" class="fixed inset-0 z-50 flex bg-[#eef2f6]">
    <aside class="flex w-60 shrink-0 flex-col gap-6 overflow-y-auto bg-[#0d3b56] px-4 py-6">
      <button type="button" class="-mt-4 flex justify-start" @click="goHome">
        <img :src="logo" alt="Y3 Audit & Conseils" class="h-auto w-1/2" />
      </button>

      <button
        type="button"
        class="flex w-fit items-center gap-2 rounded-lg bg-white/90 px-4 py-2 text-sm font-semibold text-[#0d3b56] transition hover:bg-white"
        @click="close"
      >
        <svg viewBox="0 0 24 24" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2">
          <path stroke-linecap="round" stroke-linejoin="round" d="M19 12H5M12 19l-7-7 7-7" />
        </svg>
        Retour
      </button>

      <div
          v-for="group in phaseGroups"
          :key="group.title"
          class="space-y-2 rounded-xl border border-white/15 p-3"
        >
          <p class="whitespace-nowrap px-1 text-[13px] font-bold text-white">{{ group.title }}</p>
          <button
            v-for="step in group.steps"
            :key="step.id"
            type="button"
            class="block w-full whitespace-nowrap rounded-lg px-4 py-3 text-left text-[13px] font-semibold transition"
            :class="
              activeStepId === step.id
                ? 'bg-[#e2f0e7] text-[#0d3b56]'
                : 'bg-[#2f5875] text-white hover:bg-[#396a8a]'
            "
            @click="activeStepId = step.id"
          >
            {{ step.label }}
          </button>
        </div>

        <div class="mt-auto space-y-2 rounded-xl border border-white/15 p-3">
          <p v-if="mission.statut === 'Terminée'" class="rounded-lg bg-[#7cb342] px-3 py-2 text-center text-sm font-semibold text-white">
            Mission terminée
          </p>
          <button
            v-else
            type="button"
            :disabled="closing"
            class="w-full rounded-lg bg-[#7cb342] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-[#6ca038] disabled:opacity-60"
            @click="closeMission"
          >
            {{ closing ? 'Clôture...' : 'Clôturer la mission' }}
          </button>
          <p v-if="closeError" class="text-xs text-red-300">{{ closeError }}</p>
        </div>
      </aside>

      <div class="flex min-h-0 min-w-0 flex-1 flex-col">
        <header class="flex shrink-0 items-center justify-end border-b border-gray-200 bg-white px-8 py-4">
          <button type="button" class="flex items-center gap-3" @click="goProfile">
            <span
              class="flex h-10 w-10 items-center justify-center rounded-full bg-[#2f6fb0] text-sm font-semibold text-white"
            >
              {{ initials }}
            </span>
            <span class="text-left">
              <span class="block text-sm font-bold text-[#0d3b56]"
                >{{ employee.prenoms }} {{ employee.nom }}</span
              >
              <span class="block text-xs text-gray-400">{{ employee.grade }}</span>
            </span>
          </button>
        </header>

        <main ref="mainEl" class="scrollbar-hide flex-1 overflow-y-auto p-8">
        <p class="text-sm font-semibold text-gray-500">
          Mission {{ client.raisonSociale }} · Exercice {{ mission.exercice }}
        </p>

        <KeepAlive>
          <component
            :is="activeStepComponent"
            :key="activeStepId"
            :mission="mission"
            :client="client"
            v-bind="stepProps[activeStepId]"
          />
        </KeepAlive>
        </main>
      </div>
    </div>
</template>

<style scoped>
.scrollbar-hide {
  scrollbar-width: none;
  -ms-overflow-style: none;
}

.scrollbar-hide::-webkit-scrollbar {
  display: none;
}
</style>
