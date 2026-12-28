# DATA_ANALYSIS.md — Phase 1 (Dataset Inspection)

**Scope:** Inspection only. No source CSV files were modified. No application code was created.

**Files inspected (from `data/`):**
- `bdms.csv` (608 bytes)
- `outlets.csv` (89,171 bytes)
- `billing-monthly.csv` (54,405 bytes)
- `visit-log.csv` (532,171 bytes)

---

## 1. Dataset Overview

| File | Rows | Columns | Primary key (observed) | Notes |
|---|---:|---:|---|---|
| `bdms.csv` | 12 | 5 | `BDM Code` (12 unique) | One row per BDM; territories are 12 distinct city/region names. |
| `outlets.csv` | 820 | 11 | `Outlet Code` (820 unique) | Master outlet list. 820 rows vs “~800 outlets” mentioned in AGENTS (observed difference, not reconciled). |
| `billing-monthly.csv` | 2,142 | 4 | (`Outlet Code`, `Month`) composite appears unique | 6 months of billing for 492 unique outlets. |
| `visit-log.csv` | 5,904 | 10 | `Visit ID` (5,904 unique) | 3 months of visit history (May–Jul 2026 by parsed dates). |

### 1.1 Columns and Observed Data Types

Types below are **inferred from values** (CSV has no schema). “Mixed” means multiple formats/semantics observed.

#### `bdms.csv`
| Column | Inferred type | Non-null | Unique | Missing | Example values |
|---|---|---:|---:|---:|---|
| BDM Code | string (ID) | 12 | 12 | 0 | `BDM001`, `BDM002` |
| Name | string | 12 | 12 | 0 | `Sundar R`, `Prakash M` |
| Territory | string (category) | 12 | 12 | 0 | `Chennai`, `Madurai` |
| Phone | string/number (mixed quality) | 11 | 11 | 1 | `6302394524`, `62215-26210`, `0` |
| Joined | date (ISO) | 12 | 12 | 0 | `2024-03-08` |

#### `outlets.csv`
| Column | Inferred type | Non-null | Unique | Missing | Example values |
|---|---|---:|---:|---:|---|
| Outlet Code | string (ID) | 820 | 820 | 0 | `OA0001` |
| Outlet Name | string | 811 | 358 | 9 | `Bharath Traders`, (blank) |
| Type | string (category) | 820 | 4 | 0 | `General Trade`, `Mobile Specialist` |
| Town | string (category, inconsistent casing/aliases) | 820 | 40 raw values | 0 | `Madras`, `CBE`, `Tiruchirappalli` |
| Owner Name | string | 820 | 199 | 0 | `Rajesh Babu` |
| Phone | string (mixed formats) | 763 | 720 | 57 | `+91 88889 93434`, `0` |
| Onboarded | date (mixed formats) | 820 | 745 | 0 | `22/12/2024`, `2020-11-17`, `22-Jul-21` |
| Credit Days | string/number (mixed semantics) | 712 | 6 raw values | 108 | `0`, `COD`, `30 days`, `15`, `30`, `45` |
| Latitude | decimal (string) | 712 | 692 | 108 | `10.795153` |
| Longitude | decimal (string) | 712 | 690 | 108 | `79.1015` |
| Status | string (category, inconsistent casing) | 743 | 7 raw values | 77 | `Active`, `ACTIVE`, `dormant`, blank |

#### `billing-monthly.csv`
| Column | Inferred type | Non-null | Unique | Missing | Example values |
|---|---|---:|---:|---:|---|
| Outlet Code | string (FK) | 2,142 | 492 | 0 | `OA0001` |
| Month | month string (`YYYY-MM`) | 2,142 | 6 | 0 | `2026-02` … `2026-07` |
| Units | integer (string) | 2,142 | 70 | 0 | `1`, `21`, `0` |
| Value | integer/amount (string) | 2,142 | 257 | 0 | `62000`, `0` |

