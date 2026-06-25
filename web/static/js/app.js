/* StrathenX SEO Check, Frontend */

const state = { step: 1, domain: '', businessDesc: '', goal: '', location: '', competitors: [] };

function goToStep(n) {
  state.step = n;
  document.querySelectorAll('.step-pane').forEach(p => p.style.display = 'none');
  const pane = document.getElementById(`step-${n}`);
  if (pane) pane.style.display = 'block';
  document.querySelectorAll('.step').forEach((s, i) => {
    s.classList.remove('active','done');
    if (i+1 < n) s.classList.add('done');
    if (i+1 === n) s.classList.add('active');
  });
  window.scrollTo({top:0, behavior:'smooth'});
}

function showError(id, msg) {
  const el = document.getElementById(id);
  const err = document.getElementById(id+'-error');
  if (el) el.classList.add('error');
  if (err) { err.textContent = msg; err.style.display = 'block'; }
}
function clearError(id) {
  const el = document.getElementById(id);
  const err = document.getElementById(id+'-error');
  if (el) el.classList.remove('error');
  if (err) err.style.display = 'none';
}

function submitStep1() {
  let raw = document.getElementById('website-url').value.trim();
  clearError('website-url');
  if (!raw) { showError('website-url', 'Please enter your website URL'); return; }
  raw = raw.replace(/^https?:\/\//,'').replace(/\/$/,'');
  if (!raw.includes('.')) { showError('website-url', 'Please enter a valid domain (e.g. yoursite.com)'); return; }
  state.domain = raw;
  document.getElementById('domain-display').textContent = raw;
  goToStep(2);
}

function submitStep2() {
  const desc = document.getElementById('business-desc').value.trim();
  const goal = document.querySelector('input[name="goal"]:checked');
  const loc  = document.getElementById('location').value.trim();
  clearError('business-desc'); clearError('location');
  if (!desc) { showError('business-desc', 'Tell us a little about your business'); return; }
  if (!loc)  { showError('location', 'Enter your target city or country'); return; }
  state.businessDesc = desc;
  state.goal = goal ? goal.value : 'get calls';
  state.location = loc;
  goToStep(3);
}

async function autofillCompetitors() {
  const inputs = document.querySelectorAll('.competitor-input');
  const note = document.getElementById('comp-note');
  // already filled by user? don't overwrite
  if (Array.from(inputs).some(i => i.value.trim())) return;
  inputs.forEach(i => { i.placeholder = 'finding your competitors…'; i.classList.add('loading'); });
  if (note) note.textContent = '🔎 Finding the sites that compete for your keywords…';
  try {
    const res = await fetch('/api/competitors', {
      method: 'POST', headers: {'Content-Type':'application/json'},
      body: JSON.stringify({ domain: state.domain, business_desc: state.businessDesc, location: state.location })
    });
    const d = await res.json();
    const comps = d.competitors || [];
    inputs.forEach((inp, i) => {
      inp.classList.remove('loading');
      inp.placeholder = `competitor${i+1}.com`;
      if (comps[i]) inp.value = comps[i];
    });
    if (note) note.textContent = comps.length
      ? '✅ We found these automatically. Edit or replace any that aren\'t right.'
      : 'Couldn\'t auto-detect. Enter your competitors, or leave blank and we\'ll try during analysis.';
  } catch(e) {
    inputs.forEach((inp, i) => { inp.classList.remove('loading'); inp.placeholder = `competitor${i+1}.com`; });
    if (note) note.textContent = 'Enter your competitors, or leave blank and we\'ll find them automatically.';
  }
}

function submitStep3() {
  const inputs = document.querySelectorAll('.competitor-input');
  state.competitors = Array.from(inputs).map(i => i.value.trim().replace(/^https?:\/\//,'').replace(/\/$/,'')).filter(Boolean);
  const pd = document.getElementById('pay-domain');
  if (pd) pd.textContent = state.domain;
  goToStep(4);
}

function confirmPayment() {
  const email = document.getElementById('pay-email').value.trim();
  clearError('pay-email');
  if (!email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    showError('pay-email', 'Enter the email where we should send your report');
    return;
  }
  state.email = email;
  runAnalysis();
}

const loadingMessages = [
  { id:'ls-1', text:'Scanning your website...', icon:'🔍' },
  { id:'ls-2', text:'Checking your Google rankings...', icon:'📊' },
  { id:'ls-3', text:'Finding your competitors...', icon:'🕵️' },
  { id:'ls-4', text:'Finding missing keywords...', icon:'🔑' },
  { id:'ls-5', text:'Building your action plan...', icon:'🎯' },
];

async function runAnalysis() {
  const heroSplit = document.getElementById('hero-split');
  if (heroSplit) heroSplit.style.display = 'none';
  const landingInfo = document.getElementById('landing-info');
  if (landingInfo) landingInfo.style.display = 'none';
  document.getElementById('form-wrapper').style.display = 'none';
  document.getElementById('loading-screen').style.display = 'block';

  for (let i = 0; i < loadingMessages.length; i++) {
    await sleep(900);
    if (i > 0) markDone(loadingMessages[i-1].id);
    markActive(loadingMessages[i].id);
  }

  try {
    // "demo" domain → free saved report (no API spend), for UI iteration
    const endpoint = (state.domain.toLowerCase() === 'demo' || state.domain.toLowerCase() === 'demo.com') ? '/api/demo' : '/api/analyse';
    const res = await fetch(endpoint, {
      method: 'POST',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify({
        domain: state.domain,
        business_desc: state.businessDesc,
        goal: state.goal,
        location: state.location,
        competitors: state.competitors,
        email: state.email || '',
      })
    });
    const data = await res.json();
    await sleep(600);
    markDone(loadingMessages[loadingMessages.length-1].id);
    await sleep(400);
    showResults(data);
  } catch(e) {
    document.getElementById('loading-screen').innerHTML = `<div style="text-align:center;padding:60px"><h2>Something went wrong</h2><p style="color:#666;margin:12px 0 24px">Please try again</p><button class="btn btn-primary" onclick="location.reload()" style="max-width:200px">Try Again</button></div>`;
  }
}

function sleep(ms) { return new Promise(r => setTimeout(r, ms)); }
function markActive(id) { const el = document.getElementById(id); if(el) { el.classList.add('active'); el.classList.remove('done'); } }
function markDone(id) { const el = document.getElementById(id); if(el) { el.classList.remove('active'); el.classList.add('done'); el.querySelector('.ls-icon').textContent = '✅'; } }

function showResults(d) {
  document.getElementById('loading-screen').style.display = 'none';
  document.getElementById('results-screen').style.display = 'block';

  document.getElementById('res-domain').textContent = d.domain;
  document.getElementById('res-title').textContent = (d.site_info && d.site_info.title) || d.domain;

  setScore('score-overall',   d.score_overall);
  setScore('score-technical', d.score_technical);
  setScore('score-content',   d.score_content);

  renderPrize(d.opportunity);
  renderScorecard(d.scores_full);
  renderBigPicture(d.headline_finding, d.big_picture);
  renderIssues(d.issues || []);
  renderWorking(d.whats_working || []);
  renderKeywords(d.keywords_ranking || [], d.keyword_suggestions || [], d.ranking_summary);
  renderQuickWins(d.quick_wins || []);
  renderCompetitors(d.competitors || [], d.competitors_auto, d.competitor_summary);
  renderMissing(d.keywords_missing || []);
  renderOnpage(d.onpage || {});
  renderActions(d.actions || []);

  if (d.pdf_path) {
    const btn = document.getElementById('download-btn');
    btn.href = `/download?path=${encodeURIComponent(d.pdf_path)}`;
    btn.style.display = 'inline-flex';
  }
  if (d.pdf_summary) {
    const dev = document.getElementById('dev-count');
    const mkt = document.getElementById('mkt-count');
    if (dev) dev.textContent = `${d.pdf_summary.dev_tasks} technical fixes with copy-paste code (${d.pdf_summary.pages_crawled} pages crawled)`;
    if (mkt) mkt.textContent = `${d.pdf_summary.marketer_tasks} content briefs & keyword targets`;
  }

  window.scrollTo({top:0, behavior:'smooth'});
}

function setScore(id, score) {
  const el = document.getElementById(id);
  if (!el) return;
  el.textContent = score || 0;
  el.className = 'score-num ' + (score >= 70 ? 'score-good' : score >= 50 ? 'score-warn' : 'score-bad');
}

function renderPrize(op) {
  const card = document.getElementById('prize-card');
  if (!card) return;
  if (!op || (!op.headline && !op.extra_visitors)) { card.style.display = 'none'; return; }
  card.style.display = 'block';
  const set = (id, v) => { const e = document.getElementById(id); if (e) e.textContent = v || ''; };
  set('prize-headline', op.headline || '');
  set('prize-visitors', op.extra_visitors || '');
  set('prize-outcome', op.outcome || '');
  set('prize-note', op.how_we_estimate || '');
}

function renderScorecard(scores) {
  const card = document.getElementById('scorecard-card');
  const el = document.getElementById('scorecard-body');
  if (!el || !scores) { if (card) card.style.display='none'; return; }
  if (card) card.style.display = 'block';
  const labels = [['content','Content'],['technical','Technical'],['onpage','On-Page'],['schema','Schema'],['performance','Speed'],['ai_readiness','AI Search'],['images','Images']];
  el.innerHTML = labels.map(([k,lbl])=>{
    const v = scores[k] ?? 0;
    const cls = v>=65?'sc-ok':v>=45?'sc-mid':'sc-bad';
    return `<div class="sc-cell"><div class="sc-num ${cls}">${v}</div><div class="sc-lbl">${lbl}</div></div>`;
  }).join('');
}

function renderBigPicture(headline, bigPicture) {
  const el = document.getElementById('claude-body');
  const card = document.getElementById('claude-card');
  if (!el) return;
  if (!bigPicture && !headline) { if (card) card.style.display = 'none'; return; }
  if (card) card.style.display = 'block';

  let html = '';
  if (headline) html += `<div class="headline-finding">${escapeHtml(headline)}</div>`;
  (bigPicture || '').split('\n').forEach(line => {
    line = line.trim();
    if (line) html += `<p class="claude-para">${escapeHtml(line)}</p>`;
  });
  el.innerHTML = html;
}

function renderWorking(items) {
  const card = document.getElementById('working-card');
  const el = document.getElementById('working-body');
  if (!el) return;
  if (!items.length) { if (card) card.style.display = 'none'; return; }
  if (card) card.style.display = 'block';
  el.innerHTML = items.map(w => `<div class="working-item">✅ ${escapeHtml(w)}</div>`).join('');
}

function escapeHtml(s) {
  return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

function renderIssues(issues) {
  const el = document.getElementById('issues-list');
  const badge = document.getElementById('issues-badge');
  if (!el) return;

  const critical = issues.filter(i => i.sev === 'critical');
  const warnings = issues.filter(i => i.sev === 'warning');

  if (badge) {
    if (critical.length > 0) {
      badge.textContent = `${critical.length} Critical`;
      badge.className = 'badge badge-red';
    } else {
      badge.textContent = `${warnings.length} Warnings`;
      badge.className = 'badge badge-orange';
    }
  }

  if (!issues.length) {
    el.innerHTML = '<div class="empty-state">✅ No critical issues found. Great technical foundation!</div>';
    return;
  }

  el.innerHTML = [...critical, ...warnings].map(issue => `
    <div class="issue-item">
      <div class="issue-icon">${issue.sev === 'critical' ? '❌' : '⚠️'}</div>
      <div class="issue-body">
        <div class="issue-title">${issue.title}</div>
        <div class="issue-desc">${issue.desc}</div>
        ${issue.fix ? `<div class="issue-fix">✅ How to fix: ${issue.fix}</div>` : ''}
        ${issue.kpi ? `<div class="issue-kpi">📈 You'll know it worked when: ${issue.kpi}</div>` : ''}
      </div>
    </div>
  `).join('');
}

function renderKeywords(ranked, suggestions, summary) {
  const el = document.getElementById('keywords-body');
  if (!el) return;
  const summaryHtml = summary ? `<p class="section-desc">${escapeHtml(summary)}</p>` : `<p class="section-desc">These are the searches where Google already shows your website.</p>`;

  if (ranked.length) {
    el.innerHTML = `
      ${summaryHtml}
      <table class="data-table">
        <thead><tr><th>Keyword</th><th>Your Position</th><th>Monthly Searches</th><th>Est. Visits/mo</th></tr></thead>
        <tbody>${ranked.slice(0,10).map(k => `
          <tr>
            <td><strong>${k.keyword}</strong></td>
            <td><span class="pos-chip pos-${k.position <= 3 ? 'top' : k.position <= 10 ? 'mid' : 'low'}">#${k.position}</span></td>
            <td>${(k.volume||0).toLocaleString()}/mo</td>
            <td>${Math.round(k.etv||0).toLocaleString()}</td>
          </tr>`).join('')}
        </tbody>
      </table>`;
  } else if (suggestions.length) {
    el.innerHTML = `
      <div class="info-box">📌 Your site is too new for ranking data. Here are the keywords you <strong>should</strong> be targeting:</div>
      <table class="data-table">
        <thead><tr><th>Keyword to Target</th><th>Monthly Searches</th><th>Opportunity</th></tr></thead>
        <tbody>${suggestions.slice(0,10).map(k => `
          <tr>
            <td><strong>${k.keyword}</strong></td>
            <td>${k.volume.toLocaleString()}/mo</td>
            <td><span class="opp-chip opp-${k.opportunity.toLowerCase()}">${k.opportunity}</span></td>
          </tr>`).join('')}
        </tbody>
      </table>`;
  } else {
    el.innerHTML = '<div class="empty-state">Connect Google Search Console for real keyword data</div>';
  }
}

function renderQuickWins(wins) {
  const el = document.getElementById('quickwins-body');
  if (!el) return;
  if (!wins.length) {
    el.innerHTML = '<div class="empty-state">No quick win data. Connect Google Search Console to unlock this</div>';
    return;
  }
  el.innerHTML = `
    <p class="section-desc">You're ranking positions 4–20 for these. A small push and you'll hit page 1.</p>
    <table class="data-table">
      <thead><tr><th>Keyword</th><th>Current Position</th><th>Monthly Searches</th><th>Potential</th></tr></thead>
      <tbody>${wins.map(k => `
        <tr>
          <td><strong>${k.keyword}</strong></td>
          <td><span class="pos-chip pos-mid">#${k.position}</span></td>
          <td>${k.volume.toLocaleString()}/mo</td>
          <td><span class="opp-chip opp-high">Quick Win</span></td>
        </tr>`).join('')}
      </tbody>
    </table>`;
}

function renderCompetitors(comps, isAuto, summary) {
  const el = document.getElementById('competitors-body');
  if (!el) return;
  if (comps.length <= 1) {
    el.innerHTML = '<div class="empty-state">No competitor data found. Go back and enter your competitor domains manually for accurate results.</div>';
    return;
  }
  const summaryHtml = summary ? `<p class="section-desc">${escapeHtml(summary)}</p>` : '';
  const autoNote = summaryHtml + (isAuto
    ? `<div class="info-box">🔎 We auto-detected these by finding sites that rank for the same keywords as you. <strong>Not your real competitors?</strong> Run again and enter your own competitor domains in step 3 for accurate results.</div>`
    : '');
  el.innerHTML = autoNote + `
    <div class="comp-cards">${comps.map(c => `
      <div class="comp-card ${c.is_you ? 'comp-you' : ''}">
        <div class="comp-name">${c.is_you ? '🏠 You' : '🔵'} ${c.domain || c.name || ''}</div>
        <div class="comp-row"><span>Est. organic visits/mo</span><span class="comp-val">${Math.round(c.traffic||0).toLocaleString()}</span></div>
        ${c.note ? `<div class="comp-gap">${escapeHtml(c.note)}</div>` : ''}
      </div>`).join('')}
    </div>`;
}

function renderMissing(missing) {
  const el = document.getElementById('missing-body');
  const badge = document.getElementById('missing-badge');
  if (!el) return;
  if (badge) {
    badge.textContent = missing.length ? `${missing.length} Missing` : '';
    badge.className = 'badge ' + (missing.length > 0 ? 'badge-red' : 'badge-grey');
  }
  if (!missing.length) {
    el.innerHTML = '<div class="empty-state">Enter competitor domains to see what keywords you\'re missing</div>';
    return;
  }
  el.innerHTML = `
    <p class="section-desc">These searches happen every month. Your competitor shows up. You don't. Each one is a missed customer.</p>
    <table class="data-table">
      <thead><tr><th>Keyword</th><th>Searches/mo</th><th>Competitor Ranks</th><th>Opportunity</th></tr></thead>
      <tbody>${missing.slice(0,15).map(k => `
        <tr>
          <td><strong>${k.keyword}</strong></td>
          <td>${k.volume.toLocaleString()}</td>
          <td>#${k.comp_pos} (${k.comp_domain})</td>
          <td><span class="opp-chip opp-${k.opportunity.toLowerCase()}">${k.opportunity}</span></td>
        </tr>`).join('')}
      </tbody>
    </table>`;
}

function renderOnpage(op) {
  const card = document.getElementById('onpage-card');
  const el = document.getElementById('onpage-body');
  if (!el) return;
  const tks = (op && op.target_keywords) || [];
  const mts = (op && op.meta_tags) || [];
  if (!tks.length && !mts.length) { if (card) card.style.display='none'; return; }
  if (card) card.style.display = 'block';
  let html = '<p class="section-desc">The on-page basics done right. Getting your title tags and target keywords right helps Google and searchers understand your pages. One piece of the plan, but quick to action.</p>';
  if (tks.length) {
    html += '<div class="kw-target-wrap">' + tks.map(k=>`<span class="kw-target">${escapeHtml(k)}</span>`).join('') + '</div>';
  }
  mts.forEach(m => {
    html += `<div class="meta-block">
      <div class="meta-head">${escapeHtml(m.page||'')} <span class="meta-kw">target: ${escapeHtml(m.keyword||'')}</span></div>
      <div class="meta-label">Title <span class="meta-count">${m.title_chars ?? '?'} chars</span></div>
      <div class="meta-code">${escapeHtml(m.title||'')}</div>
      <div class="meta-label">Meta description <span class="meta-count">${m.desc_chars ?? '?'} chars</span></div>
      <div class="meta-code">${escapeHtml(m.description||'')}</div>
    </div>`;
  });
  el.innerHTML = html;
}

function renderActions(actions) {
  const el = document.getElementById('actions-body');
  if (!el) return;
  el.innerHTML = actions.map((a, i) => `
    <div class="action-item">
      <div class="action-num">${i+1}</div>
      <div class="action-body">
        <div class="action-title">${a.title}</div>
        <div class="action-desc">${a.desc || a.description || ''}</div>
        <span class="action-impact">⚡ ${a.impact}</span>
      </div>
    </div>`).join('');
}

document.addEventListener('DOMContentLoaded', () => {
  goToStep(1);
  document.getElementById('website-url')?.addEventListener('keydown', e => { if (e.key === 'Enter') submitStep1(); });
});
