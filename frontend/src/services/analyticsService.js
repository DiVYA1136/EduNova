import api from "./api";

export const analyticsService = {
  admin: () => api.get("/analytics/admin").then((r) => r.data),
  instructor: (courseId) => api.get("/analytics/instructor", { params: { course_id: courseId || undefined } }).then((r) => r.data),
  instructorAssessment: (id) => api.get(`/analytics/instructor/assessments/${id}`).then((r) => r.data),
  instructorStudent: (id) => api.get(`/analytics/instructor/students/${id}`).then((r) => r.data),
  student: () => api.get("/analytics/student").then((r) => r.data),
  recommendations: () => api.get("/student/recommendations").then((r) => r.data),
};
