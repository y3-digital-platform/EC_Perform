<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { formatDateTime } from '../../composables/useCycleRevision'
import { ETAPES_CIRCUIT, ORIGINES, STATUTS, api, telecharger } from '../../composables/useRapport'
import EditeurOnlyoffice from '../rapport/EditeurOnlyoffice.vue'
import PreparationNote from '../rapport/PreparationNote.vue'

// Phase 6 – Note de synthèse de fin de mission (document interne, 13 slides) : saisie, génération
// depuis les données de la mission, finition dans ONLYOFFICE, puis circuit Préparée → Revue →
// Approuvée (version figée, PDF). Un rejet, toujours commenté, ramène à l'étape précédente.
const props = defineProps({
  mission: { type: Object, required: true },
})

const rapport = ref(null)
const apercu = ref(null)
const chargement = ref(false)
const erreur = ref('')
const motifs = ref([])
const action = ref('') // generer | soumettre | reviser | approuver | rejeter | pdf
const editeurOuvert = ref(false)
const confirmation = ref(null) // null | 'regenerer' | 'approuver' | 'rejeter'
const avertissementRegeneration = ref('')
const commentaireRejet = ref('')
const attenteEnregistrement = ref(false)
let minuteur = null

const base = computed(() => `/missions/${props.mission.id}/rapport`)
const statut = computed(() => STATUTS[rapport.value?.statut ?? 'brouillon'])
const aDesVersions = computed(() => !!rapport.value?.versions?.length)
const brouillon = computed(() => (rapport.value?.statut ?? 'brouillon') === 'brouillon')
const approuvee = computed(() => rapport.value?.statut === 'approuvee')
const derniereGeneration = computed(() => rapport.value?.derniereGeneration ?? null)
const bloquants = computed(() => apercu.value?.bloquants ?? [])
const rejets = computed(() => (rapport.value?.historique ?? []).filter((h) => h.action === 'rejet'))
const versionsOnlyoffice = computed(() => {
  const out = []
  for (const v of rapport.value?.versions ?? []) {
    if (v.origine === 'generation') break
    if (v.origine === 'edition_onlyoffice') out.push(v)
  }
  return out
})
const etapeCourante = computed(() => ({ brouillon: 0, preparee: 1, revue: 2, approuvee: 3 })[rapport.value?.statut ?? 'brouillon'])

async function chargerApercu() {
  try {
    apercu.value = await api(`${base.value}/apercu`)
  } catch (e) {
    apercu.value = null
    erreur.value = e.message
  }
}

async function charger({ silencieux = false } = {}) {
  if (!silencieux) chargement.value = true
  try {
    rapport.value = await api(base.value)
    erreur.value = ''
  } catch (e) {
    erreur.value = e.message
  } finally {
    chargement.value = false
  }
  await chargerApercu()
}

onMounted(() => charger())
onBeforeUnmount(() => clearInterval(minuteur))

async function executer(nom, appel) {
  action.value = nom
  erreur.value = ''
  motifs.value = []
  try {
    rapport.value = await appel()
    await chargerApercu()
    return true
  } catch (e) {
    erreur.value = e.message
    motifs.value = e.motifs ?? []
    return e
  } finally {
    action.value = ''
  }
}

async function generer(force = false) {
  confirmation.value = null
  const resultat = await executer('generer', () =>
    api(`${base.value}/generer`, { method: 'POST', params: force ? { force: true } : undefined }),
  )
  if (resultat?.code === 'modifications_onlyoffice') {
    erreur.value = ''
    avertissementRegeneration.value = resultat.message
    confirmation.value = 'regenerer'
  }
}

function demanderGeneration() {
  if (rapport.value?.modificationsOnlyoffice) {
    avertissementRegeneration.value = ''
    confirmation.value = 'regenerer'
  } else {
    generer(false)
  }
}

const soumettre = () => executer('soumettre', () => api(`${base.value}/soumettre`, { method: 'POST' }))
const reviser = () => executer('reviser', () => api(`${base.value}/reviser`, { method: 'POST' }))

async function approuver() {
  confirmation.value = null
  await executer('approuver', () => api(`${base.value}/approuver`, { method: 'POST' }))
}

