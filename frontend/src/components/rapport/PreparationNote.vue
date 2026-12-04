<script setup>
import { computed, onMounted, ref } from 'vue'
import { TYPES_POINT, api, formatM, formatMontant, formatPct, nouvelId, parseMontant } from '../../composables/useRapport'

// Saisie de la note de synthèse : tout ce qu'elle contient sans source dans les phases 1 à 5. Un
// champ vide reste « [à compléter] » en rouge dans la note et bloque la soumission en revue.
// Enregistrement explicite (verrouillage optimiste côté serveur), puis régénération.
const props = defineProps({
  missionId: { type: String, required: true },
  apercu: { type: Object, default: null },
})
const emit = defineEmits(['enregistre'])

const ONGLETS = [
  { id: 'general', label: 'Général' },
  { id: 'mission', label: '1. Mission' },
  { id: 'economique', label: '2. Économique' },
  { id: 'technique', label: '3. Technique' },
  { id: 'administrative', label: '4. Administrative' },
]
const STATUTS_DOSSIER = [
  { id: 'pret', label: 'Comptes prêts à signer' },
  { id: 'reserve', label: 'Prêts sous réserve des points ouverts' },
  { id: 'non', label: 'Non prêts' },
]
const STATUTS_LIVRABLE = ['Fait', 'En cours', 'À faire', 'Hors mission']
const NATURES = [
  { id: 'autre', label: 'Perspective' },
  { id: 'post_cloture_ajuster', label: 'Post-clôture : à ajuster' },
  { id: 'post_cloture_annexe', label: 'Post-clôture : notes annexes' },
]
const LIGNES_TEMPS = [
  { cle: 'associe', label: 'Associé' },
  { cle: 'manager', label: 'Manager / chef de mission' },
  { cle: 'collaborateurs', label: 'Collaborateurs' },
]
const PROPOSITIONS = [
  { id: 'maintenir', label: 'Maintenir' },
  { id: 'maintenir_conditions', label: 'Maintenir sous conditions' },
  { id: 'ne_pas_maintenir', label: 'Ne pas maintenir' },
]
const CHAMP = 'mt-1 w-full rounded-lg border border-gray-200 px-3 py-2 text-sm text-[#2f5875] placeholder:text-gray-400 focus:border-[#0d3b56] focus:ring-1 focus:ring-[#0d3b56]'
const PETIT = 'w-full rounded-lg border border-gray-200 px-2 py-1.5 text-xs text-[#2f5875] placeholder:text-gray-400 focus:border-[#0d3b56] focus:ring-1 focus:ring-[#0d3b56]'

const onglet = ref('general')
const chargement = ref(false)
const erreur = ref('')
const message = ref('')
const enregistrement = ref(false)
const saisie = ref(null)
const version = ref(0)
const modifiable = ref(false)
const referentiels = ref({ cycles: [], constats: [], ajustements: [], balances: [], associes: [] })
const initial = ref('')

const modifie = computed(() => saisie.value && JSON.stringify(saisie.value) !== initial.value)
const libelleCycle = (code) => referentiels.value.cycles.find((c) => c.code === code)?.libelle ?? code
const ajustementsParId = computed(() => Object.fromEntries(referentiels.value.ajustements.map((a) => [a.id, a])))
const chiffres = computed(() => props.apercu?.chiffres ?? null)

function appliquer(data) {
  const s = data.saisie
  // Entrées créées ici (et non au rendu) pour que l'état initial serve de référence « non modifié ».
  for (const c of data.referentiels.constats) {
    s.constats[c.id] ??= { retenu: null, titre: '', type: '', ecritureId: null, incidence: null, traitement: '' }
  }
  saisie.value = s
  version.value = data.version
  modifiable.value = data.modifiable
  referentiels.value = data.referentiels
  initial.value = JSON.stringify(s)
}

async function charger() {
  chargement.value = true
  erreur.value = ''
  try {
    appliquer(await api(`/missions/${props.missionId}/rapport/saisie`))
  } catch (e) {
    erreur.value = e.message
  } finally {
    chargement.value = false
  }
}

async function enregistrer() {
  enregistrement.value = true
  erreur.value = ''
  message.value = ''
  try {
    appliquer(
      await api(`/missions/${props.missionId}/rapport/saisie`, {
        method: 'PUT',
        body: { saisie: saisie.value, version: version.value },
      }),
    )
    message.value = 'Saisie enregistrée. Régénérez la note pour l’y intégrer.'
    emit('enregistre')
  } catch (e) {
    erreur.value = e.message
  } finally {
    enregistrement.value = false
  }
}

onMounted(charger)

// --- Champs -----------------------------------------------------------------------------------

