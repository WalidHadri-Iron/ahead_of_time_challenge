/* GridFlex app shell and Schedule page.

   Shared API for pages.js (fork B), available as window.GF once this file has run:
     GF.api(path, opts)      fetch JSON from the API; opts.body (object) is sent as JSON with
                             POST unless opts.method says otherwise. Throws Error(message)
                             using the server's {"error": "..."} when the response is not ok.
     GF.reviewer()           the reviewer name typed in the nav ('' when empty)
     GF.fmt.eur(v)           "€1,022" (no decimals), "n/a" for null
     GF.fmt.price(v)         "201.5" (1 decimal), "n/a" for null
     GF.fmt.pct(v)           "+3.2%", "n/a" for null
     GF.fmt.paris(iso, withDay)  "Sun 06 Dec 02:00" (withDay) or "02:00" in Paris time
     GF.fmt.dur(s)           "23.4 s" or "820 ms" (s in seconds)
     GF.jobColor(i)          resolved colour of job i (--job-a..--job-d)
     GF.css(name)            resolved value of a CSS variable, e.g. GF.css('--forecast')
     GF.onThemeChange(cb)    cb() runs after the theme switches (re-render charts)
     GF.toast(msg)           short notice at the bottom of the screen
     GF.openApproval(p, {onDone})  approval dialog (approval.js)
     GF.refreshBadge()       re-count pending proposals for the Review tab badge
*/
(() => {
  'use strict';
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const HOUR = 3600e3;
  const TZ = 'Europe/Paris';

  // ---------- shared helpers ----------
  async function api(path, opts = {}) {
    const init = {method: opts.method || (opts.body ? 'POST' : 'GET'), headers: {}};
    if (opts.body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(opts.body);
    }
    let res;
    try { res = await fetch(path, init); } catch (e) { throw new Error('API unreachable: ' + e.message); }
    let data = null;
    try { data = await res.json(); } catch (_) { /* empty body */ }
    if (!res.ok) throw new Error((data && data.error) || `HTTP ${res.status}`);
    return data;
  }
  const isNum = v => typeof v === 'number' && isFinite(v);
  const dtf = new Intl.DateTimeFormat('en-GB', {timeZone: TZ, weekday: 'short', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit', hour12: false});
  const tf = new Intl.DateTimeFormat('en-GB', {timeZone: TZ, hour: '2-digit', minute: '2-digit', hour12: false});
  const partsF = new Intl.DateTimeFormat('en-CA', {timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false});
  const fmt = {
    eur: v => isNum(v) ? '€' + Math.round(v).toLocaleString('en-GB') : 'n/a',
    price: v => isNum(v) ? v.toFixed(1) : 'n/a',
    pct: v => isNum(v) ? (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(1) + '%' : 'n/a',
    paris: (iso, withDay = true) => {
      if (!iso) return 'n/a';
      const d = new Date(iso);
      if (isNaN(d)) return 'n/a';
      if (!withDay) return tf.format(d);
      const p = Object.fromEntries(dtf.formatToParts(d).map(x => [x.type, x.value]));
      return `${p.weekday} ${p.day} ${p.month} ${p.hour === '24' ? '00' : p.hour}:${p.minute}`;
    },
    dur: s => !isNum(s) ? 'n/a' : s < 1 ? Math.round(s * 1000) + ' ms' : s.toFixed(1) + ' s',
  };
  // Paris wall-clock "YYYY-MM-DDTHH:MM" <-> UTC.
  function toParisLocal(iso) {
    if (!iso) return '';
    const p = Object.fromEntries(partsF.formatToParts(new Date(iso)).map(x => [x.type, x.value]));
    return `${p.year}-${p.month}-${p.day}T${p.hour === '24' ? '00' : p.hour}:${p.minute}`;
  }
  function parisLocalToUtcIso(local) {
    if (!local) return null;
    const [d, t] = local.split('T');
    const [y, m, day] = d.split('-').map(Number);
    const [hh, mm] = (t || '00:00').split(':').map(Number);
    const guess = Date.UTC(y, m - 1, day, hh, mm);
    const shown = toParisLocal(new Date(guess).toISOString());
    const [sd, st] = shown.split('T');
    const [sy, sm, sday] = sd.split('-').map(Number);
    const [sh, smin] = st.split(':').map(Number);
    const offset = Date.UTC(sy, sm - 1, sday, sh, smin) - guess;
    return new Date(guess - offset).toISOString();
  }
  const css = name => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const JOB_VARS = ['--job-a', '--job-b', '--job-c', '--job-d'];
  const jobColor = i => css(JOB_VARS[((i % 4) + 4) % 4]);
  const themeCbs = [];
  let toastTimer = null;
  function toast(msg) {
    const t = $('#toast');
    t.textContent = msg;
    t.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { t.hidden = true; }, 3200);
  }
  const reviewer = () => ($('#reviewer').value || '').trim();
  const GF = {api, reviewer, fmt, jobColor, css, onThemeChange: cb => themeCbs.push(cb), toast, esc};
  window.GF = GF;
  const icons = () => { if (window.lucide) window.lucide.createIcons(); };

  // ---------- state ----------
  const S = {
    status: null,
    market: null,
    state: null,          // session state from the API
    selectedJob: null,
    range: '72',
    asOf: null,           // null = live, else UTC ISO
    zone: 'FR',
    risk: 'Cheapest',
    busy: false,
    session: null,
    pendingReview: null,  // {job, question} from /api/replan
  };
  function newSession() {
    S.session = 's-' + Math.random().toString(36).slice(2, 10);
    try { sessionStorage.setItem('gf-session', S.session); } catch (_) {}
  }
  try { S.session = sessionStorage.getItem('gf-session'); } catch (_) {}
  if (!S.session) newSession();

  // ---------- theme ----------
  function applyTheme(theme) {
    if (theme === 'dark') document.documentElement.dataset.theme = 'dark';
    else delete document.documentElement.dataset.theme;
    $('#theme-toggle').innerHTML = `<i data-lucide="${theme === 'dark' ? 'sun' : 'moon'}"></i>`;
    icons();
  }
  $('#theme-toggle').addEventListener('click', () => {
    const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    try { localStorage.setItem('gf-theme', next); } catch (_) {}
    applyTheme(next);
    renderChart();
    themeCbs.forEach(cb => { try { cb(); } catch (e) { console.error(e); } });
  });
  applyTheme(document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light');

  // ---------- reviewer ----------
  try { $('#reviewer').value = localStorage.getItem('gf-reviewer') || ''; } catch (_) {}
  $('#reviewer').addEventListener('input', () => {
    try { localStorage.setItem('gf-reviewer', reviewer()); } catch (_) {}
    renderProposals();
  });

  // ---------- routing ----------
  const PAGES = ['schedule', 'review', 'evidence', 'zones'];
  function route() {
    const name = PAGES.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'schedule';
    $$('.tabs a').forEach(a => a.classList.toggle('on', a.dataset.page === name));
    $$('.page').forEach(p => { p.hidden = p.dataset.page !== name; });
    if (name === 'schedule') {
      if (chart) setTimeout(() => chart.resize(), 0);
      return;
    }
    const el = $('#page-' + name);
    if (window.GFPages && typeof window.GFPages.render === 'function') {
      try { window.GFPages.render(name, el); } catch (e) { el.innerHTML = `<div class="card panel error-box">${esc(e.message)}</div>`; }
    } else {
      el.innerHTML = '<div class="card panel empty">Loading…</div>';
    }
  }
  window.addEventListener('hashchange', route);

  // ---------- status bar ----------
  async function loadStatus() {
    try {
      S.status = await api('/api/status');
    } catch (e) {
      $('#sb-health').innerHTML = `<span class="dot bad">API ${esc(e.message)}</span>`;
      return;
    }
    const st = S.status;
    S.zone = st.default_zone || 'FR';
    $('#zone').innerHTML = (st.zones || []).map(z => `<option${z === S.zone ? ' selected' : ''}>${esc(z)}</option>`).join('');
    $('#sb-model').textContent = (st.model || 'n/a').replace('mistralai/', '');
    const sv = st.services || {};
    $('#sb-health').innerHTML = [['clickhouse', 'ClickHouse'], ['mistral', 'Mistral'], ['langfuse', 'Langfuse']]
      .map(([k, label]) => `<span class="dot ${sv[k] === true ? 'ok' : sv[k] === false ? 'bad' : ''}" title="${label}: ${sv[k] === true ? 'connected' : sv[k] === false ? 'unavailable' : 'unknown'}">${label}</span>`).join('');
    if (st.store && st.store !== 'clickhouse') $('#sb-health').insertAdjacentHTML('afterbegin', `<span class="dot">Store: ${esc(st.store)} (offline)</span>`);
    renderStatusBar();
  }
  function renderStatusBar() {
    const m = (S.state && S.state.market) || S.market;
    $('#sb-decision').textContent = m && m.as_of ? fmt.paris(m.as_of) : (S.asOf ? fmt.paris(S.asOf) : 'now');
    $('#sb-zone').textContent = S.zone;
    $('#sb-published').textContent = m && m.published_until ? fmt.paris(m.published_until) : 'n/a';
    if (m && m.model) $('#sb-model').textContent = m.model.replace('mistralai/', '');
    document.body.classList.toggle('replay', !!S.asOf);
    $('#chart-sub').textContent = `· ${S.zone}${S.asOf ? ' · replay' : ''}`;
  }
  function setMode(replay) {
    $('#mode-live').classList.toggle('on', !replay);
    $('#mode-replay').classList.toggle('on', replay);
    $('#mode-live').setAttribute('aria-pressed', String(!replay));
    $('#mode-replay').setAttribute('aria-pressed', String(replay));
    const input = $('#replay-at');
    input.hidden = !replay;
    if (replay) {
      const max = new Date(Date.now() - 4 * 24 * HOUR);
      input.max = toParisLocal(max.toISOString());
      if (!input.value) {
        const d = new Date(Date.now() - 7 * 24 * HOUR);
        input.value = toParisLocal(d.toISOString()).slice(0, 11) + '17:00';
      }
      S.asOf = parisLocalToUtcIso(input.value);
    } else {
      S.asOf = null;
    }
    resetSession();
  }
  $('#mode-live').addEventListener('click', () => setMode(false));
  $('#mode-replay').addEventListener('click', () => setMode(true));
  $('#replay-at').addEventListener('change', () => {
    const input = $('#replay-at');
    if (input.max && input.value > input.max) input.value = input.max;
    S.asOf = parisLocalToUtcIso(input.value);
    resetSession();
  });
  $('#zone').addEventListener('change', () => { S.zone = $('#zone').value; resetSession(); });

  function resetSession() {
    newSession();
    S.state = null;
    S.selectedJob = null;
    S.pendingReview = null;
    renderAll();
    loadMarket();
  }

  async function loadMarket() {
    const q = new URLSearchParams({zone: S.zone, hours: '72'});
    if (S.asOf) q.set('as_of', S.asOf);
    try {
      S.market = await api('/api/market?' + q);
      $('#plan-error').hidden = true;
    } catch (e) {
      S.market = null;
      showError('Prices unavailable: ' + e.message);
    }
    renderStatusBar();
    renderChart();
  }

  // ---------- presets and request ----------
  const PRESETS = [
    ['Demo: three jobs with an order and a demo slot', "Three flexible jobs in our queue must finish before Monday 09:00; the GPUs run other work meanwhile. The fine-tune takes 12 hours at 300 kW and can pause up to 3 times, the evaluation takes 4 hours at 300 kW and must run after the fine-tune, and the backup takes 2 hours at 50 kW. Keep the GPUs free during Sunday's customer demo from 14:00 to 17:00. Minimize electricity cost and prefer cleaner energy."],
    ['Single job: 12 h training by Monday', 'Run a 12-hour training job at 300 kW. It can pause up to 3 times and must finish by Monday 09:00.'],
    ['No interruption: 8 h evaluation', 'Run an 8-hour evaluation at 150 kW before Monday 18:00. It must not be interrupted once it starts.'],
    ['Idle hardware: rented GPUs', 'Run a 6-hour fine-tune at 80 kW on 8 GPUs we rent at 2.50 euros per GPU-hour. Nothing else is queued, so the GPUs sit idle while the job waits. Finish by Monday 09:00.'],
  ];
  $('#preset').insertAdjacentHTML('beforeend', PRESETS.map((p, i) => `<option value="${i}">${esc(p[0])}</option>`).join(''));
  $('#preset').addEventListener('change', () => {
    const i = $('#preset').value;
    if (i !== '') $('#request').value = PRESETS[+i][1];
  });
  $$('.seg-risk button').forEach(b => b.addEventListener('click', () => {
    S.risk = b.dataset.risk;
    $$('.seg-risk button').forEach(x => x.classList.toggle('on', x === b));
  }));
  const idleCost = () => Math.max(0, Number($('#idle').value) || 0);

  let runTimer = null;
  function setBusy(on, text) {
    S.busy = on;
    $('#running').hidden = !on;
    $('#running-text').textContent = text || 'Agents working…';
    $('#analyze').disabled = on;
    $('#send-followup').disabled = on;
    clearInterval(runTimer);
    if (on) {
      const t0 = Date.now();
      const phases = ['Orchestrator reading the request…', 'Forecast agent: prices + Timestral…', 'Scheduling agent comparing options…', 'Risk critic reviewing…', 'Drafter writing proposals…'];
      $('#running-s').textContent = '0 s';
      runTimer = setInterval(() => {
        const s = Math.round((Date.now() - t0) / 1000);
        $('#running-s').textContent = s + ' s';
        if (!text) $('#running-text').textContent = phases[Math.min(phases.length - 1, Math.floor(s / 6))];
      }, 500);
    }
  }
  function showError(msg) {
    const box = $('#plan-error');
    box.textContent = msg;
    box.hidden = !msg;
  }

  async function sendMessage(message) {
    if (!message.trim() || S.busy) return;
    showError('');
    setBusy(true);
    try {
      S.state = await api('/api/plan', {body: {session: S.session, message, zone: S.zone, as_of: S.asOf, risk: S.risk, idle_cost: idleCost()}});
      S.pendingReview = null;
      if (S.state.jobs && S.state.jobs.length && !S.state.jobs.some(j => j.name === S.selectedJob)) S.selectedJob = S.state.jobs[0].name;
    } catch (e) {
      showError('The agents could not finish: ' + e.message + '. Send the message again.');
    } finally {
      setBusy(false);
      renderAll();
    }
  }
  $('#analyze').addEventListener('click', () => sendMessage($('#request').value));
  $('#send-followup').addEventListener('click', () => {
    const v = $('#followup').value;
    $('#followup').value = '';
    sendMessage(v);
  });
  $('#followup').addEventListener('keydown', e => { if (e.key === 'Enter') $('#send-followup').click(); });

  async function refreshSession() {
    try {
      S.state = await api('/api/session/' + encodeURIComponent(S.session));
    } catch (e) { /* keep what we have */ }
    renderAll();
  }

  // ---------- left: reply and jobs ----------
  function renderReply() {
    const st = S.state;
    const card = $('#reply-card');
    if (!st || !st.chat || !st.chat.length) { card.hidden = true; return; }
    card.hidden = false;
    const turns = st.chat.filter(m => m.role === 'user').length;
    $('#reply-turns').textContent = `${turns} turn${turns === 1 ? '' : 's'}`;
    // Light markdown: escape first, then **bold**, `code` and line breaks; nothing else.
    const md = esc(st.reply || 'No reply.')
      .replace(/\*\*(.+?)\*\*/g, '<b>$1</b>')
      .replace(/`([^`]+)`/g, '<code>$1</code>')
      .replace(/^\s*[-•]\s+/gm, '• ')
      .replace(/\n/g, '<br>');
    $('#reply').innerHTML = md;
    const asks = /\?\s*$/.test((st.reply || '').trim());
    $('#followup').placeholder = asks ? 'The critic asked: reply "Yes, proceed." to draft it' : 'Reply, e.g. Yes, proceed.';
  }

  function jobField(label, name, value, type = 'text', extra = '') {
    return `<label${type === 'textarea' || extra.includes('data-full') ? ' class="full"' : ''}>${label}${type === 'textarea'
      ? `<textarea name="${name}" rows="2" ${extra}>${esc(value)}</textarea>`
      : `<input name="${name}" type="${type}" value="${esc(value)}" ${extra}>`}</label>`;
  }
  function renderJobs() {
    const jobs = (S.state && S.state.jobs) || [];
    $('#jobs-count').textContent = `${jobs.length} job${jobs.length === 1 ? '' : 's'}`;
    if (!jobs.length) {
      $('#jobs').innerHTML = '<p class="empty">Analyze a request to see the jobs, constraints and deadlines the agents extracted. Every field stays editable.</p>';
      return;
    }
    $('#jobs').innerHTML = jobs.map((j, i) => {
      const blk = (j.blackouts || []).map(b => `${toParisLocal(b[0])} → ${toParisLocal(b[1])}`).join('\n');
      const others = jobs.filter(o => o.name !== j.name).map(o => `<option${o.name === j.after ? ' selected' : ''}>${esc(o.name)}</option>`).join('');
      const pending = S.pendingReview && S.pendingReview.job === j.name ? `<div class="warn-box full" style="grid-column:1/-1">${esc(S.pendingReview.question || 'The risk critic asks for confirmation.')}
          <div style="margin-top:6px"><button class="btn small" data-confirm="${i}">Proceed anyway</button></div></div>` : '';
      return `<details class="job" data-i="${i}"${i === 0 || jobs.length === 1 ? ' open' : ''}>
        <summary><span class="swatch" style="background:${jobColor(j.color ?? i)}"></span><span class="jname">${esc(j.name)}</span>
          <span class="jmeta">${esc(j.duration_hours)} h · ${esc(j.power_kw)} kW · by ${esc(fmt.paris(j.deadline))}</span></summary>
        <form class="job-body" data-i="${i}">
          ${jobField('Name', 'name', j.name)}
          ${jobField('Duration (h)', 'duration_hours', j.duration_hours, 'number', 'min="1" max="72"')}
          ${jobField('Power (kW)', 'power_kw', j.power_kw, 'number', 'min="1" step="1"')}
          ${jobField('Max runs (pauses + 1)', 'max_chunks', j.max_chunks, 'number', 'min="1" max="8"')}
          ${jobField('Earliest start (Paris)', 'earliest_start', toParisLocal(j.earliest_start), 'datetime-local', 'data-full')}
          ${jobField('Deadline (Paris)', 'deadline', toParisLocal(j.deadline), 'datetime-local', 'data-full')}
          ${jobField('Blocked periods (Paris, one per line: start → end)', 'blackouts', blk, 'textarea')}
          <label>Runs after<select name="after"><option value="">none</option>${others}</select></label>
          ${jobField('Idle GPU cost (€/h)', 'idle_cost', j.idle_cost ?? 0, 'number', 'min="0" step="1"')}
          ${pending}
          <div class="job-actions"><button class="btn small primary" type="submit"><i data-lucide="refresh-cw"></i>Re-plan with ${esc(S.risk)}</button><span class="empty" style="font-size:11.5px">No model call; replaces the pending proposal.</span></div>
        </form></details>`;
    }).join('');
    $$('#jobs form').forEach(f => f.addEventListener('submit', e => { e.preventDefault(); replan(+f.dataset.i, false); }));
    $$('#jobs [data-confirm]').forEach(b => b.addEventListener('click', e => { e.preventDefault(); replan(+b.dataset.confirm, true); }));
    icons();
  }
  function readJob(i) {
    const f = $(`#jobs form[data-i="${i}"]`);
    const v = n => f.elements[n] ? f.elements[n].value : '';
    const blackouts = v('blackouts').split('\n').map(l => l.split(/\s*(?:→|->|–)\s*/)).filter(p => p.length === 2 && p[0] && p[1]).map(p => [p[0].trim(), p[1].trim()]);
    return {
      name: v('name').trim(), duration_hours: Number(v('duration_hours')), power_kw: Number(v('power_kw')),
      deadline: v('deadline'), earliest_start: v('earliest_start') || null, max_chunks: Number(v('max_chunks')) || 1,
      blackouts, after: v('after') || null, idle_cost: Number(v('idle_cost')) || 0,
    };
  }
  async function replan(i, confirm) {
    if (S.busy) return;
    const job = readJob(i);
    showError('');
    setBusy(true, `Re-planning ${job.name}…`);
    try {
      const res = await api('/api/replan', {body: {session: S.session, risk: S.risk, confirm, job}});
      S.state = res;
      S.pendingReview = res.pending_review ? {job: job.name, question: res.pending_review.question || (res.pending_review.concerns || []).join('; ')} : null;
      S.selectedJob = job.name;
      if (!S.pendingReview) toast(`${job.name} re-planned`);
    } catch (e) {
      showError('Re-plan failed: ' + e.message);
    } finally {
      setBusy(false);
      renderAll();
    }
  }

  // ---------- centre: summary, chart, options ----------
  function renderSummary() {
    const props = ((S.state && S.state.proposals) || []).filter(p => !['rejected', 'superseded', 'expired'].includes(p.status));
    const sum = k => props.reduce((a, p) => a + (isNum(p[k]) ? p[k] : NaN), 0);
    if (!props.length) {
      $('#kpi-saving').textContent = '—'; $('#kpi-saving').className = 'kpi-v num';
      $('#kpi-saving-s').textContent = 'no proposal yet';
      $('#kpi-down').textContent = '—'; $('#kpi-down').className = 'kpi-v num';
      $('#kpi-down-s').textContent = 'if prices land high';
      $('#kpi-cost').textContent = '—';
      $('#kpi-cost-s').textContent = 'across proposals';
      return;
    }
    const exp = sum('expected_eur'), p90 = sum('p90_eur'), now = sum('run_now_eur');
    const save = now - exp, down = now - p90;
    $('#kpi-saving').textContent = isNum(save) ? fmt.eur(save) : 'n/a';
    $('#kpi-saving').className = 'kpi-v num ' + (save > 0 ? 'good' : save < 0 ? 'bad' : '');
    $('#kpi-saving-s').textContent = 'n/a';
    if (isNum(save) && now) $('#kpi-saving-s').textContent = `${(100 * save / now).toFixed(1)}% below ${fmt.eur(now)} if run now`;
    $('#kpi-down').textContent = isNum(down) ? fmt.eur(down) : 'n/a';
    $('#kpi-down').className = 'kpi-v num ' + (down > 0 ? 'good' : down < 0 ? 'bad' : '');
    $('#kpi-down-s').textContent = isNum(p90) ? `p90 cost ${fmt.eur(p90)}` : 'p90 unavailable';
    $('#kpi-cost').textContent = fmt.eur(exp);
    $('#kpi-cost-s').textContent = `${props.length} proposal${props.length === 1 ? '' : 's'}, Timestral p50`;
  }

  let chart = null;
  function ensureChart() {
    if (!chart && window.echarts) {
      chart = echarts.init($('#chart'), null, {renderer: 'canvas'});
      new ResizeObserver(() => chart && chart.resize()).observe($('#chart'));
    }
    return chart;
  }
  function stepData(rows, key, filter) {
    const out = [];
    rows.forEach((r, i) => { if (filter(r, i) && isNum(r[key])) out.push([Date.parse(r.t), r[key]]); });
    return out;
  }
  function renderChart() {
    const m = (S.state && S.state.market) || S.market;
    if (!ensureChart()) return;
    const ink = css('--ink'), muted = css('--muted'), line = css('--line'), soft = css('--line-soft');
    const cPub = css('--published'), cFc = css('--forecast'), cHist = css('--history'), cBand = css('--band');
    const cBlk = css('--blocked'), cDl = css('--deadline'), cardBg = css('--card');
    if (!m || !m.rows || !m.rows.length) {
      chart.clear();
      chart.setOption({graphic: {type: 'text', left: 'center', top: 'middle', style: {text: 'Prices unavailable', fill: muted, font: '13px Inter'}}});
      $('#legend').innerHTML = '';
      return;
    }
    const rows = m.rows;
    const iFc = rows.findIndex(r => r.kind === 'forecast');
    const iPub = rows.findIndex(r => r.kind === 'published');
    const lastT = Date.parse(rows[rows.length - 1].t) + HOUR;
    // Each value holds for its hour: draw a trailing point so the last hour is visible.
    const withTail = arr => arr.length ? arr.concat([[arr[arr.length - 1][0] + HOUR, arr[arr.length - 1][1]]]) : arr;
    const past = stepData(rows, 'p50', r => r.kind === 'past');
    if (iPub >= 0 && past.length) past.push([Date.parse(rows[iPub].t), rows[iPub].p50]);
    const pub = stepData(rows, 'p50', r => r.kind === 'published');
    const fcStart = iFc > 0 ? iFc - 1 : iFc;
    const fc = iFc >= 0 ? withTail(stepData(rows, 'p50', (r, i) => i >= fcStart && (r.kind === 'forecast' || i === fcStart))) : [];
    if (pub.length && iFc >= 0) pub.push([Date.parse(rows[iFc].t), rows[iFc - 1] ? rows[iFc - 1].p50 : rows[iFc].p50]);
    else if (pub.length) pub.push([lastT, pub[pub.length - 1][1]]);
    const lo = iFc >= 0 ? withTail(stepData(rows, 'p10', r => r.kind === 'forecast')) : [];
    const hiDelta = iFc >= 0 ? withTail(rows.filter(r => r.kind === 'forecast' && isNum(r.p10) && isNum(r.p90)).map(r => [Date.parse(r.t), r.p90 - r.p10])) : [];
    const actual = withTail(stepData(rows, 'actual', () => true));
    const nowT = Date.parse(m.as_of);
    const boundaryT = iFc >= 0 ? Date.parse(rows[iFc].t) : null;

    const jobs = (S.state && S.state.jobs) || [];
    const props = ((S.state && S.state.proposals) || []).filter(p => !['rejected', 'superseded', 'expired'].includes(p.status));
    const blackouts = [];
    jobs.forEach(j => (j.blackouts || []).forEach(b => {
      const k = b[0] + b[1];
      if (!blackouts.some(x => x.k === k)) blackouts.push({k, a: Date.parse(b[0]), b: Date.parse(b[1])});
    }));
    const deadlines = jobs.map((j, i) => ({t: Date.parse(j.deadline), name: j.name, i}));

    const marks = [
      {xAxis: nowT, lineStyle: {color: ink, type: 'dotted', width: 1}, label: {formatter: S.asOf ? 'Replay' : 'Now', position: 'end', color: ink, fontSize: 11, fontWeight: 600}},
    ];
    if (boundaryT) marks.push({xAxis: boundaryT, lineStyle: {color: cFc, type: 'solid', width: 1}, label: {formatter: 'Published  |  Forecast', position: 'end', color: cFc, fontSize: 11, fontWeight: 600}});
    deadlines.forEach(d => isNum(d.t) && marks.push({xAxis: d.t, lineStyle: {color: cDl, type: 'dashed', width: 1.2}, label: {show: false}}));

    const laneNames = jobs.map(j => j.name);
    const laneData = [];
    props.forEach(p => {
      const ji = jobs.findIndex(j => j.name === p.job);
      if (ji < 0) return;
      (p.chunks || []).forEach(c => laneData.push({value: [Date.parse(c[0]), Date.parse(c[1]), ji], itemStyle: {color: jobColor(jobs[ji].color ?? ji)}, name: p.job}));
    });
    // Faint chunks of the selected job's other options are omitted: one lane per decided job keeps the read simple.
    const hasLanes = laneNames.length > 0;
    const H = $('#chart').clientHeight || 440;
    const laneH = hasLanes ? Math.min(30 * laneNames.length + 26, 140) : 0;
    const priceBottom = hasLanes ? laneH + 54 : 40;

    const seriesBase = {type: 'line', step: 'end', symbol: 'none', xAxisIndex: 0, yAxisIndex: 0, emphasis: {disabled: true}};
    const series = [
      {...seriesBase, name: 'Band low', data: lo, stack: 'band', lineStyle: {opacity: 0}, tooltip: {show: false}, silent: true},
      {...seriesBase, name: 'p10–p90', data: hiDelta, stack: 'band', lineStyle: {opacity: 0}, areaStyle: {color: cBand}, silent: true},
      {...seriesBase, name: 'Past', data: past, lineStyle: {color: cHist, width: 1.5}},
      {...seriesBase, name: 'Published', data: pub, lineStyle: {color: cPub, width: 2.2},
        markLine: {symbol: 'none', silent: true, data: marks},
        markArea: {silent: true, itemStyle: {color: cBlk}, label: {color: muted, fontSize: 10.5, position: 'insideTop'}, data: blackouts.map(b => [{xAxis: b.a, name: 'blocked'}, {xAxis: b.b}])}},
      {...seriesBase, name: 'Timestral p50', data: fc, lineStyle: {color: cFc, width: 2, type: 'dashed'}},
    ];
    if (actual.length) series.push({...seriesBase, name: 'Actual', data: actual, lineStyle: {color: ink, width: 1.4, type: 'dotted'}});
    if (hasLanes) series.push({
      type: 'custom', name: 'Schedule', xAxisIndex: 1, yAxisIndex: 1, data: laneData,
      encode: {x: [0, 1], y: 2},
      renderItem: (params, a) => {
        const start = a.coord([a.value(0), a.value(2)]);
        const end = a.coord([a.value(1), a.value(2)]);
        const h = a.size([0, 1])[1] * 0.56;
        const rect = echarts.graphic.clipRectByRect({x: start[0], y: start[1] - h / 2, width: Math.max(2, end[0] - start[0]), height: h},
          {x: params.coordSys.x, y: params.coordSys.y, width: params.coordSys.width, height: params.coordSys.height});
        return rect && {type: 'rect', shape: {...rect, r: 3}, style: a.style()};
      },
    });

    // Each job's deadline as a flag in its own lane, so the dashed lines above can be told apart.
    if (hasLanes) series.push({
      type: 'custom', name: 'Deadline', xAxisIndex: 1, yAxisIndex: 1, z: 5, silent: true,
      data: deadlines.filter(d => isNum(d.t)).map(d => ({value: [d.t, d.i], name: d.name})),
      encode: {x: 0, y: 1},
      renderItem: (params, a) => {
        const pt = a.coord([a.value(0), a.value(1)]);
        const cs = params.coordSys;
        if (pt[0] < cs.x - 1 || pt[0] > cs.x + cs.width + 1) return null;
        const h = a.size([0, 1])[1] * 0.78;
        const top = pt[1] - h / 2;
        return {type: 'group', children: [
          {type: 'line', shape: {x1: pt[0], y1: top, x2: pt[0], y2: pt[1] + h / 2}, style: {stroke: cDl, lineWidth: 2}},
          {type: 'polygon', shape: {points: [[pt[0], top], [pt[0] + 8, top + 4], [pt[0], top + 8]]}, style: {fill: cDl}},
        ]};
      },
    });

    const range = S.range;
    const zoomStart = range === 'all' ? Date.parse(rows[0].t) : nowT - 6 * HOUR;
    const zoomEnd = range === 'all' ? lastT : Math.min(lastT, nowT + Number(range) * HOUR);
    const axisCommon = {type: 'time', min: Date.parse(rows[0].t), max: lastT, axisLine: {lineStyle: {color: line}}, splitLine: {show: true, lineStyle: {color: soft}},
      axisLabel: {color: muted, fontSize: 11, hideOverlap: true, formatter: v => {
        const d = fmt.paris(new Date(v).toISOString());
        return d.endsWith('00:00') ? d.slice(0, 10) : d.slice(-5);
      }}};
    chart.setOption({
      animation: false,
      textStyle: {fontFamily: 'Inter, sans-serif'},
      grid: [
        {left: 86, right: 18, top: 34, bottom: priceBottom},
        {left: 86, right: 18, height: hasLanes ? laneH - 26 : 1, bottom: 28, show: false},
      ],
      xAxis: [
        {...axisCommon, gridIndex: 0, axisLabel: {...axisCommon.axisLabel, show: !hasLanes}},
        {...axisCommon, gridIndex: 1, show: hasLanes},
      ],
      yAxis: [
        {type: 'value', gridIndex: 0, scale: true, name: '€/MWh', nameGap: 14, nameTextStyle: {color: muted, fontSize: 11, align: 'right'}, axisLabel: {color: muted, fontSize: 11}, splitLine: {lineStyle: {color: soft}}},
        {type: 'category', gridIndex: 1, data: laneNames, inverse: true, axisLabel: {color: ink, fontSize: 11.5, fontWeight: 500}, axisLine: {show: false}, axisTick: {show: false}, splitLine: {show: false}},
      ],
      dataZoom: [{type: 'inside', xAxisIndex: [0, 1], startValue: zoomStart, endValue: zoomEnd, zoomOnMouseWheel: 'shift', moveOnMouseWheel: false}],
      axisPointer: {link: [{xAxisIndex: 'all'}], lineStyle: {color: muted}},
      tooltip: {
        trigger: 'axis', axisPointer: {type: 'cross', label: {backgroundColor: muted}},
        backgroundColor: cardBg, borderColor: line, textStyle: {color: ink, fontSize: 12},
        formatter: items => {
          if (!items || !items.length) return '';
          const t = items[0].axisValue;
          const row = rows.find(r => Math.abs(Date.parse(r.t) - t) < HOUR / 2) || rows.find(r => Date.parse(r.t) <= t && t < Date.parse(r.t) + HOUR);
          let html = `<div style="font-weight:600;margin-bottom:4px">${esc(fmt.paris(new Date(t).toISOString()))} Paris</div>`;
          if (row) {
            const kind = {past: 'past', published: 'published', forecast: 'Timestral forecast'}[row.kind] || row.kind;
            html += `<div>${esc(kind)}: <b>${fmt.price(row.p50)}</b> €/MWh</div>`;
            if (row.kind === 'forecast' && isNum(row.p10)) html += `<div style="color:${muted}">p10–p90: ${fmt.price(row.p10)} – ${fmt.price(row.p90)}</div>`;
            if (isNum(row.actual)) html += `<div>actual: <b>${fmt.price(row.actual)}</b></div>`;
          }
          const lane = laneData.filter(d => d.value[0] <= t && t < d.value[1]).map(d => d.name);
          if (lane.length) html += `<div style="margin-top:4px">running: ${esc(lane.join(', '))}</div>`;
          return html;
        },
      },
      series,
    }, true);

    const legend = [
      [`<i style="border-color:${cHist}"></i>past`],
      [`<i style="border-color:${cPub}"></i>published`],
      [`<i class="dash" style="border-color:${cFc}"></i>Timestral p50`],
      [`<i class="area" style="background:${cBand}"></i>p10–p90`],
    ];
    if (actual.length) legend.push([`<i class="dash" style="border-color:${ink};border-top-style:dotted"></i>actual (replay)`]);
    if (blackouts.length) legend.push([`<i class="area" style="background:${cBlk}"></i>blocked`]);
    if (deadlines.length) legend.push([`<i class="dash" style="border-color:${cDl}"></i>deadline (flag in each job's row)`]);
    jobs.forEach((j, i) => legend.push([`<i class="area" style="background:${jobColor(j.color ?? i)}"></i>${esc(j.name)}`]));
    $('#legend').innerHTML = legend.map(l => `<span>${l[0]}</span>`).join('');
  }
  $$('#ranges button').forEach(b => b.addEventListener('click', () => {
    S.range = b.dataset.range;
    $$('#ranges button').forEach(x => x.classList.toggle('on', x === b));
    renderChart();
  }));
  $('#expand').addEventListener('click', () => {
    const card = $('#chart-card');
    const open = !card.classList.contains('expanded');
    card.classList.toggle('expanded', open);
    document.body.classList.toggle('chart-open', open);
    $('#expand').innerHTML = `<i data-lucide="${open ? 'minimize-2' : 'maximize-2'}"></i>`;
    icons();
    setTimeout(() => chart && chart.resize(), 30);
  });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && $('#chart-card').classList.contains('expanded')) $('#expand').click(); });

  function renderOptions() {
    const st = S.state;
    const jobs = (st && st.jobs) || [];
    const plans = (st && st.plans) || {};
    const names = jobs.map(j => j.name).filter(n => plans[n]);
    if (!names.includes(S.selectedJob)) S.selectedJob = names[0] || null;
    $('#job-tabs').innerHTML = names.map(n => {
      const i = jobs.findIndex(j => j.name === n);
      return `<button class="job-tab${n === S.selectedJob ? ' on' : ''}" data-job="${esc(n)}"><span class="swatch" style="background:${jobColor(jobs[i].color ?? i)}"></span>${esc(n)}</button>`;
    }).join('');
    $$('#job-tabs .job-tab').forEach(b => b.addEventListener('click', () => { S.selectedJob = b.dataset.job; renderOptions(); }));
    const rows = S.selectedJob ? plans[S.selectedJob] : null;
    if (!rows || !rows.length) {
      $('#options').innerHTML = '<tbody><tr><td class="empty">Options appear for each job once the scheduling agent has compared them.</td></tr></tbody>';
      return;
    }
    const hasIdle = rows.some(r => isNum(r.idle_eur));
    const hasCo2 = rows.some(r => isNum(r.gco2_kwh));
    const head = `<thead><tr><th>Option</th><th>When (Paris)</th><th>€/MWh p50<span class="sub">p90</span></th><th>Energy cost<span class="sub">p90</span></th><th>vs run now</th>${hasIdle ? '<th>Idle GPUs</th><th>Net cost</th>' : ''}${hasCo2 ? '<th>gCO₂/kWh</th>' : ''}</tr></thead>`;
    const body = rows.map(r => {
      const save = isNum(r.saving_eur) ? r.saving_eur : null;
      return `<tr class="${r.chosen ? 'chosen' : ''}">
        <td><span class="opt">${esc(r.option)}</span>${r.note ? `<span class="note">${esc(r.note)}</span>` : ''}</td>
        <td>${esc(r.when || 'n/a')}</td>
        <td class="num">${fmt.price(r.expected_eur_mwh)}<span class="sub">${fmt.price(r.p90_eur_mwh)}</span></td>
        <td class="num">${fmt.eur(r.expected_eur)}<span class="sub">${fmt.eur(r.p90_eur)}</span></td>
        <td class="num ${save > 0 ? 'good' : save < 0 ? 'badv' : ''}">${save === null ? 'n/a' : (save > 0 ? '−' : save < 0 ? '+' : '') + fmt.eur(Math.abs(save))}<span class="sub">${fmt.pct(r.vs_run_now_pct)}</span></td>
        ${hasIdle ? `<td class="num">${fmt.eur(r.idle_eur)}</td><td class="num"><b>${fmt.eur(r.net_eur)}</b></td>` : ''}
        ${hasCo2 ? `<td class="num">${isNum(r.gco2_kwh) ? r.gco2_kwh.toFixed(1) : 'n/a'}</td>` : ''}
      </tr>`;
    }).join('');
    $('#options').innerHTML = head + '<tbody>' + body + '</tbody>';
  }

  // ---------- right: proposals ----------
  function checkHtml(label, v) {
    if (v === true) return `<span class="check ok">${label}</span>`;
    if (v === false) return `<span class="check fail">${label}</span>`;
    return `<span class="check na">${label} n/a</span>`;
  }
  function renderProposals() {
    const st = S.state;
    const props = (st && st.proposals) || [];
    const jobs = (st && st.jobs) || [];
    $('#proposals-count').textContent = String(props.length);
    if (!props.length) {
      $('#proposals').innerHTML = '<div class="card panel empty">No proposal yet. The drafter writes one per job; nothing runs until a named reviewer approves it.</div>';
      return;
    }
    const who = reviewer();
    $('#proposals').innerHTML = props.map(p => {
      const ji = jobs.findIndex(j => j.name === p.job);
      const color = jobColor(ji >= 0 ? (jobs[ji].color ?? ji) : 0);
      const r = p.review || {};
      const verdict = r.verdict === 'ok' ? '<span class="badge ok">Critic: ok</span>' : r.verdict === 'ask_human' ? '<span class="badge warn">Critic: asked first</span>' : '<span class="badge">Critic: n/a</span>';
      const idle = r.idle_hardware_eur === null || r.idle_hardware_eur === undefined ? null : r.idle_hardware_eur <= Math.max(0, (p.saving_eur ?? 0));
      const pending = p.status === 'proposed';
      return `<div class="card prop" data-id="${esc(p.proposal_id)}">
        <div class="prop-h"><span class="swatch" style="background:${color}"></span><span class="pname">${esc(p.job)}</span><span class="chip status-${esc(p.status)}">${esc(p.status)}</span></div>
        <div><b>${esc(p.option)}</b> <span class="prop-when">${esc(p.when || '')}</span></div>
        <div class="prop-figs">
          <div><span class="fig-k">Expected</span><span class="fig-v">${fmt.eur(p.expected_eur)}</span></div>
          <div><span class="fig-k">p90</span><span class="fig-v">${fmt.eur(p.p90_eur)}</span></div>
          <div><span class="fig-k">Saving vs run now</span><span class="fig-v ${p.saving_eur > 0 ? 'good' : ''}">${fmt.eur(p.saving_eur)}</span></div>
        </div>
        <div class="verdict">${verdict}${checkHtml('deadline', r.deadline_respected)}${checkHtml('blocked', r.blackouts_respected)}${checkHtml('order', r.dependency_respected)}${checkHtml('idle', idle)}</div>
        ${r.critique || r.question ? `<p class="critique">${esc(r.critique || r.question)}</p>` : ''}
        ${p.job_spec ? `<details class="spec"><summary>Drafted scheduler command</summary><pre>${esc(p.job_spec)}</pre></details>` : ''}
        <div class="prop-actions">
          ${pending ? '<button class="btn small primary" data-act="open"><i data-lucide="shield-check"></i>Review and approve</button>'
            : '<button class="btn small" data-act="open">Details</button>'}
          <span class="hint">${pending ? 'Nothing runs until you approve' : `ID ${esc(p.proposal_id)}`}</span>
        </div>
      </div>`;
    }).join('');
    $$('#proposals [data-act]').forEach(b => b.addEventListener('click', () => openProposal(b.closest('.prop').dataset.id)));
    icons();
  }
  function openProposal(id) {
    const p = ((S.state && S.state.proposals) || []).find(x => x.proposal_id === id);
    if (!p || !GF.openApproval) return;
    GF.openApproval(p, {onDone: async () => { await refreshSession(); refreshBadge(); }});
  }

  // ---------- nav: pending approvals ----------
  async function refreshBadge() {
    try {
      const rows = await api('/api/proposals');
      const now = Date.now();
      const n = rows.filter(r => r.status === 'proposed' && !(r.start && Date.parse(r.start) <= now)).length;
      const badge = $('#review-badge');
      badge.textContent = String(n);
      badge.hidden = n === 0;
      badge.title = `${n} proposal${n === 1 ? '' : 's'} waiting for approval`;
    } catch (_) { /* badge stays as it was */ }
  }
  GF.refreshBadge = refreshBadge;

  // ---------- bottom: agent timeline ----------
  function renderTimeline() {
    const turn = S.state && S.state.turn;
    if (!turn || !turn.steps || !turn.steps.length) {
      $('#tl-steps').innerHTML = '<span class="empty">The orchestrator\'s steps appear here: forecast agent → scheduling agent → risk critic → drafter.</span>';
      $('#tl-meta').innerHTML = '';
      return;
    }
    $('#tl-steps').innerHTML = turn.steps.map((s, i) => `${i ? '<span class="tl-arrow">→</span>' : ''}<div class="tl-step${s.ok ? '' : ' fail'}" title="${esc(s.summary || '')}">
      <span class="tl-a">${s.ok ? '' : '✗ '}${esc(s.agent || s.tool)}<span class="num">${isNum(s.ms) ? fmt.dur(s.ms / 1000) : ''}</span></span>
      <span class="tl-s">${esc(s.summary || s.tool || '')}</span></div>`).join('');
    $('#tl-meta').innerHTML = `<span>Latency <b>${fmt.dur(turn.latency_s)}</b></span><span>Cost <b>${isNum(turn.cost_usd) ? '$' + turn.cost_usd.toFixed(3) : 'n/a'}</b></span>${turn.trace_url ? `<a href="${esc(turn.trace_url)}" target="_blank" rel="noopener">Langfuse trace <i data-lucide="external-link"></i></a>` : '<span>trace n/a</span>'}`;
    icons();
  }

  function renderAll() {
    renderStatusBar();
    renderReply();
    renderJobs();
    renderSummary();
    renderChart();
    renderOptions();
    renderProposals();
    renderTimeline();
    refreshBadge();
  }

  // ---------- boot ----------
  async function boot() {
    icons();
    route();
    await loadStatus();
    await loadMarket();
    try {
      const st = await api('/api/session/' + encodeURIComponent(S.session));
      if (st && st.zone === S.zone && st.chat && st.chat.length) { S.state = st; }
    } catch (_) { /* new session */ }
    renderAll();
  }
  boot();
})();
