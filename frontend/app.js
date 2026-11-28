const STUDENT = localStorage.vipStudent || 'demo';
const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function api(path, opts = {}) {
  const r = await fetch(path, {headers: {'content-type': 'application/json'}, ...opts});
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
  return r.json();
}
let STATUS = {};
let pollTimer = null;
const card = (inner, cls = '') => `<div class="bg-white rounded-2xl shadow-sm border p-5 ${cls}">${inner}</div>`;
const bar = (v, max = 5, color = 'bg-sky-500') => `<div class="h-2 bg-slate-100 rounded"><div class="h-2 rounded ${color}" style="width:${Math.round(100 * (v || 0) / max)}%"></div></div>`;
const fmtTime = iso => new Date(iso).toLocaleString([], {weekday: 'short', day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit'});

window.addEventListener('hashchange', route);
init();
async function init() {
  STATUS = await api('/api/status');
  $('#status').innerHTML = `Patient voice: <b>${STATUS.voice ? (STATUS.voice_engine === 'elevenlabs' ? 'ElevenLabs v4' : 'OpenAI Realtime') : 'off (text mode)'}</b> · Agent LLM: <b>${esc(STATUS.llm_provider)}</b>`;
  route();
}
function route() {
  clearInterval(pollTimer);
  const [, page, arg] = location.hash.split('/');
  if (page !== 'room') stopVoice();
  ({patients: viewPatients, room: viewRoom, feedback: viewFeedback, create: viewCreate, leaderboard: viewLeaderboard}[page] || viewDashboard)(arg);
}

/* ---------------- Leaderboard ---------------- */
async function viewLeaderboard() {
  const d = await api('/api/leaderboard?days=7');
  const medal = ['🥇', '🥈', '🥉'];
  const podium = d.ranking.slice(0, 3).map((r, i) => `<div class="flex-1 text-center ${i === 0 ? 'order-2 -mt-4' : i === 1 ? 'order-1' : 'order-3'}">
    ${card(`<div class="text-5xl">${medal[i]}</div><div class="font-bold text-lg mt-1 ${r.name === STUDENT ? 'text-sky-600' : ''}">${esc(r.name)}${r.name === STUDENT ? ' (you)' : ''}</div>
      <div class="text-3xl font-extrabold">${r.points}</div><div class="text-xs text-slate-500">points · ${r.patients} patients</div>
      <div class="mt-2 text-xs bg-amber-50 text-amber-700 rounded-lg px-2 py-1">🎁 ${esc(d.prizes[i] || '')}</div>`, i === 0 ? 'ring-2 ring-amber-300' : '')}</div>`).join('');
  const rows = d.ranking.map(r => `<tr class="border-t ${r.name === STUDENT ? 'bg-sky-50 font-semibold' : ''}"><td class="py-2 pl-2">${medal[r.rank - 1] || r.rank}</td>
    <td>${esc(r.name)}${r.name === STUDENT ? ' (you)' : ''}${r.demo ? ' <span class="text-xs text-slate-400">demo</span>' : ''}</td><td class="text-right">${r.patients}</td><td class="text-right">${r.sessions}</td>
    <td class="text-right ${r.improvement > 0 ? 'text-emerald-600' : 'text-slate-400'}">${r.improvement > 0 ? '+' : ''}${r.improvement}</td><td class="text-right pr-2 font-bold">${r.points}</td></tr>`).join('');
  const imp = d.most_improved.map((r, i) => `<li class="flex justify-between py-1"><span>${medal[i]} ${esc(r.name)}</span><span class="text-emerald-600 font-semibold">+${r.improvement}</span></li>`).join('');
  const me = d.ranking.find(r => r.name === STUDENT);
  $('#view').innerHTML = `
    <div class="flex items-end justify-between mb-6"><div><h1 class="text-2xl font-bold">Leaderboard</h1>
      <p class="text-slate-500 text-sm">This week · top 3 win a prize · ${me ? `you are #${me.rank}` : 'do an interview to join'}</p></div></div>
    <div class="flex gap-4 items-end mb-6">${podium}</div>
    <div class="grid md:grid-cols-3 gap-5">
      <div class="md:col-span-2">${card(`<table class="w-full text-sm"><thead class="text-slate-500 text-xs"><tr><th class="text-left pl-2">#</th><th class="text-left">Student</th>
        <th class="text-right">Patients</th><th class="text-right">Sessions</th><th class="text-right">Progress</th><th class="text-right pr-2">Points</th></tr></thead><tbody>${rows}</tbody></table>`)}</div>
      <div class="space-y-5">${card(`<div class="font-semibold mb-2">📈 Most improved</div><ul class="text-sm">${imp || '<li class="text-slate-400">nobody yet</li>'}</ul>
        <div class="text-xs text-slate-500 mt-2">Points gained from first to latest interview this week, so beginners can win too.</div>`)}
      ${card(`<div class="font-semibold mb-2">How points work</div><div class="text-sm text-slate-600">Per patient, your <b>best</b> interview counts once:
        60% critical facts + 40% communication, times the difficulty: Easy ×0.5, Medium ×1, Hard ×1.5, Overkill ×2. Repeating an easy case doesn't help; harder patients do.</div>`)}</div>
    </div>`;
}

/* ---------------- Dashboard (the autonomous agent) ---------------- */
async function viewDashboard() {
  const render = async () => {
    const d = await api(`/api/students/${STUDENT}/dashboard`);
    const days = Math.ceil((new Date(d.profile.exam_date) - new Date()) / 864e5);
    const skills = Object.entries(d.skill_names).map(([k, n]) => {
      const v = d.stats.skill_avg[k];
      return `<div class="mb-2"><div class="flex justify-between text-sm"><span>${n}</span><span class="text-slate-500">${v ?? '–'}/5</span></div>${bar(v, 5, v < 2.5 ? 'bg-rose-400' : v < 3.5 ? 'bg-amber-400' : 'bg-emerald-500')}</div>`;
    }).join('');
    const missed = Object.entries(d.stats.missed_critical_topics).slice(0, 6).map(([t, n]) =>
      `<span class="inline-block bg-rose-50 text-rose-700 text-xs rounded-full px-2 py-1 mr-1 mb-1">${t.replaceAll('_', ' ')} ×${n}</span>`).join('') || '<span class="text-sm text-slate-400">nothing yet</span>';
    const plan = d.plan.filter(p => !p.done).map(p => `
      <div class="flex items-start gap-3 py-3 border-b last:border-0">
        <div class="text-xs text-slate-500 w-28 shrink-0">${fmtTime(p.start)}<br>${p.duration_min} min</div>
        <div class="flex-1"><div class="font-medium">${esc(p.case_name)} ${levelBadge(p.difficulty)}${p.peer ? ` <span class="text-xs bg-violet-50 text-violet-700 rounded-full px-2 py-0.5">🤝 with ${esc(p.peer)}</span>` : ''}</div><div class="text-sm text-slate-600">Focus: ${esc(p.focus)}</div><div class="text-xs text-slate-400">${esc(p.reason)}</div></div>
        <button class="text-sm bg-sky-600 text-white rounded-lg px-3 py-1" onclick="startSession('${p.case_id}','${STATUS.voice ? 'voice' : 'text'}','${p.difficulty || 'medium'}')">Start</button>
      </div>`).join('') || '<div class="text-sm text-slate-400 py-2">No sessions booked yet. Do a first interview, the coach plans the rest.</div>';
    const icon = {peer_booked: '🤝', message: '💬', practice_booked: '📅', case_generated: '🧬', session_done: '✅', agent_run: '🤖'};
    const events = d.events.map(e => {
      const p = e.payload, t = new Date(e.ts * 1000).toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'});
      const txt = {message: `<b>${esc(p.title)}</b><div class="text-slate-600">${esc(p.body)}</div>`,
        peer_booked: `Paired you with <b>${esc(p.peer)}</b> for a peer OSCE (${esc(p.case_name)}, ${fmtTime(p.start)})<div class="text-xs text-slate-500">They're strong in ${esc((p.they_help || []).join(', ').replaceAll('_', ' '))}${(p.you_help || []).length ? `; you help them with ${esc(p.you_help.join(', ').replaceAll('_', ' '))}` : ''}</div>`,
        practice_booked: `Booked <b>${esc(p.case_name)}</b> for ${fmtTime(p.start)} – ${esc(p.focus)}`,
        case_generated: `Created new patient <b>${esc(p.name)}</b><div class="text-xs text-slate-500">${esc(p.brief)}</div>`,
        session_done: `Interview with ${esc(p.case_name)}: <a class="text-sky-600" href="#/feedback/${p.session_id}">${p.critical_coverage}% critical facts</a>`,
        agent_run: `Agent woke up (${esc(p.trigger)})`}[e.kind] || e.kind;
      return `<div class="flex gap-3 py-2 border-b last:border-0 text-sm"><span>${icon[e.kind] || '•'}</span><div class="flex-1">${txt}</div><span class="text-xs text-slate-400">${t}</span></div>`;
    }).join('') || '<div class="text-sm text-slate-400">No activity yet.</div>';
    const next = d.plan.find(p => !p.done);
    const step = (n, icon, t, sub) => `<div class="flex items-start gap-3"><div class="w-9 h-9 rounded-full bg-white/20 flex items-center justify-center text-lg shrink-0">${icon}</div><div><div class="font-semibold">${n}. ${t}</div><div class="text-sm text-sky-100">${sub}</div></div></div>`;
    const hero = `<div class="rounded-2xl bg-gradient-to-br from-sky-600 to-indigo-700 text-white p-6 mb-5 shadow">
      <div class="flex flex-wrap items-start gap-6">
        <div class="flex-1 min-w-[260px]"><div class="text-sm uppercase tracking-wide text-sky-200">Patient Zero</div>
          <h1 class="text-2xl md:text-3xl font-bold mt-1">A patient to practise on at 11 pm.<br>A coach that plans your practice for you.</h1>
          <div class="mt-4 flex flex-wrap gap-2"><a href="#/patients" class="bg-white text-sky-700 font-semibold rounded-lg px-4 py-2">Start an interview</a>
          ${next ? `<button onclick="startSession('${next.case_id}','${STATUS.voice ? 'voice' : 'text'}','${next.difficulty || 'medium'}')" class="bg-white/15 hover:bg-white/25 rounded-lg px-4 py-2">Next booked: ${esc(next.case_name)} · ${fmtTime(next.start)}</button>` : ''}</div></div>
        <div class="grid gap-3 min-w-[260px]">${step(1, '🎙️', 'Talk to a patient', 'Voice, real personality, hides facts until you ask')}
          ${step(2, '📋', 'Get feedback', 'What you found, missed, and how you communicated')}
          ${step(3, '🤖', 'Your coach acts', 'Picks or creates your next patient and books it in your calendar')}</div>
      </div></div>`;
    $('#view').innerHTML = hero + `
      <div class="grid md:grid-cols-3 gap-5">
        ${card(`<div class="text-sm text-slate-500">OSCE exam</div><div class="text-3xl font-bold">${days} days</div>
          <div class="text-sm text-slate-500 mb-3">${d.profile.exam_date} · ${d.stats.sessions_done} interviews done</div>
          <details class="text-sm"><summary class="cursor-pointer text-sky-600">Settings</summary>
            <label class="block mt-2">Exam date <input id="pExam" type="date" value="${d.profile.exam_date}" class="border rounded px-2 py-1 w-full"></label>
            <label class="block mt-2">TUMonline calendar (iCal URL) <input id="pIcs" value="${esc(d.profile.calendar_ics_url)}" placeholder="https://campus.tum.de/...ical" class="border rounded px-2 py-1 w-full"></label>
            <button class="mt-2 bg-slate-800 text-white rounded px-3 py-1" onclick="saveProfile()">Save</button></details>`)}
        ${card(`<div class="font-semibold mb-3">Communication skills</div>${skills}`)}
        ${card(`<div class="font-semibold mb-2">Repeatedly missed critical topics</div>${missed}
          <div class="mt-4 text-xs text-slate-500">Subscribe to your agent-planned sessions:</div>
          <a class="text-sm text-sky-600 break-all" href="/api/students/${STUDENT}/calendar.ics">${location.origin}/api/students/${STUDENT}/calendar.ics</a>`)}
      </div>
      <div class="grid md:grid-cols-2 gap-5 mt-5">
        ${card(`<div class="flex items-center mb-2"><div class="font-semibold">Practice plan (booked by your coach)</div></div>${plan}`)}
        ${card(`<div class="flex items-center mb-2"><div class="font-semibold">🤖 Coach agent activity</div>
          <span class="ml-2 text-xs ${d.agent_running ? 'text-amber-600' : 'text-slate-400'}">${d.agent_running ? 'thinking…' : 'idle'}</span>
          <button class="ml-auto text-sm border rounded-lg px-3 py-1" onclick="runAgent(this)">Wake agent now</button></div>
          <div class="max-h-96 overflow-auto">${events}</div>
          ${d.runs[0] ? `<details class="mt-3 text-xs"><summary class="cursor-pointer text-slate-500">Last run: tool trace (${d.runs[0].trace.length} steps, ${d.runs[0].seconds}s)</summary>
            <pre class="whitespace-pre-wrap bg-slate-50 p-2 rounded mt-1">${esc(d.runs[0].trace.map(t => t.type === 'tool' ? `→ ${t.name}(${JSON.stringify(t.args)})` : `💭 ${t.text}`).join('\n'))}\n\n${esc(d.runs[0].final)}</pre></details>` : ''}`)}
      </div>`;
  };
  await render();
  pollTimer = setInterval(render, 5000);
}
async function saveProfile() {
  await api(`/api/students/${STUDENT}/profile`, {method: 'PUT', body: JSON.stringify({exam_date: $('#pExam').value, calendar_ics_url: $('#pIcs').value})});
  route();
}
async function runAgent(btn) {
  btn.disabled = true; btn.textContent = 'Agent working…';
  try { await api(`/api/students/${STUDENT}/agent/run`, {method: 'POST'}); } catch (e) { alert(e.message); }
  route();
}

