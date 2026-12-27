// Upload sizes the server accepts. The defaults match the backend; a host with smaller limits sets the VITE_ values at
// build time (vercel.json does). MAX_REQUEST_MB is the most one request may carry, all its files together.
const mb = (value, fallback) => Number(value) || fallback;

export const MAX_MB = mb(import.meta.env.VITE_MAX_UPLOAD_MB, 20);
export const MAX_VIDEO_MB = mb(import.meta.env.VITE_MAX_VIDEO_MB, 200);
const MAX_REQUEST_MB = mb(import.meta.env.VITE_MAX_REQUEST_MB, 0);
const VIDEO = /\.(mp4|webm|mov)$/i;

export const LIMIT_TEXT = MAX_REQUEST_MB
  ? `Up to ${MAX_REQUEST_MB} MB for all files together. For larger files or videos, add a link below.`
  : `Documents and images up to ${MAX_MB} MB each, videos up to ${MAX_VIDEO_MB} MB.`;

/** Why these files cannot be sent, or "" when they can. */
export function uploadProblem(files) {
  for (const f of files) {
    const limit = VIDEO.test(f.name) ? MAX_VIDEO_MB : MAX_MB;
    if (f.size > limit * 1024 * 1024) return `${f.name} is larger than the ${limit} MB limit.`;
  }
  const total = files.reduce((sum, f) => sum + f.size, 0);
  if (MAX_REQUEST_MB && total > MAX_REQUEST_MB * 1024 * 1024) return `These files are larger than ${MAX_REQUEST_MB} MB together.`;
  return "";
}