async function rejeter() {
  const commentaire = commentaireRejet.value.trim()
  if (!commentaire) return
  confirmation.value = null
  const ok = await executer('rejeter', () => api(`${base.value}/rejeter`, { method: 'POST', body: { commentaire } }))
  if (ok === true) commentaireRejet.value = ''
}

const relancerPdf = () => executer('pdf', () => api(`${base.value}/pdf`, { method: 'POST' }))

async function telechargerVersion(numero) {
  try {
    await telecharger(`${base.value}/versions/${numero}/fichier`, `note_v${numero}.pptx`)
  } catch (e) {
    erreur.value = e.message
  }
}

async function telechargerPdf() {
  try {
    await telecharger(`${base.value}/pdf`, 'note_de_synthese.pdf')
  } catch (e) {
    erreur.value = e.message
  }
}

// À la fermeture de l'éditeur, le Document Server enregistre le fichier quelques secondes plus
// tard (callback) : on recharge l'état jusqu'à l'apparition de la nouvelle version.
function fermerEditeur({ mode } = {}) {
  editeurOuvert.value = false
  if (mode !== 'edit') return charger({ silencieux: true })
  const avant = rapport.value?.derniereVersion
  attenteEnregistrement.value = true
  let essais = 0
  clearInterval(minuteur)
  minuteur = setInterval(async () => {
    essais += 1
    await charger({ silencieux: true })
    const fini = rapport.value?.derniereVersion !== avant || !rapport.value?.sessionEdition
    if ((fini && essais >= 2) || essais >= 10) {
      clearInterval(minuteur)
      attenteEnregistrement.value = false
    }
  }, 3000)
}
</script>

