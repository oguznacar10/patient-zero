const test = require('node:test');
const assert = require('node:assert');
const {REFLECT_MIN_WORDS, reflectQuestions, wordCount, reflectionReady, buildReflection} = require('../frontend/reflection.js');

test('three questions, second-opinion cases ask about the deciding finding', () => {
  const plain = reflectQuestions(false), so = reflectQuestions(true);
  assert.strictEqual(plain.length, 3);
  assert.deepStrictEqual(plain.map(q => q.id), so.map(q => q.id));
  assert.match(plain[0].question, /working diagnosis/);
  assert.match(so[0].question, /second opinion/);
});

test('question text has no em-dash', () => {
  for (const q of [...reflectQuestions(false), ...reflectQuestions(true)]) assert.ok(!q.question.includes(String.fromCharCode(0x2014)));
});

test('word count ignores extra spaces', () => {
  assert.strictEqual(wordCount('  a  b\nc '), 3);
  assert.strictEqual(wordCount(''), 0);
  assert.strictEqual(wordCount(undefined), 0);
});

test('ready only when every answer has enough words', () => {
  const qs = reflectQuestions(false);
  const few = Array(REFLECT_MIN_WORDS - 1).fill('w').join(' '), enough = Array(REFLECT_MIN_WORDS).fill('w').join(' ');
  assert.strictEqual(reflectionReady(qs, {}), false);
  assert.strictEqual(reflectionReady(qs, {diagnosis: enough, missed_question: enough, patient_feeling: few}), false);
  assert.strictEqual(reflectionReady(qs, {diagnosis: enough, missed_question: enough, patient_feeling: enough}), true);
});

test('build keeps the question text and the trimmed answer', () => {
  const qs = reflectQuestions(false);
  const r = buildReflection(qs, {diagnosis: '  reflux after meals ', missed_question: 'x', patient_feeling: 'y'});
  assert.deepStrictEqual(r[0], {id: 'diagnosis', question: qs[0].question, answer: 'reflux after meals'});
  assert.strictEqual(r.length, 3);
});
