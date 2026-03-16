"""
pdf_export.py — generates a professional rebalancing report as a PDF.
Uses reportlab. Returns bytes that Flask sends as a file download.
"""

import io
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
)
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT


# ── Brand colours ──────────────────────────────────────────────────────────
DARK_BG   = colors.HexColor("#0f1419")
GOLD      = colors.HexColor("#c9a84c")
BUY_CLR   = colors.HexColor("#2ec99a")
SELL_CLR  = colors.HexColor("#ef5f5f")
REVIEW    = colors.HexColor("#f0a030")
TEXT_1    = colors.HexColor("#1a1a2e")
TEXT_2    = colors.HexColor("#4a5568")
BORDER    = colors.HexColor("#e2e8f0")
LIGHT_BG  = colors.HexColor("#f8fafc")
GOLD_LITE = colors.HexColor("#fef9ec")


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("title",
            fontName="Helvetica-Bold", fontSize=22,
            textColor=TEXT_1, spaceAfter=4),
        "subtitle": ParagraphStyle("subtitle",
            fontName="Helvetica", fontSize=11,
            textColor=TEXT_2, spaceAfter=2),
        "eyebrow": ParagraphStyle("eyebrow",
            fontName="Helvetica-Bold", fontSize=8,
            textColor=GOLD, spaceBefore=16, spaceAfter=6,
            letterSpacing=1.5),
        "body": ParagraphStyle("body",
            fontName="Helvetica", fontSize=10,
            textColor=TEXT_1, leading=15),
        "small": ParagraphStyle("small",
            fontName="Helvetica", fontSize=8,
            textColor=TEXT_2, leading=12),
        "action_buy":    ParagraphStyle("ab", fontName="Helvetica-Bold",
            fontSize=9, textColor=BUY_CLR),
        "action_sell":   ParagraphStyle("as", fontName="Helvetica-Bold",
            fontSize=9, textColor=SELL_CLR),
        "action_review": ParagraphStyle("ar", fontName="Helvetica-Bold",
            fontSize=9, textColor=REVIEW),
        "action_hold":   ParagraphStyle("ah", fontName="Helvetica-Bold",
            fontSize=9, textColor=TEXT_2),
    }


