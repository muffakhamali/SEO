#!/usr/bin/env python3
"""
StrathenX — Broken Link Checker
Finds all broken links on a website. Free — no API needed.
"""

import os, sys, requests
from datetime import datetime
from urllib.parse import urljoin, urlparse
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from core.brand import BRAND_NAME
from core.pdf_base import *

def get_links(url, session):
    try:
        from bs4 import BeautifulSoup
        r = session.get(url, timeout=10, allow_redirects=True)
        soup = BeautifulSoup(r.text, "html.parser")
        links = set()
        for tag in soup.find_all("a", href=True):
            href = tag["href"].strip()
            if href.startswith("#") or href.startswith("mailto:") or href.startswith("tel:"):
                continue
            full = urljoin(url, href)
            if urlparse(full).scheme in ("http", "https"):
                links.add(full)
        return links, r.status_code
    except Exception as e:
        return set(), 0

def check_link(url, session):
    try:
        r = session.head(url, timeout=8, allow_redirects=True)
        if r.status_code == 405:
            r = session.get(url, timeout=8, allow_redirects=True)
        return r.status_code
    except:
        return 0

def crawl(root_url, max_pages=50):
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0 (compatible; StrathenX-Bot/1.0)"})

    domain = urlparse(root_url).netloc
    visited = set()
    to_visit = {root_url}
    all_links = set()
    broken = []
    redirects = []
    internal_pages = []

    print(f"  Crawling up to {max_pages} pages...")

    while to_visit and len(visited) < max_pages:
        url = to_visit.pop()
        if url in visited:
            continue
        visited.add(url)

        links, status = get_links(url, session)
        internal_pages.append({"url": url, "status": status, "links_found": len(links)})
        all_links |= links

        for link in links:
            if urlparse(link).netloc == domain and link not in visited:
                to_visit.add(link)

        print(f"  [{len(visited)}/{max_pages}] {url[:70]} — {len(links)} links")

    # Check all external + internal links
    print(f"\n  Checking {len(all_links)} unique links...")
    for i, link in enumerate(list(all_links)[:200]):
        status = check_link(link, session)
        if status == 0 or status >= 400:
            broken.append({"url": link, "status": status or "Timeout"})
        elif status in (301, 302, 308):
            redirects.append({"url": link, "status": status})
        if (i+1) % 20 == 0:
            print(f"  Checked {i+1} links... ({len(broken)} broken so far)")

    return internal_pages, broken, redirects, len(all_links)

def generate_pdf(domain, pages, broken, redirects, total_links):
    s = styles()
    filename = f"{domain}-broken-links-{datetime.today().strftime('%Y-%m-%d')}.pdf"
    doc = new_doc(filename)
    story = []

    score = max(0, 100 - (len(broken) * 5) - (len(redirects) * 1))
    label = "Healthy" if score >= 90 else "Issues Found" if score >= 70 else "Needs Attention"

    cover_block(story, "Broken Link Report", f"Link health check for {domain}", domain, s)
    score_block(story, score, f"Link Health: {label}",
        f"Crawled {len(pages)} pages · Checked {total_links} links · Found {len(broken)} broken · {len(redirects)} redirects", s)

    plain_box(story, "Broken links hurt your SEO in two ways: Google penalises sites with broken links as a signal of poor maintenance, and visitors who click a broken link leave immediately — hurting your conversion rate.", s)

    section_header(story, "Summary", s)
    standard_table(story, ["Metric", "Count", "Impact"],
        [["Pages crawled", str(len(pages)), "—"],
         ["Total links checked", str(total_links), "—"],
         ["Broken links (4xx/5xx)", str(len(broken)), "❌ Fix immediately"],
         ["Redirects (301/302)", str(len(redirects)), "⚠️ Update to direct URLs"],
         ["Healthy links", str(total_links - len(broken) - len(redirects)), "✅ Good"]],
        [6*cm, 3*cm, 8*cm])

    if broken:
        section_header(story, "❌ Broken Links — Fix These", s)
        rows = [[b["url"][:65], str(b["status"]),
                 "Not found" if str(b["status"]).startswith("4") else "Server error" if str(b["status"]).startswith("5") else "Unreachable"]
                for b in broken[:30]]
        standard_table(story, ["URL", "Status", "Meaning"], rows, [10*cm, 2.5*cm, 4.5*cm])

    if redirects:
        section_header(story, "⚠️ Redirects — Update These", s)
        plain_box(story, "Redirects waste 'link juice' — the ranking power Google passes through links. Update these to point directly to the final destination.", s)
        rows = [[r["url"][:65], str(r["status"])] for r in redirects[:20]]
        standard_table(story, ["URL", "Status Code"], rows, [13*cm, 4*cm])

    pdf_footer_block(story, s)
    doc.build(story)
    return os.path.join(REPORTS_DIR, filename)

def run(url, max_pages=30):
    if not url.startswith("http"):
        url = f"https://{url}"
    domain = urlparse(url).netloc
    print(f"\n🔗 {BRAND_NAME} Broken Link Checker — {url}\n")
    pages, broken, redirects, total = crawl(url, max_pages)
    print(f"\n  Results: {len(broken)} broken, {len(redirects)} redirects out of {total} links")
    print("  Generating PDF...")
    pdf = generate_pdf(domain, pages, broken, redirects, total)
    print(f"  ✅ Saved: {pdf}")
    os.system(f"open '{pdf}'")

if __name__ == "__main__":
    url = sys.argv[1] if len(sys.argv) > 1 else input("  URL: ").strip()
    run(url)
