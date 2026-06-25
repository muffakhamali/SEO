#!/usr/bin/env python3
"""
RankPilot — Site Audit
Crawls a website and generates a PDF report with SEO scores and recommendations.
"""

import os
import sys
import json
import requests
from datetime import datetime
from urllib.parse import urljoin, urlparse
from base64 import b64encode

# ── Config ────────────────────────────────────────────────────────────────────
DATAFORSEO_USER = "mir@cleverx.com"
DATAFORSEO_PASS = "5a38a55ec75e33fd"
REPORTS_DIR = os.path.join(os.path.dirname(__file__), "../reports")

def dfs_auth():
    token = b64encode(f"{DATAFORSEO_USER}:{DATAFORSEO_PASS}".encode()).decode()
    return {"Authorization": f"Basic {token}", "Content-Type": "application/json"}

# ── Fetch on-page data ────────────────────────────────────────────────────────
def fetch_onpage(url):
    print(f"  Scanning {url}...")
    payload = [{"url": url, "enable_javascript": True, "accept_language": "en"}]
    r = requests.post(
        "https://api.dataforseo.com/v3/on_page/instant_pages",
        headers=dfs_auth(),
        json=payload
    )
    data = r.json()
    items = data.get("tasks", [{}])[0].get("result", [{}])[0].get("items", [])
    return items[0] if items else {}

# ── Score calculator ──────────────────────────────────────────────────────────
def calculate_scores(page):
    meta = page.get("meta", {})
    checks = page.get("checks", {})
    timing = page.get("page_timing", {})
    content = meta.get("content", {})

    scores = {}
    issues = []
    wins = []

    # Title
    title = meta.get("title", "")
    title_len = meta.get("title_length", 0)
    if not title:
        scores["title"] = 0
        issues.append("❌ Missing page title")
    elif title_len < 30:
        scores["title"] = 50
        issues.append(f"⚠️  Title too short ({title_len} chars) — aim for 50-60")
    elif title_len > 70:
        scores["title"] = 70
        issues.append(f"⚠️  Title too long ({title_len} chars) — aim for 50-60")
    else:
        scores["title"] = 100
        wins.append(f"✅ Title length is good ({title_len} chars)")

    # Meta description
    desc = meta.get("description", "")
    desc_len = meta.get("description_length", 0)
    if not desc:
        scores["description"] = 0
        issues.append("❌ Missing meta description")
    elif desc_len < 100:
        scores["description"] = 50
        issues.append(f"⚠️  Meta description too short ({desc_len} chars) — aim for 130-160")
    elif desc_len > 170:
        scores["description"] = 70
        issues.append(f"⚠️  Meta description too long ({desc_len} chars) — aim for 130-160")
    else:
        scores["description"] = 100
        wins.append(f"✅ Meta description length is good ({desc_len} chars)")

    # H1
    htags = meta.get("htags", {})
    h1s = htags.get("h1", [])
    if not h1s:
        scores["h1"] = 0
        issues.append("❌ Missing H1 tag")
    elif len(h1s) > 1:
        scores["h1"] = 60
        issues.append(f"⚠️  Multiple H1 tags ({len(h1s)}) — use only one")
    else:
        scores["h1"] = 100
        wins.append("✅ H1 tag present")

    # Content
    word_count = content.get("plain_text_word_count", 0)
    if word_count < 300:
        scores["content"] = 20
        issues.append(f"❌ Very thin content ({word_count} words) — aim for 800+")
    elif word_count < 600:
        scores["content"] = 50
        issues.append(f"⚠️  Thin content ({word_count} words) — aim for 800+")
    elif word_count < 800:
        scores["content"] = 75
        issues.append(f"⚠️  Content could be richer ({word_count} words)")
    else:
        scores["content"] = 100
        wins.append(f"✅ Good content length ({word_count} words)")

    # Images alt text
    images = meta.get("images_count", 0)
    no_alt = checks.get("no_image_alt", False)
    if no_alt and images > 0:
        scores["images"] = 30
        issues.append(f"❌ {images} images missing alt text — add keyword-rich descriptions")
    else:
        scores["images"] = 100
        wins.append(f"✅ Images have alt text")

    # HTTPS
    if checks.get("is_https"):
        scores["https"] = 100
        wins.append("✅ HTTPS enabled")
    else:
        scores["https"] = 0
        issues.append("❌ Not using HTTPS — critical security and ranking issue")

    # Page speed
    tti = timing.get("time_to_interactive", 0)
    if tti < 500:
        scores["speed"] = 100
        wins.append(f"✅ Fast page speed ({tti}ms)")
    elif tti < 1500:
        scores["speed"] = 75
        issues.append(f"⚠️  Page speed could improve ({tti}ms)")
    else:
        scores["speed"] = 40
        issues.append(f"❌ Slow page speed ({tti}ms) — hurts rankings and conversions")

    # Render blocking
    if checks.get("has_render_blocking_resources"):
        issues.append("⚠️  Render-blocking scripts/styles detected — slowing page load")
        scores["speed"] = max(scores.get("speed", 100) - 20, 0)

    # Canonical
    if checks.get("canonical"):
        scores["canonical"] = 100
        wins.append("✅ Canonical tag present")
    else:
        scores["canonical"] = 0
        issues.append("❌ Missing canonical tag — risk of duplicate content issues")

    # Overall score
    overall = round(sum(scores.values()) / len(scores))

    return overall, scores, issues, wins

