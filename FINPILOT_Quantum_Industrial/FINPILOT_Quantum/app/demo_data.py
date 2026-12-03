import json
from datetime import date, timedelta
from typing import Any

from sqlalchemy.orm import Session

from .models import AgentRun, AuditEvent, Budget, Goal, Transaction, User

DEMO_EMAIL = "demo@finpilot.quantum"
DEMO_NAME = "Demo Operator"


def _shift_month(anchor: date, months_back: int, day: int) -> date:
    """Return a valid date `months_back` months before `anchor` on the requested day."""
    year = anchor.year
    month = anchor.month - months_back
    while month <= 0:
        month += 12
        year -= 1
    safe_day = min(day, 28)
    return date(year, month, safe_day)


def build_synthetic_transactions(anchor: date | None = None) -> list[dict[str, Any]]:
    """Build 6 months of realistic synthetic transactions anchored to `anchor`."""
    today = anchor or date.today()
    rows: list[dict[str, Any]] = []

    monthly_templates = [
        # (months_back, day, description, amount, kind, category)
        (5, 1, "Monthly salary credit", 78000, "income", "Income"),
        (5, 3, "Apartment rent & maintenance", 18000, "expense", "Housing"),
        (5, 6, "Supermarket groceries", 6200, "expense", "Food"),
        (5, 9, "Metro & Uber commute", 2400, "expense", "Transport"),
        (5, 12, "Fiber broadband & mobile", 1499, "expense", "Utilities"),
        (5, 16, "Nifty 50 Index SIP", 10000, "expense", "Investments"),
        (5, 22, "Weekend cinema & dining", 2800, "expense", "Entertainment"),

        (4, 1, "Monthly salary credit", 78000, "income", "Income"),
        (4, 3, "Apartment rent & maintenance", 18000, "expense", "Housing"),
        (4, 5, "Freshmart groceries & Swiggy", 7400, "expense", "Food"),
        (4, 10, "Fuel & metro pass", 2900, "expense", "Transport"),
        (4, 13, "Electricity & water utility", 2650, "expense", "Utilities"),
        (4, 16, "Nifty 50 Index SIP", 10000, "expense", "Investments"),
        (4, 19, "Freelance architecture review", 14000, "income", "Income"),
        (4, 24, "AI engineering textbook & course", 3600, "expense", "Education"),

        (3, 1, "Monthly salary credit", 80000, "income", "Income"),
        (3, 3, "Apartment rent & maintenance", 18000, "expense", "Housing"),
        (3, 7, "Groceries & Zomato orders", 8900, "expense", "Food"),
        (3, 11, "Cab rides & highway toll", 3100, "expense", "Transport"),
        (3, 14, "Internet & mobile plan", 1499, "expense", "Utilities"),
        (3, 16, "Nifty 50 Index SIP", 12000, "expense", "Investments"),
        (3, 21, "Dental checkup & pharmacy", 2200, "expense", "Health"),
        (3, 25, "Electronics & accessories", 6800, "expense", "Shopping"),

        (2, 1, "Monthly salary credit", 80000, "income", "Income"),
        (2, 3, "Apartment rent & maintenance", 18500, "expense", "Housing"),
        (2, 6, "Groceries & dining out", 9400, "expense", "Food"),
        (2, 9, "Metro card & fuel refill", 2750, "expense", "Transport"),
        (2, 12, "Electricity & broadband", 3400, "expense", "Utilities"),
        (2, 16, "Nifty 50 Index SIP", 12000, "expense", "Investments"),
        (2, 18, "Quarterly dividend payout", 4500, "income", "Income"),
        (2, 23, "Streaming & cloud subscriptions", 1650, "expense", "Subscriptions"),

        (1, 1, "Monthly salary credit", 82000, "income", "Income"),
        (1, 3, "Apartment rent & maintenance", 18500, "expense", "Housing"),
        (1, 5, "Groceries & Swiggy Instamart", 8600, "expense", "Food"),
        (1, 10, "Commute & airport cab", 3600, "expense", "Transport"),
        (1, 13, "Utilities & broadband", 3100, "expense", "Utilities"),
        (1, 16, "Nifty 50 Index SIP", 12000, "expense", "Investments"),
        (1, 20, "Cloud certification voucher", 4900, "expense", "Education"),
        (1, 24, "Running shoes & apparel", 5200, "expense", "Shopping"),

        # Current month: curated so budgets show OK, WARNING, and EXCEEDED states
        (0, 1, "Monthly salary credit", 85000, "income", "Income"),
        (0, 2, "Freelance AI prototype sprint", 15000, "income", "Income"),
        (0, 2, "Apartment rent & maintenance", 18500, "expense", "Housing"),
        (0, 3, "Freshmart weekly groceries", 5400, "expense", "Food"),
        (0, 4, "Swiggy & Zomato team dinners", 5800, "expense", "Food"),
        (0, 5, "Metro smartcard & fuel", 2500, "expense", "Transport"),
        (0, 6, "Electricity & fiber internet", 2800, "expense", "Utilities"),
        (0, 7, "Nifty 50 Index SIP", 14000, "expense", "Investments"),
        (0, 8, "Amazon mechanical keyboard", 5300, "expense", "Shopping"),
        (0, 9, "Pharmacy & annual health panel", 1900, "expense", "Health"),
        # Intentionally left as "Other" so users can test AI Re-categorise live
        (0, 10, "Blue Tokai Specialty Coffee", 680, "expense", "Other"),
        (0, 11, "Notion Plus Workspace", 850, "expense", "Other"),
    ]

    for months_back, day, desc, amount, kind, cat in monthly_templates:
        tx_date = _shift_month(today, months_back, day)
        if tx_date > today:
            tx_date = today
        rows.append(
            {
                "occurred_on": tx_date,
                "description": desc,
                "amount": float(amount),
                "kind": kind,
                "category": cat,
                "source": "demo",
            }
        )
    return rows


