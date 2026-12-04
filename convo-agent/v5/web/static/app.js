// Wealth Assistant page. The browser talks only to v5/web/server.py; the server talks to Orkes.
// The conversation lives on Orkes (one long-running agent execution per conversation). The page keeps just
// your name in localStorage, so signing in again with the same name picks up the same conversation.

const $ = (id) => document.getElementById(id);
const NAME_KEY = 'convo-name';  // shared with the demo site (same origin)
const FLAVOR_KEY = 'convo-v5-flavor';
const ADVISORS = [{id: 'priya.nair', name: 'Priya Nair'}, {id: 'daniel.okafor', name: 'Daniel Okafor'}];
// Starter cards. Each stands on its own, names a client from the demo data, and says what it shows.
// `follow` are follow-up chips offered after the assistant answers that card.
const SUGGESTIONS = [
  {kind: 'Ask', icon: 'chart', text: "How is Jane Doe's portfolio doing this year?", note: 'Live market prices',
   follow: ['Which of her holdings did best?', 'How much of it is in bonds?']},
  {kind: 'Ask', icon: 'user', text: 'Raj Patel is aggressive and Maria Gomez is conservative. Do their portfolios match?',
   note: 'Compares two clients', follow: ['What would you change for Raj?']},
  {kind: 'Ask', icon: 'clock', text: 'Jane Doe is 55 and wants to retire at 62. Is her current mix right for that?',
   note: 'Remembers what you tell it', follow: ['How many years does she have left?', 'What would you change?']},
  {kind: 'Act', icon: 'arrows', text: "Move $50,000 of Jane Doe's cash into bonds (BND).", note: "Needs Jane Doe's approval",
   follow: ['Send Jane Doe her latest statement.']},
  {kind: 'Act', icon: 'cart', text: 'Buy $5,000 of QQQ for Raj Patel.', note: "Needs an advisor's approval",
   follow: ["Is Raj's portfolio too concentrated in tech?"]},
  {kind: 'Act', icon: 'doc', text: 'Send Maria Gomez her latest statement.', note: 'Goes through right away',
   follow: ['How much cash is Maria holding?']},
  {kind: 'Act', icon: 'bank', text: "Transfer $2,000 from Tom Becker's account to his bank.",
   note: "Needs Tom Becker's approval, even under $10,000", follow: ["What's in Tom Becker's portfolio?"]},
];
const ACTIONS = {
  buy: {label: 'Buy', icon: 'cart'}, sell: {label: 'Sell', icon: 'tag'}, move_cash: {label: 'Move cash', icon: 'arrows'},
  transfer_out: {label: 'Transfer out', icon: 'bank'}, send_statement: {label: 'Send statement', icon: 'doc'},
};

