const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];

let token = localStorage.getItem('fp_token') || '';
let authMode = 'register';
let motion = true;
let chatHistory = [];
let geminiStatus = { configured: false, model: 'gemini-3.1-flash-lite', mode: 'deterministic-fallback' };
let lastRequestId = '—';
let txSort = { key: 'date', dir: 'desc' };

const headers = () => (token ? { Authorization: 'Bearer ' + token } : {});
const money = (n) => '₹' + Number(n || 0).toLocaleString('en-IN', { maximumFractionDigits: 0 });

function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, (c) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;',
  }[c]));
}

function renderSafeMarkdown(text) {
  const safe = esc(text);
  const lines = safe.split('\n');
  let html = '';
  let inList = false;
  for (const rawLine of lines) {
    const trimmed = rawLine.trim();
    const inline = trimmed
      .replace(/\*\*(.+?)\*\*/g, '<b>$1</b>')
      .replace(/`([^`]+)`/g, '<code>$1</code>');
    if (trimmed.startsWith('### ') || trimmed.startsWith('## ')) {
      if (inList) {
        html += '</ul>';
        inList = false;
      }
      html += `<h4>${inline.replace(/^#{2,3}\s+/, '')}</h4>`;
    } else if (trimmed.startsWith('- ') || trimmed.startsWith('* ')) {
      if (!inList) {
        html += '<ul>';
        inList = true;
      }
      html += `<li>${inline.slice(2)}</li>`;
    } else {
      if (inList) {
        html += '</ul>';
        inList = false;
      }
      if (trimmed) html += `<div>${inline}</div>`;
    }
  }
  if (inList) html += '</ul>';
  return html || safe;
}

async function api(path, opts = {}) {
  const h = { ...headers(), ...(opts.headers || {}) };
  if (!(opts.body instanceof FormData) && opts.body) h['Content-Type'] = 'application/json';
  const r = await fetch('/api' + path, { ...opts, headers: h });
  const rid = r.headers.get('X-Request-ID');
  if (rid) lastRequestId = rid;
  let d = {};
  try {
    d = await r.json();
  } catch {}
  if (!r.ok) throw Error(d.detail || 'Request failed');
  return d;
}

function notify(msg, showToast = true) {
  const f = $('#activityFeed');
  if (f) {
    f.insertAdjacentHTML(
      'afterbegin',
      `<div class="feed-item"><i></i><div><b>${esc(msg)}</b><small>${new Date().toLocaleTimeString()}</small></div></div>`
    );
  }
  if (showToast) {
    const stack = $('#toastStack');
    if (stack) {
      const el = document.createElement('div');
      el.className = 'toast';
      el.textContent = msg;
      stack.appendChild(el);
      setTimeout(() => el.remove(), 3500);
    }
  }
}

function showView(name) {
  $$('.view').forEach((v) => v.classList.toggle('hidden', v.id !== 'view-' + name));
  $$('.nav').forEach((n) => n.classList.toggle('active', n.dataset.view === name));
  const titles = {
    overview: 'Financial command centre',
    copilot: 'Gemini Financial Copilot',
    agents: 'Agent operations network',
    transactions: 'Transaction ledger',
    budgets: 'Budget control',
    goals: 'Goal missions',
    activity: 'Run history & audit',
  };
  $('#pageTitle').textContent = titles[name] || name;
  if (token) loadView(name);
}

$$('.nav').forEach((n) => (n.onclick = () => showView(n.dataset.view)));
$$('[data-goto]').forEach((n) => (n.onclick = () => showView(n.dataset.goto)));
$('#today').textContent = new Date().toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });
$('#budgetMonthInput').value = new Date().toISOString().slice(0, 7);

function updateGeminiBadges(status) {
  geminiStatus = status || geminiStatus;
  const top = $('#geminiTopBadge');
  const side = $('#geminiSideBadge');
  const coreTag = $('#coreEngineTag');
  if (geminiStatus.configured) {
    top.textContent = `✦ GEMINI: ${geminiStatus.model.toUpperCase()}`;
    top.classList.remove('fallback');
    side.textContent = '8 AGENTS · GEMINI LIVE';
    if (coreTag) coreTag.textContent = 'GEMINI + DETERMINISTIC';
  } else {
    top.textContent = '✦ GEMINI: FALLBACK MODE';
    top.classList.add('fallback');
    side.textContent = '8 AGENTS · SET GEMINI_API_KEY';
    if (coreTag) coreTag.textContent = 'DETERMINISTIC CORE';
  }
}

function agentCard(a) {
  const icons = {
    supervisor: '✳',
    profile: '◈',
    expense: '⌁',
    budget: '▦',
    goal: '◎',
    research: '✦',
    risk: '⛨',
    compliance: '◇',
  };
  const isSim = a.status !== 'online';
  return `<div class="agent">
    <div class="agent-icon">${icons[a.id] || '✧'}</div>
    <b>${esc(a.name)}</b>
    <p>${esc(a.role)}</p>
    <small class="${isSim ? 'sim' : ''}">● ${esc(a.status).toUpperCase()} · ${esc((a.engine || 'rules').toUpperCase())}</small>
  </div>`;
}

async function loadAgents() {
  try {
    const d = await api('/agents');
    if (d.gemini) updateGeminiBadges(d.gemini);
    $('#agentPreview').innerHTML = d.agents.slice(0, 4).map(agentCard).join('');
    $('#agentGrid').innerHTML = d.agents.map(agentCard).join('');
  } catch {
    const demo = [
      ['supervisor', 'Supervisor Core', 'Plans and routes tasks', 'online', 'deterministic'],
      ['expense', 'Expense Intelligence', 'Categorises spending', 'online', 'rules'],
      ['budget', 'Budget Architect', 'Monitors category guardrails', 'online', 'deterministic'],
      ['research', 'Research Scout', 'Gemini strategy & copilot', geminiStatus.configured ? 'online' : 'simulation', geminiStatus.configured ? 'gemini' : 'fallback'],
    ].map((x) => ({ id: x[0], name: x[1], role: x[2], status: x[3], engine: x[4] }));
    $('#agentPreview').innerHTML = demo.map(agentCard).join('');
    $('#agentGrid').innerHTML = demo.map(agentCard).join('');
  }
}

const CAT_COLORS = ['#55e8ff', '#a78bfa', '#6cf2c2', '#ffbf69', '#60a5fa', '#ff6b8b'];
const TX_CATEGORIES = ['Housing', 'Food', 'Transport', 'Utilities', 'Health', 'Education', 'Shopping', 'Entertainment', 'Subscriptions', 'Investments', 'Income', 'Other'];

