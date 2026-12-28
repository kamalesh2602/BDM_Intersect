# DEMO_SCRIPT.md — ~5-Minute Demo (Outlet Visit Manager)

Target length: **5:00 minutes** (six timed blocks). Uses **real rows from the supplied CSV files** — specifically outlet **`OA0415`** and BDM **`BDM006`** — and explicitly distinguishes **imported CSV history** from **newly recorded field visits**.

> Honesty ground rules for the presenter
> - Do **not** claim BDM selection proves identity, that audit logs prove physical presence in a shop, or that GPS verification exists.
> - Data in the CSVs is simulated/anonymized assignment data.
> - Absolute dashboard counts depend on what field visits already exist in the database you run against. **Read starting counts off the screen and emphasize deltas (+1 completed, −1 remaining for the assigned BDM).**

---

## Pre-demo preparation (do BEFORE recording — takes ~3 minutes)

1. **Choose which database to demo on:**
   - **Option 1 — Live workspace DB** (`backend/outlet_visit_manager.db`): start backend on port `8000` and frontend on port `5173` (or production preview on `4173`).
     - Verified starting state on this DB: `OA0415` has **0** `field_visits`, `BDM006` has **51** assigned outlets, **0** completed today by `BDM006` and **51** remaining (as of check); Management Overview has `completed_visits_today = 5`, `remaining_assigned_outlets = 818` (the gap vs `820 − 5` is cross-territory QA completions — a great talking point, or just read what is on screen).
     - Re-running after a completed take: `OA0415` will then already have 1 completed visit, and if you completed it as `BDM006` on today's IST date, BDM006's Completed today won't increase a second time for `OA0415` (remaining counts *distinct* assigned outlets completed). For repeatable takes, use Option 2.
   - **Option 2 — Fresh database via `OVM_DB_PATH` (cleanest for recording, recommended for a crisp first-run demo):**
     From `backend/` (with `.venv` active):
     ```powershell
     # PowerShell — create and import a dedicated demo DB in a temp path, then serve it on port 8000
     $env:OVM_DB_PATH = Join-Path $env:TEMP 'ovm_demo_fresh.db'
     if (Test-Path $env:OVM_DB_PATH) { Remove-Item $env:OVM_DB_PATH -Force }
     python scripts\import_csv.py --db-path $env:OVM_DB_PATH
     python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
     ```
     Keep `OVM_DB_PATH` set in that same terminal window when launching `uvicorn` (running both in the same window ensures `uvicorn` inherits it). Verify `http://127.0.0.1:8000/health` shows your demo DB path and `visits = 5904`.

2. **Start the frontend:**
   - Dev mode: from `frontend/`, `npm run dev -- --host 127.0.0.1 --port 5173 --strictPort` → open `http://127.0.0.1:5173`.
   - Or preview a production build built against port 8000: `$env:VITE_API_BASE='http://localhost:8000'; npm run build; npm run preview -- --host 127.0.0.1 --port 4173 --strictPort` → open `http://127.0.0.1:4173`.

3. **Pre-open two browser tabs for smooth transitions:**
   - Tab 1: the app (`http://127.0.0.1:5173` or `http://127.0.0.1:4173`), on **Management Overview**.
   - Tab 2 (for the 3:50–4:30 audit segment): a blank tab (or `http://127.0.0.1:8000/docs`). During the demo you will navigate a tab to `http://127.0.0.1:8000/field-visits/<ACTUAL_ID>/audit` where `<ACTUAL_ID>` is the numeric `id` created in your run — find it on the outlet's **Newly recorded field visits** card or via `http://127.0.0.1:8000/outlets/OA0415/field-visits`. (If you started on a fresh demo DB, this first visit will be **`id = 1`**, so the URL is `http://127.0.0.1:8000/field-visits/1/audit`.) **There is no audit-log panel inside the React UI — showing this JSON endpoint in the browser is intentional and honest.**