// ---------------------------------------------------------------- icons (24px outline)
const PATHS = {
  sparkles: 'M9.8 15.9 9 18.8l-.8-2.9a4.5 4.5 0 0 0-3.1-3.1L2.2 12l2.9-.8a4.5 4.5 0 0 0 3.1-3.1L9 5.2l.8 2.9a4.5 4.5 0 0 0 3.1 3.1l2.9.8-2.9.8a4.5 4.5 0 0 0-3.1 3.1ZM18.3 8.7 18 9.8l-.3-1.1a3.4 3.4 0 0 0-2.4-2.4L14.2 6l1.1-.3a3.4 3.4 0 0 0 2.4-2.4L18 2.2l.3 1.1a3.4 3.4 0 0 0 2.4 2.4l1.1.3-1.1.3a3.4 3.4 0 0 0-2.4 2.4Z',
  send: 'M6 12 3.3 3.1a59.8 59.8 0 0 1 18.2 8.9 59.8 59.8 0 0 1-18.2 8.9L6 12Zm0 0h7.5',
  plus: 'M12 4.5v15m7.5-7.5h-15',
  logout: 'M15.8 9V5.3a2.3 2.3 0 0 0-2.3-2.3h-6A2.3 2.3 0 0 0 5.3 5.3v13.5a2.3 2.3 0 0 0 2.2 2.2h6a2.3 2.3 0 0 0 2.3-2.2V15M12 9l-3 3m0 0 3 3m-3-3h12.8',
  shield: 'M9 12.8 11.3 15 15 9.8m-3-7A12 12 0 0 1 3.6 6 12 12 0 0 0 3 9.8c0 5.6 3.8 10.3 9 11.6 5.2-1.3 9-6 9-11.6 0-1.3-.2-2.6-.6-3.8h-.2c-3.2 0-6.1-1.2-8.2-3.2Z',
  user: 'M15.8 6a3.8 3.8 0 1 1-7.5 0 3.8 3.8 0 0 1 7.5 0ZM4.5 20.1a7.5 7.5 0 0 1 15 0A17.9 17.9 0 0 1 12 21.8c-2.7 0-5.2-.6-7.5-1.7Z',
  clock: 'M12 6v6h4.5m4.5 0a9 9 0 1 1-18 0 9 9 0 0 1 18 0Z',
  chart: 'M10.5 6a7.5 7.5 0 1 0 7.5 7.5h-7.5V6ZM13.5 10.5H21A7.5 7.5 0 0 0 13.5 3v7.5Z',
  arrows: 'M7.5 21 3 16.5m0 0L7.5 12M3 16.5h13.5m0-13.5L21 7.5m0 0L16.5 12M21 7.5H7.5',
  cart: 'M2.3 3h1.4c.5 0 1 .4 1.1.9l.4 1.4M7.5 14.3a3 3 0 0 0-3 3h15.8M7.5 14.3h11.2c1.1-2.3 2.1-4.7 2.9-7.2-4.8-1.2-9.9-1.9-15.1-1.9M7.5 14.3 5.2 5.3M6 20.3a.8.8 0 1 1-1.5 0 .8.8 0 0 1 1.5 0Zm12.8 0a.8.8 0 1 1-1.5 0 .8.8 0 0 1 1.5 0Z',
  tag: 'M9.6 3H5.3A2.3 2.3 0 0 0 3 5.3v4.3c0 .6.2 1.2.7 1.6l9.6 9.6c.6.6 1.6.8 2.4.3a18 18 0 0 0 5.2-5.2c.5-.8.3-1.8-.3-2.4l-9.6-9.6A2.3 2.3 0 0 0 9.6 3ZM6 6h0',
  bank: 'M12 21v-8.3m0 8.3h8.3M12 21H3.8m16.5 0V10.5M3.8 21V10.5m0 0L12 3l8.3 7.5M7.5 12.8V18m9-5.2V18',
  doc: 'M19.5 14.3v-2.6a3.4 3.4 0 0 0-3.4-3.4h-1.5A1.1 1.1 0 0 1 13.5 7.1V5.6a3.4 3.4 0 0 0-3.4-3.4H8.3m0 12.8h7.5M8.3 18h3.7M10.5 2.3H5.6c-.6 0-1.1.5-1.1 1.1v17.2c0 .6.5 1.1 1.1 1.1h12.8c.6 0 1.1-.5 1.1-1.1V11.3a9 9 0 0 0-9-9Z',
  check: 'm4.5 12.8 6 6 9-13.5',
  x: 'M6 18 18 6M6 6l12 12',
  external: 'M13.5 6H5.3A2.3 2.3 0 0 0 3 8.3v10.4A2.3 2.3 0 0 0 5.3 21h10.4a2.3 2.3 0 0 0 2.3-2.3v-8.2M7.5 16.5 21 3m0 0h-5.3M21 3v5.3',
  inbox: 'M2.3 13.5h3.9c.9 0 1.6.5 2 1.2l.3.6c.4.7 1.2 1.2 2 1.2h3c.8 0 1.6-.5 2-1.2l.3-.6c.4-.7 1.1-1.2 2-1.2h3.9M2.3 13.9V18a2.3 2.3 0 0 0 2.2 2.3h15a2.3 2.3 0 0 0 2.3-2.3v-4.1c0-.2 0-.4-.1-.7L19.3 6a2.3 2.3 0 0 0-2.1-1.5H6.8c-1 0-1.8.6-2.1 1.5L2.3 13.2c-.1.3-.1.5-.1.7Z',
};
const icon = (name, cls = 'h-5 w-5') => `<svg class="${cls}" fill="none" viewBox="0 0 24 24" stroke-width="1.6" stroke="currentColor" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="${PATHS[name] || ''}"/></svg>`;

