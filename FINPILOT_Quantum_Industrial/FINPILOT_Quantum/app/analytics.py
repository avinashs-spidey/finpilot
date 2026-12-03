from collections import defaultdict
from statistics import mean
from typing import Any


def detect_recurring_expenses(transactions: list[Any]) -> dict[str, Any]:
    """Identify recurring monthly expenses appearing across 2+ distinct months."""
    grouped: dict[str, list[Any]] = defaultdict(list)
    for tx in transactions:
        if getattr(tx, "kind", "expense") != "expense":
            continue
        key = " ".join(str(tx.description).strip().lower().split())
        if key:
            grouped[key].append(tx)

    recurring: list[dict[str, Any]] = []
    for rows in grouped.values():
        months = sorted({tx.occurred_on.strftime("%Y-%m") for tx in rows})
        if len(months) < 2:
            continue
        amounts = [float(tx.amount) for tx in rows]
        avg_amt = mean(amounts)
        if avg_amt <= 0:
            continue
        # Require reasonable amount consistency to distinguish recurring bills from ad-hoc merchants.
        if max(amounts) > min(amounts) * 1.45:
            continue
        latest = max(rows, key=lambda r: r.occurred_on)
        recurring.append({
            "description": latest.description,
            "category": latest.category,
            "avg_amount": round(avg_amt, 2),
            "occurrences": len(rows),
            "months": len(months),
            "last_date": latest.occurred_on.isoformat(),
        })

    recurring.sort(key=lambda r: -r["avg_amount"])
    monthly_committed = round(sum(r["avg_amount"] for r in recurring), 2)
    return {"items": recurring[:10], "monthly_committed": monthly_committed}


def detect_spending_anomalies(transactions: list[Any], current_month: str) -> list[dict[str, Any]]:
    """Flag categories whose current-month spend exceeds historical monthly average by >=20%."""
    cat_month: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for tx in transactions:
        if getattr(tx, "kind", "expense") != "expense":
            continue
        ym = tx.occurred_on.strftime("%Y-%m")
        cat_month[tx.category][ym] += float(tx.amount)

    anomalies: list[dict[str, Any]] = []
    for category, month_totals in cat_month.items():
        current_val = month_totals.get(current_month, 0.0)
        prior_vals = [amt for ym, amt in month_totals.items() if ym < current_month]
        if current_val <= 0 or len(prior_vals) < 2:
            continue
        baseline = mean(prior_vals)
        if baseline <= 0:
            continue
        delta = current_val - baseline
        delta_pct = (delta / baseline) * 100.0
        if delta_pct >= 20.0 and delta >= 500.0:
            anomalies.append({
                "category": category,
                "current_spend": round(current_val, 2),
                "historical_avg": round(baseline, 2),
                "delta_amount": round(delta, 2),
                "delta_pct": round(delta_pct, 1),
                "severity": "high" if delta_pct >= 40.0 else "medium",
            })

    anomalies.sort(key=lambda a: -a["delta_pct"])
    return anomalies


def compute_cashflow_analytics(
    transactions: list[Any],
    goals: list[Any],
    current_month: str,
) -> dict[str, Any]:
    """Compute burn rate, recurring commitments, anomalies, and goal reserve coverage."""
    month_in: dict[str, float] = defaultdict(float)
    month_out: dict[str, float] = defaultdict(float)
    for tx in transactions:
        ym = tx.occurred_on.strftime("%Y-%m")
        if tx.kind == "income":
            month_in[ym] += float(tx.amount)
        else:
            month_out[ym] += float(tx.amount)

    active_months = sorted(set(month_in.keys()) | set(month_out.keys()))
    avg_income = round(mean(month_in[m] for m in active_months), 2) if active_months else 0.0
    avg_burn = round(mean(month_out[m] for m in active_months), 2) if active_months else 0.0

    total_goal_saved = round(sum(float(g.current_amount) for g in goals), 2)
    runway_months = round(total_goal_saved / avg_burn, 1) if avg_burn > 0 else 0.0

    recurring = detect_recurring_expenses(transactions)
    anomalies = detect_spending_anomalies(transactions, current_month)

    return {
        "months_observed": len(active_months),
        "avg_monthly_income": avg_income,
        "avg_monthly_burn": avg_burn,
        "total_goal_saved": total_goal_saved,
        "runway_months": runway_months,
        "recurring": recurring,
        "anomalies": anomalies,
    }


def simulate_wealth_projection(
    initial_amount: float,
    monthly_contribution: float,
    months: int,
    annual_return_pct: float = 8.0,
    annual_inflation_pct: float = 5.0,
    target_amount: float | None = None,
) -> dict[str, Any]:
    """Project conservative, baseline, real (inflation-adjusted), and accelerated savings paths."""
    r_base = annual_return_pct / 100.0 / 12.0
    r_cons = max(0.0, annual_return_pct - 2.0) / 100.0 / 12.0
    r_inf = annual_inflation_pct / 100.0 / 12.0

    bal_base = initial_amount
    bal_cons = initial_amount
    bal_accel = initial_amount
    target_month: int | None = 0 if (target_amount is not None and initial_amount >= target_amount) else None

    all_points: list[dict[str, Any]] = [
        {
            "month": 0,
            "baseline": round(bal_base, 2),
            "real": round(bal_base, 2),
            "conservative": round(bal_cons, 2),
            "accelerated": round(bal_accel, 2),
        }
    ]

    for m in range(1, months + 1):
        bal_base = bal_base * (1.0 + r_base) + monthly_contribution
        bal_cons = bal_cons * (1.0 + r_cons) + monthly_contribution * 0.8
        bal_accel = bal_accel * (1.0 + r_base) + monthly_contribution * 1.2
        real_val = bal_base / ((1.0 + r_inf) ** m)

        if target_amount is not None and target_month is None and bal_base >= target_amount:
            target_month = m

        all_points.append({
            "month": m,
            "baseline": round(bal_base, 2),
            "real": round(real_val, 2),
            "conservative": round(bal_cons, 2),
            "accelerated": round(bal_accel, 2),
        })

    # Sample up to ~25 evenly spaced checkpoints (always keeping month 0 and final month) for clean charts.
    if len(all_points) <= 25:
        series = all_points
    else:
        step = max(1, months // 24)
        series = [p for p in all_points if p["month"] % step == 0 or p["month"] == months]

    total_contributed = round(initial_amount + monthly_contribution * months, 2)
    final_nominal = all_points[-1]["baseline"]
    final_real = all_points[-1]["real"]

    return {
        "months": months,
        "initial_amount": round(initial_amount, 2),
        "monthly_contribution": round(monthly_contribution, 2),
        "annual_return_pct": annual_return_pct,
        "annual_inflation_pct": annual_inflation_pct,
        "total_contributed": total_contributed,
        "final_nominal": final_nominal,
        "final_real": final_real,
        "investment_gain": round(final_nominal - total_contributed, 2),
        "final_conservative": all_points[-1]["conservative"],
        "final_accelerated": all_points[-1]["accelerated"],
        "target_reached_month": target_month,
        "series": series,
    }
