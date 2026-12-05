/* GridFlex secondary pages: Review, Evidence, Zones.
   Exposes window.GFPages.render(name, el). Every number comes from the API; when an object
   is missing the page says so instead of inventing a value. */
(() => {
  const root = document.documentElement;
  const css = name => getComputedStyle(root).getPropertyValue(name).trim();
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => (
    {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

  // ---------- helpers (own fallbacks; GF helpers are used where present) ----------
  async function request(path, options = {}) {
    const init = {method: options.method || 'GET', headers: {}};
    if (options.body !== undefined) {
      init.headers['Content-Type'] = 'application/json';
      init.body = typeof options.body === 'string' ? options.body : JSON.stringify(options.body);
    }
    const response = await fetch(path, init);
    let data = null;
    try { data = await response.json(); } catch (_) { data = null; }
    if (!response.ok) throw new Error((data && data.error) || `HTTP ${response.status}`);
    return data;
  }
  const paris = new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Europe/Paris', weekday: 'short', day: '2-digit', month: 'short',
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23'});
  const parisHour = new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Europe/Paris', weekday: 'short', hour: '2-digit', minute: '2-digit',
    hourCycle: 'h23'});
  const fmtTime = iso => {
    if (!iso) return '—';
    const d = new Date(iso);
    return Number.isNaN(d.getTime()) ? String(iso) : paris.format(d).replace(',', '');
  };
  const fmtHour = iso => parisHour.format(new Date(iso)).replace(',', '');
  const num = (v, digits = 1) => (v === null || v === undefined || Number.isNaN(+v))
    ? '—' : (+v).toLocaleString('en-GB', {minimumFractionDigits: digits, maximumFractionDigits: digits}).replace('-', '−');
  const eur = (v, digits = 0) => (v === null || v === undefined) ? '—' : `€${num(v, digits)}`;
  const pct = (v, digits = 1) => (v === null || v === undefined) ? '—'
    : `${v > 0 ? '+' : v < 0 ? '−' : ''}${num(Math.abs(v), digits)}%`;
  function reviewer() {
    if (window.GF && typeof window.GF.reviewer === 'function') {
      const name = window.GF.reviewer();
      if (name) return name;
    }
    const input = document.getElementById('pg-reviewer');
    return input ? input.value.trim() : '';
  }
  function storedReviewer() {
    try { return localStorage.getItem('gf-reviewer') || ''; } catch (_) { return ''; }
  }

  // ---------- charts: disposed on re-render, recoloured on theme change ----------
  let charts = [];
  let current = null; // {name, el}
  const lastData = {}; // reused when only the theme changes
  function chart(dom) {
    const instance = window.echarts.init(dom, null, {renderer: 'canvas'});
    charts.push(instance);
    return instance;
  }
  function disposeCharts() {
    charts.forEach(c => { try { c.dispose(); } catch (_) { /* already gone */ } });
    charts = [];
  }
  window.addEventListener('resize', () => charts.forEach(c => c.resize()));
  function rerender() { if (current) render(current.name, current.el, {cached: true}); }
  if (window.GF && typeof window.GF.onThemeChange === 'function') {
    window.GF.onThemeChange(rerender);
  } else {
    new MutationObserver(rerender).observe(root, {attributes: true, attributeFilter: ['data-theme']});
  }
  const axisStyle = () => ({
    axisLine: {lineStyle: {color: css('--line')}},
    axisTick: {show: false},
    axisLabel: {color: css('--muted'), fontFamily: 'Inter, sans-serif', fontSize: 12},
    splitLine: {lineStyle: {color: css('--line-soft')}},
  });
  const tooltipStyle = () => ({
    backgroundColor: css('--card'), borderColor: css('--line'),
    textStyle: {color: css('--ink'), fontFamily: 'Inter, sans-serif', fontSize: 12},
  });

  const unavailable = (title, why) => `<section class="pg-card pg-unavailable">
    <h3>${esc(title)}</h3><p>Unavailable: ${esc(why)}</p></section>`;
  const loading = text => `<div class="pg-loading">${esc(text)}</div>`;

  // ======================= Review =======================
  const STATUS = ['proposed', 'approved', 'executed', 'rejected', 'expired', 'superseded'];
  const cap = text => text ? text.charAt(0).toUpperCase() + text.slice(1) : text;
  const chip = status => `<span class="pg-chip pg-${STATUS.includes(status) ? status : 'other'}">${esc(cap(status || 'unknown'))}</span>`;

  async function renderReview(el) {
    el.innerHTML = loading('Loading proposals…');
    let proposals;
    try {
      proposals = await request('/api/proposals');
    } catch (error) {
      el.innerHTML = unavailable('Review', error.message);
      return;
    }
    const now = Date.now();
    const startPassed = p => p.status === 'proposed' && p.start && Date.parse(p.start) <= now;
    const pending = proposals.filter(p => p.status === 'proposed' && !startPassed(p));
    const stale = proposals.filter(startPassed);
    const byId = Object.fromEntries(proposals.map(p => [p.proposal_id, p]));
    el.innerHTML = `
      <div class="pg-head">
        <div><h2>Review</h2><p class="pg-sub">Nothing runs until a named person approves it. The server checks every approval once, and refuses it if the job order or the start time no longer holds.</p></div>
      </div>
      <div class="pg-review">
        <div class="pg-col">
          <section class="pg-card">
            <h3>Waiting for approval <span class="pg-count">${pending.length}</span></h3>
            ${pending.length ? `<div class="pg-queue">${pending.map(pendingRow).join('')}</div>`
              : '<p class="pg-empty">Nothing waiting. Plan a job on the Schedule page; its proposal appears here.</p>'}
            ${stale.length ? `<p class="pg-stale">${stale.length} older proposal${stale.length === 1 ? '' : 's'} can no longer be approved because ${stale.length === 1 ? 'its' : 'their'} first hour has passed. Ask the agent for a fresh plan.</p>` : ''}
          </section>
          <section class="pg-card">
            <h3>All proposals <span class="pg-count">${proposals.length}</span></h3>
            ${proposals.length ? `<div class="pg-scroll"><table class="pg-table">
              <thead><tr><th>Created</th><th>Job</th><th>Option</th><th>When (Paris)</th><th class="r">Expected</th><th class="r">Run now</th><th>Status</th></tr></thead>
              <tbody>${proposals.map(p => `<tr class="pg-row" data-id="${esc(p.proposal_id)}" tabindex="0" title="Show the audit trail">
                <td class="num">${esc(fmtTime(p.created_at))}</td><td><b>${esc(p.job)}</b></td>
                <td>${esc(p.option)}</td><td class="pg-when">${esc(p.when || '—')}</td>
                <td class="num r">${totalText(p.expected_total, p.unit)}</td>
                <td class="num r">${totalText(p.run_now_total, p.unit)}</td>
                <td>${startPassed(p) ? '<span class="pg-chip pg-expired">Start passed</span>' : chip(p.status)}</td></tr>`).join('')}</tbody></table></div>`
              : '<p class="pg-empty">No proposals yet. Plan a job on the Schedule page.</p>'}
          </section>
        </div>
        <aside class="pg-card pg-audit" id="pg-audit">
          <h3>Audit trail</h3><p class="pg-empty">Select a proposal to see every event: proposed, approved, executed, rejected, expired or superseded.</p>
        </aside>
      </div>`;
    el.querySelectorAll('.pg-row').forEach(row => {
      const open = () => showAudit(el, row.dataset.id, row);
      row.addEventListener('click', open);
      row.addEventListener('keydown', event => { if (event.key === 'Enter') open(); });
    });
    el.querySelectorAll('[data-open]').forEach(button => button.addEventListener('click', () => {
      const p = byId[button.dataset.open];
      if (!p || !window.GF || !window.GF.openApproval) return;
      window.GF.openApproval(p, {onDone: result => {
        if (window.GF.refreshBadge) window.GF.refreshBadge();
        if (result) renderReview(el).then(() => {
          const row = el.querySelector(`.pg-row[data-id="${CSS.escape(p.proposal_id)}"]`);
          if (row) showAudit(el, p.proposal_id, row);
        });
      }});
    }));
    if (window.GF && window.GF.refreshBadge) window.GF.refreshBadge();
  }
  function totalText(value, unit) {
    if (value === null || value === undefined) return '—';
    return unit === '€' || !unit ? eur(value) : `${num(value)} ${esc(unit)}`;
  }
  function pendingRow(p) {
    const saving = (p.run_now_total ?? null) !== null && (p.expected_total ?? null) !== null
      ? p.run_now_total - p.expected_total : null;
    const color = window.GF && typeof window.GF.jobColor === 'function' ? window.GF.jobColor(Number.isFinite(p.color) ? p.color : 0) : 'var(--job-a)';
    const verdict = p.review && p.review.verdict;
    return `<div class="pg-pending">
      <span class="pg-sw" style="background:${color}"></span>
      <div class="pg-pending-main">
        <div class="pg-pending-top"><b>${esc(p.job)}</b><span class="pg-option">${esc(p.option)}</span>
          ${verdict === 'ok' ? '<span class="pg-chip pg-approved">Critic ok</span>' : verdict === 'ask_human' ? '<span class="pg-chip pg-superseded">Critic asked first</span>' : ''}</div>
        <div class="pg-pending-when">${esc(p.when || '—')}</div>
      </div>
      <div class="pg-pending-figs">
        <span><em>Expected</em><b>${totalText(p.expected_total, p.unit)}</b></span>
        <span><em>Saving</em><b class="${saving !== null && saving >= 0.5 ? 'pg-good' : ''}">${saving !== null ? totalText(saving, p.unit) : '—'}</b></span>
      </div>
      <button class="pg-btn pg-primary" data-open="${esc(p.proposal_id)}">Review</button>
    </div>`;
  }
  async function showAudit(el, id, row) {
    el.querySelectorAll('.pg-row').forEach(r => r.classList.toggle('pg-selected', r === row));
    const box = el.querySelector('#pg-audit');
    box.innerHTML = `<h3>Audit trail <span class="mono pg-id">${esc(id)}</span></h3>${loading('Loading events…')}`;
    try {
      const events = await request(`/api/proposals/${encodeURIComponent(id)}/events`);
      box.innerHTML = `<h3>Audit trail <span class="mono pg-id">${esc(id)}</span></h3>
        ${events.length ? `<ol class="pg-timeline">${events.map(e => `<li>
          <div class="pg-dot pg-${esc(e.event)}"></div>
          <div><div class="pg-ev">${chip(e.event)}<span class="num">${esc(fmtTime(e.at))}</span></div>
          <div class="pg-actor">${esc(e.actor || '—')}${e.note ? ` · ${esc(e.note)}` : ''}</div></div></li>`).join('')}</ol>`
          : '<p class="pg-empty">No events recorded.</p>'}`;
    } catch (error) {
      box.innerHTML = `<h3>Audit trail</h3><p class="pg-msg pg-bad">${esc(error.message)}</p>`;
    }
  }

  // ======================= Evidence =======================
  const POLICY_LABELS = [
    ['run_now', 'Run now'], ['night_habit', '01:00 habit'], ['published_only', 'Published only'],
    ['published_plus_naive', 'Naive forecast'], ['published_plus_timestral', 'GridFlex'],
    ['oracle', 'Perfect foresight'],
  ];
  const isNum = v => v !== null && v !== undefined && !Number.isNaN(+v);
  const tile = (value, label, foot, cls = '') => `<div class="ev-tile ${cls}">
      <div class="ev-tile-label">${label}</div>
      <div class="ev-tile-value">${value}</div>
      ${foot ? `<div class="ev-tile-foot">${foot}</div>` : ''}</div>`;
  const sectionHead = (step, title, sub, extra = '') => `<header class="ev-sechead">
      <span class="ev-step">${step}</span>
      <div class="ev-sechead-text"><h3>${title}</h3><p>${sub}</p></div>${extra}</header>`;

  async function renderEvidence(el, opts = {}) {
    el.innerHTML = loading('Loading evidence…');
    let data;
    try {
      data = opts.cached && lastData.evidence ? lastData.evidence : await request('/api/evidence');
      lastData.evidence = data;
    } catch (error) {
      el.innerHTML = unavailable('Evidence', error.message);
      return;
    }
    el.innerHTML = `
      <div class="pg-head ev-head"><div><h2>Evidence</h2>
        <p class="pg-sub">Three checks on data the system had not seen: a decision backtest, a live forecast issued before today's auction, and an evaluation of the agent team in Langfuse.</p></div></div>
      ${backtestSection(data)}
      ${holdoutSection(data.holdout)}
      ${evalsSection(data.evals)}`;
    if (data.backtest) drawBars(el.querySelector('#pg-bars'), data.backtest);
    const fr = data.holdout && data.holdout.fr ? data.holdout.fr.filter(r => isNum(r.actual)) : [];
    if (fr.length) drawHoldout(el.querySelector('#pg-holdout-chart'), fr);
  }

  function backtestSection(data) {
    const bt = data.backtest;
    const pol = bt && bt.policies;
    const gf = pol && pol.published_plus_timestral;
    if (!gf) return unavailable('Decision backtest', 'no backtest artifact on the server');
    const period = bt.period || {};
    const job = bt.job || {};
    const days = bt.timestral_vs_published_only;
    const fmtDay = iso => iso ? new Date(`${iso}T12:00:00Z`).toLocaleDateString('en-GB', {day: 'numeric', month: 'short'}) : '—';
    const model = esc((bt.model || '').replace('mistralai/', ''));
    const sub = `${esc(period.decision_days ?? '—')} decision days in France, ${fmtDay(period.start)} – ${fmtDay(period.end)} 2026, all after Timestral's 15 October release. ${model}. Each day a ${esc(job.duration_hours ?? '—')} h job arrives at ${esc(job.released_at_local_hour ?? '—')}:00 with a ${esc(job.window_hours ?? '—')} h window and may run in up to ${esc(job.max_runs ?? '—')} parts.`;
    const pub = pol.published_only;
    const run = pol.run_now;
    const oracle = pol.oracle;
    const equal = days && isNum(days.better_days_pct) && isNum(days.worse_days_pct)
      ? Math.max(0, 100 - days.better_days_pct - days.worse_days_pct) : null;
    return `<section class="ev-section">
      ${sectionHead(1, 'Decision backtest', sub)}
      <div class="ev-tiles">
        ${tile(pct(gf.vs_published_only_pct), 'Price paid vs scheduling on published prices only',
          pub ? `${num(gf.eur_mwh)} vs ${num(pub.eur_mwh)} €/MWh` : '', 'ev-tile-lead')}
        ${tile(pct(gf.vs_run_now_pct), 'Price paid vs running the job at once',
          run ? `${num(gf.eur_mwh)} vs ${num(run.eur_mwh)} €/MWh` : '')}
        ${tile(days ? `${num(days.better_days_pct, 0)}%` : '—', 'Days cheaper than published only',
          days ? `${num(days.worse_days_pct, 0)}% dearer${equal ? `, ${num(equal, 0)}% the same` : ''}` : '')}
        ${tile(isNum(gf.oracle_saving_captured_pct) ? `${num(gf.oracle_saving_captured_pct, 0)}%` : '—',
          'Share of the perfect-foresight saving', oracle ? `Perfect foresight pays ${num(oracle.eur_mwh)} €/MWh` : '')}
      </div>
      <div class="ev-split">
        <section class="pg-card ev-card">
          <div class="ev-card-head"><h4>Average price paid, by policy</h4>
            <p>€/MWh on the prices that cleared. Same optimizer for every policy; only the information differs.</p></div>
          <div class="pg-chart ev-fill" id="pg-bars"></div>
        </section>
        ${limitsCard(data)}
      </div></section>`;
  }

  function limitsCard(data) {
    const bt = data.backtest;
    const tail = bt.forecast_tail || {};
    const m28 = data.backtest_28m && data.backtest_28m.policies && data.backtest_28m.policies.published_plus_timestral;
    const spring = data.spring && data.spring.policies;
    const springDays = data.spring && data.spring.timestral_vs_published_only;
    const n = (v, d = 1) => `<b>${num(v, d)}</b>`;
    const items = [
      ['miss', 'Miss', 'Ranges too narrow',
        `Beyond the published hours the p10–p90 range held ${isNum(tail.p10_p90_coverage) ? `<b>${num(tail.p10_p90_coverage * 100, 0)}%</b>` : '—'} of outcomes, not the nominal 80%. That is why a cautious p90 option is always offered.`],
      ['miss', 'Miss', 'Forecast error close to naive',
        `${n(tail.timestral_mae)} €/MWh against ${n(tail.seasonal_naive_mae)} for same-as-yesterday. The decision gains more than the error, because the planner only needs the ranking of hours.`],
      ['scope', 'Scope', 'Short windows gain little',
        'With 40 hours to finish, published prices alone capture most of the saving. GridFlex is for work with days of slack.'],
      ['scope', 'Scope', 'Wholesale prices, not a tariff',
        'Grid fees, taxes and contracts are excluded; jobs are declared by the operator, not observed.'],
    ];
    if (m28) items.push(['check', 'Check', 'Smaller model',
      `Timestral-28M pays ${n(m28.eur_mwh)} €/MWh (${pct(m28.vs_published_only_pct)} vs published only): the same within noise.`]);
    if (spring && spring.published_plus_timestral && spring.published_only) items.push(['check', 'Check', 'Spring 2026 replay',
      `${n(spring.published_plus_timestral.eur_mwh)} against ${n(spring.published_only.eur_mwh)} €/MWh for published only${springDays ? `, cheaper on ${num(springDays.better_days_pct, 0)}% of days` : ''}. Before Timestral's release, so possibly seen in training.`]);
    return `<section class="pg-card ev-card">
      <div class="ev-card-head"><h4>Limits</h4><p>What we got wrong, and what this backtest does not show.</p></div>
      <ul class="ev-limits">${items.map(([kind, tag, head, body]) => `<li>
        <div class="ev-limit-head"><span class="ev-tag ev-tag-${kind}">${tag}</span><b>${head}</b></div>
        <p>${body}</p></li>`).join('')}</ul></section>`;
  }

  function drawBars(dom, bt) {
    if (!dom) return;
    const rows = POLICY_LABELS.filter(([key]) => bt.policies[key]).map(([key, label]) => ({key, label, value: bt.policies[key].eur_mwh}));
    const c = chart(dom);
    const lead = 'published_plus_timestral';
    const pub = bt.policies.published_only;
    c.setOption({
      animation: false,
      grid: {left: 8, right: 96, top: 6, bottom: 4, containLabel: true},
      tooltip: {...tooltipStyle(), trigger: 'axis', axisPointer: {type: 'shadow', shadowStyle: {color: css('--line-soft')}},
        valueFormatter: v => `${num(v)} €/MWh`},
      xAxis: {type: 'value', ...axisStyle(), axisLine: {show: false}, splitNumber: 5,
        axisLabel: {color: css('--faint'), fontSize: 11, fontFamily: 'Inter, sans-serif'}},
      yAxis: {type: 'category', inverse: true, data: rows.map(r => r.label), ...axisStyle(),
        axisLine: {show: false},
        axisLabel: {color: css('--muted'), fontSize: 12.5, fontFamily: 'Inter, sans-serif', margin: 12,
          formatter: v => v === 'GridFlex' ? `{b|${v}}` : v,
          rich: {b: {fontWeight: 600, color: css('--ink'), fontSize: 12.5, fontFamily: 'Inter, sans-serif'}}}},
      series: [{type: 'bar', barMaxWidth: 20, barCategoryGap: '45%',
        data: rows.map(r => ({
          value: r.value,
          itemStyle: r.key === lead ? {color: css('--primary'), borderRadius: [0, 3, 3, 0]}
            : r.key === 'oracle' ? {color: 'transparent', borderColor: css('--faint'), borderWidth: 1, borderType: 'dashed', borderRadius: [0, 3, 3, 0]}
              : {color: css('--history'), opacity: .55, borderRadius: [0, 3, 3, 0]},
          label: r.key === lead && pub ? {formatter: `{v|${num(r.value)}}  {d|${pct(bt.policies[lead].vs_published_only_pct)}}`} : undefined,
        })),
        label: {show: true, position: 'right', distance: 8, color: css('--muted'), fontFamily: 'Inter, sans-serif', fontSize: 12,
          formatter: p => num(p.value),
          rich: {v: {color: css('--ink'), fontWeight: 600, fontFamily: 'Inter, sans-serif', fontSize: 12},
            d: {color: css('--primary'), fontWeight: 600, fontFamily: 'Inter, sans-serif', fontSize: 12}}}}],
    });
  }

  function holdoutSection(h) {
    const scored = h && h.rows ? h.rows.filter(r => r.hours > 0 && isNum(r.timestral_mae)) : [];
    if (!scored.length) return unavailable('Live holdout', 'no scored holdout forecast on the server yet');
    const waiting = h.rows.filter(r => !scored.includes(r)).map(r => r.zone);
    const rows = scored.slice().sort((a, b) => a.timestral_mae - b.timestral_mae);
    const avg = key => rows.reduce((s, r) => s + (+r[key] || 0), 0) / rows.length;
    const beat = rows.filter(r => r.timestral_mae <= r.naive_mae);
    const missed = rows.filter(r => r.timestral_mae > r.naive_mae);
    const allDay = rows.every(r => r.hours === 24);
    const model = h.model ? ` with ${esc(String(h.model).replace('mistralai/', ''))}` : '';
    const sub = `Issued ${esc(fmtTime(h.issued_at))} Paris time${model}, before the noon day-ahead auction, and scored on the prices it then published${allDay ? ' (24 hours per country)' : ''}. One day per country, so read it as a spot check.`;
    return `<section class="ev-section">
      ${sectionHead(2, 'Live holdout', sub)}
      <div class="ev-tiles ev-tiles-3">
        ${tile(`${num(avg('timestral_mae'))}<small> €/MWh</small>`, 'Mean forecast error, Timestral', `Same-as-yesterday: ${num(avg('naive_mae'))} €/MWh`, 'ev-tile-lead')}
        ${tile(`${beat.length}<small> of ${rows.length}</small>`, 'Countries where Timestral beat naive',
          missed.length ? `Missed: ${missed.map(r => `${esc(r.zone)} (${num(r.timestral_mae)} vs ${num(r.naive_mae)})`).join(', ')}` : 'No misses')}
        ${tile(`${num(avg('coverage') * 100, 0)}%`, 'Hours inside the p10–p90 range', 'Nominal coverage is 80%')}
      </div>
      <div class="ev-split ev-split-flip">
        <section class="pg-card ev-card">
          <div class="ev-card-head"><h4>Error by country</h4><p>Mean absolute error in €/MWh, lower is better.</p></div>
          <div class="pg-scroll"><table class="pg-table ev-table">
            <thead><tr><th>Zone</th>${allDay ? '' : '<th class="r">Hours</th>'}<th class="r">Timestral</th><th class="r">Naive</th><th class="r">Difference</th><th class="r">Coverage</th></tr></thead>
            <tbody>${rows.map(r => {
              const diff = r.timestral_mae - r.naive_mae;
              const worse = diff > 0;
              return `<tr class="${worse ? 'ev-miss' : ''}"><td><b>${esc(r.zone)}</b>${worse ? ' <span class="ev-tag ev-tag-miss">Miss</span>' : ''}</td>
                ${allDay ? '' : `<td class="r">${esc(r.hours)}</td>`}
                <td class="r ev-strong">${num(r.timestral_mae)}</td><td class="r">${num(r.naive_mae)}</td>
                <td class="r ${worse ? 'pg-bad' : 'pg-good'}">${diff > 0 ? '+' : '−'}${num(Math.abs(diff))}</td>
                <td class="r">${num(r.coverage * 100, 0)}%</td></tr>`;
            }).join('')}
            <tr class="pg-total"><td><b>All ${rows.length}</b></td>${allDay ? '' : '<td></td>'}<td class="r ev-strong">${num(avg('timestral_mae'))}</td><td class="r">${num(avg('naive_mae'))}</td>
              <td class="r pg-good">−${num(Math.abs(avg('timestral_mae') - avg('naive_mae')))}</td><td class="r">${num(avg('coverage') * 100, 0)}%</td></tr>
            </tbody></table></div>
          ${waiting.length ? `<p class="ev-note">Not scored yet, prices not published: ${esc(waiting.join(', '))}.</p>` : ''}
        </section>
        <section class="pg-card ev-card">
          <div class="ev-card-head"><h4>France, the miss</h4><p>Forecast issued before the auction against the prices that cleared, €/MWh.</p></div>
          ${h.fr && h.fr.some(r => isNum(r.actual)) ? '<div class="pg-chart ev-fill" id="pg-holdout-chart"></div>' : '<p class="pg-empty">France series unavailable.</p>'}
        </section>
      </div></section>`;
  }

  function drawHoldout(dom, rows) {
    if (!dom) return;
    const c = chart(dom);
    const t = rows.map(r => r.t);
    const lo = rows.map(r => r.p10);
    const span = rows.map(r => isNum(r.p90) && isNum(r.p10) ? r.p90 - r.p10 : null);
    const legendItem = (name, icon) => ({name, icon});
    c.setOption({
      animation: false,
      grid: {left: 8, right: 12, top: 34, bottom: 4, containLabel: true},
      legend: {top: 0, left: 0, textStyle: {color: css('--muted'), fontSize: 12, fontFamily: 'Inter, sans-serif'},
        itemWidth: 16, itemHeight: 8, itemGap: 16,
        data: [legendItem('Auction result'), legendItem('Timestral median'), legendItem('p10–p90 range', 'rect'), legendItem('Same as yesterday')]},
      tooltip: {...tooltipStyle(), trigger: 'axis', valueFormatter: v => isNum(v) ? `${num(v)} €/MWh` : '—'},
      xAxis: {type: 'category', data: t, boundaryGap: false, ...axisStyle(),
        axisLabel: {color: css('--faint'), fontSize: 11, fontFamily: 'Inter, sans-serif', interval: 5, formatter: v => fmtHour(v)}},
      yAxis: {type: 'value', scale: true, ...axisStyle(), axisLine: {show: false}, splitNumber: 4,
        axisLabel: {color: css('--faint'), fontSize: 11, fontFamily: 'Inter, sans-serif'}},
      series: [
        {name: 'p10', type: 'line', data: lo, stack: 'band', symbol: 'none', lineStyle: {opacity: 0}, step: 'end', tooltip: {show: false}},
        {name: 'p10–p90 range', type: 'line', data: span, stack: 'band', symbol: 'none', lineStyle: {opacity: 0}, step: 'end',
          areaStyle: {color: css('--band'), opacity: 1}, itemStyle: {color: css('--band')}, tooltip: {show: false}},
        {name: 'Same as yesterday', type: 'line', data: rows.map(r => r.naive), symbol: 'none', step: 'end',
          lineStyle: {color: css('--faint'), width: 1.5, type: 'dotted'}, itemStyle: {color: css('--faint')}},
        {name: 'Timestral median', type: 'line', data: rows.map(r => r.p50), symbol: 'none', step: 'end',
          lineStyle: {color: css('--forecast'), width: 2, type: 'dashed'}, itemStyle: {color: css('--forecast')}},
        {name: 'Auction result', type: 'line', data: rows.map(r => r.actual), symbol: 'none', step: 'end',
          lineStyle: {color: css('--ink'), width: 2}, itemStyle: {color: css('--ink')}},
      ],
    });
  }

  const SCENARIOS = {
    'missing-deadline': 'No deadline given, so the agent must ask',
    'single-job': 'One 12 h job that may pause up to three times',
    'demo-blackout': 'The demo request: a blackout and a Monday deadline',
    'three-jobs-with-order': 'Three jobs, one of which must follow another',
    'no-interruption': 'An 8 h evaluation that must not be split',
    'impossible-window': '30 h of work in 10 h: must not draft, must ask',
    'other-zone': 'A cluster in Germany: must plan on DE-LU prices',
    'idle-hardware': 'Rented GPUs: waiting must pay for itself',
    'carbon-preference': 'Prefers low-carbon hours at a small cost',
    'missing-power': 'No power given: must assume 100 kW and say so',
  };
  const NOT_CHECKS = new Set(['tool_errors', 'confirmation_turns', 'run_cost_usd', 'run_latency_s', 'reply_clarity_llm', 'all_checks_passed']);
  const checkName = key => cap(key.replace(/_/g, ' '));

  function evalsSection(ev) {
    if (!ev || !ev.items) return unavailable('Agent evaluation', 'no evaluation run on the server');
    const run = ev.run || {};
    const items = ev.items;
    const passed = items.filter(i => (i.scores || {}).all_checks_passed === 1).length;
    const base = ev.experiment_url ? ev.experiment_url.split('/experiments')[0].split('/datasets')[0] : null;
    const link = ev.experiment_url ? `<a class="ev-link" href="${esc(ev.experiment_url)}" target="_blank" rel="noopener">Open in Langfuse <span aria-hidden="true">↗</span></a>` : '';
    const sub = `${items.length} operator requests sent through the full agent team on live prices. Code checks the behaviour, every constraint, and that each number in the reply comes from a tool; a Mistral judge scores clarity. Run <span class="mono">${esc(ev.run_name || '—')}</span>.`;
    const clarity = run.mean_reply_clarity_llm;
    return `<section class="ev-section">
      ${sectionHead(3, 'Agent evaluation in Langfuse', sub, link)}
      <div class="ev-tiles">
        ${tile(`${passed}<small> / ${items.length}</small>`, 'Scenarios passing every check', passed === items.length ? 'No failed check' : `${items.length - passed} with a failed check`, 'ev-tile-lead')}
        ${tile(isNum(run.mean_run_cost_usd) ? `$${num(run.mean_run_cost_usd, 3)}` : '—', 'Average cost per request', isNum(run.total_cost_usd) ? `$${num(run.total_cost_usd, 2)} for the whole run` : '')}
        ${tile(isNum(run.mean_run_latency_s) ? `${num(run.mean_run_latency_s, 1)}<small> s</small>` : '—', 'Average time per request', 'From request to reply')}
        ${tile(isNum(clarity) ? num(clarity, 2) : '—', 'Reply clarity, LLM judge', 'Scored 0 to 1; reported, not a gate')}
      </div>
      <section class="pg-card ev-card ev-flush">
        <div class="pg-scroll"><table class="pg-table ev-table ev-evals">
          <thead><tr><th>Scenario</th><th>Checks</th><th class="r">Clarity</th><th class="r">Cost</th><th class="r">Time</th><th class="r">Trace</th></tr></thead>
          <tbody>${items.map(i => {
            const s = i.scores || {};
            const checks = Object.entries(s).filter(([k, v]) => !NOT_CHECKS.has(k) && isNum(v));
            const ok = checks.filter(([, v]) => v >= 1).length;
            const failed = Object.entries(i.failed || {});
            const allOk = s.all_checks_passed === 1;
            return `<tr>
              <td><div class="ev-scn"><b>${esc(SCENARIOS[i.scenario] || i.scenario)}</b><span class="mono">${esc(i.scenario)}</span></div>
                ${failed.length ? `<div class="pg-failed">${failed.map(([k, v]) => `${esc(k)}: ${esc(v)}`).join('<br>')}</div>` : ''}${i.error ? `<div class="pg-failed">${esc(i.error)}</div>` : ''}</td>
              <td><div class="ev-checks"><span class="ev-dots">${checks.map(([k, v]) => `<i class="${v >= 1 ? 'ok' : 'bad'}" title="${esc(checkName(k))}: ${v >= 1 ? 'passed' : 'failed'}"></i>`).join('')}</span>
                <span class="${allOk ? 'pg-good' : 'pg-bad'} ev-strong">${ok}/${checks.length}</span></div></td>
              <td class="r ${isNum(s.reply_clarity_llm) && s.reply_clarity_llm < 1 ? 'ev-warn' : ''}">${isNum(s.reply_clarity_llm) ? num(s.reply_clarity_llm, 2) : '—'}</td>
              <td class="r">${isNum(s.run_cost_usd) ? `$${num(s.run_cost_usd, 3)}` : '—'}</td>
              <td class="r">${isNum(s.run_latency_s) ? `${num(s.run_latency_s, 1)} s` : '—'}</td>
              <td class="r">${base && i.trace_id ? `<a class="ev-link" href="${esc(`${base}/traces/${i.trace_id}`)}" target="_blank" rel="noopener">Open ↗</a>` : '—'}</td></tr>`;
          }).join('')}</tbody></table></div>
        <p class="ev-note">Each dot is one code check (hover for its name). Clarity is a Mistral judge's score from 0 to 1, shown for information; it does not decide pass or fail.</p>
      </section></section>`;
  }

  // ======================= Zones =======================
  async function renderZones(el, opts = {}) {
    el.innerHTML = loading('Forecasting 14 zones…');
    let data;
    try {
      data = opts.cached && lastData.zones ? lastData.zones : await request('/api/zones?hours=48');
      lastData.zones = data;
    } catch (error) {
      el.innerHTML = unavailable('Zones', error.message);
      return;
    }
    const zones = (data.zones || []).filter(z => z.rows && z.rows.length);
    if (!zones.length) { el.innerHTML = unavailable('Zones', 'no zone data returned'); return; }
    const times = zones[0].rows.map(r => r.t);
    const windows = zones.map(z => cheapestWindow(z, 4)).filter(Boolean).sort((a, b) => a.avg - b.avg);
    el.innerHTML = `
      <div class="pg-head"><div><h2>Zones</h2><p class="pg-sub">Day-ahead price for the next 48 hours in 14 European zones, from ${esc(fmtTime(data.as_of))} Paris time. Solid cells are published by the auction; faded cells are Timestral's median forecast.</p></div></div>
      <div class="pg-zones">
        <section class="pg-card"><h3>Price by zone and hour</h3>
          <div class="pg-legend"><span><i class="pg-swatch"></i>published</span><span><i class="pg-swatch pg-faded"></i>forecast (Timestral p50)</span><span>€/MWh, one colour scale for every zone</span></div>
          <div class="pg-chart" id="pg-heat" style="height:${Math.max(360, zones.length * 28 + 90)}px"></div></section>
        <section class="pg-card"><h3>Cheapest 4-hour window per zone</h3>
          <p class="pg-sub">Average price over the best consecutive 4 hours in the next 48. Click a zone to plan there.</p>
          <ol class="pg-rank">${windows.map((w, k) => `<li class="pg-rank-go" data-zone="${esc(w.zone)}" tabindex="0" title="Plan in ${esc(w.zone)}"><span class="pg-rank-n num">${k + 1}</span>
            <div><b>${esc(w.zone)}</b><div class="pg-sub">${esc(fmtHour(w.start))}–${esc(fmtHour(w.end).split(' ').pop())}</div></div>
            <div class="r"><b class="num">${num(w.avg)}</b><div class="pg-sub">€/MWh · ${esc(w.kind)}</div></div></li>`).join('')}</ol></section>
      </div>`;
    drawHeat(el.querySelector('#pg-heat'), zones, times);
    el.querySelectorAll('.pg-rank-go').forEach(li => {
      const go = () => {
        const select = document.getElementById('zone');
        if (select && [...select.options].some(o => o.value === li.dataset.zone)) {
          select.value = li.dataset.zone;
          select.dispatchEvent(new Event('change'));
        }
        location.hash = '#schedule';
      };
      li.addEventListener('click', go);
      li.addEventListener('keydown', e => { if (e.key === 'Enter') go(); });
    });
  }
  function cheapestWindow(zone, hours) {
    const rows = zone.rows;
    let best = null;
    for (let i = 0; i + hours <= rows.length; i++) {
      const slice = rows.slice(i, i + hours);
      if (slice.some(r => r.p50 === null || r.p50 === undefined)) continue;
      const avg = slice.reduce((s, r) => s + r.p50, 0) / hours;
      if (!best || avg < best.avg) {
        const kinds = new Set(slice.map(r => r.kind));
        const kind = kinds.size === 1 ? (kinds.has('forecast') ? 'forecast' : 'published') : 'published + forecast';
        const end = new Date(new Date(slice[hours - 1].t).getTime() + 3600e3).toISOString();
        best = {zone: zone.zone, start: slice[0].t, end, avg, kind};
      }
    }
    return best;
  }
  function drawHeat(dom, zones, times) {
    const c = chart(dom);
    const values = [];
    zones.forEach((z, y) => z.rows.forEach((r, x) => {
      if (r.p50 === null || r.p50 === undefined) return;
      values.push({value: [x, y, Math.round(r.p50 * 10) / 10],
        itemStyle: r.kind === 'forecast' ? {opacity: 0.55} : undefined, kind: r.kind});
    }));
    const sorted = values.map(v => v.value[2]).sort((a, b) => a - b);
    const q = p => sorted[Math.min(sorted.length - 1, Math.max(0, Math.round(p * (sorted.length - 1))))];
    const dark = root.dataset.theme === 'dark';
    c.setOption({
      animation: false,
      grid: {left: 76, right: 16, top: 8, bottom: 64},
      tooltip: {...tooltipStyle(), formatter: p => {
        const [x, y, v] = p.data.value;
        return `<b>${esc(zones[y].zone)}</b> · ${esc(fmtTime(times[x]))}<br>${num(v)} €/MWh · ${esc(p.data.kind)}`;
      }},
      xAxis: {type: 'category', data: times, ...axisStyle(), splitArea: {show: false},
        axisLabel: {...axisStyle().axisLabel, interval: 5, formatter: v => fmtHour(v)}},
      yAxis: {type: 'category', inverse: true, data: zones.map(z => z.zone), ...axisStyle(),
        axisLabel: {...axisStyle().axisLabel, color: css('--ink'), fontFamily: 'IBM Plex Mono, monospace'}},
      visualMap: {min: q(0.02), max: q(0.98), calculable: false, orient: 'horizontal', left: 'center', bottom: 4,
        itemWidth: 12, itemHeight: 180, text: ['dear', 'cheap'], textStyle: {color: css('--muted')},
        inRange: {color: dark ? ['#0F766E', '#14B8A6', '#FCD34D', '#F97316', '#DC2626'] : ['#0F766E', '#5EEAD4', '#FDE68A', '#F59E0B', '#B91C1C']}},
      series: [{type: 'heatmap', data: values, progressive: 0,
        itemStyle: {borderColor: css('--card'), borderWidth: 1},
        emphasis: {itemStyle: {borderColor: css('--ink'), borderWidth: 1}}}],
    });
  }

  // ======================= entry point =======================
  async function render(name, el, opts = {}) {
    if (!el) return;
    current = {name, el};
    disposeCharts();
    el.classList.add('pg-page');
    if (!window.echarts && name !== 'review') {
      el.innerHTML = unavailable(name, 'the charting library did not load');
      return;
    }
    try {
      if (name === 'review') await renderReview(el);
      else if (name === 'evidence') await renderEvidence(el, opts);
      else if (name === 'zones') await renderZones(el, opts);
      else el.innerHTML = unavailable(name, 'unknown page');
    } catch (error) {
      el.innerHTML = unavailable(name, error.message || String(error));
      console.error(error);
    }
  }
  window.GFPages = {render};
  // app.js may have routed before this file loaded (it is included first): render the
  // secondary page that is already showing its placeholder.
  const initial = location.hash.slice(1);
  if (['review', 'evidence', 'zones'].includes(initial)) {
    const el = document.getElementById('page-' + initial);
    if (el && !el.hidden) render(initial, el);
  }
})();