function compactMoney(n) {
  const v = Number(n || 0);
  if (v >= 100000) return '₹' + (v / 100000).toFixed(1).replace(/\.0$/, '') + 'L';
  if (v >= 1000) return '₹' + Math.round(v / 1000) + 'k';
  return '₹' + Math.round(v);
}

function renderCategoryChart(categories) {
  const box = $('#categoryChart');
  if (!categories || !categories.length) {
    box.innerHTML = '<p class="muted">No expense data yet. Add transactions or load sample data.</p>';
    return;
  }
  const top = categories.slice(0, 5);
  const total = top.reduce((acc, c) => acc + c.amount, 0) || 1;
  const r = 52;
  const circ = 2 * Math.PI * r;
  let offset = 0;

  const arcs = top
    .map((c, idx) => {
      const frac = c.amount / total;
      const len = frac * circ;
      const dash = `${len} ${circ - len}`;
      const color = CAT_COLORS[idx % CAT_COLORS.length];
      const el = `<circle cx="74" cy="74" r="${r}" fill="none" stroke="${color}" stroke-width="18" stroke-dasharray="${dash}" stroke-dashoffset="${-offset}" transform="rotate(-90 74 74)"><title>${esc(c.category)}: ${money(c.amount)} (${c.share || 0}%)</title></circle>`;
      offset += len;
      return el;
    })
    .join('');

  box.innerHTML = `
    <div class="donut-wrap">
      <svg viewBox="0 0 148 148" class="donut-svg" aria-label="Expense distribution">
        <circle cx="74" cy="74" r="${r}" fill="none" stroke="rgba(255,255,255,0.06)" stroke-width="18"/>
        ${arcs}
        <text x="74" y="70" text-anchor="middle" fill="#8493b5" font-size="10" font-family="Space Grotesk">Top 5</text>
        <text x="74" y="86" text-anchor="middle" fill="#eaf2ff" font-size="13" font-weight="600" font-family="DM Mono">${compactMoney(total)}</text>
      </svg>
      <div class="cat-bars">${top
        .map((c, idx) => {
          const color = CAT_COLORS[idx % CAT_COLORS.length];
          return `<div class="cat-row">
            <div class="cat-row-head">
              <span class="cat-label"><i class="cat-dot" style="background:${color}"></i>${esc(c.category)}</span>
              <span>${money(c.amount)} · ${c.share || 0}%</span>
            </div>
            <i class="bar"><i style="width:${Math.min(100, c.share || 0)}%;background:${color}"></i></i>
          </div>`;
        })
        .join('')}</div>
    </div>`;
}

function renderTrendChart(trend) {
  const box = $('#trendChart');
  if (!trend || !trend.length) {
    box.innerHTML = '<p class="muted">Monthly trend appears once transactions are recorded.</p>';
    return;
  }
  const maxVal = Math.max(1, ...trend.flatMap((m) => [m.income, m.expenses]));
  const w = 440;
  const h = 170;
  const padL = 44;
  const padR = 12;
  const base = 138;
  const barAreaH = 110;
  const groupW = (w - padL - padR) / trend.length;

  const gridTicks = [0, 0.5, 1].map((frac) => {
    const y = Math.round(base - frac * barAreaH);
    const val = compactMoney(maxVal * frac);
    return `<line x1="${padL}" y1="${y}" x2="${w - padR}" y2="${y}" stroke="rgba(255,255,255,0.07)" />
            <text x="${padL - 6}" y="${y + 3}" text-anchor="end" fill="#667085" font-size="10" font-family="JetBrains Mono">${val}</text>`;
  }).join('');

  const netPoints = [];
  const bars = trend
    .map((m, idx) => {
      const colX = padL + idx * groupW;
      const x = colX + groupW * 0.16;
      const bw = Math.max(9, Math.min(20, groupW * 0.25));
      const incH = Math.round((m.income / maxVal) * barAreaH);
      const expH = Math.round((m.expenses / maxVal) * barAreaH);
      const netVal = Math.max(0, m.net ?? (m.income - m.expenses));
      const netY = Math.round(base - (netVal / maxVal) * barAreaH);
      const cx = Math.round(x + bw + 2);
      netPoints.push({ x: cx, y: netY, month: m.month, net: m.income - m.expenses });
      const label = esc(m.month.slice(2));
      return `
        <g class="trend-col" data-trend-idx="${idx}">
          <rect class="trend-hover-band" x="${colX + 2}" y="12" width="${groupW - 4}" height="${base - 10}" rx="4" fill="transparent" />
          <rect x="${x}" y="${base - incH}" width="${bw}" height="${incH}" rx="3" fill="#55e8ff" opacity="0.88">
            <title>${m.month} Income: ${money(m.income)}</title>
          </rect>
          <rect x="${x + bw + 4}" y="${base - expH}" width="${bw}" height="${expH}" rx="3" fill="#a78bfa" opacity="0.88">
            <title>${m.month} Expenses: ${money(m.expenses)}</title>
          </rect>
          <text x="${cx}" y="156" text-anchor="middle" fill="#8493b5" font-size="10" font-family="DM Mono">${label}</text>
        </g>
      `;
    })
    .join('');

  const netLinePath = netPoints.length > 1
    ? `<polyline fill="none" stroke="#6cf2c2" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" points="${netPoints.map((p) => `${p.x},${p.y}`).join(' ')}" />`
    : '';
  const netDots = netPoints
    .map((p) => `<circle cx="${p.x}" cy="${p.y}" r="3" fill="#050817" stroke="#6cf2c2" stroke-width="1.8"><title>${p.month} Net: ${money(p.net)}</title></circle>`)
    .join('');

  const last = trend[trend.length - 1];
  const formatReadout = (m) => `${m.month} · In ${money(m.income)} · Out ${money(m.expenses)} · Net ${money(m.income - m.expenses)}`;

  box.innerHTML = `
    <svg viewBox="0 0 ${w} ${h}" class="trend-svg" aria-label="Monthly income vs expenses">
      ${gridTicks}
      ${bars}
      ${netLinePath}
      ${netDots}
    </svg>
    <div class="trend-footer">
      <div class="trend-legend">
        <span><b style="color:var(--cyan)">●</b> Income</span>
        <span><b style="color:var(--purple)">●</b> Expenses</span>
        <span><b style="color:var(--green)">—</b> Net</span>
      </div>
      <div class="trend-readout" id="trendReadout">${esc(formatReadout(last))}</div>
    </div>`;

  box.querySelectorAll('[data-trend-idx]').forEach((col) => {
    col.onmouseenter = () => {
      const m = trend[Number(col.dataset.trendIdx)];
      if (m) $('#trendReadout').textContent = formatReadout(m);
    };
  });
}