#### `visit-log.csv`
| Column | Inferred type | Non-null | Unique | Missing | Example values |
|---|---|---:|---:|---:|---|
| Visit ID | string (ID) | 5,904 | 5,904 | 0 | `V00001` |
| BDM Code | string (FK) | 5,904 | 12 | 0 | `BDM012` |
| BDM Name | string | 5,904 | 12 | 0 | `Yuvaraj S` |
| Outlet Code | string (FK) | 5,904 | 819 | 0 | `OA0152` |
| Outlet Name | string (denormalized) | 5,673 | 357 | 231 | blank / `Meenakshi Gadgets` |
| Visit Date | date (mixed formats) | 5,904 | 183 | 0 | `05/05/2026`, `2026-07-04` |
| Check In | time (`HH:MM`) | 5,890 | 491 | 14 | `10:31` |
| Duration (mins) | integer (string) | 5,093 | 9 | 811 | `5`,`10`,`15`,`20`,`25`,`30`,`35`,`40`,`45` |
| Purpose | string (category, inconsistent labels) | 5,370 | 9 raw values | 534 | `Routine visit`, `routine`, `Follow up`, `followup`, blank |
| Remarks | string (free text, limited set observed) | 3,642 | 8 observed values | 2,262 | `owner not available`, `shop closed` |

---

## 2. Data Quality Issues (Verified)

### 2.1 Missing / Blank Values
- **bdms.csv:** `Phone` missing 1 (BDM004 / Ashok Kumar). Also BDM003 has phone value `0` and BDM008 has formatted phone `62215-26210` (quality issue, not blank).
- **outlets.csv:** `Outlet Name` 9, `Phone` 57, `Credit Days` 108, `Latitude` 108, `Longitude` 108, `Status` 77. (All lat/long missing are paired: 108 rows missing both.)
- **billing-monthly.csv:** No missing values in any column.
- **visit-log.csv:** `Outlet Name` 231, `Check In` 14, `Duration (mins)` 811, `Purpose` 534, `Remarks` 2,262.

### 2.2 Duplicate / Identity Issues
- **No duplicate row (exact full-row) found** in any of the 4 files.
- **No duplicate IDs found:** `BDM Code` (12 unique/12), `Outlet Code` (820/820), `Visit ID` (5,904/5,904).
- **No duplicate billing key** (`Outlet Code` + `Month`) found.
- **No exact potential duplicate visits** found by (`BDM Code`, `Outlet Code`, `Visit Date`, `Check In`) key.
- **Outlet name duplicates (not IDs):** 358 unique names for 811 non-blank outlet rows; many names repeat (e.g., `Jeyam Digital` appears 7 times, `Selvam Electronics` 6 times). 9 outlets have blank names. This is a naming/quality issue, not an ID collision.
- **Possible duplicate business entities (needs human confirmation):** 18 outlet rows share same normalized `name+town+owner` combo (examples: `Modern Communications, Tirunelveli, Manoj R` x2; `Mobile World Infotech, Vellore, Arun Kumar` x2). 13 share same `owner+normalized phone` (including some with phone `0`). These may be branches/duplicates; **cannot be concluded from data alone**.

### 2.3 Inconsistent Date Formats
- **bdms `Joined`:** consistent `YYYY-MM-DD` (12/12 parsed).
- **outlets `Onboarded`:** mixed formats — `DD/MM/YYYY` (423), `YYYY-MM-DD` (215), and unparsed `DD-Mon-YY` style (182; e.g., `22-Jul-21`, `14-Mar-20`). All rows have a value, but 182 require format-aware parsing.
- **billing `Month`:** consistent `YYYY-MM` (2,142/2,142).
- **visits `Visit Date`:** mixed — `DD/MM/YYYY` (4,155) and `YYYY-MM-DD` (1,749). Both parseable, but parser must handle both.
- **visits `Check In`:** consistent `HH:MM` 24-hour (5,890 parsed); 14 missing.

