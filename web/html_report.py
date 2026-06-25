#!/usr/bin/env python3
"""
StrathenX — HTML report renderer (GRANO-quality).
Takes the engine JSON + data, produces a designed HTML, renders to PDF via Chromium.
"""

import os, html, tempfile, subprocess, sys
from datetime import datetime

NAVY = "#1a1a2e"; ACCENT = "#4361ee"

def esc(x):
    return html.escape(str(x if x is not None else ""))

# Design system ported from the "June 19" report look: dark navy cover band,
# circular score badge, blue accents, Good/Bad/Ugly framing, green "in plain
# terms" boxes, orange current/why/fix blocks, numbered priority list.
CSS = """
@page { size: A4; margin: 0; }
* { box-sizing: border-box; }
body { font-family:'Helvetica Neue',Arial,sans-serif; color:#1a1a2e; background:#fff; font-size:10.5pt; line-height:1.6; margin:0; }
h1,h2,h3 { margin:0 0 6px; line-height:1.2; }
p { margin:4px 0 8px; }
.muted { color:#8a98a8; }
.page { page-break-after:always; }
.page:last-child { page-break-after:auto; }

.cover { background:#1a1a2e; color:#fff; padding:42px 50px 34px; }
.cover .brand { font-size:11pt; color:#7f93ff; font-weight:700; letter-spacing:2px; text-transform:uppercase; margin-bottom:14px; }
.cover .brand span { color:#fff; }
.cover-logo { height:30px; width:auto; display:block; margin-bottom:14px; }
.cover h1 { font-size:27pt; font-weight:800; margin:6px 0; color:#fff; }
.cover .sub { font-size:12pt; color:#aab; margin-bottom:14px; }
.cover .meta { font-size:9pt; color:#8390b5; }

.score-bar { background:#f8f9fa; padding:24px 50px; display:flex; align-items:center; gap:34px; border-bottom:3px solid #4361ee; }
.score-circle { width:92px; height:92px; border-radius:50%; background:%SCORECOLOR%; display:flex; flex-direction:column; align-items:center; justify-content:center; color:#fff; flex-shrink:0; }
.score-circle .num { font-size:33pt; font-weight:900; line-height:1; }
.score-circle .label { font-size:8pt; text-transform:uppercase; letter-spacing:1px; }
.score-summary h2 { font-size:16pt; font-weight:700; margin-bottom:5px; color:#1a1a2e; border:0; padding:0; }
.score-summary p { font-size:10pt; color:#555; margin:0; }

.section { padding:26px 50px; border-bottom:1px solid #eee; }
h2 { font-size:15pt; font-weight:700; color:#4361ee; margin-bottom:14px; padding-bottom:7px; border-bottom:2px solid #4361ee22; }
h3 { font-size:11.5pt; font-weight:700; color:#1a1a2e; margin:16px 0 6px; }

table { width:100%; border-collapse:collapse; margin:10px 0; font-size:9.5pt; }
th { background:#4361ee; color:#fff; padding:9px 11px; text-align:left; font-size:9pt; }
td { padding:8px 11px; border-bottom:1px solid #eee; vertical-align:top; }
tr:nth-child(even) td { background:#f8f9fa; }

.good-block { background:#f0fff4; border-left:4px solid #2dc653; padding:12px 16px; border-radius:0 6px 6px 0; margin:9px 0; font-size:9.5pt; page-break-inside:avoid; }
.good-block strong { color:#166534; }
.cwf { background:#fff8f0; border-left:4px solid #f4a261; border-radius:0 6px 6px 0; padding:13px 16px; margin:10px 0; page-break-inside:avoid; }
.cwf .top { font-size:9pt; font-weight:700; text-transform:uppercase; letter-spacing:.5px; color:#b9770a; margin-bottom:8px; }
.cwf .row { display:block; }
.cwf .cell { padding:0 0 4px; }
.cwf .hd { font-size:8.5pt; font-weight:700; margin-bottom:1px; }
.cwf .c-cur .hd { color:#666; } .cwf .c-wrong .hd { color:#e63946; } .cwf .c-fix .hd { color:#166534; }
.cwf .c-fix p { color:#166534; font-weight:600; }
.cwf .cell p { margin:0 0 4px; font-size:9.5pt; }
.plain { background:#f0fff4; border-left:4px solid #2dc653; padding:11px 16px; margin:0 0 9px; font-size:9.5pt; border-radius:0 6px 6px 0; }
.plain b { display:block; margin-bottom:3px; color:#166534; font-size:8.5pt; text-transform:uppercase; letter-spacing:.5px; }
.kpi { background:#eef2ff; border-left:4px solid #4361ee; padding:9px 16px; margin:0 0 14px; font-size:9pt; border-radius:0 6px 6px 0; }
.kpi b { color:#3730a3; }
.prize-pdf { background:#fff8ec; border:1px solid #f0d18a; border-radius:8px; padding:14px 16px; }
.prize-pdf-head { font-size:12pt; font-weight:700; color:#1a1a2e; margin-bottom:4px; }
.sev { display:inline-block; padding:2px 9px; border-radius:14px; font-size:8pt; font-weight:700; color:#fff; vertical-align:middle; }
.urgent,.critical { background:#e63946; } .high { background:#f4a261; color:#7c2d12; } .medium { background:#fde68a; color:#7c5e00; } .low { background:#cbd5e1; color:#334155; }
.callout { background:#fee2e2; border-left:4px solid #e63946; padding:11px 16px; margin:10px 0; border-radius:0 6px 6px 0; color:#7f1d1d; }
.callout b { color:#e63946; }
.sc { display:inline-block; min-width:46px; text-align:center; padding:2px 9px; border-radius:14px; font-weight:800; font-size:10pt; }
.sc.bad { background:#fee2e2; color:#e63946; } .sc.mid { background:#fff7ed; color:#c2410c; } .sc.ok { background:#dcfce7; color:#166534; }
tr.poor td { background:#fef3f2 !important; }
ul { margin:4px 0 10px; padding-left:18px; } li { margin:3px 0; }
.win { padding:5px 0; border-bottom:1px solid #eef2f6; font-size:10pt; }
.win:last-child { border-bottom:none; }
.code { background:#f4f7fc; border:1px solid #dde6f2; border-radius:6px; padding:8px 10px; font-family:"SF Mono",Menlo,Consolas,monospace; font-size:8pt; color:#1a1a2e; white-space:pre-wrap; word-break:break-word; margin:6px 0; page-break-inside:avoid; }
.dev-item,.mkt-item { border:1px solid #e3e8ee; border-radius:8px; padding:10px 12px; margin:8px 0; page-break-inside:avoid; }
.dev-item .t,.mkt-item .t { font-weight:700; color:#1a1a2e; font-size:10.5pt; }
.pill2 { display:inline-block; font-size:7.5pt; font-weight:700; padding:1px 8px; border-radius:14px; background:#eef2ff; color:#3730a3; margin-right:6px; }
.section-intro { background:#f4f7fc; border-left:4px solid #4361ee; padding:10px 14px; border-radius:0 6px 6px 0; margin:8px 0 14px; font-size:9.5pt; }
.priority-list { list-style:none; counter-reset:p; padding:0; }
.priority-list li { counter-increment:p; padding:11px 14px 11px 48px; margin:8px 0; background:#f8f9fa; border-radius:8px; position:relative; font-size:9.5pt; page-break-inside:avoid; }
.priority-list li::before { content:counter(p); position:absolute; left:14px; top:13px; width:24px; height:24px; background:#4361ee; color:#fff; border-radius:50%; display:flex; align-items:center; justify-content:center; font-size:11px; font-weight:700; }
.priority-list li strong { display:block; margin-bottom:2px; }
.footer { background:#f8f9fa; padding:18px 50px; text-align:center; font-size:8.5pt; color:#999; }
.kw { display:inline-block; background:#eef2ff; border:1px solid #c7d2fe; color:#3730a3; font-weight:600; border-radius:14px; padding:3px 10px; margin:2px; font-size:9pt; }
"""

