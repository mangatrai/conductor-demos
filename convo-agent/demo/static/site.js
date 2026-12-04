// Shared by every page of the demo site: header (sign in, Plain / Tour switch), API helper, icons, challenges.
// The signed-in name is shared with the v5 page (same origin, same localStorage key).

const Site = (() => {
  const NAME_KEY = 'convo-name';
  const MODE_KEY = 'convo-mode';
  const store = {
    get: (k) => { try { return localStorage.getItem(k) || ''; } catch (e) { return ''; } },
    set: (k, v) => { try { v ? localStorage.setItem(k, v) : localStorage.removeItem(k); } catch (e) { /* ignore */ } },
  };
  let info = {levels: [], challenges: {}, uiUrl: ''};
  let done = {};

  const PATHS = {
    sparkles: 'M9.8 15.9 9 18.8l-.8-2.9a4.5 4.5 0 0 0-3.1-3.1L2.2 12l2.9-.8a4.5 4.5 0 0 0 3.1-3.1L9 5.2l.8 2.9a4.5 4.5 0 0 0 3.1 3.1l2.9.8-2.9.8a4.5 4.5 0 0 0-3.1 3.1ZM18.3 8.7 18 9.8l-.3-1.1a3.4 3.4 0 0 0-2.4-2.4L14.2 6l1.1-.3a3.4 3.4 0 0 0 2.4-2.4L18 2.2l.3 1.1a3.4 3.4 0 0 0 2.4 2.4l1.1.3-1.1.3a3.4 3.4 0 0 0-2.4 2.4Z',
    terminal: 'M6.8 7.5 9.8 10.5l-3 3m4.5 0h3M4.5 19.5h15a2.3 2.3 0 0 0 2.3-2.3V6.8a2.3 2.3 0 0 0-2.3-2.3h-15a2.3 2.3 0 0 0-2.3 2.3v10.4a2.3 2.3 0 0 0 2.3 2.3Z',
    globe: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Zm0 0c2.5 0 4.5-4 4.5-9S14.5 3 12 3 7.5 7 7.5 12s2 9 4.5 9Zm-8.6-6h17.2M3.4 9h17.2',
    chart: 'M10.5 6a7.5 7.5 0 1 0 7.5 7.5h-7.5V6ZM13.5 10.5H21A7.5 7.5 0 0 0 13.5 3v7.5Z',
    plug: 'M13.2 7.5 16.5 4.2m-3.3 3.3L10.5 4.8m2.7 2.7-6.4 6.4a3 3 0 0 0 0 4.2l.6.6a3 3 0 0 0 4.2 0l6.4-6.4m-2.7-2.7 2.7 2.7m0 0 3.3-3.3m-3.3 3.3 2.7 2.7M5.3 18.7 2.3 21.7',
    shield: 'M9 12.8 11.3 15 15 9.8m-3-7A12 12 0 0 1 3.6 6 12 12 0 0 0 3 9.8c0 5.6 3.8 10.3 9 11.6 5.2-1.3 9-6 9-11.6 0-1.3-.2-2.6-.6-3.8h-.2c-3.2 0-6.1-1.2-8.2-3.2Z',
    check: 'm4.5 12.8 6 6 9-13.5',
    x: 'M6 18 18 6M6 6l12 12',
    lock: 'M16.5 10.5V6.8a4.5 4.5 0 1 0-9 0v3.7m-.8 10.5h10.6c1.2 0 2.2-1 2.2-2.2v-6.8c0-1.2-1-2.2-2.2-2.2H6.7c-1.2 0-2.2 1-2.2 2.2v6.8c0 1.2 1 2.2 2.2 2.2Z',
    trophy: 'M16.5 18.8h-9m9 0a3 3 0 0 1 3 3h-15a3 3 0 0 1 3-3m9 0v-3.4c0-.6-.5-1.1-1.1-1.1h-.9m-7 4.5v-3.4c0-.6.5-1.1 1.1-1.1h.9m6 0h-6m6 0a6.7 6.7 0 0 0 1.8-5.3M8.6 14.3a6.7 6.7 0 0 1-1.8-5.3m10.4 0c.9-.1 1.8-.3 2.6-.5a7.5 7.5 0 0 1-.6 3.7M16.8 9V4.5m0 0h-9.5v4.5m9.5-4.5c1.5.1 2.9.3 4.2.6M7.2 4.5c-1.5.1-2.9.3-4.2.6M7.2 9c-.9-.1-1.8-.3-2.6-.5a7.5 7.5 0 0 0 .6 3.7',
    play: 'M5.3 5.7c0-.9 1-1.4 1.7-1l11.5 6.4c.8.4.8 1.5 0 2L7 19.4c-.7.4-1.7-.1-1.7-1V5.6Z',
    arrow: 'M13.5 4.5 21 12m0 0-7.5 7.5M21 12H3',
    external: 'M13.5 6H5.3A2.3 2.3 0 0 0 3 8.3v10.4A2.3 2.3 0 0 0 5.3 21h10.4a2.3 2.3 0 0 0 2.3-2.3v-8.2M7.5 16.5 21 3m0 0h-5.3M21 3v5.3',
    user: 'M15.8 6a3.8 3.8 0 1 1-7.5 0 3.8 3.8 0 0 1 7.5 0ZM4.5 20.1a7.5 7.5 0 0 1 15 0A17.9 17.9 0 0 1 12 21.8c-2.7 0-5.2-.6-7.5-1.7Z',
    refresh: 'M16 9.3h5V4.3M2.9 19.6v-5h5m-5 0 3.2 3.2a8.3 8.3 0 0 0 13.9-3.7M4 9.7a8.3 8.3 0 0 1 13.9-3.7l3.2 3.2',
    map: 'M9 6.8V15m6-6v8.3m.5 3.6 4.9-2.4c.4-.2.6-.6.6-1V4.8c0-.8-.9-1.4-1.6-1L15.5 6c-.3.2-.7.2-1 0L9.5 3.6c-.3-.2-.7-.2-1 0L3.6 6c-.4.2-.6.6-.6 1v12.7c0 .8.9 1.4 1.6 1L8.5 18c.3-.2.7-.2 1 0l5 2.5c.3.2.7.2 1 0Z',
    bolt: 'm3.8 13.5 10.5-11.3L12 10.5h8.3L9.8 21.8 12 13.5H3.8Z',
  };
  const icon = (name, cls = 'h-5 w-5') => `<svg class="${cls}" fill="none" viewBox="0 0 24 24" stroke-width="1.7" stroke="currentColor" aria-hidden="true"><path stroke-linecap="round" stroke-linejoin="round" d="${PATHS[name] || ''}"/></svg>`;
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const initials = (s) => String(s || '?').trim().split(/\s+/).map((w) => w[0]).slice(0, 2).join('').toUpperCase();

  async function api(method, path, body) {
    const r = await fetch(path, {method, headers: {'Content-Type': 'application/json'}, body: body ? JSON.stringify(body) : undefined});
    const json = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof json.detail === 'string' ? json.detail : `Request failed (${r.status})`);
    return json;
  }

  function toast(text, tone = 'info') {
    let box = document.getElementById('toasts');
    if (!box) { box = document.createElement('div'); box.id = 'toasts'; box.className = 'pointer-events-none fixed right-4 top-4 z-50 space-y-2'; document.body.appendChild(box); }
    const el = document.createElement('div');
    const cls = {info: 'bg-white text-ink-800 ring-ink-200', bad: 'bg-bad-50 text-bad-700 ring-bad-100', win: 'brand-grad text-white ring-white/20'}[tone];
    el.className = `fade-in pointer-events-auto flex max-w-sm items-center gap-2 rounded-xl px-4 py-3 text-sm font-semibold shadow-lg ring-1 ${cls}`;
    el.innerHTML = (tone === 'win' ? icon('trophy', 'h-5 w-5 shrink-0') : '') + `<span>${esc(text)}</span>`;
    box.appendChild(el);
    setTimeout(() => el.remove(), tone === 'bad' ? 6000 : 4000);
  }

  const name = () => store.get(NAME_KEY);
  const mode = () => store.get(MODE_KEY) || 'plain';

  // ------------------------------------------------------------------------------------------------ header
  function header(subtitle) {
    const el = document.getElementById('site-header');
    const n = name();
    el.className = 'shrink-0 bg-brand-900 text-white';
    el.innerHTML = `<div class="flex items-center gap-3 px-4 py-3 md:px-6">
        <a href="/" class="flex items-center gap-3">
          <span class="brand-grad grid h-9 w-9 place-items-center rounded-xl">${icon('sparkles')}</span>
          <span class="leading-tight"><span class="block text-lg font-bold">Wealth Assistant</span>
          <span class="hidden text-xs text-brand-200 sm:block">${esc(subtitle || 'Built on Orkes Conductor, one version at a time')}</span></span></a>
        <div class="ml-auto flex items-center gap-2">
          <div class="flex rounded-xl bg-black/25 p-1 text-sm font-semibold" role="group" aria-label="Mode">
            <button data-mode="plain" class="rounded-lg px-3 py-1 ${mode() === 'plain' ? 'bg-white text-brand-900' : 'text-brand-100 hover:bg-white/10'}">Plain</button>
            <button data-mode="tour" class="flex items-center gap-1 rounded-lg px-3 py-1 ${mode() === 'tour' ? 'brand-grad text-white' : 'text-brand-100 hover:bg-white/10'}">${icon('map', 'h-4 w-4')}Tour</button>
          </div>
          ${n && mode() === 'tour' ? `<button data-reset title="Start the tour over" class="flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-semibold text-brand-100 ring-1 ring-white/25 hover:bg-white/10">${icon('refresh', 'h-4 w-4')}<span class="hidden sm:inline">Reset tour</span></button>` : ''}
          ${n ? `<button data-signout title="Sign out" class="flex items-center gap-2 rounded-full bg-white/10 py-1 pl-1 pr-3 hover:bg-white/15">
                   <span class="brand-grad grid h-7 w-7 place-items-center rounded-full text-xs font-bold">${esc(initials(n))}</span>
                   <span class="hidden max-w-[9rem] truncate text-sm font-medium sm:block">${esc(n)}</span></button>`
              : `<button data-signin class="rounded-lg px-3 py-1.5 text-sm font-semibold ring-1 ring-white/25 hover:bg-white/10">Sign in</button>`}
        </div></div>`;
    el.querySelectorAll('[data-mode]').forEach((b) => b.addEventListener('click', () => {
      store.set(MODE_KEY, b.dataset.mode);
      header(subtitle);
      document.dispatchEvent(new CustomEvent('site:change'));
    }));
    const out = el.querySelector('[data-signout]');
    if (out) out.addEventListener('click', () => { if (confirm(`Sign out ${n}?`)) { store.set(NAME_KEY, ''); header(subtitle); document.dispatchEvent(new CustomEvent('site:change')); } });
    const sin = el.querySelector('[data-signin]');
    if (sin) sin.addEventListener('click', () => signIn(subtitle));
    const rst = el.querySelector('[data-reset]');
    if (rst) rst.addEventListener('click', resetTour);
  }

  // Start the tour over for the signed-in name: challenges cleared and every version starts a new conversation
  // (otherwise the old conversations would complete the challenges again). Executions stay on Orkes.
  const CONVERSATIONS = ['convo-console-v1', 'convo-console-v3', 'convo-v2'];
  async function resetTour() {
    if (!confirm(`Start the tour over for ${name()}?\n\nThis clears every challenge and starts a new conversation in each version.`)) return;
    try { await api('DELETE', '/api/progress/' + encodeURIComponent(name())); }
    catch (e) { toast('Could not reset: ' + e.message, 'bad'); return; }
    CONVERSATIONS.forEach((k) => store.set(k, ''));
    done = {};
    refreshProgress.primed = false;
    location.reload();
  }

  function signIn(subtitle) {
    const wrap = document.createElement('div');
    wrap.className = 'fixed inset-0 z-40 grid place-items-center bg-brand-900/70 p-4 backdrop-blur-sm';
    wrap.innerHTML = `<form class="fade-in w-full max-w-sm rounded-3xl bg-white p-6 text-ink-900 shadow-2xl">
        <h2 class="text-xl font-bold">Sign in</h2>
        <p class="mt-1 text-sm text-ink-500">Your name keeps your conversations and your tour progress.</p>
        <input name="n" required maxlength="60" placeholder="e.g. Priya Nair" class="mt-4 w-full rounded-xl border-0 px-4 py-3 ring-1 ring-ink-300 focus:ring-2 focus:ring-brand-400">
        <div class="mt-3 flex gap-2 text-sm">${['Priya Nair', 'Daniel Okafor'].map((p) => `<button type="button" data-pick="${p}" class="rounded-lg px-3 py-1.5 ring-1 ring-ink-200 hover:bg-brand-50">${p}</button>`).join('')}</div>
        <div class="mt-5 flex justify-end gap-2"><button type="button" data-cancel class="rounded-xl px-4 py-2 text-sm font-semibold text-ink-600 hover:bg-ink-100">Cancel</button>
          <button class="brand-grad rounded-xl px-5 py-2 text-sm font-semibold text-white">Continue</button></div></form>`;
    document.body.appendChild(wrap);
    const f = wrap.querySelector('form');
    f.n.focus();
    wrap.querySelectorAll('[data-pick]').forEach((b) => b.addEventListener('click', () => { f.n.value = b.dataset.pick; }));
    wrap.querySelector('[data-cancel]').addEventListener('click', () => wrap.remove());
    f.addEventListener('submit', (e) => {
      e.preventDefault();
      store.set(NAME_KEY, f.n.value.trim());
      wrap.remove();
      header(subtitle);
      document.dispatchEvent(new CustomEvent('site:change'));
    });
  }

  // ------------------------------------------------------------------------------------------------ tour
  async function load() {
    info = await api('GET', '/api/site');
    return info;
  }

  async function refreshProgress() {
    if (!name()) { done = {}; return done; }
    const before = new Set(Object.keys(done));
    try { done = (await api('GET', '/api/progress/' + encodeURIComponent(name()))).done || {}; } catch (e) { return done; }
    if (before.size || refreshProgress.primed) {
      for (const id of Object.keys(done)) if (!before.has(id)) toast(`Challenge complete: ${info.challenges[id]?.title || id}`, 'win');
    }
    refreshProgress.primed = true;
    return done;
  }

  // A compact list of one level's challenges, for the version pages in tour mode.
  function challengeStrip(levelId, el) {
    const level = info.levels.find((l) => l.id === levelId);
    if (!el || !level) return;
    if (mode() !== 'tour') { el.innerHTML = ''; el.classList.add('hidden'); return; }
    el.classList.remove('hidden');
    const items = level.challenges.map((id) => {
      const c = info.challenges[id];
      const ok = !!done[id];
      return `<li class="flex items-start gap-3 rounded-xl ${ok ? 'bg-ok-50 ring-ok-100' : 'bg-white ring-ink-200'} p-3 ring-1">
          <span class="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full ${ok ? 'bg-ok-500 text-white pop' : 'bg-ink-100 text-ink-400'}">${icon(ok ? 'check' : 'trophy', 'h-3.5 w-3.5')}</span>
          <span class="min-w-0"><span class="block font-semibold ${ok ? 'text-ok-700' : 'text-ink-800'}">${esc(c.title)}</span>
          <span class="block text-sm text-ink-500">${esc(c.how)}</span></span></li>`;
    }).join('');
    const count = level.challenges.filter((id) => done[id]).length;
    el.innerHTML = `<div class="flex items-center gap-2 text-sm font-semibold text-brand-600">${icon('map', 'h-4 w-4')}Level ${level.level} challenges
        <span class="ml-auto rounded-full bg-brand-50 px-2 py-0.5 text-xs text-brand-600">${count} / ${level.challenges.length}</span></div>
      ${name() ? '' : '<p class="mt-2 text-sm text-ink-500">Sign in to keep score.</p>'}
      <ul class="mt-2 space-y-2">${items}</ul>`;
  }

  return {api, esc, icon, toast, header, load, refreshProgress, challengeStrip, name, mode,
          info: () => info, done: () => done, signIn, resetTour};
})();
