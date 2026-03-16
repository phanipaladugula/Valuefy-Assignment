/**
 * main.js — shared utilities loaded on every page.
 * Covers: AI chat panel, rule viewer modal, tab switcher, toast.
 */

"use strict";

// ── Helpers ────────────────────────────────────────────────────────────────

/** Format a number as Indian rupees: ₹1,23,456 */
function fmt(n) {
  if (n === null || n === undefined) return "—";
  return "₹" + Number(n).toLocaleString("en-IN");
}

/** Format a number as a percentage with one decimal: 14.5% */
function pct(n) {
  if (n === null || n === undefined) return "—";
  return Number(n).toFixed(1) + "%";
}


// ── Toast notification ─────────────────────────────────────────────────────

function showToast(message, type = "success") {
  const el = document.getElementById("toast");
  el.textContent = message;
  el.className   = `toast toast-${type} show`;
  setTimeout(() => el.classList.remove("show"), 3200);
}


// ── Tab switcher ───────────────────────────────────────────────────────────

function showTab(name, clickedBtn) {
  // Hide all panels, deactivate all buttons
  document.querySelectorAll(".tab-panel").forEach(p => p.classList.remove("active"));
  document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));

  // Show target panel and mark button active
  document.getElementById("tab-" + name).classList.add("active");
  clickedBtn.classList.add("active");
}


// ── AI chat panel ──────────────────────────────────────────────────────────

let _aiOpen = false;
let _aiHistory = [];   // conversation history sent to the API each turn

function toggleAI() {
  _aiOpen = !_aiOpen;
  document.getElementById("aiPanel").classList.toggle("open", _aiOpen);
  if (_aiOpen) document.getElementById("aiInput").focus();
}

async function sendAI() {
  const inputEl = document.getElementById("aiInput");
  const userMsg = inputEl.value.trim();
  if (!userMsg) return;
  inputEl.value = "";

  _appendMsg(userMsg, "user");
  _aiHistory.push({ role: "user", content: userMsg });

  const thinkingEl = _appendMsg("Thinking…", "assistant", true);

  try {
    // ── SERVER-SIDE PROXY ──────────────────────────────────────────────────
    // We POST to our own Flask server at /api/ai/chat.
    // The API key lives in the server's environment variable — never in the browser.
    // The server also injects live portfolio data (RAG) before calling Anthropic.
    const response = await fetch("/api/ai/chat", {
      method:  "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        client_id: window.CLIENT_ID || "",
        messages:  _aiHistory,
      }),
    });

    const data  = await response.json();
    const reply = data.reply ?? data.error ?? "Sorry, no response received.";

    thinkingEl.querySelector(".msg-bubble").textContent = reply;
    _aiHistory.push({ role: "assistant", content: reply });

  } catch (err) {
    thinkingEl.querySelector(".msg-bubble").textContent =
      "Could not reach server. Is Flask running?";
  }
}

function _appendMsg(text, role, isTemporary = false) {
  const wrap = document.getElementById("aiMessages");
  const div  = document.createElement("div");
  div.className = `ai-msg ${role}`;
  div.innerHTML = `<div class="msg-bubble">${text}</div>`;
  wrap.appendChild(div);
  wrap.scrollTop = wrap.scrollHeight;
  return div;
}


// ── Rule Viewer modal ──────────────────────────────────────────────────────

async function openRulesViewer() {
  const modal = document.getElementById("rulesModal");
  const body  = document.getElementById("rulesBody");
  modal.classList.add("open");
  body.innerHTML = "<p style='color:var(--text-2)'>Loading…</p>";

  try {
    const res  = await fetch("/api/rules");
    const data = await res.json();
    body.innerHTML = _renderRules(data);
  } catch {
    body.innerHTML = "<p style='color:var(--sell)'>Failed to load rules.</p>";
  }
}

function closeModal(e) {
  // Called from the backdrop — close only if clicking outside modal-box
  document.getElementById("rulesModal").classList.remove("open");
}

function _renderRules(data) {
  const intro = `
    <p style="color:var(--text-2);font-size:13px;margin-bottom:18px;line-height:1.7">
      ${data.description}<br>
      <span style="font-family:var(--font-mono);color:var(--text-3)">
        v${data.version} &nbsp;·&nbsp; ${data.rules.length} rules loaded
      </span>
    </p>`;

  const cards = data.rules.map(r => `
    <div class="rule-card">
      <div class="rule-card-header">
        <span class="rule-card-name">${r.name}</span>
        <span class="rule-tag ${r.severity}">${r.severity.toUpperCase()}</span>
      </div>
      <div class="rule-card-id">${r.id} &nbsp;·&nbsp; Priority ${r.priority}</div>
      <div class="rule-card-msg">${r.message}</div>
      <div class="rule-condition-pill">
        if ${r.condition.field} ${r.condition.operator} ${JSON.stringify(r.condition.value)}
        &nbsp;→&nbsp; ${r.action}
      </div>
    </div>
  `).join("");

  return intro + cards;
}