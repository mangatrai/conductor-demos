// The page keeps no facts of its own: it shows what the mission's execution in Orkes says.
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const { clamp, lerp, smooth } = Scene;
const COLORS = { 'computer-a': 'var(--a)', 'computer-b': 'var(--b)', recovery: 'var(--r)' };
const NAMES = { 'computer-a': 'Flight computer A', 'computer-b': 'Flight computer B', recovery: 'Recovery' };
const STEPS = [['planning', 'Plan'], ['fueling', 'Fuel'], ['poll', 'Checks'], ['decision', 'Your call'], ['countdown', 'Countdown'], ['flight', 'Flight'], ['done', 'Result']];
const TITLES = ['Prelude', 'Nocturne', 'Crescendo', 'Rhapsody', 'Serenade', 'Allegro', 'Toccata', 'Overture', 'Fantasia', 'Intermezzo', 'Scherzo', 'Barcarolle'];
const PADS = [['auto', 'Wherever the weather is best'], ['cape', 'Cape Canaveral, Florida'], ['wallops', 'Wallops Island, Virginia'], ['bocachica', 'Boca Chica, Texas'], ['kourou', 'Kourou, French Guiana'], ['tanegashima', 'Tanegashima, Japan'], ['mahia', 'Mahia Peninsula, New Zealand']];

const TROUBLE = [
  ['igniterFault', 'An engine fails at the last second', 'The launch stops. Can you save it?'],
  ['engineOut', 'An engine dies in the air', 'One minute up, with eight engines left.'],
  ['boatInRange', 'A boat sails too close', 'Nobody launches until it has gone.'],
];
let past = [];
let mission = null, missionId = null, consoles = [], replay = false, orkes = '', actionKey = '', openedAt = 0, seenRescues = null, busy = false;
const legs = { ascent: newLeg(), booster: newLeg() };
function newLeg() { return { t: null, rows: [], grew: performance.now(), held: false }; }

async function api(path, body) {
  const r = await fetch(path, body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail || 'Something went wrong. Try again.');
  return data;
}
const fail = (e) => { $('problem').textContent = e ? (e.message === 'Failed to fetch' ? 'The control room app is not running. The mission is safe in Orkes. Start the app again to carry on.' : e.message) : ''; $('problem').hidden = !e; };

// -- polling ---------------------------------------------------------------------------------------
async function tick() {
  try {
    consoles = await api('/api/consoles');
    if (missionId && !(mission && mission.id === missionId && mission.status !== 'RUNNING')) take(await api('/api/missions/' + missionId));
    fail(null);
  } catch (e) { fail(e); }
  drawConsoles(); drawAction(); drawLog(); drawSteps(); drawRibbon(); drawChart();
  setTimeout(tick, 900);
}
function take(m) {
  if (m.id !== missionId) return;
  const first = !mission || mission.id !== m.id; mission = m;
  for (const k of ['ascent', 'booster']) {
    const leg = legs[k], src = m[k]; if (!src) continue;
    if (src.rows.length > leg.rows.length) { leg.rows = src.rows; leg.grew = performance.now(); }
    if (leg.t === null && leg.rows.length) {
      const last = leg.rows.at(-1)[0], start = leg.rows[0][0] - 1;
      leg.t = !replay && first && last - start > 45 ? last - 18 : start;     // joined mid-flight: catch up
    }
  }
  if (seenRescues === null || first) seenRescues = replay ? 0 : m.rescues.filter((r) => r.taker).length;
  const done = m.rescues.filter((r) => r.taker);
  if (!replay && done.length > seenRescues) { showRescue(done.sort((a, b) => a.at - b.at).at(-1)); seenRescues = done.length; }
}
function open(id, asReplay) {
  missionId = id; mission = null; replay = asReplay; legs.ascent = newLeg(); legs.booster = newLeg(); seenRescues = null; actionKey = ''; openedAt = performance.now();
  history.replaceState(null, '', id ? '?mission=' + id : '/'); news = null; $('log').innerHTML = ''; logCount = -1;
}
let news = null;       // a handover, told for a few seconds in the line under the clock
function showRescue(r) {
  const lost = consoles.find((c) => c.id === r.lost)?.name || 'A console', to = consoles.find((c) => c.id === r.taker)?.name;
  news = { leg: r.lost === 'recovery' ? 'booster' : 'ascent', until: performance.now() + 7000, text: r.taker === r.lost ? `${lost} is back and carries on where it was` : `${to} took over after ${r.seconds.toFixed(1)} seconds` };
}
async function loadMissions() {
  try {
    const d = await api('/api/missions'); orkes = d.orkes; past = d.missions;
    $('missions').className = d.missions.length ? '' : 'hint';
    $('missions').innerHTML = d.missions.length ? d.missions.map((m) => {
      const [cls, word] = m.status === 'RUNNING' ? ['mid', 'Under way'] : m.outcome === 'ORBIT' ? ['ok', 'In orbit'] : m.outcome === 'SCRUBBED' ? ['mid', 'Called off'] : ['no', m.outcome === 'LOST' ? 'Lost' : 'Stopped'];
      const extra = [`${(m.payloadKg / 1000).toFixed(1)} t`, m.pad, m.rescues ? `${m.rescues} takeover${m.rescues > 1 ? 's' : ''}` : ''].filter(Boolean).join(', ');
      return `<button data-open="${esc(m.id)}" data-live="${m.status === 'RUNNING'}"><b>${esc(m.name)}</b><span class="${cls}">${word}</span><span class="hint">${esc(extra)}</span></button>`;
    }).join('') : 'None yet. Yours will be the first.';
    return d.missions;
  } catch (e) { fail(e); return []; }
}

