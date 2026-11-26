import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ChevronLeft, ChevronRight, Maximize2, PenSquare, RefreshCw, Loader2, Palette, Sparkles, BarChart2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Slider } from "@/components/ui/slider";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import SlideRenderer from "@/components/SlideRenderer";
import { AUDIENCES } from "@/components/ConfigStep";
import { SourcesPanel, AnalysisPanel, QualityPanel, StudyPanel, VersionsPanel, CommentsPanel, ExportMenu, ShareDialog } from "@/components/ReviewPanels";
import { api, errMsg } from "@/lib/api";

function useWidth(ref, zoom, ready) {
  const [w, setW] = useState(600);
  useEffect(() => {
    if (!ref.current) return;
    const ro = new ResizeObserver(([e]) => setW(e.target.clientWidth - 24));
    ro.observe(ref.current);
    return () => ro.disconnect();
  }, [ref, ready]);
  return Math.max(260, w * zoom);
}

function AnalyticsBox({ pid }) {
  const [a, setA] = useState(null);
  useEffect(() => { api.get(`/presentations/${pid}/analytics`).then(({ data }) => setA(data)).catch(() => setA({})); }, [pid]);
  if (!a) return null;
  return <div className="text-sm space-y-2" data-testid="analytics-panel"><p className="text-xs text-muted-foreground">{a.notice}</p><p>{a.sessions || 0} viewing sessions · {a.total_seconds || 0}s total · feedback {a.avg_feedback ?? "—"}/5</p>{a.slides?.map((s) => <div key={s.slide_index} className="flex gap-2 items-center"><span className="w-14 text-xs">Slide {s.slide_index + 1}</span><div className="h-2 bg-indigo-500 rounded" style={{ width: `${Math.min(100, s.seconds * 2)}%` }} /><span className="text-xs text-muted-foreground">{s.seconds}s</span></div>)}</div>;
}

