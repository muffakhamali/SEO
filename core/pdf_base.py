"""
StrathenX — PDF base builder.
All reports use this for consistent branding.
"""

import os
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

from core.brand import (BRAND_NAME, BRAND_TAGLINE, BRAND_COLOR, BRAND_ACCENT,
                         BRAND_LIGHT, BRAND_SUCCESS, BRAND_DANGER, BRAND_WARN)

REPORTS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "reports")

# ── Colors ────────────────────────────────────────────────────────────────────
C_DARK    = colors.HexColor(BRAND_COLOR)
C_ACCENT  = colors.HexColor(BRAND_ACCENT)
C_LIGHT   = colors.HexColor(BRAND_LIGHT)
C_GREEN   = colors.HexColor(BRAND_SUCCESS)
C_RED     = colors.HexColor(BRAND_DANGER)
C_ORANGE  = colors.HexColor(BRAND_WARN)
C_GREY    = colors.HexColor("#6c757d")
C_LINE    = colors.HexColor("#dee2e6")
C_WHITE   = colors.white

# ── Styles ────────────────────────────────────────────────────────────────────
def styles():
    return {
        "brand":   ParagraphStyle("brand",   fontSize=10, textColor=C_ACCENT, fontName="Helvetica-Bold", letterSpacing=2),
        "h1":      ParagraphStyle("h1",      fontSize=24, textColor=C_WHITE,  fontName="Helvetica-Bold", spaceAfter=4),
        "h2":      ParagraphStyle("h2",      fontSize=14, textColor=C_DARK,   fontName="Helvetica-Bold", spaceBefore=14, spaceAfter=6),
        "h3":      ParagraphStyle("h3",      fontSize=11, textColor=C_DARK,   fontName="Helvetica-Bold", spaceBefore=8, spaceAfter=4),
        "body":    ParagraphStyle("body",    fontSize=10, textColor=C_DARK,   leading=16, spaceAfter=4),
        "small":   ParagraphStyle("small",   fontSize=8,  textColor=C_GREY,   leading=12),
        "footer":  ParagraphStyle("footer",  fontSize=8,  textColor=C_GREY,   alignment=TA_CENTER, spaceBefore=8),
        "center":  ParagraphStyle("center",  fontSize=10, textColor=C_DARK,   alignment=TA_CENTER),
        "white":   ParagraphStyle("white",   fontSize=10, textColor=C_WHITE,  leading=16),
        "subtitle":ParagraphStyle("subtitle",fontSize=13, textColor=colors.HexColor("#aabbcc"), spaceAfter=8),
    }

def new_doc(filename):
    os.makedirs(REPORTS_DIR, exist_ok=True)
    return SimpleDocTemplate(
        os.path.join(REPORTS_DIR, filename),
        pagesize=A4,
        rightMargin=2*cm, leftMargin=2*cm,
        topMargin=2*cm, bottomMargin=2*cm
    )

def cover_block(story, title, subtitle, domain, s):
    """Dark navy cover header block."""
    cover_data = [[
        Paragraph(BRAND_NAME.upper(), s["brand"]),
        Paragraph(""),
    ],[
        Paragraph(title, s["h1"]),
        Paragraph(""),
    ],[
        Paragraph(subtitle, s["subtitle"]),
        Paragraph(""),
    ],[
        Paragraph(f"<font size=9 color='#667788'>{domain} · {datetime.today().strftime('%B %d, %Y')} · Confidential</font>", ParagraphStyle("m", fontSize=9, textColor=colors.HexColor("#667788"))),
        Paragraph(""),
    ]]
    cover_table = Table(cover_data, colWidths=[14*cm, 3*cm])
    cover_table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), C_DARK),
        ("PADDING", (0,0), (-1,-1), 0),
        ("LEFTPADDING", (0,0), (-1,-1), 30),
        ("TOPPADDING", (0,0), (0,0), 30),
        ("BOTTOMPADDING", (0,-1), (-1,-1), 30),
    ]))
    story.append(cover_table)
    story.append(Spacer(1, 0.4*cm))