function renderOverviewSnapshots(budgets, goalsList) {
  const bBox = $('#overviewBudgets');
  const gBox = $('#overviewGoals');
  const alertDot = $('#navBudgetAlert');
  const hasExceeded = (budgets || []).some((b) => b.status === 'exceeded');
  if (alertDot) alertDot.classList.toggle('hidden', !hasExceeded);

  if (bBox) {
    bBox.innerHTML = (budgets || []).length
      ? budgets
          .slice(0, 4)
          .map(
            (b) => `<div class="mini-row">
              <div class="mini-row-top">
                <span>${esc(b.category)}</span>
                <span class="tag ${b.status === 'exceeded' ? 'danger' : b.status === 'warning' ? 'amber' : 'green'}">${b.utilization}%</span>
              </div>
              <div class="mini-row-sub">${money(b.spent)} of ${money(b.monthly_limit)}</div>
              <div class="progress ${esc(b.status)}"><i style="width:${Math.min(100, b.utilization)}%"></i></div>
            </div>`
          )
          .join('')
      : '<p class="muted">No monthly budgets configured yet.</p>';
  }

  if (gBox) {
    gBox.innerHTML = (goalsList || []).length
      ? goalsList
          .slice(0, 4)
          .map(
            (g) => `<div class="mini-row">
              <div class="mini-row-top">
                <span>${esc(g.title)}</span>
                <span style="font-family:'JetBrains Mono',monospace;font-size:12px">${g.progress}%</span>
              </div>
              <div class="mini-row-sub">${money(g.current_amount)} of ${money(g.target_amount)} · ${g.days_remaining}d left</div>
              <div class="progress"><i style="width:${Math.min(100, g.progress)}%"></i></div>
            </div>`
          )
          .join('')
      : '<p class="muted">No active savings goals yet.</p>';
  }
}

function renderOverviewAnalytics(analytics) {
  const riskBox = $('#overviewRiskCard');
  const recBadge = $('#recurringTotalBadge');
  const runwayBadge = $('#runwayBadge');
  if (!analytics) return;

  if (recBadge) recBadge.textContent = `${money(analytics.recurring?.monthly_committed || 0)}/mo`;
  if (runwayBadge) {
    const rw = analytics.runway_months || 0;
    runwayBadge.textContent = `${rw} mo`;
    runwayBadge.className = 'tag ' + (rw >= 3 ? 'green' : 'amber');
  }

  if (riskBox) {
    const items = analytics.recurring?.items || [];
    const anoms = analytics.anomalies || [];
    const blocks = [
      `<div class="mini-row"><div class="mini-row-top"><span>Avg Monthly Burn</span><span style="font-family:'DM Mono',monospace">${money(analytics.avg_monthly_burn || 0)}/mo</span></div><div class="mini-row-sub">Goal reserves: ${money(analytics.total_goal_saved || 0)} (${analytics.runway_months || 0} mo runway)</div></div>`,
      ...anoms.slice(0, 2).map(
        (a) => `<div class="mini-row"><div class="mini-row-top"><span>${esc(a.category)} spike</span><span class="tag ${a.severity === 'high' ? 'danger' : 'amber'}">+${a.delta_pct}%</span></div><div class="mini-row-sub">${money(a.current_spend)} vs ${money(a.historical_avg)} avg</div></div>`
      ),
      ...items.slice(0, 2).map(
        (r) => `<div class="mini-row"><div class="mini-row-top"><span>${esc(r.description)}</span><span style="font-family:'DM Mono',monospace">${money(r.avg_amount)}/mo</span></div><div class="mini-row-sub">${esc(r.category)} · ${r.months} mo recurring</div></div>`
      ),
    ];
    riskBox.innerHTML = blocks.join('');
  }
}

async function loadSummary() {
  if (!token) return;
  try {
    const [d, goalsList, runsList, analytics] = await Promise.all([
      api('/summary'),
      api('/goals'),
      api('/runs'),
      api('/analytics/overview'),
    ]);
    $('#netCash').textContent = money(d.net_cashflow);
    $('#incomeVal').textContent = money(d.income);
    $('#expenseVal').textContent = money(d.expenses);
    $('#savingsRate').textContent = d.savings_rate + '% savings rate';
    $('#balanceSub').textContent = d.transaction_count
      ? `Across ${d.transaction_count} recorded entries`
      : 'Add your first transaction to begin';

    const delta = $('#netDeltaPill');
    if (delta) {
      delta.textContent = d.net_cashflow >= 0 ? `+${d.savings_rate}%` : `${d.savings_rate}%`;
      delta.className = 'delta-pill ' + (d.net_cashflow >= 0 ? 'pos' : 'neg');
    }

    const maxFlow = Math.max(1, d.income, d.expenses);
    $('#incomeBar').style.width = Math.round((d.income / maxFlow) * 100) + '%';
    $('#expenseBar').style.width = Math.round((d.expenses / maxFlow) * 100) + '%';

    $('#txCount').textContent = d.transaction_count;
    $('#budgetCount').textContent = d.budgets.length;
    $('#goalCount').textContent = goalsList.length;
    $('#runCount').textContent = runsList.length;

    const txBadge = $('#navTxBadge');
    if (txBadge) {
      txBadge.textContent = d.transaction_count;
      txBadge.classList.toggle('hidden', d.transaction_count === 0);
    }

    renderCategoryChart(d.categories);
    renderTrendChart(d.monthly_trend);
    renderOverviewSnapshots(d.budgets, goalsList);
    renderOverviewAnalytics(analytics);

    const catSelect = $('#txFilterCat');
    const prev = catSelect.value;
    const cats = [...new Set((d.categories || []).map((c) => c.category))];
    catSelect.innerHTML = '<option value="">All categories</option>' + cats.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join('');
    catSelect.value = prev;
  } catch (e) {
    notify(e.message);
  }
}