<template>
  <div class="mt-4 space-y-4">
    <div class="rounded-xl bg-white p-5 shadow-sm">
      <div class="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 class="text-sm font-bold text-[#0d3b56]">Note de synthèse de fin de mission</h3>
          <p class="text-xs text-gray-400">
            Document interne au cabinet (13 slides), généré depuis les données de la mission, finalisé dans l'éditeur,
            puis validé : préparée, revue, approuvée.
          </p>
        </div>
        <span v-if="rapport" class="rounded-full px-2.5 py-0.5 text-[11px] font-bold" :class="statut.classes">
          {{ statut.label }}
        </span>
      </div>

      <p v-if="chargement && !rapport" class="mt-3 text-sm text-gray-400">Chargement...</p>
      <div v-if="erreur" class="mt-3 rounded-lg bg-red-50 px-3 py-2 text-xs text-red-600">
        <p class="font-semibold">{{ erreur }}</p>
        <ul v-if="motifs.length" class="mt-1 list-disc space-y-0.5 pl-5">
          <li v-for="(m, i) in motifs" :key="i">{{ m }}</li>
        </ul>
      </div>

      <template v-if="rapport">
        <!-- Circuit -->
        <ol class="mt-4 grid gap-2 md:grid-cols-3">
          <li
            v-for="(e, i) in ETAPES_CIRCUIT"
            :key="e.cle"
            class="rounded-lg border px-3 py-2"
            :class="rapport.circuit?.[e.cle]
              ? 'border-[#7cb342] bg-[#eef6e6]'
              : i === etapeCourante ? 'border-[#2c6e8f] bg-[#e6f0f7]' : 'border-gray-200'"
          >
            <p class="text-xs font-bold text-[#0d3b56]">{{ i + 1 }}. {{ e.label }}</p>
            <p v-if="rapport.circuit?.[e.cle]" class="text-xs text-gray-600">
              {{ rapport.circuit[e.cle].par?.nom }} · {{ formatDateTime(rapport.circuit[e.cle].le) }}
            </p>
            <p v-else class="text-xs text-gray-400">{{ e.qui }}</p>
          </li>
        </ol>
        <p v-if="!rapport.associeDesigne && !approuvee" class="mt-2 text-xs text-[#c9862c]">
          Aucun associé signataire désigné : choisissez-le dans la préparation (onglet Général), lui seul pourra approuver.
        </p>

        <div v-if="approuvee" class="mt-3 rounded-lg bg-[#eef6e6] px-3 py-2 text-xs text-[#5a8a2c]">
          Note approuvée le {{ formatDateTime(rapport.circuit?.approuvee?.le) }} par {{ rapport.circuit?.approuvee?.par?.nom }}.
          Elle est figée et consultable en lecture seule.
        </div>
        <div v-else-if="!brouillon" class="mt-3 rounded-lg bg-[#e6f0f7] px-3 py-2 text-xs text-[#2c6e8f]">
          La note est dans le circuit de validation : saisie, génération et édition sont figées. Un rejet la renvoie à
          l'étape précédente.
        </div>
        <div v-if="rapport.sessionEdition" class="mt-3 rounded-lg bg-[#e6f0f7] px-3 py-2 text-xs text-[#2c6e8f]">
          En cours d'édition par
          {{ rapport.sessionEdition.utilisateurs.map((u) => u.name).join(', ') || 'un collaborateur' }}.
        </div>
        <div v-if="attenteEnregistrement" class="mt-3 rounded-lg bg-[#e6f0f7] px-3 py-2 text-xs text-[#2c6e8f]">
          Enregistrement des modifications par le serveur d'édition... la nouvelle version apparaîtra dans quelques secondes.
        </div>

        <!-- Contrôles et avertissements -->
        <div v-if="brouillon && aDesVersions" class="mt-3 rounded-lg px-3 py-2 text-xs"
             :class="bloquants.length ? 'bg-[#fbeee0] text-[#a86a1c]' : 'bg-[#eef6e6] text-[#5a8a2c]'">
          <template v-if="bloquants.length">
            <p class="font-semibold">Avant de soumettre en revue :</p>
            <ul class="mt-1 list-disc space-y-0.5 pl-5">
              <li v-for="(b, i) in bloquants" :key="i">{{ b }}</li>
            </ul>
          </template>
          <p v-else class="font-semibold">Contrôles vérifiés : la note peut être soumise en revue.</p>
        </div>
        <ul v-if="apercu?.avertissements?.length" class="mt-2 list-disc space-y-0.5 pl-5 text-xs text-[#c9862c]">
          <li v-for="(a, i) in apercu.avertissements" :key="i">{{ a }}</li>
        </ul>
        <p v-if="derniereGeneration" class="mt-3 text-xs text-gray-500">
          Dernière génération le {{ formatDateTime(derniereGeneration.le) }} par {{ derniereGeneration.par?.nom }}
          · {{ derniereGeneration.nbSlides }} slides
          <span v-if="derniereGeneration.zonesACompleter?.length">
            · {{ derniereGeneration.zonesACompleter.length }} zone(s) à compléter
          </span>
        </p>

        <!-- Actions -->
        <div class="mt-4 flex flex-wrap gap-2">
          <button
            v-if="brouillon"
            type="button"
            :disabled="!rapport.droits.generer || !!action || !!rapport.sessionEdition"
            :title="!rapport.droits.generer ? 'Réservé aux collaborateurs affectés à la mission' : rapport.sessionEdition ? 'Fermez l’éditeur avant de régénérer' : ''"
            class="rounded-lg bg-[#0d3b56] px-4 py-2 text-sm font-semibold text-white hover:bg-[#0a2f45] disabled:opacity-50"
            @click="demanderGeneration"
          >
            {{ action === 'generer' ? 'Génération...' : aDesVersions ? 'Régénérer' : 'Générer la note' }}
          </button>
          <button
            v-if="aDesVersions"
            type="button"
            class="rounded-lg bg-[#2c6e8f] px-4 py-2 text-sm font-semibold text-white hover:bg-[#245b76]"
            @click="editeurOuvert = true"
          >
            {{ rapport.droits.editer ? "Ouvrir dans l'éditeur" : 'Consulter dans l’éditeur' }}
          </button>
          <button
            v-if="brouillon && rapport.droits.soumettre && aDesVersions"
            type="button"
            :disabled="!!action"
            class="rounded-lg bg-[#7cb342] px-4 py-2 text-sm font-semibold text-white hover:bg-[#6ca038] disabled:opacity-50"
            @click="soumettre"
          >
            {{ action === 'soumettre' ? 'Soumission...' : 'Soumettre en revue' }}
          </button>
          <button
            v-if="rapport.droits.revoir"
            type="button"
            :disabled="!!action"
            class="rounded-lg bg-[#7cb342] px-4 py-2 text-sm font-semibold text-white hover:bg-[#6ca038] disabled:opacity-50"
            @click="reviser"
          >
            {{ action === 'reviser' ? 'Validation...' : 'Valider la revue' }}
          </button>
          <button
            v-if="rapport.droits.approuver"
            type="button"
            :disabled="!!action"
            class="rounded-lg bg-[#7cb342] px-4 py-2 text-sm font-semibold text-white hover:bg-[#6ca038] disabled:opacity-50"
            @click="confirmation = 'approuver'"
          >
            {{ action === 'approuver' ? 'Approbation...' : 'Approuver la note' }}
          </button>
          <button
            v-if="rapport.droits.rejeter"
            type="button"
            :disabled="!!action"
            class="rounded-lg border border-red-400 px-4 py-2 text-sm font-semibold text-red-600 hover:bg-red-50 disabled:opacity-50"
            @click="confirmation = 'rejeter'"
          >
            Rejeter
          </button>
          <button v-if="rapport.pdf" type="button" class="rounded-lg border border-[#0d3b56] px-4 py-2 text-sm font-semibold text-[#0d3b56] hover:bg-[#eef2f6]" @click="telechargerPdf">
            Télécharger le PDF
          </button>
          <button v-if="approuvee && !rapport.pdf" type="button" :disabled="!!action" class="rounded-lg border border-[#c9862c] px-4 py-2 text-sm font-semibold text-[#c9862c] hover:bg-[#fbeee0] disabled:opacity-50" @click="relancerPdf">
            {{ action === 'pdf' ? 'Export...' : 'Relancer l’export PDF' }}
          </button>
        </div>
        <p v-if="approuvee && rapport.pdfErreur" class="mt-2 text-xs text-[#c9862c]">{{ rapport.pdfErreur }}</p>

        <!-- Rejets -->
        <div v-if="rejets.length" class="mt-4">
          <p class="text-xs font-bold text-[#0d3b56]">Rejets</p>
          <ul class="mt-1 space-y-1">
            <li v-for="(r, i) in rejets" :key="i" class="rounded-lg bg-red-50 px-3 py-2 text-xs text-gray-700">
              <span class="font-semibold text-red-600">{{ r.par?.nom }}</span>, {{ formatDateTime(r.le) }}
              ({{ STATUTS[r.de]?.label.split(' –')[0] }} → {{ STATUTS[r.vers]?.label.split(' –')[0] }}) :
              {{ r.commentaire }}
            </li>
          </ul>
        </div>
      </template>
    </div>

    <div v-if="aDesVersions" class="rounded-xl bg-white p-5 shadow-sm">
      <h3 class="text-sm font-bold text-[#0d3b56]">Versions</h3>
      <table class="mt-3 w-full text-left text-sm">
        <thead class="text-xs text-gray-400">
          <tr>
            <th class="py-1 pr-3 font-semibold">N°</th>
            <th class="py-1 pr-3 font-semibold">Date</th>
            <th class="py-1 pr-3 font-semibold">Auteur</th>
            <th class="py-1 pr-3 font-semibold">Origine</th>
            <th class="py-1 pr-3 font-semibold"></th>
            <th class="py-1"></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="v in rapport.versions" :key="v.numero" class="border-t border-gray-100">
            <td class="py-2 pr-3 font-bold text-[#0d3b56]">v{{ v.numero }}</td>
            <td class="py-2 pr-3 text-gray-600">{{ formatDateTime(v.date) }}</td>
            <td class="py-2 pr-3 text-gray-600">{{ v.auteur?.nom }}</td>
            <td class="py-2 pr-3">
              <span class="rounded-full px-2 py-0.5 text-[11px] font-semibold" :class="ORIGINES[v.origine]?.classes">
                {{ ORIGINES[v.origine]?.label ?? v.origine }}
              </span>
            </td>
            <td class="py-2 pr-3 text-xs text-gray-400">
              <span v-if="v.nbSlides">{{ v.nbSlides }} slides</span>
              <span v-if="v.brouillon"> · zones à compléter</span>
              <span v-if="v.force"> · régénération forcée</span>
              <span v-if="v.baseeSur && v.origine !== 'generation'"> · d'après v{{ v.baseeSur }}</span>
            </td>
            <td class="py-2 text-right">
              <button type="button" class="text-xs font-semibold text-[#2c6e8f] hover:underline" @click="telechargerVersion(v.numero)">
                Télécharger
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <PreparationNote v-if="rapport" :mission-id="mission.id" :apercu="apercu" @enregistre="charger({ silencieux: true })" />

    <!-- Confirmations -->
    <div v-if="confirmation" class="fixed inset-0 z-[70] flex items-center justify-center bg-black/40 p-6" @click.self="confirmation = null">
      <div class="w-full max-w-lg rounded-2xl bg-white p-6 shadow-xl">
        <template v-if="confirmation === 'regenerer'">
          <h2 class="text-lg font-bold text-[#c9862c]">Régénérer la note ?</h2>
          <p class="mt-3 text-sm text-gray-700">
            {{ avertissementRegeneration || 'Des modifications ont été faites dans l’éditeur depuis la dernière génération.' }}
          </p>
          <p class="mt-3 text-sm font-semibold text-gray-700">
            La nouvelle version repartira des données d'EC Perform : les modifications faites dans l'éditeur
            n'y figureront pas.
          </p>
          <ul v-if="versionsOnlyoffice.length" class="mt-2 list-disc pl-5 text-xs text-gray-500">
            <li v-for="v in versionsOnlyoffice" :key="v.numero">
              v{{ v.numero }} — {{ v.auteur?.nom }}, {{ formatDateTime(v.date) }} (reste téléchargeable)
            </li>
          </ul>
          <div class="mt-5 flex justify-end gap-2">
            <button type="button" class="rounded-lg px-4 py-2 text-sm font-semibold text-gray-600 hover:bg-gray-100" @click="confirmation = null">Annuler</button>
            <button type="button" class="rounded-lg bg-[#c9862c] px-4 py-2 text-sm font-semibold text-white hover:bg-[#b37624]" @click="generer(true)">
              Régénérer quand même
            </button>
          </div>
        </template>
        <template v-else-if="confirmation === 'approuver'">
          <h2 class="text-lg font-bold text-[#0d3b56]">Approuver la note de synthèse ?</h2>
          <p class="mt-3 text-sm text-gray-700">
            Votre nom et la date seront portés sur la couverture et dans le tableau de validation. La note sera
            <strong>figée</strong> : lecture seule pour tous, et export PDF.
          </p>
          <div class="mt-5 flex justify-end gap-2">
            <button type="button" class="rounded-lg px-4 py-2 text-sm font-semibold text-gray-600 hover:bg-gray-100" @click="confirmation = null">Annuler</button>
            <button type="button" class="rounded-lg bg-[#7cb342] px-4 py-2 text-sm font-semibold text-white hover:bg-[#6ca038]" @click="approuver">
              Approuver
            </button>
          </div>
        </template>
        <template v-else>
          <h2 class="text-lg font-bold text-red-600">Rejeter la note ?</h2>
          <p class="mt-2 text-sm text-gray-700">
            La note revient à l'étape {{ rapport.statut === 'revue' ? 'de la revue' : 'du brouillon' }}. Indiquez ce
            qui doit être repris : le commentaire est conservé dans l'historique.
          </p>
          <textarea v-model="commentaireRejet" rows="4" class="mt-3 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm" placeholder="Commentaire (obligatoire)" />
          <div class="mt-4 flex justify-end gap-2">
            <button type="button" class="rounded-lg px-4 py-2 text-sm font-semibold text-gray-600 hover:bg-gray-100" @click="confirmation = null">Annuler</button>
            <button type="button" :disabled="!commentaireRejet.trim()" class="rounded-lg bg-red-500 px-4 py-2 text-sm font-semibold text-white hover:bg-red-600 disabled:opacity-50" @click="rejeter">
              Rejeter
            </button>
          </div>
        </template>
      </div>
    </div>

    <EditeurOnlyoffice v-if="editeurOuvert" :mission-id="mission.id" @fermer="fermerEditeur" />
  </div>
</template>
