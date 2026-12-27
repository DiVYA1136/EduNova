import { AlertTriangle } from "lucide-react";

export default function ErrorState({ message, onRetry }) {
  return (
    <div className="flex flex-col items-center rounded-2xl border border-[#F5C6CB] bg-[#FCE8EA] px-6 py-10 text-center">
      <AlertTriangle className="h-8 w-8 text-[#B42336]" />
      <p className="mt-2 text-sm font-medium text-[#8C1B2B]">{message || "Something went wrong."}</p>
      {onRetry && (
        <button className="btn-secondary mt-4" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}