4. **Keep these exact paste-ready strings in a scratch notepad** so the 90-second visit segment fits comfortably:
   - Main issue / concern:
     `Owner Vijay R reports Multi-Yard footfall steady, but iPhone reorder slowing: units down vs Feb-Mar baseline; COD terms mean cash flow pressure at counter.`
   - Agreed action / support required:
     `BDM006 (Jegan R) to share model-wise combo scheme sheet by 30 Dec and schedule stock review visit on 2026-12-30; retailer to confirm 5-unit reorder after scheme review.`
   - Checklist notes (optional, only type item 0 & 1 if time permits; selecting dropdown values is faster):
     - Item 0 (`owner_available` — Met owner/decision maker and confirmed outlet status): select **`Completed`**, note `Met Vijay R at shop`.
     - Item 1 (`stock_review` — Reviewed stock movement across key product lines): select **`Not completed`** or **`Completed`** (suggested: **`Completed`**), note `6 remaining display/stock units checked`.
     - Item 2 (`sales_discussion`): select **`Completed`**.
     - Item 3 (`payment_followup` — Checked pending payment / account status, Multi-Yard wording): select **`Completed`** (or `Not completed` — either is valid as long as each dropdown is answered, and UI defaults them to `Not applicable` which also passes).
     - Item 4 (`next_action`): select **`Completed`**.

---

## `0:00–0:40` — Business problem and what the application does (40 s)

**Screen:** Management Overview (already open in Tab 1).

**Say:**
> "A company distributes iPhones across Tamil Nadu through 12 BDMs managing 820 retail outlets in the supplied master. The problem isn't that BDMs never visit — it's that manual logs can't be trusted. In the supplied three-month visit log of 5,904 rows, 13.7% have no duration, 38% have no remarks, and non-empty remarks repeat just 8 short phrases like 'shop closed' or 'owner not available'.
>
> This Outlet Visit Manager is **built for the BDM first**: it tells them which outlets in their territory need attention and why, gives them billing and visit context *before* walking in, and lets them record a structured visit with at most five checklist items, partial saves and resume. Management gets a secondary view of field activity. Two things to keep in mind throughout: all CSV data is simulated for this assignment, and there is no authentication — BDM selection is app context, not verified identity, and records are BDM-submitted, not independently verified."

---

## `0:40–1:30` — Management Overview and BDM performance (50 s)

**Actions on screen (in order):**
1. Point to the six headline cards on **Management Overview**: Total BDMs (`12`), Total assigned outlets (`820`), Completed visits today, In-progress visits, Remaining assigned outlets, Outlets requiring attention (`622`).
2. Scroll slightly to the 12-row **BDM performance table**. Point out a BDM row's columns (Assigned, Completed Today, Remaining, Attention).
3. Point out the territory-level note: 820 of 820 outlets are mapped to a responsible BDM (0 unmapped), and 622 outlets fall into Declining + Inactive + Never billed attention categories.

**Say:**
> "This landing view is the management overview. It separates today's app-recorded field visits from imported history. Three metric definitions matter here:
> - 'Today' is calculated on the **IST calendar day**, not UTC — for example `18:30 UTC` on Dec 27 is already Dec 28 in Chennai.
> - 'Completed today' counts completed app field visits by check-in time today; imported CSV rows from May–July never inflate it.
> - 'Remaining assigned outlets' subtracts only outlets completed by their **own assigned BDM** — a cross-territory visit still counts in Completed, but doesn't mark another BDM's assigned outlet as covered. That's why Completed plus Remaining don't always sum to 820.
>
> Attention equals 622 outlets: 94 Declining, 200 Inactive and 328 Never billed. Notice Never billed is separate from Inactive — 328 outlets have **zero billing rows** in the six-month CSV even though many are marked Active in the master, so missing records aren't treated as zero sales."

---

## `1:30–2:20` — Select BDM and explore assigned outlets (50 s)

**Actions on screen (in order):**
1. In the top bar `#global-bdm`, select **`BDM006 — Jegan R (Thanjavur)`**.
2. Click **`BDM Dashboard`** in the header nav. Point to BDM info (Jegan R, Thanjavur, joined `2023-09-06`), Assigned outlets (**51**), Completed today, Remaining assigned. Point to **Outlets needing attention** and **Today's activity** (mention `Continue visit` for in-progress items).
3. Click **`Outlet Explorer`** in the header nav. Check the **Assigned to selected BDM (BDM006)** checkbox → shows **`51 outlets`**.
4. Show quick filters briefly (clear checkbox or keep it — best: uncheck checkbox, click **Clear**):
   - Set Town to **`Thanjavur`** → shows **`51 outlets`** (raw `Tanjore` rows included).
   - Click **Clear**, then set Priority to **`Declining (94)`** → **`94 outlets`**.
