import { Loader2 } from "lucide-react";

export default function Loader({ label = "Loading…", full = false }) {
  return (
    <div className={`flex items-center justify-center gap-2.5 text-sm text-ink-500 ${full ? "min-h-screen bg-cream-50" : "py-16"}`}>
      <Loader2 className="h-5 w-5 animate-spin text-brand-900" />
      {label}
    </div>
  );
}
