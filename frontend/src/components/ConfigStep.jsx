import { useEffect, useState } from "react";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { api } from "@/lib/api";

export const AUDIENCES = [["school", "School students"], ["university", "University students"], ["researchers", "Researchers"], ["professors", "Professors"], ["business", "Business professionals"], ["general", "General audience"], ["custom", "Custom audience"]];
const PURPOSES = [["academic", "Academic"], ["educational", "Educational"], ["research", "Research"], ["business", "Business"], ["seminar", "Seminar"], ["training", "Training"], ["project", "Project presentation"], ["pitch", "Pitch deck"], ["custom", "Custom"]];
const DURATIONS = [5, 10, 15, 20, 30];
const COUNTS = [["auto", "Automatic (from duration)"], ["5-10", "5–10"], ["10-15", "10–15"], ["15-20", "15–20"], ["custom", "Custom"]];
const LANGS = [["en", "English"], ["hi", "Hindi"], ["es", "Spanish"], ["fr", "French"], ["de", "German"], ["ta", "Tamil"], ["bn", "Bengali"], ["mr", "Marathi"]];
const EXTRAS = [["images", "Relevant images (AI-generated)"], ["charts", "Charts (source numbers only)"], ["diagrams", "Diagrams"], ["infographics", "Infographics"], ["speaker_notes", "Speaker notes"], ["references", "References slide"], ["equations", "Equations (LaTeX)"], ["animations", "Animations & transitions"], ["video_links", "Video links"], ["narration", "Audio narration (generate in editor)"]];

const Chips = ({ value, options, onChange, id }) => (
  <div className="flex flex-wrap gap-2">
    {options.map(([v, l]) => (
      <button key={v} type="button" onClick={() => onChange(v)} data-testid={`${id}-${v}`}
        className={`px-3.5 py-2 rounded-xl border text-sm font-medium transition-colors ${value === v ? "bg-indigo-600 text-white border-indigo-600" : "bg-card hover:bg-secondary"}`}>{l}</button>
    ))}
  </div>
);

const Section = ({ title, children }) => <section className="rounded-2xl border bg-card p-6 space-y-4"><h3 className="font-semibold">{title}</h3>{children}</section>;

