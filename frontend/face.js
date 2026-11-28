// Live patient face: an Anam avatar that talks to the ElevenLabs agent by itself (engine 'anam').
// Needs the vendored SDK (global `anam`) and app.js globals (V, T, STATUS, $, esc, renderLog, saveTranscript, reportMood, setAvatar, markLatency, stripTags).
// Face state lives in V.face and the microphone in V.mic, so applyMic, toggleMute, bindTalk and talk.js work unchanged.
const FACE_SILENT_MS = 8000;
const FACE_ENDED = 'The face ended. Continue by typing, or end the interview.';
const voiceName = () => STATUS.voice_engine === 'elevenlabs' ? 'ElevenLabs v4 voice' : 'OpenAI Realtime voice';
function faceWanted() {
  return STATUS.face === 'anam' && typeof anam !== 'undefined' && new URLSearchParams(location.search).get('face') !== '0' && localStorage.face !== 'off';
}
function engineLine(text) {
  let el = $('#engine');
  if (!el) { const vs = $('#vstate'); if (!vs) return; vs.insertAdjacentHTML('afterend', '<div id="engine" class="text-xs text-slate-400 mt-1"></div>'); el = $('#engine'); }
  el.textContent = text;
}
// true: the face runs (or the room was left); false: the caller starts the voice engine instead.
async function startFace(sid) {
  if (!faceWanted()) { if (STATUS.face === 'anam') engineLine(`Face off, ${voiceName()}`); return false; }
  const here = () => location.hash === '#/room/' + sid;
  // Microphone first: a denied microphone ends here with one message, no fallback that would ask again.
  const mic = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true}});
  let token;
  try {
    const r = await fetch(`/api/session/${sid}/face`, {method: 'POST'});
    const d = await r.json().catch(() => ({}));
    if (!r.ok || !d.sessionToken) throw new Error(d.reason || 'face unavailable');
    token = d.sessionToken;
  } catch (err) {
    mic.getTracks().forEach(t => t.stop());
    engineLine(`Face unavailable (${err.message}), ${voiceName()}`);
    return !here();
  }
  if (!here()) { mic.getTracks().forEach(t => t.stop()); return true; }
  V = {sid, lat: [], items: {}, engine: 'anam', talkMode: talkMode(localStorage.talkMode), held: {ptr: false, key: false}, talking: false, muted: false, mic};
  const v = V, f = v.face = {client: null, base: T.slice(), typed: [], rows: 0, seen: new Set(), users: new Set(), lat: {}, gotText: false, ended: false, timer: null, on: []};
  applyMic(); bindTalk();
  faceMount(f);
  $('#vstate').textContent = 'Connecting face…';
  try {
    const client = f.client = anam.createClient(token);
    const E = anam.AnamEvent;
    const on = (ev, cb) => { client.addListener(ev, cb); f.on.push([ev, cb]); };
    // Listeners go on before streamToVideoElement, or startup events are missed.
    on(E.VIDEO_STREAM_STARTED, () => faceAudible(f));
    on(E.AUDIO_STREAM_STARTED, s => { f.audio = s; faceAudible(f); });
    on(E.VIDEO_PLAY_STARTED, () => {
      if (V !== v || f.ended) return;
      faceShow(f, true); faceAudible(f);
      clearTimeout(f.timer); f.timer = setTimeout(() => { if (!f.gotText) faceFail(v, 'the face did not speak'); }, FACE_SILENT_MS);
    });
    on(E.MESSAGE_STREAM_EVENT_RECEIVED, ev => faceChunk(v, ev));
    on(E.MESSAGE_HISTORY_UPDATED, msgs => faceHistory(v, msgs));
    on(E.USER_SPEECH_STARTED, () => { if (V === v && !f.ended) setAvatar('listening'); });
    on(E.USER_SPEECH_ENDED, () => { if (V === v && !f.ended) { V.tStop = performance.now(); setAvatar('thinking'); } });
    on(E.CONNECTION_CLOSED, () => faceClosed(v, 'the face connection closed'));
    on(E.MIC_PERMISSION_DENIED, () => faceClosed(v, 'microphone blocked'));
    on(E.SERVER_WARNING, msg => console.warn('anam:', msg));
    await client.streamToVideoElement('faceVideo', mic);
  } catch (err) {
    console.warn('anam:', err && err.message);
    // V !== v: a close event already ran the fallback, or the room was left; starting the voice engine here would open a second talk.
    if (V !== v) return true;
    await stopVoice();
    engineLine(`Face did not connect, ${voiceName()}`);
    return !here();
  }
  if (V !== v) return true;
  engineLine('Live face: Anam + ElevenLabs agent');
  if (!f.timer && !f.gotText) f.timer = setTimeout(() => { if (!f.gotText) faceFail(v, 'the face did not start'); }, FACE_SILENT_MS);
  V.saver = setInterval(() => saveTranscript(sid), 4000);
  return true;
}
function faceMount(f) {
  const a = $('#avatar'); if (!a) return;
  f.cls = a.className; f.emoji = a.textContent;
  a.innerHTML = `<span id="faceEmoji">${esc(f.emoji)}</span><video id="faceVideo" autoplay playsinline class="hidden w-full h-full object-cover"></video>`;
}
function faceShow(f, on) {
  const a = $('#avatar'), vid = $('#faceVideo'); if (!a || !vid) return;
  a.className = on ? 'w-72 max-w-full aspect-[16/10] rounded-2xl bg-black border-8 overflow-hidden flex items-center justify-center transition-all duration-700' : f.cls;
  vid.classList.toggle('hidden', !on); $('#faceEmoji').classList.toggle('hidden', on);
}
// The persona audio may arrive on a stream the video element does not show; then it plays in a hidden element.
function faceAudible(f) {
  const vid = $('#faceVideo'), a = f.audio;
  if (!a || !vid || f.extra || !(vid.srcObject instanceof MediaStream)) return;
  const ids = new Set(vid.srcObject.getAudioTracks().map(t => t.id));
  if (a.getAudioTracks().every(t => ids.has(t.id))) return;
  const el = f.extra = document.createElement('audio');
  el.autoplay = true; el.srcObject = a; el.style.display = 'none'; document.body.appendChild(el); el.play().catch(() => {});
}
function faceChunk(v, ev) {
  const f = v.face; if (V !== v || f.ended || ev.role !== 'persona') return;
  if (!f.seen.has(ev.id)) {
    f.seen.add(ev.id); f.gotText = true; clearTimeout(f.timer);
    markLatency(); if (v.lastLat != null) { f.lat[ev.id] = v.lastLat; v.lastLat = null; }
  }
  setAvatar(ev.endOfSpeech ? 'idle' : 'speaking');
}
function faceTalkedOver(prev) { return !!(prev && prev.role === 'persona' && prev.interrupted); }
function faceText(m) {
  if (m.role !== 'persona') return (m.content || '').trim();
  const t = stripTags(m.content);
  return m.interrupted && t ? t.replace(/[\s.,;:!?-]+$/, '') + '...' : t;
}
// The SDK sends the whole history at each end of speech; the log is rebuilt from it, typed lines kept in place.
function faceHistory(v, msgs) {
  const f = v.face; if (V !== v || f.ended) return;
  const now = Date.now() / 1000, last = new Map();
  // The SDK pushes each user chunk as its own entry, so one id can repeat: one row per id, latest content.
  msgs.forEach(m => last.set(m.id, m));
  const uniq = [...last.values()].filter(m => (m.content || '').trim());
  const rows = uniq.map(m => {
    const e = v.items[m.id] || (v.items[m.id] = {role: m.role === 'persona' ? 'patient' : 'user', ts: now});
    e.text = faceText(m); if (f.lat[m.id]) e.latency_ms = f.lat[m.id];
    return e;
  });
  if (uniq.some(m => m.role === 'persona')) { f.gotText = true; clearTimeout(f.timer); }
  uniq.forEach((m, k) => {
    if (m.role === 'persona' || f.users.has(m.id)) return;
    f.users.add(m.id);
    const text = m.content.trim(), i = f.typed.findIndex(t => t.text === text);
    if (i >= 0) { f.typed.splice(i, 1); return; }
    // The student talked over the patient when the persona line just before this one was cut short.
    const prev = uniq.slice(0, k).reverse().find(p => p.role === 'persona'), cut = faceTalkedOver(prev);
    if (cut) v.items[m.id].interrupted = true;
    reportMood(v.sid, text, cut);
  });
  f.rows = rows.length;
  let k = 0; const out = rows.slice();
  f.typed.forEach(t => out.splice(Math.min(t.at + k++, out.length), 0, t));
  T = [...f.base, ...out]; renderLog();
}
// Chat form hook. false: no live face, the caller uses the existing paths.
function faceSend(text) {
  const f = V && V.face; if (!f || f.ended || !f.client) return false;
  try { f.client.sendUserMessage(text); }
  catch (e) { T.push({role: 'system', text: 'The face is not ready yet. Try again in a moment.'}); renderLog(); return true; }
  const e = {role: 'user', text, ts: Date.now() / 1000, at: f.rows}; f.typed.push(e); T.push(e);
  V.tStop = performance.now(); renderLog(); reportMood(V.sid, text);
  return true;
}
function faceContext(text) {
  const f = V && V.face; if (!f || f.ended || !f.client || typeof f.client.addContext !== 'function' || !text) return;
  try { f.client.addContext(text); } catch (e) {}
}
function faceDetach(f) {
  clearTimeout(f.timer);
  if (f.client) f.on.forEach(([ev, cb]) => { try { f.client.removeListener(ev, cb); } catch (e) {} });
  f.on = [];
  if (f.extra) { f.extra.srcObject = null; f.extra.remove(); f.extra = null; }
}
async function stopFace(f) {
  f.ended = true; faceDetach(f); faceShow(f, false);
  if (f.client) { try { await f.client.stopStreaming(); } catch (e) {} }
}
// Before the first patient words: fall back to the voice engine. After: keep the transcript, typing goes to /chat.
async function faceClosed(v, why) {
  const f = v.face; if (V !== v || f.ended) return;
  if (!f.gotText) return faceFail(v, why);
  f.ended = true; faceDetach(f); faceShow(f, false);
  v.mic.getTracks().forEach(t => t.stop()); unbindTalk();
  const tb = $('#talkBtn'); if (tb) tb.classList.add('hidden');
  T.push({role: 'system', text: FACE_ENDED}); renderLog();
  if ($('#vstate')) $('#vstate').textContent = FACE_ENDED;
  engineLine(`Face ended (${why}), text only`);
  try { await saveTranscript(v.sid); } catch (e) {}
}
async function faceFail(v, why) {
  if (V !== v || v.face.ended) return;
  await stopVoice();
  if (location.hash !== '#/room/' + v.sid) return;
  engineLine(`Face stopped (${why}), ${voiceName()}`);
  try { await startVoice(v.sid, true); } catch (err) { if ($('#vstate')) $('#vstate').textContent = 'Voice failed: ' + err.message + ' - use text.'; }
}