// -- side panels -----------------------------------------------------------------------------------
function jobsNow() {       // what each console is doing at this moment
  const jobs = {}; if (!mission || mission.status !== 'RUNNING') return jobs;
  for (const [k, text] of [['ascent', 'Flying the rocket now'], ['booster', 'Landing the booster now']]) { const seg = mission[k]?.segments.at(-1); if (seg && seg.status === 'IN_PROGRESS') jobs[seg.console] = text; }
  const p = mission.phase; if (p === 'fueling') { jobs.propulsion = 'Filling the tanks now'; if ((mission.tanks.ship ?? 0) < 100) jobs.recovery = 'Moving the landing ship now'; }
  if (p === 'countdown') jobs.propulsion = 'Counting down now'; if (p === 'safing') jobs.propulsion = 'Draining the tanks now';
  if (p === 'repair' && mission.repair?.started && !mission.repair.fixed) jobs.propulsion = 'Fixing engine 5 now';
  return jobs;
}
let consoleHtml = '';
function drawConsoles() {
  const jobs = jobsNow();
  const html = consoles.map((c) => `<div class="console ${c.state} ${c.state === 'on' && jobs[c.id] ? 'busy' : ''}"><span class="dot"></span><b>${esc(c.name)}</b>
    <span class="pid">${c.state === 'off' ? 'Unplugged' : c.state === 'starting' ? 'Starting up…' : esc(jobs[c.id] || c.job)}</span>
    <button class="btn small" data-console="${c.id}" data-do="${c.state === 'off' ? 'plug' : 'unplug'}" aria-label="${c.state === 'off' ? 'Plug in' : 'Unplug'} ${esc(c.name)}">${c.state === 'off' ? 'Plug in' : 'Unplug'}</button></div>`).join('');
  if (html !== consoleHtml) { const had = document.activeElement?.dataset?.console; $('consoles').innerHTML = consoleHtml = html; if (had) $('consoles').querySelector(`[data-console="${had}"]`)?.focus(); }
  const on = consoles.filter((c) => c.state === 'on');
  put($('kill-tip'), `Everyone here is a separate program on this computer. Unplug stops it with <code>kill -9</code>, so it can't save anything or say goodbye.${on.length ? ` You can do the same from a terminal:<br>${on.map((c) => `<code>kill -9 ${c.pid}</code> ${esc(c.name)}`).join('<br>')}` : ''}`);
}
function shownPhase() {
  if (!mission) return missionId ? 'planning' : null;
  if (mission.phase === 'done' && mission.ascent && !flightShown()) return 'flight';
  return mission.phase;
}
const legDone = (k) => !mission?.[k] || (mission[k].ended && legs[k].t >= legs[k].rows.at(-1)[0] - 0.05);
const flightShown = () => legDone('ascent') && legDone('booster') && (!mission.ascent || mission.status !== 'RUNNING');
function drawSteps() {
  const now = shownPhase(), p = now === 'safing' ? 'done' : now === 'repair' ? 'countdown' : now, at = STEPS.findIndex(([k]) => k === p);
  $('steps').innerHTML = STEPS.map(([k, n], i) => `<li class="${i < at ? 'past' : i === at ? 'now' : ''}" ${i === at ? 'aria-current="step"' : ''}>${n}</li>`).join('');
  $('subtitle').textContent = mission ? `${mission.name}, ${(mission.payloadKg / 1000).toFixed(1)} t${mission.pad ? ' from ' + mission.pad.name : ''}${replay ? ' (replay)' : ''}` : 'Every step runs on Orkes Conductor';
  $('links').innerHTML = mission ? `<a href="${esc(mission.url)}" target="_blank" rel="noopener">Mission in Orkes</a>${mission.childUrl ? `<a href="${esc(mission.childUrl)}" target="_blank" rel="noopener">${mission.ascent ? 'Flight in Orkes' : 'Safing in Orkes'}</a>` : ''}` : '';
}

const bar = (name, value, pct, over, cls = '') => `<div class="row ${cls}"><span>${name}</span><span class="num">${value}</span><div class="bar"><i class="${over ? 'over' : ''}" style="width:${clamp(pct, 0, 100)}%"></i></div></div>`;
const votes = (poll) => `<div style="margin-top:8px">${poll.stations.map((s) => `<div class="vote"><span>${s.name}</span>${s.answered ? (s.go ? '<strong class="go">Go</strong>' : '<strong class="nogo">No-go</strong>') : '<strong class="wait">Asking…</strong>'}<span class="hint">${esc(s.text || '')}</span></div>`).join('')}</div>`;
const MILES = [['LIFTOFF', 'Liftoff'], ['ENGINE_OUT', 'Engine 5 lost', 1], ['MAX_Q', 'Highest air pressure'], ['MECO', 'Main engines off'], ['STAGE_SEP', 'Booster separates'], ['SES', 'Second stage burns'], ['FAIRING', 'Fairing away'], ['ENTRY_BURN', 'Booster entry burn'], ['LANDING_BURN', 'Booster landing burn'], ['LANDED', 'Booster lands'], ['SECO', 'Orbit']];

