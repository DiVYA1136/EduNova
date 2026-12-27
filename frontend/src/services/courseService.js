import api from "./api";

export const courseService = {
  list: () => api.get("/courses").then((r) => r.data),
  get: (id) => api.get(`/courses/${id}`).then((r) => r.data),
  create: (payload) => api.post("/courses", payload).then((r) => r.data),
  update: (id, payload) => api.put(`/courses/${id}`, payload).then((r) => r.data),
  remove: (id) => api.delete(`/courses/${id}`),
  assignInstructor: (id, instructorId) =>
    api.put(`/courses/${id}/instructor`, { instructor_id: instructorId }).then((r) => r.data),
  enrollments: (id) => api.get(`/courses/${id}/enrollments`).then((r) => r.data),
  enroll: (id, studentIds) => api.post(`/courses/${id}/enrollments`, { student_ids: studentIds }).then((r) => r.data),
  unenroll: (id, studentId) => api.delete(`/courses/${id}/enrollments/${studentId}`),
};
