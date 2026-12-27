import api from "./api";

// kind: "admins" | "instructors" | "students"
export const userService = {
  list: (kind, params) => api.get(`/admin/${kind}`, { params }).then((r) => r.data),
  create: (kind, payload) => api.post(`/admin/${kind}`, payload).then((r) => r.data),
  update: (kind, id, payload) => api.put(`/admin/${kind}/${id}`, payload).then((r) => r.data),
  remove: (kind, id) => api.delete(`/admin/${kind}/${id}`),
  profile: (id) => api.get(`/admin/users/${id}/profile`).then((r) => r.data),
  updateProfile: (id, fields) => api.put(`/admin/users/${id}/profile`, fields).then((r) => r.data),
  loginHistory: (params) => api.get("/admin/login-history", { params }).then((r) => r.data),
  // Access codes for admin and instructor accounts (the plain code comes back only from assign, regenerate or assign-missing).
  accessCodes: (params) => api.get("/admin/access-codes", { params }).then((r) => r.data),
  accessCode: (id) => api.get(`/admin/users/${id}/access-code`).then((r) => r.data),
  assignAccessCode: (id) => api.post(`/admin/users/${id}/access-code`).then((r) => r.data),
  regenerateAccessCode: (id) => api.post(`/admin/users/${id}/access-code/regenerate`).then((r) => r.data),
  assignMissingAccessCodes: () => api.post("/admin/access-codes/assign-missing").then((r) => r.data),
  revokeAccessCode: (id) => api.delete(`/admin/users/${id}/access-code`),
  accessCodeHistory: (id) => api.get(`/admin/users/${id}/access-code/history`).then((r) => r.data),
  sendSetupLink: (kind, id) => api.post(`/admin/${kind}/${id}/send-setup-link`).then((r) => r.data),
};
