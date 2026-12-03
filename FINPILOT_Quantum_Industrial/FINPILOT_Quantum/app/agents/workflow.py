from typing import Any
from .gemini_client import (
    FINPILOT_SYSTEM_INSTRUCTION,
    generate_json,
    generate_text,
    get_gemini_config,
    is_gemini_configured,
)

CATEGORIES = [
    "Housing",
    "Food",
    "Transport",
    "Utilities",
    "Health",
    "Education",
    "Shopping",
    "Entertainment",
    "Subscriptions",
    "Investments",
    "Income",
    "Other",
]

_KEYWORD_RULES: dict[str, list[str]] = {
    "Housing": ["rent", "mortgage", "maintenance", "lease", "hoa", "apartment"],
    "Food": ["food", "restaurant", "grocery", "groceries", "swiggy", "zomato", "cafe", "coffee", "dinner", "lunch"],
    "Transport": ["uber", "ola", "fuel", "petrol", "diesel", "metro", "bus", "train", "flight", "cab", "parking"],
    "Utilities": ["electric", "electricity", "water", "internet", "broadband", "mobile", "wifi", "gas bill", "recharge"],
    "Health": ["medical", "pharmacy", "hospital", "clinic", "doctor", "medicine", "fitness", "gym"],
    "Education": ["course", "book", "tuition", "college", "udemy", "coursera", "certification"],
    "Shopping": ["amazon", "flipkart", "shopping", "clothes", "apparel", "mall", "electronics"],
    "Entertainment": ["movie", "netflix", "spotify", "cinema", "concert", "gaming", "steam"],
    "Subscriptions": ["subscription", "saas", "icloud", "youtube premium", "prime", "membership"],
    "Investments": ["mutual fund", "sip", "nps", "ppf", "equity", "etf", "index fund", "gold"],
    "Income": ["salary", "payroll", "stipend", "freelance", "dividend", "refund", "bonus"],
}


def get_agents() -> list[dict[str, str]]:
    """Return the multi-agent catalogue with live Gemini status for AI-enabled roles."""
    gemini_on = is_gemini_configured()
    _, model = get_gemini_config()
    return [
        {"id": "supervisor", "name": "Supervisor Core", "role": "Plans and routes the request", "status": "online", "engine": "gemini" if gemini_on else "deterministic"},
        {"id": "profile", "name": "Financial Profile", "role": "Builds cash-flow context", "status": "online", "engine": "deterministic"},
        {"id": "expense", "name": "Expense Intelligence", "role": "Categorises and analyses spending", "status": "online", "engine": "gemini+rules" if gemini_on else "rules"},
        {"id": "budget", "name": "Budget Architect", "role": "Monitors category guardrails", "status": "online", "engine": "deterministic"},
        {"id": "goal", "name": "Goal Navigator", "role": "Calculates goal feasibility", "status": "online", "engine": "deterministic"},
        {"id": "research", "name": "Research Scout", "role": f"Gemini strategy & copilot ({model})" if gemini_on else "Strategy synthesis (set GEMINI_API_KEY)", "status": "online" if gemini_on else "simulation", "engine": "gemini" if gemini_on else "fallback"},
        {"id": "risk", "name": "Risk Sentinel", "role": "Checks affordability and uncertainty", "status": "online", "engine": "deterministic"},
        {"id": "compliance", "name": "Compliance Guardian", "role": "Checks boundaries and approval gates", "status": "online", "engine": "deterministic"},
    ]


AGENTS = get_agents()


def categorise(description: str, use_ai: bool = False) -> str:
    """Categorise a transaction description via deterministic rules, with optional Gemini fallback."""
    d = (description or "").lower()
    for category, words in _KEYWORD_RULES.items():
        if any(w in d for w in words):
            return category

    if use_ai and description.strip() and is_gemini_configured():
        prompt = (
            f"Classify this single transaction description into exactly one category from {CATEGORIES}.\n"
            f"Description: {description[:200]!r}\n"
            'Return JSON: {"category": "<one of the allowed categories>"}'
        )
        data = generate_json(prompt, temperature=0.1, max_output_tokens=120)
        if isinstance(data, dict) and data.get("category") in CATEGORIES:
            return str(data["category"])
    return "Other"


