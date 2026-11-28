// Part of a patient reply the student heard before talking over it, estimated from the played audio time.
// Errs on fewer words (slow rate, lead-in subtracted): words the student did not hear must never count as said.
// Returns the raw text itself when everything was heard, else a raw prefix that ends at a word boundary.
// Bracket tags ([sighs]) and speaker marks (Anna:) are not spoken words, so they take no time in the estimate.
function heardPart(raw, seconds, wordsPerSec = 2.2, leadSec = 0.3) {
  raw = raw || '';
  const n = Math.floor(Math.max(0, (Number(seconds) || 0) - leadSec) * wordsPerSec);
  let said = 0, end = 0;
  for (const m of raw.matchAll(/\[[^\]]{1,40}\]|\p{Lu}\p{L}*(?: here)?:(?=\s|$)|\S+/gu)) {
    const tok = m[0];
    if (tok.startsWith('[') || /:$/.test(tok) && /^\p{Lu}/u.test(tok) || !/[\p{L}\p{N}]/u.test(tok)) continue;
    if (said === n) return raw.slice(0, end);
    said++; end = m.index + tok.length;
  }
  return raw;
}
if (typeof module !== 'undefined') module.exports = {heardPart};