async function loadTransactions() {
  const params = new URLSearchParams();
  const q = $('#txSearch').value.trim();
  const cat = $('#txFilterCat').value;
  const kind = $('#txFilterKind').value;
  if (q) params.set('q', q);
  if (cat) params.set('category', cat);
  if (kind) params.set('kind', kind);
  const qs = params.toString() ? '?' + params.toString() : '';

  const d = await api('/transactions' + qs);
  const items = [...(d.items || [])].sort((a, b) => {
    const dir = txSort.dir === 'asc' ? 1 : -1;
    if (txSort.key === 'amount') return (a.amount - b.amount) * dir;
    return String(a[txSort.key] || '').localeCompare(String(b[txSort.key] || '')) * dir;
  });
  $$('th.sortable[data-sort]').forEach((th) => {
    th.querySelector('.sort-ind').textContent = th.dataset.sort === txSort.key ? (txSort.dir === 'asc' ? '↑' : '↓') : '';
  });
  const inflow = items.filter((t) => t.kind === 'income').reduce((s, t) => s + t.amount, 0);
  const outflow = items.filter((t) => t.kind === 'expense').reduce((s, t) => s + t.amount, 0);
  const sumBar = $('#txSummaryBar');
  if (sumBar) {
    sumBar.innerHTML = items.length
      ? `<span>Showing <b>${items.length}</b> entries</span><span>Inflow: <b>${money(inflow)}</b></span><span>Outflow: <b>${money(outflow)}</b></span><span>Net: <b>${money(inflow - outflow)}</b></span>`
      : '';
  }

  $('#txTable').innerHTML =
    items
      .map(
        (t) => `<tr>
          <td>${esc(t.date)}</td>
          <td>${esc(t.description)}</td>
          <td>
            <select class="inline-cat-select" data-cat-tx="${t.id}" aria-label="Category for ${esc(t.description)}">
              ${[...new Set([...TX_CATEGORIES, t.category])].map((c) => `<option value="${esc(c)}" ${c === t.category ? 'selected' : ''}>${esc(c)}</option>`).join('')}
            </select>
          </td>
          <td><span class="pill ${esc(t.kind)}">${esc(t.kind)}</span></td>
          <td class="num ${t.kind === 'income' ? 'amt-pos' : 'amt-neg'}">${t.kind === 'income' ? '+' : '-'}${money(t.amount)}</td>
          <td><button class="del-btn" data-del-tx="${t.id}" title="Delete">✕</button></td>
        </tr>`
      )
      .join('') || '<tr><td colspan="6" class="muted">No matching transactions.</td></tr>';

  $$('[data-cat-tx]').forEach((sel) => {
    sel.onchange = async () => {
      try {
        await api('/transactions/' + sel.dataset.catTx, { method: 'PATCH', body: JSON.stringify({ category: sel.value }) });
        notify(`Updated category to ${sel.value}`);
        await loadSummary();
      } catch (err) {
        notify(err.message);
      }
    };
  });

  $$('[data-del-tx]').forEach((btn) => {
    btn.onclick = async () => {
      try {
        await api('/transactions/' + btn.dataset.delTx, { method: 'DELETE' });
        notify('Transaction deleted');
        await loadTransactions();
        await loadSummary();
      } catch (err) {
        notify(err.message);
      }
    };
  });
}

async function loadBudgets() {
  const d = await api('/budgets');
  const sumBar = $('#budgetSummaryBar');
  if (sumBar) {
    if (d.length) {
      const totalLim = d.reduce((s, b) => s + b.monthly_limit, 0);
      const totalSpent = d.reduce((s, b) => s + b.spent, 0);
      const rem = totalLim - totalSpent;
      sumBar.innerHTML = `
        <div class="metric"><span>Total Budgeted</span><b>${money(totalLim)}</b></div>
        <div class="metric"><span>Total Spent</span><b>${money(totalSpent)}</b></div>
        <div class="metric"><span>${rem >= 0 ? 'Remaining' : 'Over Budget'}</span><b style="color:${rem >= 0 ? 'var(--green)' : 'var(--red)'}">${money(Math.abs(rem))}</b></div>`;
    } else {
      sumBar.innerHTML = '';
    }
  }
  $('#budgetList').innerHTML =
    d
      .map(
        (b) => `<div class="budget-item">
          <div class="budget-row">
            <b>${esc(b.category)} · ${esc(b.month)}</b>
            <div class="inline-actions">
              <span class="tag ${b.status === 'exceeded' ? 'danger' : b.status === 'warning' ? 'amber' : 'green'}">${esc(b.status)} · ${b.utilization}%</span>
              <button class="del-btn" data-del-budget="${b.id}" title="Delete budget">✕</button>
            </div>
          </div>
          <div class="budget-meta">
            <span>Spent: ${money(b.spent)} / ${money(b.monthly_limit)}</span>
            <span>${b.remaining >= 0 ? 'Remaining: ' + money(b.remaining) : 'Over by: ' + money(Math.abs(b.remaining))}</span>
          </div>
          <div class="progress ${esc(b.status)}"><i style="width:${Math.min(100, b.utilization)}%"></i></div>
        </div>`
      )
      .join('') || '<p class="muted">No budgets yet. Add your first category limit above.</p>';

  $$('[data-del-budget]').forEach((btn) => {
    btn.onclick = async () => {
      try {
        await api('/budgets/' + btn.dataset.delBudget, { method: 'DELETE' });
        notify('Budget deleted');
        await loadBudgets();
        await loadSummary();
      } catch (err) {
        notify(err.message);
      }
    };
  });
}

