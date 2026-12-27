import api from "./api";

/** Fetch a protected file with the auth header and let the browser save it. */
export async function downloadFile(url, filename) {
  const res = await api.get(url, { responseType: "blob" });
  const href = URL.createObjectURL(res.data);
  const a = document.createElement("a");
  a.href = href;
  a.download = filename || "download";
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(href), 10000);
}

const form = (fields, file) => {
  const f = new FormData();
  Object.entries(fields).forEach(([k, v]) => { if (v !== undefined && v !== null) f.append(k, String(v)); });
  if (file) f.append("file", file);
  return f;
};

const attachForm = (fields, files = [], links = []) => {
  const f = form(fields);
  files.forEach((file) => f.append("files", file));
  if (links.length) f.append("links", JSON.stringify(links));
  return f;
};

/** Fetch a protected file and return an object URL (for playing videos and showing images in the page). */
export async function blobUrl(url) {
  const res = await api.get(url, { responseType: "blob" });
  return URL.createObjectURL(res.data);
}

export const assignmentService = {
  mine: () => api.get("/assignments/mine").then((r) => r.data),
  list: (courseId) => api.get(`/courses/${courseId}/assignments`).then((r) => r.data),
  get: (id) => api.get(`/assignments/${id}`).then((r) => r.data),
  create: (courseId, fields, files = [], links = []) => api.post(`/courses/${courseId}/assignments`, attachForm(fields, files, links)).then((r) => r.data),
  addAttachments: (id, files = [], links = []) => api.post(`/assignments/${id}/attachments`, attachForm({}, files, links)).then((r) => r.data),
  removeAttachment: (id, attachmentId) => api.delete(`/assignments/${id}/attachments/${attachmentId}`),
  attachmentUrl: (a, att) => `/assignments/${a.id}/attachments/${att.id}`,
  downloadAttachmentFile: (a, att) => downloadFile(`/assignments/${a.id}/attachments/${att.id}`, att.file_name),
  update: (id, payload) => api.put(`/assignments/${id}`, payload).then((r) => r.data),
  remove: (id) => api.delete(`/assignments/${id}`),
  submit: (id, text, file) => api.post(`/assignments/${id}/submit`, form({ text_answer: text }, file)).then((r) => r.data),
  submissions: (id) => api.get(`/assignments/${id}/submissions`).then((r) => r.data),
  grade: (submissionId, marks, feedback) => api.post(`/assignment-submissions/${submissionId}/grade`, { marks, feedback }).then((r) => r.data),
  downloadSubmission: (s) => downloadFile(`/assignment-submissions/${s.id}/file`, s.file_name),
};
