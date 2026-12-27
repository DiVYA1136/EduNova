import axios from "axios";
import api, { tokenStore } from "./api";

export const authService = {
  // portal = the sign-in page used ("ADMIN" | "INSTRUCTOR" | "STUDENT"); the backend refuses other roles there.
  // gateToken: admins and instructors, the single-use pass from verifyAccessCode.
  async login(email, password, portal, gateToken) {
    const { data } = await api.post("/auth/login", { email, password, portal, ...(gateToken ? { gate_token: gateToken } : {}) });
    tokenStore.set(data.access_token);
    return data.user;
  },
  async register(payload) {
    const { data } = await api.post("/auth/register", payload);
    tokenStore.set(data.access_token);
    return data.user;
  },
  me: () => api.get("/auth/me").then((r) => r.data),
  /** Admin / instructor sign-in step 1: the six-digit code → { gate_token, next, expires_in_minutes }. */
  verifyAccessCode: (portal, code) => api.post("/auth/access-code/verify", { portal, code }).then((r) => r.data),
  /** One-time first-admin setup: { available } and the setup itself (the token is checked only by the server). */
  setupStatus: () => api.get("/setup/status").then((r) => r.data),
  createFirstAdmin: (form) => api.post("/setup/first-admin", form).then((r) => r.data),
  /** Public: { app_name, student_registration } -- what the sign-in pages should offer. */
  options: () => api.get("/auth/options").then((r) => r.data),
  updateProfile: (full_name) => api.put("/auth/me", { full_name }).then((r) => r.data),
  /** Role profile (same columns as the admin / instructor / student profile views). */
  myProfile: () => api.get("/auth/me/profile").then((r) => r.data),
  updateMyProfile: (fields) => api.put("/auth/me/profile", fields).then((r) => r.data),
  uploadPhoto: (file) => { const fd = new FormData(); fd.append("file", file); return api.post("/auth/me/profile-image", fd).then((r) => r.data); },
  removePhoto: () => api.delete("/auth/me/profile-image"),
  myLogins: () => api.get("/auth/me/logins").then((r) => r.data),
  /** Object URL for a profile photo (images need the auth header, so they are fetched, not linked). */
  photoUrl: (path) => api.get(path.replace(/^\/api/, ""), { responseType: "blob" }).then((r) => URL.createObjectURL(r.data)),
  forgotPassword: (email) => api.post("/auth/forgot-password", { email }).then((r) => r.data),
  resetPassword: (token, new_password) => api.post("/auth/reset-password", { token, new_password }).then((r) => r.data),
  // The server ends every older session on a password change and returns a fresh token for this one.
  async changePassword(current_password, new_password) {
    const { data } = await api.post("/auth/change-password", { current_password, new_password });
    if (data.access_token) tokenStore.set(data.access_token);
    return data;
  },
  /** Local only: forget the token (used when the server has already rejected it). */
  logout: () => tokenStore.clear(),
  /** User-initiated sign-out: forget the token and tell the server, which records the time and ends the session.
   *  Uses plain axios so a rejected token cannot trigger the expired-session redirect. */
  signOut() {
    const token = tokenStore.get();
    tokenStore.clear();
    if (token) axios.post(`${api.defaults.baseURL}/auth/logout`, null, { headers: { Authorization: `Bearer ${token}` }, timeout: 10000 }).catch(() => {});
  },
  hasToken: () => Boolean(tokenStore.get()),
};
