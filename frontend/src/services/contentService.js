import api from "./api";

export const contentService = {
  modules: (courseId) => api.get(`/courses/${courseId}/modules`).then((r) => r.data),
  createModule: (courseId, payload) => api.post(`/courses/${courseId}/modules`, payload).then((r) => r.data),
  updateModule: (id, payload) => api.put(`/modules/${id}`, payload).then((r) => r.data),
  removeModule: (id) => api.delete(`/modules/${id}`),
  createLesson: (moduleId, payload) => api.post(`/modules/${moduleId}/lessons`, payload).then((r) => r.data),
  updateLesson: (id, payload) => api.put(`/lessons/${id}`, payload).then((r) => r.data),
  removeLesson: (id) => api.delete(`/lessons/${id}`),
  complete: (id) => api.post(`/lessons/${id}/complete`).then((r) => r.data),
  uncomplete: (id) => api.delete(`/lessons/${id}/complete`),
  myProgress: () => api.get("/progress/me").then((r) => r.data),
  courseProgress: (courseId) => api.get(`/progress/course/${courseId}`).then((r) => r.data),
};
