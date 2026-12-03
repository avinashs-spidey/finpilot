import csv
import io
import json
import logging
import os
import secrets
import time
import uuid
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from .agents.gemini_client import get_gemini_status, is_gemini_configured
from .agents.workflow import (
    CATEGORIES,
    categorise,
    categorise_batch,
    generate_financial_insights,
    get_agents,
    run_copilot_chat,
    run_goal_workflow,
)
from .analytics import compute_cashflow_analytics, simulate_wealth_projection
from .database import Base, engine, get_db
from .demo_data import DEMO_EMAIL, DEMO_NAME, seed_user_demo_data
from .models import AgentRun, AuditEvent, Budget, Goal, Transaction, User
from .rate_limit import enforce_rate_limit
from .security import create_token, get_current_user, hash_password, verify_password

ROOT = Path(__file__).resolve().parents[1]
STARTED_AT = time.monotonic()
http_logger = logging.getLogger("finpilot.http")
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="FINPILOT Quantum API",
    version="3.0.0",
    description="Industrial personal finance decision-support platform powered by Gemini AI, deterministic risk guardrails, and cash-flow analytics",
)

origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://127.0.0.1:8000,http://localhost:8000").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    expose_headers=["X-Request-ID", "Retry-After"],
)


@app.middleware("http")
async def observability_and_security_headers(request: Request, call_next):
    req_id = request.headers.get("X-Request-ID", "").strip()
    if not req_id or len(req_id) > 64 or not req_id.replace("-", "").isalnum():
        req_id = uuid.uuid4().hex[:16]
    request.state.request_id = req_id
    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = round((time.perf_counter() - start) * 1000, 2)
    response.headers["X-Request-ID"] = req_id
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    http_logger.info(
        "request_id=%s method=%s path=%s status=%s duration_ms=%s",
        req_id,
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    req_id = getattr(request.state, "request_id", uuid.uuid4().hex[:16])
    http_logger.exception("Unhandled error request_id=%s path=%s", req_id, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "request_id": req_id},
        headers={"X-Request-ID": req_id},
    )


app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=10, max_length=128)


class LoginIn(BaseModel):
    email: str
    password: str


class TransactionIn(BaseModel):
    description: str = Field(min_length=1, max_length=240)
    amount: float = Field(gt=0, le=100_000_000)
    kind: str = Field(default="expense", pattern="^(expense|income)$")
    category: str | None = Field(default=None, max_length=80)
    occurred_on: date = Field(default_factory=date.today)


class TransactionPatchIn(BaseModel):
    description: str | None = Field(default=None, min_length=1, max_length=240)
    amount: float | None = Field(default=None, gt=0, le=100_000_000)
    kind: str | None = Field(default=None, pattern="^(expense|income)$")
    category: str | None = Field(default=None, min_length=1, max_length=80)
    occurred_on: date | None = None


