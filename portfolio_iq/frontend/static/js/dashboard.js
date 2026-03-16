/**
 * dashboard.js — controls all four dashboard tabs.
 * Called from dashboard.html after window.CLIENT_ID is set.
 */

"use strict";

const CHART_COLORS = ["#4a96d9","#2ec99a","#c9a84c","#ef5f5f","#a78bfa","#f0a030"];

let _currentChart = null;
let _targetChart  = null;
let _planFunds    = [];   // used by the Edit Plan tab


// ── Entry point ────────────────────────────────────────────────────────────

async function initDashboard() {
  await Promise.all([
    loadRebalance(),
    loadHoldings(),
    loadHistory(),
    loadEditPlan(),
  ]);
}


// ── TAB 1: Rebalance ───────────────────────────────────────────────────────

async function loadRebalance() {
  const res  = await fetch(`/api/client/${CLIENT_ID}/rebalance`);
  const data = await res.json();

  // Store globally so the AI advisor can access live portfolio data
  window._portfolioData = data;

  // Summary cards
  document.getElementById("sumTotal").textContent = fmt(data.total_value);
  document.getElementById("sumBuy").textContent   = fmt(data.total_to_buy);
  document.getElementById("sumSell").textContent  = fmt(data.total_to_sell);
  document.getElementById("sumCash").textContent  = fmt(data.net_cash_needed);

  // Portfolio-level alerts from rule engine
  const alertsEl = document.getElementById("portfolioAlerts");
  alertsEl.innerHTML = (data.portfolio_alerts || []).map(a => `
    <div class="alert-banner">
      ⚠ ${a.message}
      <span class="rule-id-tag">[${a.rule_id}]</span>
    </div>
  `).join("");

  // Rebalance table rows
  const tbody = document.getElementById("rebalanceTbody");
  tbody.innerHTML = "";

  data.funds.forEach(f => {
    const driftSign  = f.drift_pct > 0 ? "+" : "";
    const driftClass = f.drift_pct > 0 ? "positive" : (f.drift_pct < 0 ? "negative" : "");
    const barWidth   = f.drift_pct !== null
      ? Math.min(Math.abs(f.drift_pct) / 30 * 100, 100)
      : 0;

    const ruleTags = (f.rules || []).map(r =>
      `<span class="rule-tag ${r.severity}" title="${r.message}">${r.rule_id}</span>`
    ).join("");

    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>
        <div style="font-weight:500">${f.fund_name}</div>
        <div style="font-family:var(--font-mono);font-size:11px;color:var(--text-3)">${f.fund_id}</div>
      </td>
      <td>
        <span style="font-size:11px;letter-spacing:.4px;color:var(--text-2)">${f.asset_class}</span>
      </td>
      <td><span class="mono">${pct(f.current_pct)}</span></td>
      <td>
        ${f.target_pct !== null
          ? `<span class="mono">${pct(f.target_pct)}</span>`
          : `<span style="color:var(--text-3)">—</span>`}
      </td>
      <td>
        ${f.drift_pct !== null ? `
          <div class="drift-wrap">
            <div class="drift-bar">
              <div class="drift-fill ${driftClass}" style="width:${barWidth}%"></div>
            </div>
            <span class="mono ${f.drift_pct > 0 ? "up" : "down"}">
              ${driftSign}${pct(f.drift_pct)}
            </span>
          </div>` : `<span style="color:var(--text-3)">—</span>`}
      </td>
      <td><span class="badge ${f.action}">${f.action}</span></td>
      <td>
        <span class="mono ${f.action === "BUY" ? "up" : f.action === "SELL" ? "down" : ""}">
          ${fmt(f.amount)}
        </span>
      </td>
      <td><div class="rule-tag-list">${ruleTags}</div></td>
    `;
    tbody.appendChild(tr);
  });

  renderCharts(data);
}


function renderCharts(data) {
  const planFunds = data.funds.filter(f => f.is_model_fund);

  // Current allocation chart
  if (_currentChart) _currentChart.destroy();
  _currentChart = new Chart(
    document.getElementById("currentChart").getContext("2d"), {
    type: "doughnut",
    data: {
      labels: data.funds.map(f => f.fund_name.split(" ").slice(0, 3).join(" ")),
      datasets: [{
        data: data.funds.map(f => f.current_pct),
        backgroundColor: CHART_COLORS,
        borderColor: "#151c24",
        borderWidth: 2,
      }],
    },
    options: { plugins: { legend: { display: false } }, cutout: "68%" },
  });

  // Target allocation chart
  if (_targetChart) _targetChart.destroy();
  _targetChart = new Chart(
    document.getElementById("targetChart").getContext("2d"), {
    type: "doughnut",
    data: {
      labels: planFunds.map(f => f.fund_name.split(" ").slice(0, 3).join(" ")),
      datasets: [{
        data: planFunds.map(f => f.target_pct),
        backgroundColor: CHART_COLORS,
        borderColor: "#151c24",
        borderWidth: 2,
      }],
    },
    options: { plugins: { legend: { display: false } }, cutout: "68%" },
  });

  // Legends
  document.getElementById("currentLegend").innerHTML =
    data.funds.map((f, i) => `
      <div class="legend-row">
        <span class="legend-dot" style="background:${CHART_COLORS[i % CHART_COLORS.length]}"></span>
        <span>${f.fund_name.split(" ").slice(0, 3).join(" ")}</span>
        <span class="legend-pct">${pct(f.current_pct)}</span>
      </div>
    `).join("");

  document.getElementById("targetLegend").innerHTML =
    planFunds.map((f, i) => `
      <div class="legend-row">
        <span class="legend-dot" style="background:${CHART_COLORS[i % CHART_COLORS.length]}"></span>
        <span>${f.fund_name.split(" ").slice(0, 3).join(" ")}</span>
        <span class="legend-pct">${pct(f.target_pct)}</span>
      </div>
    `).join("");
}


async function saveRebalance() {
  const btn = document.getElementById("saveBtn");
  btn.disabled    = true;
  btn.textContent = "Saving…";

  try {
    const res  = await fetch(`/api/client/${CLIENT_ID}/save`, {
      method:  "POST",
      headers: { "Content-Type": "application/json" },
      body:    JSON.stringify({}),
    });
    const data = await res.json();
    showToast(`Recommendation saved — Session #${data.session_id}`, "success");
    await loadHistory();
  } catch {
    showToast("Failed to save. Try again.", "error");
  }

  btn.disabled    = false;
  btn.textContent = "Save recommendation";
}


// ── TAB 2: Holdings ────────────────────────────────────────────────────────

async function loadHoldings() {
  const [holdings, modelFunds] = await Promise.all([
    fetch(`/api/client/${CLIENT_ID}/holdings`).then(r => r.json()),
    fetch("/api/model_funds").then(r => r.json()),
  ]);

  const planIds  = new Set(modelFunds.map(f => f.fund_id));
  const total    = holdings.reduce((s, h) => s + h.current_value, 0);
  const tbody    = document.getElementById("holdingsTbody");
  tbody.innerHTML = "";

  holdings.forEach(h => {
    const inPlan     = planIds.has(h.fund_id);
    const sharePct   = total > 0 ? (h.current_value / total * 100).toFixed(1) : 0;
    const tr         = document.createElement("tr");
    tr.innerHTML = `
      <td><span style="font-family:var(--font-mono);font-size:12px;color:var(--text-3)">${h.fund_id}</span></td>
      <td>${h.fund_name}</td>
      <td>
        <span class="mono">${fmt(h.current_value)}</span>
        <span style="color:var(--text-3);font-size:11px;margin-left:6px">(${sharePct}%)</span>
      </td>
      <td>
        ${inPlan
          ? `<span style="color:var(--buy);font-size:12px">✓ In plan</span>`
          : `<span style="color:var(--review);font-size:12px">⚠ Not in plan</span>`}
      </td>
    `;
    tbody.appendChild(tr);
  });

  // Total row
  const totalRow = document.createElement("tr");
  totalRow.style.fontWeight = "600";
  totalRow.innerHTML = `
    <td colspan="2" style="color:var(--text-2)">TOTAL</td>
    <td class="mono">${fmt(total)}</td>
    <td></td>
  `;
  tbody.appendChild(totalRow);
}


// ── TAB 3: History ─────────────────────────────────────────────────────────

async function loadHistory() {
  const history = await fetch(`/api/client/${CLIENT_ID}/history`).then(r => r.json());
  const el      = document.getElementById("historyList");

  if (!history.length) {
    el.innerHTML = `<div class="empty-cell">No history yet. Save a recommendation first.</div>`;
    return;
  }

  el.innerHTML = history.map(s => `
    <div class="history-card" id="session-${s.session_id}">
      <div class="history-top">
        <div>
          <div class="history-session-id">Session #${s.session_id}</div>
          <div class="history-date">${s.created_at}</div>
        </div>
        <span class="status-badge ${s.status}">${s.status}</span>
      </div>

      <div class="history-nums">
        <div>
          <div class="h-num-label">Portfolio value</div>
          <div class="h-num-value">${fmt(s.portfolio_value)}</div>
        </div>
        <div>
          <div class="h-num-label">To buy</div>
          <div class="h-num-value" style="color:var(--buy)">${fmt(s.total_to_buy)}</div>
        </div>
        <div>
          <div class="h-num-label">To sell</div>
          <div class="h-num-value" style="color:var(--sell)">${fmt(s.total_to_sell)}</div>
        </div>
        <div>
          <div class="h-num-label">Cash needed</div>
          <div class="h-num-value" style="color:var(--gold)">${fmt(s.net_cash_needed)}</div>
        </div>
      </div>

      <details style="margin-bottom:12px">
        <summary style="cursor:pointer;font-size:12px;color:var(--text-3);margin-bottom:8px">
          Show fund actions
        </summary>
        <div class="history-fund-rows">
          ${s.items.map(i => `
            <div class="hfr">
              <span>${i.fund_name}</span>
              <div style="display:flex;gap:10px;align-items:center">
                <span class="badge ${i.action}">${i.action}</span>
                <span class="mono">${fmt(i.amount)}</span>
              </div>
            </div>
          `).join("")}
        </div>
      </details>

      ${s.status === "PENDING" ? `
      <div class="history-actions">
        <button class="btn-sm apply"   onclick="setSessionStatus(${s.session_id}, 'APPLIED')">✓ Mark applied</button>
        <button class="btn-sm dismiss" onclick="setSessionStatus(${s.session_id}, 'DISMISSED')">✕ Dismiss</button>
      </div>` : ""}
    </div>
  `).join("");
}


async function setSessionStatus(sessionId, status) {
  await fetch(`/api/session/${sessionId}/status`, {
    method:  "POST",
    headers: { "Content-Type": "application/json" },
    body:    JSON.stringify({ status }),
  });
  showToast(`Session #${sessionId} marked as ${status}`, "success");
  await loadHistory();
}


// ── TAB 4: Edit Plan ───────────────────────────────────────────────────────

async function loadEditPlan() {
  const funds  = await fetch("/api/model_funds").then(r => r.json());
  _planFunds   = funds;
  const el     = document.getElementById("planSliders");

  el.innerHTML = funds.map(f => `
    <div class="plan-row">
      <div class="plan-row-header">
        <span class="plan-row-name">${f.fund_name}</span>
        <div class="plan-row-right">
          <input
            type="number"
            id="num-${f.fund_id}"
            value="${f.allocation_pct}"
            min="0" max="100" step="1"
            onchange="syncFromNumber('${f.fund_id}')"
            oninput="syncFromNumber('${f.fund_id}')"
          />
          <span style="font-family:var(--font-mono);color:var(--gold)">%</span>
        </div>
      </div>
      <input
        type="range"
        id="range-${f.fund_id}"
        min="0" max="100" step="1"
        value="${f.allocation_pct}"
        oninput="syncFromSlider('${f.fund_id}')"
      />
    </div>
  `).join("");

  _updatePlanTotal();
}


function syncFromSlider(fundId) {
  const val = document.getElementById(`range-${fundId}`).value;
  document.getElementById(`num-${fundId}`).value = val;
  _updatePlanTotal();
}

function syncFromNumber(fundId) {
  const val = document.getElementById(`num-${fundId}`).value;
  document.getElementById(`range-${fundId}`).value = val;
  _updatePlanTotal();
}

function _updatePlanTotal() {
  let total = 0;
  _planFunds.forEach(f => {
    const v = parseFloat(document.getElementById(`num-${f.fund_id}`)?.value ?? 0);
    total += isNaN(v) ? 0 : v;
  });
  const el = document.getElementById("planTotalVal");
  el.textContent = total.toFixed(1) + "%";
  el.className   = "plan-total-number " + (Math.abs(total - 100) < 0.01 ? "ok" : "err");
}


async function savePlan() {
  let total = 0;
  const allocations = {};

  _planFunds.forEach(f => {
    const v = parseFloat(document.getElementById(`num-${f.fund_id}`).value);
    allocations[f.fund_id] = v;
    total += isNaN(v) ? 0 : v;
  });

  const errEl = document.getElementById("planErrorMsg");

  if (Math.abs(total - 100) > 0.01) {
    errEl.textContent = `Allocations sum to ${total.toFixed(2)}% — must be exactly 100%.`;
    return;
  }
  errEl.textContent = "";

  const res  = await fetch("/api/model_funds/update", {
    method:  "POST",
    headers: { "Content-Type": "application/json" },
    body:    JSON.stringify({ allocations }),
  });
  const data = await res.json();

  if (data.error) {
    errEl.textContent = data.error;
    showToast(data.error, "error");
    return;
  }

  showToast("Plan updated — recalculating…", "success");

  // Reload the rebalance tab with new numbers
  await loadRebalance();

  // Switch back to the Rebalance tab so the interviewer sees the updated numbers
  const rebalanceBtn = document.querySelector(".tab-btn");
  showTab("rebalance", rebalanceBtn);
}



// ── AI Suggestion box ──────────────────────────────────────────────────────

async function loadAISuggest() {
  const btn = document.getElementById("suggestBtn");
  const box = document.getElementById("aiSuggestionBox");
  btn.textContent = "Loading…";
  btn.disabled = true;
  box.style.display = "block";
  box.innerHTML = `<div style="color:var(--text-2);font-size:13px">Generating AI analysis…</div>`;

  const res  = await fetch(`/api/client/${CLIENT_ID}/ai-suggest`);
  const data = await res.json();

  btn.textContent = "✦ AI Suggest";
  btn.disabled = false;

  if (data.error) {
    box.innerHTML = `<div style="color:var(--sell)">${data.error}</div>`;
    return;
  }

  const actionsHtml = (data.actions || [])
    .map(a => `<div style="display:flex;gap:8px;align-items:flex-start;margin-bottom:6px">
      <span style="color:var(--gold);flex-shrink:0">→</span>
      <span style="font-size:13px">${a}</span></div>`)
    .join("");

  box.innerHTML = `
    <div style="font-size:12px;font-weight:600;letter-spacing:1px;color:var(--gold);margin-bottom:10px">
      ✦ AI ADVISOR ANALYSIS
    </div>
    <div style="font-size:14px;font-weight:500;margin-bottom:10px;color:var(--text-1)">
      ${data.summary || ""}
    </div>
    ${actionsHtml}
    ${data.rationale ? `<div style="font-size:12px;color:var(--text-2);margin-top:10px;line-height:1.6">${data.rationale}</div>` : ""}
    ${data.caution   ? `<div style="font-size:12px;color:var(--review);margin-top:8px">⚠ ${data.caution}</div>` : ""}
  `;
}