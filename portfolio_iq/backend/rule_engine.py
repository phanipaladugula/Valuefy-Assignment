"""
rule_engine.py — loads rebalance_rules.json and evaluates rules against fund data.

This is the pluggable layer. Swap the JSON file → behavior changes.
No code edits needed to add/change/remove rules.
"""

import json
import os

RULES_PATH = os.path.join(os.path.dirname(__file__), "..", "rules", "rebalance_rules.json")


def load_rules():
    """Read the JSON rule file fresh each time (so live edits take effect)."""
    with open(RULES_PATH, "r") as f:
        return json.load(f)


def _check(condition, context):
    """
    Evaluate a single rule condition against a context dict.
    Supported operators: >, <, >=, <=, ==, !=, between
    """
    field    = condition["field"]
    operator = condition["operator"]
    value    = condition["value"]
    actual   = context.get(field)

    if actual is None:
        return False

    if operator == ">":       return actual > value
    if operator == "<":       return actual < value
    if operator == ">=":      return actual >= value
    if operator == "<=":      return actual <= value
    if operator == "==":      return actual == value
    if operator == "!=":      return actual != value
    if operator == "between":
        lo, hi = value
        return lo <= actual <= hi

    return False


def evaluate_fund(fund_context, portfolio_context):
    """
    Run all fund-level rules against one fund.
    Returns a list of triggered rules, sorted by priority (1 = highest).

    fund_context keys:   drift_pct, drift_pct_abs, current_value, is_model_fund
    portfolio_context:   equity_pct, cash_needed_pct (portfolio-wide numbers)
    """
    rules_data = load_rules()
    triggered  = []

    # Merge fund + portfolio context for evaluation
    ctx = {
        "drift_pct":           fund_context.get("drift_pct", 0),
        "drift_pct_abs":       abs(fund_context.get("drift_pct", 0) or 0),
        "current_value":       fund_context.get("current_value", 0),
        "is_model_fund":       fund_context.get("is_model_fund", True),
        "portfolio_equity_pct": portfolio_context.get("equity_pct", 0),
        "cash_needed_pct":     portfolio_context.get("cash_needed_pct", 0),
    }

    for rule in rules_data["rules"]:
        # Skip portfolio-level rules here (they run separately)
        if rule["condition"]["field"] in ("portfolio_equity_pct", "cash_needed_pct"):
            continue
        if _check(rule["condition"], ctx):
            triggered.append({
                "rule_id":  rule["id"],
                "name":     rule["name"],
                "severity": rule["severity"],
                "message":  rule["message"],
                "action":   rule["action"],
                "priority": rule["priority"],
            })

    # Highest priority first
    triggered.sort(key=lambda r: r["priority"])
    return triggered


def evaluate_portfolio(portfolio_context):
    """
    Run portfolio-level rules (equity concentration, cash needed, etc.).
    Returns list of triggered alerts.
    """
    rules_data = load_rules()
    triggered  = []

    for rule in rules_data["rules"]:
        if rule["condition"]["field"] in ("portfolio_equity_pct", "cash_needed_pct"):
            if _check(rule["condition"], portfolio_context):
                triggered.append({
                    "rule_id":  rule["id"],
                    "name":     rule["name"],
                    "severity": rule["severity"],
                    "message":  rule["message"],
                    "action":   rule["action"],
                })

    return triggered


def get_all_rules():
    """Return the full rules file (used by the Rule Viewer in the UI)."""
    return load_rules()