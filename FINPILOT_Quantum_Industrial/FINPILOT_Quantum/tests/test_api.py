import uuid
from datetime import date, timedelta
from fastapi.testclient import TestClient

from app.agents import workflow
from app.main import app
from app.rate_limit import limiter

client = TestClient(app)


def account():
    email = f"pbl-{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/auth/register",
        json={"name": "PBL Tester", "email": email, "password": "StrongPassword123!"},
    )
    assert r.status_code == 200
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def test_auth_and_user_scoped_finance_flow():
    h = account()
    assert client.get("/api/me", headers=h).status_code == 200
    tx = client.post("/api/transactions", headers=h, json={"description": "Metro recharge", "amount": 250, "kind": "expense"})
    assert tx.status_code == 200 and tx.json()["category"] == "Transport"
    assert client.get("/api/summary", headers=h).json()["transaction_count"] == 1
    assert client.delete(f"/api/transactions/{tx.json()['id']}", headers=h).status_code == 200
    assert client.get("/api/summary", headers=h).json()["transaction_count"] == 0


def test_plan_persists_trace_and_supports_approval():
    h = account()
    r = client.post(
        "/api/plan",
        headers=h,
        json={"monthly_income": 50000, "monthly_expenses": 25000, "target_amount": 120000, "months": 12},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["approval_required"] is True
    assert len(data["trace"]) >= 6
    run_id = data["run_id"]

    runs = client.get("/api/runs", headers=h).json()
    assert len(runs) == 1 and runs[0]["status"] == "completed"

    approved = client.post(f"/api/runs/{run_id}/approve", headers=h)
    assert approved.status_code == 200 and approved.json()["status"] == "approved"


def test_protected_route_rejects_anonymous_user():
    assert client.get("/api/summary").status_code == 401


def test_health_and_ai_status_endpoints():
    h_resp = client.get("/api/health")
    assert h_resp.status_code == 200
    assert "gemini" in h_resp.json()

    s_resp = client.get("/api/ai/status")
    assert s_resp.status_code == 200
    assert s_resp.json()["sdk"] == "google-genai"
    assert "Food" in s_resp.json()["categories"]


def test_transactions_filter_patch_recategorise_and_export(monkeypatch):
    h = account()
    tx1 = client.post("/api/transactions", headers=h, json={"description": "Salary credit", "amount": 75000, "kind": "income"}).json()
    tx2 = client.post("/api/transactions", headers=h, json={"description": "Mystery Vendor XYZ", "amount": 1200, "kind": "expense"}).json()
    assert tx1["category"] == "Income"
    assert tx2["category"] == "Other"

    # Search filter
    filtered = client.get("/api/transactions?q=Mystery", headers=h).json()["items"]
    assert len(filtered) == 1 and filtered[0]["id"] == tx2["id"]

    # Patch transaction
    patched = client.patch(f"/api/transactions/{tx2['id']}", headers=h, json={"amount": 1500}).json()
    assert patched["amount"] == 1500

    # AI recategorise
    monkeypatch.setattr(workflow, "is_gemini_configured", lambda: True)
    monkeypatch.setattr(workflow, "generate_json", lambda *args, **kwargs: {"Mystery Vendor XYZ": "Shopping"})
    recat = client.post("/api/transactions/recategorise", headers=h)
    assert recat.status_code == 200 and recat.json()["updated"] == 1

    # Export CSV
    csv_resp = client.get("/api/transactions/export", headers=h)
    assert csv_resp.status_code == 200
    assert "Mystery Vendor XYZ" in csv_resp.text


def test_budgets_utilization_and_goals_progress():
    h = account()
    month = date.today().strftime("%Y-%m")
    client.post("/api/transactions", headers=h, json={"description": "Swiggy lunch", "amount": 4500, "kind": "expense"})
    b = client.post("/api/budgets", headers=h, json={"category": "Food", "monthly_limit": 5000, "month": month})
    assert b.status_code == 200

    budgets = client.get("/api/budgets", headers=h).json()
    assert len(budgets) == 1
    assert budgets[0]["spent"] == 4500.0
    assert budgets[0]["status"] == "warning"

    assert client.delete(f"/api/budgets/{budgets[0]['id']}", headers=h).status_code == 200

    future = (date.today() + timedelta(days=180)).isoformat()
    g = client.post(
        "/api/goals",
        headers=h,
        json={"title": "Emergency Reserve", "target_amount": 100000, "current_amount": 20000, "target_date": future},
    ).json()
    assert g["progress"] == 20.0

    updated = client.patch(f"/api/goals/{g['id']}", headers=h, json={"add_amount": 30000}).json()
    assert updated["current_amount"] == 50000
    assert updated["progress"] == 50.0
    assert client.delete(f"/api/goals/{g['id']}", headers=h).status_code == 200


def test_ai_chat_insights_and_categorise_endpoints(monkeypatch):
    h = account()
    client.post("/api/transactions", headers=h, json={"description": "Monthly salary", "amount": 90000, "kind": "income"})
    client.post("/api/transactions", headers=h, json={"description": "Zomato dinner", "amount": 1800, "kind": "expense"})

    monkeypatch.setattr(workflow, "is_gemini_configured", lambda: True)
    monkeypatch.setattr(workflow, "generate_text", lambda *args, **kwargs: "You saved 98.0% of your income so far.")
    monkeypatch.setattr(
        workflow,
        "generate_json",
        lambda *args, **kwargs: {
            "headline": "Strong surplus with low Food spend.",
            "insights": [{"title": "High savings buffer", "detail": "Surplus exceeds 90%.", "priority": "low"}],
            "next_best_action": "Allocate surplus into an emergency goal.",
        },
    )

    chat = client.post("/api/ai/chat", headers=h, json={"message": "Summarize my cash flow"})
    assert chat.status_code == 200
    assert chat.json()["engine"] == "gemini"

    insights = client.get("/api/ai/insights", headers=h)
    assert insights.status_code == 200
    assert insights.json()["engine"] == "gemini"
    assert insights.json()["health_score"] >= 50

    cat = client.post("/api/ai/categorise", headers=h, json={"description": "Swiggy order"})
    assert cat.status_code == 200 and cat.json()["category"] == "Food"


def test_demo_login_and_synthetic_seed():
    r = client.post("/api/demo/login", json={"reset": True})
    assert r.status_code == 200
    data = r.json()
    assert data["user"]["email"] == "demo@finpilot.quantum"
    assert data["seeded"]["transactions"] >= 45
    assert data["seeded"]["budgets"] == 5
    assert data["seeded"]["goals"] == 4

    h = {"Authorization": "Bearer " + data["access_token"]}
    summary = client.get("/api/summary", headers=h).json()
    assert summary["transaction_count"] >= 45
    assert len(summary["monthly_trend"]) == 6
    budgets = client.get("/api/budgets", headers=h).json()
    assert any(b["status"] == "exceeded" for b in budgets)
    assert any(b["status"] == "warning" for b in budgets)


def test_request_id_security_headers_and_health_v3():
    r = client.get("/api/health", headers={"X-Request-ID": "trace-abc-123"})
    assert r.status_code == 200
    assert r.headers["X-Request-ID"] == "trace-abc-123"
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    body = r.json()
    assert body["version"] == "3.0.0"
    assert body["database"] == "connected"
    assert body["uptime_seconds"] >= 0


def test_csv_formula_injection_defense_and_dedup_import():
    h = account()
    r = client.post("/api/transactions", headers=h, json={"description": "=CMD|'/C calc'!A0", "amount": 100, "kind": "expense"})
    assert r.status_code == 200
    csv_out = client.get("/api/transactions/export", headers=h).text
    assert "'=CMD" in csv_out

    csv_payload = "date,description,amount,type,category\n2026-11-01,Internet bill,999,expense,Utilities\n"
    first = client.post("/api/transactions/import", headers=h, files={"file": ("s.csv", csv_payload, "text/csv")})
    assert first.status_code == 200 and first.json()["imported"] == 1
    second = client.post("/api/transactions/import", headers=h, files={"file": ("s.csv", csv_payload, "text/csv")})
    assert second.status_code == 200 and second.json()["imported"] == 0 and second.json()["duplicates_skipped"] == 1


def test_analytics_overview_and_wealth_simulator():
    demo = client.post("/api/demo/login", json={"reset": True}).json()
    h = {"Authorization": "Bearer " + demo["access_token"]}

    overview = client.get("/api/analytics/overview", headers=h)
    assert overview.status_code == 200
    ov = overview.json()
    assert ov["months_observed"] == 6
    assert ov["recurring"]["monthly_committed"] > 0
    assert ov["avg_monthly_burn"] > 0
    assert ov["runway_months"] > 0

    sim = client.post(
        "/api/analytics/simulate",
        headers=h,
        json={
            "initial_amount": 50000,
            "monthly_contribution": 15000,
            "months": 36,
            "annual_return_pct": 10.0,
            "annual_inflation_pct": 5.0,
            "target_amount": 500000,
        },
    )
    assert sim.status_code == 200
    s = sim.json()
    assert s["final_nominal"] > s["total_contributed"]
    assert s["final_real"] < s["final_nominal"]
    assert s["target_reached_month"] is not None
    assert len(s["series"]) >= 4


def test_account_export_and_password_rotation():
    email = f"rot-{uuid.uuid4().hex[:8]}@example.com"
    reg = client.post("/api/auth/register", json={"name": "Rotate User", "email": email, "password": "OldPassword123!"})
    h = {"Authorization": "Bearer " + reg.json()["access_token"]}

    exp = client.get("/api/account/export", headers=h)
    assert exp.status_code == 200
    assert exp.json()["user"]["email"] == email
    assert "password_hash" not in exp.json()["user"]

    bad = client.post("/api/account/password", headers=h, json={"current_password": "WrongPassword123!", "new_password": "NewPassword456!"})
    assert bad.status_code == 401

    ok = client.post("/api/account/password", headers=h, json={"current_password": "OldPassword123!", "new_password": "NewPassword456!"})
    assert ok.status_code == 200 and ok.json()["updated"] is True

    login_new = client.post("/api/auth/login", json={"email": email, "password": "NewPassword456!"})
    assert login_new.status_code == 200


def test_rate_limiter_enforces_429(monkeypatch):
    limiter.reset()
    monkeypatch.setenv("DISABLE_RATE_LIMIT", "0")
    monkeypatch.setenv("RATE_LIMIT_AUTH_PER_MIN", "2")
    try:
        for _ in range(2):
            r = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrongpassword"})
            assert r.status_code == 401
        blocked = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrongpassword"})
        assert blocked.status_code == 429
        assert "Retry-After" in blocked.headers
    finally:
        limiter.reset()


def test_login_and_register_pages_served():
    for path in ("/login", "/register"):
        r = client.get(path)
        assert r.status_code == 200
        assert 'id="loginForm"' in r.text