// ---------------------------------------------------------------- small helpers
let cfg = {uiUrl: '', flavors: []};
let name = '';
let flavor = '';
let lastJson = '';
let pollTimer = null;
let sendEpoch = 0;  // bumped on every send, so a poll that started before it can't wipe the new message
let focusId = '';
let data = {timeline: [], working: false, error: ''};

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const money = (n) => Number(n || 0).toLocaleString('en-US', {style: 'currency', currency: 'USD', maximumFractionDigits: 0});
const time = (ms) => (ms ? new Date(ms).toLocaleTimeString('en-US', {hour: 'numeric', minute: '2-digit'}) : '');
const initials = (s) => String(s || '?').trim().split(/\s+/).map((w) => w[0]).slice(0, 2).join('').toUpperCase();
const personName = (id) => String(id || '').split(/[._-]/).filter(Boolean).map((w) => w[0].toUpperCase() + w.slice(1)).join(' ');
const orkes = (path, label, cls = '') => cfg.uiUrl
  ? `<a href="${esc(cfg.uiUrl + path)}" target="_blank" rel="noopener" class="inline-flex items-center gap-1 hover:text-brand-500 ${cls}">${esc(label)}${icon('external', 'h-3 w-3')}</a>` : '';

function inline(s) {
  return esc(s).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/`([^`]+)`/g, '<code class="rounded bg-brand-50 px-1.5 py-0.5 text-[0.85em] font-semibold text-brand-600">$1</code>');
}
function markdown(text) {
  const out = [];
  const lines = String(text || '').split('\n');
  for (let i = 0; i < lines.length; i++) {
    if (/^\s*\|.*\|\s*$/.test(lines[i])) {
      const rows = [];
      while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) rows.push(lines[i++]);
      i--;
      const cells = (r) => r.trim().slice(1, -1).split('|').map((c) => c.trim());
      const body = rows.filter((r) => !/^\s*\|[\s:|-]+\|\s*$/.test(r));
      out.push('<table>' + body.map((r, n) => '<tr>' + cells(r).map((c) =>
        n === 0 ? `<th>${inline(c)}</th>` : `<td>${inline(c)}</td>`).join('') + '</tr>').join('') + '</table>');
    } else if (/^\s*[-*] /.test(lines[i])) {
      const items = [];
      while (i < lines.length && /^\s*[-*] /.test(lines[i])) items.push(lines[i++].replace(/^\s*[-*] /, ''));
      i--;
      out.push('<ul>' + items.map((t) => `<li>${inline(t)}</li>`).join('') + '</ul>');
    } else if (lines[i].trim()) {
      out.push(`<p>${inline(lines[i])}</p>`);
    }
  }
  return out.join('');
}

async function api(method, path, body) {
  const r = await fetch(path, {method, headers: {'Content-Type': 'application/json'}, body: body ? JSON.stringify(body) : undefined});
  const json = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof json.detail === 'string' ? json.detail : `Request failed (${r.status})`);
  return json;
}
const chatPath = (suffix = '') => 'api/chats/' + encodeURIComponent(name) + suffix + '?flavor=' + encodeURIComponent(flavor);

function toast(text, bad = false) {
  const el = document.createElement('div');
  el.className = `fade-in pointer-events-auto max-w-sm rounded-xl px-4 py-3 text-sm font-medium shadow-lg ring-1 ${bad ? 'bg-bad-50 text-bad-700 ring-bad-100' : 'bg-white text-ink-800 ring-ink-200'}`;
  el.textContent = text;
  $('toasts').appendChild(el);
  setTimeout(() => el.remove(), bad ? 6000 : 3500);
}

// ---------------------------------------------------------------- what an action looks like to a person
function approverName(a) {
  if (a.approverRole === 'OWNER') return a.clientName;
  return 'an advisor';
}
function view(a) {
  const decider = a.decidedBy ? personName(a.decidedBy) : (a.approverRole === 'OWNER' ? a.clientName : 'an advisor');
  switch (a.status) {
    case 'DECIDING': return {tone: 'muted', pill: 'Checking', line: 'Checking approval rules…'};
    case 'PENDING_APPROVAL': return {tone: 'warn', pill: 'Awaiting approval', line: `Waiting for ${approverName(a)}`};
    case 'EXECUTED': return a.approvalNeeded
      ? {tone: 'ok', pill: 'Done', line: `Approved by ${decider}`}
      : {tone: 'ok', pill: 'Done', line: 'No approval needed'};
    case 'REJECTED': return {tone: 'bad', pill: 'Declined', line: `Declined by ${decider}`};
    default: return {tone: 'bad', pill: 'Not completed', line: 'This request could not be completed'};
  }
}
const TONE = {
  muted: {pill: 'bg-ink-100 text-ink-600', ring: 'ring-ink-200', tint: 'bg-ink-100 text-ink-600'},
  warn: {pill: 'bg-warn-100 text-warn-700', ring: 'ring-warn-500/50', tint: 'bg-warn-50 text-warn-700'},
  ok: {pill: 'bg-ok-100 text-ok-700', ring: 'ring-ink-200', tint: 'bg-ok-50 text-ok-700'},
  bad: {pill: 'bg-bad-100 text-bad-700', ring: 'ring-ink-200', tint: 'bg-bad-50 text-bad-700'},
};
const title = (a) => (ACTIONS[a.action] || {label: a.action}).label;
const actionIcon = (a) => (ACTIONS[a.action] || {icon: 'shield'}).icon;
const pill = (v) => `<span class="whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold ${TONE[v.tone].pill}">${esc(v.pill)}</span>`;

// ---------------------------------------------------------------- conversation
function welcome() {
  const first = esc(name.split(/\s+/)[0]);
  const hour = new Date().getHours();
  const hello = hour < 12 ? 'Good morning' : hour < 18 ? 'Good afternoon' : 'Good evening';
  const card = (s) => `<button type="button" data-say="${esc(s.text)}" class="group flex w-full items-start gap-3 rounded-2xl bg-white p-4 text-left shadow-sm ring-1 ring-ink-200 transition hover:-translate-y-0.5 hover:shadow-md hover:ring-brand-300">
      <span class="grid h-9 w-9 shrink-0 place-items-center rounded-xl ${s.kind === 'Act' ? 'bg-aqua-50 text-aqua-700' : 'bg-brand-50 text-brand-500'}">${icon(s.icon)}</span>
      <span class="min-w-0"><span class="block leading-snug text-ink-800">${esc(s.text)}</span>
      <span class="mt-1 block text-sm ${s.kind === 'Act' ? 'text-aqua-700' : 'text-brand-500'}">${esc(s.note)}</span></span></button>`;
  const group = (kind, title) => `<div class="text-left">
      <div class="mb-2 px-1 text-xs font-semibold uppercase tracking-wide text-ink-500">${title}</div>
      <div class="space-y-3">${SUGGESTIONS.filter((s) => s.kind === kind).map(card).join('')}</div></div>`;
  return `<div class="fade-in mx-auto flex max-w-3xl flex-col items-center px-4 py-10 text-center md:py-16">
      <div class="brand-grad grid h-14 w-14 place-items-center rounded-2xl text-white shadow-lg shadow-brand-500/30">${icon('sparkles', 'h-7 w-7')}</div>
      <h1 class="mt-5 text-3xl font-bold">${hello}, <span class="brand-text">${first}</span></h1>
      <p class="mt-2 max-w-xl text-lg text-ink-600">Ask about any client's portfolio, or ask me to take care of something.
        Anything that needs sign-off goes to the right person automatically.</p>
      <div class="mt-8 grid w-full gap-6 md:grid-cols-2">${group('Ask', 'Ask about clients')}${group('Act', 'Take action')}</div></div>`;
}

function actionChip(a) {
  const v = view(a);
  return `<button type="button" data-focus="${esc(a.requestId)}" class="fade-in ml-auto flex w-full max-w-md items-center gap-3 rounded-2xl bg-white px-3 py-2.5 text-left shadow-sm ring-1 ${TONE[v.tone].ring} hover:ring-brand-300">
      <span class="grid h-9 w-9 shrink-0 place-items-center rounded-xl ${TONE[v.tone].tint} ${a.status === 'PENDING_APPROVAL' ? 'pulse-ring' : ''}">${icon(actionIcon(a))}</span>
      <span class="min-w-0 flex-1"><span class="block truncate text-sm font-semibold">${esc(title(a))}${a.amount ? ' · ' + money(a.amount) : ''} · ${esc(a.clientName)}</span>
      <span class="block truncate text-xs text-ink-500">${esc(v.line)}</span></span>${pill(v)}</button>`;
}

function renderChat() {
  const log = $('log');
  const atBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 60;
  const msgs = data.timeline.filter((m) => m.who !== 'note');
  if (!msgs.length && !data.working) {
    log.innerHTML = welcome();
  } else {
    const parts = [];
    for (const m of msgs) {
      if (m.who === 'user') {
        parts.push(`<div class="fade-in flex flex-col items-end gap-1">
            <div class="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-brand-500 px-4 py-2.5 text-white shadow-sm">${esc(m.text)}</div>
            <div class="px-1 text-xs text-ink-400">${time(m.at)}</div></div>`);
        for (const a of m.actions || []) parts.push(actionChip(a));
      } else {
        parts.push(`<div class="fade-in flex items-start gap-3">
            <div class="brand-grad mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-full text-white">${icon('sparkles', 'h-4 w-4')}</div>
            <div class="min-w-0 max-w-[85%]">
              <div class="md rounded-2xl rounded-tl-md bg-white px-4 py-3 leading-relaxed text-ink-800 shadow-sm ring-1 ring-ink-200">${markdown(m.text)}</div>
              <div class="mt-1 flex gap-3 px-1 text-xs text-ink-400"><span>${time(m.at)}</span>${orkes('/execution/' + m.executionId, 'View in Orkes')}</div>
            </div></div>`);
      }
    }
    if (data.working) {
      const waiting = msgs.flatMap((m) => m.actions || []).find((a) => a.status === 'PENDING_APPROVAL');
      parts.push(`<div class="fade-in flex items-start gap-3">
          <div class="brand-grad grid h-8 w-8 shrink-0 place-items-center rounded-full text-white">${icon('sparkles', 'h-4 w-4')}</div>
          ${waiting
            ? `<div class="flex items-center gap-2 rounded-2xl rounded-tl-md bg-warn-50 px-4 py-3 text-sm text-warn-700 ring-1 ring-warn-100">${icon('clock', 'h-4 w-4')}
                 Waiting for ${esc(approverName(waiting))} to approve. I'll continue as soon as they respond.</div>`
            : '<div class="dots rounded-2xl rounded-tl-md bg-white px-4 py-3.5 shadow-sm ring-1 ring-ink-200"><span></span><span></span><span></span></div>'}
        </div>`);
    }
    if (data.error) parts.push(`<div class="mx-auto rounded-xl bg-bad-50 px-4 py-2 text-sm text-bad-700 ring-1 ring-bad-100">Something went wrong. Please try again.</div>`);
    log.innerHTML = `<div class="mx-auto flex max-w-3xl flex-col gap-4 px-4 py-6 md:px-8">${parts.join('')}</div>`;
  }
  if (atBottom || data.working) log.scrollTop = log.scrollHeight;
  $('send').disabled = data.working;
  renderFollowUps(msgs);
}

// Follow-up chips: after the assistant answers a starter card, offer that card's follow-ups.
function renderFollowUps(msgs) {
  const lastUser = [...msgs].reverse().find((m) => m.who === 'user');
  const card = lastUser && SUGGESTIONS.find((s) => s.text === lastUser.text);
  const answered = msgs.length && msgs[msgs.length - 1].who === 'agent';
  const follow = card && answered && !data.working ? card.follow : [];
  $('chips').innerHTML = follow.map((t) => `<button type="button" data-say="${esc(t)}" class="fade-in flex shrink-0 items-center gap-1.5 rounded-full bg-white px-3 py-1.5 text-sm text-ink-600 ring-1 ring-ink-200 hover:text-brand-500 hover:ring-brand-300">
      <span class="text-brand-400">${icon('sparkles', 'h-4 w-4')}</span>${esc(t)}</button>`).join('');
  $('chips').classList.toggle('hidden', !follow.length);
}

// ---------------------------------------------------------------- approvals panel
function step(done, tone, label, body) {
  const dot = {ok: 'bg-ok-500 text-white', warn: 'bg-warn-500 text-white', bad: 'bg-bad-500 text-white', idle: 'bg-ink-200 text-ink-400', brand: 'bg-brand-500 text-white'}[tone];
  return `<li class="relative flex gap-3 pb-3 last:pb-0">
      <span class="relative z-10 mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full ${dot}">${done ? icon(tone === 'bad' ? 'x' : 'check', 'h-3 w-3') : ''}</span>
      <div class="min-w-0 text-sm"><div class="font-medium text-ink-800">${label}</div>${body ? `<div class="text-ink-500">${body}</div>` : ''}</div></li>`;
}

function card(a) {
  const v = view(a);
  const pending = a.status === 'PENDING_APPROVAL';
  const decided = ['EXECUTED', 'REJECTED'].includes(a.status);
  const note = a.note ? ` · “${esc(a.note)}”` : '';
  const steps = [
    step(true, 'brand', 'Requested', `“${esc(a.askedBy)}”`),
    step(true, 'brand', 'Approval rule', esc(a.rule || '')),
    a.approvalNeeded
      ? step(decided, pending ? 'warn' : a.status === 'REJECTED' ? 'bad' : decided ? 'ok' : 'idle',
             pending ? `Waiting for ${esc(approverName(a))}` : esc(v.line), (pending
               ? (a.approverRole === 'OWNER' ? 'Account owner' : 'Any advisor on the team') : note.slice(3)))
      : step(true, 'ok', 'No approval needed', ''),
    a.status === 'EXECUTED' ? step(true, 'ok', 'Done', `Confirmation ${esc(a.confirmation || '')}`)
      : a.status === 'REJECTED' ? step(true, 'bad', 'Not carried out', '')
      : step(false, 'idle', 'Done', ''),
  ];
  let decide = '';
  if (pending && a.humanTaskId) {
    const as = a.approverRole === 'OWNER'
      ? `<div class="flex items-center gap-2"><span class="brand-grad grid h-7 w-7 place-items-center rounded-full text-xs font-bold text-white">${initials(a.clientName)}</span>
           <span class="text-sm"><span class="font-medium">${esc(a.clientName)}</span> <span class="text-ink-500">· account owner</span></span>
           <input type="hidden" class="as" value="${esc(a.assignee)}"></div>`
      : `<label class="flex items-center gap-2 text-sm"><span class="text-ink-500">Respond as</span>
           <select class="as flex-1 rounded-lg border-0 py-1.5 pl-2 pr-8 text-sm ring-1 ring-ink-300 focus:ring-2 focus:ring-brand-400">
           ${ADVISORS.map((p) => `<option value="${p.id}">${p.name}</option>`).join('')}</select></label>`;
    decide = `<div class="decide mt-3 space-y-2 rounded-xl bg-brand-50 p-3 ring-1 ring-brand-100" data-task="${esc(a.humanTaskId)}">
        ${as}
        <input class="note-in w-full rounded-lg border-0 px-3 py-2 text-sm ring-1 ring-ink-300 focus:ring-2 focus:ring-brand-400" placeholder="Add a note (optional)">
        <div class="flex gap-2">
          <button data-decision="APPROVE" class="flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-brand-500 py-2 text-sm font-semibold text-white shadow-sm hover:bg-brand-600 disabled:opacity-50">${icon('check', 'h-4 w-4')}Approve</button>
          <button data-decision="REJECT" class="flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-white py-2 text-sm font-semibold text-ink-700 ring-1 ring-ink-300 hover:bg-ink-50 disabled:opacity-50">${icon('x', 'h-4 w-4')}Decline</button>
        </div></div>`;
  }
  return `<div id="card-${esc(a.requestId)}" class="fade-in rounded-2xl bg-white p-4 shadow-sm ring-1 ${pending ? 'ring-2 ring-warn-500/60' : 'ring-ink-200'} ${a.requestId === focusId ? 'focus-flash' : ''}">
      <div class="flex items-start gap-3">
        <span class="grid h-10 w-10 shrink-0 place-items-center rounded-xl ${TONE[v.tone].tint}">${icon(actionIcon(a))}</span>
        <div class="min-w-0 flex-1">
          <div class="flex items-center gap-2"><span class="font-semibold">${esc(title(a))}</span>${pill(v)}</div>
          <div class="truncate text-sm text-ink-500">${esc(a.clientName)}${a.details ? ' · ' + esc(a.details) : ''}</div>
        </div>
        ${a.amount ? `<div class="text-right text-lg font-semibold tabular-nums">${money(a.amount)}</div>` : ''}
      </div>
      <ol class="steps relative mt-4 pl-0.5">${steps.join('')}</ol>
      ${decide}
      <div class="mt-3 flex items-center justify-between border-t border-ink-100 pt-2 text-xs text-ink-400">
        <span>${time(a.startTime)}</span>${orkes('/execution/' + a.requestId, 'View in Orkes')}</div></div>`;
}

function renderActions() {
  const all = [];
  for (const m of data.timeline) for (const a of m.actions || []) all.push({...a, askedBy: m.text});
  const pending = all.filter((a) => a.status === 'PENDING_APPROVAL').length;
  document.querySelectorAll('.pending-count').forEach((el) => {
    el.innerHTML = pending ? `<span class="rounded-full bg-warn-500 px-2 py-0.5 text-xs font-bold text-white">${pending}</span>` : '';
  });
  if (!all.length) {
    $('actions').innerHTML = `<div class="flex flex-col items-center px-6 py-12 text-center">
        <span class="grid h-12 w-12 place-items-center rounded-2xl bg-white text-brand-400 shadow-sm ring-1 ring-ink-200">${icon('inbox', 'h-6 w-6')}</span>
        <div class="mt-3 font-semibold">No requests yet</div>
        <p class="mt-1 text-sm text-ink-500">Ask the assistant to move cash, place a trade or send a statement. Requests that need sign-off appear here.</p></div>`;
    return;
  }
  const order = (a) => (a.status === 'PENDING_APPROVAL' ? 0 : 1);
  $('actions').innerHTML = all.reverse().sort((x, y) => order(x) - order(y)).map(card).join('');
}

function render(next) {
  const json = JSON.stringify(next);
  if (json === lastJson) return;  // unchanged: keep the DOM (and anything typed in a note)
  lastJson = json;
  data = next;
  renderChat();
  const typing = document.activeElement && document.activeElement.closest('.decide');
  if (!typing) renderActions();
}

// ---------------------------------------------------------------- polling
async function refresh() {
  clearTimeout(pollTimer);
  if (!name) return;
  try {
    const asked = flavor + '|' + name + '|' + sendEpoch;
    const next = await api('GET', chatPath());
    if (asked !== flavor + '|' + name + '|' + sendEpoch) return;  // switched, or sent a message, while this was in flight
    render(next);
    const pending = next.timeline.some((m) => (m.actions || []).some((a) => a.status === 'PENDING_APPROVAL'));
    pollTimer = setTimeout(refresh, next.working ? 1500 : pending ? 3000 : 15000);
  } catch (e) {
    pollTimer = setTimeout(refresh, 5000);
  }
}

// ---------------------------------------------------------------- events
async function send(text) {
  text = text.trim();
  if (!text) return;
  $('message').value = '';
  autosize();
  $('send').disabled = true;
  sendEpoch += 1;
  clearTimeout(pollTimer);
  // show the message right away; the server keeps returning it until Orkes has recorded it
  render({...data, working: true, timeline: [...data.timeline, {who: 'user', text, at: Date.now(), actions: []}]});
  try {
    await api('POST', chatPath('/messages'), {message: text});
  } catch (e) {
    toast(e.message, true);
  }
  lastJson = '';
  refresh();
}

function autosize() {
  const t = $('message');
  t.style.height = 'auto';
  t.style.height = Math.min(t.scrollHeight, 160) + 'px';
}

$('ask').addEventListener('submit', (e) => { e.preventDefault(); send($('message').value); });
$('message').addEventListener('input', autosize);
$('message').addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); if (!$('send').disabled) send($('message').value); }
});
document.addEventListener('click', (e) => {
  const say = e.target.closest('[data-say]');
  if (say) { $('message').value = say.dataset.say; autosize(); $('message').focus(); return; }
  const flag = e.target.closest('[data-focus]');
  if (flag) {
    focusId = flag.dataset.focus;
    document.body.dataset.tab = 'approvals';
    lastJson = '';
    render(data);
    lastJson = '';
    const c = $('card-' + focusId);
    if (c) { c.scrollIntoView({behavior: 'smooth', block: 'nearest'}); c.classList.remove('focus-flash'); void c.offsetWidth; c.classList.add('focus-flash'); }
    return;
  }
  const tab = e.target.closest('[data-tab-btn]');
  if (tab) document.body.dataset.tab = tab.dataset.tabBtn;
});
$('actions').addEventListener('click', async (e) => {
  const btn = e.target.closest('button[data-decision]');
  if (!btn) return;
  const box = btn.closest('.decide');
  box.querySelectorAll('button').forEach((b) => { b.disabled = true; });
  const approve = btn.dataset.decision === 'APPROVE';
  try {
    await api('POST', 'api/approvals/' + encodeURIComponent(box.dataset.task), {
      decision: btn.dataset.decision, note: box.querySelector('.note-in').value.trim(),
      user: box.querySelector('.as').value});
    toast(approve ? 'Approved. The assistant is finishing the request.' : 'Declined. The assistant will let them know.');
  } catch (err) {
    toast(err.message, true);
    box.querySelectorAll('button').forEach((b) => { b.disabled = false; });
  }
  btn.blur();
  lastJson = '';
  refresh();
});

// ---------------------------------------------------------------- framework switcher
// Same assistant, same tools, same approval workflow: only the agent framework differs. Each framework keeps
// its own conversation, so switching back returns to where that one left off.
function renderFlavors() {
  $('flavors').innerHTML = cfg.flavors.map((f) => `<button type="button" role="tab" data-flavor="${esc(f.id)}"
      aria-selected="${f.id === flavor}" class="whitespace-nowrap rounded-lg px-3 py-1 text-sm font-semibold transition
      ${f.id === flavor ? 'brand-grad text-white shadow' : 'text-brand-100 hover:bg-white/10'}">${esc(f.label)}</button>`).join('');
  const f = cfg.flavors.find((x) => x.id === flavor);
  $('blurb').textContent = f ? f.blurb : '';
}
$('flavors').addEventListener('click', (e) => {
  const b = e.target.closest('[data-flavor]');
  if (!b || b.dataset.flavor === flavor) return;
  flavor = b.dataset.flavor;
  try { localStorage.setItem(FLAVOR_KEY, flavor); } catch (err) { /* ignore */ }
  renderFlavors();
  lastJson = '';
  focusId = '';
  data = {timeline: [], working: false, error: ''};
  renderChat(); renderActions(); refresh();
});

