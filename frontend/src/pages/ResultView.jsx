import { useNavigate, useParams } from "react-router-dom";
import { ArrowLeft } from "lucide-react";
import ErrorState from "../components/common/ErrorState";
import Loader from "../components/common/Loader";
import { ResultBreakdown, ResultReview, ResultSummary } from "../components/assessments/ResultCard";
import { useApi } from "../hooks/useApi";
import { assessmentService } from "../services/assessmentService";

/** Result detail for students (answers only if released) and instructors (always). The backend decides. */
export default function ResultView() {
  const { attemptId } = useParams();
  const navigate = useNavigate();
  const { data, loading, error, reload } = useApi(() => assessmentService.result(attemptId), [attemptId]);
  if (loading) return <Loader />;
  if (error) return <ErrorState message={error} onRetry={reload} />;
  return (
    <div className="space-y-6">
      <button onClick={() => navigate(-1)} className="inline-flex items-center gap-1 text-sm font-medium text-ink-500 hover:text-brand-800"><ArrowLeft className="h-4 w-4" /> Back</button>
      <ResultSummary result={data} />
      <ResultBreakdown result={data} />
      <ResultReview result={data} />
    </div>
  );
}
