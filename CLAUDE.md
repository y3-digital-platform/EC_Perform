# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository layout

This is a monorepo split into two top-level folders, developed independently:

- `frontend/` - Vue 3 + Vite SPA (all frontend commands run from inside this folder).
- `backend/` - FastAPI + MongoDB API (all backend commands run from inside this folder).

EC Perform is an internal tool for an audit/accounting firm (Y3 Audit & Conseils) to track clients
and audit missions. The UI and API responses are in French.

## Commands

Frontend, run from `frontend/`:

```sh
npm install       # install dependencies
npm run dev       # start Vite dev server with HMR (http://localhost:5173)
npm run build     # production build (output to dist/)
npm run preview   # preview the production build locally
```

There is no lint, test, or type-check script configured. No test framework is installed.

Backend, run from `backend/` with the venv active:

```sh
python app.py     # start the API via uvicorn with reload, on http://127.0.0.1:8000
```

There is no `requirements.txt`-install-only entrypoint beyond `pip install -r requirements.txt`, and
no lint config. MongoDB must be running locally (`mongodb://localhost:27017` by
default) before the API will serve anything beyond static errors - `/health` calls
`db.client.server_info()` and will fail loudly if Mongo isn't reachable.

Tests (pytest + FastAPI `TestClient`, against a real local Mongo): `python -m pytest tests`. They use
a dedicated `ec_perform_test` database, dropped around each test, and redirect uploads to a temp dir.
The venv in `backend/virtualenv` is a Linux venv: on this machine it runs from WSL (Ubuntu).

MongoDB on this machine runs inside WSL, not as the Windows service (Smart App Control blocks the
unsigned Windows `mongod.exe`). It is MongoDB 8.3.7 from the official tarball in
`~/.local/mongodb-linux-x86_64-ubuntu2404-8.3.7`, data in `~/mongo-data` (copied from the Windows
data dir on 2026-10-12), run by the user systemd unit `mongod.service` on 127.0.0.1:27017:
`systemctl --user status|restart mongod`, log in `~/mongo-data/mongod.log`.

One-off data scripts (run from `backend/` with the venv active):
- `init_db.py` - creates the database by inserting a placeholder doc into a `status` collection.
- `import_personnel.py` - bulk-upserts employees into the `employees` collection from
  `backend/app/data/registre_personnel.csv` (semicolon-delimited, columns `NOM;PRENOMS;GRADE;DEPARTEMENT;Mail`).
  Creates a unique index on `email`.
- `generate_passwords.py` - sets every employee's `password_hash` to the bcrypt hash of a single
  hardcoded default password. Intended as a one-time bootstrap after import, not for routine use.
- `create_indexes.py` - creates the Phase 4/5 indexes (also run automatically at API startup).

## Environment configuration

- `backend/.env` (gitignored): `MONGO_URI`, `MONGO_DB_NAME`, `JWT_SECRET_KEY`. `app/core/security.py`
  reads `JWT_SECRET_KEY` with `os.environ[...]` (not `.get`), so the process will hard-fail at import
  time if it's unset.
- `frontend/.env`: `VITE_API_URL` (defaults to `http://localhost:8000` in code if unset).

## Architecture

### Backend (`backend/app/`)

Layered FastAPI app - routers (controllers) → services (business logic) → Mongo, plus Pydantic
request models:

- `db/session.py` - module-level `pymongo.MongoClient` instance (`db`). No repository/DAO layer;
  services call `db.<collection>.find_one(...)` etc. directly.
- `core/security.py` - bcrypt password hashing and JWT creation/decoding (HS256, 8h expiry, `sub`
  claim = email).
- `core/deps.py` - the `get_current_employee` dependency, which decodes the bearer token, re-fetches
  the employee document from Mongo on every request (no in-memory session), and 401s if either the
  token or the lookup fails.
- `models/` - Pydantic request schemas, one module per domain (`auth.py`, `employee.py`, `client.py`,
  `mission.py`, `document.py`).