def generate_pdf(client: dict, result: dict, suggestion: dict = None) -> bytes:
    """
    Build a PDF rebalancing report.

    Args:
        client:     dict from db.get_client()
        result:     dict from calculator.calculate_rebalancing()
        suggestion: optional dict from ai.suggest_rebalancing()

    Returns:
        Raw PDF bytes — pass directly to Flask send_file().
    """
    buf    = io.BytesIO()
    doc    = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=20*mm,  rightMargin=20*mm,
        topMargin=18*mm,   bottomMargin=18*mm,
    )
    W = A4[0] - 40*mm   # usable width
    S = _styles()
    story = []

    # ── Header ──────────────────────────────────────────────────────────────
    story.append(Paragraph("PORTFOLIOIQ", S["eyebrow"]))
    story.append(Paragraph("Rebalancing Report", S["title"]))
    story.append(Paragraph(
        f"{client['client_name']}  ·  Generated {datetime.now().strftime('%d %b %Y, %H:%M')}",
        S["subtitle"],
    ))
    story.append(HRFlowable(width=W, thickness=1, color=GOLD, spaceAfter=14))

    # ── Summary cards (as a 4-column table) ─────────────────────────────────
    def card(label, value, clr=TEXT_1):
        return [
            Paragraph(label.upper(), ParagraphStyle("cl",
                fontName="Helvetica", fontSize=7, textColor=TEXT_2,
                letterSpacing=0.8, spaceBefore=0, spaceAfter=2)),
            Paragraph(value, ParagraphStyle("cv",
                fontName="Helvetica-Bold", fontSize=13, textColor=clr)),
        ]

    summary_data = [[
        card("Portfolio value",  f"₹{result['total_value']:,.0f}"),
        card("Total to buy",     f"₹{result['total_to_buy']:,.0f}",  BUY_CLR),
        card("Total to sell",    f"₹{result['total_to_sell']:,.0f}", SELL_CLR),
        card("Fresh cash needed",f"₹{result['net_cash_needed']:,.0f}", GOLD),
    ]]
    col_w = W / 4
    summary_tbl = Table(summary_data, colWidths=[col_w]*4)
    summary_tbl.setStyle(TableStyle([
        ("BOX",         (0,0),(-1,-1), 0.5, BORDER),
        ("INNERGRID",   (0,0),(-1,-1), 0.5, BORDER),
        ("BACKGROUND",  (0,0),(-1,-1), LIGHT_BG),
        ("TOPPADDING",  (0,0),(-1,-1), 10),
        ("BOTTOMPADDING",(0,0),(-1,-1), 10),
        ("LEFTPADDING", (0,0),(-1,-1), 10),
        ("RIGHTPADDING",(0,0),(-1,-1), 10),
        ("VALIGN",      (0,0),(-1,-1), "MIDDLE"),
    ]))
    story.append(summary_tbl)
    story.append(Spacer(1, 16))

    # ── AI suggestion block (if provided) ───────────────────────────────────
    if suggestion and "summary" in suggestion:
        story.append(Paragraph("AI ADVISOR SUMMARY", S["eyebrow"]))
        ai_rows = []
        ai_rows.append([
            Paragraph(suggestion.get("summary",""), S["body"]),
        ])
        if suggestion.get("rationale"):
            ai_rows.append([Paragraph(suggestion["rationale"], S["small"])])
        if suggestion.get("caution"):
            ai_rows.append([Paragraph(f"⚠ {suggestion['caution']}", ParagraphStyle(
                "caut", fontName="Helvetica-Oblique", fontSize=9, textColor=REVIEW))])

        ai_tbl = Table(ai_rows, colWidths=[W])
        ai_tbl.setStyle(TableStyle([
            ("BACKGROUND",   (0,0),(-1,-1), GOLD_LITE),
            ("BOX",          (0,0),(-1,-1), 0.5, GOLD),
            ("LEFTPADDING",  (0,0),(-1,-1), 12),
            ("RIGHTPADDING", (0,0),(-1,-1), 12),
            ("TOPPADDING",   (0,0),(-1,-1), 8),
            ("BOTTOMPADDING",(0,0),(-1,-1), 8),
        ]))
        story.append(ai_tbl)
        story.append(Spacer(1, 16))

        if suggestion.get("actions"):
            story.append(Paragraph("RECOMMENDED ACTIONS", S["eyebrow"]))
            for act in suggestion["actions"]:
                story.append(Paragraph(f"• {act}", S["body"]))
            story.append(Spacer(1, 12))

    # ── Fund-by-fund table ───────────────────────────────────────────────────
    story.append(Paragraph("FUND BREAKDOWN", S["eyebrow"]))

    header = ["Fund", "Asset\nClass", "Current\n%", "Target\n%", "Drift", "Action", "Amount (₹)"]
    hdr_style = ParagraphStyle("th",
        fontName="Helvetica-Bold", fontSize=8, textColor=colors.white, leading=10)

    rows = [[Paragraph(h, hdr_style) for h in header]]

    action_styles = {
        "BUY":    S["action_buy"],
        "SELL":   S["action_sell"],
        "REVIEW": S["action_review"],
        "HOLD":   S["action_hold"],
    }
    cell_style = ParagraphStyle("cell",
        fontName="Helvetica", fontSize=8, textColor=TEXT_1, leading=10)
    mono_style = ParagraphStyle("mono",
        fontName="Courier", fontSize=8, textColor=TEXT_1, leading=10)

    for f in result["funds"]:
        drift_str = (
            f"+{f['drift_pct']}%" if f["drift_pct"] and f["drift_pct"] > 0
            else (f"{f['drift_pct']}%" if f["drift_pct"] is not None else "—")
        )
        rows.append([
            Paragraph(f["fund_name"], cell_style),
            Paragraph(f["asset_class"], cell_style),
            Paragraph(f"{f['current_pct']}%", mono_style),
            Paragraph(f"{f['target_pct']}%" if f["target_pct"] is not None else "—", mono_style),
            Paragraph(drift_str, mono_style),
            Paragraph(f["action"], action_styles.get(f["action"], cell_style)),
            Paragraph(f"₹{f['amount']:,.0f}", mono_style),
        ])

    col_widths = [W*0.30, W*0.10, W*0.09, W*0.09, W*0.09, W*0.10, W*0.13]
    fund_tbl = Table(rows, colWidths=col_widths, repeatRows=1)

    # Row colours
    row_cmds = []
    for i, f in enumerate(result["funds"], start=1):
        bg = (
            colors.HexColor("#f0fdf8") if f["action"] == "BUY"
            else colors.HexColor("#fff5f5") if f["action"] == "SELL"
            else colors.HexColor("#fffbeb") if f["action"] == "REVIEW"
            else colors.white
        )
        row_cmds.append(("BACKGROUND", (0,i), (-1,i), bg))

    fund_tbl.setStyle(TableStyle([
        ("BACKGROUND",   (0,0), (-1,0), DARK_BG),
        ("BOX",          (0,0), (-1,-1), 0.5, BORDER),
        ("INNERGRID",    (0,0), (-1,-1), 0.3, BORDER),
        ("TOPPADDING",   (0,0), (-1,-1), 6),
        ("BOTTOMPADDING",(0,0), (-1,-1), 6),
        ("LEFTPADDING",  (0,0), (-1,-1), 6),
        ("RIGHTPADDING", (0,0), (-1,-1), 6),
        ("VALIGN",       (0,0), (-1,-1), "MIDDLE"),
        *row_cmds,
    ]))
    story.append(fund_tbl)

    # ── Rule engine alerts ───────────────────────────────────────────────────
    alerts = result.get("portfolio_alerts", [])
    if alerts:
        story.append(Spacer(1, 14))
        story.append(Paragraph("RULE ENGINE ALERTS", S["eyebrow"]))
        for a in alerts:
            story.append(Paragraph(
                f"[{a['rule_id']}] {a['message']}",
                ParagraphStyle("al", fontName="Helvetica", fontSize=9,
                    textColor=REVIEW, leading=13)
            ))

    # ── Footer ───────────────────────────────────────────────────────────────
    story.append(Spacer(1, 20))
    story.append(HRFlowable(width=W, thickness=0.5, color=BORDER))
    story.append(Paragraph(
        "This report is generated by PortfolioIQ and is for informational purposes only. "
        "Consult a SEBI-registered advisor before making investment decisions.",
        S["small"],
    ))

    doc.build(story)
    buf.seek(0)
    return buf.read()