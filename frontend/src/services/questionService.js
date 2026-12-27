import api from "./api";

export const questionService = {
  // the server waits up to 90 s for the AI per round (up to 3 rounds to reach the exact count), so allow plenty of time
  generate: (payload) => api.post("/questions/generate", payload, { timeout: 400000 }).then((r) => r.data),
  /** filters: { status, question_type, difficulty, source, search, topic } — all optional, combined on the server. */
  list: (courseId, filters = {}) => {
    const f = typeof filters === "string" ? { status: filters } : filters;
    const params = { course_id: courseId, status_filter: f.status || undefined, question_type: f.question_type || undefined,
      difficulty: f.difficulty || undefined, source: f.source || undefined, search: f.search?.trim() || undefined,
      topic: f.topic || undefined };
    return api.get("/questions", { params }).then((r) => r.data);
  },
  create: (payload) => api.post("/questions", payload).then((r) => r.data),
  update: (id, payload) => api.put(`/questions/${id}`, payload).then((r) => r.data),
  remove: (id) => api.delete(`/questions/${id}`),
  approve: (id) => api.post(`/questions/${id}/approve`).then((r) => r.data),
  reject: (id, reason = "") => api.post(`/questions/${id}/reject`, { reason }).then((r) => r.data),
  regenerate: (id) => api.post(`/questions/${id}/regenerate`, null, { timeout: 200000 }).then((r) => r.data),
  bulkReview: (ids, action, reason = "") => api.post("/questions/bulk-review", { ids, action, reason }).then((r) => r.data),
  history: (id) => api.get(`/questions/${id}/history`).then((r) => r.data),
};
