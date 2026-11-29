// Hold-to-talk decisions. Pure, so they can be tested without a browser.
// Space must never steal typing from a text field, and key auto-repeat must not restart a turn.
const TYPING_TAGS = ['INPUT', 'TEXTAREA', 'SELECT'];
// Space already activates these, so the talk button is the only one of them Space may drive.
const CLICK_TAGS = ['BUTTON', 'A', 'SUMMARY'];
const isSpace = key => key === ' ' || key === 'Spacebar';
// Anything but 'open' counts as hold: the safe default for a loud room.
function talkMode(stored) { return stored === 'open' ? 'open' : 'hold'; }
// Does this keydown start talking? tag is the upper-case tag name of the event target.
function keyStartsTalk({key, repeat, tag, mode, editable, talkBtn}) {
  const t = (tag || '').toUpperCase();
  return mode === 'hold' && isSpace(key) && !repeat && !editable && !TYPING_TAGS.includes(t) && (talkBtn || !CLICK_TAGS.includes(t));
}
// Does this keyup end talking? No tag check: a release must always end the turn, wherever focus went.
function keyEndsTalk({key, mode}) { return mode === 'hold' && isSpace(key); }
// Should the microphone track send audio? Open mic follows the mute button only.
function micEnabled({mode, muted, talking}) { return !muted && (mode === 'open' || !!talking); }
if (typeof module !== 'undefined') module.exports = {talkMode, keyStartsTalk, keyEndsTalk, micEnabled};
