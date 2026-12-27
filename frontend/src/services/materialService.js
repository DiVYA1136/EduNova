import api from "./api";

export const materialService = {
  list: (courseId) => api.get(`/materials/course/${courseId}`).then((r) => r.data),
  upload: (form, onProgress) =>
    api
      .post("/materials/upload", form, {
        onUploadProgress: (e) => onProgress?.(e.total ? Math.round((e.loaded / e.total) * 100) : 0),
      })
      .then((r) => r.data),
  remove: (id) => api.delete(`/materials/${id}`),
  /** Downloads with the auth header, then hands the browser a temporary object URL. */
  async download(material) {
    const res = await api.get(`/materials/${material.id}/download`, { responseType: "blob" });
    const url = URL.createObjectURL(res.data);
    const a = document.createElement("a");
    a.href = url;
    a.download = material.original_filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  },
};
