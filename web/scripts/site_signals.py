#!/usr/bin/env python3
"""
site_signals.py — one-shot technical + analytics + ad-tag collector for the client-audit skill.

Usage:  python3 site_signals.py https://example.com [--json out.json]

Gathers, in a single pass, the signals the client-audit workflow needs:
  on-page (title, meta, H1, canonical, schema, OG, images/alt, word count),
  technical (robots.txt, sitemap freshness, session-ID redirect, cache headers, HTTPS/HSTS, llms.txt),
  analytics (GA4 vs dead Universal Analytics, GTM),
  ad tags (Google Ads AW-, Meta pixel, Bing UET).

Pure stdlib + BeautifulSoup. Degrades gracefully — never hard-fails on one missing piece.
"""
import sys, re, json, ssl, argparse, urllib.request, urllib.error
from urllib.parse import urljoin, urlparse

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
CTX = ssl.create_default_context(); CTX.check_hostname = False; CTX.verify_mode = ssl.CERT_NONE

def fetch(url, timeout=25, want_headers=False):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
            body = r.read().decode("utf-8", "ignore")
            if want_headers:
                return body, dict(r.headers), r.geturl(), r.status
            return body
    except Exception as e:
        if want_headers:
            return "", {}, url, None
        return ""

def head_status(url, timeout=15):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--json", help="write JSON here (also prints to stdout)")
    args = ap.parse_args()

    url = args.url if args.url.startswith("http") else "https://" + args.url
    parsed = urlparse(url)
    root = f"{parsed.scheme}://{parsed.netloc}"
    out = {"input_url": url, "root": root, "errors": []}

    # --- homepage HTML + headers ---
    html, headers, final_url, status = fetch(url, want_headers=True)
    out["http_status"] = status
    out["final_url"] = final_url
    if not html:
        out["errors"].append("Could not fetch homepage HTML")
        emit(out, args); return

    # headers
    hl = {k.lower(): v for k, v in headers.items()}
    out["headers"] = {
        "server": hl.get("server"),
        "hsts": "strict-transport-security" in hl,
        "cache_control": hl.get("cache-control"),
        "magento_cache": hl.get("x-magento-cache-debug"),
        "platform_hint": "Magento" if ("magento" in (hl.get("x-magento-cache-debug","")+html[:5000]).lower()
                                        or "/catalog/product/view" in html) else None,
    }

    # --- on-page via BeautifulSoup (fallback to regex) ---
    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, "html.parser")
        def attr(sel, a):
            el = soup.select_one(sel); return el.get(a) if el else None
        title = (soup.title.string.strip() if soup.title and soup.title.string else None)
        meta_desc = attr('meta[name="description"]', "content")
        h1s = [h.get_text(strip=True) for h in soup.find_all("h1")]
        canonical = attr('link[rel="canonical"]', "href")
        robots_meta = attr('meta[name="robots"]', "content")
        schema_blocks = soup.find_all("script", type="application/ld+json")
        og = {m.get("property"): m.get("content") for m in soup.find_all("meta")
              if (m.get("property") or "").startswith("og:")}
        imgs = soup.find_all("img")
        no_alt = [i for i in imgs if not (i.get("alt") or "").strip()]
        text = soup.get_text(" ", strip=True)
        word_count = len(text.split())
        # detect "text baked into banner images" heuristic: large wysiwyg/banner images
        banner_imgs = [i.get("src","") for i in imgs
                       if re.search(r"(wysiwyg|banner|slider|hero|promo)", (i.get("src") or ""), re.I)]
        out["onpage"] = {
            "title": title, "title_len": len(title or ""),
            "meta_description": meta_desc, "meta_desc_len": len(meta_desc or ""),
            "h1": h1s, "canonical": canonical, "robots_meta": robots_meta,
            "schema_block_count": len(schema_blocks),
            "open_graph_present": bool(og), "og_keys": list(og.keys()),
            "images_total": len(imgs), "images_missing_alt": len(no_alt),
            "word_count": word_count,
            "likely_text_in_images": len(banner_imgs) >= 2 and word_count < 700,
            "banner_image_samples": banner_imgs[:8],
        }
    except Exception as e:
        out["errors"].append(f"on-page parse: {e}")

    # --- analytics + ad tags (regex on raw HTML) ---
    ua  = sorted(set(re.findall(r"UA-\d{4,}-\d+", html)))
    ga4 = sorted(set(re.findall(r"\bG-[A-Z0-9]{8,12}\b", html)))
    gtm = sorted(set(re.findall(r"GTM-[A-Z0-9]+", html)))
    aw  = sorted(set(re.findall(r"AW-\d{6,}", html)))
    fbpix = sorted(set(re.findall(r"facebook\.com/tr\?id=(\d+)", html))) or \
            sorted(set(re.findall(r"fbq\(\s*['\"]init['\"]\s*,\s*['\"](\d+)", html)))
    bing = sorted(set(re.findall(r'ti\s*:\s*["\'](\d{6,})["\']', html))) if "bat.bing.com" in html else []
    out["analytics"] = {
        "universal_analytics": ua,
        "ga4": ga4,
        "gtm": gtm,
        "ua_present_no_ga4": bool(ua) and not ga4,   # the "analytics blackout" flag
    }
    out["ad_tags"] = {
        "google_ads": aw,
        "google_ads_conversion_label": bool(re.search(r"AW-\d+/[\w-]+", html)),
        "meta_pixel": fbpix,
        "bing_uet": bing,
        "platforms_detected": [n for n, v in
            [("Google Ads", aw), ("Meta", fbpix), ("Bing", bing)] if v],
    }

    # --- robots.txt ---
    robots = fetch(urljoin(root + "/", "robots.txt"))
    out["robots_txt"] = {
        "present": bool(robots),
        "has_sitemap_directive": bool(re.search(r"(?im)^\s*sitemap\s*:", robots)),
        "risky_wildcards": bool(re.search(r"Disallow:\s*/\*https?", robots)),
        "blocks_ai_crawlers": bool(re.search(r"(?i)gptbot|claudebot|perplexitybot|ccbot|google-extended", robots)),
        "raw": robots[:1200],
    }

    # --- sitemap freshness ---
    sm = fetch(urljoin(root + "/", "sitemap.xml"))
    lastmods = re.findall(r"<lastmod>([^<]+)</lastmod>", sm)
    years = sorted(set(re.findall(r"(20\d{2})", " ".join(lastmods))))
    out["sitemap"] = {
        "present": bool(sm),
        "url_count": sm.count("<loc>"),
        "lastmod_years": years,
        "newest_year": years[-1] if years else None,
    }

    # --- llms.txt ---
    out["llms_txt_status"] = head_status(urljoin(root + "/", "llms.txt"))

    # --- session-ID / SID redirect test (http -> ?) ---
    http_url = "http://" + parsed.netloc + "/"
    _, _, http_final, _ = fetch(http_url, want_headers=True, timeout=20)
    out["session_id_in_url"] = bool(re.search(r"[?&](SID|sid|PHPSESSID|jsessionid)=", http_final or ""))
    out["http_redirect_final"] = http_final

    # --- quick heuristic score (transparent, editable) ---
    out["heuristic_flags"] = build_flags(out)
    emit(out, args)

