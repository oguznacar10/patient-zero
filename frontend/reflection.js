// Reflection step between the end of the interview and the feedback. Pure, so it can be tested without a browser.
const REFLECT_MIN_WORDS = 3;
function reflectQuestions(isReferral) {
  return [
    isReferral
      ? {id: 'diagnosis', question: 'Which one finding decides your second opinion, and why?'}
      : {id: 'diagnosis', question: 'What is your working diagnosis and the one finding that decides it?'},
    {id: 'missed_question', question: 'Which question do you wish you had asked?'},
    {id: 'patient_feeling', question: 'How did the patient feel about you at the end, and why?'}];
}
function wordCount(s) { return String(s || '').trim().split(/\s+/).filter(Boolean).length; }
function reflectionReady(questions, answers) {
  return questions.every(q => wordCount((answers || {})[q.id]) >= REFLECT_MIN_WORDS);
}
// What the student saw and wrote, stored as is: the question text travels with the answer.
function buildReflection(questions, answers) {
  return questions.map(q => ({id: q.id, question: q.question, answer: String((answers || {})[q.id] || '').trim()}));
}
if (typeof module !== 'undefined') module.exports = {REFLECT_MIN_WORDS, reflectQuestions, wordCount, reflectionReady, buildReflection};
