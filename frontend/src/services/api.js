import axios from "axios";

const TOKEN_KEY = "slp_token";

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (t) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

const api = axios.create({
  baseURL: `${import.meta.env.VITE_API_BASE_URL || ""}/api`,
  timeout: 60000,
});

/** Seconds until the stored JWT expires (null if there is no readable token). */
function secondsLeft(token) {
  try {
    const payload = JSON.parse(atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
    return payload.exp - Date.now() / 1000;
  } catch {
    return null;
  }
}

// Sliding session: an active user (e.g. in a long exam) gets a fresh token before the current one expires,
// so an autosave is never rejected with 401 mid-attempt. One refresh in flight at a time.
const REFRESH_WHEN_LEFT_S = 10 * 60;
let refreshing = null;

async function freshToken() {
  const token = tokenStore.get();
  if (!token) return null;
  const left = secondsLeft(token);
  if (left === null || left > REFRESH_WHEN_LEFT_S || left <= 0) return token;
  refreshing ??= axios
    .post(`${api.defaults.baseURL}/auth/refresh`, null, { headers: { Authorization: `Bearer ${token}` }, timeout: 15000 })
    .then(({ data }) => { tokenStore.set(data.access_token); return data.access_token; })
    .catch(() => token)                     // keep using the current token; a real 401 is handled below
    .finally(() => { refreshing = null; });
  return refreshing;
}

api.interceptors.request.use(async (config) => {
  const token = await freshToken();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

api.interceptors.response.use(
  (res) => res,
  (error) => {
    if (error.response?.status === 401 && tokenStore.get()) {
      tokenStore.clear();
      // Send the user back to the sign-in page of the area they were in.
      const path = window.location.pathname;
      const login = path.startsWith("/admin") ? "/admin/login" : path.startsWith("/instructor") ? "/instructor/login" : "/login";
      if (!path.endsWith("/login")) window.location.assign(`${login}?expired=1`);
    }
    return Promise.reject(error);
  }
);

/** Turn an Axios error into a readable message (FastAPI `detail` may be a string or a list). */
export function errorMessage(error, fallback = "Something went wrong") {
  const detail = error?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (detail && typeof detail.message === "string") return detail.message;
  if (Array.isArray(detail) && detail.length) {
    return detail.map((d) => `${(d.loc || []).slice(1).join(".")}: ${d.msg}`).join("; ");
  }
  if (error?.code === "ECONNABORTED") return "The request timed out.";
  if (error?.message === "Network Error") return "Cannot reach the server.";
  return fallback;
}

export default api;