5. In **Search** type **`OA0415`** (clear Priority first or search `OA0415` with Priority cleared — easiest sequence: click **Clear**, type **`OA0415`** in Search) → **`1 outlet`**.

**Say:**
> "Now I switch to the BDM's day. I select `BDM006` — Jegan R. In `bdms.csv` his exact row is `BDM006,Jegan R,Thanjavur,6432997261,2023-09-06`: territory Thanjavur, a ten-digit phone with no country code that we store raw rather than inventing formatting for, and join date already in ISO format.
>
> His dashboard shows his 51 assigned outlets. How do towns map to BDMs when the CSV has 40 raw town spellings like Tanjore, Madras, CBE and Nellai? We validated a town-alias-to-territory rule against historical visits — 87% to 99% of each BDM's historical visits land in their mapped town — and mapped all 820 outlets with zero unmapped.
>
> In Outlet Explorer I can filter by town, type, status and priority, or restrict strictly to outlets assigned to my BDM. Priority counts come straight from six months of billing, anchored to the latest two billing months in the file — June and July 2026 — not the current date."

---

## `2:20–3:50` — Open outlet, start visit, details + checklist, save, complete (90 s)

**Actions on screen (strict sequence — keep pace):**
1. **(0:00–0:20 of block → ~20 s) Profile & real CSV row:**
   - Click the **`OA0415`** row in Explorer results to open **Jeyam Electronics**.
   - Point quickly to **Outlet details**: Multi-Yard, Town `Thanjavur` (canonical; raw CSV town is `Tanjore`), owner `Vijay R`, phone `7180176798`, **Credit days (original value): `COD`**, status `ACTIVE` (normalized `active`), Coordinates: **`Not recorded`** (both Latitude and Longitude are blank in CSV!).
   - Point to **Billing priority**: **Declining** — reason mentions `average units -30.8% vs baseline 2026-02, 2026-03 (threshold -30%)`, while value change is only `-6.9%`.
   - Point to **Monthly billing history** (6 months `2026-02`..`2026-07`).
   - Point to **Newly recorded field visits** (`0 record(s)` on first run) vs **Historical visits** (`10 record(s)` imported) — just flag the two separate sections now; you'll show detail at 3:50.
2. **(0:20–0:32 → ~12 s) Start visit:**
   - Click **`Start visit`** (top-right of profile or panel) → click **`Start visit (record check-in)`**.
   - Point out `In progress` badge and `Visit started (check-in recorded at ...)` message — server timestamp, plus the disclaimer *"BDM-submitted visit record. This is not independently verified."*
3. **(0:32–0:58 → ~26 s) Fill details, checklist, Save progress:**
   - Paste the prepared **Main issue** string.
   - Paste the prepared **Agreed action** string.
   - In checklist, set `owner_available` → `completed` (and optionally type its note) and `stock_review` → `completed` (leave remaining dropdowns at their pre-selected values; explain they default to `not_applicable` in the UI and can be changed — e.g. set `payment_followup` to `not_applicable` explicitly to show COD discussion not applicable here, or leave as is).
   - Set **Payment collected** to `0` (or leave blank — `0` is clean and non-negative) and **Follow-up date** to `2026-12-30` (if demo is run on a date after `2026-12-30`, use a date ≥ today, e.g. tomorrow's date — always pick a date ≥ today's date).
   - Optional demonstration (only if ahead of schedule; skip on tight timing): set Payment to `-10` → `Complete visit` → server rejects with `payment_collected cannot be negative` → set back to `0`. *(Skip this optional 8-second detour if not comfortable with timing; it is not required in the demo script.)*
   - Click **`Save progress`** → **`Visit progress saved.`** appears; status stays `In progress`.
4. **(0:58–1:30 → ~32 s) Complete visit:**
   - Click **`Complete visit`**.
   - When browser confirm dialog appears (`Complete this visit? After completion it cannot be edited.`), click **OK** (if recording manually — in browser automation we override `window.confirm`).
   - Point out success message **`Visit completed. Duration: ... minute(s).`**, **`Completed`** badge, **`This visit is completed and locked.`**, greyed-out/disabled inputs and disabled Save/Complete buttons.
   - Mention that because `OA0415` is assigned to `BDM006` and completed by `BDM006` today, switching to **BDM Dashboard** (do click it here — 2 seconds) shows **Completed today +1** and **Remaining −1** for BDM006 (e.g., `1` completed and `50` remaining on first run with this visit). Then switch back to the profile or go straight to `3:50` history view.

