import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { CheckCircle2, Circle, Loader2, XCircle, RotateCcw, Square, ArrowRight, AlertTriangle } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Progress as Bar } from "@/components/ui/progress";
import { api, errMsg } from "@/lib/api";

const Icon = ({ s }) => s === "done" ? <CheckCircle2 className="w-5 h-5 text-emerald-500" /> : s === "running" ? <Loader2 className="w-5 h-5 text-indigo-500 animate-spin" /> : s === "failed" ? <XCircle className="w-5 h-5 text-red-500" /> : <Circle className="w-5 h-5 text-muted-foreground/40" />;

export default function Progress() {
  const { jobId } = useParams();
  const nav = useNavigate();
  const [job, setJob] = useState(null);

  useEffect(() => {
    let alive = true, t;
    const poll = async () => {
      try {
        const { data } = await api.get(`/jobs/${jobId}`);
        if (!alive) return;
        setJob(data);
        if (["queued", "running"].includes(data.status)) t = setTimeout(poll, 1500);
      } catch (e) { toast.error(errMsg(e)); }
    };
    poll();
    return () => { alive = false; clearTimeout(t); };
  }, [jobId]);

  const cancel = async () => { await api.post(`/jobs/${jobId}/cancel`); toast.info("Cancelling after the current stage…"); };
  const retry = async () => { try { const { data } = await api.post(`/jobs/${jobId}/retry`); nav(`/progress/${data.job_id}`); } catch (e) { toast.error(errMsg(e)); } };
  if (!job) return <Loader2 className="w-6 h-6 animate-spin text-primary" />;
  const active = ["queued", "running"].includes(job.status);

  return (
    <div className="max-w-3xl">
      <p className="text-sm text-muted-foreground">Job {job.job_id}</p>
      <h1 className="text-3xl font-bold tracking-tight" data-testid="job-status-heading">
        {job.status === "completed" ? "Your presentation is ready" : job.status === "failed" ? "Generation failed" : job.status === "cancelled" ? "Generation cancelled" : "Generating your presentation…"}
      </h1>
      <div className="mt-6 flex items-center gap-4">
        <Bar value={job.progress} className="h-2.5 flex-1" data-testid="job-progress-bar" />
        <span className="text-sm font-semibold w-12 text-right" data-testid="job-progress-value">{job.progress}%</span>
      </div>
      <div className="mt-6 flex gap-3">
        {active && <Button variant="outline" className="rounded-xl" onClick={cancel} data-testid="cancel-job-button"><Square className="w-4 h-4 mr-2" />Cancel</Button>}
        {["failed", "cancelled"].includes(job.status) && <Button className="rounded-xl" onClick={retry} data-testid="retry-job-button"><RotateCcw className="w-4 h-4 mr-2" />Retry</Button>}
        {job.status === "completed" && <Button className="rounded-xl" onClick={() => nav(`/review/${job.presentation_id}`)} data-testid="open-review-button">Review presentation<ArrowRight className="w-4 h-4 ml-2" /></Button>}
      </div>
      {job.error && <div className="mt-6 rounded-xl border border-red-200 bg-red-50 dark:bg-red-950/30 p-4 text-sm text-red-700 dark:text-red-300" data-testid="job-error">{job.error}</div>}
      {job.warnings?.length > 0 && <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 dark:bg-amber-950/30 p-4 text-sm text-amber-800 dark:text-amber-300 space-y-1" data-testid="job-warnings">{job.warnings.map((w, i) => <div key={i} className="flex gap-2"><AlertTriangle className="w-4 h-4 shrink-0" />{w}</div>)}</div>}
      <ol className="mt-8 rounded-2xl border bg-card divide-y" data-testid="pipeline-stages">
        {job.stages.map((s, i) => (
          <li key={s.key} className={`flex gap-4 p-4 transition-colors ${s.status === "running" ? "bg-accent/50" : ""}`} data-testid={`stage-${s.key}`}>
            <Icon s={s.status} />
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2"><span className="text-xs text-muted-foreground w-5">{i + 1}</span><span className="font-medium text-sm">{s.label}</span>{s.ms != null && <span className="ml-auto text-xs text-muted-foreground">{s.ms < 1000 ? `${s.ms} ms` : `${(s.ms / 1000).toFixed(1)} s`}</span>}</div>
              {s.detail && <p className="mt-1 ml-7 text-xs text-muted-foreground break-words" data-testid={`stage-detail-${s.key}`}>{s.detail}</p>}
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}
