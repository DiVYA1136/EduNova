import api from "./api";

export const answerReviewService = {
  queue: (courseId, { assessmentId, includeReviewed } = {}) =>
    api.get("/answer-review", { params: { course_id: courseId, assessment_id: assessmentId || undefined,
      include_reviewed: includeReviewed || undefined } }).then((r) => r.data),
  mark: (answerId, marks, feedback = "") => api.post(`/answer-review/${answerId}`, { marks, feedback }).then((r) => r.data),
  // the server waits for the AI (up to the AI timeout), so allow longer than the default
  suggest: (answerId) => api.post(`/answer-review/${answerId}/suggest`, null, { timeout: 200000 }).then((r) => r.data),
};
