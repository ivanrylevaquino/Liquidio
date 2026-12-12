# Liquidio — Expense Classification and Liquidation Reporting System (DOST &times; CIT-U)

Web system for the project office of DOST-funded research projects at Cebu Institute of Technology – University (CIT-U):
line-item budgets with separate DOST and CIT-U columns, OCR-assisted receipt capture, rule-based funding classification
with receipt splitting, an approval queue with an append-only activity log, and DOST Form 3-A liquidation reports in
Excel and PDF.

Requirement IDs (REQ-###) match the SDD, the Requirements Inventory and the Feature Completion Matrix in `Documents/`.

---

## 1. Features

| Area | What the system does | Req. |
|---|---|---|
| Projects & budgets | Projects with unique codes and timelines; approved line-item budget with DOST and CIT-U allotments; exact decimal money | 101, 102, 106 |
| Expense encoding | Manual entry (date, vendor, TIN, address, payor, amount, **OR/invoice no.**, paper-file reference); edit after the approver returns it | 103, 105 |
| Receipt capture | Upload or photograph a receipt (JPEG/PNG/WEBP/PDF); image preprocessing + OCR + Philippine receipt patterns pre-fill vendor, TIN, address, date, payor, total and OR no., each with a confidence badge | 201 |
| Review & confirm | Receipt image (zoom/rotate) beside the editable fields; every changed OCR field is logged | 202 |
| Compliance checks | Date within project timeline, vendor present, TIN present, payor CIT-U or blank (read from the payor name), over-budget and duplicate-OR warnings; flagged receipts need an approver override | 203 |
| Receipt archive | Receipts kept locally and, in Drive mode, archived to `<root>/<project code>/` in Google Drive with the file ID and link stored on the expense; failed uploads are retried | 204 |
| Works without OCR/AI | No OCR engine → receipt saved, fields typed by hand; no AI key → template summary; no rules → DOST default | 205 |
| Zero-cost stack | SQLite/PostgreSQL via `DATABASE_URL`, Google Drive free tier, free/optional OCR engines | 206 |
| Funding suggestion | Deterministic keyword rules (editable by the admin) suggest DOST Reimbursable or CIT-U Counterpart with the rule shown; budget-aware split hint when the DOST balance is too small | 301 |
| Splitting & override | One receipt split across funding sources and line items; portions must sum to the total; going against a rule needs a justification | 302 |
| Personal portion | Part of a receipt marked personal / non-reimbursable: kept on record, never charged to a budget or claimed | 303 |
| Budget dashboard | Approved vs. used vs. remaining per line item with % utilized, overrun status, pending amounts, burn rate and monthly spending | 104 |
| DOST Form 3-A | Tick approved expenses for a period → report with Date, OR/Invoice No., Payee, Particulars, Amount, Cumulative Total and Drive links; line-item summary with balance brought forward; separate CIT-U annex; Excel and PDF | 401 |
| Roles | Encoder, Approver (Project Head), Admin; each lands on its own workspace | 402 |
| Approvals & audit | Review queue (approve / return / reject with comments, batch approve), separation of duties, searchable activity log, per-expense history | 403 |
| Users | Admin creates users with a role, changes roles, deactivates accounts | 404 |
| KPI time stamps | Encoding start/confirm and report start/export logged; KPI read-out (K1, K2, K5, K8, K9, K10, K15) | 405 |
| Evaluation tools | In-app SUS questionnaire, KPI screen, OCR benchmark script (see §8) | 406 |
| Security | bcrypt passwords, expiring JWTs, role checks on every endpoint, optional HTTPS with HSTS, security headers, published JWT secrets refused | 407 |
| Report insights (optional) | Executive summary (Gemini API if configured, otherwise a template) with budget-vs-actual and funding-share charts | 408 |

### Roles

| Role | Can |
|---|---|
| **ENCODER** (project office staff) | Scan / encode expenses, attach receipt photos, edit own pending or returned expenses, generate and export reports, view budgets and the dashboard |
| **APPROVER** (project head) | Review queue, approve / return / reject (cannot approve own entries), override flagged receipts, activity log, evaluation screen, generate and export reports, edit evaluation baselines |
| **ADMIN** | Projects, line-item budgets, users and roles, classification rules, retrying Drive uploads, activity log and evaluation baselines; read-only on expenses, reports and evaluation (cannot encode, review or generate reports) |

Accounts that existed before roles were restored were migrated to ADMIN; assign the right roles in *Projects & Users → Users*.

---

## 2. Architecture

```
Controller (FastAPI Router)  →  Service (business rules)  →  Repository (SQLAlchemy 2.x)
                                     ↘ Adapters: storage (local / Google Drive), OCR engines, Excel/PDF exporters
```
- No SQL in services or routers; no HTTP handling in repositories.
- Every write and its activity-log entries are committed in one transaction (rolled back together on failure).

## 3. Technology stack

- **Backend**: Python 3.10+ (developed on 3.14), FastAPI, SQLAlchemy 2.x, Alembic, Pydantic v2, bcrypt, PyJWT, Pillow, pypdf, openpyxl, fpdf2, httpx.
- **Frontend**: Vue 3 (`<script setup>`), Pinia, Vue Router, Vite.
- **Database**: SQLite (default) or PostgreSQL / Supabase via `DATABASE_URL` (psycopg 3); money in `NUMERIC(12,2)` / `Decimal`.
- **Optional**: RapidOCR (ONNX Runtime) or Tesseract for OCR; Google Drive API; Gemini API.

---

## 4. Setup

### 4.1 Environment
```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"   # paste into JWT_SECRET in .env
```
The server refuses the JWT secrets that were once committed to this repository and uses a random one instead
(everyone is logged out on each restart until you set your own).

### 4.2 Backend and database
```bash
python3 -m venv .venv
source .venv/bin/activate              # Windows: .venv\Scripts\activate
pip install -r backend/requirements.txt
alembic upgrade head                   # also adds the starter classification rules
python scripts/create_user.py          # first account: choose ADMIN
```

### 4.3 Frontend
```bash
cd frontend && npm install && cd ..
```

### 4.4 OCR (optional, REQ-201)
```bash
pip install -r backend/requirements-ocr.txt
```
`OCR_ENGINE=auto` uses RapidOCR when installed, else Tesseract (needs the `tesseract` program:
Arch `pacman -S tesseract tesseract-data-eng`, Windows: UB-Mannheim installer + `TESSERACT_CMD`), else manual entry.
Text-based PDF receipts are read without OCR. The *Evaluation* screen shows which engine is active.

### 4.5 Google Drive archive (optional, REQ-204)
1. In Google Cloud Console enable the Drive API and create an OAuth client of type **Desktop app**.
2. Put `GDRIVE_CLIENT_ID` and `GDRIVE_CLIENT_SECRET` in `.env`.
3. `python scripts/gdrive_authorize.py` → sign in with the office account → copy `GDRIVE_REFRESH_TOKEN` into `.env`.
4. Set `STORAGE_MODE=drive` and restart.

The token only has the `drive.file` scope (Liquidio sees only the files it creates). A service account with a
Shared Drive folder (`GDRIVE_SERVICE_ACCOUNT_FILE` + `GDRIVE_FOLDER_ID`) also works. If Drive is unreachable the
receipt stays local as *Drive sync pending* and is retried on the next upload or from *Evaluation → Retry*.

### 4.6 HTTPS (REQ-407)
```bash
bash scripts/make_dev_cert.sh          # self-signed certificate for the office LAN
HTTPS=1 bash scripts/dev.sh
```
For a public deployment, put the app behind a reverse proxy with a real certificate (e.g. Caddy or nginx with
Let's Encrypt) and set `FORCE_HTTPS=true` (HTTP → HTTPS redirect and HSTS).

### 4.7 AI summary (optional, REQ-408)
Set `GEMINI_API_KEY` (free tier) to have Gemini write the report summary. Only totals and line-item names are sent.
Without a key, or if the call fails, a deterministic template summary is shown.

---

## 5. Running

```bash
bash scripts/dev.sh                    # builds the SPA, migrates, serves on :8000 (OCR=1 / HTTPS=1 optional)
powershell -ExecutionPolicy Bypass -File scripts\dev.ps1
```
Development with hot reload: `.venv/bin/uvicorn backend.app.main:app --reload --port 8000` and `cd frontend && npm run dev`
(Vite on :5173 proxies `/api`). API docs: `/docs`.

### Hosting
Supabase (database) + Render (API and web app, Docker) + Google Drive (receipts), with Vercel optional for the
frontend: see **[DEPLOY.md](DEPLOY.md)**. `Dockerfile` and `render.yaml` are in the repository root.

## 6. Typical workflow

1. **Admin** creates the project, line items (DOST and CIT-U columns), users and checks the classification rules.
2. **Encoder** opens *Expenses → Scan / Upload Receipt*, takes a photo, checks the pre-filled fields against the
   image, picks the line item, accepts or overrides the suggested funding (splitting if needed) and confirms.
3. **Approver** opens the *Review Queue*, inspects receipt, checks and splits, and approves, returns or rejects.
4. **Encoder or Approver** opens *Reports*, picks the period, ticks approved expenses and generates DOST Form 3-A;
   downloads Excel / PDF. The *Dashboard* shows budget-versus-actual at any time.

The Form 3-A layout follows the columns in SRS UC-4.1 (Date, OR/Invoice No., Payee, Particulars, Amount, Cumulative
Total). Compare the printed output with the current official DOST template before the first real submission.

---

## 7. Tests

```bash
bash scripts/test.sh                   # Linux: migrations + pytest + frontend build on a throwaway database
powershell -ExecutionPolicy Bypass -File scripts\test.ps1
.venv/bin/pytest backend/tests -q      # backend only
```
Google Drive and Gemini are tested against mocked HTTP APIs; OCR parsing is tested on sample receipt text.
Tests always run on a throwaway SQLite file, never on the `DATABASE_URL` from `.env`; to run them on Postgres, set
`TEST_DATABASE_URL` to an empty, disposable database (the tests delete all rows).

## 8. Evaluation (REQ-406)

| What | How |
|---|---|
| K1 report time, K2 encoding time, K5, K8, K9, K10 | *Evaluation* screen (approver/admin): scorecard with target verdicts and charts, computed from the activity log |
| As-Is vs To-Be (SDD Table 4.3) | Enter the timed-simulation minutes per phase on the *Evaluation* screen; Δ and Δ% and before/after bars are shown |
| K15 usability | Staff fill in *Survey* (`/survey`, standard 10-item SUS); results appear on *Evaluation* |
| K13 OCR accuracy | `python scripts/ocr_benchmark.py --images DIR --labels labels.csv [--expensify expensify.csv]` compares this pipeline, plain Tesseract and Expensify values per field |
| As-Is baseline | Timed simulation and Table 4.3 in SDD §4.6 (done by the team with office staff) |

`scripts/demo_data.py` loads a demonstration project through the API (fictional vendors, receipts stamped
"SAMPLE – DEMO DATA"). Its encoding and report times are simulated: never report them as results.

The targets (report ≤ 60 min, OCR benchmarked on ≥ 100 Philippine receipts, SUS ≥ 70) are met only once these
measurements are taken with real receipts and staff; the system provides the instruments, not the results.

---

## 9. Directory structure

```text
Liquidio/
├── .env.example            # all settings with comments
├── alembic.ini
├── database/schema.sql     # full PostgreSQL schema (ERD as SQL), generated by scripts/export_schema.py
├── backend/
│   ├── alembic/versions/   # schema migrations (roles, receipts/splits, reports/SUS)
│   ├── app/
│   │   ├── adapters/       # storage (local, Google Drive), Excel/PDF exporters
│   │   ├── controllers/    # REST routers (auth, users, projects, budgets, expenses, receipts,
│   │   │                   #   classification, approvals/activity log, reports/insights, KPI/SUS)
│   │   ├── core/           # config, database, security, role checks
│   │   ├── models/         # SQLAlchemy models
│   │   ├── ocr/            # image preprocessing, OCR engines, PH receipt parser
│   │   ├── repositories/   # database access
│   │   ├── schemas/        # Pydantic models
│   │   ├── services/       # business rules (validation, classification, reports, KPIs, …)
│   │   └── main.py
│   ├── requirements.txt
│   ├── requirements-ocr.txt
│   └── tests/
├── frontend/src/
│   ├── components/         # expense form, split editor, receipt viewer, drawers, charts
│   ├── views/              # expenses, scan, review queue, reports, dashboard, rules, logs, evaluation, survey
│   ├── router/ stores/ services/ utils/ assets/
└── scripts/                # dev/test runners, create_user, reset_password, make_dev_cert,
                            # gdrive_authorize, ocr_benchmark, export_schema
```
