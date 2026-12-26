# AGENTS.md — Outlet Visit Manager

## 1. Project Overview

**Project:** Outlet Visit Manager  
**Organization:** Intersect  
**Context:** Intersect Internship Build Task — PSG College of Technology  
**Deadline:** 29 December 2026, 6:30 PM  
**Development Budget:** Approximately 8 hours  
**Project Type:** Full-stack web application

### Problem Statement

A company distributes Apple iPhones across Tamil Nadu and manages approximately 800 retail outlets through 12 Business Development Managers (BDMs).

Each BDM is responsible for visiting outlets in an assigned territory, understanding their business performance, identifying problems, collecting pending payments, discussing improvements and securing new orders.

Currently, BDMs submit manual visit logs. Management does not have sufficient confidence in these records and cannot reliably understand:

- Whether outlets are actually being visited.
- Whether meaningful business discussions are happening.
- Whether BDMs are spending time on important outlets.
- What problems outlets are facing.
- What actions were agreed upon during visits.

The goal is to build a practical application that improves the outlet visit process.

## 2. Product Vision

Build a **BDM-first Outlet Visit Management System**.

The application should help a BDM:

1. Identify which outlets need attention.
2. Understand an outlet's business performance before visiting.
3. Conduct a structured business discussion.
4. Record visit outcomes with minimal manual effort.
5. Track agreed actions and follow-ups.

Management should be able to use the collected information to understand actual field activities and outlet performance.

### Core Product Principle

Build for the BDM first, not management.

The application must be genuinely useful to someone travelling between retail outlets throughout the day.

Avoid unnecessary data entry, complicated interfaces and excessive forms.

A simple, useful workflow is more valuable than many incomplete features.

## 3. Target Users

### Primary User: BDM

A Business Development Manager who manages multiple retail outlets within an assigned territory.

Needs:
- Quick access to assigned outlets.
- Relevant outlet information.
- Previous billing and visit history.
- Simple visit check-in and check-out.
- Short, outlet-specific checklists.
- Easy recording of visit outcomes.

### Secondary User: Management

People responsible for monitoring the overall distribution business.

Needs:
- Visibility into BDM visits.
- Outlet coverage information.
- Billing trends.
- Visit outcomes and follow-up actions.

## 4. Supplied Data

Four CSV files are provided.

| File | Description |
|---|---|
| outlets.csv | Master list of retail outlets |
| billing-monthly.csv | Six months of monthly billing information |
| visit-log.csv | Existing three-month visit history |
| bdms.csv | Details of the 12 BDMs and their territories |

### Data Fields

**BDMs**
- BDM Code
- Name
- Territory
- Phone
- Joined

**Outlets**
- Outlet Code
- Outlet Name
- Type
- Town
- Owner Name
- Phone
- Onboarded
- Credit Days
- Latitude
- Longitude
- Status

**Billing**
- Outlet Code
- Month
- Units
- Value

**Visits**
- Visit ID
- BDM Code
- BDM Name
- Outlet Code
- Outlet Name
- Visit Date
- Check In
- Duration (mins)
- Purpose
- Remarks

### Data Handling Instructions

- Treat supplied CSV files as the initial source of truth.
- Inspect the complete datasets before making assumptions.
- Do not invent missing relationships or records.
- Handle inconsistent date formats.
- Handle missing values without crashing.
- Validate outlet codes and BDM codes.
- Handle different representations of credit terms, including `COD` and `0`.
- Preserve the original data wherever possible.
- Identify duplicate records and inconsistent entries.
- Never silently discard suspicious records.

### Important Data Assumption

BDMs have assigned territories, and outlets have town information.

Territory-to-outlet mapping may be inferred using available data, but it must be validated against the complete dataset. Do not assume every town automatically maps to a BDM without checking.

## 5. Proposed Technology Stack

Use the following stack unless a genuine technical limitation requires a change.

| Layer | Technology |
|---|---|
| Frontend | React |
| Build Tool | Vite |
| Styling | Tailwind CSS |
| Backend | Python + FastAPI |
| Database | SQLite |
| Data Processing | Python / Pandas |
| Maps | Leaflet + OpenStreetMap (optional) |
| Deployment | Docker Compose |

### Architecture

React frontend communicates with the FastAPI backend through REST APIs.

FastAPI handles business logic and database operations.