### 2.4 Inconsistent Categorical / Value Formats
- **Outlet Status (raw):** `Active` (259), `ACTIVE` (85), `active` (77), `Inactive` (73), `Dormant` (86), `dormant` (84), `Hold` (79), blank (77). Same statuses appear in multiple casings.
- **Credit Days (raw):** `0` (99), `COD` (103), `15` (88), `30` (208), `30 days` (105), `45` (109), blank (108). `COD`, `0`, and blank are semantically ambiguous without business confirmation.
- **Town (raw):** 40 distinct raw values for 12 logical territories due to casing and aliases (e.g., `Chennai/Madras/chennai/CHENNAI`, `Coimbatore/CBE/Cbe/COIMBATORE/coimbatore`, `Trichy/Tiruchirappalli/TRICHY/trichy`, `Madurai/Mdu/MADURAI/madurai`, `Tirunelveli/Nellai/TIRUNELVELI`, `Thanjavur/Tanjore/THANJAVUR`).
- **Visit Purpose (raw):** mixed casing/labels — `Routine visit` (845) vs `routine` (553); `Follow up` (568) vs `followup` (584); also `Collection`, `New onboarding`, `Order`, `Complaint`, `Stock check`, blank (534).
- **Phone formats:** mixed (`+91 ...`, plain 10-digit, formatted like `62215-26210`, `0` placeholders, some 12-digit with `91` prefix). 32 outlet phones have odd digit counts (including 24 with value `0`).

### 2.5 Visit Log Quality Issues
- **Duration missing:** 811 / 5,904 (13.7%). Present values are only in 5-minute buckets (5..45, min 5, max 45, avg 19.34). No zeros/negatives/non-numeric observed.
- **Remarks missing:** 2,262 / 5,904 (38.3%). When present, remarks are very short/repetitive (only 8 distinct values observed: `owner not available`, `discussed scheme`, `will order next week`, `shop closed`, `display not as per norms`, `stock displayed`, `asked for better margin`, `collection pending`). This limits evidence of detailed discussion.
- **Check-in missing:** 14 rows.
- **Purpose missing:** 534 rows.
- **Outlet Name missing in visit rows:** 231 rows (but Outlet Code is present).
- **Outlet Name mismatch (visit vs outlet master):** 176 visit rows have an outlet name that does not match the master name for the same `Outlet Code`; all observed mismatch examples are blank visit outlet names (name missing, not a conflicting name). No conflicting non-blank name mismatch was observed in the sampled check.

---

## 3. Relationship Findings (Verified)

### 3.1 Cross-File Reference Integrity
- **Billing -> Outlets:** all 2,142 billing rows reference `Outlet Code` values that exist in `outlets.csv` (unknown outlet refs: 0).
- **Visits -> Outlets:** all 5,904 visit rows reference existing outlet codes (unknown: 0).
- **Visits -> BDMs:** all 5,904 visit rows reference existing BDM codes (unknown: 0).
- **BDM name consistency in visits:** 0 mismatches vs `bdms.csv`.
- **Outlet coverage:** 819/820 master outlets appear in visit log; 492/820 appear in billing. 1 outlet never visited: `OA0807` (Muthu Digital - Branch, COIMBATORE, dormant, no credit/latlong). 0 visited outlets missing from master.

### 3.2 Territory-to-Outlet Mapping (Important)

**Verified facts:**
- BDMs have a single `Territory` value (12 territories). Outlets have `Town` (40 raw variants). Territory names all exist as town names in some form, but towns also include aliases not equal to territory strings.
- After **normalizing common aliases/casing** (e.g., Madras->Chennai, CBE/Cbe->Coimbatore, Tiruchirappalli->Trichy, Mdu->Madurai, Nellai->Tirunelveli, Tanjore->Thanjavur, Tiruppur->Tirupur), normalized town counts are: Coimbatore 85, Madurai 67, Trichy 53, Tirunelveli 46, Karur 45, Erode 44, Salem 42, Vellore 41, Dindigul 40, Chennai 35, Tirupur 33, Thanjavur 29 (total 560 of 820? note: this count uses a manual normalization map built from observed values; see unresolved questions).

