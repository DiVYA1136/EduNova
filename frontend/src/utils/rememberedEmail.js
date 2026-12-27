// "Remember me" on the sign-in pages: keeps the email (never the password) for next time, separately for each portal.
const KEY = (portal) => `slp_email_${portal}`;

export const rememberedEmail = {
  get(portal) {
    try { return localStorage.getItem(KEY(portal)) || ""; } catch { return ""; }
  },
  save(portal, email) {
    try {
      if (email) localStorage.setItem(KEY(portal), email);
      else localStorage.removeItem(KEY(portal));
    } catch { /* storage unavailable: nothing to remember */ }
  },
};
