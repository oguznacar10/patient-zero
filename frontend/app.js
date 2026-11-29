// Patients with a portrait photo (the still of their live face); others keep their emoji.
const PORTRAITS = new Set(['felix_schroeder','gerd_brandl','helga_wimmer','jonas_becker','markus_vogel','monika_seidl','thomas_reiter','ingrid_lechner']);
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
  $('#hdrLogo').innerHTML = logo(28);
  STATUS = await api('/api/status');
  $('#status').innerHTML = `${STATUS.face === 'anam' && STATUS.voice ? 'Live face: <b>Anam</b> · ' : ''}Patient voice: <b>${STATUS.voice ? (STATUS.voice_engine === 'elevenlabs' ? 'ElevenLabs v4' : 'OpenAI Realtime') : 'off (text mode)'}</b> · Agent LLM: <b>${esc(STATUS.llm_provider)}</b>`;
  route();
}
function route() {
  clearInterval(pollTimer);
  const [, page, arg] = location.hash.split('/');
  if (page !== 'room') stopVoice();
  document.getElementById('opModal')?.remove();
  ({patients: viewPatients, room: viewRoom, reflect: viewReflectRoute, feedback: viewFeedback, plan: viewDashboard}[page] || viewHome)(arg);
}

/* ---------------- Home: title, difficulty, start ---------------- */
let MODE = localStorage.mode || 'voice';
const AREA = {orthopaedics: '🦴 Orthopaedics', dermatology: '🔬 Dermatology', internal_medicine: '🫀 Internal medicine'};
let SPEC = AREA[localStorage.spec] ? localStorage.spec : '';
const SOON = ['Cardiology', 'Neurology', 'Paediatrics', 'Psychiatry'];
function logo(size) {
  return `<svg width="${size}" height="${size}" viewBox="0 0 56 56" aria-hidden="true"><circle class="lg-ring" cx="28" cy="28" r="22" fill="none" stroke="#38bdf8" stroke-width="5" transform="rotate(-90 28 28)"/><path class="lg-beat" d="M8 29h11l4-9 6 17 5-12 3 4h11" fill="none" stroke="#f8fafc" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
}
async function viewHome() {
  const intro = !window._introDone; window._introDone = true;
  const keys = Object.keys(LEVELS);
  const [cases, d] = await Promise.all([api('/api/cases'), api(`/api/students/${STUDENT}/dashboard`).catch(() => null)]);
  const next = d && d.plan.find(p => !p.done);
  const voiceOk = STATUS.voice; if (!voiceOk) MODE = 'text';
  const seg = (m, label) => `<button onclick="MODE=localStorage.mode='${m}';viewHome()" class="px-4 py-1.5 rounded-full text-sm ${MODE === m ? 'bg-white shadow font-semibold' : 'text-slate-500'}" ${m === 'voice' && !voiceOk ? 'disabled' : ''}>${label}</button>`;
  $('#view').innerHTML = `<div class="glow"></div><div class="min-h-[70vh] flex flex-col items-center justify-center text-center ${intro ? 'intro' : ''}">
    <div class="mb-4">${logo(84)}</div>
    <h1 class="wordmark text-5xl md:text-7xl pb-2">Patient Zero</h1>
    <div class="lg-fade" style="animation-delay:2.3s">
    <p class="text-slate-500 mt-3 text-lg">Talk to a patient. Find out what's wrong.</p></div>
    <div class="mt-8 flex flex-wrap justify-center gap-2 lg-fade" style="animation-delay:2.4s">${Object.entries(AREA).map(([k, n]) =>
      `<button onclick="SPEC=localStorage.spec=(SPEC==='${k}'?'':'${k}');viewHome()" class="px-4 py-2 rounded-full text-sm border ${SPEC === k ? 'bg-sky-600 text-white border-sky-600 font-semibold' : 'bg-white text-slate-500'}">${n}</button>`).join('')}
      <div class="w-full flex flex-wrap justify-center gap-2 mt-1">${SOON.map(n => `<span class="px-3 py-1.5 rounded-full text-xs border border-dashed text-slate-400 opacity-70 cursor-not-allowed select-none" title="Coming soon">${n} <span class="ml-1 uppercase tracking-wide text-[10px]">soon</span></span>`).join('')}</div></div>
    <div class="w-full max-w-md mt-8 lg-fade" style="animation-delay:2.5s">
      <input id="lvl" type="range" min="0" max="3" step="1" value="${keys.indexOf(LEVEL)}" class="w-full accent-sky-600" oninput="LEVEL=localStorage.level=Object.keys(LEVELS)[this.value];$('#lvlName').textContent=LEVELS[LEVEL][0];$('#lvlDesc').textContent=LEVELS[LEVEL][2]">
      <div class="flex justify-between text-xs text-slate-400 mt-1">${keys.map(k => `<span>${LEVELS[k][0]}</span>`).join('')}</div>
      <div class="mt-3 font-semibold text-lg" id="lvlName">${LEVELS[LEVEL][0]}</div>
      <div class="text-sm text-slate-500 h-5" id="lvlDesc">${LEVELS[LEVEL][2]}</div>
    </div>
    <div class="lg-fade flex flex-col items-center" style="animation-delay:2.6s">
    <button onclick="startHome()" class="mt-8 bg-sky-600 hover:bg-sky-700 text-white text-xl font-semibold rounded-2xl px-14 py-4 shadow-lg">Start</button>
    <div class="mt-4 inline-flex bg-slate-100 rounded-full p-1">${seg('voice', '🎙️ Voice')}${seg('text', '⌨️ Text')}</div>
    <a href="#/patients" class="mt-4 text-sm text-sky-600">or choose a patient</a>
    ${next ? `<a href="#/plan" class="mt-10 text-sm text-slate-500 hover:text-sky-600">🤖 Your coach booked: <b>${esc(next.case_name.replace(/ ".*?"/, ''))}</b>, ${fmtTime(next.start)}</a>` : ''}
  </div></div>`;
  window._homeCases = cases;
}
function startHome() {
  const cs = window._homeCases || [];
  const inArea = cs.filter(c => !c.generated && (!SPEC || c.area === SPEC));
  const fit = inArea.filter(c => (c.recommended_level || 'medium') === LEVEL);
  const pool = fit.length ? fit : inArea.length ? inArea : cs;
  const c = pool[Math.floor(Math.random() * pool.length)];
  startSession(c.id, MODE, LEVEL);
}

/* ---------------- Dashboard (the autonomous agent) ---------------- */
async function viewDashboard() {
  const render = async () => {
    const d = await api(`/api/students/${STUDENT}/dashboard`);
    const days = Math.ceil((new Date(d.profile.exam_date) - new Date()) / 864e5);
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
    const upcoming = d.plan.filter(p => !p.done);
    const row = p => `<div class="flex items-center gap-3 py-3 border-b last:border-0">
        <div class="text-xs text-slate-500 w-24 shrink-0">${fmtTime(p.start)}</div>
        <div class="flex-1 min-w-0"><div class="font-medium">${esc(p.case_name)} ${levelBadge(p.difficulty)}${p.peer ? ` <span class="text-xs bg-violet-50 text-violet-700 rounded-full px-2 py-0.5">with ${esc(p.peer)}</span>` : ''}</div>
          <div class="text-sm text-slate-500 truncate" title="${esc(p.reason)}">${esc(p.focus)}</div></div>
        <button class="text-sm bg-sky-600 text-white rounded-lg px-3 py-1" onclick="startSession('${p.case_id}','${STATUS.voice ? 'voice' : 'text'}','${p.difficulty || 'medium'}')">Start</button></div>`;
    const plan = upcoming.slice(0, 3).map(row).join('') || '<div class="text-sm text-slate-400 py-2">Nothing booked yet. Do a first interview and your coach plans the rest.</div>';
    const more = upcoming.length > 3 ? `<details class="text-sm mt-2"><summary class="cursor-pointer text-sky-600">${upcoming.length - 3} more sessions</summary>${upcoming.slice(3).map(row).join('')}</details>` : '';
    const weakest = Object.entries(d.skill_names).filter(([k]) => d.stats.skill_avg[k] != null).sort((x, y) => d.stats.skill_avg[x[0]] - d.stats.skill_avg[y[0]]).slice(0, 3)
      .map(([k, n]) => { const v = d.stats.skill_avg[k]; return `<div class="mb-2"><div class="flex justify-between text-sm"><span>${n}</span><span class="text-slate-500">${v}/5</span></div>${bar(v, 5, v < 2.5 ? 'bg-rose-400' : 'bg-amber-400')}</div>`; }).join('');
    const msg = d.events.find(e => e.kind === 'message');
    $('#view').innerHTML = `
      <div class="rounded-2xl bg-gradient-to-br from-sky-600 to-indigo-700 text-white p-8 mb-6 shadow">
        <h1 class="text-3xl font-bold">${days > 0 ? `Your OSCE is in ${days} days.` : 'Practise history-taking.'}</h1>
        <p class="text-sky-100 mt-1">Talk to a virtual patient. Your coach books what to practise next.</p>
        <div class="mt-5 flex flex-wrap gap-3">
          ${next ? `<button onclick="startSession('${next.case_id}','${STATUS.voice ? 'voice' : 'text'}','${next.difficulty || 'medium'}')" class="bg-white text-sky-700 font-semibold rounded-lg px-5 py-2.5">▶ Start next: ${esc(next.case_name.replace(/ ".*?"/, ''))}</button>` : ''}
          <a href="#/patients" class="${next ? 'bg-white/15 hover:bg-white/25' : 'bg-white text-sky-700 font-semibold'} rounded-lg px-5 py-2.5">Choose a patient</a></div></div>
      <div class="grid md:grid-cols-5 gap-5">
        <div class="md:col-span-3">${card(`<div class="font-semibold mb-1">Up next</div>${plan}${more}`)}</div>
        <div class="md:col-span-2">${card(`<div class="flex items-center mb-2"><div class="font-semibold">🤖 Your coach</div>
            <span class="ml-2 text-xs ${d.agent_running ? 'text-amber-600' : 'text-slate-400'}">${d.agent_running ? 'thinking…' : ''}</span>
            <button class="ml-auto text-sm border rounded-lg px-3 py-1" onclick="runAgent(this)">Plan again</button></div>
          <p class="text-sm text-slate-600 line-clamp-4" title="${msg ? esc(msg.payload.body) : ''}">${msg ? esc(msg.payload.body) : 'After your first interview I look at what you missed and book your next practice.'}</p>
          ${weakest ? `<div class="font-semibold text-sm mt-4 mb-2">Work on</div>${weakest}` : ''}
          <details class="text-sm mt-3"><summary class="cursor-pointer text-sky-600">Activity & settings</summary>
            <div class="max-h-72 overflow-auto mt-2">${events}</div>
            ${d.runs[0] ? `<details class="mt-2 text-xs"><summary class="cursor-pointer text-slate-500">Tool trace (${d.runs[0].trace.length} steps, ${d.runs[0].seconds}s)</summary>
              <pre class="whitespace-pre-wrap bg-slate-50 p-2 rounded mt-1">${esc(d.runs[0].trace.map(t => t.type === 'tool' ? `→ ${t.name}(${JSON.stringify(t.args)})` : `💭 ${t.text}`).join('\n'))}</pre></details>` : ''}
            <label class="block mt-3">Exam date <input id="pExam" type="date" value="${d.profile.exam_date}" class="border rounded px-2 py-1 w-full"></label>
            <label class="block mt-2">TUMonline calendar (iCal URL) <input id="pIcs" value="${esc(d.profile.calendar_ics_url)}" placeholder="https://campus.tum.de/...ical" class="border rounded px-2 py-1 w-full"></label>
            <button class="mt-2 bg-slate-800 text-white rounded px-3 py-1" onclick="saveProfile()">Save</button>
            <div class="mt-3 text-xs text-slate-500">Add your sessions to your calendar: <a class="text-sky-600 break-all" href="/api/students/${STUDENT}/calendar.ics">calendar.ics</a></div></details>`)}</div>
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
  extreme: ['Extreme', 'bg-rose-100 text-rose-800', 'Lies about embarrassing things until you build trust; atypical story']};
