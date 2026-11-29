const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const {reflectQuestions, buildReflection} = require('../frontend/reflection.js');

test('one question, second-opinion cases ask about the deciding finding', () => {
  const plain = reflectQuestions(false), so = reflectQuestions(true);
  assert.strictEqual(plain.length, 1);
  assert.strictEqual(so.length, 1);
  assert.strictEqual(plain[0].question, 'What is your working diagnosis, and the one finding that decides it?');
  assert.strictEqual(so[0].question, 'Which one finding decides your second opinion, and why?');
});

test('question text has no em-dash', () => {
  for (const q of [...reflectQuestions(false), ...reflectQuestions(true)]) assert.ok(!q.question.includes(String.fromCharCode(0x2014)));
});

test('build keeps the question text and the trimmed answer, with no word minimum', () => {
  const qs = reflectQuestions(false);
  const r = buildReflection(qs, {diagnosis: '  reflux '});
  assert.deepStrictEqual(r, [{id: 'diagnosis', question: qs[0].question, answer: 'reflux'}]);
});

test('empty, blank or missing answer builds nothing (skip path)', () => {
  const qs = reflectQuestions(false);
  assert.deepStrictEqual(buildReflection(qs, {diagnosis: ' \n '}), []);
  assert.deepStrictEqual(buildReflection(qs, {}), []);
  assert.deepStrictEqual(buildReflection(qs, undefined), []);
});

test('screen marks the question optional and offers both actions', () => {
  const src = fs.readFileSync(__dirname + '/../frontend/app.js', 'utf8');
  assert.match(src, /\(optional\)/);
  assert.match(src, />Show feedback</);
  assert.match(src, />Skip to feedback</);
  assert.ok(!/reflectionReady|REFLECT_MIN_WORDS/.test(src));
});