async function loadGoals() {
  const d = await api('/goals');
  const sumBar = $('#goalSummaryBar');
  if (sumBar) {
    if (d.length) {
      const totalSaved = d.reduce((s, g) => s + g.current_amount, 0);
      const totalTarget = d.reduce((s, g) => s + g.target_amount, 0);
      const pct = totalTarget ? Math.round((totalSaved / totalTarget) * 100) : 0;
      sumBar.innerHTML = `
        <div class="metric"><span>Saved Across Goals</span><b>${money(totalSaved)}</b></div>
        <div class="metric"><span>Combined Target</span><b>${money(totalTarget)}</b></div>
        <div class="metric"><span>Overall Progress</span><b>${pct}%</b></div>`;
    } else {
      sumBar.innerHTML = '';
    }
  }
  $('#goalList').innerHTML =
    d
      .map(
        (g) => `<div class="goal-item">
          <div class="goal-info">
            <b>${esc(g.title)} <span class="pill">${esc(g.status)}</span></b>
            <small>${money(g.current_amount)} saved of ${money(g.target_amount)} · target ${esc(g.target_date)} (${g.days_remaining}d left · pace ${money(g.required_monthly_pace)}/mo)</small>
            <div class="progress"><i style="width:${Math.min(100, g.progress)}%"></i></div>
          </div>
          <div class="goal-actions">
            <b>${g.progress}%</b>
            <input type="number" class="mini-input" min="1" placeholder="+ ₹" id="contrib-${g.id}">
            <button type="button" class="outline-btn" data-add-goal="${g.id}">Add</button>
            <button type="button" class="del-btn" data-del-goal="${g.id}" title="Delete goal">✕</button>
          </div>
        </div>`
      )
      .join('') || '<p class="muted">No active missions. Create a goal above.</p>';

  $$('[data-add-goal]').forEach((btn) => {
    btn.onclick = async () => {
      const id = btn.dataset.addGoal;
      const val = Number($('#contrib-' + id).value);
      if (!val || val <= 0) return notify('Enter a positive contribution amount');
      try {
        await api('/goals/' + id, { method: 'PATCH', body: JSON.stringify({ add_amount: val }) });
        notify(`Added ${money(val)} to goal`);
        await loadGoals();
        await loadSummary();
      } catch (err) {
        notify(err.message);
      }
    };
  });

  $$('[data-del-goal]').forEach((btn) => {
    btn.onclick = async () => {
      try {
        await api('/goals/' + btn.dataset.delGoal, { method: 'DELETE' });
        notify('Goal deleted');
        await loadGoals();
        await loadSummary();
      } catch (err) {
        notify(err.message);
      }
    };
  });
}

async function loadActivity() {
  const [runs, audit] = await Promise.all([api('/runs'), api('/audit')]);
  $('#runHistory').innerHTML =
    runs
      .map((r) => {
        const trace = r.result?.trace || [];
        const canApprove = r.task === 'goal_planning' && r.status !== 'approved';
        return `<div class="history-item">
          <div class="history-head">
            <b>#${r.id} · ${esc(r.task)} · <span class="pill">${esc(r.status)}</span></b>
            ${canApprove ? `<button type="button" class="outline-btn" data-approve-run="${r.id}">Approve plan</button>` : ''}
          </div>
          <small>${esc(r.created_at)} · engine: ${esc(r.result?.engine || 'deterministic')} · ${trace.length} step(s)</small>
          ${
            trace.length
              ? `<details><summary>Inspect steps</summary>${trace
                  .map((s) => `<div>• <b>${esc(s.agent)}</b>: ${esc(s.action)} — ${esc(s.output)}</div>`)
                  .join('')}</details>`
              : ''
          }
        </div>`;
      })
      .join('') || '<p class="muted">No agent runs yet.</p>';

  $$('[data-approve-run]').forEach((btn) => {
    btn.onclick = async () => {
      try {
        await api(`/runs/${btn.dataset.approveRun}/approve`, { method: 'POST' });
        notify(`Workflow #${btn.dataset.approveRun} approved`);
        await loadActivity();
      } catch (err) {
        notify(err.message);
      }
    };
  });

  $('#auditHistory').innerHTML =
    audit
      .map((a) => `<div class="history-item"><b>${esc(a.action)}</b><small>${esc(a.created_at)} · ${esc(a.detail)}</small></div>`)
      .join('') || '<p class="muted">No audit events.</p>';
}

async function loadInsights() {
  if (!token) return;
  const box = $('#insightsContent');
  const tag = $('#insightsEngineTag');
  box.innerHTML = '<p class="muted">Generating portfolio briefing...</p>';
  try {
    const d = await api('/ai/insights');
    tag.textContent = (d.engine || 'deterministic').toUpperCase();
    tag.className = 'tag ' + (d.engine === 'gemini' ? 'cyan' : '');
    const dash = Math.round((d.health_score / 100) * 188);
    box.innerHTML = `
      <div class="score-row">
        <svg viewBox="0 0 72 72" class="score-ring">
          <circle cx="36" cy="36" r="30" fill="none" stroke="#243251" stroke-width="6"/>
          <circle cx="36" cy="36" r="30" fill="none" stroke="#55e8ff" stroke-width="6" stroke-dasharray="${dash} 188" stroke-linecap="round" transform="rotate(-90 36 36)"/>
          <text x="36" y="41" text-anchor="middle" fill="#eaf2ff" font-size="16" font-weight="700" font-family="DM Mono">${d.health_score}</text>
        </svg>
        <div>
          <b>Health Score: ${d.health_score}/100</b>
          <p class="muted" style="margin:4px 0 0">${esc(d.headline)}</p>
        </div>
      </div>
      ${(d.insights || [])
        .map(
          (i) => `<div class="insight-card ${esc(i.priority)}">
            <b>${esc(i.title)}</b>
            <p>${esc(i.detail)}</p>
          </div>`
        )
        .join('')}
      <div class="insight-card low">
        <b>Next Best Action</b>
        <p>${esc(d.next_best_action)}</p>
      </div>`;
  } catch (err) {
    box.innerHTML = `<p class="muted">${esc(err.message)}</p>`;
  }
}

async function loadView(v) {
  try {
    if (v === 'overview') await loadSummary();
    if (v === 'copilot') await loadInsights();
    if (v === 'agents') await loadAgents();
    if (v === 'transactions') await loadTransactions();
    if (v === 'budgets') await loadBudgets();
    if (v === 'goals') await loadGoals();
    if (v === 'activity') await loadActivity();
  } catch (e) {
    notify(e.message);
  }
}

function appendChatMessage(role, content, engineLabel = '') {
  const box = $('#chatMessages');
  const meta = role === 'user' ? 'You' : `Advisor${engineLabel ? ' (' + engineLabel + ')' : ''}`;
  const html = role === 'user' ? esc(content) : renderSafeMarkdown(content);
  box.insertAdjacentHTML(
    'beforeend',
    `<div class="chat-msg ${role}">
      <div class="chat-meta">${esc(meta)}</div>
      <div class="chat-bubble">${html}</div>
    </div>`
  );
  box.scrollTop = box.scrollHeight;
}