// Listes de textes saisies une ligne par élément (mise à jour à la sortie du champ).
const lignes = (liste) => (liste ?? []).join('\n')
const versLignes = (texte) => texte.split('\n').map((l) => l.trim()).filter(Boolean)

function nombre(valeur) {
  const n = parseMontant(valeur)
  return n === null ? null : n
}

function ajouterPropositions() {
  for (const p of props.apercu?.propositionsDecisions ?? []) {
    if (!saisie.value.decisions.includes(p)) saisie.value.decisions.push(p)
  }
}

// --- Économique -------------------------------------------------------------------------------

function explicationRequise(a) {
  if (a.n1 === null || a.n1 === undefined) return false
  return a.variation === null || Math.abs(a.variation) * 100 > Number(saisie.value.seuilVariation || 10)
}

function personnaliserCauses() {
  saisie.value.causes = (chiffres.value?.causesParDefaut ?? []).map((c) => ({ libelle: c.libelle, montant: Math.round(c.montant) }))
}

const sommeCauses = computed(() => (saisie.value?.causes ?? []).reduce((s, c) => s + Number(c.montant || 0), 0))
const cibleCascade = computed(() => {
  const c = chiffres.value?.cascade
  return c?.disponible ? c.xiN - c.xiN1 : null
})

// --- Technique --------------------------------------------------------------------------------

const ecrituresCycle = (code) => (saisie.value?.ecritures ?? []).filter((e) => e.cycleCode === code)

function retenuParDefaut(c) {
  return ['Moyen', 'Élevé'].includes(c.severite)
}

function ajouterPoint() {
  saisie.value.pointsAjoutes.push({ id: nouvelId(), cycleCode: null, constat: '', type: '', ecritureId: null, incidence: null, traitement: '' })
}

function ajouterEcriture() {
  saisie.value.ecritures.push({ id: nouvelId(), cycleCode: referentiels.value.cycles[0]?.code ?? 'A', libelle: '', ajustementIds: [] })
}

function retirerEcriture(i) {
  const [e] = saisie.value.ecritures.splice(i, 1)
  for (const c of Object.values(saisie.value.constats)) if (c.ecritureId === e.id) c.ecritureId = null
  for (const p of saisie.value.pointsAjoutes) if (p.ecritureId === e.id) p.ecritureId = null
}

function ajustementsDisponibles(ecriture) {
  const ailleurs = new Set(saisie.value.ecritures.filter((e) => e !== ecriture).flatMap((e) => e.ajustementIds))
  return referentiels.value.ajustements.filter((a) => a.cycleCode === ecriture.cycleCode && !ailleurs.has(a.id))
}

function basculerAjustement(ecriture, id) {
  const i = ecriture.ajustementIds.indexOf(id)
  if (i >= 0) ecriture.ajustementIds.splice(i, 1)
  else ecriture.ajustementIds.push(id)
}

function equilibre(ecriture) {
  let debit = 0
  let credit = 0
  for (const id of ecriture.ajustementIds) {
    const a = ajustementsParId.value[id]
    if (!a) continue
    if (a.sens === 'Débit') debit += Number(a.montant || 0)
    else credit += Number(a.montant || 0)
  }
  return { debit, credit, ok: Math.abs(debit - credit) < 0.5 }
}

function incidenceEcriture(ecritureId) {
  const e = saisie.value.ecritures.find((x) => x.id === ecritureId)
  if (!e) return null
  let total = 0
  for (const id of e.ajustementIds) {
    const a = ajustementsParId.value[id]
    if (!a || !'678'.includes(String(a.compte)[0])) continue
    total += (a.sens === 'Crédit' ? 1 : -1) * Number(a.montant || 0)
  }
  return total
}

defineExpose({ modifie })
</script>