**Visit evidence (normalized town vs BDM territory):**
- BDMs visited outlets in their own normalized territory town for the majority of visits, **but not exclusively**.
- Visits to outlets outside the BDM's normalized territory town (by visit rows): BDM001 Chennai 137/481, BDM004 Tirupur 194/500, BDM007 Dindigul 55/435, BDM011 Erode 53/543, BDM012 Salem 29/533, BDM008 Coimbatore 26/484, BDM010 Tirunelveli 26/510, BDM009 Trichy 29/491, BDM003 Karur 16/489, BDM002 Madurai 15/511, BDM006 Thanjavur 4/460, BDM005 Vellore 2/467.
- Cross-territory examples from visit data: BDM001 (Chennai territory) visited `madurai` (13) and `dindigul` (13) outlets; BDM004 (Tirupur) visited many `Tiruppur` entries (same logical town alias) but also `TIRUNELVELI`, `DINDIGUL`, `VELLORE`, `Chennai` (1-2 each); BDM012 (Salem) mostly Salem variants but also some Coimbatore/Chennai-coded town rows.

**Conclusion (verified):** Territory and outlet town are related but **not a clean 1:1 enforced mapping in the data**. Some “outside territory” counts are caused by town alias normalization issues (e.g., Tiruppur/Tirupur) and some appear to be real cross-territory visits. **Do not auto-assign outlets to BDMs by town string alone without an explicit, validated rule.**

---

## 4. Business Insights (Observed from Data)

### 4.1 Billing Coverage & Trend Signals
- **Billing period:** 2026-02 to 2026-07 (6 months, consistent `YYYY-MM`).
- **Coverage:** 492 outlets have billing records; 328 master outlets have no billing records. Outlets with no billing records span all statuses (Active 109, active 30, ACTIVE 29, Dormant 43, dormant 34, Hold 29, Inactive 25, blank 29) — so “no billing record” is not equivalent to “inactive status”.
- **Monthly totals (all billing rows):** units/value decline then partially recover (Feb 4,171 / ₹352,684,000; Mar 3,794 / ₹334,998,000; Apr 4,155 / ₹358,577,000; May 3,605 / ₹309,856,000; Jun 3,540 / ₹311,511,000; Jul 3,696 / ₹332,743,000). Row counts also drop (466 -> 285), which may reflect fewer billed outlets reported, not necessarily only lower sales — **needs interpretation caution**.
- **Per-outlet patterns (simple half-to-half value comparison, among outlets with >=2 months):** 72 declining, 144 growing, 196 flat, 80 insufficient history (only 1 month). 0 outlets had all-zero units+value across all their billing rows; 41 individual billing rows had zero units and zero value.
- **No negative units/values** observed.

### 4.2 Visit Coverage & Activity
- **Visit period (parsed):** 2026-05-01 to 2026-07-31 (3 months). Visits per month: 2026-05 = 1,987, 2026-06 = 1,960, 2026-07 = 1,957 (even distribution).
- **Visits per BDM:** fairly balanced (435 to 543). BDM011 highest (543), BDM007 lowest (435).
- **Outlet visit coverage:** 819 unique outlets visited out of 820 master outlets. Only `OA0807` not visited.
- **Visit content quality signal:** 38.3% remarks missing and only 8 distinct remark texts total; durations are bucketed; 13.7% durations missing. This supports the problem statement that logs may not capture meaningful discussion detail reliably.

### 4.3 Outlet Master Profile
- Types: General Trade 444, Mobile Specialist 222, Premium Reseller 111, Multi-Yard 43.
- Geo coordinates present for 712/820; missing for 108. No out-of-Tamil-Nadu-range coordinates detected among present values.
- Credit terms need normalization (`COD`/`0`/blank/`30 days`/numeric).

---

## 5. Unresolved Questions (Need Confirmation / Safe Assumptions)

