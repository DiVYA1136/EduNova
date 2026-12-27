/** Mirrors the backend rule: at least 8 characters, with letters and digits. Returns an error message or "". */
export const passwordProblem = (pw) =>
  pw.length < 8 || !/[A-Za-z]/.test(pw) || !/\d/.test(pw) ? "Password must be at least 8 characters with letters and digits." : "";

// No look-alike characters (0/O, 1/l/I), so a password read aloud or copied by hand is typed correctly.
const LOWER = "abcdefghijkmnpqrstuvwxyz";
const UPPER = "ABCDEFGHJKLMNPQRSTUVWXYZ";
const DIGITS = "23456789";

/** A random temporary password (browser crypto RNG) that always passes passwordProblem(). */
export function generatePassword(length = 12) {
  const all = LOWER + UPPER + DIGITS;
  const pick = (set) => set[crypto.getRandomValues(new Uint32Array(1))[0] % set.length];
  const chars = [pick(LOWER), pick(UPPER), pick(DIGITS)];
  while (chars.length < length) chars.push(pick(all));
  for (let i = chars.length - 1; i > 0; i -= 1) {
    const j = crypto.getRandomValues(new Uint32Array(1))[0] % (i + 1);
    [chars[i], chars[j]] = [chars[j], chars[i]];
  }
  return chars.join("");
}