function drawAction() {
  const p = shownPhase(), el = $('action'); let key, html;
  if (!missionId) { key = 'form'; if (actionKey !== key) { html = form(); } }
  else if (!mission) { key = 'wait'; html = '<h2>Opening the mission…</h2>'; }
  else if (p === 'planning') {
    const pad = mission.pad, t = mission.trajectories;
    html = `<h2>${pad ? 'Finding the best way up' : 'Checking the weather at six pads'}</h2><p class="hint">${pad ? 'Eight trajectories fly at once, each as its own task.' : 'Live readings, right now.'}</p>${pad ? padBars(pad) : ''}${t ? `<p class="hint num" style="margin-top:12px">${t.tries.filter((x) => x.status === 'COMPLETED').length} of ${t.tries.length} trajectories flown</p>` : ''}`;
  } else if (p === 'fueling') {
    const k = mission.tanks; html = `<h2>Filling the tanks</h2><p class="hint">518 tonnes of propellant, and a ship on its way to catch the booster.</p><div class="rows">${bar('Kerosene', (k.kerosene ?? 0) + '%', k.kerosene ?? 0)}${bar('Liquid oxygen', (k.oxygen ?? 0) + '%', k.oxygen ?? 0)}${bar('Landing ship in position', (k.ship ?? 0) + '%', k.ship ?? 0)}</div>${padBars(mission.pad)}`;
  } else if (p === 'poll') {
    const q = mission.poll; html = `<h2>${q.holding || q.verdict === 'HOLD' ? 'On hold' : 'Is everyone ready?'}</h2><p class="hint">${q.holding || q.verdict === 'HOLD' ? `${esc((q.reasons || []).join(' '))} Orkes waits eight seconds, then asks everyone again.` : `Every station is asked at the same time.${q.attempt > 1 ? ` Round ${q.attempt}.` : ''}`}</p>${votes(q)}`;
  } else if (p === 'decision') {
    html = `<h2>Everyone is ready. Launch?</h2><p class="hint">It’s your call. The mission waits as long as you like.</p>${asking('launch') ? answer('launch', 'Launch', 'Call it off') : ''}${votes(mission.poll)}`;
  } else if (p === 'countdown') {
    html = `<h2>Counting down</h2><p class="hint">The computer can still stop the launch until the last second.${mission.count?.restarts ? ' The count started over because Propulsion was unplugged.' : ''}</p>${votes(mission.poll)}`;
  } else if (p === 'repair') {
    const q = mission.repair || {}, step = (done, now, text) => `<li class="${done ? 'done' : ''}"><i>${done ? '✓' : now ? '›' : '○'}</i><span>${text}</span><span></span></li>`;
    const [title, text] = asking('repair') ? ['Launch stopped. Fix the engine?', 'Engine 5 did not come up to pressure. The rocket is fine, and the crew can fix the engine.'] : asking('resume') ? ['Engine 5 is fixed. Carry on?', 'The count starts again from 10.'] : ['Fixing engine 5', q.started && !q.fixed ? `${q.step || 'Calling the crew'}.` : 'One moment…'];
    html = `<h2>${title}</h2><p class="hint">${text}</p>${asking('repair') ? answer('repair', 'Fix the engine', 'Call it off') : asking('resume') ? answer('resume', 'Continue the launch', 'Call it off') : ''}<ul class="miles">${step(true, false, 'Launch stopped in time')}${step(q.started, !q.started, 'You decide to fix it')}${step(q.fixed, q.started, 'The crew fixes engine 5')}${step(false, q.fixed, 'You say carry on')}${step(false, false, 'A new count from 10')}</ul>`;
  } else if (p === 'flight') {
    const got = shownEvents(), has = (c) => got.find((e) => e.code === c); const lost = got.find((e) => ['DEPLETED', 'IMPACT', 'BAD_ORBIT'].includes(e.code));
    html = `<h2>${replay ? 'Replaying from Orkes’ record' : 'In flight, at about ten times real speed'}</h2><p class="hint">${replay ? 'Every number comes from the finished execution.' : 'Each step gets a tick when it happens.'}</p><ul class="miles">${MILES.filter(([c, , opt]) => !opt || has(c)).map(([c, n]) => {
      let e = has(c), bad = c === 'ENGINE_OUT', label = n;
      if (c === 'LIFTOFF' && legs.ascent.t > 0) e = { t: 0 };
      if (c === 'LANDED' && !e) { const s = has('SPLASHDOWN') || has('BOOSTER_LOST'); if (s) { e = s; bad = true; label = s.code === 'SPLASHDOWN' ? 'Booster lands in the sea' : 'Booster lost'; } }
      if (c === 'SECO' && lost) { e = lost; bad = true; label = 'No orbit'; }
      return `<li class="${e ? (bad ? 'fail' : 'done') : ''}"><i>${e ? (bad ? '✕' : '✓') : '○'}</i><span>${label}</span><span class="num">${e ? tplus(e.t) : ''}</span></li>`;
    }).join('')}</ul>`;
  } else if (p === 'safing') {
    const k = mission.tanks; html = `<h2>Making the vehicle safe</h2><p class="hint">No launch today. Everything gets undone in reverse order.</p><div class="rows">${bar('Liquid oxygen', (k.oxygen ?? 0) + '%', k.oxygen ?? 0)}${bar('Kerosene', (k.kerosene ?? 0) + '%', k.kerosene ?? 0)}</div>`;
  } else html = result();
  if (html !== undefined && p) html += notice();
  if (html !== undefined) html += tryThis();
  key = key || p + html; el.classList.toggle('asks', !!mission?.question && !replay);
  if (html !== undefined && key !== actionKey) {
    el.innerHTML = html;
  }
  actionKey = key;
}
function padBars(pad) {
  return `<div class="rows"><span class="hint">How close each pad is to the wind, gust and rain limits</span>${pad.considered.map((c) => bar(esc(c.name), c.wind === null ? 'no report' : c.go ? Math.round(c.load * 100) + '%' : 'over the limit', c.load * 100, !c.go, c.id === pad.id ? 'pick' : '')).join('')}</div>`;
}
function form() {
  const n = TITLES[Math.floor(Math.random() * TITLES.length)];
  return `<h2>Set up your mission</h2><p class="hint">Fly it as it is, or make it harder.</p><form id="new">
    <fieldset style="margin:12px 0 4px"><legend>Add some trouble</legend>${TROUBLE.map(([k, title, text]) => `<label class="check"><input type="checkbox" name="${k}"><span>${title}<small>${text}</small></span></label>`).join('')}</fieldset>
    <label class="field"><span>Payload <b class="num" id="kg">8.0 t</b></span><input type="range" name="payload" min="1000" max="20000" step="500" value="8000" aria-label="Payload in kilograms"></label>
    <p class="hint" id="kg-hint">Comfortable.</p>
    <details style="margin:12px 0 14px"><summary>Name and launch site</summary>
    <label class="field"><span>Name</span><input type="text" name="name" maxlength="40" value="${n}" autocomplete="off"></label>
    <label class="field"><span>Launch from</span><select name="pad">${PADS.map(([v, t]) => `<option value="${v}">${t}</option>`).join('')}</select></label></details>
    <button class="btn primary wide">Start the mission</button></form>`;
}
function result() {
  const r = mission.report, again = '<button class="btn wide" data-new>Set up a new mission</button>';
  if (!r) return `<p class="result">The mission stopped early</p><p class="hint">${esc(mission.failure || 'It was ended from Orkes.')}</p><div style="margin-top:14px">${again}</div>`;
  if (r.outcome === 'SCRUBBED') return `<p class="result">Called off, and safe</p><p class="hint">${esc(r.reason)}</p><dl class="facts"><dt>Tanks</dt><dd>Drained</dd><dt>Pad</dt><dd>Open again</dd></dl>${again}`;
  const b = r.booster || {}, o = r.orbit || {};
  const land = b.status === 'LANDED' ? `On the ship, ${b.miss_m < 1 ? 'dead centre' : Math.round(b.miss_m) + ' m off centre'}` : b.status === 'SPLASHDOWN' ? `In the sea, ${(b.miss_m / 1000).toFixed(1)} km short` : 'Lost';
  const saved = mission.rescues.filter((x) => x.taker).length;
  return `<p class="result">${r.outcome === 'ORBIT' ? `${esc(mission.name)} is in orbit` : `${esc(mission.name)} did not make orbit`}</p><p class="hint">${saved ? `Someone went quiet in the middle of a job ${saved === 1 ? 'once' : saved + ' times'}. The mission never lost its place.` : 'Nobody went quiet this time.'}</p>
    <dl class="facts num">${o.perigee_km ? `<dt>Orbit</dt><dd>${Math.round(o.perigee_km)} × ${Math.round(o.apogee_km)} km</dd><dt>One lap takes</dt><dd>${o.period_min} min</dd><dt>Time to orbit</dt><dd>${Math.floor(o.seconds / 60)} min ${o.seconds % 60} s</dd><dt>Propellant left</dt><dd>${(o.left_kg / 1000).toFixed(1)} t</dd>` : ''}<dt>Booster</dt><dd>${land}</dd></dl>
    ${again}<button class="btn wide" style="margin-top:8px" data-replay>Watch the flight again</button>`;
}

