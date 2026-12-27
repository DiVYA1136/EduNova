import { Children } from "react";

const TONES = {
  green: "bg-[#E6F4EA] text-[#1D6E42] ring-1 ring-[#C7E5D0]",
  red: "bg-[#FCE8EA] text-[#B42336] ring-1 ring-[#F5C6CB]",
  amber: "bg-[#FDF4E3] text-[#8C5319] ring-1 ring-[#EAD3AC]",
  blue: "bg-brand-50 text-brand-800 ring-1 ring-brand-200",
  slate: "bg-cream-200 text-ink-700 ring-1 ring-cream-300",
  violet: "bg-[#F3EEFB] text-[#5B3A9E] ring-1 ring-[#DDD0F3]",
};

const AUTO = {
  APPROVED: "green", PASSED: "green", AVAILABLE: "green", SUBMITTED: "green", PUBLISHED: "green", ACTIVE: "green",
  REJECTED: "red", FAILED: "red", EXPIRED: "amber", CLOSED: "slate", INACTIVE: "slate",
  DRAFT: "amber", UPCOMING: "blue", IN_PROGRESS: "violet", COMPLETED: "slate",
  EASY: "green", MEDIUM: "amber", HARD: "red", AI: "violet", FALLBACK: "slate", MANUAL: "blue",
};

export default function Badge({ children, tone }) {
  // JSX such as {n} marks arrives as an array; String() would join it with commas.
  const text = Children.toArray(children).join("");
  const t = tone || AUTO[text.toUpperCase().replace(" ", "_")] || "slate";
  return <span className={`badge ${TONES[t]}`}>{text.replace("_", " ")}</span>;
}
