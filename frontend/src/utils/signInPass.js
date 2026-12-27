// The single-use pass from the access-code step (admin and instructor sign-in). Kept for this browser tab only
// (sessionStorage) and only until it expires; the server decides whether it is still valid.
const KEY = (portal) => `slp_pass_${portal}`;

export const VERIFY_PATHS = { ADMIN: "/admin/verify", INSTRUCTOR: "/instructor/verify" };

/** Whether a role must enter an access code first, from GET /auth/options (null while loading).
 *  Admins: off unless the server switches it on. Instructors: on unless the server switches it off. */
export const codeRequired = (portal, opts) =>
  portal === "ADMIN" ? opts?.admin_code_required === true
    : portal === "INSTRUCTOR" ? opts?.instructor_code_required !== false
      : false;

export const signInPass = {
  set(portal, token, minutes) {
    sessionStorage.setItem(KEY(portal), JSON.stringify({ token, until: Date.now() + minutes * 60_000 }));
  },
  get(portal) {
    try {
      const p = JSON.parse(sessionStorage.getItem(KEY(portal)) || "null");
      if (p && typeof p.token === "string" && p.until > Date.now()) return p;
    } catch { /* unreadable: treat as missing */ }
    sessionStorage.removeItem(KEY(portal));
    return null;
  },
  clear(portal) { sessionStorage.removeItem(KEY(portal)); },
};
