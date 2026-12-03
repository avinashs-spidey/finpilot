# FINPILOT Quantum — Agentic Personal Finance Platform + Gemini AI

A full-stack, quantum-inspired personal finance decision-support application for the SEM 6 Agentic AI Systems PBL. It combines an animated responsive command centre, FastAPI backend, Google Gemini AI integration (`google-genai` SDK) with deterministic fallback guardrails, persistent relational data, account authentication, CSV transaction ingestion/export, budgeting utilization tracking, goal missions, agent workflow traces, and audit events.

> **Important scope statement:** This is an industrial-style educational reference implementation, not a certified production banking system. It does not connect to bank accounts, execute payments, place trades, or provide regulated investment recommendations. Deterministic financial arithmetic and risk caps always run in Python; when `GEMINI_API_KEY` is configured, Google Gemini enriches categorisation, goal-planning strategy, portfolio health insights, and conversational Copilot Q&A. When no API key is set, the platform operates seamlessly in deterministic fallback mode.

## Feature set

### Frontend (Quantum OS)
- Quantum starfield canvas, orbital core, glass panels, responsive navigation, and reduced-motion support.
- **Overview**: Cash-flow KPIs, expense category breakdown chart, monthly income vs. expenses trend SVG chart, agent status constellation, goal planner with inline approval, and live activity feed.
- **Gemini Copilot**: Conversational financial advisor grounded in your live transactions, budgets, and goals, paired with an AI Financial Health Score (0–100) and prioritized insights briefing.
- **Transactions**: Full CRUD (add, search/filter, delete), CSV import with auto-categorisation, one-click AI re-categorisation of `"Other"` entries, and CSV export.
- **Budget control**: Monthly category limits with real-time spent/remaining calculation, utilization %, color-coded status (`ok` / `warning` / `exceeded`), and delete.
- **Goal missions**: Savings goals with progress bars, days remaining, required monthly pace, quick `+ Contribute` action, and delete.
- **Run history & audit**: Expandable agent step traces, human-in-the-loop **Approve plan** gate, and security audit trail.

### Backend (FastAPI + Gemini)
- FastAPI REST API (`v2.1.0`) with OpenAPI docs at `/docs` and automatic `.env` loading.
- User registration/login with PBKDF2 password hashing and signed, expiring bearer tokens.
- SQLAlchemy persistence for users, transactions, budgets, goals, workflow runs, and audit events.
- Official `google-genai` SDK client (`app/agents/gemini_client.py`, defaulting to `gemini-3.1-flash-lite`) with strict data-vs-instruction prompt isolation and graceful deterministic fallback.
- Security response headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`), CORS allowlist, Pydantic validation, and request limits.

## Quick start

Requires Python 3.10+.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # Windows PowerShell: Copy-Item .env.example .env
# Set JWT_SECRET and optionally GEMINI_API_KEY in .env
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000`. Create an account from **Sign in / Create account**. API docs: `http://127.0.0.1:8000/docs`.

### Enabling Gemini AI
Add your Google AI Studio key to `.env`:
```env
GEMINI_API_KEY=your_actual_key_here
GEMINI_MODEL=gemini-3.1-flash-lite
```
The topbar pill and `/api/health` automatically reflect `gemini.configured: true` once loaded.

### Docker

```bash
cp .env.example .env
# Set a unique JWT_SECRET (and optional GEMINI_API_KEY) in .env
docker compose up --build
```

SQLite data is stored in the named `finpilot_data` volume for the compose deployment.

## Main API routes

| Method | Route | Purpose | Auth |
|---|---|---|---|
| GET | `/api/health` | Service & Gemini health | No |
| GET | `/api/ai/status` | Gemini SDK/model status & categories | No |
| POST | `/api/demo/login` | One-click demo session with 6-month synthetic data | No |
| POST | `/api/demo/seed` | Seed/reset synthetic data for current user | Yes |
| POST | `/api/auth/register` | Create account | No |
| POST | `/api/auth/login` | Sign in | No |
| GET | `/api/me` | Current user | Yes |
| GET | `/api/agents` | Agent catalogue | Yes |
| POST/GET | `/api/transactions` | Add / filter transactions | Yes |
| PATCH/DELETE | `/api/transactions/{id}` | Edit / delete transaction | Yes |
| POST | `/api/transactions/import` | Import CSV (batched AI categorisation) | Yes |
| POST | `/api/transactions/recategorise` | Re-categorise `"Other"` transactions | Yes |
| GET | `/api/transactions/export` | Export transactions as CSV | Yes |
| GET | `/api/summary` | Cash-flow, trends, and budget summary | Yes |
| POST/GET/DELETE | `/api/budgets` | Save / list with spent / delete budgets | Yes |
| POST/GET/PATCH/DELETE | `/api/goals` | Create / list / contribute / delete goals | Yes |
| POST | `/api/plan` | Run goal planning agents + Gemini synthesis | Yes |
| POST | `/api/runs/{id}/approve` | Human approval gate for a workflow run | Yes |
| GET | `/api/analytics/overview` | Recurring commitments, anomalies, burn & runway | Yes |
| POST | `/api/analytics/simulate` | Multi-path compounding & inflation simulator | Yes |
| GET | `/api/account/export` | Full GDPR-style JSON workspace export | Yes |
| POST | `/api/account/password` | Rotate account password | Yes |
| POST | `/api/ai/chat` | Conversational Gemini Financial Copilot | Yes |
| GET | `/api/ai/insights` | AI Financial Health Score & insights | Yes |
| POST | `/api/ai/categorise` | Single description AI categorisation | Yes |
| GET | `/api/runs` | Workflow & AI run history | Yes |
| GET | `/api/audit` | User audit events | Yes |

For protected endpoints send `Authorization: Bearer <access_token>`.

## Demonstration

See [DEMO.md](DEMO.md) for the interactive UI walkthrough (`▶ Launch Live Demo`) or run the scripted end-to-end demonstration:

```bash
python demo_walkthrough.py
```

## Test suite

```bash
pytest -q
```

## Project structure

```text
FINPILOT_Quantum/
├── app/
│   ├── __init__.py
│   ├── agents/
│   │   ├── gemini_client.py
│   │   └── workflow.py
│   ├── database.py
│   ├── main.py
│   ├── models.py
│   └── security.py
├── static/{index.html,style.css,app.js,sample_transactions.csv}
├── tests/{conftest.py,test_api.py,test_workflow.py}
├── deploy/
├── .env.example
├── Dockerfile
├── docker-compose.yml
├── render.yaml
└── requirements.txt
```