def build_synthetic_budgets(anchor: date | None = None) -> list[dict[str, Any]]:
    """Build current-month budgets exhibiting ok, warning, and exceeded thresholds."""
    today = anchor or date.today()
    ym = today.strftime("%Y-%m")
    return [
        {"category": "Food", "monthly_limit": 10000.0, "month": ym},         # ~112% exceeded
        {"category": "Shopping", "monthly_limit": 6000.0, "month": ym},      # ~88% warning
        {"category": "Transport", "monthly_limit": 4000.0, "month": ym},     # ~62% ok
        {"category": "Utilities", "monthly_limit": 4000.0, "month": ym},     # ~70% ok
        {"category": "Housing", "monthly_limit": 19000.0, "month": ym},      # ~97% warning
    ]


def build_synthetic_goals(anchor: date | None = None) -> list[dict[str, Any]]:
    """Build realistic savings goals with future target dates."""
    today = anchor or date.today()
    return [
        {
            "title": "Emergency Reserve (6 Months)",
            "target_amount": 300000.0,
            "current_amount": 195000.0,
            "target_date": today + timedelta(days=240),
            "status": "active",
        },
        {
            "title": "Quantum AI Workstation Upgrade",
            "target_amount": 160000.0,
            "current_amount": 68000.0,
            "target_date": today + timedelta(days=150),
            "status": "active",
        },
        {
            "title": "Cloud & ML Certification Fund",
            "target_amount": 40000.0,
            "current_amount": 32000.0,
            "target_date": today + timedelta(days=75),
            "status": "active",
        },
        {
            "title": "Coastal Retreat & Travel Fund",
            "target_amount": 80000.0,
            "current_amount": 20000.0,
            "target_date": today + timedelta(days=300),
            "status": "active",
        },
    ]


def seed_user_demo_data(db: Session, user: User, reset: bool = False) -> dict[str, int]:
    """Populate synthetic transactions, budgets, goals, and a sample agent run for `user`."""
    if reset:
        db.query(Transaction).filter_by(user_id=user.id).delete()
        db.query(Budget).filter_by(user_id=user.id).delete()
        db.query(Goal).filter_by(user_id=user.id).delete()
        db.query(AgentRun).filter_by(user_id=user.id).delete()
        db.query(AuditEvent).filter_by(user_id=user.id).delete()
        db.commit()

    existing_tx = db.query(Transaction).filter_by(user_id=user.id).count()
    if existing_tx > 0 and not reset:
        return {"transactions": 0, "budgets": 0, "goals": 0, "runs": 0}

    tx_rows = build_synthetic_transactions()
    for row in tx_rows:
        db.add(Transaction(user_id=user.id, **row))

    budget_rows = build_synthetic_budgets()
    for b in budget_rows:
        db.add(Budget(user_id=user.id, **b))

    goal_rows = build_synthetic_goals()
    for g in goal_rows:
        db.add(Goal(user_id=user.id, **g))

    sample_run = {
        "monthly_surplus": 48970.0,
        "required_monthly_saving": 13333.33,
        "recommended_monthly_saving": 13333.33,
        "projected_savings": 160000.0,
        "shortfall": 0.0,
        "feasible": True,
        "message": "Goal appears feasible under the supplied assumptions.",
        "approval_required": True,
        "engine": "deterministic",
        "ai_summary": "Automate ₹13,333/month toward your Quantum AI Workstation Upgrade while trimming Food overage back under ₹10,000.",
        "action_steps": [
            "Automate ₹13,333 monthly transfer on salary day.",
            "Reduce Food dining spend by ₹1,200/month to restore budget compliance.",
            "Keep 20% surplus unallocated for liquidity resilience.",
        ],
        "risk_note": "Healthy cash-flow buffer maintained.",
        "trace": [
            {"agent": "Supervisor Core", "action": "Decompose goal-planning request", "output": "Profile → Expense → Budget → Goal → Risk → Compliance", "status": "completed"},
            {"agent": "Financial Profile", "action": "Calculate available cash flow", "output": "Monthly income ₹100,000.00; expenses ₹51,030.00", "status": "completed"},
            {"agent": "Goal Navigator", "action": "Compute required monthly contribution", "output": "₹13,333.33 for 12 months", "status": "completed"},
            {"agent": "Risk Sentinel", "action": "Stress-check cash-flow headroom", "output": "Suggested saving capped at 80% of positive surplus", "status": "completed"},
            {"agent": "Compliance Guardian", "action": "Apply decision-support and approval controls", "output": "User review required before acting", "status": "completed"},
        ],
    }
    db.add(AgentRun(user_id=user.id, task="goal_planning", status="completed", result_json=json.dumps(sample_run)))
    db.add(AuditEvent(user_id=user.id, action="demo.dataset.seeded", detail=f"transactions={len(tx_rows)};budgets={len(budget_rows)};goals={len(goal_rows)}"))
    db.commit()

    return {
        "transactions": len(tx_rows),
        "budgets": len(budget_rows),
        "goals": len(goal_rows),
        "runs": 1,
    }
