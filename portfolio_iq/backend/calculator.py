"""
calculator.py — pure rebalancing math. No DB, no side effects.

Algorithm:
  1. Total value = sum of ALL holdings (including non-plan funds)
  2. For each plan fund: drift = target_pct - current_pct
  3. Amount to buy/sell = drift / 100 * total_value
  4. Non-plan funds: flagged as REVIEW, no buy/sell amount
"""

from backend.rule_engine import evaluate_fund, evaluate_portfolio


def calculate_rebalancing(holdings, model_funds):
    """
    Main function. Call this with the result of db.get_holdings() and
    db.get_model_funds(). Returns a complete result dict ready for the API.
    """

    # Build a lookup: fund_id → model fund details
    model_map = {f["fund_id"]: f for f in model_funds}

    # Step 1: total value includes every holding, even non-plan funds
    total_value = sum(h["current_value"] for h in holdings)

    fund_rows = []
    seen_ids  = set()

    # Step 2: process plan funds first (in model order)
    for fund_id, mf in model_map.items():
        # Find the matching holding (may not exist if value is 0)
        holding      = next((h for h in holdings if h["fund_id"] == fund_id), None)
        current_value = holding["current_value"] if holding else 0

        current_pct = round(current_value / total_value * 100, 2) if total_value else 0
        target_pct  = float(mf["allocation_pct"])
        drift_pct   = round(target_pct - current_pct, 2)
        amount      = round(drift_pct / 100 * total_value, 2)   # + = buy, - = sell

        if amount > 0:
            action = "BUY"
        elif amount < 0:
            action = "SELL"
        else:
            action = "HOLD"

        # After full rebalancing, this fund will be exactly at target
        post_pct = target_pct

        # Run the rule engine for this fund
        fund_ctx      = {"drift_pct": drift_pct, "current_value": current_value, "is_model_fund": True}
        rules_fired   = evaluate_fund(fund_ctx, {})

        fund_rows.append({
            "fund_id":            fund_id,
            "fund_name":          mf["fund_name"],
            "asset_class":        mf["asset_class"],
            "current_value":      current_value,
            "current_pct":        current_pct,
            "target_pct":         target_pct,
            "drift_pct":          drift_pct,
            "amount":             abs(amount),
            "action":             action,
            "post_rebalance_pct": post_pct,
            "is_model_fund":      True,
            "rules":              rules_fired,
        })
        seen_ids.add(fund_id)

    # Step 3: non-plan funds (e.g. Axis Bluechip F006)
    for h in holdings:
        if h["fund_id"] not in seen_ids:
            current_pct = round(h["current_value"] / total_value * 100, 2) if total_value else 0
            fund_ctx    = {"drift_pct": -current_pct, "current_value": h["current_value"], "is_model_fund": False}
            rules_fired = evaluate_fund(fund_ctx, {})

            fund_rows.append({
                "fund_id":            h["fund_id"],
                "fund_name":          h["fund_name"],
                "asset_class":        "UNKNOWN",
                "current_value":      h["current_value"],
                "current_pct":        current_pct,
                "target_pct":         0.0,
                "drift_pct":          -current_pct,
                "amount":             h["current_value"],
                "action":             "SELL",
                "post_rebalance_pct": 0.0,
                "is_model_fund":      False,
                "rules":              rules_fired,
            })

    # Step 4: summary numbers
    total_to_buy  = round(sum(f["amount"] for f in fund_rows if f["action"] == "BUY"), 2)
    total_to_sell = round(sum(f["amount"] for f in fund_rows if f["action"] == "SELL"), 2)
    net_cash      = round(total_to_buy - total_to_sell, 2)

    # Equity concentration (for portfolio-level rules)
    equity_value  = sum(f["current_value"] for f in fund_rows if f["asset_class"] == "EQUITY")
    equity_pct    = round(equity_value / total_value * 100, 2) if total_value else 0
    cash_needed_pct = round(net_cash / total_value * 100, 2) if total_value else 0

    # Portfolio-level alerts from rule engine
    portfolio_alerts = evaluate_portfolio({
        "equity_pct":      equity_pct,
        "cash_needed_pct": cash_needed_pct,
    })

    # Asset class breakdown (used for charts)
    asset_breakdown = {}
    for f in fund_rows:
        ac = f["asset_class"]
        asset_breakdown[ac] = asset_breakdown.get(ac, 0) + f["current_value"]

    return {
        "total_value":       total_value,
        "funds":             fund_rows,
        "total_to_buy":      total_to_buy,
        "total_to_sell":     total_to_sell,
        "net_cash_needed":   net_cash,
        "equity_pct":        equity_pct,
        "portfolio_alerts":  portfolio_alerts,
        "asset_breakdown":   asset_breakdown,
    }