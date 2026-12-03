from app.agents import workflow
from app.agents.workflow import (
    categorise,
    categorise_batch,
    generate_financial_insights,
    run_copilot_chat,
    run_goal_workflow,
)


def test_goal_workflow_feasible():
    r = run_goal_workflow(60000, 30000, 120000, 12)
    assert r["feasible"] is True
    assert r["required_monthly_saving"] == 10000
    assert r["approval_required"] is True
    assert r["engine"] == "deterministic"
    assert len(r["trace"]) >= 5


def test_goal_workflow_shortfall():
    r = run_goal_workflow(30000, 28000, 120000, 12)
    assert r["feasible"] is False
    assert r["shortfall"] > 0


def test_expense_categorisation():
    assert categorise("Swiggy dinner") == "Food"
    assert categorise("Metro recharge") == "Transport"
    assert categorise("Unknown merchant") == "Other"


def test_goal_workflow_gemini_synthesis(monkeypatch):
    monkeypatch.setattr(workflow, "is_gemini_configured", lambda: True)
    monkeypatch.setattr(
        workflow,
        "generate_json",
        lambda *args, **kwargs: {
            "ai_summary": "Trim dining out and automate ₹10,000 monthly transfer.",
            "action_steps": ["Automate SIP", "Cap Food budget", "Review quarterly"],
            "risk_note": "20% buffer protects against unexpected bills.",
        },
    )
    r = run_goal_workflow(60000, 30000, 120000, 12)
    assert r["engine"] == "gemini"
    assert r["required_monthly_saving"] == 10000
    assert "Automate SIP" in r["action_steps"]
    assert any(step["agent"] == "Research Scout" for step in r["trace"])


def test_categorise_batch_uses_gemini_for_unknowns(monkeypatch):
    monkeypatch.setattr(workflow, "is_gemini_configured", lambda: True)
    monkeypatch.setattr(
        workflow,
        "generate_json",
        lambda *args, **kwargs: {"Blue Tokai Roasters": "Food", "Cloudflare Pro": "Subscriptions"},
    )
    cats = categorise_batch(["Uber ride", "Blue Tokai Roasters", "Cloudflare Pro"], use_ai=True)
    assert cats == ["Transport", "Food", "Subscriptions"]


def test_copilot_chat_fallback_and_gemini(monkeypatch):
    ctx = {
        "income": 80000,
        "expenses": 45000,
        "net_cashflow": 35000,
        "savings_rate": 43.8,
        "categories": [{"category": "Food", "amount": 15000, "share": 33.3}],
        "budgets": [{"category": "Food", "limit": 12000, "spent": 15000}],
        "goals": [{"title": "Emergency Fund", "current_amount": 50000, "target_amount": 100000, "progress": 50.0}],
    }
    monkeypatch.setattr(workflow, "is_gemini_configured", lambda: False)
    fallback = run_copilot_chat("How am I doing?", ctx)
    assert fallback["engine"] == "deterministic-fallback"
    assert "Food" in fallback["reply"]

    monkeypatch.setattr(workflow, "is_gemini_configured", lambda: True)
    monkeypatch.setattr(workflow, "generate_text", lambda *args, **kwargs: "Your savings rate is 43.8%, trim Food by ₹3,000.")
    live = run_copilot_chat("How am I doing?", ctx)
    assert live["engine"] == "gemini"
    assert "43.8%" in live["reply"]


def test_financial_insights_scoring(monkeypatch):
    monkeypatch.setattr(workflow, "is_gemini_configured", lambda: False)
    ctx = {
        "income": 100000,
        "expenses": 60000,
        "savings_rate": 40.0,
        "categories": [{"category": "Housing", "amount": 30000}],
        "budgets": [{"category": "Food", "limit": 8000, "spent": 9500}],
        "goals": [{"title": "Laptop", "progress": 25.0}],
    }
    out = generate_financial_insights(ctx)
    assert 10 <= out["health_score"] <= 98
    assert out["engine"] == "deterministic"
    assert any("Budget breach" in item["title"] for item in out["insights"])