SQLite stores:
- Imported BDM records.
- Imported outlet records.
- Monthly billing records.
- Historical visits.
- Newly submitted visits.
- Checklist responses.
- Agreed follow-up actions.

The supplied CSV files should be imported through a repeatable initialization script.

## 6. Core Application Scope

The following workflow is the MVP (Minimum Viable Product).

### Module 1: BDM Dashboard

Display:
- Selected BDM information.
- Assigned outlet count.
- Today's completed visits.
- Remaining visits.
- Outlets needing attention.
- Quick access to outlet search.

### Module 2: Outlet Directory

Features:
- List outlets.
- Search by outlet name or code.
- Filter by outlet type.
- Filter by town and status.
- Display owner details.
- Display basic billing status.

### Module 3: Outlet Profile

When a BDM opens an outlet, show:

**Basic Information**
- Outlet name and code.
- Outlet type.
- Owner name and phone.
- Town.
- Credit terms.
- Current status.

**Business Performance**
- Monthly billing history.
- Units purchased.
- Billing value.
- Changes between months.
- Last billing month.

**Visit History**
- Previous visits.
- Visit purpose.
- Duration.
- Remarks.
- Previous agreed actions, when available.

Provide a prominent Start Visit action.

### Module 4: Visit Workflow

This is the most important module.

A BDM should be able to:

1. Open an outlet.
2. Start a visit.
3. Record check-in time.
4. Capture GPS coordinates when permission is granted.
5. Complete an outlet-specific checklist.
6. Record problems identified.
7. Record agreed actions.
8. Enter payment collected, if applicable.
9. Record the next order or order interest.
10. Record follow-up requirements.
11. Complete the visit.

The checklist must contain no more than five items.

Checklist questions should vary according to outlet type.

Do not make every field mandatory if it is not relevant to the visit.

A visit where the owner is unavailable should be recordable without pretending a full business discussion happened.

### Module 5: Management View

A basic management view is sufficient.

Display:
- BDM-wise visit counts.
- Outlet coverage.
- Visit outcomes.
- Billing trends.
- Outlets requiring attention.

Do not spend excessive time building advanced analytics.

## 7. Outlet Prioritisation

Use the billing history to help BDMs identify outlets that need attention.

Potential categories:

- **Active:** Recent billing activity.
- **Declining:** Billing or units are decreasing.
- **Inactive:** No billing in a defined recent period.
- **Never billed:** No billing records found.

Important:
- Define the time period used for each category.
- Distinguish zero billing from missing billing records.
- Compare units and billing value separately.
- Do not claim an outlet is inactive merely because one month's data is missing.
- Make prioritisation logic understandable to the BDM.

The purpose is to help BDMs decide which outlets deserve attention, not simply to generate charts.

## 8. GPS and Visit Verification

GPS check-in can be included if implementation time permits.

However, GPS coordinates alone cannot reliably distinguish multiple outlets located close together or sharing a building.

Therefore:

- Do not claim GPS proves that a specific shop was visited.
- Record captured coordinates and timestamps as supporting evidence.
- Allow the BDM to select the intended outlet explicitly.
- Clearly distinguish recorded information from verified information.

Real-time employee tracking is out of scope.

## 9. Development Priorities

The development budget is approximately eight hours.

Prioritise features in this order:

| Priority | Feature |
|---|---|
| P0 | CSV inspection and data import |
| P0 | Outlet directory and search |
| P0 | Outlet profile with billing history |
| P0 | Complete visit workflow |
| P1 | Outlet-specific checklist |
| P1 | Visit history |
| P1 | Outlet prioritisation |
| P2 | Basic management dashboard |
| P2 | GPS check-in |
| P3 | Maps and advanced analytics |

P0 features must work before investing time in P1 or P2.

A complete working visit workflow takes precedence over visual polish or additional features.

## 10. Explicitly Out of Scope

Do not implement the following within the eight-hour budget:

- Complex authentication and role-based permissions.
- Real-time employee tracking.
- AI-based sales forecasting.
- Route optimisation.
- WhatsApp integration.
- Push notifications.
- Complex payment gateway integration.
- Advanced reporting and BI dashboards.
- Complicated offline synchronisation.

These may be mentioned as future improvements in the README.

## 11. UI / UX Guidelines

The application should be:

- Clean and professional.
- Responsive, especially for mobile screens.
- Easy to navigate.
- Suitable for someone using it while travelling.
- Minimal in terms of unnecessary interactions.

Use clear status indicators.

