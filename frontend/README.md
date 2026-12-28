# Frontend — Outlet Visit Manager

React 18 + Vite 5 + Tailwind CSS 3 single-page UI for BDMs (primary) and management (secondary).
Full project overview, API details and assumptions: root [README.md](../README.md).

> All data shown is simulated/anonymized assignment data. There is no login/RBAC; the top-bar BDM selector sets application context, not verified identity.

## Prerequisites

- Node.js **18+** and npm **9+** (verified on Node `v24.21.0`, npm `11.19.0`; lockfileVersion `3` in `package-lock.json`).

## Install

From `frontend/`:
```powershell
npm ci
```
Note: on Node 24 / npm 11, `npm ci` succeeds (exit 0) but prints non-blocking warnings: deprecated `eslint@9.39.5` transitive package, an `allowScripts` notice about `esbuild` postinstall, and 2 dev-chain `npm audit` advisories (1 moderate, 1 critical). Build and preview are unaffected; dependencies are intentionally pinned as tested.

## Environment variable (`VITE_API_BASE`)

Read in `src/api.js`:
```js
const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000';
```
- Default is `http://localhost:8000` (matches the standard backend run command on port `8000`).
- For `npm run dev`, `VITE_API_BASE` is read from the environment when the dev server starts.
- For `npm run build` + `npm run preview`, `VITE_API_BASE` is **inlined into `dist/` at build time** — set it **before** `npm run build`:

PowerShell:
```powershell
$env:VITE_API_BASE = 'http://127.0.0.1:8000'
npm run build
```
bash:
```bash
VITE_API_BASE=http://127.0.0.1:8000 npm run build
```
If unset at build time, the production bundle calls `http://localhost:8000`. (Avoid stale shell variables — clear with `Remove-Item Env:VITE_API_BASE` when returning to defaults.)

## Run modes and CORS ports (important)

The backend (`backend/app/main.py`) allows **only** these browser origins:
- `http://localhost:5173` and `http://127.0.0.1:5173` → use for **dev server**
- `http://localhost:4173` and `http://127.0.0.1:4173` → use for **production preview**

If port `5173` is occupied, Vite will otherwise auto-increment to `5174`, which is **not** CORS-allowed. Use `--strictPort` so it fails visibly instead of running on a CORS-blocked port.

### Development server (port 5173)
```powershell
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```
Open `http://127.0.0.1:5173` (or `http://localhost:5173`).

### Production build + preview (port 4173)
```powershell
npm run build
npm run preview -- --host 127.0.0.1 --port 4173 --strictPort
```
Open `http://127.0.0.1:4173`.

### Other npm scripts
- `npm run lint` — runs `eslint .` with ESLint 9 flat config (`eslint.config.js`). **Known status:** currently exits `1` with **21 findings** (16 `react/prop-types` missing prop-type declarations, 1 `no-unused-vars` for `dashboardLoading` in `App.jsx:117`, and 4 `react/no-unescaped-entities` apostrophes in JSX text at lines 566, 622, 850, 966). None affect runtime or the production build: `npm run build` runs `vite build` only (does **not** invoke ESLint) and exits `0`. Left unchanged in Phase 14 to avoid out-of-scope refactoring.
- `npm run preview` — serves `dist/` after `npm run build`.

Make sure the FastAPI backend is running (`http://localhost:8000/health` returns `status: ok` with imported counts) and CSV import has been run; otherwise the UI shows an error banner ("Cannot reach the backend server...") or 0 outlets/BDMs.

## UI structure (`src/`)

- `main.jsx` — mounts `<App />` into `#root` with `index.css` (Tailwind).
- `App.jsx` — single-page state-driven views (no React Router, so browser URL does not change between views and page reload returns to Management Overview):
  - Header navigation buttons: **Management Overview**, **BDM Dashboard**, **Outlet Explorer**, and global `#global-bdm` dropdown (`All BDMs` or `BDM001 — Name (Territory)` etc.).
  - **Management Overview** (default view): six metric cards, 12-row BDM performance table (click a row to open that BDM's dashboard), consolidated attention summary.
  - **BDM Dashboard**: assigned outlets, completed today (IST), in-progress, remaining assigned, outlets needing attention, *Today's activity* (`Continue visit` buttons), Quick actions (`Continue visit (<code>)`).
  - **Outlet Explorer**: search (`Search by outlet name or code`, 300 ms debounce), Town / Outlet type / Status / Priority dropdowns (note `<option>` values are keys, not display labels: town keys like `thanjavur`, outlet-type keys like `multi-yard` / `mobile specialist` / `general trade` / `premium reseller`, priority keys `declining` / `inactive` / `never_billed` / `active`, and `__BLANK__` for blank status — all sourced from `/outlets-meta/filters`), **Assigned to selected BDM** checkbox, **Clear** button, 25-row pagination.
  - **Outlet Profile**: Outlet details (credit terms verbatim, `Not recorded` fallback), Billing priority reason, **Record field visit** panel (`Start visit`, `Start visit (record check-in)`, `Save progress`, `Complete visit`), Monthly billing history, **Newly recorded field visits** (app visits with `[Done]`/`[Not done]`/`[N/A]` tags and `Continue` for in-progress), **Historical visits** (imported CSV history).
  - **Visit behavior details to know when testing:**
    - Unsaved checklist dropdowns default to `'not_applicable'` (`makeVisitForm`) and Save/Complete send all 5 template items.
    - Completing calls `window.confirm('Complete this visit? After completion it cannot be edited.')` — tests must accept or override `window.confirm` (automated tests do `window.confirm = () => true`).
    - Complete performs **no** client-side required-field pre-check; it sends the payload to the server and renders server `400` `detail.message` and `detail.errors` (`Validation failed` + list items like `main_issue is required to complete the visit`).
    - Duplicate-start `409` automatically loads the existing in-progress visit and shows an info message.
    - Completed visits render `This visit is completed and locked.` with all form inputs and Save/Complete buttons `disabled`.
    - There is **no audit-log panel** in the React UI; open `GET <API_BASE>/field-visits/<id>/audit` directly in a browser tab (or `/docs`).
- `api.js` — `fetch` wrapper with JSON parsing and error objects carrying `.status` and `.data` (FastAPI `detail`). Exports helpers for health, filters, prioritisation meta, outlets, billing, imported visits, field visits, BDM dashboard and management overview.
- `utils.js` — display formatters: `displayCreditDays` (verbatim `COD` / `0`, `Not recorded` for blank), `formatDate`, `formatDateTime` (`en-IN` locale), `formatDuration` (`—` when missing), currency formatting.

## Testing notes

There is no frontend unit-test runner configured (only Vite/ESLint scripts). The UI was verified end-to-end against the FastAPI API using the Python `unittest` backend suite (31 tests), HTTP API checks, and browser-driven checks on Chromium via OpenCode's browser tools (DOM assertions, form interactions, confirmation dialog handling, reload/resume, metric-card cross-checks against API responses, and console/network error inspection).
