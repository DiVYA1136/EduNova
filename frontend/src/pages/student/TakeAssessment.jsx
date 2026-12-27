import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ChevronLeft, ChevronRight, CloudOff, Check, Maximize, Send, ShieldAlert } from "lucide-react";
import ConfirmDialog from "../../components/common/ConfirmDialog";
import ErrorState from "../../components/common/ErrorState";
import Loader from "../../components/common/Loader";
import AssessmentTimer from "../../components/assessments/AssessmentTimer";
import { AttemptQuestionCard } from "../../components/assessments/QuestionCard";
import { useToast } from "../../context/ToastContext";
import { errorMessage } from "../../services/api";
import { answerPayload, assessmentService } from "../../services/assessmentService";

const RESYNC_MS = 30000;
const EXIT_DEBOUNCE_MS = 1500; // Alt+Tab fires "left full screen" and "page hidden" together: report once

const fullscreenSupported = () => typeof document !== "undefined" && !!document.fullscreenEnabled
  && !!document.documentElement.requestFullscreen;
const inFullscreen = () => !!document.fullscreenElement;
// Some browsers and embedded views leave the request pending forever; treat no answer in 4 s as a refusal.
const enterFullscreen = () => Promise.race([
  document.documentElement.requestFullscreen({ navigationUI: "hide" }),
  new Promise((_, reject) => setTimeout(() => reject(new Error("timeout")), 4000)),
]).then(() => { if (!inFullscreen()) throw new Error("not in full screen"); });

