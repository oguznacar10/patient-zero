const test = require('node:test');
const assert = require('node:assert');
const {talkMode, keyStartsTalk, keyEndsTalk, micEnabled} = require('../frontend/talk.js');

test('mode defaults to hold', () => {
  assert.strictEqual(talkMode(undefined), 'hold');
  assert.strictEqual(talkMode(null), 'hold');
  assert.strictEqual(talkMode('garbage'), 'hold');
  assert.strictEqual(talkMode('hold'), 'hold');
  assert.strictEqual(talkMode('open'), 'open');
});

test('space starts talking in hold mode', () => {
  assert.strictEqual(keyStartsTalk({key: ' ', repeat: false, tag: 'BODY', mode: 'hold'}), true);
});

test('other keys do not start talking', () => {
  assert.strictEqual(keyStartsTalk({key: 'a', repeat: false, tag: 'BODY', mode: 'hold'}), false);
  assert.strictEqual(keyStartsTalk({key: 'Enter', repeat: false, tag: 'BODY', mode: 'hold'}), false);
});

test('auto-repeat does not start talking', () => {
  assert.strictEqual(keyStartsTalk({key: ' ', repeat: true, tag: 'BODY', mode: 'hold'}), false);
});

test('space in a text field types a space', () => {
  for (const tag of ['INPUT', 'TEXTAREA', 'SELECT', 'input', 'textarea'])
    assert.strictEqual(keyStartsTalk({key: ' ', repeat: false, tag, mode: 'hold'}), false);
  assert.strictEqual(keyStartsTalk({key: ' ', repeat: false, tag: undefined, mode: 'hold'}), true);
});

test('open mic ignores the key', () => {
  assert.strictEqual(keyStartsTalk({key: ' ', repeat: false, tag: 'BODY', mode: 'open'}), false);
  assert.strictEqual(keyEndsTalk({key: ' ', mode: 'open'}), false);
});

test('space release ends talking, other keys do not', () => {
  assert.strictEqual(keyEndsTalk({key: ' ', mode: 'hold'}), true);
  assert.strictEqual(keyEndsTalk({key: 'a', mode: 'hold'}), false);
});

test('mic track follows hold, open and mute', () => {
  assert.strictEqual(micEnabled({mode: 'hold', muted: false, talking: false}), false);
  assert.strictEqual(micEnabled({mode: 'hold', muted: false, talking: true}), true);
  assert.strictEqual(micEnabled({mode: 'hold', muted: true, talking: true}), false);
  assert.strictEqual(micEnabled({mode: 'open', muted: false, talking: false}), true);
  assert.strictEqual(micEnabled({mode: 'open', muted: true, talking: false}), false);
});

test('space keeps its click on buttons and links, except the talk button', () => {
  for (const tag of ['BUTTON', 'A', 'button'])
    assert.strictEqual(keyStartsTalk({key: ' ', repeat: false, tag, mode: 'hold'}), false);
  assert.strictEqual(keyStartsTalk({key: ' ', repeat: false, tag: 'BUTTON', mode: 'hold', talkBtn: true}), true);
});

test('space in a contenteditable element types a space', () => {
  assert.strictEqual(keyStartsTalk({key: ' ', repeat: false, tag: 'DIV', mode: 'hold', editable: true}), false);
  assert.strictEqual(keyStartsTalk({key: ' ', repeat: false, tag: 'DIV', mode: 'hold', editable: false}), true);
});