/* ---------------- Patients ---------------- */
const LEVELS = {easy: ['Easy', 'bg-emerald-100 text-emerald-800', 'Cooperative, tells you a lot once you touch a topic'],
  medium: ['Medium', 'bg-sky-100 text-sky-800', 'Hides things until you ask the specific question'],
  hard: ['Hard', 'bg-amber-100 text-amber-800', 'Guarded, tangents, red herrings; opens up only with empathy'],
  overkill: ['Overkill', 'bg-rose-100 text-rose-800', 'Lies about embarrassing things until you build trust; atypical story']};
let LEVEL = localStorage.level || 'medium';
const levelBadge = l => `<span class="inline-block text-xs rounded-full px-2 py-0.5 ${LEVELS[l || 'medium'][1]}">${LEVELS[l || 'medium'][0]}</span>`;
function setLevel(l) { LEVEL = localStorage.level = l; viewPatients(); }
async function viewPatients() {
  const cases = await api('/api/cases');
  $('#view').innerHTML = `<h1 class="text-2xl font-bold mb-1">Choose a patient</h1>
    <p class="text-slate-500 mb-4">You only see what you'd know walking into the room. Everything else, you have to ask.</p>
    <div class="flex flex-wrap items-center gap-2 mb-5"><span class="text-sm font-medium mr-1">Difficulty</span>
      ${Object.entries(LEVELS).map(([k, v]) => `<button onclick="setLevel('${k}')" class="text-sm rounded-full px-3 py-1 border ${k === LEVEL ? v[1] + ' border-transparent font-semibold' : 'bg-white'}">${v[0]}</button>`).join('')}
      <span class="text-sm text-slate-500 ml-2">${LEVELS[LEVEL][2]}</span></div>
    <div class="grid md:grid-cols-3 gap-5">${cases.map(c => card(`
      <div class="text-4xl mb-2">${c.avatar || '🧑'}</div>
      <div class="font-semibold text-lg">${esc(c.name)} <span class="text-slate-400 font-normal">${c.age}</span></div>
      <div class="text-sm text-slate-500">${esc(c.occupation)}</div>
      <div class="text-sm mt-2">${esc(c.setting)}</div>
      <div class="text-xs text-slate-500 mt-2 italic">${esc(c.personality)}</div>
      <div class="mt-2 flex gap-1 items-center"><span class="text-xs text-slate-400">designed for</span> ${levelBadge(c.recommended_level)}
      ${c.scenario === 'breaking_bad_news' ? '<span class="inline-block text-xs bg-rose-50 text-rose-700 rounded-full px-2 py-0.5">breaking bad news</span>' : ''}
      ${c.communication_needs ? `<span class="inline-block text-xs bg-teal-50 text-teal-700 rounded-full px-2 py-0.5">${esc(c.communication_needs)}</span>` : ''}
      ${c.generated ? '<span class="inline-block text-xs bg-violet-50 text-violet-700 rounded-full px-2 py-0.5">generated</span>' : ''}</div>
      <div class="flex gap-2 mt-4">
        <button class="flex-1 bg-sky-600 text-white rounded-lg py-2 text-sm disabled:opacity-40" ${STATUS.voice ? '' : 'disabled title="needs OpenAI key"'} onclick="startSession('${c.id}','voice')">🎙️ Voice</button>
        <button class="flex-1 border rounded-lg py-2 text-sm" onclick="startSession('${c.id}','text')">⌨️ Text</button>
      </div>`)).join('')}</div>`;
}
async function startSession(caseId, mode, difficulty) {
  difficulty = difficulty || LEVEL;
  const {session_id} = await api('/api/session', {method: 'POST', body: JSON.stringify({case_id: caseId, student: STUDENT, mode, difficulty})});
  sessionStorage.mode = mode; sessionStorage.caseId = caseId; sessionStorage.level = difficulty;
  location.hash = `#/room/${session_id}`;
}

