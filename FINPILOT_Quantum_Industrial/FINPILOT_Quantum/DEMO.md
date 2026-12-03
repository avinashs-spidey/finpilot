# FINPILOT Quantum — Project Demonstration Guide

This guide walks through a complete end-to-end demonstration of **FINPILOT Quantum + Google Gemini AI** using the built-in 6-month synthetic personal finance dataset.

## Option A: Interactive Web UI Demonstration (Recommended)

1. Start the server:
   ```bash
   uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
2. Open `http://127.0.0.1:8000`.
3. Click **`▶ Launch Live Demo`** in the top bar (or click **`01 Load 6-Mo Dataset`** in the Walkthrough strip).
   - Automatically provisions `Demo Operator` (`demo@finpilot.quantum`) with **51 synthetic transactions across 6 months**, **5 monthly budgets** (`Food` exceeded at 112%, `Shopping`/`Housing` at warning levels, `Transport`/`Utilities` healthy), **4 savings goals**, and an initial **Agent Workflow Run**.
4. Step through the 5 guided demonstration buttons on the Overview page:
   - **01 Load 6-Mo Dataset**: Inspect Net Cash Flow, Savings Rate, Expense Categories chart, and 6-month Income vs. Expenses trend chart.
   - **02 AI Categorise Unknowns**: Opens Transactions and runs `POST /api/transactions/recategorise` on ambiguous items (`Blue Tokai Specialty Coffee`, `Notion Plus Workspace`) using Gemini.
   - **03 Inspect Budget Alerts**: Opens Budget Control showing live spent vs. limit progress bars (`ok`, `warning`, `exceeded`).
   - **04 Run Gemini Goal Plan**: Runs the multi-agent goal planner (`₹1,00,000` income, `₹51,030` expenses, `₹1,60,000` target over `12` months) with deterministic risk caps + Gemini strategy synthesis, then click **`✓ Approve plan`** to exercise the human approval gate.
   - **05 Ask Gemini Copilot**: Opens the Gemini Financial Copilot, generates the 0–100 AI Health Score & Insights briefing, and asks Gemini for personalized optimization advice grounded in the live ledger.

## Option B: Automated Scripted API Demonstration

Run the standalone walkthrough script against a running server (or in-process via `TestClient`):

```bash
python demo_walkthrough.py
```

This executes every step via the REST API, prints the cash-flow summary, AI re-categorisation results, budget alerts, goal planning trace + approval, health score, and live Gemini Copilot response.