# ── Generate PDF ──────────────────────────────────────────────────────────────
def generate_pdf(url, page, overall, scores, issues, wins):
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import cm
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
        from reportlab.lib.enums import TA_CENTER, TA_LEFT
    except ImportError:
        print("  Installing reportlab...")
        os.system(f"{sys.executable} -m pip install reportlab -q")
        from reportlab.lib.pagesizes import A4
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import cm
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
        from reportlab.lib.enums import TA_CENTER, TA_LEFT

    domain = urlparse(url).netloc or url.replace("sc-domain:", "")
    os.makedirs(REPORTS_DIR, exist_ok=True)
    date_str = datetime.today().strftime("%Y-%m-%d")
    filename = os.path.join(REPORTS_DIR, f"{domain}-audit-{date_str}.pdf")

    doc = SimpleDocTemplate(filename, pagesize=A4,
                            rightMargin=2*cm, leftMargin=2*cm,
                            topMargin=2*cm, bottomMargin=2*cm)

    # Colors
    DARK = colors.HexColor("#1a1a2e")
    ACCENT = colors.HexColor("#4361ee")
    GREEN = colors.HexColor("#2dc653")
    RED = colors.HexColor("#e63946")
    ORANGE = colors.HexColor("#f4a261")
    LIGHT_GREY = colors.HexColor("#f8f9fa")
    MID_GREY = colors.HexColor("#6c757d")

    score_color = GREEN if overall >= 70 else ORANGE if overall >= 50 else RED

    styles = getSampleStyleSheet()
    style_h1 = ParagraphStyle("h1", fontSize=24, textColor=DARK, spaceAfter=4, fontName="Helvetica-Bold")
    style_h2 = ParagraphStyle("h2", fontSize=14, textColor=ACCENT, spaceAfter=6, spaceBefore=12, fontName="Helvetica-Bold")
    style_body = ParagraphStyle("body", fontSize=10, textColor=DARK, spaceAfter=4, leading=16)
    style_sub = ParagraphStyle("sub", fontSize=9, textColor=MID_GREY, spaceAfter=2)
    style_issue = ParagraphStyle("issue", fontSize=10, textColor=DARK, spaceAfter=5, leading=14, leftIndent=10)

    story = []

    # Header
    story.append(Paragraph("RankPilot", ParagraphStyle("brand", fontSize=11, textColor=ACCENT, fontName="Helvetica-Bold")))
    story.append(Paragraph("SEO Site Audit Report", style_h1))
    story.append(Paragraph(f"<b>Domain:</b> {domain}", style_body))
    story.append(Paragraph(f"<b>Date:</b> {datetime.today().strftime('%B %d, %Y')}", style_body))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#dee2e6"), spaceAfter=12))

    # Score card
    meta = page.get("meta", {})
    score_label = "Excellent" if overall >= 80 else "Good" if overall >= 70 else "Needs Work" if overall >= 50 else "Poor"

    score_data = [
        [Paragraph(f"<font size=48 color='{score_color.hexval()}'><b>{overall}</b></font>", ParagraphStyle("score", alignment=TA_CENTER)),
         Paragraph(f"<b>{score_label}</b><br/><font size=9 color='grey'>Overall SEO Score</font>", ParagraphStyle("label", fontSize=14, leading=20))],
    ]
    score_table = Table(score_data, colWidths=[6*cm, 10*cm])
    score_table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), LIGHT_GREY),
        ("ROUNDEDCORNERS", [8]),
        ("PADDING", (0,0), (-1,-1), 12),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
    ]))
    story.append(score_table)
    story.append(Spacer(1, 0.4*cm))

    # Category scores table
    story.append(Paragraph("Category Scores", style_h2))
    cat_labels = {
        "title": "Page Title",
        "description": "Meta Description",
        "h1": "H1 Heading",
        "content": "Content Quality",
        "images": "Image Alt Text",
        "https": "HTTPS / Security",
        "speed": "Page Speed",
        "canonical": "Canonical Tag"
    }
    cat_data = [["Category", "Score", "Status"]]
    for key, label in cat_labels.items():
        s = scores.get(key, 0)
        status = "✅ Good" if s >= 80 else "⚠️ Improve" if s >= 50 else "❌ Fix"
        cat_data.append([label, f"{s}/100", status])

    cat_table = Table(cat_data, colWidths=[8*cm, 3*cm, 5*cm])
    cat_table.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), ACCENT),
        ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
        ("FONTSIZE", (0,0), (-1,-1), 10),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, LIGHT_GREY]),
        ("GRID", (0,0), (-1,-1), 0.5, colors.HexColor("#dee2e6")),
        ("PADDING", (0,0), (-1,-1), 8),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
    ]))
    story.append(cat_table)

    # Page details
    story.append(Paragraph("Page Details", style_h2))
    title = meta.get("title", "Not set")
    desc = meta.get("description", "Not set")
    h1s = meta.get("htags", {}).get("h1", ["Not set"])
    words = meta.get("content", {}).get("plain_text_word_count", 0)
    images = meta.get("images_count", 0)

    details = [
        ["Title", title[:80] + ("..." if len(title) > 80 else "")],
        ["Meta Description", desc[:80] + ("..." if len(desc) > 80 else "")],
        ["H1", h1s[0][:80] if h1s else "Not set"],
        ["Word Count", str(words)],
        ["Images", str(images)],
        ["Internal Links", str(meta.get("internal_links_count", 0))],
        ["External Links", str(meta.get("external_links_count", 0))],
    ]
    det_table = Table(details, colWidths=[4*cm, 12*cm])
    det_table.setStyle(TableStyle([
        ("FONTNAME", (0,0), (0,-1), "Helvetica-Bold"),
        ("FONTSIZE", (0,0), (-1,-1), 9),
        ("ROWBACKGROUNDS", (0,0), (-1,-1), [colors.white, LIGHT_GREY]),
        ("GRID", (0,0), (-1,-1), 0.5, colors.HexColor("#dee2e6")),
        ("PADDING", (0,0), (-1,-1), 8),
        ("VALIGN", (0,0), (-1,-1), "TOP"),
    ]))
    story.append(det_table)

    # Issues
    if issues:
        story.append(Paragraph("Issues to Fix", style_h2))
        for issue in issues:
            story.append(Paragraph(issue, style_issue))

    # Wins
    if wins:
        story.append(Paragraph("What's Working", style_h2))
        for win in wins:
            story.append(Paragraph(win, style_issue))

    # Footer
    story.append(Spacer(1, 1*cm))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#dee2e6")))
    story.append(Paragraph(
        f"Generated by RankPilot · {datetime.today().strftime('%B %d, %Y')} · Confidential",
        ParagraphStyle("footer", fontSize=8, textColor=MID_GREY, alignment=TA_CENTER, spaceBefore=8)
    ))

    doc.build(story)
    return filename

# ── Main ──────────────────────────────────────────────────────────────────────
def run(url):
    print(f"\n🔍 RankPilot Site Audit — {url}")
    print(f"📅 {datetime.today().strftime('%Y-%m-%d %H:%M')}\n")

    print("Step 1/3 — Fetching page data...")
    page = fetch_onpage(url)

    if not page:
        print("❌ Could not fetch page. Check the URL and try again.")
        return

    print("Step 2/3 — Calculating scores...")
    overall, scores, issues, wins = calculate_scores(page)

    print(f"\n{'='*50}")
    print(f"  Overall SEO Score: {overall}/100")
    print(f"{'='*50}\n")

    print(f"Issues found: {len(issues)}")
    for i in issues:
        print(f"  {i}")

    print(f"\nWhat's working: {len(wins)}")
    for w in wins:
        print(f"  {w}")

    print("\nStep 3/3 — Generating PDF report...")
    pdf_path = generate_pdf(url, page, overall, scores, issues, wins)
    print(f"\n✅ Report saved: {pdf_path}")

    # Open the PDF
    os.system(f"open '{pdf_path}'")

if __name__ == "__main__":
    url = sys.argv[1] if len(sys.argv) > 1 else "https://abodepg.in"
    run(url)