export default function ConfigStep({ cfg, setCfg }) {
  const [themes, setThemes] = useState([]);
  useEffect(() => { api.get("/themes").then(({ data }) => setThemes(data)); }, []);
  const set = (k, v) => setCfg((c) => ({ ...c, [k]: v }));
  const durOpts = [...DURATIONS.map((d) => [d, `${d} min`]), ["custom", "Custom"]];
  return (
    <div className="grid lg:grid-cols-2 gap-6">
      <Section title="Presentation details">
        <div className="grid sm:grid-cols-2 gap-3">
          <div><Label>Title</Label><Input value={cfg.title} onChange={(e) => set("title", e.target.value)} placeholder="Leave blank to use the document title" data-testid="config-title-input" /></div>
          <div><Label>Subtitle</Label><Input value={cfg.subtitle} onChange={(e) => set("subtitle", e.target.value)} data-testid="config-subtitle-input" /></div>
          <div><Label>Topic</Label><Input value={cfg.topic} onChange={(e) => set("topic", e.target.value)} placeholder="Influences the colour palette" data-testid="config-topic-input" /></div>
          <div><Label>Description</Label><Input value={cfg.description} onChange={(e) => set("description", e.target.value)} data-testid="config-description-input" /></div>
        </div>
      </Section>
      <Section title="Audience">
        <Chips id="audience" value={cfg.audience} options={AUDIENCES} onChange={(v) => set("audience", v)} />
        {cfg.audience === "custom" && <Input placeholder="Describe your audience" value={cfg.custom_audience} onChange={(e) => set("custom_audience", e.target.value)} data-testid="custom-audience-input" />}
      </Section>
      <Section title="Purpose">
        <Chips id="purpose" value={cfg.purpose} options={PURPOSES} onChange={(v) => setCfg((c) => ({ ...c, purpose: v, research_mode: v === "research" ? true : c.research_mode }))} />
        <div className="flex items-center justify-between rounded-xl bg-secondary/60 p-3">
          <div><div className="text-sm font-medium">Research paper mode</div><div className="text-xs text-muted-foreground">Orders slides: abstract → problem → objectives → literature → method → results → limitations → future work</div></div>
          <Switch checked={!!cfg.research_mode} onCheckedChange={(v) => set("research_mode", v)} data-testid="research-mode-switch" />
        </div>
      </Section>
      <Section title="Duration & slide count">
        <Chips id="duration" value={cfg.durationChoice} options={durOpts} onChange={(v) => setCfg((c) => ({ ...c, durationChoice: v, duration: v === "custom" ? c.duration : v }))} />
        {cfg.durationChoice === "custom" && <Input type="number" min={2} max={90} value={cfg.duration} onChange={(e) => set("duration", Number(e.target.value))} data-testid="custom-duration-input" />}
        <Chips id="slidecount" value={cfg.slideChoice} options={COUNTS} onChange={(v) => set("slideChoice", v)} />
        {cfg.slideChoice === "custom" && <Input type="number" min={3} max={40} value={cfg.customSlides} onChange={(e) => set("customSlides", Number(e.target.value))} data-testid="custom-slides-input" />}
        <p className="text-xs text-muted-foreground">Automatic mode estimates ≈ 0.9 slides per minute, adjusted for content length and density.</p>
      </Section>
      <Section title="Content density & language">
        <Chips id="density" value={cfg.density} options={[["concise", "Concise"], ["balanced", "Balanced"], ["detailed", "Detailed"]]} onChange={(v) => set("density", v)} />
        <Select value={cfg.language} onValueChange={(v) => set("language", v)}>
          <SelectTrigger className="rounded-xl" data-testid="language-select"><SelectValue /></SelectTrigger>
          <SelectContent>{LANGS.map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}</SelectContent>
        </Select>
        <div className="flex items-center justify-between rounded-xl bg-secondary/60 p-3">
          <div><div className="text-sm font-medium">Offline mode</div><div className="text-xs text-muted-foreground">Local NLP only: no LLM rewriting, no images. Extractive bullets and source-derived notes.</div></div>
          <Switch checked={!!cfg.offline_mode} onCheckedChange={(v) => set("offline_mode", v)} data-testid="offline-mode-switch" />
        </div>
      </Section>
      <Section title="Theme">
        <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
          {themes.map((t) => (
            <button key={t.key} type="button" onClick={() => set("theme", t.key)} data-testid={`theme-option-${t.key}`}
              className={`rounded-xl border-2 overflow-hidden text-left transition-colors ${cfg.theme === t.key ? "border-indigo-600" : "border-transparent"}`}>
              <div className="aspect-video p-3 flex flex-col justify-end" style={{ background: t.bg }}>
                <div className="w-6 h-1 rounded" style={{ background: t.accent }} />
                <div className="mt-1.5 text-xs font-bold" style={{ color: t.heading, fontFamily: t.heading_font }}>{t.name}</div>
              </div>
            </button>
          ))}
        </div>
      </Section>
      <Section title="Additional elements">
        <div className="grid sm:grid-cols-2 gap-2">
          {EXTRAS.map(([k, l]) => (
            <label key={k} className="flex items-center justify-between gap-3 rounded-xl border p-3 text-sm">
              {l}<Switch checked={!!cfg.elements[k]} onCheckedChange={(v) => setCfg((c) => ({ ...c, elements: { ...c.elements, [k]: v } }))} data-testid={`extra-${k}-switch`} />
            </label>
          ))}
        </div>
        {cfg.elements.video_links && <Textarea rows={2} placeholder="Optional https:// video URL to embed on the conclusion slide" value={cfg.video_url} onChange={(e) => set("video_url", e.target.value)} data-testid="video-url-input" />}
      </Section>
    </div>
  );
}