def score_block(story, score, label, summary, s):
    """Score card with colored circle."""
    if score >= 75:
        sc = C_GREEN
    elif score >= 50:
        sc = C_ORANGE
    else:
        sc = C_RED

    score_data = [[
        Paragraph(f"<font size=40 color='{sc.hexval()}'><b>{score}</b></font><br/><font size=9 color='grey'>/100</font>",
                  ParagraphStyle("sc", alignment=TA_CENTER, leading=44)),
        Paragraph(f"<b>{label}</b><br/><font size=10 color='#555555'>{summary}</font>",
                  ParagraphStyle("sl", fontSize=14, leading=22)),
    ]]
    t = Table(score_data, colWidths=[4*cm, 13*cm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), C_LIGHT),
        ("PADDING", (0,0), (-1,-1), 16),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("GRID", (0,0), (-1,-1), 0.5, C_LINE),
    ]))
    story.append(t)
    story.append(Spacer(1, 0.3*cm))

def section_header(story, title, s):
    story.append(Paragraph(title, s["h2"]))
    story.append(HRFlowable(width="100%", thickness=1, color=C_LINE, spaceAfter=8))

def plain_box(story, text, s):
    """Green 'In plain terms' box."""
    data = [[Paragraph(f"<b>In plain terms</b><br/>{text}", ParagraphStyle("pb", fontSize=10, textColor=colors.HexColor("#166534"), leading=16))]]
    t = Table(data, colWidths=[17*cm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), colors.HexColor("#f0fff4")),
        ("LEFTPADDING", (0,0), (-1,-1), 14),
        ("RIGHTPADDING", (0,0), (-1,-1), 14),
        ("TOPPADDING", (0,0), (-1,-1), 10),
        ("BOTTOMPADDING", (0,0), (-1,-1), 10),
        ("LINEBEFORETABLE", (0,0), (0,-1), 4, C_GREEN),
    ]))
    story.append(t)
    story.append(Spacer(1, 0.2*cm))

def fix_block(story, label, current, problem, fix, s):
    """Orange Current→Wrong→Fix block."""
    content = f"<b>{label}</b><br/><font color='#555555'>Current: {current}</font><br/><font color='#e63946'>Problem: {problem}</font><br/><font color='#166534'><b>Fix: {fix}</b></font>"
    data = [[Paragraph(content, ParagraphStyle("fb", fontSize=10, leading=18))]]
    t = Table(data, colWidths=[17*cm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), colors.HexColor("#fff8f0")),
        ("LEFTPADDING", (0,0), (-1,-1), 14),
        ("RIGHTPADDING", (0,0), (-1,-1), 14),
        ("TOPPADDING", (0,0), (-1,-1), 10),
        ("BOTTOMPADDING", (0,0), (-1,-1), 10),
        ("LINEBEFORETABLE", (0,0), (0,-1), 4, C_ORANGE),
    ]))
    story.append(t)
    story.append(Spacer(1, 0.2*cm))

def standard_table(story, headers, rows, col_widths=None):
    """Standard branded table."""
    if not col_widths:
        col_widths = [17/len(headers)*cm] * len(headers)
    data = [headers] + rows
    t = Table(data, colWidths=col_widths)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), C_DARK),
        ("TEXTCOLOR", (0,0), (-1,0), C_WHITE),
        ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
        ("FONTSIZE", (0,0), (-1,-1), 9),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [C_WHITE, C_LIGHT]),
        ("GRID", (0,0), (-1,-1), 0.5, C_LINE),
        ("PADDING", (0,0), (-1,-1), 8),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
    ]))
    story.append(t)
    story.append(Spacer(1, 0.3*cm))

def pdf_footer_block(story, s):
    story.append(Spacer(1, 1*cm))
    story.append(HRFlowable(width="100%", thickness=1, color=C_LINE))
    story.append(Paragraph(
        f"{BRAND_NAME} · {BRAND_TAGLINE} · {datetime.today().strftime('%B %d, %Y')} · Confidential",
        s["footer"]
    ))