- `services/` - business logic and Mongo access, one module per domain (`employee_service.py`,
  `client_service.py`, `mission_service.py`, `document_service.py`, `balance_service.py`), plus
  `balance_engine.py` (pure functions, no FastAPI/Mongo dependency: parses balance `.xlsx` files and
  computes the intangibilité/cohérence/vraisemblance SYSCOHADA checks).
- `routers/` - one `APIRouter` per domain (`auth.py`, `employees.py`, `clients.py`, `missions.py`,
  `documents.py` - which also serves `/uploads/{mission_id}/{stored_name}`, `balances.py`), all
  included in `main.py`, which only builds the `FastAPI` app, wires CORS, and exposes `/health`.

Auth model: login issues a JWT keyed on email; the frontend stores the raw token and the employee
object in `localStorage` and sends `Authorization: Bearer <token>` on subsequent requests. There is
no refresh-token flow - the token simply expires after 8 hours and the user must log in again.

The `employees` collection (populated via `import_personnel.py`) is the only real data store in use;
routes for clients/missions seen in the frontend (`Clients.vue`, `Home.vue` stats) are still
frontend-only mock data with no corresponding backend collection or endpoints yet.

Phase 4 (révision par cycle) / Phase 5 (revue multi-niveaux), one document per mission × cycle:
- Collections: `cycle_revisions` (sections 4a-4f, `statut` = `4a`..`4f` | `revue_senior` |
  `revue_manager` | `revue_associe` | `cloture`, checklists, validations, `version` for optimistic
  locking), `review_points` (ref `C-12` via the `counters` collection, `roundCount`, `alerte` past 3
  returns), `working_papers` + `working_paper_versions` (PT per étape, modes `lien` / `integre`).
- `services/revision_referentiel.py` holds étapes, assertions and per-level checklists;
  `revision_service.py` (sections, lock, submission), `review_service.py` (validate / return / review
  points), `working_paper_service.py` (PT, journal, `.xlsx` export, linked-file import).
- Review rights come from the employee grade (`core/permissions.py`: `can_review`); a level may act on
  lower levels. Every write is re-checked server side (lock, rights, sequential levels).

Phase 6 (internal 13-slide "note de synthèse de fin de mission" + restitution client) - see
`docs/phase6/mapping_note_synthese.md` (it replaces the 90-slide report of `mapping_rapport.md`, kept for history):
- Collections: `rapports` (one per mission, `format` note_synthese: `statut` brouillon | preparee | revue | approuvee,
  `circuit` {preparee, revue, approuvee: {par, le}}, `historique` (rejections carry a mandatory comment), `versions[]`
  with origine generation | edition_onlyoffice | circuit | approbation and a GridFS `fileId` in bucket
  `rapport_fichiers`, `saisie` = `models/rapport.py:SaisieNote`, `session` = ONLYOFFICE co-editing session) and
  `restitutions` (never locked; `noteApprouvee` drives a warning). Both read-only towards Phases 1-5.
- Circuit rights (`rapport_service.py`): prepare/generate/edit = assigned collaborator, brouillon only; review = one of
  the mission's `managers`, not the preparer; approve = the associé designated in the saisie (`associeId`). Submission
  and approval are blocked while a "[" remains, the cascade doesn't sum to XI N - XI N-1, an engine control fails,
  the editor is open, or the saisie changed since the last generation.
- Figures come ONLY from `etats_financiers_service.get_etats_financiers` (same as the États financiers screen), with
  the lines of écritures attached to "ajustement passé" points applied to balance N (`ajustements=`).
- `services/rapport/`: `donnees.py` (only Mongo reader), `chiffres.py` (pure: aggregates, controls, cascade causes),
  `note.py` (fills `backend/templates/note_synthese.pptx` by shape NAME), `remplissage.py` (run/table primitives:
  red "[..]" runs become normal text), `pagination.py` (tables: tighten rows, then continuation slides; template
  tables are 8.5pt so never shrunk), `cascade.py` (native stacked-bar waterfall). The template is produced from
  `docs/phase6/Y3_EC_Note_de_synthese_modele_v1.pptx` (gitignored) by `python -m scripts.preparer_modele_note`.