let LEVEL = localStorage.level === 'overkill' ? 'extreme' : (localStorage.level || 'medium');
const levelBadge = l => `<span class="inline-block text-xs rounded-full px-2 py-0.5 ${LEVELS[l || 'medium'][1]}">${LEVELS[l || 'medium'][0]}</span>`;
function setLevel(l) { LEVEL = localStorage.level = l; viewPatients(); }
async function viewPatients() {
  const cases = await api('/api/cases');
  cases.sort((a, b) => Object.keys(AREA).indexOf(a.area) - Object.keys(AREA).indexOf(b.area));
  $('#view').innerHTML = `<h1 class="text-2xl font-bold mb-1">Choose a patient</h1>
    <p class="text-slate-500 mb-4">They only tell you what you ask for. Some come with another doctor's diagnosis: were they right?</p>
    <div class="flex flex-wrap items-center gap-2 mb-5"><span class="text-sm font-medium mr-1">Difficulty</span>
      ${Object.entries(LEVELS).map(([k, v]) => `<button onclick="setLevel('${k}')" class="text-sm rounded-full px-3 py-1 border ${k === LEVEL ? v[1] + ' border-transparent font-semibold' : 'bg-white'}">${v[0]}</button>`).join('')}
      <span class="text-sm text-slate-500 ml-2">${LEVELS[LEVEL][2]}</span></div>
    <div class="grid md:grid-cols-3 gap-5">${cases.map(c => card(`
      ${PORTRAITS.has(c.id) ? `<img src="/static/portraits/${c.id}.jpg" alt="" class="w-20 h-20 rounded-full object-cover mb-3 border border-slate-600">` : `<div class="text-4xl mb-2">${c.avatar || '🧑'}</div>`}
      <div class="font-semibold text-lg">${esc(c.name)} <span class="text-slate-400 font-normal">${c.age}</span></div>
      <div class="text-sm text-slate-500">${esc(c.occupation)}</div>
      <div class="text-sm mt-2 line-clamp-2 text-slate-600" title="${esc(c.setting)}">${esc(c.setting)}</div>
      <div class="mt-3 flex flex-wrap gap-1 items-center">${c.area ? `<span class="inline-block text-xs bg-slate-100 text-slate-700 rounded-full px-2 py-0.5">${AREA[c.area] || c.area}</span>` : ''}${levelBadge(c.recommended_level)}
      ${c.referral ? '<span class="inline-block text-xs bg-amber-50 text-amber-800 rounded-full px-2 py-0.5">📄 second opinion</span>' : ''}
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
let COACH = false; // presenter view: live meter, guard step and last event
async function viewRoom(sid) {
  const mode = sessionStorage.mode || 'text';
  COACH = coachOn(location.search); const meter = COACH ? '' : ' hidden';
  const [cases, sess] = await Promise.all([api('/api/cases'), api('/api/session/' + sid).catch(() => ({}))]);
  const c = cases.find(x => x.id === (sess.case_id || sessionStorage.caseId)) || {}; window.ROOM_CASE = c;
  T = [];
  $('#view').innerHTML = `
    <div class="grid md:grid-cols-3 gap-5">
      ${card(`<div class="flex flex-col items-center text-center">
        <div class="relative">
          <div id="avatar" class="w-36 h-36 rounded-full bg-sky-100 border-8 flex items-center justify-center text-6xl transition-all duration-700">${c.avatar || '🧑'}</div>
          <div id="emo" class="absolute -bottom-1 -right-1 w-12 h-12 rounded-full bg-white shadow flex items-center justify-center text-2xl transition${meter}" title="how the patient feels"></div>
          <div id="toast" class="absolute -top-3 left-1/2 -translate-x-1/2 whitespace-nowrap text-xs font-semibold rounded-full px-2 py-0.5 opacity-0 transition-opacity duration-500${meter}"></div>
        </div>
        <div class="font-semibold text-lg mt-3">${esc(c.name)}</div><div class="text-sm text-slate-500">${c.age} · ${esc(c.occupation)}</div>
        <div class="mt-1">${levelBadge(sessionStorage.level)}</div>
        <div class="text-sm mt-2">${esc(c.setting)}</div>
        ${c.referral ? `<div class="w-full mt-3 text-left text-xs bg-amber-50 text-slate-700 border border-amber-200 rounded-lg p-3">
          <div class="font-semibold text-amber-800">📄 Referral · ${esc(c.referral.from)}</div><p class="mt-1">${esc(c.referral.letter)}</p>
          <div class="mt-2 font-semibold">Their diagnosis: ${esc(c.referral.prior_diagnosis)}</div>
          <div class="mt-1 text-amber-800">Your job: take the history and give your second opinion. Were they right?</div></div>` : ''}
        ${c.student_brief ? `<div class="w-full mt-3 text-left text-xs bg-amber-100 text-amber-800 rounded-lg p-2"><b>Your brief:</b> ${esc(c.student_brief)}</div>` : ''}
        <div class="w-full mt-4 text-left${meter}"><div class="flex justify-between text-xs text-slate-500"><span>Patient's trust in you</span><span id="trustVal"></span></div>
          <div class="h-2.5 bg-slate-100 rounded-full mt-1"><div id="trustBar" class="h-2.5 rounded-full transition-all duration-700" style="width:0"></div></div>
          <div id="emoLabel" class="text-xs text-slate-500 mt-1"></div>
          <div id="coachLine" class="text-xs text-amber-500 mt-1"></div></div>
        <div id="vstate" class="mt-4 text-sm text-slate-500">${mode === 'voice' ? 'Connecting…' : 'Text mode'}</div>
        <div id="lat" class="text-xs text-slate-400 mt-1"></div>
        ${mode === 'voice' ? `<div class="mt-3 flex items-center gap-2"><span class="text-sm font-medium">Mic</span>
          ${['hold', 'open'].map(k => `<button id="mode_${k}" onclick="setTalkMode('${k}')" class="text-sm rounded-full px-3 py-1 border">${k === 'hold' ? 'Hold to talk' : 'Open mic'}</button>`).join('')}</div>
          <button id="talkBtn" class="mt-3 w-full rounded-lg py-3 text-sm border select-none touch-none"></button>` : ''}
        ${mode === 'voice' ? `<button id="muteBtn" class="mt-3 border rounded-lg px-3 py-1 text-sm" onclick="toggleMute()">Mute mic</button>` : ''}
        <button class="mt-6 w-full bg-emerald-600 text-white rounded-lg py-2" onclick="${c.referral ? `askOpinion('${sid}')` : `endSession('${sid}')`}">${c.referral ? 'End interview & give second opinion' : 'End interview & get feedback'}</button>
      </div>`)}
      ${card(`<div class="font-semibold mb-2">Conversation</div>
        <div id="log" class="h-[28rem] overflow-auto space-y-2 pr-1"></div>
        <form id="chatForm" class="flex gap-2 mt-3"><input id="msg" autocomplete="off" class="flex-1 border rounded-lg px-3 py-2" placeholder="${mode === 'voice' ? 'Just talk – or type here as fallback' : 'Ask the patient…'}"><button class="bg-sky-600 text-white rounded-lg px-4">Send</button></form>`, 'md:col-span-2')}
    </div>`;
  const s0 = await api(`/api/session/${sid}`); setMood(s0.mood);
  $('#chatForm').onsubmit = async e => {
    e.preventDefault();
    const m = $('#msg').value.trim(); if (!m) return; $('#msg').value = '';
    if (faceSend(m)) return;
    if (V && V.dc && V.dc.readyState === 'open') {
      V.dc.send(JSON.stringify({type: 'conversation.item.create', item: {type: 'message', role: 'user', content: [{type: 'input_text', text: m}]}}));
      V.mute = false; V.dc.send(JSON.stringify({type: 'response.create'}));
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
  $('#avatar').classList.toggle('tremble', ['scared', 'anxious'].includes(m.emotion) && m.trust < 35);
  // Without the presenter switch the student reads the patient, so nothing below is drawn.
  if (!COACH) return;
  const col = trustColor(m.trust);
  $('#trustBar').style.width = m.trust + '%'; $('#trustBar').style.background = col; $('#trustVal').textContent = m.trust + '/100';
  $('#avatar').style.borderColor = col;
  if (m.guard_step) $('#coachLine').textContent = coachText(m);
  const [icon, label] = EMO[m.emotion] || ['🙂', m.emotion]; $('#emo').textContent = icon;
  $('#emoLabel').textContent = `feels ${label}` + (m.trust < 35 ? ' · holding back' : m.trust >= 65 ? ' · opening up' : '');
  if (m.delta) {
    const t = $('#toast'); t.textContent = `${m.delta > 0 ? '+' : ''}${m.delta} ${m.reason || ''}`;
    t.className = t.className.replace(/bg-\S+ text-\S+/g, '') + (m.delta > 0 ? ' bg-emerald-500 text-white' : ' bg-rose-500 text-white');
    t.style.opacity = 1; clearTimeout(t._h); t._h = setTimeout(() => t.style.opacity = 0, 2500);
  }
}
async function reportMood(sid, text, interrupted) {
  const last = [...T].reverse().find(t => t.role === 'patient' && t.text);
  try {
    const m = await api(`/api/session/${sid}/mood`, {method: 'POST', body: JSON.stringify({text, last_patient: last ? last.text : '', interrupted: !!interrupted})});
    setMood(m); faceContext(m.state_text);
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
async function startVoice(sid, noFace) {
  if (!noFace && await startFace(sid)) return;
  const tok = await api(`/api/session/${sid}/realtime`, {method: 'POST'});
  V = {sid, lat: [], items: {}, engine: tok.engine || 'openai', talkMode: talkMode(localStorage.talkMode), held: {ptr: false, key: false}, talking: false, muted: false};
  V.pc = new RTCPeerConnection();
  V.audio = new Audio(); V.audio.autoplay = true;
  if (V.engine === 'elevenlabs') {
    V.audio.onplaying = () => { markLatency(); setAvatar('speaking'); };
    V.audio.onended = () => setAvatar('idle');
  } else V.pc.ontrack = e => V.audio.srcObject = e.streams[0];
  V.mic = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true}});
  applyMic(); bindTalk();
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
  if (!V.items[itemId]) { V.items[itemId] = {id: itemId, role, text: '', pending: true, ts: Date.now() / 1000}; T.push(V.items[itemId]); }
  return V.items[itemId];
}
const stripTags = t => (t || '').replace(/\[[^\]]{1,40}\]\s*/g, '').replace(/(\b\w+): \1 here:/g, '$1:').trim();
function markLatency() {
  if (!V.tStop) return;
  const ms = Math.round(performance.now() - V.tStop); V.lat.push(ms); V.lastLat = ms; V.tStop = null;
  const sorted = [...V.lat].sort((a, b) => a - b); $('#lat').textContent = `last reply after ${ms} ms · median ${sorted[sorted.length >> 1]} ms`;
}
async function speakEL(e, text) {
  V.saying = e;
  const r = await api(`/api/session/${V.sid}/say`, {method: 'POST', body: JSON.stringify({text})});
  if (!V || e.cut) return; if (V.saying === e) V.saying = null; V.audio.src = r.url; V.playing = e; V.audio.play().catch(() => {});
  if (V.lastLat) e.latency_ms = V.lastLat;
}
// quiet: errors for this event are expected (nothing to cancel, item already gone) and must not reach the student.
function rtSend(ev, quiet) {
  if (V.dc.readyState !== 'open') return;
  if (quiet) { ev.event_id = `cut_${Math.random().toString(36).slice(2, 10)}`; V.cutAt = performance.now(); }
  V.dc.send(JSON.stringify(ev));
}
// The Realtime conversation must hold only what the student heard: swap the full reply for the heard part.
function cutReply(e, seconds) {
  if (V.playing === e) V.playing = null; if (V.saying === e) V.saying = null;
  if (!e || !e.raw || e.cut) return;
  const heard = heardPart(e.raw, seconds); if (heard === e.raw) return;
  const said = stripTags(heard).replace(/[\s.,;:!?-]+$/, '');
  e.cut = true; e.text = said ? said + '...' : ''; renderLog();
  rtSend({type: 'conversation.item.delete', item_id: e.id}, true);
  if (said) rtSend({type: 'conversation.item.create', item: {type: 'message', role: 'assistant', content: [{type: 'output_text', text: said + '...'}]}});
  rtSend({type: 'conversation.item.create', item: {type: 'message', role: 'system', content: [{type: 'input_text', text: 'You were cut off: the student talked over you and did not hear the rest of your last reply.'}]}});
}
// A reply cancelled by a talk-over was never heard, so it leaves the log and the conversation.
function dropReply(e) {
  e.cancelled = true; e.pending = false; e.text = ''; renderLog();
  if (!e.deleted) { e.deleted = true; rtSend({type: 'conversation.item.delete', item_id: e.id}, true); }
}
function onRealtime(ev) {
  switch (ev.type) {
    case 'response.output_text.delta': { const e = entry(ev.item_id, 'patient'); if (V.mute || e.cancelled) { dropReply(e); break; }
      e.raw = (e.raw || '') + ev.delta; e.text = stripTags(e.raw); renderLog(); break; }
    case 'response.output_text.done': { const e = entry(ev.item_id, 'patient'); if (V.mute || e.cancelled) { dropReply(e); break; }
      e.raw = ev.text || e.raw; e.text = stripTags(e.raw); e.pending = false;
      renderLog(); speakEL(e, e.raw); break; }
    case 'input_audio_buffer.speech_started':
      if (V.engine === 'elevenlabs') {
        if (!V.audio.paused || V.saying) V.cutNext = true;
        if (!V.audio.paused) { V.audio.pause(); cutReply(V.playing, V.audio.currentTime); }
        if (V.saying) cutReply(V.saying, 0);
        V.mute = true; rtSend({type: 'response.cancel'}, true);
        Object.values(V.items).forEach(e => { if (e.role === 'patient' && e.pending) dropReply(e); });
      }
      setAvatar('listening'); break;
    case 'input_audio_buffer.speech_stopped': V.tStop = performance.now(); setAvatar('thinking'); break;
    case 'input_audio_buffer.committed': V.mute = false; entry(ev.item_id, 'user'); renderLog(); break;
    case 'conversation.item.input_audio_transcription.completed': {
      const e = entry(ev.item_id, 'user'); e.text = (ev.transcript || '').trim(); e.pending = false; renderLog();
      if (e.text) { if (V.cutNext) { e.interrupted = true; V.cutNext = false; } reportMood(V.sid, e.text, e.interrupted); } break; }
    case 'output_audio_buffer.started': case 'response.output_audio.delta': {
      if (V.tStop) { const ms = Math.round(performance.now() - V.tStop); V.lat.push(ms); V.lastLat = ms; V.tStop = null;
        const sorted = [...V.lat].sort((a, b) => a - b); $('#lat').textContent = `last reply after ${ms} ms · median ${sorted[sorted.length >> 1]} ms`; }
      setAvatar('speaking'); break; }
    case 'response.output_audio_transcript.delta': { const e = entry(ev.item_id, 'patient'); e.text += ev.delta; renderLog(); break; }
    case 'response.output_audio_transcript.done': { const e = entry(ev.item_id, 'patient'); e.text = ev.transcript; e.pending = false;
      if (V.lastLat) { e.latency_ms = V.lastLat; V.lastLat = null; } renderLog(); break; }
    case 'output_audio_buffer.stopped': case 'output_audio_buffer.cleared': setAvatar('idle'); break;
    case 'error': if (ev.error?.event_id?.startsWith('cut_') || performance.now() - (V.cutAt || -1e9) < 2000 && /cancel|no active response|not found|does not exist/i.test(ev.error?.message || '')) break;
      T.push({role: 'system', text: ev.error?.message || 'realtime error'}); renderLog(); break;
  }
}
function toggleMute() { if (!V) return; V.muted = !V.muted; applyMic(); $('#muteBtn').textContent = V.muted ? 'Unmute mic' : 'Mute mic'; }
// Hold to talk: a disabled track sends silence, so the server's own turn detection ends the turn on release.
function applyMic() {
  if (V && V.mic) V.mic.getTracks()[0].enabled = micEnabled({mode: V.talkMode, muted: V.muted, talking: V.talking});
  const mode = V ? V.talkMode : talkMode(localStorage.talkMode), on = V && V.talking;
  ['hold', 'open'].forEach(k => { const b = $('#mode_' + k); if (b) b.className = `text-sm rounded-full px-3 py-1 border ${k === mode ? 'bg-sky-600 text-white border-transparent font-semibold' : ''}`; });
  const t = $('#talkBtn'); if (!t) return;
  t.classList.toggle('hidden', mode !== 'hold');
  t.className = `mt-3 w-full rounded-lg py-3 text-sm border select-none touch-none ${mode !== 'hold' ? 'hidden ' : ''}${on ? 'bg-emerald-600 text-white border-transparent font-semibold' : ''}`;
  t.textContent = on ? '🎙️ Listening… let go to send' : '🎙️ Hold this button or Space to talk';
}
function holdSet(src, on) { if (!V) return; V.held[src] = on; V.talking = V.held.ptr || V.held.key; applyMic(); }
function setTalkMode(k) {
  localStorage.talkMode = k;
  if (V) { V.talkMode = k; V.held = {ptr: false, key: false}; V.talking = false; }
  applyMic();
}
function bindTalk() {
  if (prevOn) unbindTalk(prevOn);
  const tag = e => e.target && e.target.tagName;
  V.on = {
    keydown: e => {
      if (keyStartsTalk({key: e.key, repeat: e.repeat, tag: tag(e), mode: V.talkMode, editable: !!(e.target && e.target.isContentEditable), talkBtn: !!(e.target && e.target.id === 'talkBtn')})) { e.preventDefault(); holdSet('key', true); }
      else if (V.held.key && e.key === ' ') e.preventDefault();
    },
    keyup: e => { if (V.held.key && keyEndsTalk({key: e.key, mode: V.talkMode})) { e.preventDefault(); holdSet('key', false); } },
    blur: () => { V.held = {ptr: false, key: false}; V.talking = false; applyMic(); },
    hide: () => { if (document.hidden) V.on.blur(); },
    menu: e => e.preventDefault()};
  document.addEventListener('keydown', V.on.keydown); document.addEventListener('keyup', V.on.keyup); window.addEventListener('blur', V.on.blur);
  document.addEventListener('visibilitychange', V.on.hide);
  // The idle status line says "just speak"; in hold mode it must say how.
  const vs = $('#vstate');
  // Any textContent write queues a new record, the same string included: write only on a change, or the observer feeds itself forever.
  const HOLD_IDLE = 'Your turn – hold the button or Space';
  if (vs) { V.on.obs = new MutationObserver(() => { if (V && V.talkMode === 'hold' && vs.textContent.startsWith('Your turn') && vs.textContent !== HOLD_IDLE) vs.textContent = HOLD_IDLE; });
    V.on.obs.observe(vs, {childList: true, characterData: true, subtree: true}); }
  prevOn = V.on;
  const t = $('#talkBtn'); if (!t) return; V.on.btn = t;
  t.addEventListener('contextmenu', V.on.menu);
  V.on.down = e => { e.preventDefault(); try { t.setPointerCapture(e.pointerId); } catch (x) {} holdSet('ptr', true); };
  V.on.up = () => holdSet('ptr', false);
  t.addEventListener('pointerdown', V.on.down);
  ['pointerup', 'pointerleave', 'pointercancel', 'lostpointercapture'].forEach(n => t.addEventListener(n, V.on.up));
}
let prevOn = null;
function unbindTalk(on) {
  on = on || (V && V.on); if (!on) return;
  document.removeEventListener('keydown', on.keydown); document.removeEventListener('keyup', on.keyup); window.removeEventListener('blur', on.blur);
  document.removeEventListener('visibilitychange', on.hide); if (on.obs) on.obs.disconnect();
  const t = on.btn; if (t) { t.removeEventListener('pointerdown', on.down); t.removeEventListener('contextmenu', on.menu); ['pointerup', 'pointerleave', 'pointercancel', 'lostpointercapture'].forEach(n => t.removeEventListener(n, on.up)); }
  if (prevOn === on) prevOn = null;
}
async function stopVoice() {
  if (!V) return; clearInterval(V.saver); unbindTalk();
  const face = V.face;
  try { V.mic.getTracks().forEach(t => t.stop()); V.pc.close(); } catch (e) {}
  V = null;
  if (face) await stopFace(face);
}
async function saveTranscript(sid) {
  const tr = T.filter(t => t.role !== 'system' && t.text).map(({role, text, ts, latency_ms, interrupted}) => ({role, text, ts, latency_ms, ...(interrupted ? {interrupted: true} : {})}));
  await api(`/api/session/${sid}/transcript`, {method: 'PUT', body: JSON.stringify({transcript: tr})});
}
function askOpinion(sid) {
  const r = ROOM_CASE.referral;
  const m = document.createElement('div'); m.id = 'opModal';
  m.className = 'fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4';
  m.innerHTML = `<form class="bg-white dark:bg-slate-800 rounded-2xl shadow-xl p-6 w-full max-w-lg" onsubmit="event.preventDefault();submitOpinion('${sid}')">
    <div class="text-xl font-bold">Your second opinion</div>
    <div class="text-sm text-slate-500 mt-1">${esc(r.from)} said: <b>${esc(r.prior_diagnosis)}</b></div>
    <div class="grid grid-cols-2 gap-3 mt-4">
      <label class="border rounded-xl p-3 cursor-pointer has-[:checked]:border-emerald-500 has-[:checked]:bg-emerald-50"><input type="radio" name="verdict" value="agree" required> 👍 I agree</label>
      <label class="border rounded-xl p-3 cursor-pointer has-[:checked]:border-rose-500 has-[:checked]:bg-rose-50"><input type="radio" name="verdict" value="disagree"> 👎 I disagree</label></div>
    <label class="block text-sm font-medium mt-4">Your diagnosis</label>
    <input id="opDx" class="w-full border rounded-lg px-3 py-2 mt-1" placeholder="e.g. what you think it really is">
    <div class="flex gap-2 mt-5"><button type="button" class="border rounded-lg px-4 py-2" onclick="$('#opModal').remove()">Back to patient</button>
      <button class="flex-1 bg-emerald-600 text-white rounded-lg py-2 font-semibold">Submit opinion</button></div></form>`;
  document.body.appendChild(m);
}
function submitOpinion(sid) {
  const op = {verdict: document.querySelector('input[name=verdict]:checked')?.value, diagnosis: $('#opDx').value.trim()};
  $('#opModal').remove(); endSession(sid, op);
}
async function endSession(sid, opinion) {
  if (V) { await saveTranscript(sid); await stopVoice(); }
  sessionStorage['op_' + sid] = JSON.stringify(opinion || {});
  // Own route, so a reload on the reflection screen comes back to it and never reopens the talk.
  location.hash = `#/reflect/${sid}`;
}

/* ---------------- Reflection (before the feedback) ---------------- */
let R = null; // reflection state: sid, opinion, questions, answers
const stored = (k, d) => { try { return JSON.parse(sessionStorage[k] || 'null') || d; } catch (e) { return d; } };
async function viewReflectRoute(sid) {
  const [s, cases] = await Promise.all([api(`/api/session/${sid}`).catch(() => null), api('/api/cases')]);
  if (s && s.feedback) { location.hash = `#/feedback/${sid}`; return; }
  window.ROOM_CASE = cases.find(x => x.id === (s && s.case_id)) || window.ROOM_CASE || {};
  viewReflect(sid, stored('op_' + sid, {}));
}
function viewReflect(sid, opinion) {
  const qs = reflectQuestions(!!(window.ROOM_CASE && ROOM_CASE.referral));
  R = {sid, opinion: opinion || {}, questions: qs, answers: (R && R.sid === sid) ? R.answers : stored('rf_' + sid, {})};
  $('#view').innerHTML = `<div class="max-w-2xl mx-auto">${card(`<form onsubmit="event.preventDefault();submitReflection(true)">
    <div class="text-xl font-bold">Before your feedback</div>
    <div class="text-sm text-slate-500 mt-1">One optional question. Answer in your own words and the examiner compares your view with what happened, or skip it.</div>
    ${qs.map(q => `<label class="block text-sm font-medium mt-5" for="rq_${q.id}">${esc(q.question)} <span class="text-xs font-normal text-slate-500">(optional)</span></label>
      <textarea id="rq_${q.id}" rows="3" maxlength="1000" class="w-full border rounded-lg px-3 py-2 mt-1 text-sm" oninput="R.answers['${q.id}']=this.value;sessionStorage['rf_'+R.sid]=JSON.stringify(R.answers)">${esc(R.answers[q.id] || '')}</textarea>`).join('')}
    <div class="flex items-center gap-3 mt-5"><span class="flex-1"></span>
      <button type="button" id="rSkip" class="border rounded-lg px-4 py-2 text-sm" onclick="submitReflection(false)">Skip to feedback</button>
      <button id="rGo" class="bg-emerald-600 text-white rounded-lg px-6 py-2 font-semibold">Show feedback</button></div></form>`)}</div>`;
  $('#rq_' + qs[0].id).focus();
}
// withAnswer false is the skip path: nothing is sent. A blank answer with "Show feedback" behaves the same.
async function submitReflection(withAnswer = true) {
  if (!R) return;
  const {sid} = R, reflection = withAnswer ? buildReflection(R.questions, R.answers) : [];
  $('#view').innerHTML = card('<div class="text-center py-10">📝 The examiner is reviewing your interview…</div>');
  try {
    await api(`/api/session/${sid}/end`, {method: 'POST', body: JSON.stringify(reflection.length ? {...R.opinion, reflection} : {...R.opinion})});
  } catch (e) {
    $('#view').innerHTML = `<div class="max-w-2xl mx-auto">${card((reflection.length ? reflectCard(reflection, `The feedback could not load: ${e.message}`) : `<div class="text-sm text-rose-600">${esc(`The feedback could not load: ${e.message}`)}</div>`) +
      `<button class="mt-4 bg-emerald-600 text-white rounded-lg px-6 py-2 font-semibold" onclick="submitReflection(${withAnswer})">Try again</button>`)}</div>`;
    return;
  }
  R = null; delete sessionStorage['op_' + sid]; delete sessionStorage['rf_' + sid];
  location.hash = `#/feedback/${sid}`;
}
// The student's own words always show; the examiner's comparison is added when it exists.
function reflectCard(items, error) {
  if (!items || !items.length) return '';
  const edge = {correct: 'border-emerald-400', partly: 'border-amber-400', not_quite: 'border-rose-400'};
  return `<div class="font-semibold mb-1">Your reflection vs what happened</div>${items.map(it => `<div class="py-2 border-b last:border-0">
      <div class="text-xs text-slate-500">${esc(it.question)}</div>
      <div class="text-sm mt-0.5">You wrote: “${esc(it.answer)}”</div>
      ${it.comparison ? `<div class="text-sm text-slate-600 mt-1 rf-edge border-l-4 ${edge[it.verdict] || 'border-sky-400'} pl-3">${esc(it.comparison)}</div>` : ''}</div>`).join('')}
    ${error ? `<div class="text-sm text-rose-600 mt-2">${esc(error)}</div>` : ''}`;
}
function reflectError(rf) {
  if (!rf) return '';
  if (rf.error || !(rf.items || []).some(it => it.comparison)) return 'The examiner could not compare your reflection this time. Your answers are saved.';
  return '';
}

/* ---------------- Feedback ---------------- */
async function viewFeedback(sid) {
  const s = await api(`/api/session/${sid}`);
  const f = s.feedback;
  if (!f) { $('#view').innerHTML = s.reflection ? card(reflectCard(s.reflection, 'No feedback yet. Your answers are saved.')) : card('No feedback yet.'); return; }
  const rf = f.reflection || (s.reflection ? {items: s.reflection} : null);
  const reflectBlock = rf ? card(reflectCard(rf.items, reflectError(rf)), 'mt-5') : '';
  const names = {open_questions: 'Open questions', empathy: 'Empathy', structure: 'Structure', lay_language: 'Lay language', summarising: 'Summarising', ice: 'Ideas/Concerns/Expectations', adapted_communication: 'Adapted communication', de_escalation: 'De-escalation',
    setting: 'S – Setting', perception: 'P – Perception', invitation: 'I – Invitation', knowledge: 'K – Knowledge', emotions: 'E – Emotions', strategy: 'S – Strategy & summary'};
  const facts = f.facts.map(x => `<div class="flex gap-2 py-1.5 border-b last:border-0 text-sm">
      <span>${x.elicited ? '✅' : x.door ? '🚪' : (x.critical ? '❌' : '⚪')}</span>
      <div class="flex-1"><span class="${x.critical ? 'font-medium' : ''}">${esc(factDetail(x) || factTitle(x))}</span>${x.critical ? ' <span class="text-xs text-rose-500">critical</span>' : ''}
      ${x.door ? '<div class="text-xs text-slate-500">The patient raised this at the door. It does not count as found.</div>' : ''}
      ${x.evidence ? `<div class="text-xs text-slate-500">You asked: “${esc(x.evidence)}”</div>` : ''}</div></div>`).join('');
  const hist = Object.entries(f.history || {}).map(([k, v]) => `<div class="text-sm"><span class="text-slate-500">${esc(k.replaceAll('_', ' '))}:</span> ${esc(v)}</div>`).join('');
  const fold = (title, inner) => inner ? `<details class="mt-4 bg-white rounded-2xl shadow-sm border"><summary class="cursor-pointer font-semibold p-5">${title}</summary><div class="px-5 pb-5">${inner}</div></details>` : '';
  const avatar = (await api('/api/cases')).find(x => x.id === s.case_id)?.avatar || '🧑';
  const todo = [...(f.missed_red_flags || []).slice(0, 2).map(x => `<li class="text-rose-600">${esc(x)}</li>`), ...(f.improvements || []).slice(0, 2).map(x => `<li>${esc(x)}</li>`)].join('');
  const op = f.second_opinion;
  const opCard = op ? card(`<div class="flex flex-wrap gap-5 items-start">
      <div class="text-5xl">${op.verdict_correct ? '✅' : '❌'}</div>
      <div class="flex-1 min-w-[260px]"><div class="text-xl font-bold">${op.verdict_correct ? 'Your second opinion was right' : 'Your second opinion was wrong'}</div>
        <div class="text-sm mt-1">The previous doctor said <b>${esc(op.prior_diagnosis)}</b>, and that was <b>${op.prior_correct ? 'correct' : 'wrong'}</b>. You <b>${op.verdict === 'agree' ? 'agreed' : 'disagreed'}</b>${op.student_diagnosis ? `: “${esc(op.student_diagnosis)}”` : ''}.</div>
        ${op.comment ? `<p class="text-sm text-slate-600 mt-2">${esc(op.comment)}</p>` : ''}
        ${(op.key_findings || []).length ? `<div class="text-sm mt-2"><b>The findings that decide it:</b> ${op.key_findings.map(esc).join(' · ')}</div>` : ''}</div>
      <div class="text-sm w-40"><div class="flex justify-between"><span>Diagnosis</span><span>${op.diagnosis_score ?? '–'}/5</span></div>${bar(op.diagnosis_score || 0)}
        <div class="flex justify-between mt-2"><span>History backs it up</span><span>${op.reasoning_score ?? '–'}/5</span></div>${bar(op.reasoning_score || 0)}</div></div>`) + '<div class="h-5"></div>' : '';
  $('#view').innerHTML = `${opCard}
    ${card(`<div class="flex flex-wrap gap-6 items-center">
      <div class="text-center w-36"><div class="text-6xl font-bold ${f.critical_coverage >= 70 ? 'text-emerald-600' : f.critical_coverage >= 40 ? 'text-amber-500' : 'text-rose-500'}">${f.critical_coverage}%</div>
        <div class="text-sm text-slate-500">key facts found</div><div class="mt-1">${levelBadge(f.difficulty)}</div></div>
      <div class="flex-1 min-w-[260px]">${f.patient_voice ? `<div class="flex gap-3"><div class="text-4xl">${avatar}</div><div><p class="italic text-lg">“${esc(f.patient_voice)}”</p>
        <button class="mt-2 text-sm bg-sky-600 text-white rounded-lg px-3 py-1" onclick="playPV('${sid}', this)">▶ Hear it from the patient</button></div></div>` : `<p>${esc(f.summary)}</p>`}</div></div>`)}
    ${reflectBlock}
    <div class="grid md:grid-cols-2 gap-5 mt-5">
      ${card(`<div class="font-semibold mb-2">Do better next time</div>${todo ? `<ul class="list-disc ml-5 text-sm space-y-1">${todo}</ul>` : '<div class="text-sm text-slate-500">Nothing open from this interview.</div>'}
        <div class="mt-4 p-3 bg-emerald-50 rounded-lg text-sm">🤖 Your coach already booked practice for this. <a class="text-sky-700 underline" href="#/plan">See plan</a></div>`)}
      ${card(`<div class="font-semibold mb-3">Communication</div>${Object.entries(f.skills).map(([k, v]) => `<div class="mb-2" title="${esc((f.skill_comments || {})[k] || '')}"><div class="flex justify-between text-sm"><span>${names[k] || k}</span><span>${v}/5</span></div>${bar(v)}</div>`).join('')}`)}
    </div>
    ${debriefCards(f)}
    ${fold('💡 Replay: moments you could have followed up', cueCard(s, f))}
    ${fold('📈 How the patient\'s trust changed', trustCard(f))}
    ${fold('🔒 What the patient was hiding', facts)}
    ${fold('📋 Details: summary, strengths, structured history, diagnosis', `<p class="text-sm">${esc(f.summary)}</p>
      <div class="font-semibold mt-3 mb-1">Strengths</div><ul class="list-disc ml-5 text-sm">${(f.strengths || []).map(x => `<li>${esc(x)}</li>`).join('')}</ul>
      <div class="font-semibold mt-3 mb-1">Structured history</div>${hist}
      <div class="font-semibold mt-3 mb-1">Examiner diagnosis</div><p class="text-sm">${esc(f.diagnosis)}</p>
      ${f.latency?.median_ms ? `<div class="text-xs text-slate-400 mt-3">All facts: ${f.coverage}% · patient reply median ${f.latency.median_ms} ms</div>` : ''}`)}`;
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
  return `<div class="space-y-2 max-h-[32rem] overflow-auto pr-1">${rows}</div>`;
}
// Built at /end from the saved transcript; a cause that blames the student only appears when the mood history recorded one.
function debriefCards(f) {
  const d = f.debrief; if (!d) return '';
  const icon = {full: '✅', cover: '🔒', door: '🚪', hint: '💡', none: '⚪'};
  const q = t => `“${esc(t)}”`;
  const held = (d.held_back || []).map(r => `<div class="flex gap-2 py-3 border-b last:border-0 text-sm">
      <span>${icon[r.status] || '⚪'}</span>
      <div class="flex-1"><div><span class="${r.critical ? 'font-medium' : ''}">${esc(r.title || factTitle(r))}</span>${r.critical ? ' <span class="text-xs text-rose-500">critical</span>' : ''}</div>
        ${r.title && r.detail ? `<div class="text-xs text-slate-500">${esc(r.detail)}</div>` : ''}
        <div class="text-xs font-semibold text-slate-500 mt-0.5">${esc(r.label)}</div>
        ${r.student_before ? `<div class="text-xs text-slate-500 mt-1">You: ${q(r.student_before)}</div>` : ''}
        ${r.patient_said && r.status !== 'full' ? `<div class="text-xs text-slate-500">${esc(d.name)}: ${q(r.patient_said)}</div>` : ''}
        ${r.cause ? `<div class="mt-1 ${r.blamed || r.status === 'door' ? 'text-rose-600' : 'text-slate-600'}">${esc(r.cause)}</div>` : ''}
        ${r.status !== 'full' && r.reason ? `<div class="text-slate-600 mt-1">${esc(r.reason)}</div>` : ''}
        ${r.try_instead ? `<div class="mt-1 text-emerald-600">${esc(r.try_instead)}</div>` : ''}</div></div>`).join('');
  const tone = {met: 'text-emerald-600', violated: 'text-rose-600'};
  const needs = (d.needs || []).map(n => `<div class="flex gap-3 py-2 border-b last:border-0 text-sm">
      <span class="flex-1">${esc(n.need)}</span><span class="shrink-0 ${tone[n.status] || 'text-slate-500'}">${esc(n.text)}</span></div>`).join('');
  const rup = (d.ruptures || []).map(l => `<div class="text-sm py-1">${esc(l)}</div>`).join('');
  const gap = (d.unscored ? `<div class="text-xs text-slate-500 mt-2">The live scorer did not answer for ${esc(d.unscored)} of ${esc(d.turns)} turns. Those turns show no cause.</div>` : '') +
    (d.grader === false ? '<div class="text-xs text-slate-500 mt-2">The examiner did not answer this time, so these rows come from word matching on the transcript only.</div>' : '');
  return (held ? card(`<div class="font-semibold mb-1">What ${esc(d.name)} held back, and why</div>${held}${gap}`, 'mt-5') : '') +
    (needs || rup ? card(`<div class="font-semibold mb-1">What ${esc(d.name)} needed from you</div>${needs}
      ${rup ? `<div class="font-semibold mt-4 mb-1">When the talk broke down</div>${rup}` : ''}${held ? '' : gap}`, 'mt-5') : '');
}
function trustCard(f) {
  const h = f.trust || []; if (!h.length) return '';
  const start = h[0].trust - h[0].delta, pts = [start, ...h.map(x => x.trust)];
  const W = 600, H = 120, x = i => 10 + i * (W - 20) / Math.max(1, pts.length - 1), y = v => H - 10 - v * (H - 20) / 100;
  const line = pts.map((v, i) => `${x(i)},${y(v)}`).join(' ');
  const moments = [...h].filter(m => m.delta).sort((a, b) => Math.abs(b.delta) - Math.abs(a.delta)).slice(0, 5).map(m =>
    `<div class="flex gap-2 text-sm py-1"><span class="font-semibold w-10 shrink-0 ${m.delta > 0 ? 'text-emerald-600' : 'text-rose-600'}">${m.delta > 0 ? '+' : ''}${m.delta}</span>
     <div><span class="text-slate-500">“${esc(m.said)}”</span> → ${esc(m.reason)} ${(EMO[m.emotion] || [''])[0]}</div></div>`).join('');
  return `<div><div class="text-sm text-slate-500 mb-1">Trust ${start} → <b style="color:${trustColor(pts.at(-1))}">${pts.at(-1)}</b></div>
    <svg viewBox="0 0 ${W} ${H}" class="w-full h-28"><rect x="0" y="${y(100)}" width="${W}" height="${y(65) - y(100)}" fill="#10b98115"/><rect x="0" y="${y(35)}" width="${W}" height="${y(0) - y(35)}" fill="#f43f5e15"/>
      <polyline points="${line}" fill="none" stroke="#0ea5e9" stroke-width="3" stroke-linejoin="round"/>${pts.map((v, i) => `<circle cx="${x(i)}" cy="${y(v)}" r="3.5" fill="${trustColor(v)}"/>`).join('')}</svg>
    <div class="text-xs text-slate-500 mb-2">Green zone: the patient opens up. Red zone: the patient holds back hidden facts.</div>${moments}</div>`;
}
