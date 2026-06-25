#!/usr/bin/env python3
"""
StrathenX — Schema Validator
Checks structured data (Schema.org) on a website.
"""

import os, sys, requests, json, re
from datetime import datetime
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from core.brand import BRAND_NAME
from core.pdf_base import *

SCHEMA_TYPES_BY_BUSINESS = {
    "local":      ["LocalBusiness", "Organization", "WebSite", "FAQPage", "Review", "BreadcrumbList"],
    "ecommerce":  ["Product", "Offer", "Review", "BreadcrumbList", "WebSite", "Organization"],
    "saas":       ["SoftwareApplication", "Organization", "WebSite", "FAQPage"],
    "healthcare": ["MedicalOrganization", "Physician", "Organization", "WebSite", "FAQPage"],
    "general":    ["Organization", "WebSite", "WebPage", "FAQPage", "BreadcrumbList"],
}

def fetch_schema(url):
    r = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
    blocks = re.findall(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', r.text, re.DOTALL)
    schemas = []
    for block in blocks:
        try:
            schemas.append(json.loads(block.strip()))
        except:
            pass
    return schemas

def analyse_schema(schemas, biz_type="general"):
    found_types = set()
    issues = []
    for s in schemas:
        t = s.get("@type", "")
        if isinstance(t, list):
            found_types.update(t)
        else:
            found_types.add(t)
        # Check for common issues
        if "Organization" in str(t) or "LocalBusiness" in str(t):
            if not s.get("name"):          issues.append(("Organization", "Missing 'name' field"))
            if not s.get("url"):           issues.append(("Organization", "Missing 'url' field"))
            if not s.get("telephone"):     issues.append(("LocalBusiness", "Missing 'telephone' — important for local SEO"))
            if not s.get("address"):       issues.append(("LocalBusiness", "Missing 'address' — required for local pack"))
        if "Product" in str(t):
            if not s.get("offers"):        issues.append(("Product", "Missing 'offers' — Google won't show price in results"))
            if not s.get("review"):        issues.append(("Product", "Missing 'review' — star ratings won't show"))

    recommended = SCHEMA_TYPES_BY_BUSINESS.get(biz_type, SCHEMA_TYPES_BY_BUSINESS["general"])
    missing = [t for t in recommended if t not in found_types]
    return list(found_types), missing, issues

def generate_pdf(url, schemas, found, missing, issues, biz_type):
    s = styles()
    domain = urlparse(url).netloc
    filename = f"{domain}-schema-{datetime.today().strftime('%Y-%m-%d')}.pdf"
    doc = new_doc(filename)
    story = []

    score = max(0, 100 - len(missing)*15 - len(issues)*8)
    label = "Well Structured" if score >= 80 else "Partial" if score >= 50 else "Poorly Structured"

    cover_block(story, "Schema Markup Report", "Structured data analysis", url, s)
    score_block(story, score, f"Schema Health: {label}",
        f"Found {len(schemas)} schema blocks · {len(found)} types · {len(missing)} missing · {len(issues)} issues", s)

    plain_box(story, "Schema markup is code that tells Google exactly what your business is, what you sell, your reviews, your FAQ answers — so Google can show rich results (star ratings, FAQ dropdowns, prices) directly in search results. Missing schema = missing these free visibility boosts.", s)

    section_header(story, "Schema Types Found", s)
    if found:
        rows = [[t, "✅ Present", "Implemented"] for t in sorted(found)]
        standard_table(story, ["Schema Type", "Status", "Notes"], rows, [6*cm, 4*cm, 7*cm])
    else:
        fix_block(story, "❌ No Schema Markup Found",
            "No structured data detected on this page",
            "Google cannot show rich results (star ratings, FAQs, prices) for this site",
            "Add JSON-LD schema markup to your key pages — start with Organization and WebSite", s)

    if missing:
        section_header(story, "⚠️ Recommended Schema You're Missing", s)
        plain_box(story, f"For a {biz_type} business, these schema types are strongly recommended. Each one unlocks different rich result features in Google.", s)
        rows = [[t, "❌ Missing", {
            "LocalBusiness": "Enables Google Maps integration + local pack",
            "FAQPage": "Shows FAQ dropdowns directly in Google results",
            "Review": "Shows star ratings in search results",
            "Organization": "Tells Google your brand identity",
            "WebSite": "Enables Google Sitelinks search box",
            "Product": "Shows price + availability in results",
            "BreadcrumbList": "Shows page path in search results",
        }.get(t, "Improves search result appearance")] for t in missing]
        standard_table(story, ["Schema Type", "Status", "What It Unlocks"], rows, [5*cm, 3*cm, 9*cm])

    if issues:
        section_header(story, "Issues in Existing Schema", s)
        for schema_type, issue in issues:
            fix_block(story, f"{schema_type}: {issue}",
                "Field is present but incomplete or missing",
                "Google may reject this schema block or show degraded rich results",
                "Add the missing field with accurate data", s)

    pdf_footer_block(story, s)
    doc.build(story)
    return os.path.join(REPORTS_DIR, filename)

def run(url, biz_type="general"):
    if not url.startswith("http"):
        url = f"https://{url}"
    domain = urlparse(url).netloc
    print(f"\n🏗️  {BRAND_NAME} Schema Validator — {url}\n")
    print("  Fetching schema markup...")
    schemas = fetch_schema(url)
    print(f"  Found {len(schemas)} schema blocks")
    found, missing, issues = analyse_schema(schemas, biz_type)
    print(f"  Types: {', '.join(found) if found else 'None'}")
    print(f"  Missing: {', '.join(missing) if missing else 'None'}")
    print("  Generating PDF...")
    pdf = generate_pdf(url, schemas, found, missing, issues, biz_type)
    print(f"  ✅ Saved: {pdf}")
    os.system(f"open '{pdf}'")

if __name__ == "__main__":
    url      = sys.argv[1] if len(sys.argv) > 1 else input("  URL: ").strip()
    biz_type = sys.argv[2] if len(sys.argv) > 2 else "general"
    run(url, biz_type)
