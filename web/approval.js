/* GridFlex approval dialog, shared by the Schedule and Review pages.

   GF.openApproval(proposal, {onDone})  opens a modal with what would run, when, what it
   costs, the critic's checks and the drafted command, then asks for a named reviewer.
   Approve and Reject call the API; nothing is executed in the browser. `proposal` is a
   session proposal (expected_eur, review, job_spec...) or a row of GET /api/proposals
   (expected_total, run_now_total...); missing fields are shown as unavailable. */
(() => {
  'use strict';
  const GF = window.GF;
  if (!GF) return;
  const {api, fmt, esc} = GF;
  const isNum = v => typeof v === 'number' && isFinite(v);
  const HOUR = 3600e3;
  const cap = s => s ? s.charAt(0).toUpperCase() + s.slice(1) : s;
  const icons = () => { if (window.lucide) window.lucide.createIcons(); };

  const dlg = document.createElement('dialog');
  dlg.className = 'ap';
  dlg.setAttribute('aria-labelledby', 'ap-title');
  document.body.appendChild(dlg);
  let current = null;
  let onDone = null;
  let busy = false;

  dlg.addEventListener('click', e => { if (e.target === dlg && !busy) dlg.close(); });
  dlg.addEventListener('cancel', e => { if (busy) e.preventDefault(); });
  dlg.addEventListener('close', () => { document.body.classList.remove('ap-open'); });

  function norm(p) {
    const expected = p.expected_eur ?? (p.unit === '€' || !p.unit ? p.expected_total : null);
    const runNow = p.run_now_eur ?? (p.unit === '€' || !p.unit ? p.run_now_total : null);
    const saving = p.saving_eur ?? (isNum(expected) && isNum(runNow) ? runNow - expected : null);
    const chunks = (p.chunks || []).map(([a, b]) => [Date.parse(a), Date.parse(b)]).filter(([a, b]) => isNum(a) && isNum(b));
    const start = chunks.length ? Math.min(...chunks.map(c => c[0])) : (p.start ? Date.parse(p.start) : null);
    return {...p, expected, runNow, saving, chunks, start, review: p.review || null};
  }

  function runsHtml(chunks) {
    if (!chunks.length) return '<p class="ap-na">Run times unavailable.</p>';
    const total = chunks.reduce((s, [a, b]) => s + (b - a) / HOUR, 0);
    return `<ol class="ap-runs">${chunks.map(([a, b], i) => {
      const day = fmt.paris(new Date(a).toISOString()).slice(0, 10);
      const sameDay = fmt.paris(new Date(b - 1).toISOString()).slice(0, 10) === day;
      return `<li><span class="ap-run-n">${i + 1}</span><span class="ap-run-day">${esc(day)}</span>
        <span class="ap-run-t">${fmt.paris(new Date(a).toISOString(), false)} → ${sameDay ? '' : esc(fmt.paris(new Date(b).toISOString()).slice(0, 10)) + ' '}${fmt.paris(new Date(b).toISOString(), false)}</span>
        <span class="ap-run-h">${Math.round((b - a) / HOUR)} h</span></li>`;
    }).join('')}</ol>
    <div class="ap-runs-total">${chunks.length} run${chunks.length === 1 ? '' : 's'}, ${Math.round(total)} h in total</div>`;
  }

  function checkRow(label, value, detail) {
    const state = value === true ? 'ok' : value === false ? 'bad' : 'na';
    const icon = state === 'ok' ? 'check' : state === 'bad' ? 'x' : 'minus';
    return `<li class="ap-check ap-${state}"><i data-lucide="${icon}"></i><span>${label}</span>${detail ? `<em>${detail}</em>` : ''}</li>`;
  }

  function criticHtml(p) {
    const r = p.review;
    if (!r || !r.verdict) {
      return `<section class="ap-block"><h3>Risk critic</h3><p class="ap-na">The critic's checks are only kept for proposals drafted since the server started. The server still checks the deadline, the job order and the start time when you approve.</p></section>`;
    }
    const verdict = r.verdict === 'ok' ? '<span class="badge ok">Verdict: ok</span>'
      : r.verdict === 'ask_human' ? '<span class="badge warn">Verdict: asked the operator first</span>'
        : `<span class="badge">${esc(r.verdict)}</span>`;
    const idle = isNum(r.idle_hardware_eur)
      ? (r.idle_hardware_eur <= Math.max(0, p.saving ?? 0)) : null;
    const share = isNum(r.share_of_hours_forecast) ? `${Math.round(r.share_of_hours_forecast * 100)}% of hours on forecast prices` : null;
    const band = Array.isArray(r.p10_p90_eur_mwh) && r.p10_p90_eur_mwh.length === 2
      ? `p10–p90 ${fmt.price(r.p10_p90_eur_mwh[0])}–${fmt.price(r.p10_p90_eur_mwh[1])} €/MWh` : null;
    const text = r.critique || r.note || r.question;
    return `<section class="ap-block"><div class="ap-block-h"><h3>Risk critic</h3>${verdict}</div>
      <ul class="ap-checks">
        ${checkRow('Finishes before the deadline', r.deadline_respected)}
        ${checkRow('Avoids the blocked hours', r.blackouts_respected)}
        ${checkRow('Keeps the job order', r.dependency_respected, r.dependency_respected === null || r.dependency_respected === undefined ? 'no dependency' : '')}
        ${checkRow('Waiting hardware costs less than it saves', idle, idle === null ? 'no idle cost given' : `idle ${fmt.eur(r.idle_hardware_eur)}`)}
      </ul>
      ${share || band ? `<div class="ap-facts">${[share, band].filter(Boolean).map(esc).join(' · ')}</div>` : ''}
      ${text ? `<p class="ap-critique">${esc(text)}</p>` : ''}</section>`;
  }

  function fig(label, value, cls = '') {
    return `<div class="ap-fig ${cls}"><span>${label}</span><b>${value}</b></div>`;
  }

  function render(p) {
    const color = GF.jobColor(isNum(p.color) ? p.color : 0);
    const pending = p.status === 'proposed';
    const started = isNum(p.start) && p.start <= Date.now();
    const canDecide = pending && !started;
    const energy = isNum(p.energy_mwh) ? `${p.energy_mwh.toLocaleString('en-GB', {maximumFractionDigits: 2})} MWh` : null;
    const meta = [
      p.deadline ? `<span>Deadline <b>${esc(fmt.paris(p.deadline))}</b></span>` : null,
      isNum(p.power_kw) ? `<span><b>${esc(p.power_kw)}</b> kW</span>` : null,
      energy ? `<span><b>${energy}</b></span>` : null,
      p.after ? `<span>Runs after <b>${esc(p.after)}</b>, which must be approved first</span>` : null,
    ].filter(Boolean).join('<span class="ap-dot">·</span>');
    const runs = p.chunks.length;
    const who = GF.reviewer();
    let notice = '';
    if (!pending) notice = `<div class="ap-notice">This proposal is <b>${esc(p.status || 'unknown')}</b>; there is nothing left to decide.</div>`;
    else if (started) notice = '<div class="ap-notice ap-notice-bad">Its first hour has already started, so the server will refuse approval. Ask the agent for a fresh plan.</div>';
    dlg.innerHTML = `<div class="ap-inner">
      <header class="ap-head">
        <div class="ap-head-text">
          <div class="ap-eyebrow">Human approval</div>
          <h2 id="ap-title"><span class="swatch" style="background:${color}"></span>${esc(p.job || 'Unnamed job')}
            <span class="chip status-${esc(p.status)}">${esc(cap(p.status || 'unknown'))}</span></h2>
          <p class="ap-sub">${esc(p.option || '')} option · <span class="mono">${esc(p.proposal_id)}</span></p>
        </div>
        <button type="button" class="icon-btn" data-ap="close" aria-label="Close"><i data-lucide="x"></i></button>
      </header>
      <div class="ap-body">
        ${notice}
        <div class="ap-figs">
          ${fig('Expected cost', fmt.eur(p.expected))}
          ${fig('If prices land high (p90)', fmt.eur(p.p90_eur))}
          ${fig('If it ran now', fmt.eur(p.runNow))}
          ${fig('Expected saving', fmt.eur(p.saving), isNum(p.saving) && p.saving >= 0.5 ? 'ap-good' : '')}
        </div>
        <section class="ap-block"><h3>When it would run <span class="ap-h-note">Paris time</span></h3>
          ${runsHtml(p.chunks)}
          ${meta ? `<div class="ap-meta">${meta}</div>` : ''}</section>
        ${criticHtml(p)}
        ${p.rationale ? `<section class="ap-block"><h3>Why the agent chose it</h3><p class="ap-rationale">${esc(p.rationale)}</p></section>` : ''}
        ${p.job_spec ? `<details class="ap-spec"><summary>Drafted scheduler command</summary><pre>${esc(p.job_spec)}</pre></details>` : ''}
        ${canDecide ? `<div class="ap-effect"><i data-lucide="shield-check"></i><p>Approving writes ${runs ? `these ${runs} run${runs === 1 ? '' : 's'}` : 'the runs'} to the sandbox job queue and records your name in the audit log and the Langfuse trace. Nothing else runs. The server refuses if the job order or the start time no longer holds.</p></div>
        <div class="ap-fields">
          <label>Reviewer name<input id="ap-reviewer" value="${esc(who)}" placeholder="Required" autocomplete="off"></label>
          <label>Note for the audit log<input id="ap-note" placeholder="Optional" autocomplete="off"></label>
        </div>` : ''}
        <div class="ap-msg" id="ap-msg" aria-live="polite"></div>
      </div>
      <footer class="ap-foot">
        <button type="button" class="btn" data-ap="close">${canDecide ? 'Cancel' : 'Close'}</button>
        ${canDecide ? `<span class="ap-spacer"></span>
        <button type="button" class="btn danger" data-ap="reject"><i data-lucide="x"></i>Reject</button>
        <button type="button" class="btn ok" data-ap="approve"><i data-lucide="check"></i>Approve and schedule</button>` : ''}
      </footer></div>`;
    icons();
    dlg.querySelectorAll('[data-ap]').forEach(b => b.addEventListener('click', () => act(b.dataset.ap)));
    const name = dlg.querySelector('#ap-reviewer');
    if (name) {
      name.addEventListener('input', () => {
        const nav = document.getElementById('reviewer');
        if (nav) { nav.value = name.value; nav.dispatchEvent(new Event('input')); }
        name.classList.remove('ap-invalid');
      });
      name.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); act('approve'); } });
    }
  }

  async function act(what) {
    if (what === 'close') { if (!busy) dlg.close(); return; }
    const nameEl = dlg.querySelector('#ap-reviewer');
    const msg = dlg.querySelector('#ap-msg');
    const name = (nameEl && nameEl.value || '').trim();
    if (!name) {
      msg.textContent = 'Enter your name: every decision is signed.';
      msg.className = 'ap-msg ap-bad';
      nameEl.classList.add('ap-invalid');
      nameEl.focus();
      return;
    }
    const note = (dlg.querySelector('#ap-note') || {}).value || '';
    busy = true;
    dlg.querySelectorAll('.ap-foot button').forEach(b => { b.disabled = true; });
    msg.className = 'ap-msg';
    msg.textContent = what === 'approve' ? 'Approving…' : 'Rejecting…';
    try {
      const res = await api(`/api/proposals/${encodeURIComponent(current.proposal_id)}/${what}`, {body: {reviewer: name, note}});
      busy = false;
      await renderDone(res.status || (what === 'approve' ? 'approved' : 'rejected'), name);
      if (onDone) { try { onDone(res); } catch (e) { console.error(e); } }
    } catch (e) {
      busy = false;
      msg.textContent = `Refused by the server: ${e.message}`;
      msg.className = 'ap-msg ap-bad';
      dlg.querySelectorAll('.ap-foot button').forEach(b => { b.disabled = false; });
      if (onDone) { try { onDone(null); } catch (_) { /* ignore */ } }
    }
  }

  async function renderDone(status, name) {
    const good = status === 'executed' || status === 'approved';
    let events = [];
    try { events = await api(`/api/proposals/${encodeURIComponent(current.proposal_id)}/events`); } catch (_) { /* shown as unavailable */ }
    const runs = current.chunks.length;
    dlg.innerHTML = `<div class="ap-inner">
      <header class="ap-head"><div class="ap-head-text"><div class="ap-eyebrow">Human approval</div>
        <h2 id="ap-title">${esc(current.job || '')}</h2></div>
        <button type="button" class="icon-btn" data-ap="close" aria-label="Close"><i data-lucide="x"></i></button></header>
      <div class="ap-body">
        <div class="ap-done ${good ? 'ap-done-ok' : 'ap-done-no'}">
          <span class="ap-done-icon"><i data-lucide="${good ? 'check' : 'x'}"></i></span>
          <div><b>${good ? `Approved and scheduled` : 'Rejected'}</b>
          <p>${good ? `${runs ? `${runs} run${runs === 1 ? ' is' : 's are'}` : 'The runs are'} in the sandbox job queue, signed by ${esc(name)}.` : `Signed by ${esc(name)}. Nothing was scheduled.`}</p></div>
        </div>
        <section class="ap-block"><h3>Audit trail</h3>
          ${events.length ? `<ol class="ap-events">${events.map(e => `<li><span class="chip status-${esc(e.event)}">${esc(cap(e.event))}</span>
            <span class="num">${esc(fmt.paris(e.at))}</span><span class="ap-actor">${esc(e.actor || '')}${e.note ? ` · ${esc(e.note)}` : ''}</span></li>`).join('')}</ol>`
            : '<p class="ap-na">Events unavailable.</p>'}</section>
      </div>
      <footer class="ap-foot"><a class="btn" href="#review" data-ap="close">Open the review log</a><span class="ap-spacer"></span>
        <button type="button" class="btn primary" data-ap="close">Done</button></footer></div>`;
    icons();
    dlg.querySelectorAll('[data-ap]').forEach(b => b.addEventListener('click', () => act('close')));
    dlg.querySelector('.btn.primary').focus();
  }

  GF.openApproval = (proposal, opts = {}) => {
    current = norm(proposal);
    onDone = opts.onDone || null;
    busy = false;
    render(current);
    document.body.classList.add('ap-open');
    dlg.showModal();
    const name = dlg.querySelector('#ap-reviewer');
    const approve = dlg.querySelector('[data-ap="approve"]');
    (name && !name.value ? name : approve || dlg.querySelector('[data-ap="close"]')).focus({preventScroll: true});
    const top = () => { const body = dlg.querySelector('.ap-body'); if (body) body.scrollTop = 0; };
    top();
    requestAnimationFrame(top);
    setTimeout(top, 60);
  };
})();
