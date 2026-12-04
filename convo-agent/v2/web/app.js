// v2: the browser calls the Orkes API Gateway directly. One POST runs convo_v1_chat_turn once.
//
// The page keeps three things in localStorage: the session id, the last completed execution id and the
// transcript it shows. The memory the LLM uses lives in Orkes (the workflow's history), exactly as in v1.
// Inside the demo site, site.js adds the site header, sign-in and tour challenges, and the steps panel reads the
// execution through the site; on its own (python -m v2.serve) the page needs nothing but the gateway.

const STORE = 'convo-v2';
const cfg = window.CONVO || {};
const SITE = typeof Site !== 'undefined' && Site ? Site : null;
const $ = (id) => document.getElementById(id);
const SUGGESTIONS = ['My client is 55 and wants to retire at 62.', 'How many years does she have left?',
                     'What should she think about before retiring?'];
const TYPE = {SWITCH: 'Switch', GET_WORKFLOW: 'Get Workflow', INLINE: 'Inline', LLM_CHAT_COMPLETE: 'LLM'};

let state = load();
let last = null;  // the last request, for the panel

function fresh() {
  return {sessionId: 'v2-' + crypto.randomUUID().slice(0, 8), prev: '', transcript: []};
}
function load() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORE));
    if (saved && saved.sessionId) return saved;
  } catch (e) { /* no storage or bad JSON: start fresh */ }
  return fresh();
}
function save() {
  try { localStorage.setItem(STORE, JSON.stringify(state)); } catch (e) { /* page still works */ }
}

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const inline = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
function markdown(text) {
  return String(text || '').split(/\n{2,}/).map((block) => {
    const lines = block.split('\n');
    if (lines.every((l) => /^\s*[-*] /.test(l))) return '<ul>' + lines.map((l) => `<li>${inline(l.replace(/^\s*[-*] /, ''))}</li>`).join('') + '</ul>';
    return `<p>${lines.map(inline).join('<br>')}</p>`;
  }).join('');
}
const execUrl = (id) => (cfg.uiUrl ? cfg.uiUrl + '/execution/' + id : '');
const sparkle = '<svg class="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke-width="1.7" stroke="currentColor"><path stroke-linecap="round" stroke-linejoin="round" d="M9.8 15.9 9 18.8l-.8-2.9a4.5 4.5 0 0 0-3.1-3.1L2.2 12l2.9-.8a4.5 4.5 0 0 0 3.1-3.1L9 5.2l.8 2.9a4.5 4.5 0 0 0 3.1 3.1l2.9.8-2.9.8a4.5 4.5 0 0 0-3.1 3.1ZM18.3 8.7 18 9.8l-.3-1.1a3.4 3.4 0 0 0-2.4-2.4L14.2 6l1.1-.3a3.4 3.4 0 0 0 2.4-2.4L18 2.2l.3 1.1a3.4 3.4 0 0 0 2.4 2.4l1.1.3-1.1.3a3.4 3.4 0 0 0-2.4 2.4Z"/></svg>';

// ---------------------------------------------------------------------------------------------- the chat
function render(extra = '') {
  const parts = [];
  if (!state.transcript.length && !extra) {
    parts.push(`<div class="fade-in mx-auto flex max-w-2xl flex-col items-center px-4 py-12 text-center">
        <div class="brand-grad grid h-14 w-14 place-items-center rounded-2xl text-white shadow-lg">${sparkle.replace('h-4 w-4', 'h-7 w-7')}</div>
        <h2 class="mt-5 text-3xl font-bold">A chat page with <span class="brand-text">no backend</span></h2>
        <p class="mt-2 text-lg text-ink-600">Each message goes from this page straight to the Orkes API Gateway, which runs the v1
          workflow. The memory lives in Orkes.</p>
        <div class="mt-6 flex flex-wrap justify-center gap-2">${SUGGESTIONS.map((s) => `<button type="button" data-say="${esc(s)}"
          class="rounded-full bg-white px-4 py-2 text-sm text-ink-700 shadow-sm ring-1 ring-ink-200 hover:text-brand-500 hover:ring-brand-300">${esc(s)}</button>`).join('')}</div>
        ${cfg.gatewayUrl ? '' : '<p class="mt-6 rounded-xl bg-bad-50 px-4 py-2 text-sm text-bad-700">No gateway settings: start the page with python -m v2.serve (or the demo site).</p>'}
      </div>`);
  }
  if (state.transcript.length && !extra) {
    parts.push('<div class="text-center text-xs text-ink-400">Continuing this conversation from Orkes. "New chat" starts over.</div>');
  }
  for (const m of state.transcript) {
    if (m.role === 'user') {
      parts.push(`<div class="fade-in flex justify-end"><div class="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-brand-500 px-4 py-2.5 text-white shadow-sm">${esc(m.message)}</div></div>`);
    } else {
      parts.push(`<div class="fade-in flex items-start gap-3">
          <div class="brand-grad mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-full text-white">${sparkle}</div>
          <div class="min-w-0 max-w-[85%]"><div class="md rounded-2xl rounded-tl-md bg-white px-4 py-3 leading-relaxed text-ink-800 shadow-sm ring-1 ring-ink-200">${markdown(m.message)}</div>
            ${m.executionId && execUrl(m.executionId) ? `<a href="${esc(execUrl(m.executionId))}" target="_blank" rel="noopener" class="mt-1 inline-block px-1 text-xs text-ink-400 hover:text-brand-500">View in Orkes ↗</a>` : ''}</div></div>`);
    }
  }
  $('log').innerHTML = `<div class="mx-auto flex max-w-3xl flex-col gap-4 px-4 py-6 md:px-8">${parts.join('')}${extra}</div>`;
  $('log').scrollTop = $('log').scrollHeight;
}