const asking = (kind) => mission?.question?.kind === kind;
const answer = (kind, yes, no) => `<div class="btns"><button class="btn primary" data-answer="${kind}" data-go="1">${yes}</button><button class="btn" data-answer="${kind}" data-go="0">${no}</button></div>`;
const isOff = (id) => consoles.find((c) => c.id === id)?.state === 'off';

// Only when the mission stands still because somebody is unplugged.
function notice() {
  const say = (text) => `<p class="notice">${text}</p>`; if (!mission || replay || mission.status !== 'RUNNING') return '';
  if (shownPhase() === 'flight') {
    if (!legDone('ascent') && isOff('computer-a') && isOff('computer-b')) return say('Nobody is flying the rocket. Orkes remembers exactly where it was. Plug a flight computer back in.');
    if (mission.booster && !legDone('booster') && isOff('recovery')) return say('Nobody is landing the booster. Orkes remembers exactly where it was. Plug Recovery back in.');
    return '';
  }
  const who = mission.waitingFor?.who, ids = { Weather: ['weather'], 'Range safety': ['range'], Propulsion: ['propulsion'], Recovery: ['recovery'] }[who] || ['computer-a', 'computer-b'];
  return who && ids.some(isOff) ? say(`Everything waits for ${esc(who)}. Orkes keeps the job until they are plugged back in.`) : '';
}
// A small suggestion at the end of the panel. Never needed to carry on.
function tryThis() {
  const tip = suggestion(); return tip ? `<div class="try"><b>Try this</b><p>${tip}</p></div>` : '';
}
function suggestion() {
  const p = shownPhase(); if (replay && p === 'flight') return '';
  if (!missionId || p === 'done') {
    const tried = new Set([...past, ...(mission ? [mission] : [])].flatMap((m) => Object.keys(m.problems || {}).filter((k) => m.problems[k]))), next = TROUBLE.find(([k]) => !tried.has(k));
    if (!missionId && !past.length) return 'Fly it once as it is. On the way up, unplug a flight computer and see what happens.';
    if (mission?.report?.outcome === 'SCRUBBED' && mission.poll?.verdict === 'SCRUB' && mission.payloadKg > 14000) return 'Fly again with 14 t or less.';
    const more = next ? `a new mission with “${next[1]}”` : 'a new mission with every kind of trouble at once';
    return !missionId ? `Start ${more}.` : mission.ascent ? `Watch the flight again, or set up ${more}.` : `Set up ${more}.`;
  }
  if (p === 'fueling') return 'Unplug Propulsion while it fills the tanks, then plug it back in.';
  if (asking('launch')) return 'Stop the game with Ctrl+C and start it again. This question will still be here.';
  if (p === 'countdown') return 'Unplug Propulsion before zero. The count starts over when it’s back.';
  if (p === 'flight' && !legDone('ascent')) {
    const a = isOff('computer-a'), b = isOff('computer-b');
    if (a && b) return '';
    if (a || b) return 'Now unplug the other flight computer too.';
    if (!mission.booster || !mission.rescues.length) return 'Unplug the flight computer that is flying the rocket. The other one takes over in about five seconds.';
  }
  if (p === 'flight' && mission.booster && !legDone('booster') && !isOff('recovery')) return 'Unplug Recovery while it lands the booster, then plug it back in.';
  return '';
}