**Say (paced across those actions):**
> "Here is our real CSV row from `outlets.csv`:
> `OA0415,Jeyam Electronics,Multi-Yard,Tanjore,Vijay R,7180176798,2019-08-15,COD,,,ACTIVE`
> Notice what the app does with that exact row: raw town `Tanjore` maps to canonical `Thanjavur`, so it's assigned to Jegan R; `COD` is shown verbatim as credit terms — we do not pretend COD equals 0 days or guess a numeric meaning; both latitude and longitude are empty in the CSV, so Coordinates honestly says 'Not recorded' instead of plotting a fake pin; phone `7180176798` and onboard date `2019-08-15` are kept as recorded.
>
> Billing-wise it's **Declining**: average units fell **30.8%** from baseline months February–March (`5` and `8` units) to the recent window June–July (`6` and `3` units), whereas billing value fell only **6.9%** because unit price mix differed. Comparing units and value separately explains *why* it needs a visit.
>
> I'll start the visit — check-in time comes from the server, not typed by me. Because it's a Multi-Yard outlet, the checklist has five items covering owner availability, stock movement, business performance, account status and next action — different templates apply to Mobile Specialist and Premium Reseller stores, and it never exceeds five. I'll paste the issue and agreed action, set payment and a follow-up date, and hit **Save progress**. Notice it's still 'In progress' — if I close this or get called away, I can resume it later from Today's activity, Quick actions, or the outlet's field-visit card; even a duplicate start attempt safely loads the existing open visit.
>
> Now **Complete visit**. The dialog warns it can't be edited afterward. On complete, the server checks the *merged* record — required issue, required agreed action, non-negative payment and order values, follow-up date not before check-in, and all five checklist items answered — and rejects invalid submissions without corrupting saved data. It succeeds: checkout time and duration are set by the server, and the visit locks — inputs and buttons are disabled. Reopening it or re-completing it via the API is rejected with `409`, and SQLite triggers block edits even from a direct SQL client. Back on BDM Dashboard, completed today is up by one and remaining down by one."

*(Tip if running behind schedule: skip reading the checklist wording aloud and keep the say-track to ~150 words in this block; the click sequence above fits in ~85 seconds with pre-pasted text.)*

---

## `3:50–4:30` — Visit history and audit trail (40 s)

**Actions on screen (in order):**
1. Back on `OA0415` **Outlet Profile** (click `Outlet Explorer` → `OA0415` row if you navigated to Dashboard):
   - Scroll to **Newly recorded field visits** — point to `1 record(s)` (or current count), `Completed` badge, main issue, agreed action, and checklist `[Done]` / `[Not done]` / `[N/A]` tags.
   - Scroll to **Historical visits** right below — point to `10 record(s)` (unchanged — completing a field visit did **not** overwrite imported history).
   - Point to two real imported rows in that table:
     - **`V00617`** — CSV raw line `V00617,BDM006,Jegan R,OA0415,Jeyam Electronics,27/07/2026,14:38,10,Order,shop closed`: date `27/07/2026` (`DD/MM/YYYY` in raw file) normalized and shown as `2026-07-27`, `10 min`, purpose `Order` — yet remarks say **`shop closed`**. Point out the contradiction: a manual log marked purpose "Order" with remark "shop closed" is exactly why management distrusts these records.
     - **`V02941`** — CSV raw line `V02941,BDM006,Jegan R,OA0415,Jeyam Electronics,19/06/2026,14:07,,Stock check,will order next week`: duration is blank in CSV → UI displays **`—`** rather than inventing minutes; remarks `will order next week`.
2. Switch to **Tab 2** (pre-opened browser tab) and navigate to the audit JSON URL for the visit you just completed:
   `http://127.0.0.1:8000/field-visits/<ACTUAL_ID>/audit` (on a fresh DB, `http://127.0.0.1:8000/field-visits/1/audit`; you can first open `http://127.0.0.1:8000/outlets/OA0415/field-visits` to copy the exact `id` if unsure).
3. Point to `source: "field_visits (application-recorded)"`, `note` (the disclaimer about not verified operator identity and separation from imported history), and the ordered `items` with `event_type`: `visit_started` → `details_updated` / `checklist_updated` → `visit_completed` (plus `transition_rejected` if you attempted any rejected edit). Mention you can also explore every endpoint via `http://127.0.0.1:8000/docs`.

