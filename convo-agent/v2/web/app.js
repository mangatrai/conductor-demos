// v2: the browser calls the Orkes API Gateway directly. One POST runs convo_v1_chat_turn once.
//
// The page keeps three things in localStorage: the session id, the last completed execution id and the
// transcript it shows. The memory the LLM uses lives in Orkes (the workflow's history), exactly as in v1.

const STORE = 'convo-v2';
const cfg = window.CONVO || {};
const log = document.getElementById('log');
const form = document.getElementById('ask');
const input = document.getElementById('message');
const sendButton = document.getElementById('send');

let state = load();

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

// One chat bubble. Assistant replies link to the execution that produced them.
function bubble(cls, text, executionId) {
  const div = document.createElement('div');
  div.className = 'msg ' + cls;
  div.textContent = text;
  if (executionId && cfg.uiUrl) {
    const a = document.createElement('a');
    a.href = cfg.uiUrl + '/execution/' + executionId;
    a.target = '_blank';
    a.textContent = 'execution';
    div.append(a);
  }
  log.append(div);
  div.scrollIntoView({block: 'end'});
  return div;
}

function render() {
  log.replaceChildren();
  document.getElementById('session').textContent = 'session ' + state.sessionId;
  for (const m of state.transcript) bubble(m.role, m.message, m.executionId);
  if (state.transcript.length) bubble('note', 'Continuing this session. "New chat" starts over.');
  if (!cfg.gatewayUrl) bubble('error', 'No gateway config. Start the page with: python -m v2.serve');
}

// POST one turn. Returns the workflow output {reply, history, executionId, ...} or throws.
async function callGateway(body) {
  let res;
  try {
    res = await fetch(cfg.gatewayUrl, {
      method: 'POST',
      headers: {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + cfg.gatewayKey},
      body: JSON.stringify(body),
    });
  } catch (e) {
    throw new Error('Could not reach the gateway (network or CORS).');
  }
  const text = await res.text();
  if (!res.ok) throw new Error('Gateway returned ' + res.status + ': ' + text.slice(0, 200));
  const data = JSON.parse(text);
  const out = data.output || data;  // the gateway returns the bare workflow output
  if (!out.reply || !out.executionId) throw new Error('The turn did not complete: ' + text.slice(0, 200));
  return out;
}

async function send(message) {
  input.disabled = sendButton.disabled = true;
  const mine = bubble('user', message);
  const typing = bubble('assistant typing', 'Thinking…');
  try {
    const out = await callGateway({sessionId: state.sessionId, prevExecutionId: state.prev, message});
    typing.remove();
    bubble('assistant', out.reply, out.executionId);
    state.transcript.push({role: 'user', message},
                          {role: 'assistant', message: out.reply, executionId: out.executionId});
    state.prev = out.executionId;  // move the pointer only after a completed turn
    save();
  } catch (err) {
    typing.remove();
    const error = bubble('error', err.message + ' ');
    const retry = document.createElement('button');
    retry.type = 'button';
    retry.textContent = 'Retry';
    retry.onclick = () => { mine.remove(); error.remove(); send(message); };
    error.append(retry);
  } finally {
    input.disabled = sendButton.disabled = false;
    input.focus();
  }
}

form.addEventListener('submit', (e) => {
  e.preventDefault();
  const message = input.value.trim();
  if (!message) return;
  input.value = '';
  send(message);
});

input.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); }
});

document.getElementById('new-chat').onclick = () => { state = fresh(); save(); render(); };

render();
input.focus();