const tplus = (t) => `T+${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, '0')}`;
const shownEvents = () => (mission?.log || []).filter((e) => e.code && e.t <= (legs[e.leg].t ?? -1) + 0.05);
let logCount = -1;
function drawLog() {
  if (!mission) return;
  const liftoff = !replay || legs.ascent.t !== null, items = mission.log.filter((e) => (e.leg ? e.t <= (legs[e.leg].t ?? -1) + 0.05 : liftoff));
  if (items.length === logCount) return; logCount = items.length;
  $('log').innerHTML = items.slice().reverse().map((e) => `<li><time class="num">${e.leg ? tplus(e.t) : new Date(e.at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false })}</time><span class="${e.kind === 'rescue' ? 'rescue-line' : e.kind}">${esc(e.text)}</span></li>`).join('');
}

// -- chart and ribbon ------------------------------------------------------------------------------
const box = { l: 38, r: 10, t: 10, b: 18 }; let scaleX, scaleY;
function drawChart() {
  const svg = $('chart'), w = svg.clientWidth, h = svg.clientHeight; if (!w || !h) return;
  const tries = mission?.trajectories?.tries || [], best = mission?.trajectories?.best?.kick_deg;
  const maxX = 1500, maxY = 300; scaleX = (x) => box.l + (x / maxX) * (w - box.l - box.r); scaleY = (y) => h - box.b - (y / maxY) * (h - box.t - box.b);
  const line = (pts) => 'M' + pts.map(([x, y]) => `${scaleX(clamp(x, 0, maxX)).toFixed(1)} ${scaleY(clamp(y, 0, maxY)).toFixed(1)}`).join('L');
  let s = '';
  for (const y of [0, 100, 200, 300]) s += `<line x1="${box.l}" x2="${w - box.r}" y1="${scaleY(y)}" y2="${scaleY(y)}" stroke="#232845"/><text x="${box.l - 6}" y="${scaleY(y) + 4}" text-anchor="end">${y}</text>`;
  for (const x of [0, 500, 1000]) s += `<text x="${scaleX(x)}" y="${h - 3}" text-anchor="${x ? 'middle' : 'start'}">${x ? x + ' km' : 'Pad'}</text>`;
  s += `<text x="${box.l + 4}" y="${scaleY(300) + 12}">km up</text>`;
  for (const t of tries) if (t.path && t.kick !== best) s += `<path d="${line(t.path)}" fill="none" stroke="#3a4170" stroke-width="1" opacity="${t.usable ? 0.9 : 0.45}"/>`;
  const pick = tries.find((t) => t.kick === best); if (pick?.path) s += `<path d="${line(pick.path)}" fill="none" stroke="#7b83b8" stroke-width="1.5" stroke-dasharray="4 4"/>`;
  const ship = mission?.trajectories?.best?.ship_km; if (ship) s += `<path d="M${scaleX(ship) - 7} ${scaleY(0) - 3}h14l-3 4h-8z" fill="var(--soft)"/><text x="${scaleX(ship) + 11}" y="${scaleY(0) - 4}">Landing ship</text>`;
  for (const [k, col] of [['booster', 'var(--r)'], ['ascent', 'var(--a)']]) {
    const pts = legs[k].rows.filter((r) => r[0] <= (legs[k].t ?? -1)).map((r) => [r[2], r[1]]); if (!pts.length) continue;
    const now = at(k); if (now) pts.push([now[2], now[1]]);
    s += `<path d="${line(k === 'ascent' ? [[0, 0], ...pts] : pts)}" fill="none" stroke="${col}" stroke-width="2" stroke-linejoin="round"/><circle cx="${scaleX(pts.at(-1)[0])}" cy="${scaleY(pts.at(-1)[1])}" r="5" fill="${col}" stroke="var(--panel)" stroke-width="2"/>`;
  }
  s += '<g id="hover"></g>'; svg.innerHTML = s;
}
$('chart').addEventListener('pointermove', (ev) => {
  if (!scaleX) return; const b = $('chart').getBoundingClientRect(), x = ev.clientX - b.left, y = ev.clientY - b.top; let near = null, d = 900;
  for (const k of ['ascent', 'booster']) for (const r of legs[k].rows) { if (r[0] > (legs[k].t ?? -1)) break; const q = (scaleX(r[2]) - x) ** 2 + (scaleY(r[1]) - y) ** 2; if (q < d) { d = q; near = [k, r]; } }
  $('tip').hidden = !near; const g = $('hover'); if (g) g.innerHTML = ''; if (!near) return; const [k, r] = near;
  if (g) g.innerHTML = `<circle cx="${scaleX(r[2])}" cy="${scaleY(r[1])}" r="4" fill="#fff"/>`;
  tip(`<b>${k === 'ascent' ? 'Rocket' : 'Booster'} at ${tplus(r[0])}</b><br>${r[1].toFixed(1)} km up, ${Math.round(r[2])} km out<br>${Math.round(r[3] * 3.6).toLocaleString('en')} km/h`, scaleX(r[2]) + $('chart').offsetLeft, scaleY(r[1]) + chartTop('chart') - 4);
});
const chartTop = (id) => $(id).getBoundingClientRect().top - $(id).parentElement.getBoundingClientRect().top;
const tip = (html, x, y) => { const t = $('tip'); t.innerHTML = html; t.style.left = clamp(x, 90, t.parentElement.clientWidth - 90) + 'px'; t.style.top = y + 'px'; t.hidden = false; };
for (const id of ['chart', 'ribbon']) $(id).addEventListener('pointerleave', () => { $('tip').hidden = true; const g = $('hover'); if (g) g.innerHTML = ''; });
function drawRibbon() {
  const svg = $('ribbon'), w = svg.clientWidth, end = 560, X = (t) => (t / end) * w; let s = '';
  [['ascent', 0], ['booster', 16]].forEach(([k, y]) => {
    s += `<rect x="0" y="${y}" width="${w}" height="13" rx="3" fill="#191d36"/>`;
    for (const g of mission?.[k]?.segments || []) {
      if (g.to === null || g.from === null || g.from > (legs[k].t ?? -1)) continue;
      const x = X(g.from), to = X(Math.min(g.to, legs[k].t)); const over = g.lost.length;
      s += `<rect x="${x + 1}" y="${y + (over ? 1 : 0)}" width="${Math.max(1, to - x - 2)}" height="${over ? 11 : 13}" rx="3" fill="${COLORS[g.console] || '#666'}" ${over ? 'stroke="#fff" stroke-width="2"' : ''} data-tip="${esc(`${NAMES[g.console] || g.console} flew ${tplus(g.from)} to ${tplus(g.to)}${over ? `, after ${[...new Set(g.lost)].map((l) => NAMES[l] || 'another console').join(' and ')} went quiet` : ''}`)}"/>`;
    }
  });
  svg.innerHTML = s;
}
$('ribbon').addEventListener('pointermove', (ev) => { const d = ev.target.dataset?.tip; if (!d) { $('tip').hidden = true; return; } const b = $('ribbon').getBoundingClientRect(); tip(esc(d), ev.clientX - b.left + 14, chartTop('ribbon') - 2); });