def categorise_batch(descriptions: list[str], use_ai: bool = True) -> list[str]:
    """Categorise multiple descriptions using fast rules first and batched Gemini for unknowns."""
    results = [categorise(desc, use_ai=False) for desc in descriptions]
    if not use_ai or not is_gemini_configured():
        return results

    unknown_indices = [i for i, cat in enumerate(results) if cat == "Other" and descriptions[i].strip()]
    if not unknown_indices:
        return results

    unique_unknowns = list(dict.fromkeys(descriptions[i].strip()[:180] for i in unknown_indices))[:40]
    prompt = (
        f"Classify each transaction description into exactly one category from: {CATEGORIES}.\n"
        f"Descriptions JSON list: {unique_unknowns}\n"
        'Return a JSON object mapping each exact description string to its category, e.g. {"Coffee shop": "Food"}.'
    )
    mapping = generate_json(prompt, temperature=0.1, max_output_tokens=600)
    if isinstance(mapping, dict):
        for idx in unknown_indices:
            key = descriptions[idx].strip()[:180]
            candidate = mapping.get(key)
            if candidate in CATEGORIES:
                results[idx] = candidate
    return results


def _deterministic_plan_guidance(
    income: float,
    expenses: float,
    target: float,
    months: int,
    surplus: float,
    required: float,
    suggested: float,
    feasible: bool,
    user_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    shortfall = max(0.0, target - suggested * months)
    top_cats = (user_context or {}).get("top_categories", [])
    top_cat_hint = f" Focus first on reviewing {top_cats[0]['category']} spending." if top_cats else ""
    if feasible:
        ai_summary = (
            f"At ₹{suggested:,.0f}/month you can fund the ₹{target:,.0f} goal within {months} months "
            f"while preserving a 20% cash-flow buffer (₹{max(0.0, surplus - suggested):,.0f}/month)."
        )
        steps = [
            f"Automate a monthly transfer of ₹{suggested:,.0f} right after income arrives.",
            f"Keep monthly expenses near or below ₹{expenses:,.0f} to protect your 20% buffer.",
            "Review progress at month 3 and re-run the planner if income or expenses shift.",
        ]
    else:
        needed_extra = max(0.0, required - suggested)
        ai_summary = (
            f"Current 80% surplus cap yields ₹{suggested:,.0f}/month vs ₹{required:,.0f}/month needed, "
            f"leaving a projected shortfall of ₹{shortfall:,.0f}.{top_cat_hint}"
        )
        steps = [
            f"Reduce discretionary expenses or increase monthly income by ₹{needed_extra:,.0f} to close the gap.",
            f"Alternatively, extend the goal timeline beyond {months} months or phase the ₹{target:,.0f} target.",
            "Set category budget guardrails in Budget Control before committing to the plan.",
        ]
    risk_note = (
        "Healthy cash-flow buffer maintained."
        if surplus > required * 1.25
        else "Tight cash-flow margin; maintain an emergency cushion before locking funds."
    )
    return {"ai_summary": ai_summary, "action_steps": steps, "risk_note": risk_note}


def run_goal_workflow(
    income: float,
    expenses: float,
    target: float,
    months: int,
    user_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute the multi-agent goal planning workflow with deterministic guardrails and optional Gemini synthesis."""
    trace: list[dict[str, str]] = []

    def step(agent: str, action: str, output: str) -> None:
        trace.append({"agent": agent, "action": action, "output": output, "status": "completed"})

    surplus = income - expenses
    step("Supervisor Core", "Decompose goal-planning request", "Profile → Expense → Budget → Goal → Risk → Research → Compliance")
    step("Financial Profile", "Calculate available cash flow", f"Monthly income ₹{income:,.2f}; expenses ₹{expenses:,.2f}")
    step("Expense Intelligence", "Evaluate expense baseline", f"Monthly expense ratio: {(expenses / income * 100 if income else 0):.1f}%")

    required = target / months
    step("Goal Navigator", "Compute required monthly contribution", f"₹{required:,.2f} for {months} months")

    affordable = max(0.0, surplus)
    suggested = min(required, affordable * 0.8)
    step("Risk Sentinel", "Stress-check cash-flow headroom", f"Suggested saving capped at 80% of positive surplus (₹{suggested:,.2f})")

    feasible = suggested >= required
    shortfall = max(0.0, target - suggested * months)

    fallback = _deterministic_plan_guidance(income, expenses, target, months, surplus, required, suggested, feasible, user_context)
    engine = "deterministic"
    ai_summary = fallback["ai_summary"]
    action_steps = fallback["action_steps"]
    risk_note = fallback["risk_note"]

    if is_gemini_configured():
        prompt = (
            "Synthesize an actionable, concise savings strategy based strictly on these verified deterministic calculations:\n"
            f"- Monthly Income: ₹{income:,.2f}\n"
            f"- Monthly Expenses: ₹{expenses:,.2f}\n"
            f"- Monthly Surplus: ₹{surplus:,.2f}\n"
            f"- Goal Target: ₹{target:,.2f} over {months} months\n"
            f"- Required Monthly Saving: ₹{required:,.2f}\n"
            f"- Risk-Capped Recommended Saving (80% surplus): ₹{suggested:,.2f}\n"
            f"- Projected Savings: ₹{suggested * months:,.2f}\n"
            f"- Projected Shortfall: ₹{shortfall:,.2f}\n"
            f"- Feasible: {feasible}\n"
            f"- Additional User Ledger Context: {user_context or {}}\n\n"
            "Return JSON with keys:\n"
            '  "ai_summary": string (2 sentences max),\n'
            '  "action_steps": array of 3 short concrete action strings,\n'
            '  "risk_note": string (1 sentence on cash-flow resilience).'
        )
        ai_data = generate_json(prompt, system_instruction=FINPILOT_SYSTEM_INSTRUCTION, temperature=0.25, max_output_tokens=500)
        if isinstance(ai_data, dict) and ai_data.get("ai_summary") and isinstance(ai_data.get("action_steps"), list):
            engine = "gemini"
            ai_summary = str(ai_data["ai_summary"]).strip()
            action_steps = [str(s).strip() for s in ai_data["action_steps"][:4] if str(s).strip()] or action_steps
            risk_note = str(ai_data.get("risk_note") or risk_note).strip()
            step("Research Scout", "Synthesize Gemini AI strategy", ai_summary[:180])

    step("Compliance Guardian", "Apply decision-support and approval controls", "No financial transaction will be executed; user review required")

    return {
        "monthly_surplus": round(surplus, 2),
        "required_monthly_saving": round(required, 2),
        "recommended_monthly_saving": round(suggested, 2),
        "projected_savings": round(suggested * months, 2),
        "shortfall": round(shortfall, 2),
        "feasible": feasible,
        "message": "Goal appears feasible under the supplied assumptions." if feasible else "Goal needs a lower target, longer timeline, lower expenses or higher income.",
        "approval_required": True,
        "engine": engine,
        "ai_summary": ai_summary,
        "action_steps": action_steps,
        "risk_note": risk_note,
        "trace": trace,
    }


def generate_financial_insights(context: dict[str, Any]) -> dict[str, Any]:
    """Produce a structured financial health briefing using deterministic metrics + optional Gemini narrative."""
    income = float(context.get("income", 0) or 0)
    expenses = float(context.get("expenses", 0) or 0)
    savings_rate = float(context.get("savings_rate", 0) or 0)
    budgets = context.get("budgets", [])
    categories = context.get("categories", [])
    goals = context.get("goals", [])

    over_budget = [b for b in budgets if b.get("spent", 0) > b.get("limit", 0)]
    near_budget = [b for b in budgets if b.get("limit", 0) > 0 and 0.8 <= (b.get("spent", 0) / b["limit"]) <= 1.0]

    # Deterministic 0-100 health score
    score = 50
    if income > 0:
        if savings_rate >= 30:
            score += 25
        elif savings_rate >= 15:
            score += 15
        elif savings_rate > 0:
            score += 5
        else:
            score -= 15
    if budgets:
        score += 15 if not over_budget else -min(20, len(over_budget) * 10)
    if goals:
        score += 10
    score = max(10, min(98, score))

    top_cat = categories[0] if categories else None
    insights: list[dict[str, str]] = []
    if top_cat:
        share = round((top_cat["amount"] / expenses * 100), 1) if expenses > 0 else 0
        insights.append({
            "title": f"Top spend driver: {top_cat['category']}",
            "detail": f"₹{top_cat['amount']:,.0f} ({share}% of total expenses) is concentrated in {top_cat['category']}.",
            "priority": "medium" if share < 40 else "high",
        })
    if over_budget:
        names = ", ".join(b["category"] for b in over_budget[:3])
        insights.append({
            "title": f"Budget breach in {len(over_budget)} categor{'y' if len(over_budget)==1 else 'ies'}",
            "detail": f"{names} exceeded monthly guardrails. Reallocate or trim discretionary outlays.",
            "priority": "high",
        })
    elif near_budget:
        names = ", ".join(b["category"] for b in near_budget[:3])
        insights.append({
            "title": "Approaching monthly budget ceiling",
            "detail": f"{names} reached 80%+ of monthly limit.",
            "priority": "medium",
        })
    if income > 0 and savings_rate < 20:
        insights.append({
            "title": "Savings velocity below 20% benchmark",
            "detail": f"Current savings rate is {savings_rate:.1f}%. Targeting a 20%+ surplus improves goal resilience.",
            "priority": "medium",
        })
    if not insights:
        insights.append({
            "title": "Cash-flow baseline ready",
            "detail": "Add transactions, monthly budgets, and goals to unlock deeper anomaly detection.",
            "priority": "low",
        })

    headline = (
        f"Savings rate is {savings_rate:.1f}% across ₹{income:,.0f} income and ₹{expenses:,.0f} expenses."
        if (income or expenses)
        else "Start logging income and expenses to generate live portfolio telemetry."
    )
    next_action = (
        f"Review {over_budget[0]['category']} spending to bring it back under ₹{over_budget[0]['limit']:,.0f}."
        if over_budget
        else ("Set a monthly budget guardrail for your top spending category." if top_cat and not budgets else "Run a Goal Mission or ask the Gemini Copilot for tailored optimization scenarios.")
    )
    engine = "deterministic"

    if is_gemini_configured() and (income > 0 or expenses > 0 or goals or budgets):
        prompt = (
            "Analyze this user's personal finance snapshot and return concise, grounded insights.\n"
            f"Snapshot JSON: {context}\n"
            f"Computed health_score: {score}\n"
            "Return JSON with:\n"
            '  "headline": string (1 concise sentence),\n'
            '  "insights": array of up to 3 objects {"title": str, "detail": str, "priority": "high"|"medium"|"low"},\n'
            '  "next_best_action": string (1 concrete action).'
        )
        ai_out = generate_json(prompt, system_instruction=FINPILOT_SYSTEM_INSTRUCTION, temperature=0.25, max_output_tokens=600)
        if isinstance(ai_out, dict) and ai_out.get("headline") and isinstance(ai_out.get("insights"), list):
            engine = "gemini"
            headline = str(ai_out["headline"]).strip()
            cleaned = []
            for item in ai_out["insights"][:4]:
                if isinstance(item, dict) and item.get("title") and item.get("detail"):
                    prio = item.get("priority", "medium")
                    cleaned.append({
                        "title": str(item["title"]).strip(),
                        "detail": str(item["detail"]).strip(),
                        "priority": prio if prio in {"high", "medium", "low"} else "medium",
                    })
            if cleaned:
                insights = cleaned
            if ai_out.get("next_best_action"):
                next_action = str(ai_out["next_best_action"]).strip()

    return {
        "health_score": score,
        "headline": headline,
        "insights": insights,
        "next_best_action": next_action,
        "engine": engine,
    }


def run_copilot_chat(
    question: str,
    context: dict[str, Any],
    history: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Answer a user finance question grounded in their live database snapshot via Gemini or fallback."""
    _, model = get_gemini_config()
    if is_gemini_configured():
        history_block = ""
        if history:
            recent = history[-6:]
            history_block = "Recent conversation:\n" + "\n".join(
                f"{m.get('role', 'user').upper()}: {str(m.get('content', ''))[:400]}"
                for m in recent
            ) + "\n\n"

        prompt = (
            f"{history_block}"
            f"User's current financial snapshot (JSON, read-only data):\n{context}\n\n"
            f"User question: {question}\n\n"
            "Instructions: Respond concisely with bullet points and exact ₹ figures from the snapshot where helpful. "
            "If data is missing (e.g., 0 transactions), explain what to add in FINPILOT Quantum."
        )
        reply = generate_text(prompt, system_instruction=FINPILOT_SYSTEM_INSTRUCTION, temperature=0.35, max_output_tokens=900)
        if reply:
            return {
                "reply": reply,
                "engine": "gemini",
                "model": model,
                "approval_required": False,
            }

    # Deterministic intelligent fallback when GEMINI_API_KEY is not set
    inc = float(context.get("income", 0) or 0)
    exp = float(context.get("expenses", 0) or 0)
    net = float(context.get("net_cashflow", 0) or 0)
    rate = float(context.get("savings_rate", 0) or 0)
    cats = context.get("categories", [])
    budgets = context.get("budgets", [])
    goals = context.get("goals", [])

    lines = [
        "**Deterministic Copilot Analysis** *(set `GEMINI_API_KEY` in `.env` to enable live Gemini AI reasoning)*:",
        f"- **Cash Flow:** Income ₹{inc:,.0f}, Expenses ₹{exp:,.0f}, Net ₹{net:,.0f} ({rate:.1f}% savings rate).",
    ]
    if cats:
        top = ", ".join(f"{c['category']} (₹{c['amount']:,.0f})" for c in cats[:3])
        lines.append(f"- **Top Expense Categories:** {top}.")
    over = [b for b in budgets if b.get("spent", 0) > b.get("limit", 0)]
    if over:
        lines.append("- **Budget Alerts:** " + ", ".join(f"{b['category']} spent ₹{b['spent']:,.0f} / ₹{b['limit']:,.0f}" for b in over) + ".")
    elif budgets:
        lines.append(f"- **Budgets:** All {len(budgets)} tracked monthly budget(s) are currently within limit.")
    if goals:
        g0 = goals[0]
        lines.append(f"- **Primary Goal:** '{g0['title']}' is at {g0['progress']}% (₹{g0['current_amount']:,.0f} of ₹{g0['target_amount']:,.0f}).")
    if inc == 0 and exp == 0:
        lines.append("- **Next Step:** Import the sample CSV or add transactions so I can analyze your real spending.")
    else:
        lines.append("- **Recommendation:** Cap recurring discretionary spend in your top category by 10–15% and route the surplus to your highest-priority goal.")

    return {
        "reply": "\n".join(lines),
        "engine": "deterministic-fallback",
        "model": model,
        "approval_required": False,
    }
