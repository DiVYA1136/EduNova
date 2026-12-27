import { APP_NAME } from "../../utils/brand";

/** The open-book symbol. Takes its colour from the text colour. */
export function BookMark({ className = "h-8 w-10" }) {
  return (
    <svg viewBox="0 0 48 40" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round"
      className={className} aria-hidden="true" focusable="false">
      <path d="M24 9C19 4.5 13 3.2 7.5 3.8v24.4C13 27.6 19 29 24 33.5c5-4.5 11-5.9 16.5-5.3V3.8C35 3.2 29 4.5 24 9Z" />
      <path d="M24 9v24.5" />
      <path d="M7.5 8H3v25.5c7.5-1 15.5-.3 21 4.5 5.5-4.8 13.5-5.5 21-4.5V8h-4.5" />
    </svg>
  );
}

/** Symbol and name together, shared by every sign-in page. */
export default function BrandMark({ className = "text-3xl", markClass = "h-9 w-11 text-accent", serif = true, suffix = "" }) {
  return (
    <span className={`inline-flex items-center gap-3 font-bold leading-none ${serif ? "font-serif" : "font-display"} ${className}`}>
      <BookMark className={`shrink-0 ${markClass}`} />
      <span className="whitespace-nowrap">
        {APP_NAME}<sup className="ml-0.5 align-super font-sans text-[0.3em] font-semibold" aria-hidden="true">™</sup>
        {suffix && <span className="font-normal"> {suffix}</span>}
      </span>
    </span>
  );
}