// -- playback --------------------------------------------------------------------------------------
function at(k) {     // telemetry at the leg's own clock, blended between rows
  const { rows, t } = legs[k]; if (t === null || !rows.length) return null;
  let lo = 0, hi = rows.length - 1; if (t <= rows[0][0]) return rows[0]; if (t >= rows[hi][0]) return rows[hi];
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (rows[mid][0] <= t) lo = mid; else hi = mid; }
  const f = (t - rows[lo][0]) / (rows[hi][0] - rows[lo][0]); return rows[lo].map((v, i) => (typeof v !== 'number' || (k === 'ascent' && i === 7) ? v : lerp(v, rows[hi][i], f)));
}
function advance(k, dt) {
  const leg = legs[k], src = mission?.[k]; if (leg.t === null || !leg.rows.length) return;
  if (k === 'booster' && (legs.ascent.t ?? 0) < leg.rows[0][0]) return;
  const last = leg.rows.at(-1)[0], left = last - leg.t, over = mission.status !== 'RUNNING' || src.ended;
  const rate = over ? (replay ? 13 : 11) : clamp(left * 0.55, 0, 14);
  leg.t = Math.min(last, leg.t + rate * dt);
  leg.held = !over && performance.now() - leg.grew > 3600;
}
const EVENT_TIME = (code) => mission?.log.find((e) => e.code === code)?.t ?? Infinity;
let prev = performance.now(), deployedAt = null, legsOut = 0, ignition = 0;
function fit(cv) { const r = Math.min(2, devicePixelRatio || 1), w = cv.clientWidth, h = cv.clientHeight; if (cv.width !== Math.round(w * r) || cv.height !== Math.round(h * r)) { cv.width = Math.round(w * r); cv.height = Math.round(h * r); } const c = cv.getContext('2d'); c.setTransform(r, 0, 0, r, 0, 0); return [c, w, h]; }
const IDLE_PAD = { lat: 28.6, lon: -80.6, cloud: 35, wind: 3 };

