// Phase 6 (note de synthèse interne, restitution client) : appels API et utilitaires partagés.

const apiUrl = import.meta.env.VITE_API_URL || `${window.location.protocol}//${window.location.hostname}:8000`

function authHeaders(json = true) {
  const headers = { Authorization: `Bearer ${localStorage.getItem('access_token')}` }
  if (json) headers['Content-Type'] = 'application/json'
  return headers
}

// Comme apiFetch (useCycleRevision), mais conserve le détail métier quand le backend renvoie
// { code, message, motifs } (régénération bloquée, soumission refusée par les contrôles...).
export async function api(path, { method = 'GET', body, form, params } = {}) {
  const query = params ? `?${new URLSearchParams(params)}` : ''
  let response
  try {
    response = await fetch(`${apiUrl}${path}${query}`, {
      method,
      headers: authHeaders(!form),
      body: form ?? (body === undefined ? undefined : JSON.stringify(body)),
    })
  } catch {
    throw Object.assign(new Error('Impossible de contacter le serveur.'), { status: 0 })
  }
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    const detail = data.detail
    let message = 'Une erreur est survenue.'
    let code = null
    let motifs = []
    if (typeof detail === 'string') message = detail
    else if (Array.isArray(detail)) message = detail.map((d) => d.msg).join(' · ') || 'Données invalides.'
    else if (detail && typeof detail === 'object') {
      message = detail.message ?? message
      code = detail.code ?? null
      motifs = detail.motifs ?? []
    }
    throw Object.assign(new Error(message), { status: response.status, code, motifs })
  }
  return data
}

// Téléchargement d'un fichier protégé par le jeton (les liens directs n'envoient pas l'en-tête).
export async function telecharger(path, nomParDefaut) {
  const response = await fetch(`${apiUrl}${path}`, { headers: authHeaders(false) })
  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    throw new Error(typeof data.detail === 'string' ? data.detail : 'Téléchargement impossible.')
  }
  const disposition = response.headers.get('Content-Disposition') ?? ''
  const nom = /filename="?([^"]+)"?/.exec(disposition)?.[1] ?? nomParDefaut
  const url = URL.createObjectURL(await response.blob())
  const lien = Object.assign(document.createElement('a'), { href: url, download: nom })
  document.body.appendChild(lien)
  lien.click()
  lien.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

// « 1 234 567,50 » / « -1234567.5 » -> nombre ; vide -> null.
export function parseMontant(valeur) {
  const texte = String(valeur ?? '').replace(/[\s  ]/g, '')
  if (!texte || texte === '-') return null
  const n = Number(texte.replace(',', '.'))
  return Number.isFinite(n) ? n : null
}

export function formatMontant(n) {
  if (n === null || n === undefined || n === '') return ''
  return Math.round(Number(n)).toLocaleString('fr-FR').replace(/ /g, ' ')
}

// Montant FCFA -> millions à une décimale, comme dans la note (« 1 185,0 ») : arrondi commercial
// (5 arrondi en s'éloignant de zéro), calculé en entiers pour éviter les erreurs des flottants.
export function formatM(n, signe = false) {
  if (n === null || n === undefined) return '—'
  const francs = Math.round(Math.abs(Number(n)))
  const x = (Math.sign(Number(n)) * Math.floor((francs + 50000) / 100000)) / 10 + 0 // + 0 : pas de « -0,0 »
  const texte = x.toLocaleString('fr-FR', { minimumFractionDigits: 1, maximumFractionDigits: 1 }).replace(/ /g, ' ')
  return signe && x > 0 ? `+${texte}` : texte
}

export function formatPct(v) {
  if (v === null || v === undefined) return 'n.s.'
  const x = Math.round(v * 1000) / 10
  return `${x > 0 ? '+' : ''}${x.toLocaleString('fr-FR', { minimumFractionDigits: 1, maximumFractionDigits: 1 })} %`
}

export const ORIGINES = {
  generation: { label: 'Génération', classes: 'bg-[#e6f0f7] text-[#2c6e8f]' },
  edition_onlyoffice: { label: 'Édition ONLYOFFICE', classes: 'bg-[#fbeee0] text-[#c9862c]' },
  circuit: { label: 'Circuit de validation', classes: 'bg-[#eef2f6] text-[#2f5875]' },
  approbation: { label: 'Approbation', classes: 'bg-[#eef6e6] text-[#5a8a2c]' },
}

export const STATUTS = {
  brouillon: { label: 'Brouillon', classes: 'bg-gray-100 text-gray-600' },
  preparee: { label: 'Préparée – en attente de revue', classes: 'bg-[#e6f0f7] text-[#2c6e8f]' },
  revue: { label: 'Revue – en attente d’approbation', classes: 'bg-[#fbeee0] text-[#c9862c]' },
  approuvee: { label: 'Approuvée', classes: 'bg-[#eef6e6] text-[#5a8a2c]' },
}

export const ETAPES_CIRCUIT = [
  { cle: 'preparee', label: 'Préparée', qui: 'Collaborateur affecté' },
  { cle: 'revue', label: 'Revue', qui: 'Manager de la mission' },
  { cle: 'approuvee', label: 'Approuvée', qui: 'Associé signataire' },
]

export const TYPES_POINT = {
  ajustement_passe: { label: 'Ajustement passé', classes: 'bg-[#eef6e6] text-[#5a8a2c]' },
  ajustement_non_passe: { label: 'Ajustement non passé', classes: 'bg-red-50 text-red-600' },
  point_attention: { label: "Point d'attention", classes: 'bg-[#fbeee0] text-[#c9862c]' },
  recommandation: { label: 'Recommandation', classes: 'bg-[#e6f0f7] text-[#2c6e8f]' },
}

export function nouvelId() {
  return Math.random().toString(16).slice(2) + Date.now().toString(16)
}
