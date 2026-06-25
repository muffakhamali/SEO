#!/usr/bin/env python3
"""
StrathenX — Page Speed & Core Web Vitals
Deep dive into site performance.
"""

import os, sys, requests, json
from datetime import datetime
from base64 import b64encode

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from core.brand import BRAND_NAME
from core.pdf_base import *

DATAFORSEO_USER = "mir@cleverx.com"
DATAFORSEO_PASS = "5a38a55ec75e33fd"

def auth():
    return {"Authorization": f"Basic {b64encode(f'{DATAFORSEO_USER}:{DATAFORSEO_PASS}'.encode()).decode()}", "Content-Type": "application/json"}

def fetch_lighthouse(url):
    print(f"  Running Lighthouse audit on {url}...")
    r = requests.post("https://api.dataforseo.com/v3/on_page/lighthouse/live/json",
        headers=auth(), json=[{"url": url, "for_mobile": False}])
    data = r.json()
    try:
        return data["tasks"][0]["result"][0]
    except:
        return {}

def fetch_mobile(url):
    r = requests.post("https://api.dataforseo.com/v3/on_page/lighthouse/live/json",
        headers=auth(), json=[{"url": url, "for_mobile": True}])
    data = r.json()
    try:
        return data["tasks"][0]["result"][0]
    except:
        return {}

def score_label(s):
    if s is None: return "—", C_GREY
    if s >= 90: return "Good", C_GREEN
    if s >= 50: return "Needs Improvement", C_ORANGE
    return "Poor", C_RED

def generate_pdf(url, desktop, mobile):
    s = styles()
    domain = url.replace("https://","").replace("http://","").split("/")[0]
    filename = f"{domain}-pagespeed-{datetime.today().strftime('%Y-%m-%d')}.pdf"
    doc = new_doc(filename)
    story = []

    # Extract scores
    def get_score(result, key):
        try:
            return round(result.get("categories", {}).get(key, {}).get("score", 0) * 100)
        except:
            return 0

    desktop_perf = get_score(desktop, "performance")
    desktop_seo  = get_score(desktop, "seo")
    desktop_a11y = get_score(desktop, "accessibility")
    desktop_bp   = get_score(desktop, "best-practices")
    mobile_perf  = get_score(mobile,  "performance")

    overall = round((desktop_perf + mobile_perf) / 2) if mobile_perf else desktop_perf

    cover_block(story, "Page Speed Report", f"Core Web Vitals & Performance Audit", url, s)
    score_block(story, overall,
        f"Performance: {score_label(overall)[0]}",
        "Slow sites lose rankings AND conversions. Google uses page speed as a ranking factor.", s)

    section_header(story, "Desktop vs Mobile Scores", s)
    plain_box(story, "Google scores your site separately for desktop and mobile. Mobile score matters MORE — Google uses mobile-first indexing, meaning it judges your site based on the mobile version.", s)

    rows = [
        ["Performance", f"{desktop_perf}/100", f"{mobile_perf}/100", "How fast the page loads"],
        ["SEO", f"{desktop_seo}/100", "—", "Technical SEO signals Google can detect"],
        ["Accessibility", f"{desktop_a11y}/100", "—", "How usable the site is for all users"],
        ["Best Practices", f"{desktop_bp}/100", "—", "Security, modern web standards"],
    ]
    standard_table(story, ["Category", "Desktop", "Mobile", "What It Measures"],
                   rows, [4*cm, 3*cm, 3*cm, 7*cm])

    # Core Web Vitals
    section_header(story, "Core Web Vitals", s)
    plain_box(story, "Core Web Vitals are Google's official speed measurements. Failing these directly hurts your Google rankings.", s)

    def get_audit(result, audit_id):
        try:
            a = result.get("audits", {}).get(audit_id, {})
            return a.get("displayValue", "—"), a.get("score", None)
        except:
            return "—", None

    lcp_val, lcp_score = get_audit(desktop, "largest-contentful-paint")
    fid_val, fid_score = get_audit(desktop, "total-blocking-time")
    cls_val, cls_score = get_audit(desktop, "cumulative-layout-shift")
    fcp_val, fcp_score = get_audit(desktop, "first-contentful-paint")
    si_val,  si_score  = get_audit(desktop, "speed-index")

    cwv_rows = [
        ["Largest Contentful Paint (LCP)", lcp_val, score_label(round(lcp_score*100) if lcp_score else None)[0], "Main content load time. Target: <2.5s"],
        ["Total Blocking Time (TBT)", fid_val, score_label(round(fid_score*100) if fid_score else None)[0], "Interactivity delay. Target: <200ms"],
        ["Cumulative Layout Shift (CLS)", cls_val, score_label(round(cls_score*100) if cls_score else None)[0], "Visual stability. Target: <0.1"],
        ["First Contentful Paint (FCP)", fcp_val, score_label(round(fcp_score*100) if fcp_score else None)[0], "First content visible. Target: <1.8s"],
        ["Speed Index", si_val, score_label(round(si_score*100) if si_score else None)[0], "How quickly content is visually displayed"],
    ]
    standard_table(story, ["Metric", "Your Score", "Rating", "Target"], cwv_rows, [5*cm, 3*cm, 3*cm, 6*cm])

    # Top opportunities
    section_header(story, "Top Improvements", s)
    try:
        audits = desktop.get("audits", {})
        opportunities = [(k, v) for k, v in audits.items()
                         if v.get("score") is not None and v.get("score") < 0.9
                         and v.get("title") and v.get("description")]
        opportunities.sort(key=lambda x: x[1].get("score", 1))
        for _, audit in opportunities[:6]:
            fix_block(story,
                audit.get("title", "—"),
                audit.get("displayValue", "Current state not measured"),
                audit.get("description", "")[:120] + "...",
                "Address this with your developer to improve page speed score.", s)
    except:
        story.append(Paragraph("Run a manual Lighthouse audit in Chrome DevTools for detailed recommendations.", s["body"]))

    pdf_footer_block(story, s)
    doc.build(story)
    return os.path.join(REPORTS_DIR, filename)

def run(url):
    if not url.startswith("http"):
        url = f"https://{url}"
    print(f"\n⚡ {BRAND_NAME} Page Speed — {url}\n")
    desktop = fetch_lighthouse(url)
    print("  Running mobile audit...")
    mobile  = fetch_mobile(url)
    print("  Generating PDF...")
    pdf = generate_pdf(url, desktop, mobile)
    print(f"  ✅ Saved: {pdf}")
    os.system(f"open '{pdf}'")

if __name__ == "__main__":
    url = sys.argv[1] if len(sys.argv) > 1 else input("  URL: ").strip()
    run(url)