**Say:**
> "On the outlet page, new field records and imported history stay in **two separate sections and two separate database tables**. Our new visit sits under 'Newly recorded field visits' with its structured issue, agreed action and checklist results. Below it, 'Historical visits' still shows all 10 imported rows — completing a visit never rewrites imported history.
>
> Look at two actual imported rows for this outlet. `V00617` has raw date `27/07/2026` which we parse to July 27, purpose 'Order', duration 10 minutes — and the remark is 'shop closed'. How do you record an order at a shop that's closed? And `V02941` has no duration at all — we show a dash rather than making one up. That contrast is the whole reason for structured field capture.
>
> Every new visit also has an append-only audit trail. There isn't a separate audit screen in the UI, so I'm opening the audit API directly in the browser — it's also in Swagger. It lists each lifecycle event with timestamp, field-level old and new values, and BDM context, and explicitly carries the caveat: these events record application activity and BDM context, **not** verified operator identity and **not** physical proof of being in the shop. The database makes the log append-only via triggers, and prevents updates, deletes, re-opening or BDM reassignment on completed visits."

---

## `4:30–5:00` — One deliberate omission and why (30 s)

**Screen:** Return to the app tab (Outlet Profile showing Coordinates `Not recorded` on `OA0415`, or Outlet Explorer).

**Say (one single omission — do not list extras):**
> "One feature we **deliberately excluded** is **GPS check-in and GPS-based visit verification** — there is no browser geolocation capture and no GPS field stored on a visit.
>
> We left it out for three concrete reasons grounded in this dataset and scope. First, 108 of the 820 outlets — including `OA0415` you just saw — have **no coordinates at all** in the master CSV. Second, even when coordinates exist, GPS cannot reliably distinguish two shops sharing a building or sitting meters apart on a high street; treating a coordinate match as 'verified' would create false confidence and undermine management trust rather than build it. Third, under a strict eight-hour budget we prioritized making the visit record itself reliable — server timestamps, structured checklists, atomic saves, audit trail and hard immutability — over a feature that sounds like verification without actually proving who was in the shop. If added later, GPS would only ever be optional supporting evidence with accuracy radius, never proof of visit."

---

## Quick reference — exact CSV lines quoted in this demo

`data/bdms.csv` (header + BDM006):
```csv
BDM Code,Name,Territory,Phone,Joined
BDM006,Jegan R,Thanjavur,6432997261,2023-09-06
```

`data/outlets.csv` (header + OA0415):
```csv
Outlet Code,Outlet Name,Type,Town,Owner Name,Phone,Onboarded,Credit Days,Latitude,Longitude,Status
OA0415,Jeyam Electronics,Multi-Yard,Tanjore,Vijay R,7180176798,2019-08-15,COD,,,ACTIVE
```

`data/billing-monthly.csv` (all 6 rows for OA0415):
```csv
Outlet Code,Month,Units,Value
OA0415,2026-02,5,310000
OA0415,2026-03,8,544000
OA0415,2026-04,6,372000
OA0415,2026-05,5,645000
OA0415,2026-06,6,408000
OA0415,2026-07,3,387000
```
(Note: Declining % is computed on **average units/value of the 2 baseline months vs the 2 comparison months** — avg units `(5+8)/2 = 6.5` vs `(6+3)/2 = 4.5` → `(4.5 − 6.5) / 6.5 = -30.77%` → **`-30.8%`**; avg value `(310000+544000)/2 = 427000` vs `(408000+387000)/2 = 397500` → **`-6.9%`**. That is why units is the `-30.8%` driver even though July value `387000` vs May `645000` looks bigger — the rule compares non-overlapping baseline/comparison 2-month averages.)

`data/visit-log.csv` (header + V00617 and V02941):
```csv
Visit ID,BDM Code,BDM Name,Outlet Code,Outlet Name,Visit Date,Check In,Duration (mins),Purpose,Remarks
V00617,BDM006,Jegan R,OA0415,Jeyam Electronics,27/07/2026,14:38,10,Order,shop closed
V02941,BDM006,Jegan R,OA0415,Jeyam Electronics,19/06/2026,14:07,,Stock check,will order next week
```
