import { useEffect, useRef, useState } from "react";
import { Clock } from "lucide-react";
import { fmtDuration } from "../../utils/format";

/**
 * Displays time left. The starting value always comes from the server (remaining_seconds), which computed
 * it from the attempt's stored expires_at. We count down using the browser's monotonic clock relative to the
 * moment we received that value, so changing the system clock does not change what is shown, and the
 * server re-validates on every save/submit anyway. The parent re-syncs `serverRemaining` periodically.
 */
export default function AssessmentTimer({ serverRemaining, syncKey, onExpire }) {
  const [left, setLeft] = useState(serverRemaining);
  const base = useRef({ remaining: serverRemaining, at: performance.now() });
  const fired = useRef(false);

  useEffect(() => {
    base.current = { remaining: serverRemaining, at: performance.now() };
    setLeft(serverRemaining);
  }, [serverRemaining, syncKey]);

  useEffect(() => {
    const id = setInterval(() => {
      const elapsed = (performance.now() - base.current.at) / 1000;
      const v = Math.max(0, Math.ceil(base.current.remaining - elapsed));
      setLeft(v);
      if (v === 0 && !fired.current) {
        fired.current = true;
        onExpire?.();
      }
    }, 250);
    return () => clearInterval(id);
  }, [onExpire]);

  const tone = left <= 60 ? "bg-[#B42336] text-white animate-pulse" : left <= 300 ? "bg-[#FDF4E3] text-[#8C5319] ring-1 ring-[#EAD3AC]" : "bg-brand-900 text-white";
  return (
    <div className={`flex items-center gap-2 rounded-xl px-3.5 py-2 font-mono text-lg font-semibold tabular-nums shadow-sm ${tone}`} role="timer" aria-live="off" aria-label="Time remaining">
      <Clock className="h-5 w-5" /> {fmtDuration(left)}
    </div>
  );
}