class GoalIn(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    target_amount: float = Field(gt=0, le=1_000_000_000)
    current_amount: float = Field(default=0, ge=0)
    target_date: date


class GoalPatchIn(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=120)
    target_amount: float | None = Field(default=None, gt=0, le=1_000_000_000)
    current_amount: float | None = Field(default=None, ge=0)
    add_amount: float | None = Field(default=None, gt=0, le=1_000_000_000)
    target_date: date | None = None
    status: str | None = Field(default=None, pattern="^(active|completed|paused)$")


class BudgetIn(BaseModel):
    category: str = Field(min_length=1, max_length=80)
    monthly_limit: float = Field(gt=0, le=100_000_000)
    month: str = Field(pattern=r"^\d{4}-\d{2}$")


class PlanIn(BaseModel):
    monthly_income: float = Field(gt=0)
    monthly_expenses: float = Field(ge=0)
    target_amount: float = Field(gt=0)
    months: int = Field(ge=1, le=600)


class ChatMessageIn(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(min_length=1, max_length=2000)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    history: list[ChatMessageIn] = Field(default_factory=list, max_length=12)


class CategoriseIn(BaseModel):
    description: str = Field(min_length=1, max_length=240)


class DemoSeedIn(BaseModel):
    reset: bool = False


class SimulateIn(BaseModel):
    initial_amount: float = Field(default=0, ge=0, le=1_000_000_000)
    monthly_contribution: float = Field(gt=0, le=100_000_000)
    months: int = Field(ge=1, le=600)
    annual_return_pct: float = Field(default=8.0, ge=0, le=30)
    annual_inflation_pct: float = Field(default=5.0, ge=0, le=20)
    target_amount: float | None = Field(default=None, gt=0, le=1_000_000_000)


class PasswordChangeIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)


def audit(db: Session, user: User, action: str, detail: str = "") -> None:
    db.add(AuditEvent(user_id=user.id, action=action, detail=detail[:500]))
    db.commit()


def month_key() -> str:
    return date.today().strftime("%Y-%m")


def tx_dict(t: Transaction) -> dict[str, Any]:
    return {
        "id": t.id,
        "date": t.occurred_on.isoformat(),
        "description": t.description,
        "category": t.category,
        "amount": t.amount,
        "kind": t.kind,
        "source": t.source,
    }


def goal_dict(g: Goal) -> dict[str, Any]:
    today = date.today()
    days_left = max(0, (g.target_date - today).days)
    months_left = max(1, round(days_left / 30.4)) if days_left > 0 else 1
    remaining = max(0.0, g.target_amount - g.current_amount)
    progress = round(min(100.0, g.current_amount / g.target_amount * 100), 1) if g.target_amount else 0.0
    return {
        "id": g.id,
        "title": g.title,
        "target_amount": g.target_amount,
        "current_amount": g.current_amount,
        "remaining_amount": round(remaining, 2),
        "target_date": g.target_date.isoformat(),
        "status": g.status,
        "progress": progress,
        "days_remaining": days_left,
        "required_monthly_pace": round(remaining / months_left, 2) if remaining > 0 else 0.0,
    }


def _spent_by_month_category(txs: list[Transaction]) -> dict[tuple[str, str], float]:
    spent: dict[tuple[str, str], float] = {}
    for t in txs:
        if t.kind == "expense":
            key = (t.occurred_on.strftime("%Y-%m"), t.category)
            spent[key] = spent.get(key, 0.0) + t.amount
    return spent


def _budget_dict(b: Budget, spent_lookup: dict[tuple[str, str], float]) -> dict[str, Any]:
    spent_amt = round(spent_lookup.get((b.month, b.category), 0.0), 2)
    remaining = round(b.monthly_limit - spent_amt, 2)
    utilization = round((spent_amt / b.monthly_limit * 100), 1) if b.monthly_limit else 0.0
    status = "exceeded" if spent_amt > b.monthly_limit else ("warning" if utilization >= 80 else "ok")
    return {
        "id": b.id,
        "category": b.category,
        "monthly_limit": b.monthly_limit,
        "limit": b.monthly_limit,
        "month": b.month,
        "spent": spent_amt,
        "remaining": remaining,
        "utilization": utilization,
        "status": status,
    }


def _build_user_finance_context(db: Session, user: User) -> dict[str, Any]:
    txs = (
        db.query(Transaction)
        .filter_by(user_id=user.id)
        .order_by(Transaction.occurred_on.desc(), Transaction.id.desc())
        .all()
    )
    inc = sum(t.amount for t in txs if t.kind == "income")
    exp = sum(t.amount for t in txs if t.kind == "expense")

    cats: dict[str, float] = {}
    monthly_map: dict[str, dict[str, float]] = {}
    for t in txs:
        ym = t.occurred_on.strftime("%Y-%m")
        bucket = monthly_map.setdefault(ym, {"income": 0.0, "expenses": 0.0})
        if t.kind == "income":
            bucket["income"] += t.amount
        else:
            bucket["expenses"] += t.amount
            cats[t.category] = cats.get(t.category, 0.0) + t.amount

    monthly_trend = [
        {
            "month": ym,
            "income": round(vals["income"], 2),
            "expenses": round(vals["expenses"], 2),
            "net": round(vals["income"] - vals["expenses"], 2),
        }
        for ym, vals in sorted(monthly_map.items())[-6:]
    ]

    spent_lookup = _spent_by_month_category(txs)
    current_month = month_key()
    current_budgets = db.query(Budget).filter_by(user_id=user.id, month=current_month).all()
    budget_state = [_budget_dict(b, spent_lookup) for b in current_budgets]
    goal_models = db.query(Goal).filter_by(user_id=user.id).order_by(Goal.target_date.asc()).all()
    goals_list = [goal_dict(g) for g in goal_models]
    analytics = compute_cashflow_analytics(txs, goal_models, current_month)

    return {
        "income": round(inc, 2),
        "expenses": round(exp, 2),
        "net_cashflow": round(inc - exp, 2),
        "savings_rate": round((inc - exp) / inc * 100, 1) if inc else 0.0,
        "categories": [
            {
                "category": k,
                "amount": round(v, 2),
                "share": round(v / exp * 100, 1) if exp else 0.0,
            }
            for k, v in sorted(cats.items(), key=lambda x: -x[1])
        ],
        "monthly_trend": monthly_trend,
        "budgets": budget_state,
        "goals": goals_list,
        "analytics": analytics,
        "transaction_count": len(txs),
        "recent_transactions": [tx_dict(t) for t in txs[:8]],
    }


@app.get("/", response_class=HTMLResponse)
def home():
    return (ROOT / "static" / "index.html").read_text(encoding="utf-8")


@app.get("/login", response_class=HTMLResponse)
@app.get("/register", response_class=HTMLResponse)
def login_page():
    return (ROOT / "static" / "login.html").read_text(encoding="utf-8")


@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    db_status = "connected"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"
    agents_list = get_agents()
    return {
        "status": "healthy" if db_status == "connected" else "degraded",
        "service": "FINPILOT Quantum",
        "version": "3.0.0",
        "environment": os.getenv("ENVIRONMENT", "development"),
        "uptime_seconds": round(time.monotonic() - STARTED_AT, 1),
        "agents": len(agents_list),
        "database": db_status,
        "gemini": get_gemini_status(),
    }


@app.get("/api/ai/status")
def ai_status():
    return {**get_gemini_status(), "categories": CATEGORIES}


@app.post("/api/auth/register")
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    enforce_rate_limit(request, "auth", 20, "RATE_LIMIT_AUTH_PER_MIN")
    email = body.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(422, "Enter a valid email address")
    if db.query(User).filter_by(email=email).first():
        raise HTTPException(409, "Email already registered")
    u = User(name=body.name.strip(), email=email, password_hash=hash_password(body.password))
    db.add(u)
    db.commit()
    db.refresh(u)
    audit(db, u, "account.registered")
    return {
        "access_token": create_token(u.id),
        "token_type": "bearer",
        "user": {"id": u.id, "name": u.name, "email": u.email},
    }


@app.post("/api/auth/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    enforce_rate_limit(request, "auth", 20, "RATE_LIMIT_AUTH_PER_MIN")
    u = db.query(User).filter_by(email=body.email.strip().lower()).first()
    if not u or not verify_password(body.password, u.password_hash):
        raise HTTPException(401, "Incorrect email or password")
    audit(db, u, "account.login")
    return {
        "access_token": create_token(u.id),
        "token_type": "bearer",
        "user": {"id": u.id, "name": u.name, "email": u.email},
    }


@app.post("/api/demo/login")
def demo_login(body: DemoSeedIn = DemoSeedIn(), db: Session = Depends(get_db)):
    u = db.query(User).filter_by(email=DEMO_EMAIL).first()
    if not u:
        u = User(name=DEMO_NAME, email=DEMO_EMAIL, password_hash=hash_password(secrets.token_urlsafe(24)))
        db.add(u)
        db.commit()
        db.refresh(u)
    seeded = seed_user_demo_data(db, u, reset=body.reset)
    audit(db, u, "demo.session.started", f"reset={body.reset}")
    return {
        "access_token": create_token(u.id),
        "token_type": "bearer",
        "user": {"id": u.id, "name": u.name, "email": u.email},
        "seeded": seeded,
    }


@app.post("/api/demo/seed")
def demo_seed(body: DemoSeedIn = DemoSeedIn(), db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    seeded = seed_user_demo_data(db, u, reset=body.reset)
    return {"seeded": seeded}


@app.get("/api/me")
def me(u: User = Depends(get_current_user)):
    return {"id": u.id, "name": u.name, "email": u.email}


@app.get("/api/agents")
def agents(u: User = Depends(get_current_user)):
    return {
        "agents": get_agents(),
        "gemini": get_gemini_status(),
        "orchestration": "supervisor-sequenced workflow with Gemini synthesis, risk constraints, and approval gate",
    }


@app.post("/api/transactions")
def add_transaction(body: TransactionIn, db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    category = (body.category or "").strip() or categorise(body.description, use_ai=True)
    t = Transaction(
        user_id=u.id,
        description=body.description.strip(),
        amount=body.amount,
        kind=body.kind,
        category=category[:80],
        occurred_on=body.occurred_on,
    )
    db.add(t)
    db.commit()
    db.refresh(t)
    audit(db, u, "transaction.created", f"transaction_id={t.id};category={t.category}")
    return tx_dict(t)


@app.get("/api/transactions")
def list_transactions(
    limit: int = 100,
    q: str | None = None,
    category: str | None = None,
    kind: str | None = None,
    month: str | None = None,
    db: Session = Depends(get_db),
    u: User = Depends(get_current_user),
):
    if limit < 1 or limit > 500:
        raise HTTPException(422, "limit must be between 1 and 500")
    query = db.query(Transaction).filter_by(user_id=u.id)
    if category:
        query = query.filter(Transaction.category == category)
    if kind in ("income", "expense"):
        query = query.filter(Transaction.kind == kind)
    if q:
        query = query.filter(Transaction.description.ilike(f"%{q.strip()}%"))
    items = query.order_by(Transaction.occurred_on.desc(), Transaction.id.desc()).limit(limit).all()
    if month:
        items = [t for t in items if t.occurred_on.strftime("%Y-%m") == month]
    return {"items": [tx_dict(t) for t in items]}


@app.patch("/api/transactions/{transaction_id}")
def update_transaction(
    transaction_id: int,
    body: TransactionPatchIn,
    db: Session = Depends(get_db),
    u: User = Depends(get_current_user),
):
    t = db.query(Transaction).filter_by(id=transaction_id, user_id=u.id).first()
    if not t:
        raise HTTPException(404, "Transaction not found")
    if body.description is not None:
        t.description = body.description.strip()
    if body.amount is not None:
        t.amount = body.amount
    if body.kind is not None:
        t.kind = body.kind
    if body.category is not None:
        t.category = body.category.strip()
    if body.occurred_on is not None:
        t.occurred_on = body.occurred_on
    db.commit()
    db.refresh(t)
    audit(db, u, "transaction.updated", f"transaction_id={t.id}")
    return tx_dict(t)


@app.delete("/api/transactions/{transaction_id}")
def delete_transaction(transaction_id: int, db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    t = db.query(Transaction).filter_by(id=transaction_id, user_id=u.id).first()
    if not t:
        raise HTTPException(404, "Transaction not found")
    db.delete(t)
    db.commit()
    audit(db, u, "transaction.deleted", f"transaction_id={transaction_id}")
    return {"deleted": True, "id": transaction_id}


@app.post("/api/transactions/recategorise")
def recategorise_other_transactions(db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    unknowns = db.query(Transaction).filter_by(user_id=u.id, category="Other").all()
    if not unknowns:
        return {"updated": 0, "engine": "gemini" if is_gemini_configured() else "rules"}
    predicted = categorise_batch([t.description for t in unknowns], use_ai=True)
    updated = 0
    for tx, cat in zip(unknowns, predicted):
        if cat and cat != tx.category:
            tx.category = cat[:80]
            updated += 1
    db.commit()
    audit(db, u, "transactions.recategorised", f"updated={updated}")
    return {"updated": updated, "engine": "gemini" if is_gemini_configured() else "rules"}


def _safe_csv_cell(val: Any) -> str:
    """Neutralize spreadsheet formula-injection prefixes (OWASP CSV Injection defense)."""
    s = str(val if val is not None else "")
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


@app.get("/api/transactions/export")
def export_transactions_csv(db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    txs = (
        db.query(Transaction)
        .filter_by(user_id=u.id)
        .order_by(Transaction.occurred_on.desc(), Transaction.id.desc())
        .all()
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["date", "description", "amount", "type", "category"])
    for t in txs:
        writer.writerow([t.occurred_on.isoformat(), _safe_csv_cell(t.description), t.amount, t.kind, _safe_csv_cell(t.category)])
    buf.seek(0)
    audit(db, u, "transactions.exported", f"rows={len(txs)}")
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="finpilot_transactions.csv"'},
    )


@app.post("/api/transactions/import")
async def import_csv(file: UploadFile = File(...), db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(415, "Upload a CSV file")
    raw = await file.read()
    if len(raw) > 5_000_000:
        raise HTTPException(413, "CSV must be smaller than 5 MB")
    try:
        rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    except Exception:
        raise HTTPException(400, "Could not read CSV")
    if not rows:
        raise HTTPException(400, "CSV contains no transaction rows")

    existing_keys = {
        (t.occurred_on, t.description.strip().lower(), round(float(t.amount), 2), t.kind)
        for t in db.query(Transaction).filter_by(user_id=u.id).all()
    }

    parsed: list[dict[str, Any]] = []
    needs_ai_indices: list[int] = []
    duplicates_skipped = 0
    for row in rows:
        desc = (row.get("description") or row.get("Description") or row.get("merchant") or "Imported transaction").strip()
        try:
            amount = float(row.get("amount") or row.get("Amount") or 0)
        except (TypeError, ValueError):
            continue
        if amount <= 0:
            continue
        rawdate = row.get("date") or row.get("Date") or date.today().isoformat()
        try:
            d = date.fromisoformat(rawdate[:10])
        except ValueError:
            d = date.today()
        kind = (row.get("type") or row.get("kind") or "expense").lower()
        if kind not in ("income", "expense"):
            kind = "expense"
        dedup_key = (d, desc[:240].lower(), round(amount, 2), kind)
        if dedup_key in existing_keys:
            duplicates_skipped += 1
            continue
        existing_keys.add(dedup_key)

        explicit_cat = (row.get("category") or "").strip()
        if not explicit_cat:
            needs_ai_indices.append(len(parsed))
        parsed.append({"desc": desc[:240], "amount": amount, "kind": kind, "cat": explicit_cat, "date": d})

    if needs_ai_indices:
        predicted = categorise_batch([parsed[i]["desc"] for i in needs_ai_indices], use_ai=True)
        for idx, cat in zip(needs_ai_indices, predicted):
            parsed[idx]["cat"] = cat

    for item in parsed:
        db.add(
            Transaction(
                user_id=u.id,
                description=item["desc"],
                amount=item["amount"],
                kind=item["kind"],
                category=(item["cat"] or "Other")[:80],
                occurred_on=item["date"],
                source="csv",
            )
        )
    db.commit()
    added = len(parsed)
    audit(db, u, "transactions.imported", f"rows={added};duplicates={duplicates_skipped}")
    return {"imported": added, "duplicates_skipped": duplicates_skipped, "skipped": len(rows) - added}


@app.get("/api/summary")
def summary(db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    ctx = _build_user_finance_context(db, u)
    return {
        "income": ctx["income"],
        "expenses": ctx["expenses"],
        "net_cashflow": ctx["net_cashflow"],
        "savings_rate": ctx["savings_rate"],
        "categories": ctx["categories"],
        "monthly_trend": ctx["monthly_trend"],
        "budgets": ctx["budgets"],
        "transaction_count": ctx["transaction_count"],
    }


@app.post("/api/budgets")
def save_budget(body: BudgetIn, db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    cat = body.category.strip()
    b = db.query(Budget).filter_by(user_id=u.id, category=cat, month=body.month).first()
    if b:
        b.monthly_limit = body.monthly_limit
    else:
        b = Budget(user_id=u.id, category=cat, monthly_limit=body.monthly_limit, month=body.month)
        db.add(b)
    db.commit()
    db.refresh(b)
    audit(db, u, "budget.saved", f"budget_id={b.id}")
    return {"id": b.id, "category": b.category, "monthly_limit": b.monthly_limit, "month": b.month}


@app.get("/api/budgets")
def budgets(db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    txs = db.query(Transaction).filter_by(user_id=u.id, kind="expense").all()
    spent_lookup = _spent_by_month_category(txs)
    rows = db.query(Budget).filter_by(user_id=u.id).order_by(Budget.month.desc(), Budget.category.asc()).all()
    return [_budget_dict(b, spent_lookup) for b in rows]


@app.delete("/api/budgets/{budget_id}")
def delete_budget(budget_id: int, db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    b = db.query(Budget).filter_by(id=budget_id, user_id=u.id).first()
    if not b:
        raise HTTPException(404, "Budget not found")
    db.delete(b)
    db.commit()
    audit(db, u, "budget.deleted", f"budget_id={budget_id}")
    return {"deleted": True, "id": budget_id}


@app.post("/api/goals")
def save_goal(body: GoalIn, db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    if body.target_date <= date.today():
        raise HTTPException(422, "Target date must be in the future")
    status = "completed" if body.current_amount >= body.target_amount else "active"
    g = Goal(
        user_id=u.id,
        title=body.title.strip(),
        target_amount=body.target_amount,
        current_amount=body.current_amount,
        target_date=body.target_date,
        status=status,
    )
    db.add(g)
    db.commit()
    db.refresh(g)
    audit(db, u, "goal.created", f"goal_id={g.id}")
    return goal_dict(g)


@app.get("/api/goals")
def goals(db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    rows = db.query(Goal).filter_by(user_id=u.id).order_by(Goal.target_date.asc()).all()
    return [goal_dict(g) for g in rows]


@app.patch("/api/goals/{goal_id}")
def update_goal(goal_id: int, body: GoalPatchIn, db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    g = db.query(Goal).filter_by(id=goal_id, user_id=u.id).first()
    if not g:
        raise HTTPException(404, "Goal not found")
    if body.title is not None:
        g.title = body.title.strip()
    if body.target_amount is not None:
        g.target_amount = body.target_amount
    if body.current_amount is not None:
        g.current_amount = body.current_amount
    if body.add_amount is not None:
        g.current_amount = round(g.current_amount + body.add_amount, 2)
    if body.target_date is not None:
        if body.target_date <= date.today():
            raise HTTPException(422, "Target date must be in the future")
        g.target_date = body.target_date
    if body.status is not None:
        g.status = body.status
    elif g.current_amount >= g.target_amount:
        g.status = "completed"
    db.commit()
    db.refresh(g)
    audit(db, u, "goal.updated", f"goal_id={g.id};current={g.current_amount}")
    return goal_dict(g)


@app.delete("/api/goals/{goal_id}")
def delete_goal(goal_id: int, db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    g = db.query(Goal).filter_by(id=goal_id, user_id=u.id).first()
    if not g:
        raise HTTPException(404, "Goal not found")
    db.delete(g)
    db.commit()
    audit(db, u, "goal.deleted", f"goal_id={goal_id}")
    return {"deleted": True, "id": goal_id}


@app.post("/api/plan")
def plan(body: PlanIn, request: Request, db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    enforce_rate_limit(request, "ai", 30, "RATE_LIMIT_AI_PER_MIN")
    ctx = _build_user_finance_context(db, u)
    compact_ctx = {
        "top_categories": ctx["categories"][:4],
        "active_budgets": len(ctx["budgets"]),
        "active_goals": len(ctx["goals"]),
    }
    result = run_goal_workflow(body.monthly_income, body.monthly_expenses, body.target_amount, body.months, user_context=compact_ctx)
    run = AgentRun(user_id=u.id, task="goal_planning", status="completed", result_json=json.dumps(result))
    db.add(run)
    db.commit()
    db.refresh(run)
    audit(db, u, "agent.workflow.completed", f"run_id={run.id};engine={result.get('engine')}")
    return {"run_id": run.id, "status": run.status, **result}


@app.post("/api/runs/{run_id}/approve")
def approve_run(run_id: int, db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    run = db.query(AgentRun).filter_by(id=run_id, user_id=u.id).first()
    if not run:
        raise HTTPException(404, "Agent run not found")
    run.status = "approved"
    db.commit()
    db.refresh(run)
    audit(db, u, "agent.workflow.approved", f"run_id={run.id}")
    return {"id": run.id, "status": run.status}


@app.get("/api/analytics/overview")
def analytics_overview(db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    txs = db.query(Transaction).filter_by(user_id=u.id).all()
    goal_models = db.query(Goal).filter_by(user_id=u.id).all()
    return compute_cashflow_analytics(txs, goal_models, month_key())


@app.post("/api/analytics/simulate")
def analytics_simulate(body: SimulateIn, db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    result = simulate_wealth_projection(
        initial_amount=body.initial_amount,
        monthly_contribution=body.monthly_contribution,
        months=body.months,
        annual_return_pct=body.annual_return_pct,
        annual_inflation_pct=body.annual_inflation_pct,
        target_amount=body.target_amount,
    )
    audit(db, u, "analytics.simulated", f"months={body.months};monthly={body.monthly_contribution}")
    return result


@app.get("/api/account/export")
def account_export(db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    ctx = _build_user_finance_context(db, u)
    txs = db.query(Transaction).filter_by(user_id=u.id).order_by(Transaction.occurred_on.desc()).all()
    budgets_rows = db.query(Budget).filter_by(user_id=u.id).all()
    runs_rows = db.query(AgentRun).filter_by(user_id=u.id).order_by(AgentRun.id.desc()).all()
    audit_rows = db.query(AuditEvent).filter_by(user_id=u.id).order_by(AuditEvent.id.desc()).all()
    audit(db, u, "account.exported")
    payload = {
        "exported_at": date.today().isoformat(),
        "user": {"id": u.id, "name": u.name, "email": u.email, "created_at": u.created_at.isoformat()},
        "summary": {k: ctx[k] for k in ("income", "expenses", "net_cashflow", "savings_rate", "analytics")},
        "transactions": [tx_dict(t) for t in txs],
        "budgets": [{"id": b.id, "category": b.category, "monthly_limit": b.monthly_limit, "month": b.month} for b in budgets_rows],
        "goals": ctx["goals"],
        "agent_runs": [{"id": r.id, "task": r.task, "status": r.status, "created_at": r.created_at.isoformat(), "result": json.loads(r.result_json)} for r in runs_rows],
        "audit_events": [{"action": a.action, "detail": a.detail, "created_at": a.created_at.isoformat()} for a in audit_rows],
    }
    return JSONResponse(
        content=payload,
        headers={"Content-Disposition": 'attachment; filename="finpilot_workspace_export.json"'},
    )


@app.post("/api/account/password")
def change_password(body: PasswordChangeIn, request: Request, db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    enforce_rate_limit(request, "auth", 20, "RATE_LIMIT_AUTH_PER_MIN")
    if not verify_password(body.current_password, u.password_hash):
        raise HTTPException(401, "Current password is incorrect")
    u.password_hash = hash_password(body.new_password)
    db.commit()
    audit(db, u, "account.password.changed")
    return {"updated": True}


@app.post("/api/ai/chat")
def ai_chat(body: ChatIn, request: Request, db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    enforce_rate_limit(request, "ai", 30, "RATE_LIMIT_AI_PER_MIN")
    ctx = _build_user_finance_context(db, u)
    history = [{"role": m.role, "content": m.content} for m in body.history]
    result = run_copilot_chat(body.message.strip(), ctx, history=history)
    run = AgentRun(
        user_id=u.id,
        task="gemini_copilot",
        status="completed",
        result_json=json.dumps({"question": body.message.strip()[:200], **result}),
    )
    db.add(run)
    db.commit()
    audit(db, u, "ai.copilot.queried", f"engine={result.get('engine')}")
    return {
        **result,
        "context_summary": {
            "transaction_count": ctx["transaction_count"],
            "budget_count": len(ctx["budgets"]),
            "goal_count": len(ctx["goals"]),
            "savings_rate": ctx["savings_rate"],
        },
    }


@app.get("/api/ai/insights")
def ai_insights(request: Request, db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    enforce_rate_limit(request, "ai", 30, "RATE_LIMIT_AI_PER_MIN")
    ctx = _build_user_finance_context(db, u)
    insights = generate_financial_insights(ctx)
    audit(db, u, "ai.insights.generated", f"engine={insights.get('engine')}")
    return insights


@app.post("/api/ai/categorise")
def ai_categorise(body: CategoriseIn, request: Request, u: User = Depends(get_current_user)):
    enforce_rate_limit(request, "ai", 30, "RATE_LIMIT_AI_PER_MIN")
    cat = categorise(body.description.strip(), use_ai=True)
    return {
        "description": body.description.strip(),
        "category": cat,
        "engine": "gemini+rules" if is_gemini_configured() else "rules",
    }


@app.get("/api/runs")
def runs(db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    rows = db.query(AgentRun).filter_by(user_id=u.id).order_by(AgentRun.id.desc()).limit(50).all()
    return [
        {"id": r.id, "task": r.task, "status": r.status, "created_at": r.created_at.isoformat(), "result": json.loads(r.result_json)}
        for r in rows
    ]


@app.get("/api/audit")
def audit_log(db: Session = Depends(get_db), u: User = Depends(get_current_user)):
    rows = db.query(AuditEvent).filter_by(user_id=u.id).order_by(AuditEvent.id.desc()).limit(100).all()
    return [{"action": a.action, "detail": a.detail, "created_at": a.created_at.isoformat()} for a in rows]
