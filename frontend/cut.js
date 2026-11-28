// Part of a patient reply the student heard before talking over it, estimated from the played audio time.
// Errs on fewer words (slow rate, lead-in subtracted): words the student did not hear must never count as said.
// Returns the raw text itself when everything was heard, else a raw prefix that ends at a word boundary.
// Speaker marks (Anna:) are not voiced, so they take no time. Bracket tags ([sighs]) may be voiced as a sound,
// so each takes one word of time but never counts as said.
function heardPart(raw, seconds, wordsPerSec = 2.2, leadSec = 0.3) {
  raw = raw || '';
  const n = Math.floor(Math.max(0, (Number(seconds) || 0) - leadSec) * wordsPerSec);
  let slots = 0, end = 0;
  for (const m of raw.matchAll(/\[[^\]]{1,40}\]|\p{Lu}\p{L}*(?: here)?:(?=\s|$)|\S+/gu)) {
    const tok = m[0], tag = tok.startsWith('[');
    if (!tag && (/:$/.test(tok) && /^\p{Lu}/u.test(tok) || !/[\p{L}\p{N}]/u.test(tok))) continue;
    if (slots === n) return raw.slice(0, end);
    slots++; if (!tag) end = m.index + tok.length;
  }
  return raw;
}
if (typeof module !== 'undefined') module.exports = {heardPart};