function frame(now) {
  requestAnimationFrame(frame); const dt = Math.min(0.1, (now - prev) / 1000); prev = now;
  if (mission) { advance('ascent', dt); advance('booster', dt); }
  const pad = mission?.pad || IDLE_PAD, row = at('ascent'), p = shownPhase(), when = mission ? mission.startedAt : Date.now();
  const zero = mission?.count?.zeroAt ? mission.count.zeroAt - Date.now() / 1000 : null, aborted = mission?.count?.result === 'ABORT';
  let lit = 0;
  if (!row && zero !== null && !aborted && zero < 3 && p !== 'done' && p !== 'safing') lit = smooth(3, 0.5, zero);
  if (row) lit = 1;
  ignition += clamp(lit - ignition, -dt * 1.6, dt * 1.2);
  const t = legs.ascent.t, orbit = mission?.ascent?.status === 'ORBIT' && legDone('ascent') && row;
  if (orbit && deployedAt === null) deployedAt = now; if (!orbit) deployedAt = null;
  const stage = row ? row[7] : 1, burning = row && !legDone('ascent') && (stage === 1 || stage === 2), sep = EVENT_TIME('STAGE_SEP');
  const [c, w, h] = fit($('view'));
  Scene.launch(c, w, h, dt, {
    alt: row ? Math.max(0, row[1] * smooth(0, 1, (t + 0.4))) : 0, pitch: row ? row[6] : 90, stage, throttle: row ? (burning && !legs.ascent.held ? 1 : 0) : ignition,
    downrange: row ? row[2] : 0, sun: Scene.sunElevation(pad.lat, pad.lon, when), cloud: pad.cloud, wind: pad.wind, oxygen: mission?.tanks?.oxygen || 0, ignition,
    sinceSep: row && t >= sep ? t - sep : 0, sinceFairing: row ? Math.max(0, t - EVENT_TIME('FAIRING')) : 0, fairingOn: !row || t < EVENT_TIME('FAIRING'),
    deployed: deployedAt ? (now - deployedAt) / 1000 : 0, moving: burning && !legs.ascent.held, armOpen: row || p === 'countdown' ? 1 : 0, repair: p === 'repair' && mission.repair?.started && !mission.repair.fixed,
  });
  drawOverlay(row, zero, aborted, p, orbit); drawInset(dt, pad, when);
}
function drawOverlay(row, zero, aborted, p, orbit) {
  let clock = '', what = '';
  if (row) { clock = tplus(Math.max(0, legs.ascent.t)); const e = shownEvents().filter((x) => x.leg === 'ascent').at(-1); what = orbit ? 'In orbit. The payload is on its own.' : e && legs.ascent.t - e.t < 45 ? e.text : row[7] === 1 ? 'Climbing on the first stage' : row[7] === 2 ? 'Climbing on the second stage' : 'Coasting'; }
  else if (p === 'countdown') { clock = zero === null ? 'T-0:10' : zero > 0 ? `T-0:${String(Math.ceil(zero)).padStart(2, '0')}` : 'T-0:00'; what = zero === null ? '' : zero > 3 ? 'The count is running' : 'Engines are lighting'; if (zero !== null && zero < -4) { what = 'The count has stopped'; } }
  else if (p === 'flight') { clock = 'T-0:00'; what = 'Liftoff'; }
  else if (mission?.pad) { clock = mission.pad.name; const wx = mission.pad.temp === null ? '' : `, ${Math.round(mission.pad.temp)} °C, wind ${Math.round(mission.pad.wind)} m/s`; what = p === 'safing' || p === 'done' ? 'No launch today. The rocket stays on the pad.' : p === 'repair' ? 'The rocket is waiting on the pad' : mission.pad.country + wx; }
  else if (p === 'planning') { clock = 'Planning'; what = 'Finding the best launch site'; }
  if (!missionId) { clock = 'Ready when you are'; what = 'Set up your mission and start it.'; }
  else if (asking('launch')) what = 'Waiting for your go';
  else if (asking('repair')) what = 'Launch stopped. The next move is yours.';
  else if (asking('resume')) what = 'Engine fixed. The next move is yours.';
  if (row && !replay && !legDone('ascent') && legs.ascent.held) what = 'No signal from the rocket';
  if (row && news?.leg === 'ascent' && performance.now() < news.until) what = news.text;
  if ($('clock').textContent !== clock) $('clock').textContent = clock; if ($('what').textContent !== what) $('what').textContent = what;
  $('gauges').hidden = !row;
  if (row) $('gauges').innerHTML = [['Altitude', row[1] < 10 ? row[1].toFixed(1) : Math.round(row[1]), 'km'], ['Speed', Math.round(row[3] * 3.6).toLocaleString('en'), 'km/h'], ['Force', row[4].toFixed(1), 'g'], ['Propellant', Math.round(row[8]), '%']].map(([n, v, u]) => `<div><span>${n}</span><b>${v}</b> <small>${u}</small></div>`).join('');
}
const put = (el, html) => { if (el.dataset.html !== html) { el.dataset.html = html; el.innerHTML = html; } };
function drawInset(dt, pad, when) {
  const row = at('booster'), show = row && (legs.ascent.t ?? 0) >= legs.booster.rows[0][0] + 6; $('inset').hidden = !show; if (!show) return;
  const src = mission.booster, landed = legDone('booster'), ship = (mission.trajectories?.best?.ship_km || 0), final = mission.log.find((e) => ['LANDED', 'SPLASHDOWN', 'BOOSTER_LOST'].includes(e.code));
  legsOut = row[1] < 0.35 ? Math.min(1, legsOut + dt * 1.5) : 0;
  const [c, w, h] = fit($('booster'));
  Scene.booster(c, w, h, dt, { alt: landed ? 0 : row[1], burning: !!row[5] && !landed && !legs.booster.held, sun: Scene.sunElevation(pad.lat, pad.lon, when), miss: (ship - row[2]) * 1000, landed, onShip: src.status === 'LANDED', legs: legsOut });
  const e = shownEvents().filter((x) => x.leg === 'booster').at(-1);
  $('b-what').textContent = news?.leg === 'booster' && performance.now() < news.until ? news.text : !landed && !replay && legs.booster.held ? 'No signal' : landed && final ? final.text : e ? e.text : 'Coasting to the top of its arc';
  $('b-low').textContent = landed ? '' : `${row[1] < 10 ? row[1].toFixed(1) : Math.round(row[1])} km, ${Math.round(row[3] * 3.6).toLocaleString('en')} km/h`;
}

