import api from "./api";

const paged = (r) => ({ items: r.data, total: Number(r.headers["x-total-count"] ?? r.data.length) });
const clean = (params) => Object.fromEntries(Object.entries(params).filter(([, v]) => v !== "" && v != null));

export const catalogService = {
  list: (params) => api.get("/catalog", { params: clean(params) }).then(paged),
  categories: () => api.get("/catalog/categories").then((r) => r.data),
};

export const enrollmentService = {
  list: (params) => api.get("/enrollment-requests", { params: clean(params) }).then(paged),
  request: (courseId, message = "") => api.post("/enrollment-requests", { course_id: courseId, message }).then((r) => r.data),
  approve: (id, note = "") => api.post(`/enrollment-requests/${id}/approve`, { note }).then((r) => r.data),
  reject: (id, note = "") => api.post(`/enrollment-requests/${id}/reject`, { note }).then((r) => r.data),
  cancel: (id) => api.post(`/enrollment-requests/${id}/cancel`).then((r) => r.data),
};

export const notificationService = {
  list: (params) => api.get("/notifications", { params: clean(params) }).then(paged),
  unreadCount: () => api.get("/notifications/unread-count").then((r) => r.data.unread),
  markRead: (id) => api.post(`/notifications/${id}/read`).then((r) => r.data),
  markAllRead: () => api.post("/notifications/read-all").then((r) => r.data),
};

export const auditService = {
  list: (params) => api.get("/admin/audit-logs", { params: clean(params) }).then(paged),
};