// POST one turn to the gateway. Returns the workflow output {reply, history, executionId, ...} or throws.
async function callGateway(body) {
  const started = performance.now();
  last = {body, status: null, ms: null, executionId: null, error: null};
  drawRequest(true);
  let res;
  try {
    res = await fetch(cfg.gatewayUrl, {
      method: 'POST',
      headers: {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + cfg.gatewayKey},
      body: JSON.stringify(body),
    });
  } catch (e) {
    Object.assign(last, {error: 'Could not reach the gateway (network or CORS).', ms: Math.round(performance.now() - started)});
    drawRequest(false);
    throw new Error(last.error);
  }
  const text = await res.text();
  Object.assign(last, {status: res.status, ms: Math.round(performance.now() - started)});
  if (!res.ok) { last.error = text.slice(0, 200); drawRequest(false); throw new Error('Gateway returned ' + res.status + ': ' + text.slice(0, 200)); }
  const data = JSON.parse(text);
  const out = data.output || data;  // the gateway returns the bare workflow output
  last.executionId = out.executionId;
  last.restored = out.restored;
  drawRequest(false);
  if (!out.reply || !out.executionId) throw new Error('The turn did not complete: ' + text.slice(0, 200));
  return out;
}

async function send(message) {
  $('message').disabled = $('send').disabled = true;
  state.transcript.push({role: 'user', message});
  render('<div class="fade-in flex items-start gap-3"><div class="brand-grad grid h-8 w-8 shrink-0 place-items-center rounded-full text-white">'
         + sparkle + '</div><div class="dots rounded-2xl rounded-tl-md bg-white px-4 py-3.5 shadow-sm ring-1 ring-ink-200"><span></span><span></span><span></span></div></div>');
  try {
    const out = await callGateway({sessionId: state.sessionId, prevExecutionId: state.prev, message});
    state.transcript.push({role: 'assistant', message: out.reply, executionId: out.executionId});
    state.prev = out.executionId;  // move the pointer only after a completed turn
    save();
    render();
    showSteps(out.executionId);
    if (SITE) { await SITE.refreshProgress(); await checkChallenge(); }
  } catch (err) {
    state.transcript.pop();
    render(`<div class="fade-in flex items-center gap-3 rounded-xl bg-bad-50 px-4 py-3 text-sm text-bad-700 ring-1 ring-bad-100">${esc(err.message)}
        <button type="button" data-retry="${esc(message)}" class="ml-auto rounded-lg bg-white px-3 py-1 font-semibold ring-1 ring-bad-100">Retry</button></div>`);
  } finally {
    $('message').disabled = $('send').disabled = false;
    $('message').focus();
  }
}

// ---------------------------------------------------------------------------------------------- the request panel
function drawRequest(sending) {
  document.body.classList.toggle('sending', !!sending);
  if (!last) {
    $('request').innerHTML = `<div class="rounded-2xl bg-ink-50 p-4 text-sm text-ink-500 ring-1 ring-ink-200">Send a message: the request and the
        gateway's answer appear here.</div>`;
    return;
  }
  let url;
  try { url = new URL(cfg.gatewayUrl); } catch (e) { url = {host: '', pathname: cfg.gatewayUrl || ''}; }
  const key = cfg.gatewayKey ? '••••' + cfg.gatewayKey.slice(-4) : '(none)';
  const body = {...last.body, prevExecutionId: last.body.prevExecutionId ? last.body.prevExecutionId.slice(0, 8) + '…' : ''};
  const status = sending ? '<span class="rounded-full bg-brand-50 px-2.5 py-0.5 text-xs font-semibold text-brand-600">sending…</span>'
    : last.error ? `<span class="rounded-full bg-bad-100 px-2.5 py-0.5 text-xs font-semibold text-bad-700">${last.status || 'failed'}</span>`
    : `<span class="rounded-full bg-ok-100 px-2.5 py-0.5 text-xs font-semibold text-ok-700">${last.status} OK</span>`;
  $('request').innerHTML = `<div class="fade-in overflow-hidden rounded-2xl ring-1 ring-ink-200">
      <div class="bg-ink-900 p-4 font-mono text-xs leading-relaxed text-ink-100">
        <div><span class="font-bold text-aqua-400">POST</span> ${esc(url.pathname)}</div>
        <div class="text-ink-400">Host: ${esc(url.host)}</div>
        <div class="text-ink-400">Origin: ${esc(location.origin)}</div>
        <div class="text-ink-400">Authorization: Bearer ${esc(key)}</div>
        <div class="text-ink-400">Content-Type: application/json</div>
        <pre class="code mt-3 text-ink-100">${esc(JSON.stringify(body, null, 2))}</pre>
      </div>
      <div class="flex flex-wrap items-center gap-2 bg-white px-4 py-3 text-sm">
        ${status}
        ${last.executionId ? `<span class="text-ink-500">· memory: ${last.restored ? 'previous turn' : 'new conversation'}</span>` : ''}
        ${last.executionId && execUrl(last.executionId) ? `<a href="${esc(execUrl(last.executionId))}" target="_blank" rel="noopener" class="ml-auto font-semibold text-brand-500 hover:underline">Execution ↗</a>` : ''}
      </div>
      ${last.error ? `<div class="border-t border-bad-100 bg-bad-50 px-4 py-2 text-xs text-bad-700">${esc(last.error)}</div>` : ''}
    </div>`;
}