// -- actions ---------------------------------------------------------------------------------------
document.addEventListener('click', async (ev) => {
  const b = ev.target.closest('button'); if (!b) return; const d = b.dataset;
  try {
    if (d.console) { b.disabled = true; await api(`/api/consoles/${d.console}/${d.do}`, {}); consoles = await api('/api/consoles'); drawConsoles(); }
    else if (d.answer) { for (const x of document.querySelectorAll('[data-answer]')) x.disabled = true; await api(`/api/missions/${missionId}/decision`, { kind: d.answer, go: d.go === '1' }); }
    else if (d.new !== undefined) { open(null, false); drawAction(); drawChart(); drawRibbon(); drawSteps(); loadMissions(); }
    else if (d.replay !== undefined) open(missionId, true);
    else if (d.open) open(d.open, d.live !== 'true');
  } catch (e) { fail(e); b.disabled = false; actionKey = ''; }
});
document.addEventListener('submit', async (ev) => {
  ev.preventDefault(); if (ev.target.id !== 'new' || busy) return; const f = new FormData(ev.target);
  busy = true;
  try { const r = await api('/api/missions', { name: f.get('name'), payloadKg: +f.get('payload'), pad: f.get('pad'), ...Object.fromEntries(TROUBLE.map(([k]) => [k, f.has(k)])) }); open(r.id, false); drawAction(); setTimeout(loadMissions, 3000); } catch (e) { fail(e); } finally { busy = false; }
});
document.addEventListener('input', (ev) => {
  if (ev.target.name !== 'payload') return; const kg = +ev.target.value; $('kg').textContent = (kg / 1000).toFixed(1) + ' t';
  $('kg-hint').textContent = kg <= 12000 ? 'Comfortable.' : kg <= 16000 ? 'Heavy. There is little propellant to spare.' : kg <= 18000 ? 'At the edge. It depends on how close the pad is to the equator.' : 'Too heavy to reach orbit. See what the flight computers say.';
});
let wasDone = null; setInterval(() => { const f = mission && mission.status !== 'RUNNING' ? mission.id : null; if (f && f !== wasDone) loadMissions(); wasDone = f; }, 2000);

(async () => {
  const asked = new URLSearchParams(location.search).get('mission'), list = await loadMissions(), live = list.find((m) => m.status === 'RUNNING');
  if (asked) open(asked, !(live && live.id === asked)); else if (live) open(live.id, false);
  requestAnimationFrame(frame); tick();
})();
