"""End-to-end scripted demonstration of FINPILOT Quantum + Gemini AI.

Usage:
    .venv\\Scripts\\python.exe demo_walkthrough.py
"""

from fastapi.testclient import TestClient

from app.main import app


def main() -> None:
    client = TestClient(app)

    print("=== 1. Health & Gemini Status ===")
    health = client.get("/api/health").json()
    print(f"Service: {health['service']} v{health['version']} | Agents: {health['agents']} | Gemini: {health['gemini']}")

    print("\n=== 2. Launching Demo Session with 6-Month Synthetic Dataset ===")
    demo = client.post("/api/demo/login", json={"reset": True}).json()
    headers = {"Authorization": f"Bearer {demo['access_token']}"}
    print(f"Operator: {demo['user']['name']} ({demo['user']['email']}) | Seeded: {demo['seeded']}")

    print("\n=== 3. Portfolio Summary & Monthly Trends ===")
    summary = client.get("/api/summary", headers=headers).json()
    print(
        f"Income: ₹{summary['income']:,.0f} | Expenses: ₹{summary['expenses']:,.0f} | "
        f"Net: ₹{summary['net_cashflow']:,.0f} | Savings Rate: {summary['savings_rate']}%"
    )
    print("Top Categories:", [(c["category"], c["amount"]) for c in summary["categories"][:4]])

    print("\n=== 4. AI Re-categorisation of Unknown Merchants ===")
    recat = client.post("/api/transactions/recategorise", headers=headers).json()
    print(f"Updated {recat['updated']} transaction(s) using engine: {recat['engine']}")

    print("\n=== 5. Budget Guardrails ===")
    for b in client.get("/api/budgets", headers=headers).json():
        print(f"- {b['category']}: ₹{b['spent']:,.0f} / ₹{b['monthly_limit']:,.0f} ({b['utilization']}% -> {b['status'].upper()})")

    print("\n=== 6. Agentic Goal Planning + Human Approval Gate ===")
    plan = client.post(
        "/api/plan",
        headers=headers,
        json={"monthly_income": 100000, "monthly_expenses": 51030, "target_amount": 160000, "months": 12},
    ).json()
    print(f"Run #{plan['run_id']} ({plan['engine']}) | Recommended: ₹{plan['recommended_monthly_saving']:,.0f}/mo | Feasible: {plan['feasible']}")
    print("Strategy:", plan["ai_summary"])
    approved = client.post(f"/api/runs/{plan['run_id']}/approve", headers=headers).json()
    print(f"Approval Gate Status: {approved['status']}")

    print("\n=== 7. AI Health Briefing & Gemini Copilot ===")
    insights = client.get("/api/ai/insights", headers=headers).json()
    print(f"Health Score: {insights['health_score']}/100 ({insights['engine']}) — {insights['headline']}")
    chat = client.post(
        "/api/ai/chat",
        headers=headers,
        json={"message": "Which budget is currently exceeded and how should I optimize next month?"},
    ).json()
    print(f"Copilot ({chat['engine']}):\n{chat['reply']}")


if __name__ == "__main__":
    main()
