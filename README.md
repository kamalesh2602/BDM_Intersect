# Outlet Visit Manager

A BDM-first field visit management application for an iPhone distribution business managing 820 retail outlets through 12 Business Development Managers across Tamil Nadu.

## 1. GitHub Repository

[BDM_Intersect – GitHub](https://github.com/kamalesh2602/BDM_Intersect)

## 2. How to Run

**Prerequisites:** Windows, Python 3.10+, Node.js 18+ and npm.

Clone the repository, open PowerShell in the repository root, and run:

```powershell
powershell -ExecutionPolicy Bypass -File .\run.ps1
```

The script installs the required dependencies, initializes the database if needed, and starts the backend and frontend. The application opens in your default browser.

No Docker, API keys, `.env` file, or external database server is required. Internet access is needed on the first run to install dependencies.

## 3. Our Idea

Traditional manual visit logs provide limited visibility into actual field activities. In the supplied historical data, 38.3% of visits have no remarks, while many of the remaining remarks are repetitive.

We built a BDM-first Outlet Visit Manager to make field visits more structured and useful.

- BDMs can view their assigned outlets and identify outlets requiring attention through billing trends.
- They can review outlet information, billing history, and previous visits before visiting.
- They can record visits using outlet-specific checklists, discussion outcomes, and agreed actions.
- In-progress visits can be saved and resumed.
- Management gets visibility into BDM activity and outlet coverage.

Historical imported visits remain separate from newly recorded visits. Completed visits are immutable, duplicate active visits are prevented, and changes are recorded through an append-only audit trail.

## 4. Assumptions

- The supplied CSV files contain simulated/anonymized assignment data and are treated as the source of truth.
- Outlets are assigned to responsible BDMs using a validated territory-to-town mapping, covering all 820 outlets.
- Outlet prioritisation is based on the available billing history. Missing billing months are not treated as zero sales.
- BDM selection represents application context, not verified identity.
- Historical visit records are retained as imported and read-only; new visits are recorded separately.

## 5. Deliberately Left Out

- **Authentication and RBAC:** Excluded from the time-constrained MVP rather than implementing superficial security.
- **GPS verification:** 108 outlets lack coordinates. GPS proximity alone cannot prove that a genuine outlet visit occurred.
- **Route optimisation:** Requires reliable travel-time and location data and was outside the core visit workflow.
- **Offline synchronisation:** The application currently requires connectivity to the backend.
- **Push notifications and WhatsApp integration:** Follow-up dates are recorded, but automated reminders are not implemented.
- **Payment gateway and receivables accounting:** Payment collection is recorded as visit information; no actual financial transactions are processed.
- **AI forecasting:** Prioritisation uses transparent, explainable billing rules instead.

## 6. Tech Stack

| Layer | Technologies |
|---|---|
| Frontend | React 18, Vite, Tailwind CSS |
| Backend | Python, FastAPI, Uvicorn |
| Database | SQLite |
| Testing | Python `unittest`, API and browser-based checks |

## 7. What Next

If development continues beyond the assignment:

- Introduce proper authentication and role-based access.
- Add an in-app audit timeline and follow-up worklist.
- Improve field resilience with local draft recovery.
- Improve master-data management and town mapping.
- Consider PostgreSQL if deployment requires multiple concurrent backend instances.

## 8. AI Usage

See [AI-USAGE.md](AI-USAGE.md) for the AI tools used, tasks delegated, verification process, and a specific AI-generated mistake that was identified and corrected.

## Demo Video

[Watch the project demonstration](https://drive.google.com/drive/folders/1TvESY3Xskp0W7k7pFyektpSy4p7BAO7l?usp=sharing)
