// Reflection step between the end of the interview and the feedback. Pure, so it can be tested without a browser.
// One optional question; the student can always go straight to the feedback.
function reflectQuestions(isReferral) {
  return [isReferral
    ? {id: 'diagnosis', question: 'Which one finding decides your second opinion, and why?'}
    : {id: 'diagnosis', question: 'What is your working diagnosis, and the one finding that decides it?'}];
}
// What the student saw and wrote, stored as is: the question text travels with the answer. An empty answer gives [].
function buildReflection(questions, answers) {
  return questions
    .map(q => ({id: q.id, question: q.question, answer: String((answers || {})[q.id] || '').trim()}))
    .filter(r => r.answer);
}
if (typeof module !== 'undefined') module.exports = {reflectQuestions, buildReflection};