export default function TakeAssessment() {
  const { id } = useParams();
  const navigate = useNavigate();
  const toast = useToast();
  const [attempt, setAttempt] = useState(null);
  const [error, setError] = useState("");
  const [answers, setAnswers] = useState({});
  const [current, setCurrent] = useState(0);
  const [remaining, setRemaining] = useState(0);
  const [syncKey, setSyncKey] = useState(0);
  const [saving, setSaving] = useState(0);
  const [saveError, setSaveError] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const finishing = useRef(false);
  const answersRef = useRef(answers);
  answersRef.current = answers;
  // full-screen rule
  const [gate, setGate] = useState(true);            // start screen shown before the attempt is opened
  const [gateError, setGateError] = useState("");
  const [starting, setStarting] = useState(false);
  const [exits, setExits] = useState(0);
  const [maxWarnings, setMaxWarnings] = useState(2);
  const [warning, setWarning] = useState(null);      // {exits, warningsLeft} until the student returns
  const lastExit = useRef(0);
  const supported = fullscreenSupported();

  const goToResult = useCallback((attemptId) => {
    finishing.current = true;
    if (inFullscreen()) document.exitFullscreen().catch(() => {});
    navigate(`/student/results/${attemptId}`, { replace: true });
  }, [navigate]);

  // Start or resume, only after the student has entered full screen from the start screen (browsers allow
  // full screen only from a click). Refreshing returns the SAME attempt, deadline and exit count.
  const begin = async () => {
    setGateError("");
    setStarting(true);
    if (supported && !inFullscreen()) {
      try { await enterFullscreen(); } catch {
        setStarting(false);
        setGateError("The browser blocked full screen. Allow full screen for this site and try again.");
        return;
      }
    }
    assessmentService.start(id).then((a) => {
      setAttempt(a);
      setAnswers(Object.fromEntries(Object.entries(a.saved_answers).map(([k, v]) => [Number(k), v])));
      setRemaining(a.remaining_seconds);
      setExits(a.fullscreen_exits);
      setMaxWarnings(a.fullscreen_max_warnings);
      setGate(false);
    }).catch((e) => {
      if (inFullscreen()) document.exitFullscreen().catch(() => {});
      const finished = e.response?.status === 409 && e.response.data?.detail?.attempt_id;
      if (finished) {                       // time ran out while away: show that result, don't start a new attempt
        toast.info(errorMessage(e));
        navigate(`/student/results/${finished}`, { replace: true });
      } else {
        setError(errorMessage(e, "Could not start the assessment"));
      }
    }).finally(() => setStarting(false));
  };

  const finish = useCallback(async (reason) => {
    if (!attempt || finishing.current) return;
    finishing.current = true;
    const payload = Object.entries(answersRef.current).map(([qid, v]) => answerPayload(qid, v));
    try {
      const res = await assessmentService.submit(attempt.attempt_id, payload);
      if (reason === "timeout") toast.info("Time is up — your answers were submitted automatically.");
      else if (!res.already_finalized) toast.success("Assessment submitted");
      goToResult(attempt.attempt_id);
    } catch (e) {
      finishing.current = false;
      if (e.response?.status === 404 || e.response?.status === 403) {
        toast.error(errorMessage(e));
        return;
      }
      toast.error(errorMessage(e, "Submission failed — retrying…"));
      // Keep retrying an automatic submit (e.g. network blip at 0:00); the server grades saved answers anyway.
      if (reason === "timeout") setTimeout(() => finish("timeout"), 5000);
    }
  }, [attempt, goToResult, toast]);

  // Periodic re-sync with the server clock; also when the tab becomes visible again.
  const resync = useCallback(async () => {
    if (!attempt || finishing.current) return;
    try {
      const s = await assessmentService.status(attempt.attempt_id);
      if (s.status !== "IN_PROGRESS") { finishing.current = true; toast.info("This attempt has ended."); goToResult(attempt.attempt_id); return; }
      setRemaining(s.remaining_seconds);
      setSyncKey((k) => k + 1);
    } catch { /* transient network issue: keep counting locally */ }
  }, [attempt, goToResult, toast]);

  useEffect(() => {
    if (!attempt) return;
    const t = setInterval(resync, RESYNC_MS);
    const onVis = () => document.visibilityState === "visible" && resync();
    document.addEventListener("visibilitychange", onVis);
    return () => { clearInterval(t); document.removeEventListener("visibilitychange", onVis); };
  }, [attempt, resync]);

  const select = async (qid, opt) => {
    setAnswers((a) => ({ ...a, [qid]: opt }));
    setSaving((n) => n + 1);
    try {
      await assessmentService.saveAnswer(attempt.attempt_id, qid, opt);
      setSaveError(false);
    } catch (e) {
      if (e.response?.status === 409) { finishing.current = true; toast.info(errorMessage(e)); goToResult(attempt.attempt_id); }
      else setSaveError(true);
    } finally {
      setSaving((n) => n - 1);
    }
  };

  // Written answers: keep typing local and save after a short pause (and always with submit / full-screen exit).
  const textTimers = useRef({});
  const typeAnswer = (qid, text) => {
    setAnswers((a) => ({ ...a, [qid]: text }));
    clearTimeout(textTimers.current[qid]);
    textTimers.current[qid] = setTimeout(() => select(qid, text), 800);
  };
  useEffect(() => () => Object.values(textTimers.current).forEach(clearTimeout), []);

  const onExpire = useCallback(() => finish("timeout"), [finish]);

  // Every exit from full screen (Esc, Alt+Tab, switching tab or app) is reported to the server, which counts it.
  const reportExit = useCallback(async () => {
    if (!attempt || finishing.current) return;
    const now = Date.now();
    if (now - lastExit.current < EXIT_DEBOUNCE_MS) return;
    lastExit.current = now;
    const payload = Object.entries(answersRef.current).map(([qid, v]) => answerPayload(qid, v));
    try {
      const r = await assessmentService.fullscreenExit(attempt.attempt_id, payload);
      setExits(r.exits);
      if (r.auto_submitted) {
        toast.error(`You left full screen ${r.exits} times. Your test was submitted automatically.`);
        goToResult(attempt.attempt_id);
      } else {
        setWarning({ exits: r.exits, warningsLeft: r.warnings_left });
      }
    } catch (e) {
      if (e.response?.status === 409) { toast.info(errorMessage(e)); goToResult(attempt.attempt_id); }
      else setWarning((w) => w || { exits: exits + 1, warningsLeft: Math.max(0, maxWarnings - exits - 1), offline: true });
    }
  }, [attempt, exits, maxWarnings, goToResult, toast]);

  useEffect(() => {
    if (gate || !attempt) return;
    const onFs = () => { if (!inFullscreen()) reportExit(); };
    const onHide = () => { if (document.visibilityState === "hidden") reportExit(); };
    document.addEventListener("fullscreenchange", onFs);
    document.addEventListener("visibilitychange", onHide);
    return () => { document.removeEventListener("fullscreenchange", onFs); document.removeEventListener("visibilitychange", onHide); };
  }, [gate, attempt, reportExit]);

  const resume = async () => {
    if (supported && !inFullscreen()) {
      try { await enterFullscreen(); } catch { toast.error("Full screen was blocked. Allow it for this site, then try again."); return; }
    }
    const unrecorded = warning?.offline;
    setWarning(null);
    if (unrecorded) { lastExit.current = 0; reportExit(); } // send the exit the server never received
  };

  if (error) return <div className="space-y-4"><ErrorState message={error} /><Link to="/student/assessments" className="btn-secondary">Back to assessments</Link></div>;
  if (gate) {
    return (
      <div className="mx-auto max-w-xl">
        <div className="card p-6">
          <div className="flex items-center gap-3"><Maximize className="h-6 w-6 text-brand-700" />
            <h1 className="font-display text-lg font-bold text-ink-900">This assessment runs in full screen</h1></div>
          <ul className="mt-4 list-disc space-y-1.5 pl-5 text-sm text-ink-700">
            <li>Stay in full screen until you submit.</li>
            <li>Leaving full screen (Esc, switching tabs or apps) counts as an exit.</li>
            <li>The first 2 exits give a warning. <strong>The 3rd exit submits your test automatically</strong> with the answers you have chosen.</li>
            <li>The timer keeps running while you are out of full screen. Exits are recorded and visible to your instructor.</li>
          </ul>
          {!supported && <p className="banner-amber mt-4 p-3 text-sm">This browser cannot switch to full screen. Leaving this page or switching apps still counts as an exit.</p>}
          {gateError && <p className="mt-4 rounded-xl bg-[#FCE8EA] p-3 text-sm text-[#B42336]">{gateError}</p>}
          <div className="mt-6 flex justify-between">
            <Link to="/student/assessments" className="btn-secondary">Back</Link>
            <button className="btn-primary" disabled={starting} onClick={begin}><Maximize className="h-4 w-4" /> {supported ? "Enter full screen and start" : "Start"}</button>
          </div>
        </div>
      </div>
    );
  }
  if (!attempt) return <Loader label="Preparing your attempt…" />;

  const qs = attempt.questions;
  const q = qs[current];
  const isAnswered = (v) => (typeof v === "string" ? v.trim() !== "" : v !== undefined && v !== null);
  const answered = qs.filter((x) => isAnswered(answers[x.id])).length;

  return (
    <div className="mx-auto max-w-4xl">
      <div className="sticky top-0 z-10 -mx-4 mb-6 flex flex-col gap-3 border-b border-cream-300 bg-cream-50/95 px-4 py-3 backdrop-blur sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <h1 className="truncate font-display text-lg font-bold text-ink-900">{attempt.assessment_title}</h1>
          <p className="flex flex-wrap items-center gap-2 text-xs text-ink-500">
            <span className={exits ? "font-semibold text-[#8C5319]" : ""}>Full-screen exits: {exits} of {maxWarnings} warnings</span> ·
            {answered}/{qs.length} answered ·
            {saveError ? <span className="flex items-center gap-1 text-[#B42336]"><CloudOff className="h-3.5 w-3.5" /> last answer not saved — answer again</span>
              : saving ? <span>saving…</span> : <span className="flex items-center gap-1 text-[#1D6E42]"><Check className="h-3.5 w-3.5" /> saved</span>}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <AssessmentTimer serverRemaining={remaining} syncKey={syncKey} onExpire={onExpire} />
          <button className="btn-primary" onClick={() => setConfirmOpen(true)}><Send className="h-4 w-4" /> Submit</button>
        </div>
      </div>

      {warning && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink-900/80 p-4" role="alertdialog" aria-modal="true" aria-labelledby="fs-warn-title">
          <div className="card max-w-md p-6">
            <div className="flex items-center gap-3 text-[#8C5319]"><ShieldAlert className="h-6 w-6" />
              <h2 id="fs-warn-title" className="font-display text-lg font-bold">Warning {Math.min(warning.exits, maxWarnings)} of {maxWarnings}: you left full screen</h2></div>
            <p className="mt-3 text-sm text-ink-700">The questions are hidden until you return. The timer is still running.</p>
            <p className="mt-2 text-sm font-medium text-ink-900">{warning.warningsLeft > 0
              ? `You have ${warning.warningsLeft} warning left. After that, the next exit submits your test.`
              : "This was your last warning. If you leave full screen again, your test is submitted automatically."}</p>
            {warning.offline && <p className="mt-2 text-xs text-[#B42336]">Could not reach the server to record this exit; it will be sent again when you continue.</p>}
            <div className="mt-5 flex justify-end"><button className="btn-primary" onClick={resume} autoFocus><Maximize className="h-4 w-4" /> {supported ? "Return to full screen" : "Continue"}</button></div>
          </div>
        </div>
      )}

      <div className={`grid gap-6 lg:grid-cols-[1fr_14rem] ${warning ? "invisible" : ""}`}>
        <div>
          <AttemptQuestionCard question={q} index={current + 1} total={qs.length} selected={answers[q.id]} onSelect={(opt) => select(q.id, opt)}
            onText={(t) => typeAnswer(q.id, t)} />
          <div className="mt-4 flex justify-between">
            <button className="btn-secondary" disabled={current === 0} onClick={() => setCurrent((c) => c - 1)}><ChevronLeft className="h-4 w-4" /> Previous</button>
            {current < qs.length - 1
              ? <button className="btn-secondary" onClick={() => setCurrent((c) => c + 1)}>Next <ChevronRight className="h-4 w-4" /></button>
              : <button className="btn-primary" onClick={() => setConfirmOpen(true)}>Finish <Send className="h-4 w-4" /></button>}
          </div>
        </div>
        <nav className="card h-fit p-4" aria-label="Question navigator">
          <p className="mb-3 text-xs font-semibold uppercase tracking-wider text-ink-500">Questions</p>
          <div className="grid grid-cols-6 gap-2 lg:grid-cols-4">
            {qs.map((x, i) => {
              const done = isAnswered(answers[x.id]);
              return (
                <button key={x.id} onClick={() => setCurrent(i)} aria-label={`Question ${i + 1}${done ? ", answered" : ""}`}
                  className={`h-9 rounded-xl text-sm font-semibold transition ${i === current ? "ring-2 ring-brand-700" : ""} ${done ? "bg-brand-900 text-white" : "bg-cream-200 text-ink-700 hover:bg-cream-300"}`}>{i + 1}</button>
              );
            })}
          </div>
          <p className="mt-3 text-xs text-ink-400">Answers save automatically. Refreshing does not reset the timer.</p>
        </nav>
      </div>

      <ConfirmDialog open={confirmOpen} title="Submit assessment?" confirmLabel="Submit"
        message={answered < qs.length ? `You have ${qs.length - answered} unanswered question(s). Unanswered questions get no marks. You cannot change answers after submitting.` : "You cannot change your answers after submitting."}
        onClose={() => setConfirmOpen(false)} onConfirm={() => finish("manual")} />
    </div>
  );
}