async function sendCopilotMessage(text) {
  if (!token) {
    $('#authPanel').classList.remove('hidden');
    return notify('Sign in first so Gemini Copilot can inspect your ledger');
  }
  const btn = $('#chatSendBtn');
  btn.disabled = true;
  appendChatMessage('user', text);
  chatHistory.push({ role: 'user', content: text });

  const box = $('#chatMessages');
  const typingId = 'typing-' + Date.now();
  box.insertAdjacentHTML(
    'beforeend',
    `<div class="chat-msg assistant" id="${typingId}"><div class="chat-meta">Advisor</div><div class="chat-bubble"><span class="typing-dots"><i></i><i></i><i></i></span></div></div>`
  );
  box.scrollTop = box.scrollHeight;

  try {
    const d = await api('/ai/chat', {
      method: 'POST',
      body: JSON.stringify({ message: text, history: chatHistory.slice(-10) }),
    });
    const tEl = document.getElementById(typingId);
    if (tEl) tEl.remove();
    appendChatMessage('assistant', d.reply, d.engine);
    chatHistory.push({ role: 'assistant', content: d.reply });
    if (d.context_summary) {
      $('#chatContextBadge').textContent = `${d.context_summary.transaction_count} TX · ${d.context_summary.budget_count} BUDGETS · ${d.context_summary.goal_count} GOALS`;
    }
    notify('Copilot responded (' + d.engine + ')');
  } catch (err) {
    const tEl = document.getElementById(typingId);
    if (tEl) tEl.remove();
    appendChatMessage('assistant', 'Error: ' + err.message, 'error');
  } finally {
    btn.disabled = false;
  }
}

$('#chatForm').onsubmit = async (e) => {
  e.preventDefault();
  const input = $('#chatInput');
  const text = input.value.trim();
  if (!text) return;
  input.value = '';
  await sendCopilotMessage(text);
};

$$('.chip').forEach((chip) => {
  chip.onclick = () => sendCopilotMessage(chip.dataset.prompt);
});

$('#refreshInsightsBtn').onclick = () => loadInsights();

function setAuthMode(mode) {
  authMode = mode === 'login' ? 'login' : 'register';
  const isReg = authMode === 'register';
  const nameInput = $('#authForm [name=name]');
  nameInput.required = isReg;
  nameInput.parentElement.classList.toggle('hidden', !isReg);
  $('#authHeading').textContent = isReg ? 'Create your workspace account' : 'Sign in to your account';
  $('#authForm button[type="submit"]').textContent = isReg ? 'Create account ↗' : 'Sign in ↗';
  $('#authMode').textContent = isReg ? 'Switch to sign in' : 'Switch to create account';
  $('#authTabRegister')?.classList.toggle('active', isReg);
  $('#authTabLogin')?.classList.toggle('active', !isReg);
  $('#authMsg').textContent = '';
}

function openAuthModal(mode = 'register') {
  setAuthMode(mode);
  $('#authPanel').classList.remove('hidden');
}

function applyUserSession(user) {
  if (user) {
    $('#userName').textContent = user.name;
    $('#userEmail').textContent = user.email;
    $('#userAvatar').textContent = user.name.slice(0, 2).toUpperCase();
    $('#authButtonsTop')?.classList.add('hidden');
    $('#authBtn').classList.remove('hidden');
    $('#authBtn').textContent = `● ${user.name}`;
  } else {
    $('#userName').textContent = 'Guest Operator';
    $('#userEmail').textContent = 'Local demo mode';
    $('#userAvatar').textContent = 'FP';
    $('#authButtonsTop')?.classList.remove('hidden');
    $('#authBtn').classList.add('hidden');
  }
}

$('#authTabLogin').onclick = () => setAuthMode('login');
$('#authTabRegister').onclick = () => setAuthMode('register');
$('#authBtn').onclick = () => $('#settingsBtn').click();
$('#authCloseBtn').onclick = () => $('#authPanel').classList.add('hidden');
$('#authPanel').onclick = (e) => { if (e.target.id === 'authPanel') $('#authPanel').classList.add('hidden'); };
$('#settingsBtn').onclick = async () => {
  $('#settingsModal').classList.remove('hidden');
  try {
    const h = await api('/health');
    $('#diagBox').textContent = `API v${h.version} (${h.environment}) · uptime ${h.uptime_seconds}s · db ${h.database} · req_id ${lastRequestId}`;
  } catch {}
};
$('#settingsCloseBtn').onclick = () => $('#settingsModal').classList.add('hidden');
$('#settingsModal').onclick = (e) => { if (e.target.id === 'settingsModal') $('#settingsModal').classList.add('hidden'); };
addEventListener('keydown', (e) => {
  if (e.key === 'Escape') {
    $('#authPanel').classList.add('hidden');
    $('#settingsModal').classList.add('hidden');
  }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault();
    showView('transactions');
    setTimeout(() => $('#txSearch')?.focus(), 50);
  }
});
$('#tourToggleBtn').onclick = () => $('#demoShowcase').classList.toggle('hidden');
$('#printReportBtn').onclick = () => window.print();

$$('th.sortable[data-sort]').forEach((th) => {
  th.onclick = () => {
    const key = th.dataset.sort;
    txSort = { key, dir: txSort.key === key && txSort.dir === 'desc' ? 'asc' : 'desc' };
    if (token) loadTransactions();
  };
});

$('#exportWorkspaceBtn').onclick = async () => {
  if (!token) return notify('Sign in first to export workspace data');
  try {
    const r = await fetch('/api/account/export', { headers: headers() });
    if (!r.ok) throw Error('Export failed');
    const blob = await r.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'finpilot_workspace_export.json';
    a.click();
    URL.revokeObjectURL(url);
    notify('Workspace JSON exported');
  } catch (err) {
    notify(err.message);
  }
};

$('#passwordForm').onsubmit = async (e) => {
  e.preventDefault();
  if (!token) return ($('#pwdMsg').textContent = 'Sign in first');
  const body = Object.fromEntries(new FormData(e.target).entries());
  try {
    await api('/account/password', { method: 'POST', body: JSON.stringify(body) });
    e.target.reset();
    $('#pwdMsg').textContent = 'Password updated successfully.';
    notify('Account password updated');
  } catch (err) {
    $('#pwdMsg').textContent = err.message;
  }
};

async function launchDemoSession(reset = false) {
  const btn = $('#demoBtn');
  btn.disabled = true;
  try {
    const d = await api('/demo/login', { method: 'POST', body: JSON.stringify({ reset }) });
    token = d.access_token;
    localStorage.setItem('fp_token', token);
    applyUserSession(d.user);
    $('#authPanel').classList.add('hidden');
    notify(reset ? 'Demo synthetic dataset reset (51 transactions, 5 budgets, 4 goals)' : 'Demo Operator session active');
    await loadAgents();
    await loadSummary();
    showView('overview');
  } catch (err) {
    notify(err.message);
  } finally {
    btn.disabled = false;
  }
}