<template>
  <div class="rounded-xl bg-white p-5 shadow-sm">
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h3 class="text-sm font-bold text-[#0d3b56]">Préparation de la note</h3>
        <p class="text-xs text-gray-400">
          Éléments absents des phases 1 à 5. Un champ vide reste « [à compléter] » dans la note et bloque la soumission.
        </p>
      </div>
      <div class="flex items-center gap-3">
        <span v-if="modifie" class="text-xs font-semibold text-[#c9862c]">Modifications non enregistrées</span>
        <button
          type="button"
          :disabled="!modifiable || !modifie || enregistrement"
          class="rounded-lg bg-[#0d3b56] px-4 py-2 text-sm font-semibold text-white hover:bg-[#0a2f45] disabled:opacity-50"
          @click="enregistrer"
        >
          {{ enregistrement ? 'Enregistrement...' : 'Enregistrer' }}
        </button>
      </div>
    </div>

    <p v-if="erreur" class="mt-3 rounded-lg bg-red-50 px-3 py-2 text-xs text-red-600">{{ erreur }}</p>
    <p v-if="message" class="mt-3 rounded-lg bg-[#eef6e6] px-3 py-2 text-xs text-[#5a8a2c]">{{ message }}</p>
    <p v-if="saisie && !modifiable" class="mt-3 rounded-lg bg-[#fbeee0] px-3 py-2 text-xs text-[#c9862c]">
      Lecture seule : la note est dans le circuit de validation, ou vous n'êtes pas affecté(e) à la mission.
    </p>
    <p v-if="chargement && !saisie" class="mt-3 text-sm text-gray-400">Chargement...</p>

    <template v-if="saisie">
      <div class="mt-4 flex flex-wrap gap-1 border-b border-gray-100">
        <button
          v-for="o in ONGLETS"
          :key="o.id"
          type="button"
          class="rounded-t-lg px-4 py-2 text-sm font-semibold transition"
          :class="onglet === o.id ? 'bg-[#0d3b56] text-white' : 'text-[#2f5875] hover:bg-[#eef2f6]'"
          @click="onglet = o.id"
        >
          {{ o.label }}
        </button>
      </div>

      <fieldset :disabled="!modifiable" class="mt-4 space-y-5">
        <!-- Général -->
        <template v-if="onglet === 'general'">
          <div class="grid gap-4 md:grid-cols-2">
            <label class="block text-xs font-semibold text-gray-600">
              Balance N
              <select v-model="saisie.balances.documentIdN" :class="CHAMP">
                <option :value="null">Par défaut (comme l'écran États financiers)</option>
                <option v-for="b in referentiels.balances" :key="b.documentId" :value="b.documentId">
                  {{ b.description || b.fileName }}{{ b.annee ? ` (${b.annee})` : '' }}
                </option>
              </select>
            </label>
            <label class="block text-xs font-semibold text-gray-600">
              Balance N-1
              <select v-model="saisie.balances.documentIdNMoins1" :class="CHAMP">
                <option :value="null">Par défaut (comme l'écran États financiers)</option>
                <option v-for="b in referentiels.balances" :key="b.documentId" :value="b.documentId">
                  {{ b.description || b.fileName }}{{ b.annee ? ` (${b.annee})` : '' }}
                </option>
              </select>
            </label>
            <label class="block text-xs font-semibold text-gray-600">
              Référence du dossier
              <input v-model="saisie.refDossier" type="text" :class="CHAMP" />
            </label>
            <label class="block text-xs font-semibold text-gray-600">
              Associé signataire (seul à pouvoir approuver)
              <select v-model="saisie.associeId" :class="CHAMP">
                <option :value="null">— À désigner —</option>
                <option v-for="a in referentiels.associes" :key="a.id" :value="a.id">{{ a.nom }}</option>
              </select>
            </label>
          </div>
          <label class="block text-xs font-semibold text-gray-600">
            Libellé de la mission (couverture)
            <input v-model="saisie.libelleMission" type="text" :class="CHAMP" />
          </label>
          <div>
            <p class="text-xs font-semibold text-gray-600">Statut du dossier</p>
            <div class="mt-1 flex flex-wrap gap-4">
              <label v-for="s in STATUTS_DOSSIER" :key="s.id" class="flex items-center gap-2 text-sm text-gray-700">
                <input v-model="saisie.statut" type="radio" :value="s.id" /> {{ s.label }}
              </label>
            </div>
          </div>
          <div class="grid gap-4 md:grid-cols-2">
            <label class="block text-xs font-semibold text-gray-600">
              Trois points clés de l'exercice (un par ligne)
              <textarea :value="lignes(saisie.pointsCles)" rows="4" :class="CHAMP" @change="saisie.pointsCles = versLignes($event.target.value)" />
            </label>
            <label class="block text-xs font-semibold text-gray-600">
              Décisions attendues de l'associé (une par ligne)
              <textarea :value="lignes(saisie.decisions)" rows="4" :class="CHAMP" @change="saisie.decisions = versLignes($event.target.value)" />
              <button
                v-if="apercu?.propositionsDecisions?.length"
                type="button"
                class="mt-1 text-xs font-semibold text-[#2c6e8f] hover:underline"
                :title="apercu.propositionsDecisions.join('\n')"
                @click="ajouterPropositions"
              >
                + Reprendre les {{ apercu.propositionsDecisions.length }} proposition(s) calculée(s)
              </button>
            </label>
          </div>
        </template>

        <!-- 1. Mission -->
        <template v-if="onglet === 'mission'">
          <div>
            <div class="flex items-center justify-between">
              <p class="text-xs font-bold text-[#0d3b56]">Livrables (slide 4)</p>
              <button type="button" class="text-xs font-semibold text-[#2c6e8f] hover:underline" @click="saisie.livrables.push({ domaine: '', prestation: '', volume: '', statut: '' })">+ Ligne</button>
            </div>
            <div v-for="(l, i) in saisie.livrables" :key="i" class="mt-2 grid grid-cols-12 gap-2 text-[#2f5875]">
              <input v-model="l.domaine" placeholder="Domaine" :class="[PETIT, 'col-span-2']" />
              <input v-model="l.prestation" placeholder="Prestation prévue" :class="[PETIT, 'col-span-5']" />
              <input v-model="l.volume" placeholder="Volume ou livrable N" :class="[PETIT, 'col-span-2']" />
              <select v-model="l.statut" :class="[PETIT, 'col-span-2']">
                <option value="">Statut</option>
                <option v-for="s in STATUTS_LIVRABLE" :key="s" :value="s">{{ s }}</option>
              </select>
              <button type="button" class="text-xs text-red-500 hover:underline" @click="saisie.livrables.splice(i, 1)">Retirer</button>
            </div>
          </div>
          <div class="grid gap-4 md:grid-cols-2">
            <label class="block text-xs font-semibold text-gray-600">
              Hors périmètre du cabinet (un par ligne ; vide : « Néant »)
              <textarea :value="lignes(saisie.horsPerimetre)" rows="3" :class="CHAMP" @change="saisie.horsPerimetre = versLignes($event.target.value)" />
            </label>
            <div class="grid grid-cols-2 gap-2">
              <label class="block text-xs font-semibold text-gray-600">
                Réunion de synthèse prévue
                <input v-model="saisie.dates.reunionPrevue" type="date" :class="CHAMP" />
              </label>
              <label class="block text-xs font-semibold text-gray-600">
                Dépôt de la DSF
                <input v-model="saisie.dates.depotDsf" type="date" :class="CHAMP" />
              </label>
              <label class="block text-xs font-semibold text-gray-600">
                Date limite légale de la DSF
                <input v-model="saisie.dates.limiteDsf" type="date" :class="CHAMP" />
              </label>
              <label class="block text-xs font-semibold text-gray-600">
                Écart au calendrier prévu
                <input v-model="saisie.ecartCalendrier" type="text" :class="CHAMP" />
              </label>
            </div>
          </div>
          <p class="text-xs text-gray-400">
            Équipe (associé, managers, collaborateurs), réception de la balance et revue du chef de mission : repris
            de la mission et de la Phase 5.
          </p>
          <div>
            <div class="flex items-center justify-between">
              <p class="text-xs font-bold text-[#0d3b56]">Difficultés et améliorations pour N+1 (slide 6)</p>
              <button type="button" class="text-xs font-semibold text-[#2c6e8f] hover:underline" @click="saisie.difficultes.push({ domaine: '', difficulte: '', amelioration: '', enReunion: null })">+ Ligne</button>
            </div>
            <div v-for="(d, i) in saisie.difficultes" :key="i" class="mt-2 grid grid-cols-12 gap-2 text-[#2f5875]">
              <input v-model="d.domaine" placeholder="Domaine" :class="[PETIT, 'col-span-2']" />
              <input v-model="d.difficulte" placeholder="Difficulté rencontrée" :class="[PETIT, 'col-span-4']" />
              <input v-model="d.amelioration" placeholder="Amélioration proposée" :class="[PETIT, 'col-span-3']" />
              <select v-model="d.enReunion" :class="[PETIT, 'col-span-2']">
                <option :value="null">En réunion ?</option>
                <option :value="true">Oui</option>
                <option :value="false">Non</option>
              </select>
              <button type="button" class="text-xs text-red-500 hover:underline" @click="saisie.difficultes.splice(i, 1)">Retirer</button>
            </div>
          </div>
        </template>

        <!-- 2. Économique -->
        <template v-if="onglet === 'economique'">
          <div class="grid gap-4 md:grid-cols-2">
            <label class="block text-xs font-semibold text-gray-600">
              Faits marquants de l'exercice (un par ligne)
              <textarea :value="lignes(saisie.faitsMarquants)" rows="4" :class="CHAMP" @change="saisie.faitsMarquants = versLignes($event.target.value)" />
            </label>
            <div>
              <div class="flex items-center justify-between">
                <p class="text-xs font-semibold text-gray-600">Perspectives et événements post-clôture</p>
                <button type="button" class="text-xs font-semibold text-[#2c6e8f] hover:underline" @click="saisie.perspectives.push({ texte: '', nature: 'autre' })">+ Ajouter</button>
              </div>
              <div v-for="(p, i) in saisie.perspectives" :key="i" class="mt-1 flex gap-2 text-[#2f5875]">
                <input v-model="p.texte" :class="PETIT" />
                <select v-model="p.nature" class="rounded-lg border border-gray-200 px-2 py-1.5 text-xs">
                  <option v-for="n in NATURES" :key="n.id" :value="n.id">{{ n.label }}</option>
                </select>
                <button type="button" class="text-xs text-red-500 hover:underline" @click="saisie.perspectives.splice(i, 1)">Retirer</button>
              </div>
            </div>
          </div>

          <div>
            <div class="flex flex-wrap items-center justify-between gap-2">
              <p class="text-xs font-bold text-[#0d3b56]">
                Chiffres clés N / N-1 (slide 8, M FCFA) – moteur des états financiers
                <span v-if="chiffres?.ajustementsPasses?.nbLignes" class="font-normal text-gray-500">
                  · balance N après ajustements passés ({{ formatM(chiffres.ajustementsPasses.incidence, true) }} sur le résultat)
                </span>
              </p>
              <label class="flex items-center gap-2 text-xs text-gray-600">
                Explication requise au-delà de
                <input :value="saisie.seuilVariation" class="w-16 rounded-lg border border-gray-200 px-2 py-1 text-right text-xs" @change="saisie.seuilVariation = nombre($event.target.value) ?? 10" /> %
              </label>
            </div>
            <p v-if="!chiffres" class="mt-2 text-xs text-gray-400">États financiers indisponibles (aucune balance N exploitable).</p>
            <table v-else class="mt-2 w-full text-xs">
              <thead class="text-gray-400">
                <tr>
                  <th class="py-1 text-left font-semibold">Agrégat</th>
                  <th class="py-1 text-right font-semibold">N</th>
                  <th class="py-1 text-right font-semibold">N-1</th>
                  <th class="py-1 text-right font-semibold">Var. %</th>
                  <th class="py-1 pl-3 text-left font-semibold">Explication</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="a in chiffres.agregats" :key="a.ref" class="border-t border-gray-100 text-[#2f5875]">
                  <td class="py-1 pr-2 text-gray-700">{{ a.libelle }}</td>
                  <td class="py-1 text-right font-semibold">{{ formatM(a.n) }}</td>
                  <td class="py-1 text-right text-gray-500">{{ formatM(a.n1) }}</td>
                  <td class="py-1 text-right">{{ a.n1 === null ? '—' : formatPct(a.variation) }}</td>
                  <td class="py-1 pl-3">
                    <input
                      v-model="saisie.explications[a.ref]"
                      :placeholder="explicationRequise(a) ? 'Explication requise' : 'Facultatif'"
                      :class="[PETIT, explicationRequise(a) && !saisie.explications[a.ref] ? 'border-[#c9862c] bg-[#fbeee0]' : '']"
                    />
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          <div>
            <p class="text-xs font-bold text-[#0d3b56]">Variation du résultat net (slide 9) : 3 à 6 causes</p>
            <template v-if="chiffres?.cascade?.disponible">
              <p class="mt-1 text-xs text-gray-500">
                Résultat N-1 {{ formatM(chiffres.cascade.xiN1) }} → résultat N {{ formatM(chiffres.cascade.xiN) }} :
                variation à expliquer {{ formatM(cibleCascade, true) }} M FCFA.
              </p>
              <div v-if="saisie.causes === null" class="mt-2">
                <table class="w-full text-xs text-[#2f5875]">
                  <tr v-for="c in chiffres.causesParDefaut" :key="c.libelle" class="border-t border-gray-100">
                    <td class="py-1 text-gray-700">{{ c.libelle }}</td>
                    <td class="py-1 text-right font-semibold">{{ formatM(c.montant, true) }}</td>
                  </tr>
                </table>
                <button type="button" class="mt-2 text-xs font-semibold text-[#2c6e8f] hover:underline" @click="personnaliserCauses">
                  Personnaliser les causes
                </button>
              </div>
              <div v-else class="mt-2 space-y-1">
                <div v-for="(c, i) in saisie.causes" :key="i" class="flex gap-2">
                  <input v-model="c.libelle" placeholder="Cause" :class="PETIT" />
                  <input
                    :value="formatMontant(c.montant)"
                    placeholder="Montant FCFA"
                    class="w-40 rounded-lg border border-gray-200 px-2 py-1.5 text-right text-xs"
                    @change="c.montant = nombre($event.target.value) ?? 0"
                  />
                  <button type="button" class="text-xs text-red-500 hover:underline" @click="saisie.causes.splice(i, 1)">Retirer</button>
                </div>
                <div class="flex flex-wrap items-center gap-3 text-xs">
                  <button v-if="saisie.causes.length < 6" type="button" class="font-semibold text-[#2c6e8f] hover:underline" @click="saisie.causes.push({ libelle: '', montant: 0 })">+ Cause</button>
                  <button type="button" class="font-semibold text-[#2c6e8f] hover:underline" @click="saisie.causes = null">Revenir aux causes calculées</button>
                  <span :class="Math.abs(sommeCauses - cibleCascade) < 1 ? 'text-[#5a8a2c]' : 'font-semibold text-red-600'">
                    Somme {{ formatM(sommeCauses, true) }} / attendu {{ formatM(cibleCascade, true) }}
                    {{ Math.abs(sommeCauses - cibleCascade) < 1 ? '· équilibrée' : '· écart : soumission bloquée' }}
                  </span>
                </div>
              </div>
            </template>
            <p v-else class="mt-1 text-xs text-gray-400">{{ chiffres?.cascade?.message ?? 'Cascade indisponible.' }}</p>
          </div>
        </template>

        <!-- 3. Technique -->
        <template v-if="onglet === 'technique'">
          <label class="block w-64 text-xs font-semibold text-gray-600">
            Seuil de signification (FCFA)
            <input :value="formatMontant(saisie.seuilSignification)" :class="CHAMP" @change="saisie.seuilSignification = nombre($event.target.value)" />
          </label>

          <div>
            <p class="text-xs font-bold text-[#0d3b56]">Points relevés sur les comptes (slide 10) – constats de la Phase 4</p>
            <p class="text-xs text-gray-500">
              Retenus par défaut : sévérité Moyen ou Élevé. L'incidence est calculée depuis l'écriture rattachée ; les
              écritures des « ajustements passés » sont appliquées à la balance N avant le calcul des chiffres.
            </p>
            <p v-if="!referentiels.constats.length" class="mt-2 text-sm text-gray-400">Aucun constat en Phase 4.</p>
            <div v-for="c in referentiels.constats" :key="c.id" class="mt-2 space-y-2 rounded-lg border border-gray-100 p-3 text-[#2f5875]">
              <div class="flex flex-wrap items-center justify-between gap-2">
                <p class="text-xs font-bold text-[#0d3b56]">{{ c.cycleCode }} – {{ libelleCycle(c.cycleCode) }} · {{ c.severite }}</p>
                <select v-model="saisie.constats[c.id].retenu" class="rounded-lg border border-gray-200 px-2 py-1 text-xs">
                  <option :value="null">Par défaut ({{ retenuParDefaut(c) ? 'retenu' : 'non retenu' }})</option>
                  <option :value="true">Retenu</option>
                  <option :value="false">Non retenu</option>
                </select>
              </div>
              <p class="text-sm text-gray-700">{{ c.constat }}</p>
              <div class="grid grid-cols-12 gap-2">
                <input v-model="saisie.constats[c.id].titre" placeholder="Titre court (vide : texte du constat)" :class="[PETIT, 'col-span-4']" />
                <select v-model="saisie.constats[c.id].type" :class="[PETIT, 'col-span-3']">
                  <option value="">Type</option>
                  <option v-for="(t, id) in TYPES_POINT" :key="id" :value="id">{{ t.label }}</option>
                </select>
                <select v-model="saisie.constats[c.id].ecritureId" :class="[PETIT, 'col-span-3']">
                  <option :value="null">Sans écriture</option>
                  <option v-for="e in ecrituresCycle(c.cycleCode)" :key="e.id" :value="e.id">{{ e.libelle || 'Écriture sans libellé' }}</option>
                </select>
                <input
                  v-if="!saisie.constats[c.id].ecritureId"
                  :value="formatMontant(saisie.constats[c.id].incidence)"
                  placeholder="Incidence (FCFA)"
                  :class="[PETIT, 'col-span-2 text-right']"
                  @change="saisie.constats[c.id].incidence = nombre($event.target.value)"
                />
                <span v-else class="col-span-2 self-center text-right text-xs font-semibold">
                  {{ formatM(incidenceEcriture(saisie.constats[c.id].ecritureId), true) }} M
                </span>
              </div>
              <input v-model="saisie.constats[c.id].traitement" placeholder="Traitement retenu" :class="PETIT" />
            </div>
          </div>

          <div>
            <div class="flex items-center justify-between">
              <p class="text-xs font-bold text-[#0d3b56]">Points hors Phase 4</p>
              <button type="button" class="text-xs font-semibold text-[#2c6e8f] hover:underline" @click="ajouterPoint">+ Point</button>
            </div>
            <div v-for="(p, i) in saisie.pointsAjoutes" :key="p.id ?? i" class="mt-2 space-y-2 rounded-lg border border-dashed border-gray-200 p-3 text-[#2f5875]">
              <div class="grid grid-cols-12 gap-2">
                <select v-model="p.cycleCode" :class="[PETIT, 'col-span-3']">
                  <option :value="null">Sans cycle</option>
                  <option v-for="c in referentiels.cycles" :key="c.code" :value="c.code">{{ c.code }} – {{ c.libelle }}</option>
                </select>
                <input v-model="p.constat" placeholder="Constat" :class="[PETIT, 'col-span-6']" />
                <select v-model="p.type" :class="[PETIT, 'col-span-3']">
                  <option value="">Type</option>
                  <option v-for="(t, id) in TYPES_POINT" :key="id" :value="id">{{ t.label }}</option>
                </select>
              </div>
              <div class="grid grid-cols-12 gap-2">
                <select v-model="p.ecritureId" :class="[PETIT, 'col-span-4']">
                  <option :value="null">Sans écriture</option>
                  <option v-for="e in ecrituresCycle(p.cycleCode)" :key="e.id" :value="e.id">{{ e.libelle || 'Écriture sans libellé' }}</option>
                </select>
                <input
                  v-if="!p.ecritureId"
                  :value="formatMontant(p.incidence)"
                  placeholder="Incidence (FCFA)"
                  :class="[PETIT, 'col-span-2 text-right']"
                  @change="p.incidence = nombre($event.target.value)"
                />
                <input v-model="p.traitement" placeholder="Traitement retenu" :class="[PETIT, p.ecritureId ? 'col-span-7' : 'col-span-5']" />
                <button type="button" class="text-xs text-red-500 hover:underline" @click="saisie.pointsAjoutes.splice(i, 1)">Retirer</button>
              </div>
            </div>
          </div>

          <div>
            <div class="flex items-center justify-between">
              <p class="text-xs font-bold text-[#0d3b56]">Écritures (ajustements de la Phase 4 regroupés)</p>
              <button type="button" class="text-xs font-semibold text-[#2c6e8f] hover:underline" @click="ajouterEcriture">+ Écriture</button>
            </div>
            <p v-if="!referentiels.ajustements.length" class="mt-1 text-xs text-gray-400">Aucun ajustement en Phase 4.</p>
            <div v-for="(e, i) in saisie.ecritures" :key="e.id ?? i" class="mt-2 space-y-2 rounded-lg border border-gray-200 p-3 text-[#2f5875]">
              <div class="flex flex-wrap items-center gap-2">
                <select v-model="e.cycleCode" class="rounded-lg border border-gray-200 px-2 py-1.5 text-xs" @change="e.ajustementIds = []">
                  <option v-for="c in referentiels.cycles" :key="c.code" :value="c.code">{{ c.code }} – {{ c.libelle }}</option>
                </select>
                <input v-model="e.libelle" placeholder="Libellé de l'écriture" class="min-w-[220px] flex-1 rounded-lg border border-gray-200 px-3 py-1.5 text-sm" />
                <span
                  class="rounded-full px-2 py-0.5 text-[11px] font-bold"
                  :class="equilibre(e).ok && e.ajustementIds.length ? 'bg-[#eef6e6] text-[#5a8a2c]' : 'bg-red-50 text-red-600'"
                >
                  D {{ formatMontant(equilibre(e).debit) || 0 }} · C {{ formatMontant(equilibre(e).credit) || 0 }}
                  {{ equilibre(e).ok && e.ajustementIds.length ? '· équilibrée' : '· à équilibrer' }}
                </span>
                <button type="button" class="text-xs text-red-500 hover:underline" @click="retirerEcriture(i)">Retirer</button>
              </div>
              <label v-for="a in ajustementsDisponibles(e)" :key="a.id" class="flex items-center gap-2 text-xs text-gray-700">
                <input type="checkbox" :checked="e.ajustementIds.includes(a.id)" @change="basculerAjustement(e, a.id)" />
                <span class="w-20 font-mono">{{ a.compte }}</span>
                <span class="flex-1">{{ a.libelle }}</span>
                <span class="w-16 text-gray-500">{{ a.sens }}</span>
                <span class="w-28 text-right font-semibold">{{ formatMontant(a.montant) }}</span>
              </label>
            </div>
          </div>

          <div class="grid gap-4 md:grid-cols-3">
            <label class="block text-xs font-semibold text-gray-600">
              Social (un point par ligne)
              <textarea :value="lignes(saisie.social)" rows="4" :class="CHAMP" @change="saisie.social = versLignes($event.target.value)" />
            </label>
            <label class="block text-xs font-semibold text-gray-600">
              Fiscal
              <textarea :value="lignes(saisie.fiscal)" rows="4" :class="CHAMP" @change="saisie.fiscal = versLignes($event.target.value)" />
            </label>
            <label class="block text-xs font-semibold text-gray-600">
              À suivre en N+1
              <textarea :value="lignes(saisie.suiviN1)" rows="4" :class="CHAMP" @change="saisie.suiviN1 = versLignes($event.target.value)" />
            </label>
          </div>
          <div class="grid gap-4 md:grid-cols-3">
            <label class="block text-xs font-semibold text-gray-600">
              Lettre d'affirmation de la direction
              <select v-model="saisie.lettreAffirmation.statut" :class="CHAMP">
                <option value="">—</option>
                <option value="recue">Reçue</option>
                <option value="a_obtenir">À obtenir</option>
              </select>
            </label>
            <label v-if="saisie.lettreAffirmation.statut === 'recue'" class="block text-xs font-semibold text-gray-600">
              Reçue le
              <input v-model="saisie.lettreAffirmation.date" type="date" :class="CHAMP" />
            </label>
            <label class="block text-xs font-semibold text-gray-600">
              Lettre de recommandations au client
              <select v-model="saisie.lettreRecommandations" :class="CHAMP">
                <option value="">—</option>
                <option value="a_emettre">À émettre</option>
                <option value="sans_objet">Sans objet</option>
              </select>
            </label>
          </div>
        </template>

        <!-- 4. Administrative -->
        <template v-if="onglet === 'administrative'">
          <div class="grid gap-6 md:grid-cols-2">
            <div>
              <p class="text-xs font-bold text-[#0d3b56]">Temps (heures) et taux horaires (FCFA HT, non affichés)</p>
              <table class="mt-2 w-full text-xs">
                <thead class="text-gray-400">
                  <tr><th class="text-left font-semibold">Intervenant</th><th class="font-semibold">Budget</th><th class="font-semibold">Passé</th><th class="font-semibold">Taux</th></tr>
                </thead>
                <tbody>
                  <tr v-for="l in LIGNES_TEMPS" :key="l.cle">
                    <td class="py-1 pr-2 text-gray-700">{{ l.label }}</td>
                    <td v-for="champ in ['budget', 'passe', 'taux']" :key="champ" class="px-1 py-1">
                      <input
                        :value="formatMontant(saisie.temps[l.cle][champ])"
                        class="w-full rounded-lg border border-gray-200 px-2 py-1 text-right text-xs text-[#2f5875]"
                        @change="saisie.temps[l.cle][champ] = nombre($event.target.value)"
                      />
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>
            <div>
              <p class="text-xs font-bold text-[#0d3b56]">Honoraires (FCFA HT)</p>
              <div class="mt-2 grid grid-cols-3 gap-2">
                <label v-for="h in [['prevus', 'Prévus'], ['factures', 'Facturés'], ['encaisses', 'Encaissés']]" :key="h[0]" class="block text-xs text-gray-600">
                  {{ h[1] }}
                  <input
                    :value="formatMontant(saisie.honoraires[h[0]])"
                    class="mt-1 w-full rounded-lg border border-gray-200 px-2 py-1 text-right text-xs"
                    @change="saisie.honoraires[h[0]] = nombre($event.target.value)"
                  />
                </label>
              </div>
            </div>
          </div>
          <div class="grid gap-4 md:grid-cols-2">
            <label class="block text-xs font-semibold text-gray-600">
              Causes du dépassement (vide si aucun dépassement : « sans objet »)
              <input v-model="saisie.causesDepassement" :class="CHAMP" />
            </label>
            <label class="block text-xs font-semibold text-gray-600">
              Travaux hors lettre de mission à facturer
              <input v-model="saisie.horsLettre" :class="CHAMP" />
            </label>
          </div>
          <div class="grid gap-4 md:grid-cols-2">
            <div class="space-y-2">
              <p class="text-xs font-bold text-[#0d3b56]">Maintien de la mission</p>
              <select v-model="saisie.maintien.proposition" :class="CHAMP">
                <option value="">Proposition</option>
                <option v-for="p in PROPOSITIONS" :key="p.id" :value="p.id">{{ p.label }}</option>
              </select>
              <input v-model="saisie.maintien.lbcft" placeholder="Vigilance LBC-FT" :class="CHAMP" />
              <input v-model="saisie.maintien.independance" placeholder="Indépendance" :class="CHAMP" />
              <input v-model="saisie.maintien.comportement" placeholder="Comportement du client" :class="CHAMP" />
            </div>
            <div class="space-y-2">
              <p class="text-xs font-bold text-[#0d3b56]">Lettre de mission</p>
              <select v-model="saisie.lettreMission.decision" :class="CHAMP">
                <option value="">Décision</option>
                <option value="reconduire">À reconduire sans changement</option>
                <option value="reviser">À réviser</option>
              </select>
              <input v-if="saisie.lettreMission.decision === 'reviser'" v-model="saisie.lettreMission.revision" placeholder="Périmètre, honoraires, calendrier" :class="CHAMP" />
              <label class="block text-xs font-semibold text-gray-600">
                Date d'envoi de la nouvelle lettre
                <input v-model="saisie.lettreMission.dateEnvoi" type="date" :class="CHAMP" />
              </label>
            </div>
          </div>
        </template>
      </fieldset>
    </template>
  </div>
</template>
