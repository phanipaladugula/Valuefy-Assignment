"""
app.py — Flask server. Thin layer: routes call db/calculator, return JSON or HTML.
Run with: python app.py
Then open: http://localhost:5050
"""

import os
import sys

# Make sure Python can find the backend package
sys.path.insert(0, os.path.dirname(__file__))

from flask import Flask, jsonify, request, render_template

from backend.db import (
    get_all_clients,
    get_client,
    get_model_funds,
    get_holdings,
    save_rebalance_session,
    update_session_status,
    get_rebalance_history,
    update_model_fund_allocation,
)
from backend.calculator import calculate_rebalancing
from backend.rule_engine import get_all_rules

BASE = os.path.dirname(__file__)

app = Flask(
    __name__,
    template_folder=os.path.join(BASE, "frontend", "templates"),
    static_folder=os.path.join(BASE, "frontend", "static"),
)


# ── HTML Pages ────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    """Landing page — lists all clients."""
    clients = get_all_clients()
    return render_template("index.html", clients=clients)


@app.route("/compare")
def compare():
    return render_template("compare.html", clients=get_all_clients())


@app.route("/admin")
def admin():
    return render_template("admin.html", clients=get_all_clients())


@app.route("/client/<client_id>")
def dashboard(client_id):
    """Main dashboard for one client."""
    client = get_client(client_id)
    if not client:
        return "Client not found", 404
    clients = get_all_clients()
    return render_template("dashboard.html", client=client, clients=clients)


# ── API: read ─────────────────────────────────────────────────────────────────

@app.route("/api/clients")
def api_clients():
    return jsonify(get_all_clients())


@app.route("/api/client/<client_id>/rebalance")
def api_rebalance(client_id):
    """Core endpoint: returns full rebalancing analysis for one client."""
    model_funds = get_model_funds()
    holdings    = get_holdings(client_id)
    result      = calculate_rebalancing(holdings, model_funds)
    return jsonify(result)


@app.route("/api/client/<client_id>/holdings")
def api_holdings(client_id):
    return jsonify(get_holdings(client_id))


@app.route("/api/client/<client_id>/history")
def api_history(client_id):
    return jsonify(get_rebalance_history(client_id))


@app.route("/api/model_funds")
def api_model_funds():
    return jsonify(get_model_funds())


@app.route("/api/rules")
def api_rules():
    """Exposes the full rule engine JSON to the browser (Rule Viewer)."""
    return jsonify(get_all_rules())


@app.route("/api/compare")
def api_compare():
    model_funds = get_model_funds()
    rows = []
    for c in get_all_clients():
        r = calculate_rebalancing(get_holdings(c["client_id"]), model_funds)
        rows.append({**c, **{k: r[k] for k in
            ["total_value","total_to_buy","total_to_sell","net_cash_needed","equity_pct","funds","portfolio_alerts"]}})
    return jsonify(rows)


# ── API: write ────────────────────────────────────────────────────────────────

@app.route("/api/client/<client_id>/save", methods=["POST"])
def api_save(client_id):
    """Save a rebalancing recommendation to the database."""
    model_funds = get_model_funds()
    holdings    = get_holdings(client_id)
    result      = calculate_rebalancing(holdings, model_funds)

    items = [
        {
            "fund_id":            f["fund_id"],
            "fund_name":          f["fund_name"],
            "action":             f["action"],
            "amount":             f["amount"],
            "current_pct":        f["current_pct"],
            "target_pct":         f["target_pct"],
            "post_rebalance_pct": f["post_rebalance_pct"],
            "is_model_fund":      f["is_model_fund"],
        }
        for f in result["funds"]
    ]

    session_id = save_rebalance_session(
        client_id,
        result["total_value"],
        result["total_to_buy"],
        result["total_to_sell"],
        result["net_cash_needed"],
        items,
    )
    return jsonify({"session_id": session_id, "status": "saved"})