/* ---------------- Interview room ---------------- */
let V = null; // voice state
let T = [];   // transcript
async function viewRoom(sid) {
  const mode = sessionStorage.mode || 'text';
  const c = (await api('/api/cases')).find(x => x.id === sessionStorage.caseId) || {};
  T = [];
  $('#view').innerHTML = `
    <div class="grid md:grid-cols-3 gap-5">
      ${card(`<div class="flex flex-col items-center text-center">
        <div class="relative">
          <div id="avatar" class="w-36 h-36 rounded-full bg-sky-100 border-8 flex items-center justify-center text-6xl transition-all duration-700">${c.avatar || '🧑'}</div>
          <div id="emo" class="absolute -bottom-1 -right-1 w-12 h-12 rounded-full bg-white shadow flex items-center justify-center text-2xl transition" title="how the patient feels"></div>
          <div id="toast" class="absolute -top-3 left-1/2 -translate-x-1/2 whitespace-nowrap text-xs font-semibold rounded-full px-2 py-0.5 opacity-0 transition-opacity duration-500"></div>
        </div>
        <div class="font-semibold text-lg mt-3">${esc(c.name)}</div><div class="text-sm text-slate-500">${c.age} · ${esc(c.occupation)}</div>
        <div class="mt-1">${levelBadge(sessionStorage.level)}</div>
        <div class="text-sm mt-2">${esc(c.setting)}</div>
        ${c.student_brief ? `<div class="w-full mt-3 text-left text-xs bg-amber-100 text-amber-800 rounded-lg p-2"><b>Your brief:</b> ${esc(c.student_brief)}</div>` : ''}
        <div class="w-full mt-4 text-left"><div class="flex justify-between text-xs text-slate-500"><span>Patient's trust in you</span><span id="trustVal"></span></div>
          <div class="h-2.5 bg-slate-100 rounded-full mt-1"><div id="trustBar" class="h-2.5 rounded-full transition-all duration-700" style="width:0"></div></div>
          <div id="emoLabel" class="text-xs text-slate-500 mt-1"></div></div>
        <div id="vstate" class="mt-4 text-sm text-slate-500">${mode === 'voice' ? 'Connecting…' : 'Text mode'}</div>
        <div id="lat" class="text-xs text-slate-400 mt-1"></div>
        ${mode === 'voice' ? `<button id="muteBtn" class="mt-3 border rounded-lg px-3 py-1 text-sm" onclick="toggleMute()">Mute mic</button>` : ''}
        <button class="mt-6 w-full bg-emerald-600 text-white rounded-lg py-2" onclick="endSession('${sid}')">End interview & get feedback</button>
      </div>`)}
      ${card(`<div class="font-semibold mb-2">Conversation</div>
        <div id="log" class="h-[28rem] overflow-auto space-y-2 pr-1"></div>
        <form id="chatForm" class="flex gap-2 mt-3"><input id="msg" autocomplete="off" class="flex-1 border rounded-lg px-3 py-2" placeholder="${mode === 'voice' ? 'Just talk – or type here as fallback' : 'Ask the patient…'}"><button class="bg-sky-600 text-white rounded-lg px-4">Send</button></form>`, 'md:col-span-2')}
    </div>`;
  const s0 = await api(`/api/session/${sid}`); setMood(s0.mood);
  $('#chatForm').onsubmit = async e => {
    e.preventDefault();
    const m = $('#msg').value.trim(); if (!m) return; $('#msg').value = '';
    if (V && V.dc && V.dc.readyState === 'open') {
      V.dc.send(JSON.stringify({type: 'conversation.item.create', item: {type: 'message', role: 'user', content: [{type: 'input_text', text: m}]}}));
      V.dc.send(JSON.stringify({type: 'response.create'}));
      T.push({role: 'user', text: m, ts: Date.now() / 1000}); V.tStop = performance.now(); renderLog(); reportMood(sid, m); return;
    }
    T.push({role: 'user', text: m}); renderLog(); setAvatar('thinking');
    try { const r = await api(`/api/session/${sid}/chat`, {method: 'POST', body: JSON.stringify({message: m})});
      T.push({role: 'patient', text: r.reply}); $('#lat').textContent = `response ${r.latency_ms} ms`; if (r.mood) setMood(r.mood); }
    catch (err) { T.push({role: 'system', text: err.message}); }
    setAvatar('idle'); renderLog();
  };
  if (mode === 'voice') {
    try { await startVoice(sid); } catch (err) { $('#vstate').textContent = 'Voice failed: ' + err.message + ' – use text.'; }
  } else {
    const r = await api(`/api/session/${sid}/opening`, {method: 'POST'});
    T.push({role: 'patient', text: r.reply}); renderLog();
  }
}
const EMO = {calm: ['😌', 'calm'], anxious: ['😟', 'anxious'], scared: ['😨', 'scared'], annoyed: ['😠', 'annoyed'], angry: ['😡', 'angry'], sad: ['😢', 'sad'],
  embarrassed: ['😳', 'embarrassed'], relieved: ['😊', 'relieved'], guarded: ['🤐', 'guarded']};
