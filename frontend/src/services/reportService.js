import api from "./api";
import { downloadFile } from "./assignmentService";

const clean = (params) => Object.fromEntries(Object.entries(params).filter(([, v]) => v !== "" && v !== null && v !== undefined));

export const reportService = {
  get: (dataset, params) => api.get(`/reports/${dataset}`, { params: clean(params) }).then((r) => r.data),
  /** Download the export with exactly the filters and sort shown on screen (all pages). */
  export: (dataset, params, format) => {
    const rest = { ...params, format };
    delete rest.offset;
    delete rest.limit;
    const qs = new URLSearchParams(clean(rest)).toString();
    const d = new Date();
    const two = (n) => String(n).padStart(2, "0");
    const stamp = `${d.getFullYear()}${two(d.getMonth() + 1)}${two(d.getDate())}-${two(d.getHours())}${two(d.getMinutes())}`;
    return downloadFile(`/reports/${dataset}?${qs}`, `${dataset}-report-${stamp}.${format}`);
  },
};