$('#demoBtn').onclick = () => launchDemoSession(false);

$('#seedResetBtn').onclick = async () => {
  if (!token) return launchDemoSession(true);
  try {
    const d = await api('/demo/seed', { method: 'POST', body: JSON.stringify({ reset: true }) });
    notify(`Synthetic dataset re-seeded (${d.seeded.transactions} tx, ${d.seeded.budgets} budgets, ${d.seeded.goals} goals)`);
    await loadSummary();
    showView('overview');
  } catch (err) {
    notify(err.message);
  }
};

$$('[data-demo-step]').forEach((btn) => {
  btn.onclick = async () => {
    const step = btn.dataset.demoStep;
    btn.classList.add('done');
    if (step === '1') {
      await launchDemoSession(true);
    } else if (step === '2') {
      if (!token) await launchDemoSession(false);
      showView('transactions');
      const d = await api('/transactions/recategorise', { method: 'POST' });
      notify(`Step 2: AI re-categorised ${d.updated} transaction(s) via ${d.engine}`);
      await loadTransactions();
      await loadSummary();
    } else if (step === '3') {
      if (!token) await launchDemoSession(false);
      showView('budgets');
      notify('Step 3: Inspecting live budget utilization & overage guardrails');
    } else if (step === '4') {
      if (!token) await launchDemoSession(false);
      showView('overview');
      $('#pIncome').value = 100000;
      $('#pExpenses').value = 51030;
      $('#pTarget').value = 160000;
      $('#pMonths').value = 12;
      $('#planForm').dispatchEvent(new Event('submit', { cancelable: true, bubbles: true }));
    } else if (step === '5') {
      if (!token) await launchDemoSession(false);
      showView('copilot');
      await loadInsights();
      await sendCopilotMessage('Analyze my top spending categories, budget alerts, and suggest how to hit my goals faster.');
    }
  };
});

$('#authMode').onclick = () => setAuthMode(authMode === 'register' ? 'login' : 'register');

$('#authForm').onsubmit = async (e) => {
  e.preventDefault();
  const body = Object.fromEntries(new FormData(e.target).entries());
  try {
    const d = await api('/auth/' + authMode, { method: 'POST', body: JSON.stringify(body) });
    token = d.access_token;
    localStorage.setItem('fp_token', token);
    applyUserSession(d.user);
    $('#authPanel').classList.add('hidden');
    notify('Operator session established');
    await loadAgents();
    await loadSummary();
    showView('overview');
  } catch (err) {
    $('#authMsg').textContent = err.message;
  }
};

$('#logout').onclick = () => {
  token = '';
  chatHistory = [];
  localStorage.removeItem('fp_token');
  applyUserSession(null);
  notify('Session ended');
};

$('#planForm').onsubmit = async (e) => {
  e.preventDefault();
  const body = {
    monthly_income: +$('#pIncome').value,
    monthly_expenses: +$('#pExpenses').value,
    target_amount: +$('#pTarget').value,
    months: +$('#pMonths').value,
  };
  try {
    const d = await api('/plan', { method: 'POST', body: JSON.stringify(body) });
    const box = $('#planResult');
    box.classList.remove('hidden');
    box.innerHTML = `
      <div class="history-head">
        <b>Plan #${d.run_id} (${esc(d.engine || 'deterministic')})</b>
        <button type="button" class="outline-btn" id="approveInlineBtn">Approve plan</button>
      </div>
      Required monthly saving: <b>${money(d.required_monthly_saving)}</b><br>
      Recommended contribution: <b>${money(d.recommended_monthly_saving)}</b><br>
      Projected savings: <b>${money(d.projected_savings)}</b> · Gap: <b>${money(d.shortfall)}</b><br>
      <span style="color:${d.feasible ? 'var(--green)' : 'var(--amber)'}">${esc(d.message)}</span>
      <hr>
      <div><b>Summary:</b> ${esc(d.ai_summary || '')}</div>
      ${d.action_steps?.length ? `<ul>${d.action_steps.map((s) => `<li>${esc(s)}</li>`).join('')}</ul>` : ''}
      <div><small style="color:var(--text-secondary)">Risk check: ${esc(d.risk_note || '')}</small></div>
      <hr>
      ${d.trace.map((t) => `<div>• ${esc(t.agent)} — ${esc(t.action)}</div>`).join('')}
      <small class="muted">Review assumptions before acting. No money movement or investment execution.</small>`;
    $('#approveInlineBtn').onclick = async () => {
      await api(`/runs/${d.run_id}/approve`, { method: 'POST' });
      $('#approveInlineBtn').textContent = 'Approved';
      $('#approveInlineBtn').disabled = true;
      notify(`Plan #${d.run_id} approved`);
    };
    notify('Goal planning workflow completed');
    if (token) loadSummary();
  } catch (err) {
    $('#planResult').classList.remove('hidden');
    $('#planResult').textContent = err.message;
  }
};

$('#txForm').onsubmit = async (e) => {
  e.preventDefault();
  const b = Object.fromEntries(new FormData(e.target).entries());
  b.amount = +b.amount;
  if (!b.occurred_on) delete b.occurred_on;
  if (!b.category) delete b.category;
  try {
    const saved = await api('/transactions', { method: 'POST', body: JSON.stringify(b) });
    e.target.reset();
    notify(`Transaction recorded (${saved.category})`);
    await loadTransactions();
    await loadSummary();
  } catch (err) {
    notify(err.message);
  }
};

$('#txSearch').oninput = () => token && loadTransactions();
$('#txFilterCat').onchange = () => token && loadTransactions();
$('#txFilterKind').onchange = () => token && loadTransactions();

$('#recategoriseBtn').onclick = async () => {
  if (!token) return notify('Sign in first');
  try {
    const d = await api('/transactions/recategorise', { method: 'POST' });
    notify(`Re-categorised ${d.updated} transaction(s) via ${d.engine}`);
    await loadTransactions();
    await loadSummary();
  } catch (err) {
    notify(err.message);
  }
};

$('#exportCsvBtn').onclick = async () => {
  if (!token) return notify('Sign in first');
  try {
    const r = await fetch('/api/transactions/export', { headers: headers() });
    if (!r.ok) throw Error('Export failed');
    const blob = await r.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'finpilot_transactions.csv';
    a.click();
    URL.revokeObjectURL(url);
    notify('Transactions exported to CSV');
  } catch (err) {
    notify(err.message);
  }
};

