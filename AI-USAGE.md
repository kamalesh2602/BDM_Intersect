# AI Tool Disclosure

This project was developed with an AI coding agent working directly in the developer's local repository. The developer supplied the product direction, phase-by-phase requirements, acceptance criteria, and reviews. AI-generated changes were tested through automated tests, API checks, browser-based verification, and database integrity checks.

This disclosure distinguishes AI implementation work from developer decisions and records concrete AI mistakes that were caught and corrected.

## 1. AI tools used

| Tool | Model / runtime identifier | Use |
|---|---|---|
| **OpenCode** (AI coding agent harness) | **Big Pickle** (`providerID: opencode`, `modelID: big-pickle`) | Primary development agent across Phases 1–15. Used for repository inspection, data profiling, backend and frontend implementation, tests, verification scripts, launcher, and documentation. |

OpenCode ran locally on the developer's Windows machine in the project repository. It used file read/write/edit/search tools, PowerShell, Python, and Chromium browser tools.

**Not used:** separate ChatGPT, Claude, or Cursor accounts; external AI code-generation SaaS; or AI forecasting/ML models inside the application. `Agents.md` was the developer/assignment-authored product brief read by the agent.

## 2. What AI assisted with

- **Dataset analysis:** Profiled the four CSV files, including row counts, blanks, duplicate keys, date formats, credit-term variants, status casing, and town/territory overlap. Drafted `DATA_ANALYSIS.md`.
- **Backend and data import:** Implemented the SQLite schema and connection setup, tolerant data parsers, repeatable CSV import/upserts, import logging, FastAPI endpoints, dashboard aggregation, and outlet prioritisation.
- **Frontend and visit workflow:** Built the React/Tailwind interface, including Management Overview, BDM Dashboard, Outlet Explorer, Outlet Profile, filters, pagination, and the field-visit workflow.
- **Visit integrity (Phase 13):** Implemented partial saves, completion validation, audit logging, database triggers, concurrency protections, immutable completed visits, and related tests. Updated the UI to resume existing visits and display validation and locked-completion states.
- **Acceptance and regression (Phase 14):** Created and ran clean-environment setup checks, a 66-check HTTP regression suite, Chromium browser checks, and SQLite backup/restore verification. Drafted project documentation.
- **Launcher (Phase 15):** Implemented `run.ps1` for prerequisite checks, dependency setup, first-run CSV import, backend/frontend startup, readiness checks, browser launch, occupied-port protection, and process cleanup. Updated Quick Start documentation and verified clean-machine startup in isolated copies.

## 3. Developer decisions and AI-proposed choices

### Developer-specified decisions

The developer and assignment brief specified the product direction, technology stack, scope, exclusions, and phase acceptance requirements. These included:

- A BDM-first workflow designed around field visits, with a short outlet-specific checklist and minimal typing.
- React, Vite, Tailwind CSS, Python FastAPI, and SQLite.
- No complex authentication/RBAC, employee tracking, AI sales forecasting, route optimisation, WhatsApp integration, push notifications, payment gateway, advanced BI, or complicated offline sync.
- No modification of source CSVs or silent overwriting of imported historical visits.
- Preserve existing QA records and historical data; do not reset the live database.
- Reject updates, repeat completion, and reopening after completion with `409`; enforce integrity in both application logic and the database, with an audit trail.
- Verify the existing application in isolated environments without adding unrelated features or refactoring working architecture.

### Technical choices proposed by AI and retained after review

- **Python standard library:** Used `sqlite3`, `csv`, and `unittest` rather than Pandas and SQLAlchemy to keep dependencies and runtime complexity low.
- **Separate visit storage:** New field visits are stored separately from imported historical visits to reduce the risk of modifying historical records.
- **Territory mapping:** Explicit town aliases were derived by comparing outlet towns with historical visit data. Ambiguities were documented rather than hidden.
- **Raw and normalized values:** Raw source values are retained alongside normalized fields. Credit terms such as `COD`, `0`, and blanks are not silently treated as equivalent.
- **Billing prioritisation:** The rules use the available dataset months and explicit precedence (`never_billed`, `inactive`, `declining`, `active`). Missing months are not treated as zero, and the UI exposes reasons for priority classifications.

## 4. Verification performed

### Backend tests

Command, run from `backend/`:

```bash
python -m unittest discover -s tests
```

**Result:** 31 tests passed (`OK`, exit code 0), including tests for IST date boundaries, management metrics, town aliases, visit lifecycle, partial saves, concurrency, audit logging, SQL immutability, migration behavior, and separation of imported history.

### Clean-environment and API checks

In an isolated clean copy, the agent verified:

