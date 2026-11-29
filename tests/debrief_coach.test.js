const test = require('node:test');
const assert = require('node:assert');
const {coachOn, coachText, factTitle, factDetail} = require('../frontend/coach.js');

test('a fact row title is its topic, never an author note', () => {
  const note = {id: 'sexual', topic: 'sexual_function', truth: "Not asked about; would say he hasn't noticed"};
  assert.strictEqual(factTitle(note), 'Sexual function');
  assert.strictEqual(factDetail(note), '');
  assert.strictEqual(factDetail({truth: 'No bowel movement for 2 days'}), 'No bowel movement for 2 days');
  assert.strictEqual(factTitle({id: 'red_neg'}), 'Red neg');
  assert.strictEqual(factTitle({}), 'Finding');
  assert.strictEqual(factTitle(null), 'Finding');
});

test('coach flag is read from the query string only when it is 1', () => {
  assert.strictEqual(coachOn('?coach=1'), true);
  assert.strictEqual(coachOn('?face=0&coach=1'), true);
  assert.strictEqual(coachOn('?coach=0'), false);
  assert.strictEqual(coachOn('?coach=true'), false);
  assert.strictEqual(coachOn(''), false);
  assert.strictEqual(coachOn(undefined), false);
});

test('a hash route never turns the coach view on', () => {
  assert.strictEqual(coachOn('#/room/abc?coach=1'.split('#')[0]), false);
});

test('coach line names the guard step and the last event', () => {
  assert.strictEqual(coachText({guard_step: 'wary', event: 'need_violated'}), 'Guard: wary · Last event: need broken');
  assert.strictEqual(coachText({guard_step: 'open'}), 'Guard: open · Last event: none yet');
  assert.strictEqual(coachText(null), '');
});

test('coach text has no em-dash', () => {
  for (const e of ['cue_picked_up', 'cue_missed', 'need_met', 'need_violated', 'rupture', 'repair', 'none'])
    assert.ok(!coachText({guard_step: 'neutral', event: e}).includes(String.fromCharCode(0x2014)));
});
