import api from "./api";

export const practiceService = {
  topics: (courseId) => api.get("/practice/topics", { params: { course_id: courseId } }).then((r) => r.data),
  start: (courseId, topic, count) => api.post("/practice/start", { course_id: courseId, topic, count }).then((r) => r.data),
  answer: (sessionId, questionId, option) =>
    api.post(`/practice/${sessionId}/answer`, { question_id: questionId, selected_option: option }).then((r) => r.data),
  finish: (sessionId) => api.post(`/practice/${sessionId}/finish`).then((r) => r.data),
  history: () => api.get("/practice/history").then((r) => r.data),
};