Avoid:
- Excessive animations.
- Unnecessary charts.
- Long forms.
- Too many navigation levels.
- Repeatedly asking for information already available in the database.

Automatically populate outlet details wherever possible.

The BDM should spend more time talking to the retailer than entering information into the application.

## 12. Development Rules for the AI Agent

Follow these instructions throughout development.

### Understand Before Implementing

- Inspect the existing repository before making changes.
- Inspect the actual CSV files before designing the database.
- Understand existing code before replacing it.
- Do not invent data or business requirements.
- Ask for clarification when an important assumption cannot be safely made.

### Implementation

- Build incrementally.
- Keep frontend and backend responsibilities separate.
- Use reusable React components.
- Keep backend business logic separate from API route definitions where practical.
- Use clear database relationships.
- Handle errors and invalid inputs.
- Avoid unnecessary dependencies.
- Do not introduce complex abstractions for a small application.

### Data Integrity

- Never modify the original CSV files.
- Do not overwrite historical visits.
- Generate unique IDs for newly created visits.
- Validate references to BDMs and outlets.
- Prevent accidental duplicate visit submissions.
- Store timestamps consistently.
- Handle incomplete historical data safely.

### Testing

Test the complete user journey:

1. Select a BDM.
2. Open an assigned outlet.
3. View its billing history.
4. Start a visit.
5. Complete the checklist.
6. Record the visit outcome.
7. Complete the visit.
8. Verify that the visit is persisted.
9. Reopen the outlet and verify that its visit history is updated.

Do not claim a feature works until it has actually been tested.

### Communication

The AI agent should:
- Explain significant architectural decisions.
- Report completed functionality.
- Identify bugs and unresolved issues.
- Avoid implementing unrelated features.
- Inform the developer when a proposed feature threatens the time budget.

The developer makes the final product decisions.

## 13. Required Project Deliverables

The final submission must include:

### 1. GitHub Repository

A public or accessible repository containing the source code.

### 2. Running Application

Provide either:
- A live deployed application, or
- A clean local startup process using one command.

A reviewer should be able to run it within 15 minutes.

### 3. README.md

Include:
- Project overview.
- Problem being solved.
- Features.
- Technology stack.
- Setup instructions.
- Application architecture.
- Assumptions.
- Known limitations.
- Features deliberately excluded.
- Future improvements.

### 4. Demo Video (~5 Minutes)

Demonstrate:
- The application working.
- The main BDM workflow.
- One actual row from the supplied dataset.
- How that row is handled by the application.
- One deliberately excluded feature and why.
- Important design decisions.

Use actual data from the supplied CSVs.

### 5. AI-USAGE.md

Document:
- AI tools used.
- What each tool helped implement.
- Important prompts or tasks delegated to AI.
- One specific AI-generated mistake.
- How the mistake was identified and corrected.

Be transparent. Do not fabricate AI usage or testing results.

## 14. Time Management

Total development allowance: approximately 8 hours.

Suggested allocation:

| Activity | Time |
|---|---:|
| Data inspection and planning | 45 min |
| Backend and database | 45 min |
| Frontend foundation and outlet screens | 90 min |
| Visit workflow | 120 min |
| Billing insights and management view | 60 min |
| Testing and deployment | 60 min |
| Documentation and demo | 60 min |
| Contingency | 60 min |
| **Total** | **480 min** |

The submission deadline is 29 December 2026, 6:30 PM.

Do not confuse the eight-hour development budget with the remaining calendar time.

Keep the final hour available for verification and submission preparation.

## 15. Definition of Done

The project is considered complete when:

- The application starts successfully.
- The supplied CSV data is imported correctly.
- A BDM can access relevant outlets.
- Outlet billing history is visible.
- A BDM can complete and save a visit.
- Newly submitted visits persist in the database.
- Historical visit records remain intact.
- The core workflow works on a mobile-sized screen.
- Setup instructions are understandable.
- README.md and AI-USAGE.md are present.
- The five-minute demo is ready.

## Final Instruction

**Build a useful product, not a feature checklist.**

The central value of this application is helping a BDM have a better, more informed conversation with a retailer while creating reliable records of what happened.

If a feature does not directly improve that experience or provide essential visibility into the outcome, question whether it deserves development time.

When forced to choose between adding another feature and making the existing visit workflow reliable, choose reliability.

The eight-hour constraint is intentional. Make sensible trade-offs, document them honestly and deliver something that works.