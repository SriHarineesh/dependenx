"""PDF export of an analysis report (ReportLab)."""
from __future__ import annotations

import io
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

NAVY = colors.HexColor("#0b1220")
BLUE = colors.HexColor("#3b6cf6")
LEVEL = {"HIGH": colors.HexColor("#e5484d"), "MEDIUM": colors.HexColor("#f5a524"), "LOW": colors.HexColor("#30a46c")}
STATE = {"changed": "Changed", "direct": "Directly affected", "indirect": "Indirectly affected", "potential": "Potential (unverified)", "unaffected": "No detected impact"}


def _p(text: Any, style) -> Paragraph:
    return Paragraph(escape(str(text if text is not None else "")), style)


def render_pdf(report: dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm, bottomMargin=14 * mm,
                            title=f"DependenX report {report['meta'].get('analysis_id', '')}", author="DependenX")
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Heading1"], textColor=NAVY, fontSize=18, spaceAfter=4)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], textColor=BLUE, fontSize=12.5, spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9, leading=12)
    small = ParagraphStyle("s", parent=body, fontSize=8, leading=10, textColor=colors.HexColor("#555555"))
    mono = ParagraphStyle("m", parent=small, fontName="Courier")
    meta, summ, risk = report["meta"], report["summary"], report["risk"]
    tbl_style = TableStyle([
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.5), ("FONT", (0, 1), (-1, -1), "Helvetica", 8.5),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2ff")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c9cfdd")), ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ])
    story: list[Any] = []
    story.append(_p("DependenX impact report", h1))
    story.append(_p(f"Project: {meta.get('project')}   |   Analysis: {meta.get('analysis_id')}   |   "
                    f"{meta.get('title') or ''} {('(' + str(meta.get('base_ref')) + ' → ' + str(meta.get('head_ref')) + ')') if meta.get('head_ref') else ''}", small))
    story.append(Spacer(1, 6))
    lvl = risk["level"]
    t = Table([[Paragraph(f"<b>Risk {risk['score']}/100 · {lvl}</b>", ParagraphStyle("r", parent=body, textColor=colors.white, fontSize=12)),
                _p(summ.get("headline"), ParagraphStyle("hl", parent=body, textColor=colors.white))]], colWidths=[45 * mm, None])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, 0), LEVEL.get(lvl, BLUE)), ("BACKGROUND", (1, 0), (1, 0), NAVY),
                           ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    story += [t, Spacer(1, 4)]
    story.append(_p(f"Changed service(s): {', '.join(summ.get('changed_services') or []) or 'none'}. "
                    f"Directly affected: {', '.join(summ.get('direct') or []) or 'none'}. Indirectly affected: {', '.join(summ.get('indirect') or []) or 'none'}. "
                    f"Potential (unverified): {', '.join(summ.get('potential') or []) or 'none'}.", body))

    story.append(_p("Changed files", h2))
    rows = [["File", "Status", "+/-", "Service"]] + [[_p(f["path"], mono), f["status"], f"+{f['additions']} / -{f['deletions']}", f.get("service") or "-"] for f in report["changed_files"]]
    tb = Table(rows, colWidths=[95 * mm, 22 * mm, 22 * mm, None], repeatRows=1)
    tb.setStyle(tbl_style)
    story.append(tb)

    story.append(_p("Detected contract changes", h2))
    if report["changes"]:
        rows = [["ID", "Change", "Element", "Before → After", "Breaking"]]
        for c in report["changes"]:
            rows.append([c["id"], _p(c["kind"].replace("_", " "), body), _p(c["element"], mono), _p(f"{c['previous'] or '-'} → {c['new'] or '-'}", mono), "yes" if c["breaking"] else "no"])
        tb = Table(rows, colWidths=[10 * mm, 34 * mm, 62 * mm, 45 * mm, None], repeatRows=1)
        tb.setStyle(tbl_style)
        story.append(tb)
    else:
        story.append(_p("No contract changes detected in supported files.", body))

    story.append(_p("Affected services and evidence", h2))
    for s in report["affected_services"]:
        story.append(Paragraph(f"<b>{escape(s['name'])}</b> — {STATE.get(s['state'], s['state'])}"
                               + (f" (confidence: {escape(str(s['confidence']))})" if s.get("confidence") else ""), body))
        for r in s["reasons"]:
            story.append(_p("• " + r["explanation"], body))
            for e in r["evidence"]:
                story.append(_p(f"    {e['file']}:{e['line'] or '-'}  {e.get('snippet', '')}", mono))
            if r.get("path"):
                story.append(_p("    Path: " + " → ".join(r["path"]), small))
        for n in s["notes"]:
            story.append(_p("◦ " + n, small))
        story.append(Spacer(1, 3))

    story.append(_p("Risk assessment", h2))
    rows = [["Factor", "Points", "Detail"]] + [[f["factor"], str(f["points"]), _p(f["detail"], body)] for f in risk["factors"]]
    tb = Table(rows, colWidths=[48 * mm, 16 * mm, None], repeatRows=1)
    tb.setStyle(tbl_style)
    story += [tb, Spacer(1, 3), _p(risk["explanation"], small)]

    story.append(_p("Recommended tests", h2))
    for t in report["recommended_tests"]:
        story.append(Paragraph(f"<b>[{t['priority'].upper()}] {escape(t['title'])}</b>", body))
        story.append(_p(t["reason"], small))
    if report["corrective_actions"]:
        story.append(_p("Suggested corrective actions", h2))
        for a in report["corrective_actions"]:
            story.append(_p(f"• {a['action']} — {a['why']}", body))
    story.append(_p("Limitations", h2))
    for l in report.get("limitations", []):
        story.append(_p("• " + l, small))
    doc.build(story)
    return buf.getvalue()