const trustColor = t => t < 35 ? '#f43f5e' : t < 65 ? '#f59e0b' : '#10b981';
function setMood(m) {
  if (!m || !$('#trustBar')) return;
  const col = trustColor(m.trust);
  $('#trustBar').style.width = m.trust + '%'; $('#trustBar').style.background = col; $('#trustVal').textContent = m.trust + '/100';
  $('#avatar').style.borderColor = col;
  $('#avatar').classList.toggle('tremble', ['scared', 'anxious'].includes(m.emotion) && m.trust < 35);
  const [icon, label] = EMO[m.emotion] || ['🙂', m.emotion]; $('#emo').textContent = icon;
  $('#emoLabel').textContent = `feels ${label}` + (m.trust < 35 ? ' · holding back' : m.trust >= 65 ? ' · opening up' : '');
  if (m.delta) {
    const t = $('#toast'); t.textContent = `${m.delta > 0 ? '+' : ''}${m.delta} ${m.reason || ''}`;
    t.className = t.className.replace(/bg-\S+ text-\S+/g, '') + (m.delta > 0 ? ' bg-emerald-500 text-white' : ' bg-rose-500 text-white');
    t.style.opacity = 1; clearTimeout(t._h); t._h = setTimeout(() => t.style.opacity = 0, 2500);
  }
}
async function reportMood(sid, text) {
  const last = [...T].reverse().find(t => t.role === 'patient' && t.text);
  try {
    const m = await api(`/api/session/${sid}/mood`, {method: 'POST', body: JSON.stringify({text, last_patient: last ? last.text : ''})});
    setMood(m);
    if (V && V.dc && V.dc.readyState === 'open')
      V.dc.send(JSON.stringify({type: 'conversation.item.create', item: {type: 'message', role: 'system', content: [{type: 'input_text', text: m.state_text}]}}));
  } catch (e) {}
}
function renderLog() {
  const log = $('#log'); if (!log) return;
  log.innerHTML = T.filter(t => t.text || t.pending).map(t => t.role === 'system'
    ? `<div class="text-xs text-rose-600">${esc(t.text)}</div>`
    : `<div class="flex ${t.role === 'user' ? 'justify-end' : ''}"><div class="max-w-[80%] rounded-2xl px-3 py-2 text-sm ${t.role === 'user' ? 'bg-sky-600 text-white' : 'bg-slate-100'}">${esc(t.text || '…')}</div></div>`).join('');
  log.scrollTop = log.scrollHeight;
}
function setAvatar(s) {
  const a = $('#avatar'); if (!a) return;
  a.classList.toggle('pulse', s === 'speaking'); a.classList.toggle('listen', s === 'listening');
  a.style.opacity = s === 'thinking' ? .6 : 1;
  const st = $('#vstate'); if (st && V) st.textContent = {speaking: 'Patient is speaking…', listening: 'Listening…', thinking: 'Thinking…', idle: 'Your turn – just speak'}[s] || '';
}
async function startVoice(sid) {
  const tok = await api(`/api/session/${sid}/realtime`, {method: 'POST'});
  V = {sid, lat: [], items: {}, engine: tok.engine || 'openai'};
  V.pc = new RTCPeerConnection();
  V.audio = new Audio(); V.audio.autoplay = true;
  if (V.engine === 'elevenlabs') {
    V.audio.onplaying = () => { markLatency(); setAvatar('speaking'); };
    V.audio.onended = () => setAvatar('idle');
  } else V.pc.ontrack = e => V.audio.srcObject = e.streams[0];
  V.mic = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true}});
  V.pc.addTrack(V.mic.getTracks()[0]);
  V.dc = V.pc.createDataChannel('oai-events');
  V.dc.onopen = () => { V.dc.send(JSON.stringify({type: 'response.create'})); setAvatar('thinking'); };
  V.dc.onmessage = e => onRealtime(JSON.parse(e.data));
  const offer = await V.pc.createOffer(); await V.pc.setLocalDescription(offer);
  const r = await fetch(`https://api.openai.com/v1/realtime/calls?model=${encodeURIComponent(tok.model)}`, {
    method: 'POST', body: offer.sdp, headers: {Authorization: `Bearer ${tok.client_secret}`, 'Content-Type': 'application/sdp'}});
  if (!r.ok) throw new Error('realtime connect ' + r.status);
  await V.pc.setRemoteDescription({type: 'answer', sdp: await r.text()});
  V.saver = setInterval(() => saveTranscript(sid), 4000);
}
function entry(itemId, role) {
  if (!V.items[itemId]) { V.items[itemId] = {role, text: '', pending: true, ts: Date.now() / 1000}; T.push(V.items[itemId]); }
  return V.items[itemId];
}
const stripTags = t => (t || '').replace(/\[[^\]]{1,40}\]\s*/g, '').replace(/(\b\w+): \1 here:/g, '$1:').trim();
function markLatency() {
  if (!V.tStop) return;
  const ms = Math.round(performance.now() - V.tStop); V.lat.push(ms); V.lastLat = ms; V.tStop = null;
  const sorted = [...V.lat].sort((a, b) => a - b); $('#lat').textContent = `last reply after ${ms} ms · median ${sorted[sorted.length >> 1]} ms`;
}
async function speakEL(e, text) {
  const r = await api(`/api/session/${V.sid}/say`, {method: 'POST', body: JSON.stringify({text})});
  if (!V) return; V.audio.src = r.url; V.audio.play().catch(() => {});
  if (V.lastLat) e.latency_ms = V.lastLat;
}
function onRealtime(ev) {
  switch (ev.type) {
    case 'response.output_text.delta': { const e = entry(ev.item_id, 'patient'); e.raw = (e.raw || '') + ev.delta; e.text = stripTags(e.raw); renderLog(); break; }
    case 'response.output_text.done': { const e = entry(ev.item_id, 'patient'); e.raw = ev.text || e.raw; e.text = stripTags(e.raw); e.pending = false;
      renderLog(); speakEL(e, e.raw); break; }
    case 'input_audio_buffer.speech_started':
      if (V.engine === 'elevenlabs' && !V.audio.paused) V.audio.pause();
      setAvatar('listening'); break;
    case 'input_audio_buffer.speech_stopped': V.tStop = performance.now(); setAvatar('thinking'); break;
    case 'input_audio_buffer.committed': entry(ev.item_id, 'user'); renderLog(); break;
    case 'conversation.item.input_audio_transcription.completed': {
      const e = entry(ev.item_id, 'user'); e.text = (ev.transcript || '').trim(); e.pending = false; renderLog();
      if (e.text) reportMood(V.sid, e.text); break; }
    case 'output_audio_buffer.started': case 'response.output_audio.delta': {
      if (V.tStop) { const ms = Math.round(performance.now() - V.tStop); V.lat.push(ms); V.lastLat = ms; V.tStop = null;
        const sorted = [...V.lat].sort((a, b) => a - b); $('#lat').textContent = `last reply after ${ms} ms · median ${sorted[sorted.length >> 1]} ms`; }
      setAvatar('speaking'); break; }
    case 'response.output_audio_transcript.delta': { const e = entry(ev.item_id, 'patient'); e.text += ev.delta; renderLog(); break; }
    case 'response.output_audio_transcript.done': { const e = entry(ev.item_id, 'patient'); e.text = ev.transcript; e.pending = false;
      if (V.lastLat) { e.latency_ms = V.lastLat; V.lastLat = null; } renderLog(); break; }
    case 'output_audio_buffer.stopped': case 'output_audio_buffer.cleared': setAvatar('idle'); break;
    case 'error': T.push({role: 'system', text: ev.error?.message || 'realtime error'}); renderLog(); break;
  }
}
function toggleMute() { if (!V) return; const t = V.mic.getTracks()[0]; t.enabled = !t.enabled; $('#muteBtn').textContent = t.enabled ? 'Mute mic' : 'Unmute mic'; }
function stopVoice() {
  if (!V) return; clearInterval(V.saver);
  try { V.mic.getTracks().forEach(t => t.stop()); V.pc.close(); } catch (e) {}
  V = null;
}
async function saveTranscript(sid) {
  const tr = T.filter(t => t.role !== 'system' && t.text).map(({role, text, ts, latency_ms}) => ({role, text, ts, latency_ms}));
  await api(`/api/session/${sid}/transcript`, {method: 'PUT', body: JSON.stringify({transcript: tr})});
}
async function endSession(sid) {
  if (V) { await saveTranscript(sid); stopVoice(); }
  $('#view').innerHTML = card('<div class="text-center py-10">📝 The examiner is reviewing your interview…</div>');
  await api(`/api/session/${sid}/end`, {method: 'POST'});
  location.hash = `#/feedback/${sid}`;
}

