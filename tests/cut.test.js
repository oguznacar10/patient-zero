const test = require('node:test');
const assert = require('node:assert');
const {heardPart} = require('../frontend/cut.js');

const REPLY = 'Well, it started about two weeks ago. The pain is worse at night and I can barely sleep.';
const words = s => s.split(/\s+/).filter(Boolean);

test('nothing played', () => {
  assert.strictEqual(heardPart(REPLY, 0), '');
  assert.strictEqual(heardPart(REPLY, NaN), '');
  assert.strictEqual(heardPart(REPLY, 0.2), '');
});

test('half played gives a prefix of fewer words', () => {
  const h = heardPart(REPLY, 3);
  assert.ok(REPLY.startsWith(h));
  assert.ok(h.length > 0 && h !== REPLY);
  assert.ok(words(h).length <= Math.floor((3 - 0.3) * 2.2));
});

test('all played returns the full text', () => {
  assert.strictEqual(heardPart(REPLY, 60), REPLY);
});

test('bracket tags and speaker marks take no time', () => {
  const tagged = '[sighs] [nervous] Anna: He has been tired. Tobias: Tired.';
  const h = heardPart(tagged, 0.3 + 3 / 2.2);
  assert.strictEqual(h, '[sighs] [nervous] Anna: He has been');
  assert.strictEqual(heardPart(tagged, 0.3 + 5 / 2.2), tagged);
});

test('cut never lands mid-word', () => {
  for (let t = 0; t < 8; t += 0.05) {
    const h = heardPart(REPLY, t);
    assert.ok(REPLY.startsWith(h));
    if (h && h !== REPLY) assert.match(REPLY.slice(h.length), /^\s/, `cut at t=${t}`);
  }
});

test('estimate is never longer than the full text', () => {
  for (const text of [REPLY, '', '[sighs]', 'Yes.', '... - ...']) {
    for (const t of [0, 0.5, 1, 5, 100, Infinity]) {
      const h = heardPart(text, t);
      assert.ok(h.length <= text.length && text.startsWith(h));
    }
  }
});