- ONLYOFFICE Docs runs from the root `docker-compose.yml`; env vars in `backend/.env.example` / `.env.example`.
  `/onlyoffice/*` routes are server-to-server (signed token in URL + ONLYOFFICE JWT), not bearer-authenticated.
- Demo data (fictional SAVEDO SA): `python -m scripts.demo_savedo --email <employee> [--manager-email ..]
  [--associe-email ..]`; tests in `tests/test_note_synthese.py`. Old-format reports: `scripts/purger_anciens_rapports.py`
  (dry run unless `--confirmer`).

CORS (`main.py`) allows ports 5173/4173 on localhost and private-network IPs by default
(`CORS_ORIGIN_REGEX` in `.env` overrides it).

### Running for other machines on the LAN

- `demarrer.ps1` (root; `-SansOnlyoffice` skips Docker) starts Mongo (WSL), ONLYOFFICE, the API
  (uvicorn in WSL, no reload, `0.0.0.0`) and Vite, and rewrites `ONLYOFFICE_PUBLIC_URL` in
  `backend/.env` to the current IP (remote browsers must load the editor through that IP).
- The API is NOT exposed: `frontend/.env` sets `VITE_API_URL=/api` and Vite proxies `/api` to
  `127.0.0.1:8000` (`vite.config.js`). Reason: with WSL `mirrored` networking the API only answers on
  localhost (Hyper-V firewall blocks inbound, the Mobile Hotspot interface 192.168.137.1 isn't mirrored).
- `infra/ouvrir-pare-feu.ps1` (once, as admin) opens 5173 and 8080 to private ranges.
- WSL 2.7.11 on this machine crashes intermittently (`wslservice.exe` / `wsl.exe` 0xC00000FD, seen
  2026-11-05 and 2026-11-11); that kills the API and Mongo. Binding uvicorn on `::` and launching
  `wsl.exe` directly via `Start-Process` coincided with crashes.

### Frontend (`frontend/src/`)

- `router/index.js` - the only source of truth for auth gating. A global `beforeEach` guard checks
  `localStorage.getItem('access_token')` and redirects to `/login` when absent (or away from
  `/login` when present) - there's no Pinia/auth store; auth state is read straight from
  `localStorage` wherever it's needed (`AppShell.vue`, `Profile.vue`, `login.vue` all do this
  independently rather than through a shared composable).
- `layouts/AppShell.vue` - the shell (header + sidebar nav) wrapping all authenticated routes except
  `/profil`, which renders its own full-page header instead of going through `AppShell`.
- `views/` - route-level pages (`login.vue`, `Home.vue` dashboard, `Clients.vue`, `Profile.vue`).
  Views call `fetch` directly against `VITE_API_URL` inline (see `login.vue`, `Profile.vue`) - there
  is no shared API client/wrapper yet, so new endpoints currently mean copy-pasting the same
  `fetch`/`authHeaders()` pattern.
- `composables/useCycleRevision.js` - shared state for one cycle's Phase 4/5 screens (cached per
  `missionId:code`), sequential debounced autosave with optimistic locking, review actions, and an
  `apiFetch` helper. `useRevisionStep.js` wires a step screen to the selected cycle, which
  `MissionWorkspaceModal.vue` provides (`revisionNav`: `selectedCycle`, `goToStep`).
- `components/revision/` - Phase 4/5 building blocks (layout, cycle selector, validation stepper,
  review point card, PT block). The integrated spreadsheet is Jspreadsheet CE (MIT), lazy-loaded.
- Tailwind CSS 4 via `@tailwindcss/vite` - no separate `tailwind.config.js`; configuration is
  CSS-first (see `src/assets/main.css` / `base.css`).
- Plain JavaScript, not TypeScript. `jsconfig.json` declares the `@/*` → `./src/*` path alias for
  editor tooling, but `vite.config.js` does not register a matching `resolve.alias` - `@/` imports
  will not resolve at dev/build time until that's added; all current imports use relative paths.
- Entry point: `index.html` → `src/main.js` → mounts `App.vue` (just a `RouterView`) to `#app`.