@app.route("/api/session/<int:session_id>/status", methods=["POST"])
def api_session_status(session_id):
    """Update a session to APPLIED or DISMISSED."""
    data   = request.get_json()
    status = data.get("status", "PENDING")
    if status not in ("PENDING", "APPLIED", "DISMISSED"):
        return jsonify({"error": "Invalid status. Use PENDING, APPLIED, or DISMISSED."}), 400
    update_session_status(session_id, status)
    return jsonify({"ok": True})


@app.route("/api/model_funds/update", methods=["POST"])
def api_update_model_funds():
    """Save edited plan allocations. Rejects if they don't sum to 100%."""
    data        = request.get_json()
    allocations = data.get("allocations", {})
    total       = sum(float(v) for v in allocations.values())

    if abs(total - 100) > 0.01:
        return jsonify({
            "error": f"Allocations must sum to exactly 100%. Got {total:.2f}%."
        }), 400

    for fund_id, pct in allocations.items():
        update_model_fund_allocation(fund_id, float(pct))

    return jsonify({"ok": True, "message": "Model portfolio updated."})


# ── AI proxy (key stays on server) ────────────────────────────────────────

@app.route("/api/ai/chat", methods=["POST"])
def api_ai_chat():
    from backend.ai import chat as ai_chat
    data = request.get_json()
    client_id = data.get("client_id","")
    messages  = data.get("messages",[])
    if not messages:
        return jsonify({"error":"No messages"}), 400
    return jsonify({"reply": ai_chat(client_id, messages)})


@app.route("/api/client/<client_id>/ai-suggest")
def api_ai_suggest(client_id):
    from backend.ai import suggest_rebalancing
    return jsonify(suggest_rebalancing(client_id))


# ── PDF export ─────────────────────────────────────────────────────────────

@app.route("/api/client/<client_id>/export-pdf")
def api_export_pdf(client_id):
    from backend.ai import suggest_rebalancing
    from backend.pdf_export import generate_pdf
    import io
    from flask import send_file, abort
    client = get_client(client_id)
    if not client: abort(404)
    result     = calculate_rebalancing(get_holdings(client_id), get_model_funds())
    suggestion = suggest_rebalancing(client_id) if os.environ.get("GEMINI_API_KEY") else None
    pdf_bytes  = generate_pdf(client, result, suggestion)
    filename   = f"rebalance_{client_id}_{__import__('datetime').date.today()}.pdf"
    return send_file(io.BytesIO(pdf_bytes), mimetype="application/pdf",
                     as_attachment=True, download_name=filename)


# ── Admin ──────────────────────────────────────────────────────────────────

from backend.db import add_client, add_or_update_holding, update_holding_value, delete_holding

@app.route("/admin/client/add", methods=["POST"])
def admin_add_client():
    d = request.get_json()
    if not all(d.get(k) for k in ("client_id","client_name","total_invested")):
        return jsonify({"error":"client_id, client_name, total_invested required"}), 400
    try:
        add_client(d["client_id"], d["client_name"], float(d["total_invested"]))
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 400

@app.route("/admin/holding/add", methods=["POST"])
def admin_add_holding():
    d = request.get_json()
    if not all(k in d for k in ("client_id","fund_id","fund_name","current_value")):
        return jsonify({"error":"Missing fields"}), 400
    try:
        add_or_update_holding(d["client_id"], d["fund_id"], d["fund_name"], float(d["current_value"]))
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 400

@app.route("/admin/holding/update", methods=["POST"])
def admin_update_holding():
    d = request.get_json()
    if not d.get("holding_id") or d.get("current_value") is None:
        return jsonify({"error":"holding_id and current_value required"}), 400
    update_holding_value(int(d["holding_id"]), float(d["current_value"]))
    return jsonify({"ok": True})

@app.route("/admin/holding/delete", methods=["POST"])
def admin_delete_holding():
    hid = request.get_json().get("holding_id")
    if not hid: return jsonify({"error":"holding_id required"}), 400
    delete_holding(int(hid))
    return jsonify({"ok": True})


# ── Run ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("\n  PortfolioIQ running at http://localhost:5050\n")
    app.run(debug=True, port=5050)