def _sc_class(v):
    return "ok" if v >= 65 else "mid" if v >= 45 else "bad"

def _sev(s):
    s = (s or "medium").lower()
    return s if s in ("urgent","critical","high","medium","low") else "medium"

def render_html(report, result, domain, business, location):
    sc = report.get("scores", {})
    overall = sc.get("overall", result.get("score_overall", 0))
    score_color = "#1e8449" if overall >= 65 else "#b9770a" if overall >= 45 else "#c0392b"
    score_bg    = "#eaf6ee" if overall >= 65 else "#fef6e0" if overall >= 45 else "#fdecea"
    btype = report.get("business_type","").title()
    platform = (result.get("site_info") or {}).get("platform","") or "—"

    css = CSS.replace("%SCORECOLOR%", score_color).replace("%SCOREBG%", score_bg)
    logo_path = os.path.join(os.path.dirname(__file__), "static", "img", "logo.png")
    logo_uri = "file://" + logo_path if os.path.exists(logo_path) else ""
    P = []
    P.append(f"<!DOCTYPE html><html><head><meta charset='utf-8'><style>{css}</style></head><body>")

    # COVER (full-bleed dark band)
    logo_html = f'<img src="{logo_uri}" class="cover-logo">' if logo_uri else ''
    score_label = ("Excellent" if overall >= 80 else "Good" if overall >= 65 else
                   "Needs Work" if overall >= 45 else "Poor")
    P.append(f"""<div class="cover">
      {logo_html}
      <div class="brand">Strathen<span>X</span> &middot; SEO Check</div>
      <h1>{esc(domain)}</h1>
      <div class="sub">A plain-English review of your website, search visibility &amp; how to fix it</div>
      <div class="meta">Prepared: {datetime.today().strftime('%B %d, %Y')} &nbsp;&middot;&nbsp; Business type: {esc(btype)} &nbsp;&middot;&nbsp; Platform: {esc(platform)} &nbsp;&middot;&nbsp; Confidential</div>
    </div>""")

    # SCORE BAR (full-bleed, circular badge + summary)
    summary_line = report.get("business_summary") or report.get("headline_finding") or ""
    P.append(f"""<div class="score-bar">
      <div class="score-circle"><div class="num">{overall}</div><div class="label">/ 100</div></div>
      <div class="score-summary"><h2>{score_label}{(' &mdash; ' + esc(report.get('business_summary',''))) if False else ''}</h2>
      <p>{esc(summary_line)}</p></div>
    </div>""")

    # THE PRIZE
    op = report.get("opportunity", {}) or {}
    if op.get("headline") or op.get("extra_visitors"):
        P.append('<div class="section"><h2>The Opportunity</h2>')
        P.append(f'<div class="prize-pdf"><div class="prize-pdf-head">💰 {esc(op.get("headline",""))}</div>')
        P.append('<table style="margin:10px 0 8px"><tr>'
                 f'<td style="width:50%"><b style="font-size:15pt;color:#1e8449">{esc(op.get("extra_visitors","—"))}</b><br><span class="muted">potential extra visitors</span></td>'
                 f'<td style="width:50%"><b style="font-size:15pt;color:#1e8449">{esc(op.get("outcome","—"))}</b><br><span class="muted">for your business</span></td>'
                 '</tr></table>')
        if op.get("how_we_estimate"):
            P.append(f'<p class="muted" style="font-size:9pt">{esc(op["how_we_estimate"])}</p>')
        P.append('</div></div>')

    # BIG PICTURE
    P.append('<div class="section"><h2>The Big Picture</h2>')
    P.append('<div class="section-intro"><b>How we checked:</b> a full-page crawl, a rendered-page inspection (we run the site\'s code like a real browser), live keyword &amp; competitor data, and hands-on technical checks.</div>')
    if report.get("headline_finding"):
        P.append(f'<div class="callout"><b>The most important thing we found.</b> {esc(report["headline_finding"])}</div>')
    for para in (report.get("big_picture","") or "").split("\n"):
        if para.strip(): P.append(f"<p>{esc(para.strip())}</p>")
    # Scorecard
    labels = [("content","Content quality"),("technical","Technical setup"),("onpage","On-page basics"),
              ("schema","Google rich-results data"),("performance","Page speed"),("ai_readiness","AI-search readiness"),("images","Images")]
    P.append('<h3>Your scorecard (0–100, higher is better)</h3><table><tr><th>Area</th><th>Score</th></tr>')
    for key,lbl in labels:
        v = sc.get(key,0); cls=_sc_class(v); poor=' class="poor"' if v<45 else ''
        P.append(f'<tr{poor}><td>{lbl}</td><td><span class="sc {cls}">{v}</span></td></tr>')
    P.append('</table><p class="muted" style="font-size:9pt;">Some indexing &amp; field-speed numbers are finalised once you grant Search Console access — noted as "directional" where they appear.</p></div>')

    # HOW YOUR WEBSITE LOOKS TODAY (homepage screenshot)
    shot = result.get("screenshot_path")
    if shot and os.path.exists(shot):
        P.append('<div class="section"><h2>How Your Website Looks Today</h2>')
        P.append(f'<img src="file://{shot}" style="width:100%;border:1px solid #ddd;border-radius:8px;margin:6px 0;">')
        P.append('<div class="plain"><b>In plain terms:</b> this is your homepage as a visitor (and Google) first sees it. First impressions matter, but only if people actually find the site, that is what the rest of this report is about.</div>')
        P.append('</div>')

    # ISSUES — each its own block, CWF style
    issues = report.get("issues", [])
    for n, i in enumerate(issues, 1):
        sev = _sev(i.get("severity"))
        sev_label = {"urgent":"MOST URGENT","critical":"CRITICAL","high":"HIGH","medium":"MEDIUM","low":"MINOR"}[sev]
        P.append('<div class="section">')
        P.append(f'<h2>{n}. {esc(i.get("title",""))} <span class="sev {sev}">{sev_label}</span></h2>')
        P.append('<div class="cwf">')
        # optional top one-liner from why_problem first clause
        P.append('<div class="row">')
        P.append(f'<div class="cell c-cur"><div class="hd">What\'s there now</div><p>{esc(i.get("whats_now",""))}</p></div>')
        P.append(f'<div class="cell c-wrong"><div class="hd">Why it\'s a problem</div><p>{esc(i.get("why_problem",""))}</p></div>')
        P.append(f'<div class="cell c-fix"><div class="hd">How we fix it</div><p>{esc(i.get("how_to_fix",""))}</p></div>')
        P.append('</div></div>')
        if i.get("plain_terms"):
            P.append(f'<div class="plain"><b>In plain terms:</b> {esc(i["plain_terms"])}</div>')
        if i.get("how_youll_know"):
            P.append(f'<div class="kpi"><b>How you\'ll know it worked:</b> {esc(i["how_youll_know"])}</div>')
        P.append('</div>')

    # WHAT'S WORKING
    ww = report.get("whats_working", [])
    if ww:
        P.append('<div class="section"><h2>✅ What\'s Already Working</h2>')
        P.append('<p>This is a real business with genuine strengths. The work ahead is fixable, not a rebuild:</p>')
        for w in ww: P.append(f'<div class="good-block">{esc(w)}</div>')
        P.append('</div>')

    # SOCIAL MEDIA PRESENCE
    socials = result.get("social_profiles", {}) or {}
    P.append('<div class="section"><h2>Social Media Presence</h2>')
    if socials:
        P.append('<p>We found these official profiles linked from your website:</p>')
        P.append('<table><tr><th>Platform</th><th>Profile</th></tr>')
        for plat, link in socials.items():
            P.append(f'<tr><td><b>{esc(plat)}</b></td><td>{esc(link)}</td></tr>')
        P.append('</table>')
        P.append('<div class="plain"><b>In plain terms:</b> you have a social presence, the opportunity is to keep it active and link it prominently, since buyers often check social proof before they trust a new supplier.</div>')
    else:
        P.append('<div class="cwf"><div class="top">No social profiles found on your website</div>'
                 '<div class="row"><div class="cell c-wrong"><div class="hd">Why it matters</div>'
                 '<p>We could not find links to LinkedIn, X, Instagram or YouTube on your site. For most businesses, especially B2B, social proof is part of how buyers decide to trust you.</p></div>'
                 '<div class="cell c-fix"><div class="hd">How to fix it</div>'
                 '<p>Set up the one or two channels your buyers actually use (LinkedIn for B2B, Instagram for consumer), and link them in your site footer.</p></div></div></div>')
    P.append('</div>')

    # WHERE YOU RANK (section A) + WHERE YOUR COMPETITORS RANK (section B)
    ckwi = result.get("competitor_keywords", []) or []
    if report.get("ranking_summary") or ckwi:
        P.append('<div class="section"><h2>Where You Rank on Google Today</h2>')
        if report.get("ranking_summary"):
            P.append(f'<p>{esc(report["ranking_summary"])}</p>')
        kr = result.get("keywords_ranking", [])
        if kr:
            P.append('<h3>A. The keywords you rank for</h3>')
            P.append('<table><tr><th>Keyword</th><th>Your position</th><th>Searches/mo</th></tr>')
            for k in kr[:10]:
                P.append(f'<tr><td>{esc(k["keyword"])}</td><td>#{k["position"]}</td><td>{k["volume"]:,}</td></tr>')
            P.append('</table>')
        # Section B — what the real business competitors rank for
        if ckwi:
            P.append('<h3>B. The keywords your competitors rank for</h3>')
            P.append('<p style="font-size:9pt;color:#555;margin:2px 0 8px">Where your direct competitors get their search traffic, from two sources: the ones you added, and the ones our AI suggested from your category (verify those). Notice which compete on the same terms as you, and which rank mostly for their own brand name (a sign search is not how this category wins).</p>')
            for c in ckwi:
                ev = c.get("est_visits", 0)
                src = c.get("source","")
                tag = f' <span class="pill2">{esc(src)}</span>' if src else ''
                P.append(f'<p style="margin:8px 0 2px"><b>{esc(c.get("domain",""))}</b>{tag} <span class="muted" style="font-size:9pt">~{ev:,} est. visits/mo</span></p>')
                tk = c.get("top_keywords", [])
                if tk:
                    P.append('<table><tr><th>Keyword</th><th>Their position</th><th>Searches/mo</th></tr>')
                    for k in tk:
                        P.append(f'<tr><td>{esc(k["keyword"])}</td><td>#{k["position"]}</td><td>{k["volume"]:,}</td></tr>')
                    P.append('</table>')
                else:
                    P.append('<p style="font-size:9pt;color:#8a98a8;margin:0 0 6px">No meaningful organic keyword footprint found, they do not compete through search.</p>')
        P.append('</div>')

    # COMPETITORS
    comps = result.get("competitors", [])
    if report.get("competitor_summary") or comps:
        P.append('<div class="section"><h2>Who You\'re Up Against</h2>')
        if report.get("competitor_summary"):
            P.append(f'<p>{esc(report["competitor_summary"])}</p>')
        # The competitors already on top. Local businesses compete on Google
        # reviews/rating (the Maps-prominence proxy); others on keyword overlap.
        is_local_comp = comps and isinstance(comps[0], dict) and ("reviews" in comps[0] or "rating" in comps[0])
        # Honest caveat: auto-found rivals are SEARCH competitors (same keywords),
        # which may not be your real business/product competitors.
        if result.get("competitors_auto") and not is_local_comp:
            P.append('<div class="kpi"><b>Note:</b> these are the sites competing for your <b>search traffic</b> (they rank for the same keywords). Your direct business or product competitors may differ. For a sharper comparison, tell us your real competitors and we will analyse those instead.</div>')
        if comps and is_local_comp:
            P.append('<h3>The cafés ranking above you on Google Maps</h3>')
            P.append('<p style="font-size:9pt;color:#555;margin:2px 0 8px">On Google Maps, review <b>count</b> is the biggest driver of who shows up first. Star rating matters too, but volume is the gap.</p>')
            P.append('<table><tr><th>Business</th><th>Rating</th><th>Google reviews</th><th>Notes</th></tr>')
            for c in comps[:9]:
                me = ' class="poor"' if c.get("is_you") else ''
                rev = c.get("reviews"); rev = f"{rev:,}" if isinstance(rev,int) else esc(rev or "—")
                nm = ("⭐ " if c.get("is_you") else "") + esc(c.get("domain") or c.get("name",""))
                P.append(f'<tr{me}><td><b>{nm}</b></td><td>{esc(c.get("rating","—"))}★</td><td>{rev}</td><td>{esc(c.get("note","—"))}</td></tr>')
            P.append('</table>')
        elif comps:
            P.append('<h3>The sites already ranking above you</h3>')
            P.append('<p style="font-size:8.5pt;color:#8a98a8;margin:2px 0 6px">Traffic below is a directional estimate from search-ranking data (position-weighted), not a live analytics feed.</p>')
            P.append('<table><tr><th>Competitor</th><th>Est. organic visits/mo</th><th>Where they\'re strong</th></tr>')
            for c in comps[:8]:
                if isinstance(c, str):
                    P.append(f'<tr><td>{esc(c)}</td><td>—</td><td>—</td></tr>')
                else:
                    tr = c.get("traffic")
                    tr = f"~{tr:,} visits/mo" if isinstance(tr, int) and tr else "—"
                    me = ' class="poor"' if c.get("is_you") else ''
                    nm = ("⭐ " if c.get("is_you") else "") + esc(c.get("domain") or c.get("name",""))
                    P.append(f'<tr{me}><td><b>{nm}</b></td><td>{tr}</td><td>{esc(c.get("note") or "—")}</td></tr>')
            P.append('</table>')
        # Named real-world business competitors that keyword-overlap misses (e.g.
        # expert networks for a research platform). Two sources: the ones YOU told us
        # (authoritative) and the model's suggestions (to verify).
        biz = result.get("business_competitors", []) or []
        # AI-suggested competitor NAMES (objects {name,domain} or plain strings)
        ai_names = result.get("ai_competitors") or [
            (x.get("name") if isinstance(x, dict) else x) for x in (report.get("likely_direct_competitors", []) or [])]
        ai_names = [n for n in ai_names if n and n.lower() not in {b.lower() for b in biz}]
        if biz:
            P.append('<h3>Your direct competitors (you added these)</h3>')
            P.append('<p style="font-size:9pt;color:#555;margin:2px 0 6px">The companies you told us you compete with. Keyword tools often miss them because they do not compete for the same Google searches.</p>')
            P.append('<p>' + ' '.join(f'<span class="kw">{esc(x)}</span>' for x in biz) + '</p>')
        if ai_names:
            P.append('<h3>AI-suggested competitors (please verify)</h3>')
            P.append('<p style="font-size:9pt;color:#555;margin:2px 0 6px">Other players our AI identified in your category, based on your business rather than ranking data. Confirm these fit:</p>')
            P.append('<p>' + ' '.join(f'<span class="kw">{esc(x)}</span>' for x in ai_names) + '</p>')
        km = result.get("keywords_missing", [])
        if km:
            P.append('<h3>Keywords they rank for that you don\'t</h3><table><tr><th>Keyword</th><th>Searches/mo</th><th>Their position</th><th>Opportunity</th></tr>')
            for g in km[:12]:
                P.append(f'<tr><td>{esc(g["keyword"])}</td><td>{g["volume"]:,}</td><td>#{g["comp_pos"]}</td><td>{esc(g["opportunity"])}</td></tr>')
            P.append('</table>')
        P.append('</div>')

    # ACTION PLAN
    ap = report.get("action_plan", [])
    if ap:
        P.append('<div class="section"><h2>🎯 What We\'d Do, and In What Order</h2>')
        P.append('<p style="font-size:9.5pt;color:#555;margin-bottom:10px">In order of impact. Each one builds on the last.</p>')
        P.append('<ol class="priority-list">')
        for a in ap:
            pr = esc(a.get("priority","").title()); ef = esc(a.get("effort","").title())
            tag = f' <span class="muted" style="font-size:8pt">({pr} priority &middot; {ef} effort)</span>' if pr else ''
            kpi = f' <span style="color:#166534;font-weight:600">You\'ll know it worked when: {esc(a.get("how_youll_know",""))}</span>' if a.get("how_youll_know") else ""
            P.append(f'<li><strong>{esc(a.get("action",""))}{tag}</strong>{esc(a.get("why",""))}{kpi}</li>')
        P.append('</ol></div>')

    # KEYWORDS TO TARGET + META TAGS
    op = report.get("onpage_recommendations", {}) or {}
    tks = op.get("target_keywords", [])
    mts = op.get("meta_tags", [])
    if tks or mts:
        P.append('<div class="section"><h2>Keywords to Target &amp; Your Meta Tags</h2>')
        P.append('<div class="section-intro">The on-page basics done right. Getting your title tags and target keywords right helps Google and searchers understand your pages — one piece of the plan, not a magic bullet, but easy to action.</div>')
        if tks:
            P.append('<h3>Keywords to focus on</h3><p>' + ' &nbsp;·&nbsp; '.join(f'<b>{esc(k)}</b>' for k in tks) + '</p>')
        if mts:
            P.append('<h3>Ready-to-paste meta tags</h3>')
            for m in mts:
                P.append('<div class="dev-item">')
                P.append(f'<div class="t">{esc(m.get("page",""))} <span class="muted" style="font-size:8.5pt;font-weight:400">· target: {esc(m.get("keyword",""))}</span></div>')
                P.append(f'<p style="font-size:9pt;margin:4px 0 2px"><b>Title</b> <span class="muted">({m.get("title_chars","?")} chars)</span></p>')
                P.append(f'<div class="code">{esc(m.get("title",""))}</div>')
                P.append(f'<p style="font-size:9pt;margin:6px 0 2px"><b>Meta description</b> <span class="muted">({m.get("desc_chars","?")} chars)</span></p>')
                P.append(f'<div class="code">{esc(m.get("description",""))}</div>')
                P.append('</div>')
        P.append('</div>')

    # FOR YOUR DEVELOPER
    dev = report.get("developer_tasks", [])
    if dev:
        P.append('<div class="section"><h2>For Your Developer</h2>')
        P.append(f'<div class="section-intro">This section is for whoever manages your website. {len(dev)} specific fixes — each shows what\'s wrong, what it should be, and the exact code. Hand this straight to your developer.</div>')
        for n,t in enumerate(dev,1):
            sev = _sev(t.get("priority"))
            P.append('<div class="dev-item">')
            P.append(f'<div><span class="pill2">{esc(t.get("priority","").upper())}</span><span class="muted" style="font-size:8.5pt">{esc(t.get("area",""))}</span></div>')
            P.append(f'<div class="t">{n}. {esc(t.get("task",""))}</div>')
            if t.get("whats_now"): P.append(f'<p style="font-size:9pt;margin:3px 0"><b>Now:</b> {esc(t["whats_now"])}</p>')
            if t.get("required"):  P.append(f'<p style="font-size:9pt;margin:3px 0"><b>Should be:</b> {esc(t["required"])}</p>')
            if t.get("code"):      P.append(f'<div class="code">{esc(t["code"])}</div>')
            P.append('</div>')
        P.append('</div>')

    # FOR YOUR MARKETER
    mkt = report.get("marketer_tasks", [])
    if mkt:
        P.append('<div class="section"><h2>For Your Marketer</h2>')
        P.append('<div class="section-intro">This section is for whoever handles your content. It lists the exact pages to create, the keywords to target, how long each should be, and how to structure them.</div>')
        for n,t in enumerate(mkt,1):
            vol = t.get("volume",0) or 0
            tag = "NEW PAGE" if t.get("type")=="New Page" else "OPTIMISE EXISTING"
            P.append('<div class="mkt-item">')
            P.append(f'<div><span class="pill2">{tag}</span><span class="muted" style="font-size:8.5pt">{vol:,} searches/mo</span></div>')
            P.append(f'<div class="t">{n}. Target: "{esc(t.get("keyword",""))}"</div>')
            if t.get("why"):   P.append(f'<p style="font-size:9pt;margin:3px 0"><b>Why:</b> {esc(t["why"])}</p>')
            if t.get("title"): P.append(f'<p style="font-size:9pt;margin:3px 0"><b>Page title:</b> {esc(t["title"])}</p>')
            if t.get("word_count"): P.append(f'<p style="font-size:9pt;margin:3px 0"><b>Length:</b> {esc(t["word_count"])}</p>')
            if t.get("structure"):
                P.append('<p style="font-size:9pt;margin:3px 0"><b>Structure:</b></p><ul>')
                for line in t["structure"]: P.append(f'<li style="font-size:9pt">{esc(line)}</li>')
                P.append('</ul>')
            P.append('</div>')
        P.append('</div>')

    P.append(f'<div class="footer">Generated by StrathenX SEO Check &nbsp;&middot;&nbsp; {datetime.today().strftime("%B %d, %Y")} &nbsp;&middot;&nbsp; Confidential &nbsp;&middot;&nbsp; Figures marked directional are based on research &amp; require Search Console access to finalise.</div>')
    P.append('</body></html>')
    return "".join(P)

def build_pdf(report, result, domain, business, location, out_path):
    html_str = render_html(report, result, domain, business, location)
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False) as f:
        f.write(html_str); tmp_html = f.name
    try:
        from playwright.sync_api import sync_playwright
        import pathlib
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page()
            pg.goto(pathlib.Path(tmp_html).resolve().as_uri(), wait_until="networkidle")
            pg.pdf(path=out_path, format="A4", print_background=True,
                   margin={"top":"0","bottom":"0","left":"0","right":"0"})
            b.close()
        return out_path
    finally:
        try: os.unlink(tmp_html)
        except: pass
