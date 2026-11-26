import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowLeft, ArrowRight, Sparkles, Loader2, Check } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import SourceStep from "@/components/SourceStep";
import ConfigStep from "@/components/ConfigStep";
import { api, errMsg } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";

const STEPS = ["Sources", "Configure", "Generate"];

export default function NewPresentation() {
  const { user } = useAuth();
  const nav = useNavigate();
  const [step, setStep] = useState(0);
  const [docs, setDocs] = useState([]);
  const [busy, setBusy] = useState(false);
  const [cfg, setCfg] = useState({
    title: "", subtitle: "", topic: "", description: "", audience: user?.preferences?.default_audience || "university", custom_audience: "", purpose: "educational",
    research_mode: false, durationChoice: 10, duration: 10, slideChoice: "auto", customSlides: 10, density: "balanced", language: user?.preferences?.language || "en",
    offline_mode: false, theme: user?.preferences?.default_theme || "modern_minimal", video_url: "",
    elements: { images: true, charts: true, diagrams: true, infographics: true, speaker_notes: true, references: true, equations: true, animations: true, video_links: false, narration: false },
  });
  const ready = docs.filter((d) => d.status === "extracted");

  const generate = async () => {
    setBusy(true);
    const { durationChoice, slideChoice, customSlides, ...rest } = cfg;
    const settings = { ...rest, slide_count: slideChoice === "custom" ? customSlides : slideChoice };
    try {
      const { data } = await api.post("/presentations", { document_ids: ready.map((d) => d.document_id), settings });
      nav(`/progress/${data.job_id}`);
    } catch (e) { toast.error(errMsg(e)); setBusy(false); }
  };

  return (
    <div>
      <h1 className="text-3xl font-bold tracking-tight">New presentation</h1>
      <ol className="mt-6 flex items-center gap-3 text-sm font-medium" data-testid="workflow-stepper">
        {STEPS.map((s, i) => (
          <li key={s} className="flex items-center gap-3">
            <span className={`flex items-center gap-2 ${i <= step ? "text-foreground" : "text-muted-foreground"}`}>
              <span className={`w-7 h-7 rounded-full grid place-items-center text-xs ${i < step ? "bg-emerald-500 text-white" : i === step ? "bg-indigo-600 text-white" : "bg-secondary"}`}>{i < step ? <Check className="w-3.5 h-3.5" /> : i + 1}</span>{s}
            </span>
            {i < STEPS.length - 1 && <span className="w-10 h-px bg-border" />}
          </li>
        ))}
      </ol>
      <div className="mt-8 fade-up" key={step}>
        {step === 0 && <SourceStep docs={docs} setDocs={setDocs} />}
        {step === 1 && <ConfigStep cfg={cfg} setCfg={setCfg} />}
        {step === 2 && (
          <div className="rounded-2xl border bg-card p-8 max-w-2xl" data-testid="generate-summary">
            <Sparkles className="w-7 h-7 text-indigo-500" />
            <h2 className="mt-4 text-xl font-semibold">Ready to generate</h2>
            <ul className="mt-4 text-sm text-muted-foreground space-y-1.5">
              <li>{ready.length} source document(s): {ready.map((d) => d.name).join(", ")}</li>
              <li>Audience: {cfg.audience === "custom" ? cfg.custom_audience || "custom" : cfg.audience} · Purpose: {cfg.purpose}{cfg.research_mode ? " · research mode" : ""}</li>
              <li>{cfg.duration} minutes · slides: {cfg.slideChoice === "custom" ? cfg.customSlides : cfg.slideChoice} · {cfg.density} · language: {cfg.language}</li>
              <li>Theme: {cfg.theme} · {cfg.offline_mode ? "offline (local NLP only)" : "hybrid NLP + generative AI"}</li>
            </ul>
            <Button size="lg" className="mt-8 rounded-xl h-12" disabled={busy} onClick={generate} data-testid="start-generation-button">
              {busy ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Sparkles className="w-4 h-4 mr-2" />}Generate presentation
            </Button>
          </div>
        )}
      </div>
      <div className="mt-10 flex gap-3">
        {step > 0 && <Button variant="outline" className="rounded-xl" onClick={() => setStep(step - 1)} data-testid="step-back-button"><ArrowLeft className="w-4 h-4 mr-1" />Back</Button>}
        {step < 2 && <Button className="rounded-xl" disabled={step === 0 && !ready.length} onClick={() => setStep(step + 1)} data-testid="step-next-button">Continue<ArrowRight className="w-4 h-4 ml-1" /></Button>}
      </div>
    </div>
  );
}