/* ---------------- Feedback ---------------- */
async function viewFeedback(sid) {
  const s = await api(`/api/session/${sid}`);
  const f = s.feedback; if (!f) { $('#view').innerHTML = card('No feedback yet.'); return; }
  const names = {open_questions: 'Open questions', empathy: 'Empathy', structure: 'Structure', lay_language: 'Lay language', summarising: 'Summarising', ice: 'Ideas/Concerns/Expectations', adapted_communication: 'Adapted communication', de_escalation: 'De-escalation',
    setting: 'S – Setting', perception: 'P – Perception', invitation: 'I – Invitation', knowledge: 'K – Knowledge', emotions: 'E – Emotions', strategy: 'S – Strategy & summary'};
  const facts = f.facts.map(x => `<div class="flex gap-2 py-1.5 border-b last:border-0 text-sm">
      <span>${x.elicited ? '✅' : (x.critical ? '❌' : '⚪')}</span>
      <div class="flex-1"><span class="${x.critical ? 'font-medium' : ''}">${esc(x.truth)}</span>${x.critical ? ' <span class="text-xs text-rose-500">critical</span>' : ''}
      ${x.evidence ? `<div class="text-xs text-slate-500">You asked: “${esc(x.evidence)}”</div>` : ''}</div></div>`).join('');
  const hist = Object.entries(f.history || {}).map(([k, v]) => `<div class="text-sm"><span class="text-slate-500">${k.replaceAll('_', ' ')}:</span> ${esc(v)}</div>`).join('');
  $('#view').innerHTML = `
    <div class="grid md:grid-cols-3 gap-5">
      ${card(`<div class="flex justify-between items-center"><div class="text-sm text-slate-500">Critical facts elicited</div>${levelBadge(f.difficulty)}</div><div class="text-5xl font-bold ${f.critical_coverage >= 70 ? 'text-emerald-600' : f.critical_coverage >= 40 ? 'text-amber-500' : 'text-rose-500'}">${f.critical_coverage}%</div>
        <div class="text-sm text-slate-500">all facts: ${f.coverage}%${f.latency?.median_ms ? ` · patient reply median ${f.latency.median_ms} ms` : ''}</div>
        <p class="mt-3 text-sm">${esc(f.summary)}</p>
        <div class="mt-4 p-3 bg-emerald-50 rounded-lg text-sm">🤖 Your coach agent is already planning your next sessions. <a class="text-sky-700 underline" href="#/">See plan</a></div>`)}
      ${card(`<div class="font-semibold mb-3">Communication</div>${Object.entries(f.skills).map(([k, v]) => `<div class="mb-2"><div class="flex justify-between text-sm"><span>${names[k]}</span><span>${v}/5</span></div>${bar(v)}<div class="text-xs text-slate-500 mt-0.5">${esc((f.skill_comments || {})[k] || '')}</div></div>`).join('')}`, 'md:col-span-2')}
    </div>
    ${f.patient_voice ? `<div class="mt-5">${card(`<div class="flex items-start gap-4"><div class="text-5xl">${(await api('/api/cases')).find(x => x.id === s.case_id)?.avatar || '🧑'}</div>
      <div class="flex-1"><div class="font-semibold">What the patient would tell you</div><p class="mt-1 italic text-lg">“${esc(f.patient_voice)}”</p>
      <button class="mt-2 text-sm bg-sky-600 text-white rounded-lg px-3 py-1" onclick="playPV('${sid}', this)">▶ Hear it from the patient</button></div></div>`)}</div>` : ''}
    ${trustCard(f)}
    ${cueCard(s, f)}
    <div class="grid md:grid-cols-2 gap-5 mt-5">
      ${card(`<div class="font-semibold mb-2">What the patient was hiding</div>${facts}`)}
      <div class="space-y-5">
        ${card(`<div class="font-semibold mb-2">Strengths</div><ul class="list-disc ml-5 text-sm">${(f.strengths || []).map(x => `<li>${esc(x)}</li>`).join('')}</ul>
          <div class="font-semibold mt-3 mb-2">Do better next time</div><ul class="list-disc ml-5 text-sm">${(f.improvements || []).map(x => `<li>${esc(x)}</li>`).join('')}</ul>
          ${(f.missed_red_flags || []).length ? `<div class="font-semibold mt-3 mb-2 text-rose-600">Missed red flags</div><ul class="list-disc ml-5 text-sm">${f.missed_red_flags.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}`)}
        ${card(`<div class="font-semibold mb-2">Structured history (extracted from your interview)</div>${hist}
          <details class="mt-3 text-sm"><summary class="cursor-pointer text-sky-600">Reveal examiner diagnosis</summary><p class="mt-1">${esc(f.diagnosis)}</p></details>`)}
      </div>
    </div>`;
}

async function playPV(sid, btn) {
  btn.disabled = true; btn.textContent = 'Loading voice…';
  const a = new Audio(`/api/session/${sid}/patient_voice.mp3`);
  a.onplaying = () => btn.textContent = '🔊 Playing…'; a.onended = () => { btn.disabled = false; btn.textContent = '▶ Hear it again'; };
  a.onerror = () => { btn.disabled = false; btn.textContent = 'Voice unavailable'; }; a.play();
}
function cueCard(s, f) {
  const cues = f.cues || []; if (!cues.length) return '';
  const norm = x => (x || '').toLowerCase().replace(/[^a-z0-9 ]/g, '');
  const rows = s.transcript.filter(t => t.text).map(t => {
    const cue = t.role === 'patient' && cues.find(c => c.patient_said && norm(t.text).includes(norm(c.patient_said).slice(0, 40)));
    const bubble = `<div class="flex ${t.role === 'user' ? 'justify-end' : ''}"><div class="max-w-[80%] rounded-2xl px-3 py-2 text-sm ${t.role === 'user' ? 'bg-sky-600 text-white' : 'bg-slate-100'} ${cue ? 'ring-2 ring-amber-400' : ''}">${esc(t.text)}</div></div>`;
    return bubble + (cue ? `<div class="ml-4 my-1 text-sm border-l-4 border-amber-400 pl-3"><div class="text-amber-600 font-medium">💡 Missed cue: ${esc(cue.missed)}</div><div class="text-slate-600">Try: “${esc(cue.better)}”</div></div>` : '');
  }).join('');
  return `<div class="mt-5">${card(`<div class="font-semibold mb-1">Replay: cues you could have followed</div><div class="text-xs text-slate-500 mb-3">${cues.length} moments where the patient gave you a hint.</div>
    <div class="space-y-2 max-h-[32rem] overflow-auto pr-1">${rows}</div>`)}</div>`;
}
function trustCard(f) {
  const h = f.trust || []; if (!h.length) return '';
  const start = h[0].trust - h[0].delta, pts = [start, ...h.map(x => x.trust)];
  const W = 600, H = 120, x = i => 10 + i * (W - 20) / Math.max(1, pts.length - 1), y = v => H - 10 - v * (H - 20) / 100;
  const line = pts.map((v, i) => `${x(i)},${y(v)}`).join(' ');
  const moments = [...h].filter(m => m.delta).sort((a, b) => Math.abs(b.delta) - Math.abs(a.delta)).slice(0, 5).map(m =>
    `<div class="flex gap-2 text-sm py-1"><span class="font-semibold w-10 shrink-0 ${m.delta > 0 ? 'text-emerald-600' : 'text-rose-600'}">${m.delta > 0 ? '+' : ''}${m.delta}</span>
     <div><span class="text-slate-500">“${esc(m.said)}”</span> → ${esc(m.reason)} ${(EMO[m.emotion] || [''])[0]}</div></div>`).join('');
  return `<div class="mt-5">${card(`<div class="flex items-center mb-2"><div class="font-semibold">How the patient's trust developed</div>
      <span class="ml-auto text-sm text-slate-500">${start} → <b style="color:${trustColor(pts.at(-1))}">${pts.at(-1)}</b></span></div>
    <svg viewBox="0 0 ${W} ${H}" class="w-full h-28"><rect x="0" y="${y(100)}" width="${W}" height="${y(65) - y(100)}" fill="#10b98115"/><rect x="0" y="${y(35)}" width="${W}" height="${y(0) - y(35)}" fill="#f43f5e15"/>
      <polyline points="${line}" fill="none" stroke="#0ea5e9" stroke-width="3" stroke-linejoin="round"/>${pts.map((v, i) => `<circle cx="${x(i)}" cy="${y(v)}" r="3.5" fill="${trustColor(v)}"/>`).join('')}</svg>
    <div class="text-xs text-slate-500 mb-2">Green zone: the patient opens up. Red zone: the patient holds back hidden facts.</div>${moments}`)}</div>`;
}

/* ---------------- Case creator ---------------- */
function viewCreate() {
  $('#view').innerHTML = card(`<h1 class="text-2xl font-bold mb-1">Case creator</h1>
    <p class="text-slate-500 mb-4">For teachers: describe a patient in one or two sentences. Patient Zero builds the full case – hidden facts, lay language, personality – and checks it before saving.</p>
    <textarea id="brief" rows="3" class="w-full border rounded-lg p-3" placeholder="e.g. 45-year-old female architect with new-onset headaches, perfectionist and irritated, hides that she takes her husband's painkillers daily"></textarea>
    <div class="mt-3 flex items-center gap-2"><label class="text-sm font-medium">Difficulty</label>
      <select id="genLevel" class="border rounded-lg px-2 py-1 text-sm">${Object.entries(LEVELS).map(([k, v]) => `<option value="${k}" ${k === LEVEL ? 'selected' : ''}>${v[0]}</option>`).join('')}</select>
      <span class="text-xs text-slate-500">Overkill = rare disease, atypical presentation or two real diseases at once</span></div>
    <button id="genBtn" class="mt-3 bg-violet-600 text-white rounded-lg px-4 py-2" onclick="genCase()">Generate patient</button>
    <div id="genOut" class="mt-5"></div>`);
}
async function genCase() {
  const b = $('#brief').value.trim(); if (!b) return;
  $('#genBtn').disabled = true; $('#genBtn').textContent = 'Generating…';
  try {
    const c = await api('/api/cases/generate', {method: 'POST', body: JSON.stringify({brief: b, difficulty: $('#genLevel').value})});
    $('#genOut').innerHTML = `<div class="flex items-center gap-3"><span class="text-4xl">${c.avatar}</span><div><div class="font-semibold">${esc(c.name)}, ${c.age}</div><div class="text-sm text-slate-500">${esc(c.occupation)}</div></div>
      <button class="ml-auto bg-sky-600 text-white rounded-lg px-3 py-1" onclick="startSession('${c.id}','${STATUS.voice ? 'voice' : 'text'}','${c.recommended_level || 'medium'}')">Interview now</button></div>
      <p class="text-sm mt-2 italic">${esc(c.personality.summary)}</p>
      <table class="text-sm mt-3 w-full"><tr class="text-left text-slate-500"><th>Topic</th><th>Patient says</th><th>Disclosure</th></tr>
      ${c.facts.map(f => `<tr class="border-t"><td class="py-1 pr-2">${esc(f.topic)}</td><td class="pr-2">${esc(f.lay)}</td><td>${f.disclosure}</td></tr>`).join('')}</table>`;
  } catch (e) { $('#genOut').textContent = e.message; }
  $('#genBtn').disabled = false; $('#genBtn').textContent = 'Generate patient';
}

function toggleTheme() {
  const dark = document.documentElement.classList.toggle('dark');
  localStorage.theme = dark ? 'dark' : 'light'; themeIcon();
}
function themeIcon() { $('#themeBtn').textContent = document.documentElement.classList.contains('dark') ? '☀️' : '🌙'; }
themeIcon();