export default function Review() {
  const { pid } = useParams();
  const nav = useNavigate();
  const [p, setP] = useState(null);
  const [docs, setDocs] = useState([]);
  const [i, setI] = useState(0);
  const [zoom, setZoom] = useState(1);
  const [busy, setBusy] = useState(null);
  const [themes, setThemes] = useState([]);
  const [regen, setRegen] = useState(null);
  const box = useRef();
  const width = useWidth(box, zoom, !!p?.slides?.length);

  const load = useCallback(async () => {
    try { const { data } = await api.get(`/presentations/${pid}`); setP(data); } catch (e) { toast.error(errMsg(e)); nav("/dashboard"); }
  }, [pid, nav]);
  useEffect(() => { load(); api.get("/themes").then((r) => setThemes(r.data)); api.get("/documents").then((r) => setDocs(r.data)).catch(() => {}); }, [load]);
  useEffect(() => {
    const k = (e) => { if (e.target.tagName === "INPUT" || e.target.tagName === "TEXTAREA") return; if (e.key === "ArrowRight") setI((x) => Math.min(x + 1, (p?.slides.length || 1) - 1)); if (e.key === "ArrowLeft") setI((x) => Math.max(0, x - 1)); };
    window.addEventListener("keydown", k); return () => window.removeEventListener("keydown", k);
  }, [p]);

  if (!p) return <Loader2 className="w-6 h-6 animate-spin text-primary" />;
  const slide = p.slides[i];
  const save = async (slides, extra = {}) => { await api.put(`/presentations/${pid}`, { slides, ...extra }); setP((x) => ({ ...x, slides, ...extra })); };

  const regenSlide = async () => {
    setBusy("slide");
    try { const { data } = await api.post(`/presentations/${pid}/slides/${slide.id}/regenerate`, { slide }); const s = [...p.slides]; s[i] = data; await save(s); toast.success("Slide regenerated"); }
    catch (e) { toast.error(errMsg(e)); } setBusy(null);
  };
  const changeTheme = async (theme) => {
    setBusy("theme");
    try { const { data } = await api.post(`/presentations/${pid}/theme`, { theme }); await save(data.slides, { theme_data: data.theme_data }); setP((x) => ({ ...x, theme: data.theme })); toast.success("Theme applied"); }
    catch (e) { toast.error(errMsg(e)); } setBusy(null);
  };
  const regenAll = async () => {
    try { const { data } = await api.post(`/presentations/${pid}/regenerate`, { settings: regen }); nav(`/progress/${data.job_id}`); } catch (e) { toast.error(errMsg(e)); }
  };

  if (!p.slides.length) return (
    <div className="rounded-2xl border p-10 text-center" data-testid="review-empty">
      <p className="font-semibold">This presentation has no slides yet ({p.status}).</p>
      <div className="mt-4 flex gap-2 justify-center">{p.job_id && <Button variant="outline" onClick={() => nav(`/progress/${p.job_id}`)}>View job</Button>}<Button onClick={() => setRegen({ ...p.settings })}>Generate again</Button></div>
    </div>
  );

  return (
    <div>
      <div className="flex flex-wrap items-center gap-3">
        <div className="min-w-0 flex-1">
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight truncate" data-testid="review-title">{p.title}</h1>
          <p className="text-sm text-muted-foreground mt-1" data-testid="review-meta">{p.slides.length} slides · {p.theme_data?.name} theme · {p.settings?.audience || "custom"} · {p.generation?.offline ? "offline NLP" : p.generation?.model || "manual"}{p.generation?.evaluation_overall != null && ` · quality ${p.generation.evaluation_overall}`}</p>
        </div>
        <Select value={p.theme} onValueChange={changeTheme} disabled={!p.can_edit}>
          <SelectTrigger className="w-48 rounded-xl" data-testid="review-theme-select">{busy === "theme" ? <Loader2 className="w-4 h-4 animate-spin" /> : <Palette className="w-4 h-4 mr-1" />}<SelectValue /></SelectTrigger>
          <SelectContent>{themes.map((t) => <SelectItem key={t.key} value={t.key}>{t.name}</SelectItem>)}</SelectContent>
        </Select>
        <Button variant="outline" className="rounded-xl" disabled={!p.can_edit} onClick={() => setRegen({ ...p.settings })} data-testid="regenerate-all-button"><RefreshCw className="w-4 h-4 mr-2" />Regenerate all</Button>
        <ExportMenu pid={pid} />
        <ShareDialog pres={p} onChange={(d) => setP((x) => ({ ...x, ...d }))} />
        <Button variant="outline" className="rounded-xl" onClick={() => nav(`/present/${pid}`)} data-testid="present-button"><Maximize2 className="w-4 h-4 mr-2" />Present</Button>
        <Button className="rounded-xl" disabled={!p.can_edit} onClick={() => nav(`/editor/${pid}`)} data-testid="open-editor-button"><PenSquare className="w-4 h-4 mr-2" />Open editor</Button>
      </div>
      {p.conversion_notes?.length > 0 && <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 dark:bg-amber-950/30 p-3 text-xs text-amber-800 dark:text-amber-300">{p.conversion_notes.slice(0, 4).map((n, k) => <div key={k}>{n}</div>)}</div>}

      <div className="mt-6 grid xl:grid-cols-[150px_1fr_380px] gap-6">
        <div className="hidden xl:flex flex-col gap-3 max-h-[75vh] overflow-auto pr-1" data-testid="review-thumbnails">
          {p.slides.map((s, k) => <button key={s.id} onClick={() => setI(k)} className={`rounded-lg overflow-hidden border-2 transition-colors ${k === i ? "border-indigo-600" : "border-transparent"}`} data-testid={`thumb-${k}`}><SlideRenderer slide={s} theme={p.theme_data} width={142} /></button>)}
        </div>
        <div className="min-w-0">
          <div ref={box} className="overflow-auto rounded-2xl border bg-secondary/40 p-3">
            <div className="shadow-xl rounded-xl" style={{ width }}><SlideRenderer slide={slide} theme={p.theme_data} width={width} animate testId="review-slide-preview" /></div>
          </div>
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <Button variant="outline" size="icon" onClick={() => setI(Math.max(0, i - 1))} data-testid="prev-slide-button"><ChevronLeft className="w-4 h-4" /></Button>
            <span className="text-sm font-medium w-20 text-center" data-testid="slide-counter">{i + 1} / {p.slides.length}</span>
            <Button variant="outline" size="icon" onClick={() => setI(Math.min(p.slides.length - 1, i + 1))} data-testid="next-slide-button"><ChevronRight className="w-4 h-4" /></Button>
            <div className="flex items-center gap-2 w-40"><span className="text-xs text-muted-foreground">Zoom</span><Slider min={0.5} max={1.6} step={0.1} value={[zoom]} onValueChange={([v]) => setZoom(v)} data-testid="zoom-slider" /></div>
            <span className="text-xs text-muted-foreground">Layout: <b>{slide.layout}</b></span>
            <Button variant="ghost" size="sm" className="ml-auto" disabled={!p.can_edit || busy === "slide"} onClick={regenSlide} data-testid="regenerate-slide-button">{busy === "slide" ? <Loader2 className="w-4 h-4 mr-1 animate-spin" /> : <Sparkles className="w-4 h-4 mr-1" />}Regenerate this slide</Button>
          </div>
          {slide.notes && <div className="mt-4 rounded-xl border bg-card p-4 text-sm"><div className="text-xs font-semibold text-muted-foreground mb-1">Speaker notes</div><p className="leading-relaxed" data-testid="review-speaker-notes">{slide.notes}</p></div>}
        </div>
        <div className="rounded-2xl border bg-card p-4 min-w-0">
          <Tabs defaultValue="sources">
            <TabsList className="flex-wrap h-auto w-full justify-start">
              <TabsTrigger value="sources" data-testid="tab-sources">Sources</TabsTrigger>
              <TabsTrigger value="analysis" data-testid="tab-analysis">NLP</TabsTrigger>
              <TabsTrigger value="quality" data-testid="tab-quality">Quality</TabsTrigger>
              <TabsTrigger value="study" data-testid="tab-study">Study</TabsTrigger>
              <TabsTrigger value="versions" data-testid="tab-versions">Versions</TabsTrigger>
              <TabsTrigger value="comments" data-testid="tab-comments">Comments</TabsTrigger>
              {p.is_owner && <TabsTrigger value="analytics" data-testid="tab-analytics"><BarChart2 className="w-3.5 h-3.5" /></TabsTrigger>}
            </TabsList>
            <div className="mt-4 max-h-[62vh] overflow-auto pr-1">
              <TabsContent value="sources"><SourcesPanel slide={slide} docs={docs} /></TabsContent>
              <TabsContent value="analysis"><AnalysisPanel pid={pid} /></TabsContent>
              <TabsContent value="quality"><QualityPanel pid={pid} onJump={setI} /></TabsContent>
              <TabsContent value="study"><StudyPanel pid={pid} /></TabsContent>
              <TabsContent value="versions"><VersionsPanel pid={pid} onRestored={load} /></TabsContent>
              <TabsContent value="comments"><CommentsPanel pid={pid} slide={slide} canEdit={p.can_edit} /></TabsContent>
              <TabsContent value="analytics"><AnalyticsBox pid={pid} /></TabsContent>
            </div>
          </Tabs>
        </div>
      </div>

      <Dialog open={!!regen} onOpenChange={(o) => !o && setRegen(null)}>
        <DialogContent>
          <DialogHeader><DialogTitle>Regenerate the whole presentation</DialogTitle></DialogHeader>
          <p className="text-sm text-muted-foreground">The current slides are saved as a version first. Optionally change the audience to produce an audience-specific variant.</p>
          {regen && <Select value={regen.audience} onValueChange={(v) => setRegen({ ...regen, audience: v })}><SelectTrigger data-testid="regen-audience-select"><SelectValue /></SelectTrigger><SelectContent>{AUDIENCES.filter(([v]) => v !== "custom").map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}</SelectContent></Select>}
          <DialogFooter><Button variant="outline" onClick={() => setRegen(null)}>Cancel</Button><Button onClick={regenAll} data-testid="confirm-regenerate-button">Regenerate</Button></DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
