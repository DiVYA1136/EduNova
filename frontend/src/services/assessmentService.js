import api from "./api";

/** One answer as the API expects it: selected_option for choices, text_answer for written answers. */
export const answerPayload = (questionId, value) =>
  typeof value === "string" ? { question_id: Number(questionId), text_answer: value }
    : { question_id: Number(questionId), selected_option: value ?? null };

export const assessmentService = {
  list: (courseId) => api.get("/assessments", { params: { course_id: courseId || undefined } }).then((r) => r.data),
  get: (id) => api.get(`/assessments/${id}`).then((r) => r.data),
  create: (payload) => api.post("/assessments", payload).then((r) => r.data),
  update: (id, payload) => api.put(`/assessments/${id}`, payload).then((r) => r.data),
  setQuestions: (id, questionIds, newQuestions = []) =>
    api.put(`/assessments/${id}/questions`, { question_ids: questionIds, new_questions: newQuestions }).then((r) => r.data),
  publish: (id) => api.post(`/assessments/${id}/publish`).then((r) => r.data),
  unpublish: (id) => api.post(`/assessments/${id}/unpublish`).then((r) => r.data),
  remove: (id) => api.delete(`/assessments/${id}`),
  submissions: (id) => api.get(`/assessments/${id}/submissions`).then((r) => r.data),
  // attempt lifecycle (student)
  start: (id) => api.post(`/assessments/${id}/start`).then((r) => r.data),
  status: (attemptId) => api.get(`/attempts/${attemptId}/status`).then((r) => r.data),
  /** value: option index (choice questions) or text (written questions). */
  saveAnswer: (attemptId, questionId, value) =>
    api.put(`/attempts/${attemptId}/answers`, answerPayload(questionId, value)).then((r) => r.data),
  fullscreenExit: (attemptId, answers) => api.post(`/attempts/${attemptId}/fullscreen-exit`, { answers }).then((r) => r.data),
  submit: (attemptId, answers) => api.post(`/attempts/${attemptId}/submit`, { answers }).then((r) => r.data),
  myResults: () => api.get("/results/me").then((r) => r.data),
  result: (attemptId) => api.get(`/results/${attemptId}`).then((r) => r.data),
};