1. **Territory-to-outlet assignment rule:** Should outlet assignment be based on normalized town == BDM territory, or on visit-log evidence, or a master mapping? Current data shows cross-territory visits and alias mismatches.
2. **Meaning of `Credit Days` values:** Are `0`, `COD`, and blank equivalent? Is `30 days` the same as `30`? (Can be normalized technically, but business meaning should be confirmed.)
3. **Outlet status semantics:** How should blank status be treated? Are `Active/ACTIVE/active` the same? Are `Dormant` and `Inactive` different operational states?
4. **“No billing record” vs “zero billing”:** No-billing outlets (328) include many marked Active. Should they be treated as “no billing data”, not “inactive/zero sales”?
5. **Town alias canonicalization:** Confirm mapping (Madras->Chennai, Cbe/CBE->Coimbatore, Tiruchirappalli->Trichy, Mdu->Madurai, Nellai->Tirunelveli, Tanjore->Thanjavur, Tiruppur->Tirupur). Any others?
6. **Duplicate/suspect outlet entities:** 18 name+town+owner duplicates and 13 owner+phone duplicates — are these real branches or data duplicates? (No action taken.)
7. **820 outlets vs “~800”:** Is 820 the expected full master?
8. **Visit dates/months in 2026:** Dates are in the future relative to some systems but are internally consistent (May-Jul 2026). Treat as given data timestamps.
9. **Blank outlet names (9) and blank visit outlet names (231 rows):** Should UI fall back to Outlet Code?
10. **Purpose normalization:** Should `routine`/`Routine visit` and `followup`/`Follow up` be merged for reporting?

---

## 6. Recommendations for Application Design (Based on Findings)

1. **Data import must be defensive and repeatable.**
   - Build a repeatable import script for all 4 CSVs; do not mutate source CSVs.
   - Parse dates with explicit multi-format support (`YYYY-MM-DD`, `DD/MM/YYYY`, `DD-Mon-YY` for onboarded; mixed visit dates).
   - Trim whitespace, preserve raw values where useful, and store normalized fields separately (e.g., `status_raw`, `status_normalized`).

2. **Normalize carefully, preserve originals.**
   - Normalize status casing, purpose labels, town aliases, and credit-days tokens (`COD`/`0`/blank/`30 days`) into canonical fields; keep raw values for audit.
   - Do not drop rows with missing phone/latlong/remarks/duration/status/credit days.

3. **Use stable IDs and reference validation.**
   - Use `BDM Code`, `Outlet Code`, `Visit ID` as keys after validation. All cross-references currently validate cleanly.
   - For new visits, generate unique IDs (do not collide with `V00001`–`V05904` pattern/existing IDs) and prevent duplicate submissions.

4. **Handle the territory mapping explicitly.**
   - Do not assume town string == territory. Provide a transparent mapping layer (configurable normalization map) and surface “unassigned/outside-territory” cases.
   - For MVP, a pragmatic option is to precompute a BDM-to-outlet assignment using validated normalized town mapping, but flag/allow viewing outlets outside assignment; confirm rule.

5. **Billing insights must distinguish missing vs zero.**
   - “No billing records” (328 outlets) must be labeled as no data / never billed in observed period, not zero sales.
   - Zero-value rows (41) are actual records and should be shown as zero.
   - Show month-by-month units and value; use a clear, documented window for “declining/inactive” labels.

6. **Visit workflow should tolerate incomplete historical data.**
   - Historical visits have missing duration/check-in/purpose/remarks and repetitive remarks; UI must display them gracefully.
   - New visit form should require only what is needed (selected outlet, BDM, check-in/time, purpose/outcome) and allow “owner unavailable / shop closed” without forcing fake discussion details.

7. **Prioritisation for BDM UX (simple, explainable).**
   - Prioritize outlets with declining recent billing, no recent billing record in period, never visited/long gap (use visit history), and active-status but missing billing — but label reasons clearly.

8. **Do not silently discard suspicious records.**
   - Keep duplicate-name candidates, missing-name outlets, odd phone values, and cross-territory visits visible in logs/admin or import report.

---

## Verification Notes
- Analysis performed by parsing the full CSVs with Python (`csv` module) in read-only mode.
- Counts above are based on the complete files (not samples), except where examples are explicitly shown.
- No assumptions were made about business meaning of `COD/0/blank`, dormant vs inactive, or territory assignment beyond observed data.