- Fresh Python virtual environment and dependency installation.
- Repeatable CSV import with counts of 12 BDMs, 820 outlets, 2,142 monthly billing records, and 5,904 historical visits.
- Frontend dependency installation and production build.
- **66/66 HTTP regression checks passed**, covering API filters, dashboards, validation, visit lifecycle, audit behavior, database constraints, and concurrent visit starts.
- SQLite backup/restore checks passed **15/15**, including integrity, foreign-key, row-count, and content-hash comparisons.

### Browser checks

Chromium-based checks covered the Management Overview, BDM Dashboard, Outlet Explorer, outlet profile, and a complete field-visit lifecycle. The checks verified UI/API consistency, partial-save and resume behavior, validation errors, duplicate-start handling, completion locking, and persisted values.

The Phase 14 browser run had zero unexpected JavaScript errors. The Phase 15 clean-instance visit workflow also completed and persisted correctly.

**Not performed:** screenshot-based pixel/visual design review and mobile viewport resize testing. Browser checks were programmatic DOM/API assertions and event dispatches, not a visual design audit.

### Launcher checks (Phase 15)

The Windows PowerShell launcher was tested using isolated copies, not the live database:

- Cold start reached “Application is running!” in 47.11 seconds; warm restart took 9.19 seconds on the test machine.
- Occupied ports were detected and reported without killing existing processes.
- Restart skipped CSV import when the database already existed; all eight table contents remained byte-identical across the warm restart.
- Browser smoke checks and a field-visit workflow passed on a clean instance.
- `CTRL_BREAK_EVENT` shutdown and forced launcher termination were tested; both released ports 8000 and 5173 and cleaned up child processes.
- A physical keyboard Ctrl+C keystroke could not be simulated in the non-interactive test environment, so it is **not** claimed as keystroke-tested.

### Live data non-mutation

The live database was checked read-only for before/after comparisons. Its integrity check passed, table counts and row hashes remained unchanged, and all four source CSV hashes remained unchanged during Phase 15 verification.

## 5. AI-generated mistakes caught and corrected

The AI made real mistakes during development. They were caught through execution and inspection, not assumed to be correct.

1. **Unrealistic legacy database test fixture:** The AI hand-wrote a simplified schema that omitted a real column, left SQLite handles open during Windows temporary-directory cleanup, and queried the wrong database in part of the test. The test failed. The fixture was rebuilt from the application's actual schema, connections were closed reliably, and assertions were pointed at the correct database.
2. **Overly broad SQL immutability trigger:** The AI initially prevented `check_in_at` changes even for in-progress visits, breaking an existing test fixture that legitimately adjusted an open visit. The trigger was narrowed so the timestamp becomes immutable after the visit leaves `in_progress`; BDM and outlet attribution remain immutable throughout.
3. **Windows shell quoting errors:** A `cmd /c set` command introduced trailing whitespace into a database path, and PowerShell interpolation of a variable followed by `:` caused parser errors. Exact database-path checks exposed the first issue; native PowerShell environment assignment and corrected interpolation fixed the commands.
4. **Incorrect assumptions in browser checks:** The AI assumed the Explorer and territory town-alias maps were identical, and assumed HTML select values matched their visible labels. Code/API inspection exposed the alias difference; DOM inspection exposed the actual select values. The known alias limitation was documented, and the test helper was corrected rather than changing application behavior to satisfy a faulty assertion.
5. **Windows Job Object struct mutation:** The AI changed a nested value-type struct without writing the modified copy back, so `KILL_ON_JOB_CLOSE` was not actually enabled. A kernel readback showed the missing flag. The struct was assigned back correctly, and a force-kill test verified child-process cleanup.
6. **Incorrect Ctrl+C test assumptions and a merged-line edit:** The AI initially treated synthetic console API calls as equivalent to a human Ctrl+C keystroke and changed shutdown code based on misleading test results. It also made an edit that merged two PowerShell statements onto one line. Console behavior was investigated, the test report was corrected to distinguish tested `CTRL_BREAK_EVENT` and Job Object cleanup from untested physical Ctrl+C, and the script was checked with the PowerShell parser and execution tests.

## 6. Limitations and reviewer notes

AI accelerated repetitive implementation and test work, but it also introduced defects and incorrect assumptions. The developer reviewed work phase by phase, and failures were investigated and corrected through tests and direct inspection.

The application has known limitations: no authentication, BDM selection is application context rather than verified identity, visit records do not prove physical presence, the Explorer town filter has a known alias inconsistency, there is no in-app audit timeline, and SQLite is intended for a single-instance deployment. These limitations are disclosed in `README.md`.
