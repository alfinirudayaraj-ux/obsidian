/* =====================================================================================
   OBSIDIAN â€” dashboard client (vanilla JS, no dependencies, no external calls)
   ===================================================================================== */
(() => {
  'use strict';

  // ------------------------------------------------------------------ tiny helpers
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  const ESC_MAP = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (ch) => ESC_MAP[ch]);
  const safeUrl = (u) => {
    const s = String(u || '');
    return /^https?:\/\//i.test(s) ? esc(s) : '#';
  };

  const NF_COMPACT = new Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 });

  function fmtCount(n) {
    if (n === null || n === undefined || Number.isNaN(Number(n))) return 'â€”';
    const v = Number(n);
    if (Math.abs(v) < 1000) return String(Math.round(v));
    return NF_COMPACT.format(v).replace('K', 'K');
  }

  function fmtAge(days) {
    if (days === null || days === undefined) return 'â€”';
    const d = Number(days);
    if (d < 1) return `${Math.max(1, Math.round(d * 24))}h ago`;
    if (d < 30) return d >= 2 ? `${Math.round(d)}d ago` : '1d ago';
    if (d < 365) return `${(d / 30.44).toFixed(1)}mo ago`;
    return `${(d / 365.25).toFixed(1)}y ago`;
  }

  function fmtDuration(sec) {
    if (sec === null || sec === undefined) return 'â€”';
    const s = Math.max(0, Math.round(Number(sec)));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const r = s % 60;
    return h > 0 ? `${h}:${String(m).padStart(2, '0')}:${String(r).padStart(2, '0')}` : `${m}:${String(r).padStart(2, '0')}`;
  }

  function parseDate(iso) {
    if (!iso) return null;
    const d = new Date(iso);
    return Number.isNaN(d.getTime()) ? null : d;
  }

  function fmtDate(iso, withTime = true) {
    const d = parseDate(iso);
    if (!d) return 'â€”';
    const opts = { day: '2-digit', month: 'short', year: 'numeric' };
    if (withTime) { opts.hour = '2-digit'; opts.minute = '2-digit'; }
    return d.toLocaleString('en-GB', opts);
  }

  function timeAgo(iso) {
    const d = parseDate(iso);
    if (!d) return '';
    const diff = Math.max(0, Date.now() - d.getTime());
    const mins = Math.floor(diff / 60000);
    if (mins < 1) return 'just now';
    if (mins < 60) return `${mins}m ago`;
    const hrs = Math.floor(mins / 60);
    if (hrs < 24) return `${hrs}h ago`;
    const days = Math.floor(hrs / 24);
    if (days < 30) return `${days}d ago`;
    return fmtDate(iso, false);
  }

  const clampPct = (v) => Math.max(0, Math.min(100, Number(v) || 0));
  const vClass = (code) => (code === 'GO' ? 'go' : code === 'WATCH' ? 'watch' : 'nogo');
  const vTone = (code) => (code === 'GO' ? 'go' : code === 'WATCH' ? 'watch' : 'nogo');

  // ------------------------------------------------------------------ icons
  const ICON = {
    search: '<svg viewBox="0 0 24 24" width="15" height="15"><path d="M11 4a7 7 0 1 0 4.2 12.6l4.1 4.1 1.4-1.4-4.1-4.1A7 7 0 0 0 11 4Zm0 2a5 5 0 1 1 0 10 5 5 0 0 1 0-10Z" fill="currentColor"/></svg>',
    arrow: '<svg viewBox="0 0 24 24" width="14" height="14"><path d="M13.2 5.6 19.6 12l-6.4 6.4-1.4-1.4 4-4H4.5v-2h11.3l-4-4 1.4-1.4Z" fill="currentColor"/></svg>',
    back: '<svg viewBox="0 0 24 24" width="14" height="14"><path d="M10.8 5.6 4.4 12l6.4 6.4 1.4-1.4-4-4h11.3v-2H8.2l4-4-1.4-1.4Z" fill="currentColor"/></svg>',
    download: '<svg viewBox="0 0 24 24" width="14" height="14"><path d="M11 3h2v10.2l3.3-3.3 1.4 1.4L12 17l-5.7-5.7 1.4-1.4 3.3 3.3V3ZM4 19h16v2H4v-2Z" fill="currentColor"/></svg>',
    copy: '<svg viewBox="0 0 24 24" width="14" height="14"><path d="M8 3h11a2 2 0 0 1 2 2v11h-2V5H8V3ZM5 7h11a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2Zm0 2v10h11V9H5Z" fill="currentColor"/></svg>',
    external: '<svg viewBox="0 0 24 24" width="13" height="13"><path d="M14 4h6v6h-2V7.4l-8.3 8.3-1.4-1.4L16.6 6H14V4ZM5 6h6v2H7v9h9v-4h2v6H5V6Z" fill="currentColor"/></svg>',
    trash: '<svg viewBox="0 0 24 24" width="14" height="14"><path d="M9 3h6l1 2h4v2H4V5h4l1-2Zm-3 6h12l-1 12H7L6 9Zm3 2 .5 8h2L11 11H9Zm4 0-.5 8h2l.5-8h-2Z" fill="currentColor"/></svg>',
    refresh: '<svg viewBox="0 0 24 24" width="14" height="14"><path d="M12 5a7 7 0 0 1 6.3 4H15v2h6V5h-2v2.4A9 9 0 1 0 21 12h-2a7 7 0 1 1-7-7Z" fill="currentColor"/></svg>',
    lock: '<svg viewBox="0 0 24 24" width="17" height="17"><path d="M7 10V8a5 5 0 0 1 10 0v2h1.5A1.5 1.5 0 0 1 20 11.5v9a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 20.5v-9A1.5 1.5 0 0 1 5.5 10H7Zm2 0h6V8a3 3 0 0 0-6 0v2Z" fill="currentColor"/></svg>',
    check: '<svg viewBox="0 0 24 24" width="14" height="14"><path d="m9.2 16.3-4-4L3.8 13.7l5.4 5.4L20.4 7.9 19 6.5 9.2 16.3Z" fill="currentColor"/></svg>',
    spark: '<svg viewBox="0 0 24 24" width="14" height="14"><path d="M12 2l2.2 6.6L21 11l-6.8 2.4L12 20l-2.2-6.6L3 11l6.8-2.4L12 2Z" fill="currentColor"/></svg>',
  };

  // ------------------------------------------------------------------ state
  const state = {
    health: null,
    overview: null,
    activeJob: null,
    jobBusy: false,
    pollTimer: null,
    radarItems: [],
    radarFilter: 'ALL',
    radarQuery: '',
    scanSteps: ['Resolve', 'Scout', 'Competitors', 'Blueprint', 'Score', 'Verdict'],
    renderSeq: 0,
    static: (typeof window !== 'undefined' && window.OBSIDIAN_STATIC) ? window.OBSIDIAN_STATIC : null,
  };

  // ------------------------------------------------------------------ API + toast + modal

  // GitHub Pages mirror: the dashboard reads baked JSON files instead of the
  // local API, and new scans are requested through a GitHub issue handled by
  // the "Cloud scan" GitHub Actions workflow.
  async function fetchStaticJson(rel) {
    let res;
    try {
      res = await fetch(`${rel}${rel.includes('?') ? '&' : '?'}t=${Date.now()}`, { cache: 'no-store' });
    } catch (e) {
      throw new Error('Could not reach the cloud mirror. Check your connection and try again.');
    }
    if (!res.ok) throw new Error(`Cloud data not found (${res.status}).`);
    return res.json();
  }

  async function staticApi(path, opts = {}) {
    const method = String(opts.method || 'GET').toUpperCase();
    if (method !== 'GET') throw new Error('That action is read-only in the GitHub Pages mirror.');
    const [p, qs] = path.split('?');
    if (p === '/api/overview') {
      const idx = await fetchStaticJson('data/index.json');
      return {
        ok: true, stats: idx.stats, jobs: [], analyses: idx.analyses || [],
        stages: idx.stages || [], integrations: idx.integrations || {}, generated_at: idx.generated_at,
      };
    }
    if (p === '/api/config') {
      const idx = await fetchStaticJson('data/index.json');
      return {
        ok: true, integrations: idx.integrations || {}, stages: idx.stages || [],
        app: idx.app, version: idx.version, generated_at: idx.generated_at,
      };
    }
    if (p === '/api/analyses') {
      const idx = await fetchStaticJson('data/index.json');
      const limit = Number(new URLSearchParams(qs || '').get('limit') || 500);
      return { ok: true, analyses: (idx.analyses || []).slice(0, limit) };
    }
    const m = p.match(/^\/api\/analyses\/(an_[a-f0-9]{10})$/);
    if (m) return fetchStaticJson(`data/a/${m[1]}.json`);
    throw new Error('Not available in the cloud mirror.');
  }

  function reportHref(id, download = false) {
    const enc = encodeURIComponent(id);
    return state.static ? `data/r/${enc}.md` : `/api/analyses/${enc}/report.md${download ? '?download=1' : ''}`;
  }
  function reportLinkAttrs(download = false) {
    return download && state.static ? ' download' : '';
  }

  async function api(path, opts = {}) {
    if (state.static) return staticApi(path, opts);
    const init = { headers: { 'Content-Type': 'application/json' }, ...opts };
    let res;
    try {
      res = await fetch(path, init);
    } catch (e) {
      throw new Error('Local server is not reachable. Is `python -m obsidian serve` still running?');
    }
    let data = null;
    try { data = await res.json(); } catch (e) { /* non-JSON */ }
    if (!res.ok || (data && data.ok === false)) {
      throw new Error((data && data.error) || `Request failed (${res.status})`);
    }
    return data;
  }

  let toastTimer = null;
  function toast(msg) {
    const el = $('#toast');
    el.textContent = msg;
    el.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove('show'), 2600);
  }

  function openModal(title, html) {
    $('#modalTitle').textContent = title;
    $('#modalBody').innerHTML = html;
    $('#modal').hidden = false;
    document.body.style.overflow = 'hidden';
  }

  function closeModal() {
    const modal = $('#modal');
    if (modal.hidden) return;
    modal.hidden = true;
    $('#modalBody').innerHTML = '';
    document.body.style.overflow = '';
    if (state.modalResolve) {
      const resolve = state.modalResolve;
      state.modalResolve = null;
      resolve(false);
    }
  }

  function confirmDialog({ title, message, confirmText = 'Confirm', danger = false }) {
    return new Promise((resolve) => {
      state.modalResolve = resolve;
      openModal(title, `
        <p style="margin:0 0 18px;color:var(--ink-2);font-size:14px;line-height:1.6">${esc(message)}</p>
        <div style="display:flex;gap:10px;justify-content:flex-end;flex-wrap:wrap">
          <button class="btn btn-ghost" type="button" data-modal-cancel>Cancel</button>
          <button class="btn ${danger ? 'btn-danger' : 'btn-chrome'}" type="button" data-modal-ok>${esc(confirmText)}</button>
        </div>`);
      $('#modalBody [data-modal-ok]').addEventListener('click', () => {
        const r = state.modalResolve;
        state.modalResolve = null;
        closeModal();
        if (r) r(true);
      });
      $('#modalBody [data-modal-cancel]').addEventListener('click', () => closeModal());
    });
  }

  async function copyText(text, okMsg = 'Copied to clipboard') {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
      } else {
        const ta = document.createElement('textarea');
        ta.value = text;
        ta.style.position = 'fixed';
        ta.style.opacity = '0';
        document.body.appendChild(ta);
        ta.select();
        document.execCommand('copy');
        ta.remove();
      }
      toast(okMsg);
    } catch (e) {
      toast('Could not access the clipboard â€” select and copy manually.');
    }
  }

  // ------------------------------------------------------------------ visuals
  const GAUGE_R = 52;
  const GAUGE_C = 2 * Math.PI * GAUGE_R;

  function gauge(score, label, opts = {}) {
    const val = Math.round(clampPct(score));
    return `
      <div class="gauge-wrap">
        <div class="gauge ${opts.small ? 'gauge-sm' : ''}">
          <svg viewBox="0 0 124 124" aria-hidden="true">
            <circle class="g-track" cx="62" cy="62" r="${GAUGE_R}"></circle>
            <circle class="g-val" cx="62" cy="62" r="${GAUGE_R}" stroke="${opts.color || '#eef1f8'}"
              stroke-dasharray="${GAUGE_C.toFixed(2)}" stroke-dashoffset="${GAUGE_C.toFixed(2)}" data-gauge="${val}"></circle>
          </svg>
          <div class="gauge-center"><div><b>${val}</b><small>/100</small></div></div>
        </div>
        <div class="gauge-cap">${esc(label)}</div>
      </div>`;
  }

  function bar(value, tone = '', thin = false) {
    const w = clampPct(value);
    return `<span class="bar ${tone ? `bar-${tone}` : ''} ${thin ? 'bar-thin' : ''}"><i data-w="${w.toFixed(1)}"></i></span>`;
  }

  function applyVisuals(root = document) {
    $$('[data-gauge]', root).forEach((el) => {
      const v = clampPct(el.dataset.gauge);
      el.style.strokeDashoffset = String(GAUGE_C * (1 - v / 100));
    });
    $$('[data-w]', root).forEach((el) => {
      el.style.width = `${clampPct(el.dataset.w)}%`;
    });
  }

  function animateVisuals(root = document) {
    // Apply on rAF for the smooth draw-in, with a timer fallback for throttled
    // background tabs where rAF can be paused.
    requestAnimationFrame(() => requestAnimationFrame(() => applyVisuals(root)));
    setTimeout(() => applyVisuals(root), 140);
  }

  function verdictBadge(code, large = false) {
    return `<span class="v-badge v-${vClass(code)} ${large ? 'v-lg' : ''}">${esc(code || 'â€”')}</span>`;
  }

  // ------------------------------------------------------------------ engine rail
  function applyIntegrations(data) {
    if (!data) return;
    const integ = data.integrations || {};
    state.health = { ...(state.health || {}), ...data };
    const rows = $('#engineRows');
    if (rows && integ.youtube_public_collector) {
      const oauth = integ.youtube_oauth || {};
      const oauthDot = oauth.connected ? 'ok' : /waiting/i.test(oauth.detail || '') ? 'warn' : '';
      rows.innerHTML = `
        <div class="engine-row"><span>Collector</span><i class="${integ.youtube_public_collector.connected ? 'ok' : ''}"></i></div>
        <div class="engine-row"><span>Arena API</span><i class="${integ.arena && integ.arena.connected ? 'ok' : ''}"></i></div>
        <div class="engine-row"><span>YouTube OAuth</span><i class="${oauthDot}"></i></div>`;
      const st = $('#engineState');
      if (st) st.textContent = state.static ? 'Cloud' : 'Local';
    }
  }

  async function refreshIntegrations() {
    try {
      const data = await api('/api/config');
      applyIntegrations(data);
      return data;
    } catch (e) {
      return null;
    }
  }

  // ------------------------------------------------------------------ router
  function parseHash() {
    const raw = (location.hash || '').replace(/^#\/?/, '') || 'command';
    const parts = raw.split('/').filter(Boolean);
    const route = parts[0] || 'command';
    return { route, arg: parts.slice(1).join('/') };
  }

  function setCrumbs(label) {
    const el = $('#crumbNow');
    if (el) el.textContent = label;
  }

  function setActiveNav(route) {
    const activeKey = route === 'analysis' ? 'radar' : route;
    $$('.nav-item').forEach((el) => {
      el.classList.toggle('active', el.dataset.route === activeKey);
    });
  }

  function closeRail() {
    $('#rail').classList.remove('open');
    $('#scrim').hidden = true;
  }

  async function renderRoute() {
    const { route, arg } = parseHash();
    const seq = ++state.renderSeq;
    closeRail();
    closeModal();
    window.scrollTo({ top: 0, behavior: 'auto' });
    const view = $('#view');
    try {
      if (route === 'radar') {
        setActiveNav('radar');
        await viewRadar(seq, view);
      } else if (route === 'analysis' && arg) {
        setActiveNav('analysis');
        await viewAnalysis(seq, view, arg);
      } else if (route === 'forge') {
        setActiveNav('forge');
        await viewForge(seq, view);
      } else if (route === 'calendar') {
        setActiveNav('calendar');
        await viewCalendar(seq, view);
      } else if (route === 'growth') {
        setActiveNav('growth');
        await viewGrowth(seq, view);
      } else if (route === 'vault') {
        setActiveNav('vault');
        await viewVault(seq, view);
      } else {
        setActiveNav('command');
        await viewCommand(seq, view);
      }
    } catch (err) {
      if (seq !== state.renderSeq) return;
      view.innerHTML = errorState(err.message || 'Something went wrong.');
    }
  }

  function errorState(message, back = true) {
    return `
      <div class="panel">
        <div class="empty">
          <div class="empty-mark">!</div>
          <h3>We hit a snag</h3>
          <p>${esc(message)}</p>
          ${back ? '<a class="btn btn-chrome btn-sm" href="#/command">Back to Command Center</a>' : ''}
        </div>
      </div>`;
  }

  // ====================================================================================
  // COMMAND CENTER
  // ====================================================================================
  const EXAMPLES = [
    { label: '@MrBeast', q: '@MrBeast' },
    { label: '@Fireship', q: '@Fireship' },
    { label: '@Veritasium', q: '@Veritasium' },
    { label: '@MarquesBrownlee', q: '@MarquesBrownlee' },
  ];

  const HERO_HTML = `
    <section class="hero">
      <div class="hero-rings" aria-hidden="true">
        <span class="ring"></span><span class="ring"></span><span class="ring"></span><span class="ring"></span>
        <span class="sweep"></span><span class="blip"></span><span class="blip b2"></span><span class="blip b3"></span>
      </div>
      <div class="hero-inner">
        <span class="eyebrow">YouTube demand intelligence Â· zero tokens per scan</span>
        <h1>Know the demand<br><span class="chrome-text">before you build.</span></h1>
        <p class="lede">Drop in a video, Short, channel URL or just a name. OBSIDIAN reads live uploads, competitor traction and the structural DNA behind the format â€” then hands you a <strong>GO / WATCH / NO-GO</strong> call and an original blueprint. No copying. No guesswork.</p>
        <form class="scanner" id="scanForm" autocomplete="off" novalidate>
          <svg class="scanner-ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M11 4a7 7 0 1 0 4.2 12.6l4.1 4.1 1.4-1.4-4.1-4.1A7 7 0 0 0 11 4Zm0 2a5 5 0 1 1 0 10 5 5 0 0 1 0-10Z" fill="currentColor"/></svg>
          <input id="scanInput" name="query" type="text" inputmode="url" spellcheck="false" autocomplete="off"
            placeholder="Paste a YouTube video / Shorts / channel URL, @handle, or channel name" aria-label="YouTube URL, handle or channel name" maxlength="400">
          <button class="btn btn-chrome" id="scanBtn" type="submit">
            <span>Run scan</span>
            <svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true"><path d="M13.2 5.6 19.6 12l-6.4 6.4-1.4-1.4 4-4H4.5v-2h11.3l-4-4 1.4-1.4Z" fill="currentColor"/></svg>
          </button>
        </form>
        <div class="chips-row">
          <span class="hint">Quick start</span>
          ${EXAMPLES.map((ex) => `<button type="button" class="chip-btn" data-action="use-example" data-q="${esc(ex.q)}">${esc(ex.label)}</button>`).join('')}
        </div>
        <div id="scanCard"></div>
        <div class="hero-meta" id="heroMeta">
          <div><b>45-DAY WINDOW</b><span>Fresh competitor validation</span></div>
          <div><b>TOP 20 RESULTS</b><span>Per concept search scan</span></div>
          <div><b>~5 SECONDS</b><span>Direct public-page parsing</span></div>
          <div><b>0 TOKENS</b><span>Deterministic analyst â€” no LLM needed</span></div>
        </div>
      </div>
    </section>`;

  const CMD_PLACEHOLDER = `
    <div id="cmdStats" class="grid grid-stats"></div>
    <div id="cmdLatest" class="stack" style="margin-bottom:24px"></div>
    <div class="grid grid-main">
      <div class="col">
        <section class="panel panel-pad">
          <div class="section-head" style="margin-bottom:10px">
            <div>
              <span class="eyebrow">Autopilot pipeline</span>
              <h2 style="margin-top:8px">Seven modules. One assembly line.</h2>
            </div>
          </div>
          <div class="pipeline-list" id="cmdPipeline"></div>
        </section>
      </div>
      <div class="col">
        <section class="panel panel-pad">
          <span class="eyebrow">Scoring model</span>
          <h2 style="margin:8px 0 14px;font-size:19px;letter-spacing:-0.02em">How the call is made</h2>
          <ul class="method-list">
            <li><span class="k">Demand</span><span><b>28%</b> channel momentum Â· <b>27%</b> outlier pace vs peers Â· <b>30%</b> fresh competitor traction Â· <b>15%</b> freshness.</span></li>
            <li><span class="k">Opportunity</span><span><b>40%</b> angle headroom (saturation) Â· <b>35%</b> production feasibility Â· <b>25%</b> originality headroom.</span></li>
            <li><span class="k">Confidence</span><span><b>30%</b> channel sample Â· <b>25%</b> upload age known Â· <b>25%</b> competitor sample Â· <b>20%</b> metric completeness. Capped at 92 â€” public data is never absolute.</span></li>
            <li><span class="k">Verdict</span><span><b>GO</b> needs demand â‰¥ 65, opportunity â‰¥ 55 and confidence â‰¥ 50. Strong demand with a saturated or high-budget premise becomes <b>WATCH</b>, not GO.</span></li>
          </ul>
          <div class="note-box" style="margin-top:16px"><b>Structure transfer only.</b> OBSIDIAN reverse-engineers pacing, hooks and format mechanics. It never reuses another creator's footage, audio, voice, thumbnail, branding or script.</div>
        </section>
      </div>
    </div>`;

  const STATIC_HERO_META = `
          <div><b>GITHUB PAGES</b><span>Permanent public link â€” any device</span></div>
          <div><b>CLOUD SCANS</b><span>GitHub Actions Â· about 1â€“2 minutes</span></div>
          <div><b>45-DAY WINDOW</b><span>Fresh competitor validation</span></div>
          <div><b>0 TOKENS</b><span>Deterministic analyst â€” no LLM needed</span></div>`;

  async function viewCommand(seq, view) {
    setCrumbs('Command Center');
    view.innerHTML = `${HERO_HTML}${CMD_PLACEHOLDER}`;
    if (state.static) {
      const meta = $('#heroMeta');
      if (meta) meta.innerHTML = STATIC_HERO_META;
      const eye = $('.hero .eyebrow', view);
      if (eye) eye.textContent = 'YouTube demand intelligence Â· public cloud mirror Â· zero tokens per scan';
      const lede = $('.hero .lede', view);
      if (lede) lede.innerHTML = 'Drop in a video, Short, channel URL or just a name. OBSIDIAN reads live uploads, competitor traction and the structural DNA behind the format â€” then hands you a <strong>GO / WATCH / NO-GO</strong> call and an original blueprint. This public mirror runs scans on GitHub Actions and publishes every dossier here. No copying. No guesswork.';
    }
    hydrateScanCard();
    const input = $('#scanInput');
    if (input && !state.activeJob) input.focus({ preventScroll: true });

    let data;
    try {
      data = await api('/api/overview');
    } catch (err) {
      if (seq !== state.renderSeq) return;
      $('#cmdStats').innerHTML = `<div class="panel panel-pad" style="grid-column:1/-1;color:var(--ink-3)">${esc(err.message)}</div>`;
      return;
    }
    if (seq !== state.renderSeq) return;
    state.overview = data;
    applyIntegrations(data);
    renderCommandData(data);
    animateVisuals(view);
  }

  function renderCommandData(data) {
    const stats = data.stats || { total: 0, counts: { GO: 0, WATCH: 0, 'NO-GO': 0 } };
    const counts = stats.counts || {};
    $('#cmdStats').innerHTML = `
      <div class="panel stat-card rise" style="--i:0">
        <div class="stat-label">Dossiers run</div>
        <div class="stat-value chrome-text">${stats.total || 0}</div>
        <div class="stat-sub">Saved locally in SQLite. Private to this machine.</div>
      </div>
      <div class="panel stat-card rise" style="--i:1">
        <div class="stat-label">GO calls</div>
        <div class="stat-value c-go">${counts.GO || 0}</div>
        <div class="stat-sub">Demand validated and buildable as an original.</div>
      </div>
      <div class="panel stat-card rise" style="--i:2">
        <div class="stat-label">WATCH calls</div>
        <div class="stat-value c-watch">${counts.WATCH || 0}</div>
        <div class="stat-sub">Real demand, but scope, angle or evidence needs work.</div>
      </div>
      <div class="panel stat-card rise" style="--i:3">
        <div class="stat-label">NO-GO calls</div>
        <div class="stat-value c-nogo">${counts['NO-GO'] || 0}</div>
        <div class="stat-sub">Demand is not validated right now. Budget protected.</div>
      </div>`;

    const analyses = data.analyses || [];
    const latestWrap = $('#cmdLatest');
    if (!analyses.length) {
      latestWrap.innerHTML = `
        <section class="panel">
          <div class="empty">
            <div class="empty-mark">${ICON.spark}</div>
            <h3>No dossiers yet â€” run your first scan</h3>
            <p>Paste a channel or video above. In a few seconds you get demand, opportunity, confidence, competitor evidence and an original blueprint.</p>
          </div>
        </section>`;
    } else {
      latestWrap.innerHTML = `
        <section class="panel panel-pad rise" style="--i:0">
          <div class="section-head" style="margin-bottom:14px">
            <div><span class="eyebrow">Latest signal</span></div>
            <div class="head-actions"><a class="btn btn-ghost btn-sm" href="#/radar">Open Radar ${ICON.arrow}</a></div>
          </div>
          ${latestCard(analyses[0])}
        </section>
        <section class="rise" style="--i:1">
          <div class="section-head" style="margin-bottom:12px">
            <div><span class="eyebrow">Recent dossiers</span></div>
          </div>
          <div class="dossier-grid">${analyses.slice(0, 6).map(dossierCard).join('')}</div>
        </section>`;
    }

    const stages = data.stages || [];
    const pipeline = $('#cmdPipeline');
    if (pipeline) {
      pipeline.innerHTML = stages.map((st, i) => {
        const tag = st.status === 'online' ? '<span class="tag tag-go">Online</span>'
          : st.status === 'next' ? '<span class="tag tag-silver">Next build</span>'
          : '<span class="tag">Locked</span>';
        return `<div class="pipe-row ${st.status === 'online' ? 'online' : ''}">
          <span class="pipe-num">${String(i + 1).padStart(2, '0')}</span>
          <div><div class="pipe-name">${esc(st.name)}</div><div class="pipe-desc">${esc(st.detail)}</div></div>
          ${tag}
        </div>`;
      }).join('');
    }
  }

  function latestCard(a) {
    const code = a.verdict || a.code || '';
    const tone = vTone(code);
    return `
      <div class="latest">
        ${gauge(a.demand_score, 'Demand', { small: true, color: tone === 'go' ? '#61f2ca' : tone === 'watch' ? '#f4c56a' : '#ff7189' })}
        <div class="latest-meta">
          <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
            ${verdictBadge(code)}
            <span class="chan mono" style="font-size:10.5px;letter-spacing:.08em;text-transform:uppercase;color:var(--ink-3)">${esc(a.channel_title)}</span>
            <span class="dim" style="font-size:12px">${esc(timeAgo(a.created_at))}</span>
          </div>
          <h3><a href="#/analysis/${esc(a.id)}">${esc(a.focal_title || 'Untitled focal video')}</a></h3>
          <p>${esc(a.input_query || '')}</p>
        </div>
        <div class="latest-side">
          <div class="mini-scores">
            <div class="mini-score"><b>${a.demand_score ?? 'â€”'}</b><span>Dem</span></div>
            <div class="mini-score"><b>${a.opportunity_score ?? 'â€”'}</b><span>Opp</span></div>
            <div class="mini-score"><b>${a.confidence_score ?? 'â€”'}</b><span>Conf</span></div>
          </div>
          <a class="btn btn-chrome btn-sm" href="#/analysis/${esc(a.id)}">Open dossier ${ICON.arrow}</a>
        </div>
      </div>`;
  }

  function dossierCard(a, i = 0) {
    const code = a.verdict || a.code || '';
    const tone = vTone(code);
    return `
      <a class="dossier rise" style="--i:${i}" href="#/analysis/${esc(a.id)}">
        <div class="dossier-top">${verdictBadge(code)}<span class="dossier-date">${esc(timeAgo(a.created_at))}</span></div>
        <div class="chan">${esc(a.channel_title || 'Unknown channel')}</div>
        <h4>${esc(a.focal_title || 'Untitled focal video')}</h4>
        <div class="dossier-scores">
          <div><b class="c-${tone}">${a.demand_score ?? 'â€”'}</b><span>Demand</span>${bar(a.demand_score, tone, true)}</div>
          <div><b>${a.opportunity_score ?? 'â€”'}</b><span>Opportunity</span>${bar(a.opportunity_score, '', true)}</div>
          <div><b>${a.confidence_score ?? 'â€”'}</b><span>Confidence</span>${bar(a.confidence_score, '', true)}</div>
        </div>
      </a>`;
  }

  // ---- scanning ---------------------------------------------------------------------

  function scanStepIndex(stage, pct) {
    const s = String(stage || '');
    if (/Resolv/i.test(s)) return 0;
    if (/Reading|snapshot/i.test(s)) return 1;
    if (/competitor/i.test(s)) return 2;
    if (/structural|blueprint|DNA/i.test(s)) return 3;
    if (/Scoring|score/i.test(s)) return 4;
    if (/verdict|complete|report/i.test(s)) return 5;
    return Math.min(4, Math.floor(clampPct(pct) / 18));
  }

  function hydrateScanCard() {
    const card = $('#scanCard');
    if (!card) return;
    const job = state.activeJob;
    if (!job) {
      card.innerHTML = '';
      return;
    }
    if (job.status === 'cloud') {
      hydrateCloudCard(card, job);
      return;
    }
    const pct = clampPct(job.progress || 0);
    const stage = job.stage || 'Queued';
    const idx = scanStepIndex(stage, pct);
    const failed = job.status === 'error';
    card.innerHTML = `
      <div class="scanner-card" aria-live="polite">
        <div class="scan-top">
          <span class="scan-stage">${failed ? 'Scan failed' : esc(stage)}</span>
          <span class="scan-pct">${failed ? 'â€”' : `${Math.round(pct)}%`}</span>
        </div>
        <div class="scan-track"><i style="width:${failed ? 0 : pct}%"></i></div>
        <div class="scan-steps">
          ${state.scanSteps.map((name, i) => {
            const cls = failed ? '' : i < idx || job.status === 'done' ? 'done' : i === idx ? 'active' : '';
            return `<div class="scan-step ${cls}"><i></i><span>${esc(name)}</span></div>`;
          }).join('')}
        </div>
        ${failed
          ? `<div class="scan-error">${esc(job.error || 'The scan could not be completed.')}</div>
             <div style="margin-top:12px;position:relative;z-index:1"><button class="btn btn-ghost btn-sm" type="button" data-action="dismiss-job">Dismiss</button></div>`
          : `<p class="scan-note">Scanning <span class="mono">${esc(job.query || '')}</span> â€” reading public YouTube pages directly. Typically 4â€“12 seconds; no credits used.</p>`}
      </div>`;
  }

  function setScanBusy(busy) {
    state.jobBusy = busy;
    const btn = $('#scanBtn');
    const input = $('#scanInput');
    if (btn) btn.disabled = busy;
    if (input) input.disabled = busy;
  }

  // ---- cloud scans (GitHub Pages mirror) ---------------------------------------------

  function cloudIssueUrl(query) {
    const repo = (state.static && state.static.repo) || 'alfinirudayaraj-ux/obsidian';
    const title = query.length > 240 ? query.slice(0, 240) : query;
    const body = `Scan requested from the OBSIDIAN dashboard.\n\nQuery: ${query}\n`;
    return `https://github.com/${repo}/issues/new?title=${encodeURIComponent(title)}&body=${encodeURIComponent(body)}`;
  }

  function formatElapsed(ms) {
    const s = Math.max(0, Math.floor(ms / 1000));
    return s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, '0')}s`;
  }

  function hydrateCloudCard(card, job) {
    const waiting = !!job.waiting;
    const expired = !!job.expired;
    const elapsed = waiting ? formatElapsed(Date.now() - (job.startedAt || Date.now())) : '';
    const note = waiting
      ? 'Keep this tab open â€” the new dossier opens automatically the moment the scan is published (usually 1â€“2 minutes).'
      : expired
        ? 'The workflow is taking longer than usual. The dossier will land in Radar and on the Command Center when it finishes.'
        : 'Tap the button and press <b>Create</b> on GitHub; the result is published here automatically.';
    card.innerHTML = `
      <div class="scanner-card" aria-live="polite">
        <div class="scan-top">
          <span class="scan-stage">${expired ? 'Still building â€” check Radar shortly' : waiting ? 'Cloud scan running on GitHub Actions' : 'Cloud scan Â· one tap on GitHub'}</span>
          <span class="scan-pct">${waiting ? esc(elapsed) : 'GitHub'}</span>
        </div>
        <div class="scan-track"><i style="width:${waiting ? '62%' : expired ? '100%' : '14%'}"></i></div>
        <p class="scan-note" style="margin-top:12px;max-width:76ch">This public dashboard is a static GitHub Pages mirror, so live scans run in <span class="mono">GitHub Actions</span>. ${note}</p>
        <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:14px;position:relative;z-index:1">
          <a class="btn btn-chrome" href="${esc(cloudIssueUrl(job.query || ''))}" target="_blank" rel="noopener" data-action="cloud-issue">${waiting ? 'Re-open GitHub issue' : 'Open GitHub to run scan'} ${ICON.external}</a>
          ${waiting
            ? '<button class="btn btn-ghost" type="button" data-action="cloud-cancel">Stop waiting</button>'
            : '<button class="btn btn-ghost" type="button" data-action="cloud-wait">I created it â€” wait for result</button>'}
        </div>
        <p class="scan-note" style="margin-top:12px">Query: <span class="mono">${esc(job.query || '')}</span> Â· Sign in to GitHub as the repository owner to submit the scan issue. Free, no API keys, no LLM tokens.</p>
      </div>`;
  }

  function stopCloudWait() {
    const job = state.activeJob;
    if (job && job.timer) clearTimeout(job.timer);
  }

  function startCloudScan(query) {
    const q = String(query || '').trim();
    if (!q) {
      toast('Paste a YouTube URL, @handle or channel name first.');
      const input = $('#scanInput');
      if (input) input.focus();
      return;
    }
    if (q.length > 240) {
      toast('Keep the query under 240 characters (use a video URL or @handle).');
      return;
    }
    stopCloudWait();
    fetchStaticJson('data/index.json')
      .then((idx) => (idx.analyses || []).map((a) => a.id))
      .catch(() => null)
      .then((ids) => {
        state.activeJob = {
          query: q,
          status: 'cloud',
          waiting: false,
          expired: false,
          startedAt: Date.now(),
          beforeIds: ids,
          timer: null,
        };
        hydrateScanCard();
      });
  }

  function beginCloudWait() {
    const job = state.activeJob;
    if (!job || job.status !== 'cloud' || job.waiting) return;
    job.waiting = true;
    job.expired = false;
    job.startedAt = Date.now();
    hydrateScanCard();
    pollCloudJob();
  }

  async function pollCloudJob() {
    const job = state.activeJob;
    if (!job || job.status !== 'cloud' || !job.waiting) return;
    try {
      const idx = await fetchStaticJson('data/index.json');
      const items = idx.analyses || [];
      const before = job.beforeIds;
      const fresh = items.find((a) => (Array.isArray(before)
        ? !before.includes(a.id)
        : ((parseDate(a.created_at) || 0) >= job.startedAt - 120000)));
      if (fresh) {
        stopCloudWait();
        state.activeJob = null;
        if (parseHash().route === 'command') hydrateScanCard();
        toast('Cloud scan complete â€” dossier ready.');
        location.hash = `#/analysis/${fresh.id}`;
        return;
      }
    } catch (e) { /* transient network issue â€” keep waiting */ }
    const current = state.activeJob;
    if (current !== job || !job.waiting) return;
    if (Date.now() - job.startedAt > 360000) {
      job.waiting = false;
      job.expired = true;
      hydrateScanCard();
      toast('Still running â€” the dossier will appear in Radar when ready.');
      return;
    }
    if (parseHash().route === 'command') hydrateScanCard();
    job.timer = setTimeout(pollCloudJob, 5000);
  }

  function startScan(query) {
    if (state.static) { startCloudScan(query); return; }
    if (state.jobBusy) return;
    const q = String(query || '').trim();
    if (!q) {
      toast('Paste a YouTube URL, @handle or channel name first.');
      const input = $('#scanInput');
      if (input) input.focus();
      return;
    }
    setScanBusy(true);
    state.activeJob = { query: q, status: 'queued', stage: 'Queued', progress: 1 };
    hydrateScanCard();
    api('/api/analyze', { method: 'POST', body: JSON.stringify({ query: q }) })
      .then((data) => {
        state.activeJob = { ...data.job, query: q };
        hydrateScanCard();
        pollJob(data.job.id);
      })
      .catch((err) => {
        state.activeJob = { query: q, status: 'error', stage: 'Failed', progress: 0, error: err.message };
        setScanBusy(false);
        hydrateScanCard();
      });
  }

  function pollJob(jobId) {
    clearTimeout(state.pollTimer);
    state.pollTimer = setTimeout(async () => {
      if (!state.activeJob) return;
      try {
        const data = await api(`/api/jobs/${encodeURIComponent(jobId)}`);
        const job = data.job;
        if (!state.activeJob) return;
        state.activeJob = { ...state.activeJob, ...job };
        if (job.status === 'done' && job.analysis_id) {
          clearTimeout(state.pollTimer);
          state.activeJob = null;
          state.jobBusy = false;
          if (parseHash().route === 'command') hydrateScanCard();
          setScanBusy(false);
          toast('Scan complete â€” dossier ready.');
          location.hash = `#/analysis/${job.analysis_id}`;
          return;
        }
        if (job.status === 'error') {
          setScanBusy(false);
          hydrateScanCard();
          return;
        }
        hydrateScanCard();
        pollJob(jobId);
      } catch (err) {
        if (!state.activeJob) return;
        state.activeJob = { ...state.activeJob, status: 'error', stage: 'Failed', error: err.message };
        setScanBusy(false);
        hydrateScanCard();
      }
    }, 650);
  }

  // ====================================================================================
  // RADAR
  // ====================================================================================
  async function viewRadar(seq, view) {
    setCrumbs('Radar');
    view.innerHTML = `
      <div class="page-head">
        <div>
          <span class="eyebrow">Radar Â· library</span>
          <h1>Every scan, <span class="chrome-text">on the record.</span></h1>
          <p>The full audit trail of demand calls. Filter by verdict, search by channel or concept, open any dossier, export Markdown for your team.</p>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <button class="btn btn-ghost" type="button" data-action="radar-refresh">${ICON.refresh} Refresh</button>
          <a class="btn btn-chrome" href="#/command">New scan ${ICON.arrow}</a>
        </div>
      </div>
      <div class="toolbar">
        <label class="search-box">${ICON.search}
          <input id="radarSearch" type="search" placeholder="Search channel, focal title or inputâ€¦" aria-label="Search analyses" value="${esc(state.radarQuery)}">
        </label>
        <div class="filter-tabs" id="radarTabs" role="tablist" aria-label="Filter by verdict">
          ${['ALL', 'GO', 'WATCH', 'NO-GO'].map((f) => `<button type="button" class="filter-tab ${state.radarFilter === f ? 'active' : ''}" data-filter="${f}" role="tab" aria-selected="${state.radarFilter === f}">${f === 'ALL' ? 'All' : f}</button>`).join('')}
        </div>
      </div>
      <div id="radarList"><div class="boot"><div class="boot-ring"></div><p>Loading libraryâ€¦</p></div></div>`;

    $('#radarSearch').addEventListener('input', (e) => {
      state.radarQuery = e.target.value;
      renderRadarList();
    });
    $('#radarTabs').addEventListener('click', (e) => {
      const btn = e.target.closest('[data-filter]');
      if (!btn) return;
      state.radarFilter = btn.dataset.filter;
      $$('#radarTabs .filter-tab').forEach((t) => {
        const on = t.dataset.filter === state.radarFilter;
        t.classList.toggle('active', on);
        t.setAttribute('aria-selected', String(on));
      });
      renderRadarList();
    });

    try {
      const data = await api('/api/analyses?limit=500');
      if (seq !== state.renderSeq) return;
      state.radarItems = data.analyses || [];
      renderRadarList();
    } catch (err) {
      if (seq !== state.renderSeq) return;
      $('#radarList').innerHTML = errorState(err.message);
    }
  }

  function renderRadarList() {
    const wrap = $('#radarList');
    if (!wrap) return;
    const q = state.radarQuery.trim().toLowerCase();
    const items = state.radarItems.filter((a) => {
      const filterCode = a.verdict || a.code || '';
      if (state.radarFilter !== 'ALL' && filterCode !== state.radarFilter) return false;
      if (!q) return true;
      return `${a.channel_title || ''} ${a.focal_title || ''} ${a.input_query || ''} ${a.id || ''}`.toLowerCase().includes(q);
    });
    if (!state.radarItems.length) {
      wrap.innerHTML = `
        <div class="panel"><div class="empty">
          <div class="empty-mark">${ICON.spark}</div>
          <h3>Radar is empty</h3>
          <p>Run your first scan and the dossier will be recorded here automatically.</p>
          <a class="btn btn-chrome btn-sm" href="#/command">Run a scan ${ICON.arrow}</a>
        </div></div>`;
      return;
    }
    if (!items.length) {
      wrap.innerHTML = `
        <div class="panel"><div class="empty">
          <div class="empty-mark">${ICON.search}</div>
          <h3>No dossiers match this filter</h3>
          <p>Try a different verdict tab or clear the search.</p>
        </div></div>`;
      return;
    }
    wrap.innerHTML = `
      <section class="panel rise">
        <div class="table-wrap">
          <table class="table">
            <thead><tr>
              <th>Verdict</th><th>Channel / focal video</th><th>Demand</th><th>Opportunity</th><th>Confidence</th><th>Saved</th><th></th>
            </tr></thead>
            <tbody>
              ${items.map((a) => {
                const code = a.verdict || a.code || '';
                const tone = vTone(code);
                return `<tr>
                  <td>${verdictBadge(code)}</td>
                  <td class="title-cell">
                    <a href="#/analysis/${esc(a.id)}">${esc(a.focal_title || 'Untitled focal video')}</a>
                    <div class="sub">${esc(a.channel_title || 'Unknown channel')} Â· <span class="mono">${esc(a.id)}</span></div>
                  </td>
                  <td><div class="score-cell"><b>${a.demand_score ?? 'â€”'}</b>${bar(a.demand_score, tone)}</div></td>
                  <td><div class="score-cell"><b>${a.opportunity_score ?? 'â€”'}</b>${bar(a.opportunity_score, '')}</div></td>
                  <td><div class="score-cell"><b>${a.confidence_score ?? 'â€”'}</b>${bar(a.confidence_score, '')}</div></td>
                  <td class="num" style="color:var(--ink-3)">${esc(timeAgo(a.created_at))}</td>
                  <td>
                    <div class="row-actions">
                      <a class="icon-btn" href="${reportHref(a.id, true)}"${reportLinkAttrs(true)} title="Download Markdown report" aria-label="Download Markdown report">${ICON.download}</a>
                      ${state.static ? '' : `<button class="icon-btn" type="button" data-action="delete-analysis" data-id="${esc(a.id)}" title="Delete dossier" aria-label="Delete dossier">${ICON.trash}</button>`}
                    </div>
                  </td>
                </tr>`;
              }).join('')}
            </tbody>
          </table>
        </div>
      </section>
      <p class="dim" style="margin:14px 4px 0;font-size:12px">Showing ${items.length} of ${state.radarItems.length} dossier${state.radarItems.length === 1 ? '' : 's'}.</p>`;
    animateVisuals(wrap);
  }

  async function deleteAnalysis(id) {
    if (state.static) { toast('Deleting is disabled in the public cloud mirror.'); return; }
    const ok = await confirmDialog({
      title: 'Delete this dossier?',
      message: `Dossier ${id} and its saved analysis will be removed from the local database. This cannot be undone.`,
      confirmText: 'Delete dossier',
      danger: true,
    });
    if (!ok) return;
    try {
      await api(`/api/analyses/${encodeURIComponent(id)}`, { method: 'DELETE' });
      toast('Dossier deleted.');
      const { route } = parseHash();
      if (route === 'analysis') {
        location.hash = '#/radar';
      } else if (route === 'radar') {
        const data = await api('/api/analyses?limit=500');
        state.radarItems = data.analyses || [];
        renderRadarList();
      }
    } catch (err) {
      toast(err.message);
    }
  }

  // ====================================================================================
  // ANALYSIS DOSSIER
  // ====================================================================================
  async function viewAnalysis(seq, view, id) {
    setCrumbs('Dossier');
    view.innerHTML = `<div class="boot"><div class="boot-ring"></div><p>Opening dossierâ€¦</p></div>`;
    let data;
    try {
      data = await api(`/api/analyses/${encodeURIComponent(id)}`);
    } catch (err) {
      if (seq !== state.renderSeq) return;
      view.innerHTML = errorState(err.message);
      return;
    }
    if (seq !== state.renderSeq) return;
    const a = data.analysis;
    state.currentAnalysis = a;
    setCrumbs(`${a.channel?.title || 'Dossier'} Â· ${a.id}`);
    view.innerHTML = renderAnalysis(a);
    animateVisuals(view);
  }

  function renderAnalysis(a) {
    const v = a.verdict || {};
    const ch = a.channel || {};
    const st = ch.stats || {};
    const focal = a.focal || {};
    const comp = a.competitors || {};
    const bp = a.blueprint || {};
    const scores = a.scores || {};
    const tone = vTone(v.code);
    const out = [];

    // ---- top bar
    out.push(`
      <div class="analysis-top">
        <a class="back-link" href="#/radar">${ICON.back} Radar</a>
        <div class="analysis-actions">
          <button class="btn btn-ghost btn-sm" type="button" data-action="copy-brief" data-id="${esc(a.id)}">${ICON.copy} Copy brief</button>
          <a class="btn btn-ghost btn-sm" href="${reportHref(a.id, true)}"${reportLinkAttrs(true)}>${ICON.download} Markdown</a>
          <a class="btn btn-ghost btn-sm" href="${reportHref(a.id, false)}" target="_blank" rel="noopener">View report</a>
          <button class="btn btn-ghost btn-sm" type="button" data-action="raw-json" data-id="${esc(a.id)}">Raw JSON</button>
        </div>
      </div>`);

    // ---- verdict hero
    const heroTone = vClass(v.code);
    const velocity = focal.views_per_day != null ? `${fmtCount(focal.views_per_day)} views/day` : null;
    out.push(`
      <section class="verdict-hero is-${heroTone}">
        <div class="verdict-main">
          <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
            ${verdictBadge(v.code, true)}
            <span class="mono" style="font-size:11px;letter-spacing:.1em;color:var(--ink-3)">${esc(a.id)} Â· ${esc(fmtDate(a.created_at))}</span>
          </div>
          <h1>${esc(v.headline || v.code)}</h1>
          <p class="verdict-summary">${esc(v.summary || '')}</p>
          <div class="verdict-action"><span>Action</span> ${esc(v.action || 'â€”')}</div>
        </div>
        <div class="gauges">
          ${gauge(v.demand_score, 'Demand')}
          ${gauge(v.opportunity_score, 'Opportunity')}
          ${gauge(v.confidence_score, 'Confidence')}
        </div>
      </section>`);

    // ---- focal strip
    out.push(`
      <div class="focal-strip">
        <div class="focal-cell">
          <div class="k">Channel</div>
          <div class="v"><a href="${safeUrl(ch.url)}" target="_blank" rel="noopener">${esc(ch.title || 'Unknown')}</a></div>
          <div class="s">${esc(ch.handle || '')} Â· ${esc(fmtCount(ch.subscribers))} subscribers</div>
        </div>
        <div class="focal-cell">
          <div class="k">Focal ${focal.is_short ? 'Short' : 'video'}</div>
          <div class="v"><a href="${safeUrl(focal.url)}" target="_blank" rel="noopener">${esc(focal.title || 'â€”')}</a></div>
          <div class="s">${esc(focal.format === 'short' ? 'Vertical / Short' : 'Long-form horizontal')} Â· ${esc(focal.duration_text || fmtDuration(focal.duration_sec))}</div>
        </div>
        <div class="focal-cell">
          <div class="k">Traction</div>
          <div class="v">${esc(fmtCount(focal.views))} views</div>
          <div class="s">${esc(focal.age_text || fmtAge(focal.age_days))}${velocity ? ` Â· ${esc(velocity)}` : ''}</div>
        </div>
        <div class="focal-cell">
          <div class="k">Outlier vs peers</div>
          <div class="v">${focal.outlier_multiple != null ? `${Number(focal.outlier_multiple).toFixed(2)}Ã—` : 'â€”'}</div>
          <div class="s">${focal.outlier_basis === 'velocity' ? 'vs peer views/day pace' : focal.outlier_multiple != null ? 'cumulative views' : 'baseline unavailable'}</div>
        </div>
      </div>`);

    // ---- left column
    const left = [];

    // 01 reasons
    const reasons = v.reasons || [];
    left.push(`
      <section class="card">
        <div class="card-head"><h3><span class="idx">01</span>Why this verdict</h3><span class="tag tag-silver">${reasons.length} signals</span></div>
        <div class="card-body">
          <div class="reasons">
            ${reasons.map((r) => {
              const mark = r.kind === 'positive' ? '+' : r.kind === 'negative' ? 'âˆ’' : 'â€¢';
              return `<div class="reason ${esc(r.kind || 'neutral')}">
                <span class="reason-mark">${mark}</span>
                <div><b>${esc(r.title)}</b><p>${esc(r.detail)}</p></div>
              </div>`;
            }).join('') || '<p class="muted">No reasons were recorded.</p>'}
          </div>
        </div>
      </section>`);

    // 02 competitors
    const top = comp.top || [];
    const junk = comp.junk_near_identical_fresh || 0;
    left.push(`
      <section class="card">
        <div class="card-head"><h3><span class="idx">02</span>Competitor scan</h3><span class="tag ${comp.available === false ? 'tag-nogo' : 'tag-silver'}">${comp.available === false ? 'Search failed' : `Top ${comp.search_result_count ?? 0} results`}</span></div>
        <div class="card-body">
          ${comp.error ? `<div class="note-box" style="border-color:rgba(255,113,137,.35)"><b>Competitor search error:</b> ${esc(comp.error)}</div>` : ''}
          <div class="query-line"><span>Query</span><code>${esc(comp.search_query || 'â€”')}</code><span>Â·</span><span>${esc(comp.freshness_label || '')}</span></div>
          <div class="comp-stats">
            <div class="comp-stat"><span>Fresh + traction</span><b>${comp.fresh_traction_count ?? 0}</b><small>of ${comp.fresh_count ?? 0} fresh relevant (â‰¤${esc(comp.window_days ?? 45)}d)</small></div>
            <div class="comp-stat"><span>Fresh top-3 avg</span><b>${esc(fmtCount(comp.fresh_top3_avg_views))}</b><small>median ${esc(fmtCount(comp.fresh_median_views))} incl. tiny copies</small></div>
            <div class="comp-stat"><span>Near-identical</span><b>${comp.near_identical_fresh_traction ?? 0}</b><small>with traction Â· ${comp.near_identical_fresh ?? 0} total${junk ? ` Â· ${junk} noise` : ''}</small></div>
            <div class="comp-stat"><span>Validation score</span><b>${comp.validation_score ?? 'â€”'}</b><small>${esc(comp.validation_detail || '')}</small></div>
          </div>
          ${top.length ? `
          <div class="table-wrap">
            <table class="table">
              <thead><tr><th>Video / channel</th><th>Views</th><th>Age</th><th>Title overlap</th><th>Signal</th></tr></thead>
              <tbody>
                ${top.map((c) => {
                  const sim = Math.round((Number(c.similarity) || 0) * 100);
                  const rel = c.direct ? '<span class="tag tag-silver">Direct</span>' : c.adjacent ? '<span class="tag">Adjacent</span>' : '<span class="tag">Weak</span>';
                  const flags = [];
                  if (c.fresh) flags.push(`<span class="tag tag-go">Fresh</span>`);
                  if (c.traction) flags.push(`<span class="tag tag-silver">Traction</span>`);
                  if (c.near_identical) flags.push(`<span class="tag tag-watch">Near-identical</span>`);
                  return `<tr>
                    <td class="title-cell">
                      <a href="${safeUrl(c.url)}" target="_blank" rel="noopener">${esc(c.title)}</a>
                      <div class="sub">${esc(c.channel || 'Unknown channel')}${c.duration_text ? ` Â· ${esc(c.duration_text)}` : ''}</div>
                    </td>
                    <td class="num">${esc(fmtCount(c.views))}</td>
                    <td class="num">${esc(c.age_days != null ? fmtAge(c.age_days) : (c.is_short ? 'hidden' : 'â€”'))}</td>
                    <td><div class="sim-cell">${bar(sim, c.near_identical ? 'watch' : '')}<span>${sim}%</span></div></td>
                    <td><div style="display:flex;gap:4px;flex-wrap:wrap">${rel}${flags.join('')}</div></td>
                  </tr>`;
                }).join('')}
              </tbody>
            </table>
          </div>` : '<div class="note-box">No competitor videos matched the core concept closely enough to list.</div>'}
          ${(comp.script_reuse && comp.script_reuse.note) ? `<div class="note-box"><b>What this scan can and cannot see.</b> ${esc(comp.script_reuse.note)}</div>` : ''}
        </div>
      </section>`);

    // 03 blueprint
    const hook = bp.hook || {};
    const dur = bp.duration || {};
    const fmt = bp.format || {};
    const beats = bp.beats || [];
    left.push(`
      <section class="card">
        <div class="card-head"><h3><span class="idx">03</span>Structural blueprint</h3><span class="tag tag-silver">Originality-first</span></div>
        <div class="card-body">
          <div class="bp-summary">
            <div class="bp-cell"><span>Format class</span><b>${esc(fmt.label || 'â€”')}</b><small>${esc(fmt.aspect_ratio || '')}</small></div>
            <div class="bp-cell"><span>Suggested original runtime</span><b>${esc(dur.suggested_label || 'â€”')}</b><small>source ${esc(dur.focal_label || 'â€”')} Â· channel median ${esc(dur.channel_median_label || 'â€”')}</small></div>
            <div class="bp-cell"><span>Hook archetype</span><b>${esc(hook.primary || 'â€”')}</b><small>${esc(hook.title_signature || '')}</small></div>
          </div>
          <p class="bp-logic">${esc(hook.logic || '')}</p>
          ${(focal.patterns || hook.focal_patterns || []).length ? `<div class="pattern-tags" style="margin-bottom:16px">${(focal.patterns || hook.focal_patterns).map((p) => `<span class="tag tag-silver">${esc(p)}</span>`).join('')}</div>` : ''}
          ${dur.note ? `<p class="dim" style="margin:-6px 0 18px;font-size:12px">${esc(dur.note)}</p>` : ''}
          <div class="eyebrow" style="margin-bottom:14px">Inferred beat sheet Â· write your own script from this</div>
          <ol class="beats">
            ${beats.map((b) => `
              <li class="beat">
                <span class="beat-time">${esc(b.range)}</span>
                <span class="beat-rail"><span class="beat-dot"></span></span>
                <div class="beat-body">
                  <b>${esc(b.name)}</b>
                  <p class="beat-job">${esc(b.job)}</p>
                  <p class="beat-exec"><em>Original execution</em>${esc(b.original_execution)}</p>
                </div>
              </li>`).join('')}
          </ol>
        </div>
      </section>`);

    // 04 concepts
    const concepts = bp.concepts || [];
    left.push(`
      <section class="card">
        <div class="card-head"><h3><span class="idx">04</span>Original concept directions</h3><span class="tag tag-silver">Structure transfer only</span></div>
        <div class="card-body">
          <div class="concepts">
            ${concepts.map((c, i) => `
              <article class="concept">
                <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap">
                  <span class="concept-num">CONCEPT ${String(i + 1).padStart(2, '0')} Â· ${esc(c.archetype || '')}</span>
                  <button class="btn btn-ghost btn-sm" type="button" data-action="copy-concept" data-idx="${i}">${ICON.copy} Copy concept</button>
                </div>
                <h4>${esc(c.title)}</h4>
                <p><em>Angle</em>${esc(c.angle)}</p>
                <p><em>Why it can work</em>${esc(c.why_it_can_work)}</p>
                <p><em>Production path</em>${esc(c.production_path)}</p>
                <p class="ok"><em>Originality rule</em>${esc(c.originality_note)}</p>
              </article>`).join('') || '<p class="muted">No concepts were generated.</p>'}
          </div>
        </div>
      </section>`);

    // ---- right column
    const right = [];

    // channel snapshot
    const initial = esc((ch.title || '?').trim().charAt(0).toUpperCase() || '?');
    right.push(`
      <section class="card">
        <div class="card-head"><h3><span class="idx">A</span>Channel snapshot</h3><a class="back-link" href="${safeUrl(ch.url)}" target="_blank" rel="noopener">YouTube ${ICON.external}</a></div>
        <div class="card-body">
          <div class="channel-card">
            ${ch.avatar
              ? `<img class="channel-avatar" src="${safeUrl(ch.avatar)}" alt="" loading="lazy" onerror="this.style.display='none'">`
              : `<div class="channel-avatar channel-avatar-fallback">${initial}</div>`}
            <div style="min-width:0">
              <div class="channel-name">${esc(ch.title || 'Unknown channel')}</div>
              <div class="channel-handle">${esc(ch.handle || '')}${ch.id ? ` Â· ${esc(ch.id)}` : ''}</div>
            </div>
          </div>
          <div class="kv-grid">
            <div class="kv"><span>Subscribers</span><b>${esc(fmtCount(ch.subscribers))}</b></div>
            <div class="kv"><span>Videos on channel</span><b>${esc(fmtCount(ch.video_count))}</b></div>
            <div class="kv"><span>Long median views</span><b>${esc(fmtCount(st.median_views))}</b></div>
            <div class="kv"><span>Shorts median views</span><b>${esc(fmtCount(st.shorts_median_views))}</b></div>
            <div class="kv"><span>Momentum ratio</span><b>${st.momentum_ratio != null ? `${Number(st.momentum_ratio).toFixed(2)}Ã—` : 'â€”'}</b></div>
            <div class="kv"><span>Upload cadence</span><b>${st.median_gap_days != null ? `1 / ${Number(st.median_gap_days).toFixed(1)}d` : 'â€”'}</b></div>
          </div>
          ${st.momentum_reliable === false ? '<p class="dim" style="margin:-6px 0 12px;font-size:12px">Sample too small for a reliable momentum read â€” neutral placeholder used.</p>' : ''}
          ${ch.description ? `<p class="chan-desc">${esc(ch.description)}</p>` : ''}
          <div class="dim" style="font-size:12px">Sample: ${esc(st.long_sample ?? 0)} long-form Â· ${esc(st.short_sample ?? 0)} Shorts${st.uploads_per_week != null ? ` Â· â‰ˆ ${Number(st.uploads_per_week).toFixed(1)} uploads/week` : ''}</div>
        </div>
      </section>`);

    // focal card
    right.push(`
      <section class="card">
        <div class="card-head"><h3><span class="idx">B</span>Focal video</h3><a class="back-link" href="${safeUrl(focal.url)}" target="_blank" rel="noopener">Watch ${ICON.external}</a></div>
        <div class="card-body">
          <div class="focal-card">
            <a class="focal-thumb" href="${safeUrl(focal.url)}" target="_blank" rel="noopener">
              ${focal.thumbnail ? `<img src="${safeUrl(focal.thumbnail)}" alt="" loading="lazy" onerror="this.style.display='none'">` : ''}
              ${focal.duration_text ? `<span class="dur">${esc(focal.duration_text)}</span>` : ''}
              <span class="fmt tag ${focal.is_short ? 'tag-watch' : 'tag-silver'}">${focal.is_short ? 'Short' : 'Long'}</span>
            </a>
            <div style="min-width:0">
              <div class="focal-title"><a href="${safeUrl(focal.url)}" target="_blank" rel="noopener">${esc(focal.title || 'â€”')}</a></div>
              <div class="focal-sub">${esc(focal.age_text || fmtAge(focal.age_days))} Â· ${esc(focal.duration_text || fmtDuration(focal.duration_sec))}</div>
              <div class="focal-metrics">
                <span class="tag tag-silver">${esc(fmtCount(focal.views))} views</span>
                ${focal.outlier_multiple != null ? `<span class="tag tag-silver">${Number(focal.outlier_multiple).toFixed(2)}Ã— ${focal.outlier_basis === 'velocity' ? 'peer pace' : 'peer median'}</span>` : ''}
                ${focal.percentile != null ? `<span class="tag">P${Math.round(focal.percentile)} views</span>` : ''}
                ${focal.views_per_day != null ? `<span class="tag">${esc(fmtCount(focal.views_per_day))} views/day</span>` : ''}
              </div>
            </div>
          </div>
          <p class="focal-note">${esc(focal.selection_reason || '')}</p>
        </div>
      </section>`);

    // score breakdown
    const blocks = [
      { key: 'demand', title: 'Demand', color: '#f1f3f8' },
      { key: 'opportunity', title: 'Opportunity', color: '#b3c1e0' },
      { key: 'confidence', title: 'Confidence', color: '#8d96a8' },
    ];
    right.push(`
      <section class="card">
        <div class="card-head"><h3><span class="idx">C</span>Score breakdown</h3><span class="tag">Fully transparent</span></div>
        <div class="card-body">
          ${blocks.map((b) => {
            const sec = scores[b.key] || {};
            return `<div class="score-block">
              <div class="score-block-head"><h4>${b.title}${sec.level ? ` Â· ${esc(sec.level)}` : ''}</h4>${bar(sec.score, b.key === 'demand' ? tone : '', true)}<span class="pts">${sec.score ?? 'â€”'}<small>/100</small></span></div>
              ${(sec.components || []).map((c) => `
                <div class="comp">
                  <span class="cl">${esc(c.label)}<em>${Math.round((c.weight || 0) * 100)}%</em></span>
                  <span class="cs">${c.score}</span>
                  <span class="cd">${esc(c.detail)}</span>
                  <span class="comp-bar">${bar(c.score, '', true)}</span>
                </div>`).join('')}
            </div>`;
          }).join('')}
        </div>
      </section>`);

    // next moves + risks
    right.push(`
      <section class="card">
        <div class="card-head"><h3><span class="idx">D</span>Next moves</h3></div>
        <div class="card-body">
          <ol class="next-list">${(v.next_actions || []).map((n) => `<li>${esc(n)}</li>`).join('')}</ol>
          ${(v.risk_flags || []).length ? `
            <div class="eyebrow" style="margin:20px 0 10px">Risk flags</div>
            <ul class="risk-list">${v.risk_flags.map((r) => `<li>${esc(r)}</li>`).join('')}</ul>` : ''}
        </div>
      </section>`);

    // guardrails
    const guardrails = bp.rights_guardrails || [];
    right.push(`
      <section class="card">
        <div class="card-head"><h3><span class="idx">E</span>Guardrails &amp; visual language</h3></div>
        <div class="card-body">
          ${(bp.visual_language || []).length ? `<div class="pattern-tags" style="margin:0 0 10px">${bp.visual_language.map((x) => `<span class="tag">${esc(x)}</span>`).join('')}</div>` : ''}
          ${bp.visual_language_note ? `<p class="dim" style="margin:0 0 14px;font-size:12px;line-height:1.55">${esc(bp.visual_language_note)}</p>` : ''}
          <ul class="guardrails">${guardrails.map((g) => `<li><span>${esc(g)}</span></li>`).join('')}</ul>
        </div>
      </section>`);

    // recent uploads
    const vids = (a.videos || []).slice(0, 14);
    if (vids.length) {
      right.push(`
        <section class="card">
          <div class="card-head"><h3><span class="idx">F</span>Recent uploads sampled</h3><span class="tag">${vids.length}</span></div>
          <div class="card-body">
            <div class="vid-list">
              ${vids.map((vid, i) => `
                <a class="vid-row ${vid.is_focal ? 'is-focal' : ''}" href="${safeUrl(vid.url)}" target="_blank" rel="noopener" title="${esc(vid.title)}">
                  <span class="rank">${String(i + 1).padStart(2, '0')}</span>
                  <span class="vt">${esc(vid.title)}</span>
                  <span class="vm">${esc(fmtCount(vid.views))}${vid.age_days != null ? ` Â· ${esc(fmtAge(vid.age_days))}` : ''}${vid.duration_text ? ` Â· ${esc(vid.duration_text)}` : ''}</span>
                </a>`).join('')}
            </div>
          </div>
        </section>`);
    }

    // method & limitations
    const meth = a.methodology || {};
    const meta = a.meta || {};
    right.push(`
      <section class="card">
        <div class="card-head"><h3><span class="idx">G</span>Method &amp; limits</h3><span class="tag">${esc(String(meta.methodology || '').split(' ')[0] || 'metadata')}</span></div>
        <div class="card-body">
          <div class="dim" style="font-size:12px;line-height:1.6;margin-bottom:12px">
            ${esc(meta.scoring || '')}<br>
            Scan took ${meth.scan_duration_ms != null ? `${(meth.scan_duration_ms / 1000).toFixed(1)}s` : 'â€”'} Â· generated ${esc(fmtDate(meta.generated_at || a.created_at))}.
          </div>
          <ul class="limits">${(meth.limitations || []).map((l) => `<li>${esc(l)}</li>`).join('')}</ul>
          <details style="margin-top:14px">
            <summary style="cursor:pointer;font-family:var(--mono);font-size:10px;letter-spacing:.14em;text-transform:uppercase;color:var(--ink-3)">Sources &amp; inputs</summary>
            <ul class="limits" style="margin-top:10px">${(meth.sources || []).map((s) => `<li>${esc(s)}</li>`).join('')}</ul>
            ${a.input?.query ? `<p class="dim" style="margin:10px 0 0;font-size:12px">Input: <span class="mono">${esc(a.input.query)}</span> â†’ ${esc(a.input.resolved_type || '')} ${esc(a.input.resolved_url || '')}</p>` : ''}
          </details>
        </div>
      </section>`);

    out.push(`
      <div class="report-grid">
        <div class="col">${left.join('')}</div>
        <div class="col">${right.join('')}</div>
      </div>`);

    return out.join('');
  }

  function buildBrief(a, conceptIdx = null) {
    const v = a.verdict || {};
    const bp = a.blueprint || {};
    const ch = a.channel || {};
    const focal = a.focal || {};
    const lines = [];
    lines.push(`OBSIDIAN BRIEF â€” ${ch.title || 'Unknown channel'} â€” ${v.code || ''}`);
    lines.push(`Headline: ${v.headline || ''}`);
    lines.push(`Scores: Demand ${v.demand_score}/100 Â· Opportunity ${v.opportunity_score}/100 Â· Confidence ${v.confidence_score}/100`);
    lines.push(`Focal: ${focal.title || ''} (${fmtCount(focal.views)} views, ${focal.age_text || fmtAge(focal.age_days)}, ${focal.duration_text || fmtDuration(focal.duration_sec)})`);
    lines.push(`Format: ${bp.format?.label || ''} Â· Suggested runtime: ${bp.duration?.suggested_label || ''} Â· Archetype: ${bp.hook?.primary || ''}`);
    lines.push('');
    const concepts = bp.concepts || [];
    if (conceptIdx != null && concepts[conceptIdx]) {
      const c = concepts[conceptIdx];
      lines.push(`ORIGINAL CONCEPT: ${c.title}`);
      lines.push(`Angle: ${c.angle}`);
      lines.push(`Why it can work: ${c.why_it_can_work}`);
      lines.push(`Production path: ${c.production_path}`);
      lines.push(`Originality rule: ${c.originality_note}`);
    } else if (concepts[0]) {
      const c = concepts[0];
      lines.push(`TAKEAWAY: ${v.action || ''}`);
      lines.push(`TOP CONCEPT: ${c.title} â€” ${c.angle}`);
      lines.push(`WHY: ${c.why_it_can_work}`);
      lines.push(`PRODUCTION PATH: ${c.production_path}`);
      lines.push('');
      lines.push('BEAT SHEET (write an original script):');
      (bp.beats || []).forEach((b) => lines.push(`- ${b.range} ${b.name}: ${b.job} | Original: ${b.original_execution}`));
    }
    lines.push('');
    lines.push('GUARDRAILS:');
    (bp.rights_guardrails || []).forEach((g) => lines.push(`- ${g}`));
    return lines.join('\n');
  }

  // ====================================================================================
  // FORGE (stage 2 â€” honest status)
  // ====================================================================================
  const LADDER = [
    { n: '01', name: 'Scout', desc: 'Public channel + upload collector', status: 'online' },
    { n: '02', name: 'Analyst', desc: 'Demand, competitor, opportunity scoring', status: 'online' },
    { n: '03', name: 'Blueprint', desc: 'Structural DNA + original concepts', status: 'online' },
    { n: '04', name: 'Writer', desc: 'Script, fact-check, originality gate', status: 'next' },
    { n: '05', name: 'Forge', desc: 'Voice, visuals, captions, motion, render', status: 'next' },
    { n: '06', name: 'Publisher', desc: 'OAuth upload, scheduling, auto-publish', status: 'locked' },
    { n: '07', name: 'Learning', desc: 'Analytics feedback loop', status: 'locked' },
  ];

  function ladderHtml() {
    return `<div class="ladder">${LADDER.map((s) => `
      <div class="ladder-step ${s.status === 'online' ? 'online' : s.status === 'next' ? 'next' : ''}">
        <span class="n">${s.n} Â· ${s.status === 'online' ? 'ONLINE' : s.status === 'next' ? 'NEXT BUILD' : 'LOCKED'}</span>
        <b>${esc(s.name)}</b>
        <span>${esc(s.desc)}</span>
      </div>`).join('')}</div>`;
  }

  async function viewForge(seq, view) {
    setCrumbs('Forge');
    view.innerHTML = `
      <div class="page-head">
        <div>
          <span class="eyebrow">Studio Â· Forge Â· Stage 2</span>
          <h1>From approved blueprint<br><span class="chrome-text">to finished original.</span></h1>
          <p>Writer, voice, visuals, captions, motion graphics, QA and rendering. This is the next module in the build order â€” it is not installed in this version yet.</p>
        </div>
      </div>
      <div class="lock-banner">${ICON.lock}<span><b>Honest status:</b> Forge is not available yet. Nothing on this page is simulated or faked â€” below is exactly what will plug into the three online modules.</span></div>
      ${ladderHtml()}
      <div class="grid grid-2" style="margin-top:20px">
        <section class="panel panel-pad">
          <span class="eyebrow">Inside the build</span>
          <h2 style="margin:8px 0 16px;font-size:19px;letter-spacing:-.02em">What Forge will do with an approved brief</h2>
          <div class="pipeline-list">
            ${[
              ['Writer', 'Drafts a fully original script from the beat sheet. No source transcript is reused.'],
              ['Fact-check', 'Checks claims, names and numbers; flags anything unverifiable before production.'],
              ['Originality gate', 'Scores the new script and title against the source and competitor titles for lexical and structural overlap.'],
              ['Voice', 'Local TTS or your chosen voice provider â€” narration timed to the beat map.'],
              ['Visuals', 'Branded motion graphics, generated images/clips and your own footage â€” never third-party clips.'],
              ['Captions & motion', 'Word-timed captions, kinetic titles and transitions rendered through HyperFrames + FFmpeg.'],
              ['QA & render', 'Frame checks, audio loudness, caption-safe layout and vertical/horizontal export.'],
            ].map(([n, d], i) => `<div class="pipe-row"><span class="pipe-num">${String(i + 1).padStart(2, '0')}</span><div><div class="pipe-name">${esc(n)}</div><div class="pipe-desc">${esc(d)}</div></div><span class="tag tag-silver">Next build</span></div>`).join('')}
          </div>
        </section>
        <div class="col">
          <section class="panel panel-pad">
            <span class="eyebrow">Inputs required</span>
            <h2 style="margin:8px 0 14px;font-size:19px;letter-spacing:-.02em">What I need from you to build Forge</h2>
            <ul class="check-list">
              <li>Your channel URL and niche focus (the analyser works on any public channel today).</li>
              <li>Target format: Shorts (35â€“60s) or long-form, plus preferred language.</li>
              <li>Voice direction: local system TTS or a provider key you own.</li>
              <li>Optional: Arena API key for higher-level research and fact-check prompts.</li>
              <li>Approval rule: every script and final cut waits for your GO before upload.</li>
            </ul>
          </section>
          <section class="panel panel-pad">
            <span class="eyebrow">Meanwhile</span>
            <h2 style="margin:8px 0 10px;font-size:19px;letter-spacing:-.02em">Pick a dossier to feed the queue</h2>
            <p class="muted" style="margin:0 0 14px;font-size:13.5px">Open any dossier, choose one of its original concepts and copy the concept brief. When Forge ships, that brief becomes the writer's input.</p>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <a class="btn btn-chrome btn-sm" href="#/radar">Browse Radar ${ICON.arrow}</a>
              <a class="btn btn-ghost btn-sm" href="#/command">Run a new scan</a>
            </div>
          </section>
        </div>
      </div>`;
  }

  // ====================================================================================
  // CALENDAR (locked)
  // ====================================================================================
  async function viewCalendar(seq, view) {
    setCrumbs('Calendar');
    view.innerHTML = `
      <div class="page-head">
        <div>
          <span class="eyebrow">Studio Â· Calendar Â· Locked</span>
          <h1>Publish when your audience<br><span class="chrome-text">is actually awake.</span></h1>
          <p>Schedules generated from your own channel's analytics â€” not generic internet advice. Unlocks with the Publisher module and YouTube OAuth.</p>
        </div>
      </div>
      <div class="lock-banner">${ICON.lock}<span><b>Locked.</b> No schedule is shown because no channel analytics are connected. OBSIDIAN will not invent posting times.</span></div>
      ${ladderHtml()}
      <div class="grid grid-2" style="margin-top:20px">
        <section class="panel panel-pad">
          <span class="eyebrow">What unlocks here</span>
          <h2 style="margin:8px 0 14px;font-size:19px;letter-spacing:-.02em">The posting cockpit</h2>
          <ul class="check-list">
            <li>Best-time slots computed from your real audience activity and upload history.</li>
            <li>Queue of approved original cuts with status: draft â†’ approved â†’ scheduled â†’ published.</li>
            <li>One-click and scheduled publishing of Shorts and long-form via the official YouTube Data API.</li>
            <li>Upload reminders and conflict detection so two formats never cannibalise each other.</li>
            <li>Private-first uploads until you flip the visibility switch.</li>
          </ul>
        </section>
        <section class="panel panel-pad" id="calendarPrereq">
          <span class="eyebrow">Prerequisites</span>
          <h2 style="margin:8px 0 14px;font-size:19px;letter-spacing:-.02em">What has to be true first</h2>
          <ul class="check-list" id="calChecks">
            <li>Publisher module installed (status: not yet built).</li>
            <li>Google Cloud project with YouTube Data API v3 enabled.</li>
            <li>OAuth client ID + secret stored in this machine's <span class="mono">.env</span>.</li>
            <li>One-time browser consent from the channel owner.</li>
            <li>At least one dossier with a GO or approved WATCH concept.</li>
          </ul>
        </section>
      </div>`;
    const data = await refreshIntegrations();
    if (seq !== state.renderSeq || !data) return;
    const oauth = (data.integrations || {}).youtube_oauth || {};
    const box = $('#calendarPrereq');
    if (box) {
      const note = document.createElement('div');
      note.className = 'note-box';
      note.style.marginTop = '16px';
      note.innerHTML = `<b>OAuth status:</b> ${esc(oauth.detail || 'Not configured.')} <br>See <a href="#/vault" style="text-decoration:underline;text-underline-offset:3px">Vault â†’ Connections</a> for the full checklist.`;
      box.appendChild(note);
    }
  }

  // ====================================================================================
  // GROWTH (locked)
  // ====================================================================================
  async function viewGrowth(seq, view) {
    setCrumbs('Growth');
    view.innerHTML = `
      <div class="page-head">
        <div>
          <span class="eyebrow">Studio Â· Growth Â· Locked</span>
          <h1>Every upload makes<br><span class="chrome-text">the next call sharper.</span></h1>
          <p>The learning loop compares what you published against real retention, CTR and traffic data â€” then recalibrates demand scoring for your channel.</p>
        </div>
      </div>
      <div class="lock-banner">${ICON.lock}<span><b>Locked.</b> Needs YouTube Analytics OAuth from the channel owner. Public metadata cannot reveal retention, CTR or subscriber attribution â€” and OBSIDIAN will not pretend it can.</span></div>
      ${ladderHtml()}
      <div class="grid grid-2" style="margin-top:20px">
        <section class="panel panel-pad">
          <span class="eyebrow">What the loop will learn</span>
          <h2 style="margin:8px 0 14px;font-size:19px;letter-spacing:-.02em">Closed-loop intelligence</h2>
          <ul class="check-list">
            <li>Retention curves by hook archetype, runtime and opening beat.</li>
            <li>CTR and impression patterns by title signature and thumbnail direction.</li>
            <li>Traffic sources: browse, suggested, search, Shorts feed â€” per format.</li>
            <li>Subscriber attribution and returning-viewer lift per upload.</li>
            <li>Best posting windows and realistic cadence for your channel.</li>
            <li>Competitor freshness re-checked against your niche's live demand.</li>
          </ul>
        </section>
        <div class="col">
          <section class="panel panel-pad">
            <span class="eyebrow">Already live today</span>
            <h2 style="margin:8px 0 14px;font-size:19px;letter-spacing:-.02em">Public-signal learning that works now</h2>
            <ul class="check-list">
              <li class="done">45-day fresh competitor traction scans and saturation checks.</li>
              <li class="done">Outlier pace vs the channel's own recent peer median.</li>
              <li class="done">Structural DNA: hook archetype, runtime, beats, title signature.</li>
              <li class="done">Local history of every verdict so you can compare calls over time.</li>
            </ul>
          </section>
          <section class="panel panel-pad">
            <span class="eyebrow">Prerequisites</span>
            <ul class="check-list" style="margin-top:8px">
              <li>YouTube Analytics OAuth scope from the channel owner.</li>
              <li>Publisher module online â€” you need published originals to learn from.</li>
              <li>The Learning module itself (last in the build order).</li>
            </ul>
          </section>
        </div>
      </div>`;
  }

  // ====================================================================================
  // VAULT
  // ====================================================================================
  async function viewVault(seq, view) {
    setCrumbs('Vault');
    view.innerHTML = `
      <div class="page-head">
        <div>
          <span class="eyebrow">System Â· Vault</span>
          <h1>Local-first.<br><span class="chrome-text">Your data stays here.</span></h1>
          <p>Connections, exports, data location and the exact command-line surface of this build. Secrets are read from local environment variables and never displayed.</p>
        </div>
      </div>
      <div class="grid grid-main">
        <div class="col">
          <section class="panel panel-pad" id="vaultConnections">
            <span class="eyebrow">Connections</span>
            <h2 style="margin:8px 0 8px;font-size:19px;letter-spacing:-.02em">Integrations &amp; local tools</h2>
            <div id="vaultStaticNote"></div>
            <div id="vaultIntRows"><div class="boot" style="min-height:120px"><div class="boot-ring"></div></div></div>
          </section>
          <section class="panel panel-pad">
            <span class="eyebrow">Command line</span>
            <h2 style="margin:8px 0 14px;font-size:19px;letter-spacing:-.02em">Run OBSIDIAN without the dashboard</h2>
            <pre class="code-block"><span class="c"># from C:\\Users\\Kaushik\\obsidian</span>
<span class="p">&gt;</span> python -m obsidian analyze "@Fireship"
<span class="p">&gt;</span> python -m obsidian analyze "https://youtu.be/VIDEO_ID" --md report.md
<span class="p">&gt;</span> python -m obsidian serve --open
<span class="p">&gt;</span> python -m obsidian list
<span class="p">&gt;</span> python -m obsidian show &lt;analysis_id&gt;
<span class="p">&gt;</span> python -m obsidian report &lt;analysis_id&gt; --out report.md
<span class="p">&gt;</span> python -m obsidian export &lt;analysis_id&gt; --out analysis.json
<span class="p">&gt;</span> python -m obsidian doctor</pre>
          </section>
          <section class="panel panel-pad">
            <span class="eyebrow">Data &amp; privacy</span>
            <h2 style="margin:8px 0 12px;font-size:19px;letter-spacing:-.02em">What is stored, and where</h2>
            <ul class="check-list" id="vaultPrivacy">
              <li class="done">One SQLite file at <span class="mono">obsidian/data/obsidian.db</span> holds saved dossiers and job history.</li>
              <li class="done">Analysis is metadata-only: no third-party video, audio or transcript is downloaded.</li>
              <li class="done">The server binds to <span class="mono">127.0.0.1</span> only â€” never exposed to the network.</li>
              <li class="done">API keys live in <span class="mono">.env</span> on this machine; this UI only ever shows whether each key is present.</li>
            </ul>
          </section>
        </div>
        <div class="col">
          <section class="panel panel-pad">
            <div class="section-head" style="margin-bottom:12px">
              <div><span class="eyebrow">Library</span></div>
              <div class="head-actions"><button class="btn btn-ghost btn-sm" type="button" data-action="export-all">${ICON.download} Export all</button></div>
            </div>
            <div id="vaultLibrary"><div class="boot" style="min-height:100px"><div class="boot-ring"></div></div></div>
          </section>
          <section class="panel panel-pad">
            <span class="eyebrow">About this build</span>
            <h2 style="margin:8px 0 12px;font-size:19px;letter-spacing:-.02em">OBSIDIAN <span class="mono" id="vaultVersion">v0.1.0</span></h2>
            <ul class="method-list">
              <li><span class="k">Online</span><span>Scout (public collector) Â· Analyst (demand + competitor scoring) Â· Blueprint (structural DNA + original concepts).</span></li>
              <li><span class="k">Next</span><span>Writer Â· Forge Â· QA Â· Publisher (OAuth) Â· Learning Â· MCP server + skill packaging.</span></li>
              <li><span class="k">Boundary</span><span>OBSIDIAN helps you make original videos in proven formats. It does not copy third-party footage, audio, voice or scripts, and it never asks for your passwords.</span></li>
              <li><span class="k">Honesty</span><span>Scores are decision-support heuristics from public data. They do not guarantee views, monetisation or revenue.</span></li>
            </ul>
          </section>
        </div>
      </div>`;

    try {
      const [cfg, list] = await Promise.all([api('/api/config'), api('/api/analyses?limit=500')]);
      if (seq !== state.renderSeq) return;
      applyIntegrations(cfg);
      state.radarItems = list.analyses || [];
      if (cfg.version) { const el = $('#vaultVersion'); if (el) el.textContent = `v${cfg.version}`; }
      if (state.static) {
        const sNote = $('#vaultStaticNote');
        if (sNote) sNote.innerHTML = '<div class="note-box" style="margin-bottom:14px"><b>Public cloud mirror.</b> You are on the GitHub Pages build. The library is public and is regenerated from the repository after every cloud scan; new scans are queued by opening a GitHub issue from the Command Center.</div>';
        const priv = $('#vaultPrivacy');
        if (priv) priv.innerHTML = `
          <li class="done">Dossiers live as JSON + Markdown files in <span class="mono">docs/data/</span> of the public repository â€” anyone with the link can read them.</li>
          <li class="done">Analysis is metadata-only: no third-party video, audio or transcript is downloaded or republished.</li>
          <li class="done">Cloud scans run on GitHub Actions via GitHub Issues; no API keys, cookies or OAuth tokens are exposed to the browser.</li>
          <li class="done">The private desktop build keeps its own SQLite database at <span class="mono">data/obsidian.db</span> and binds to <span class="mono">127.0.0.1</span> only.</li>`;
      }
      const integ = cfg.integrations || {};
      const rows = $('#vaultIntRows');
      if (rows) {
        rows.innerHTML = Object.entries(integ).map(([key, item]) => {
          const connected = !!item.connected;
          const waiting = /waiting/i.test(String(item.detail || ''));
          const tag = connected ? '<span class="tag tag-go">Connected</span>' : waiting ? '<span class="tag tag-watch">Awaiting consent</span>' : '<span class="tag">Not configured</span>';
          const mark = connected ? 'ON' : waiting ? 'â€¦' : 'â€”';
          return `<div class="integration-row">
            <span class="integration-ico">${mark}</span>
            <div><b>${esc(item.label || key)}</b><p>${esc(item.detail || '')}</p></div>
            ${tag}
          </div>`;
        }).join('');
      }
      const lib = $('#vaultLibrary');
      if (lib) {
        if (!state.radarItems.length) {
          lib.innerHTML = '<p class="muted" style="margin:0;font-size:13.5px">No saved dossiers yet. <a href="#/command" style="text-decoration:underline;text-underline-offset:3px">Run your first scan.</a></p>';
        } else {
          lib.innerHTML = `<div class="vid-list">${state.radarItems.slice(0, 12).map((a) => `
            <div class="vid-row" style="grid-template-columns:52px minmax(0,1fr) auto;gap:8px">
              <span>${verdictBadge(a.verdict || a.code)}</span>
              <a class="vt" href="#/analysis/${esc(a.id)}" title="${esc(a.focal_title || '')}">${esc(a.channel_title || '')} â€” ${esc(a.focal_title || '')}</a>
              <a class="icon-btn" href="${reportHref(a.id, true)}"${reportLinkAttrs(true)} title="Markdown report" aria-label="Markdown report">${ICON.download}</a>
            </div>`).join('')}</div>`;
        }
      }
    } catch (err) {
      if (seq !== state.renderSeq) return;
      const rows = $('#vaultIntRows');
      if (rows) rows.innerHTML = `<p class="muted">${esc(err.message)}</p>`;
    }
  }

  async function exportAll() {
    try {
      toast('Preparing exportâ€¦');
      const list = await api('/api/analyses?limit=500');
      const items = list.analyses || [];
      if (!items.length) { toast('Nothing to export yet.'); return; }
      const full = await Promise.all(items.map((a) => api(`/api/analyses/${encodeURIComponent(a.id)}`).then((r) => r.analysis)));
      const blob = new Blob([JSON.stringify({ app: 'OBSIDIAN', exported_at: new Date().toISOString(), analyses: full }, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `obsidian-export-${new Date().toISOString().slice(0, 10)}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1500);
      toast(`Exported ${full.length} dossier${full.length === 1 ? '' : 's'}.`);
    } catch (err) {
      toast(err.message);
    }
  }

  // ====================================================================================
  // Global events
  // ====================================================================================
  document.addEventListener('click', (e) => {
    const closer = e.target.closest('[data-close-modal]');
    if (closer) { closeModal(); return; }

    const link = e.target.closest('a[data-link], .nav-item, .brand');
    if (link) closeRail();

    const el = e.target.closest('[data-action]');
    if (!el) return;
    const action = el.dataset.action;

    if (action === 'use-example') {
      const input = $('#scanInput');
      if (input) {
        input.value = el.dataset.q || '';
        input.focus();
        input.select();
      }
      return;
    }
    if (action === 'dismiss-job') {
      stopCloudWait();
      state.activeJob = null;
      state.jobBusy = false;
      setScanBusy(false);
      hydrateScanCard();
      return;
    }
    if (action === 'cloud-issue') {
      // The anchor opens GitHub in a new tab; start watching this tab for the result.
      const job = state.activeJob;
      if (job && job.status === 'cloud' && !job.waiting) setTimeout(beginCloudWait, 60);
      return;
    }
    if (action === 'cloud-wait') {
      beginCloudWait();
      return;
    }
    if (action === 'cloud-cancel') {
      stopCloudWait();
      state.activeJob = null;
      hydrateScanCard();
      return;
    }
    if (action === 'radar-refresh') {
      renderRoute();
      return;
    }
    if (action === 'delete-analysis') {
      deleteAnalysis(el.dataset.id);
      return;
    }
    if (action === 'copy-brief') {
      if (state.currentAnalysis) copyText(buildBrief(state.currentAnalysis), 'Brief copied â€” paste it into your notes or writer.');
      return;
    }
    if (action === 'copy-concept') {
      if (state.currentAnalysis) {
        copyText(buildBrief(state.currentAnalysis, Number(el.dataset.idx)), 'Concept brief copied to clipboard.');
      }
      return;
    }
    if (action === 'raw-json') {
      if (state.currentAnalysis) {
        openModal(`Raw dossier Â· ${state.currentAnalysis.id}`, `<pre>${esc(JSON.stringify(state.currentAnalysis, null, 2))}</pre>`);
      }
      return;
    }
    if (action === 'export-all') {
      exportAll();
      return;
    }
  });

  document.addEventListener('submit', (e) => {
    if (e.target && e.target.id === 'scanForm') {
      e.preventDefault();
      const input = $('#scanInput');
      startScan(input ? input.value : '');
    }
  });

  $('#menuBtn').addEventListener('click', () => {
    $('#rail').classList.toggle('open');
    $('#scrim').hidden = !$('#rail').classList.contains('open');
  });
  $('#scrim').addEventListener('click', closeRail);

  $('#topScanBtn').addEventListener('click', () => {
    if (parseHash().route === 'command') {
      const input = $('#scanInput');
      if (input) { input.focus(); input.select(); }
    } else {
      location.hash = '#/command';
    }
  });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      if (!$('#modal').hidden) closeModal();
      else closeRail();
      return;
    }
    if (e.key === 'n' || e.key === 'N') {
      const t = e.target;
      if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.isContentEditable)) return;
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      e.preventDefault();
      if (parseHash().route === 'command') {
        const input = $('#scanInput');
        if (input) { input.focus(); input.select(); }
      } else {
        location.hash = '#/command';
      }
    }
  });

  window.addEventListener('hashchange', renderRoute);

  // ---- boot
  refreshIntegrations();
  renderRoute();
})();