// Inside the demo site: the steps of the execution the gateway ran (read through the site, not part of the chat).
async function showSteps(executionId) {
  if (!SITE || !executionId) return;
  try {
    const ex = await SITE.api('GET', '/api/console/v1/execution/' + encodeURIComponent(executionId));
    $('steps-box').classList.remove('hidden');
    $('steps').innerHTML = ex.steps.map((s) => {
      const dot = {done: 'bg-ok-500', running: 'bg-brand-400', failed: 'bg-bad-500'}[s.status] || 'bg-ink-200';
      const dim = s.status === 'skipped' || s.status === 'pending';
      return `<li class="flex items-center gap-3 rounded-lg px-2 py-1" style="margin-left:${s.depth * 18}px" title="${esc(s.description)}">
          <span class="h-2.5 w-2.5 shrink-0 rounded-full ${dot}"></span>
          <span class="min-w-0 flex-1 truncate text-sm ${dim ? 'text-ink-400' : 'text-ink-800'}">${esc(s.label)}${s.status === 'skipped' ? ' <span class="text-xs">(skipped)</span>' : ''}</span>
          <span class="shrink-0 rounded bg-ink-100 px-1.5 text-[11px] font-semibold text-ink-500">${esc(TYPE[s.type] || s.type)}</span>
          <span class="w-12 shrink-0 text-right text-xs tabular-nums text-ink-400">${s.ms != null ? (s.ms >= 1000 ? (s.ms / 1000).toFixed(1) + ' s' : s.ms + ' ms') : ''}</span></li>`;
    }).join('');
  } catch (e) { /* the panel is extra; the chat works without it */ }
}

async function checkChallenge() {
  if (!SITE || !SITE.name() || !state.prev) return;
  try { await SITE.api('POST', '/api/progress/' + encodeURIComponent(SITE.name()) + '/v2', {executionId: state.prev}); } catch (e) { /* best effort */ }
  await SITE.refreshProgress();
  SITE.challengeStrip('v2', $('challenges'));
}

// ---------------------------------------------------------------------------------------------- start
$('ask').addEventListener('submit', (e) => {
  e.preventDefault();
  const message = $('message').value.trim();
  if (!message) return;
  $('message').value = '';
  send(message);
});
$('message').addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); $('ask').requestSubmit(); }
});
document.addEventListener('click', (e) => {
  const say = e.target.closest('[data-say]');
  if (say) { $('message').value = say.dataset.say; $('message').focus(); }
  const retry = e.target.closest('[data-retry]');
  if (retry) send(retry.dataset.retry);
});
$('new-chat').onclick = () => { state = fresh(); save(); last = null; render(); drawRequest(false); $('steps-box').classList.add('hidden'); };

(async function start() {
  if (SITE) {
    SITE.header();
    $('home-link').classList.remove('hidden');
    $('home-sep').classList.remove('hidden');
    document.addEventListener('site:change', checkChallenge);
    try { await SITE.load(); await checkChallenge(); } catch (e) { /* tour is optional */ }
  } else {
    $('site-header').className = 'shrink-0 bg-brand-900 text-white';
    $('site-header').innerHTML = `<div class="flex items-center gap-3 px-4 py-3 md:px-6"><span class="brand-grad grid h-9 w-9 place-items-center rounded-xl">${sparkle.replace('h-4 w-4', 'h-5 w-5')}</span>
        <span class="leading-tight"><span class="block text-lg font-bold">Wealth Assistant</span><span class="text-xs text-brand-200">Powered by Orkes Conductor</span></span></div>`;
  }
  render();
  drawRequest(false);
  if (state.prev) showSteps(state.prev);
  $('message').focus();
})();