def build_flags(o):
    f = []
    a = o.get("analytics", {}); op = o.get("onpage", {}); ad = o.get("ad_tags", {})
    if a.get("ua_present_no_ga4"): f.append("ANALYTICS BLACKOUT: Universal Analytics present, no GA4")
    if op.get("likely_text_in_images"): f.append("Likely text-in-images homepage (thin word count + banner images)")
    if o.get("session_id_in_url"): f.append("Session ID appears in URL (duplicate-URL risk)")
    if op.get("canonical") in (None, ""): f.append("No canonical tag on homepage")
    if op.get("schema_block_count", 0) == 0: f.append("Zero structured data (schema)")
    if not op.get("open_graph_present"): f.append("No Open Graph tags (no social link previews)")
    if (op.get("h1") or [""])[:1] == ["Home Page"]: f.append('Homepage H1 is literally "Home Page"')
    if op.get("images_total") and op["images_missing_alt"]/max(op["images_total"],1) > 0.5:
        f.append("Majority of images missing alt text")
    sm = o.get("sitemap", {})
    if sm.get("newest_year") and int(sm["newest_year"]) < 2024: f.append(f"Stale sitemap (newest lastmod {sm['newest_year']})")
    if not o.get("robots_txt", {}).get("has_sitemap_directive"): f.append("robots.txt has no Sitemap: directive")
    if ad.get("platforms_detected"): f.append("Ad platforms set up: " + ", ".join(ad["platforms_detected"]))
    return f

def emit(out, args):
    s = json.dumps(out, indent=2)
    if args.json:
        with open(args.json, "w") as fh: fh.write(s)
    print(s)

if __name__ == "__main__":
    main()