// ---------------------------------------------------------------- sign in / out
function showSignedIn() {
  $('sign-in').classList.toggle('hidden', !!name);
  $('app').classList.toggle('hidden', !name);
  $('who').textContent = name;
  $('avatar').textContent = initials(name);
  lastJson = '';
  data = {timeline: [], working: false, error: ''};
  if (name) { renderChat(); renderActions(); refresh(); } else clearTimeout(pollTimer);
}
$('sign-in-form').addEventListener('submit', (e) => {
  e.preventDefault();
  name = $('name').value.trim();
  try { localStorage.setItem(NAME_KEY, name); } catch (err) { /* works without storage, just no auto sign-in */ }
  showSignedIn();
});
$('sign-out').addEventListener('click', () => {
  name = '';
  try { localStorage.removeItem(NAME_KEY); } catch (err) { /* ignore */ }
  showSignedIn();
});
$('new-chat').addEventListener('click', async () => {
  if (!confirm('Start a new conversation? Your previous one is kept.')) return;
  try { await api('POST', chatPath('/reset')); } catch (e) { toast(e.message, true); }
  lastJson = '';
  data = {timeline: [], working: false, error: ''};
  renderChat(); renderActions(); refresh();
});

(async function start() {
  // Inside the demo site (served under /v5/): offer the way back to the other versions.
  if (location.pathname.startsWith('/v5')) $('home-link').classList.remove('hidden');
  document.querySelectorAll('[data-icon]').forEach((el) => { el.innerHTML = icon(el.dataset.icon); });
  $('quick').innerHTML = ADVISORS.map((p) => `<button type="button" data-name="${p.name}" class="flex items-center gap-2 rounded-xl px-3 py-2 text-left text-sm ring-1 ring-ink-200 hover:bg-brand-50 hover:ring-brand-300">
      <span class="brand-grad grid h-7 w-7 place-items-center rounded-full text-xs font-bold text-white">${initials(p.name)}</span>${p.name}</button>`).join('');
  $('quick').addEventListener('click', (e) => {
    const b = e.target.closest('[data-name]');
    if (b) { $('name').value = b.dataset.name; $('sign-in-form').requestSubmit(); }
  });
  try { cfg = await api('GET', 'api/config'); } catch (e) { /* Orkes links just won't show */ }
  try { flavor = localStorage.getItem(FLAVOR_KEY) || ''; } catch (e) { flavor = ''; }
  if (!cfg.flavors.some((f) => f.id === flavor)) flavor = cfg.defaultFlavor || (cfg.flavors[0] || {}).id || 'v5a';
  renderFlavors();
  $('links').innerHTML = cfg.uiUrl
    ? `<div class="flex flex-wrap items-center gap-x-4 gap-y-1"><span class="font-semibold text-ink-600">Open in Orkes</span>
       ${orkes('/human/tasks', 'Approval inbox')}${orkes('/businessRules', 'Approval rules')}${orkes('/workflowDef/convo_v5_action', 'Request workflow')}</div>` : '';
  try { name = localStorage.getItem(NAME_KEY) || ''; } catch (e) { name = ''; }
  showSignedIn();
})();