$('#csvFile').onchange = async (e) => {
  if (!e.target.files[0]) return;
  const fd = new FormData();
  fd.append('file', e.target.files[0]);
  try {
    const d = await api('/transactions/import', { method: 'POST', body: fd });
    const dupText = d.duplicates_skipped ? `, ${d.duplicates_skipped} duplicate(s) skipped` : '';
    notify(`${d.imported} CSV rows imported${dupText}`);
    await loadTransactions();
    await loadSummary();
  } catch (err) {
    notify(err.message);
  }
  e.target.value = '';
};

$('#budgetForm').onsubmit = async (e) => {
  e.preventDefault();
  const b = Object.fromEntries(new FormData(e.target).entries());
  b.monthly_limit = +b.monthly_limit;
  try {
    await api('/budgets', { method: 'POST', body: JSON.stringify(b) });
    notify('Budget guardrail saved');
    await loadBudgets();
    await loadSummary();
  } catch (err) {
    notify(err.message);
  }
};

$('#goalForm').onsubmit = async (e) => {
  e.preventDefault();
  const b = Object.fromEntries(new FormData(e.target).entries());
  b.target_amount = +b.target_amount;
  b.current_amount = +b.current_amount;
  try {
    await api('/goals', { method: 'POST', body: JSON.stringify(b) });
    notify('Goal mission created');
    e.target.reset();
    await loadGoals();
    await loadSummary();
  } catch (err) {
    notify(err.message);
  }
};

function renderSimChart(sim) {
  const metrics = $('#simMetrics');
  const chart = $('#simChart');
  metrics.classList.remove('hidden');
  metrics.innerHTML = `
    <div class="metric"><span>Projected Nominal</span><b>${money(sim.final_nominal)}</b><small>Gain: ${money(sim.investment_gain)}</small></div>
    <div class="metric"><span>Inflation-Adjusted Real</span><b>${money(sim.final_real)}</b><small>${sim.annual_inflation_pct}% inflation</small></div>
    <div class="metric"><span>Target Milestone</span><b>${sim.target_reached_month !== null ? `Month ${sim.target_reached_month}` : 'Not reached'}</b><small>Accelerated: ${money(sim.final_accelerated)}</small></div>`;

  const pts = sim.series || [];
  if (!pts.length) return;
  const w = 640;
  const h = 195;
  const padL = 52;
  const padR = 16;
  const base = 160;
  const areaH = 132;
  const maxY = Math.max(1, ...pts.map((p) => p.accelerated));
  const toX = (i) => Math.round(padL + (i / Math.max(1, pts.length - 1)) * (w - padL - padR));
  const toY = (v) => Math.round(base - (v / maxY) * areaH);
  const line = (key, color, dash = '') =>
    `<polyline fill="none" stroke="${color}" stroke-width="2" ${dash ? `stroke-dasharray="${dash}"` : ''} points="${pts.map((p, i) => `${toX(i)},${toY(p[key])}`).join(' ')}" />`;
  const grid = [0, 0.5, 1]
    .map((f) => {
      const y = Math.round(base - f * areaH);
      return `<line x1="${padL}" y1="${y}" x2="${w - padR}" y2="${y}" stroke="rgba(255,255,255,0.07)" /><text x="${padL - 6}" y="${y + 3}" text-anchor="end" fill="#667085" font-size="10" font-family="JetBrains Mono">${compactMoney(maxY * f)}</text>`;
    })
    .join('');

  chart.innerHTML = `
    <svg viewBox="0 0 ${w} ${h}" class="trend-svg" style="height:200px" aria-label="Scenario wealth projection">
      ${grid}
      ${line('accelerated', '#6cf2c2')}
      ${line('baseline', '#55e8ff')}
      ${line('real', '#a78bfa', '4 3')}
      ${line('conservative', '#8493b5', '3 3')}
      <text x="${padL}" y="182" fill="#8493b5" font-size="10" font-family="DM Mono">M0</text>
      <text x="${w - padR}" y="182" text-anchor="end" fill="#8493b5" font-size="10" font-family="DM Mono">M${sim.months}</text>
    </svg>
    <div class="trend-legend">
      <span><b style="color:#6cf2c2">—</b> Accelerated (+20%)</span>
      <span><b style="color:#55e8ff">—</b> Baseline</span>
      <span><b style="color:#a78bfa">┄</b> Inflation-Adjusted</span>
      <span><b style="color:#8493b5">┄</b> Conservative (-20%)</span>
    </div>`;
}

$('#simForm').onsubmit = async (e) => {
  e.preventDefault();
  if (!token) return ($('#authPanel').classList.remove('hidden'), notify('Sign in or load sample data first'));
  const targetVal = $('#simTarget').value;
  const body = {
    initial_amount: +$('#simInit').value,
    monthly_contribution: +$('#simMonthly').value,
    months: +$('#simMonths').value,
    annual_return_pct: +$('#simReturn').value,
    annual_inflation_pct: +$('#simInflation').value,
    target_amount: targetVal ? +targetVal : null,
  };
  try {
    const sim = await api('/analytics/simulate', { method: 'POST', body: JSON.stringify(body) });
    renderSimChart(sim);
    notify(`Projected ${sim.months}-month wealth scenario`);
  } catch (err) {
    notify(err.message);
  }
};

const spaceCtrl = window.initSpaceCanvas ? window.initSpaceCanvas('#universe', true) : { setMotion() {}, isMotion: () => false };
motion = spaceCtrl.isMotion();
if (!motion) $('#motionToggle').textContent = '◌ Motion: OFF';

$('#motionToggle').onclick = () => {
  motion = !motion;
  document.body.classList.toggle('no-motion', !motion);
  $('#motionToggle').textContent = '◌ Motion: ' + (motion ? 'ON' : 'OFF');
  document.documentElement.style.setProperty('--motion', motion ? '1' : '0');
  spaceCtrl.setMotion(motion);
};

(async () => {
  try {
    const h = await fetch('/api/health').then((r) => r.json());
    if (h.gemini) updateGeminiBadges(h.gemini);
    if (h.status !== 'healthy') notify('API health warning');
  } catch {
    notify('Backend unavailable — start the FastAPI server');
  }
  await loadAgents();
  if (token) {
    try {
      const u = await api('/me');
      applyUserSession(u);
      await loadSummary();
    } catch {
      $('#logout').click();
    }
  }
})();
