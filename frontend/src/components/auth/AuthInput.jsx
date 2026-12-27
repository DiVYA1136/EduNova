import { Eye, EyeOff, Lock } from "lucide-react";
import { useState } from "react";

/** Input used on every sign-in and account page: icon, label, optional hint. Password fields get a show/hide button.
 *  hideLabel keeps the label for screen readers only (the placeholder shows the same words). */
export default function AuthInput({ id, label, icon, type = "text", hint, hideLabel = false, className = "", ...props }) {
  const [shown, setShown] = useState(false);
  const secret = type === "password";
  const Icon = icon || (secret ? Lock : null);
  const Toggle = shown ? EyeOff : Eye;
  return (
    <div>
      <label className={hideLabel ? "sr-only" : "auth-label"} htmlFor={id}>{label}</label>
      <div className="relative">
        {Icon && <Icon className="pointer-events-none absolute left-4 top-1/2 h-5 w-5 -translate-y-1/2 text-ink-700" aria-hidden="true" />}
        <input id={id} type={secret && shown ? "text" : type} aria-describedby={hint ? `${id}-hint` : undefined}
          className={`auth-input ${Icon ? "pl-12" : ""} ${secret ? "pr-12" : ""} ${className}`} {...props} />
        {secret && (
          <button type="button" onClick={() => setShown((s) => !s)} aria-label={shown ? "Hide password" : "Show password"} aria-controls={id}
            className="absolute right-1.5 top-1/2 flex h-10 w-10 -translate-y-1/2 items-center justify-center rounded-lg text-ink-700 transition-colors hover:text-brand-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-700">
            <Toggle className="h-5 w-5" aria-hidden="true" />
          </button>
        )}
      </div>
      {hint && <p id={`${id}-hint`} className="mt-1.5 text-xs text-ink-500">{hint}</p>}
    </div>
  );
}
