// Presenter switch for the talk room. Pure, so it can be tested without a browser.
// The flag lives in the query string (?coach=1 before the #): the app routes on the hash, and a hash change keeps the query.
function coachOn(search) {
  try { return new URLSearchParams(search || '').get('coach') === '1'; } catch (e) { return false; }
}
const EVENT_WORDS = {cue_picked_up: 'picked up the hint', cue_missed: 'missed the hint', need_met: 'need met', need_violated: 'need broken',
  rupture: 'rupture', repair: 'repair', none: 'nothing new'};
// One line for the presenter: the patient's guard step and the last scored event.
function coachText(m) {
  if (!m) return '';
  const step = m.guard_step || 'unknown', ev = m.event ? (EVENT_WORDS[m.event] || String(m.event).replaceAll('_', ' ')) : 'none yet';
  return `Guard: ${step} · Last event: ${ev}`;
}
if (typeof module !== 'undefined') module.exports = {coachOn, coachText, EVENT_WORDS};
