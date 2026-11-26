import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Undo2, Redo2, Save, Play, Type, Image as ImageIcon, Square, BarChart3, Workflow, Palette, Wand2, ArrowLeft, Loader2, Sigma, Circle } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import SlideRenderer from "@/components/SlideRenderer";
import { SlideList, PropertiesPanel } from "@/components/EditorPanels";
import AssistantPanel from "@/components/AssistantPanel";
import { ThemeSwitch } from "@/components/AppShell";
import { api, errMsg } from "@/lib/api";

const uid = (p) => `${p}_${Math.random().toString(16).slice(2, 10)}`;
const clone = (x) => JSON.parse(JSON.stringify(x));

const Tool = ({ icon: I, label, onClick, id, disabled }) => (
  <Tooltip><TooltipTrigger asChild><Button variant="ghost" size="icon" onClick={onClick} disabled={disabled} data-testid={id} aria-label={label}><I className="w-4 h-4" /></Button></TooltipTrigger><TooltipContent>{label}</TooltipContent></Tooltip>
);

export default function Editor() {
  const { pid } = useParams();
  const nav = useNavigate();
  const [p, setP] = useState(null);
  const [slides, setSlides] = useState([]);
  const [theme, setTheme] = useState(null);
  const [title, setTitle] = useState("");
  const [idx, setIdx] = useState(0);
  const [sel, setSel] = useState(null);
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [savedAt, setSavedAt] = useState(null);
  const [hist, setHist] = useState({ past: [], future: [] });
  const [right, setRight] = useState("props");
  const [themes, setThemes] = useState([]);
  const [busy, setBusy] = useState(null);
  const snap = useRef(null);
  const fileRef = useRef();
  const imgMode = useRef("add");
  const canvasBox = useRef();
  const [cw, setCw] = useState(900);

  useEffect(() => {
    api.get(`/presentations/${pid}`).then(({ data }) => { if (!data.can_edit) { toast.error("View-only access"); nav(`/review/${pid}`); } setP(data); setSlides(data.slides); setTheme(data.theme_data); setTitle(data.title); }).catch((e) => { toast.error(errMsg(e)); nav("/dashboard"); });
    api.get("/themes").then((r) => setThemes(r.data));
  }, [pid, nav]);
  useEffect(() => {
    const ro = new ResizeObserver(([e]) => setCw(Math.min(1100, e.contentRect.width - 48)));
    if (canvasBox.current) ro.observe(canvasBox.current);
    return () => ro.disconnect();
  }, [p]);

  const commit = (next) => {
    setHist((h) => ({ past: [...h.past.slice(-49), slides], future: [] }));
    setSlides(next);
    setDirty(true);
  };
  const undo = () => { if (!hist.past.length) return; setHist({ past: hist.past.slice(0, -1), future: [slides, ...hist.future] }); setSlides(hist.past[hist.past.length - 1]); setDirty(true); };
  const redo = () => { if (!hist.future.length) return; setHist({ past: [...hist.past, slides], future: hist.future.slice(1) }); setSlides(hist.future[0]); setDirty(true); };

  const save = useCallback(async (label) => {
    setSaving(true);
    try { await api.put(`/presentations/${pid}`, { slides, title, theme_data: theme, version_label: label || undefined }); setDirty(false); setSavedAt(new Date()); if (label) toast.success("Saved as new version"); }
    catch (e) { toast.error(errMsg(e, "Save failed")); }
    setSaving(false);
  }, [pid, slides, title, theme]);

  useEffect(() => { if (!dirty) return; const t = setTimeout(() => save(), 12000); return () => clearTimeout(t); }, [dirty, slides, save]);
  useEffect(() => { const h = (e) => { if (dirty) { e.preventDefault(); e.returnValue = ""; } }; window.addEventListener("beforeunload", h); return () => window.removeEventListener("beforeunload", h); }, [dirty]);
  useEffect(() => {
    const k = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key === "z") { e.preventDefault(); e.shiftKey ? redo() : undo(); }
      if ((e.metaKey || e.ctrlKey) && e.key === "s") { e.preventDefault(); save("Manual save"); }
      if ((e.key === "Delete" || e.key === "Backspace") && sel && !["INPUT", "TEXTAREA"].includes(e.target.tagName) && !e.target.isContentEditable) delEl();
    };
    window.addEventListener("keydown", k); return () => window.removeEventListener("keydown", k);
  });

  if (!p || !theme) return <div className="min-h-screen grid place-items-center"><Loader2 className="w-6 h-6 animate-spin text-primary" /></div>;
  const slide = slides[idx];
  const el = slide?.elements.find((e) => e.id === sel);
  const setSlide = (patch) => commit(slides.map((s, k) => (k === idx ? { ...s, ...patch } : s)));
  const changeEl = (id, patch, live) => {
    if (live && !snap.current) snap.current = slides;
    const next = slides.map((s, k) => (k === idx ? { ...s, elements: s.elements.map((e) => (e.id === id ? { ...e, ...patch } : e)) } : s));
    if (live) { setSlides(next); setDirty(true); return; }
    if (snap.current) { const before = snap.current; snap.current = null; setHist((h) => ({ past: [...h.past.slice(-49), before], future: [] })); setSlides(next); setDirty(true); return; }
    if (Object.keys(patch).length) commit(next);
  };
  const addEl = (e) => { commit(slides.map((s, k) => (k === idx ? { ...s, elements: [...s.elements, { id: uid("el"), z: 5, ...e }] } : s))); setRight("props"); };
  const delEl = () => { commit(slides.map((s, k) => (k === idx ? { ...s, elements: s.elements.filter((e) => e.id !== sel) } : s))); setSel(null); };
  const layer = (d) => changeEl(sel, { z: Math.max(0, (el.z || 1) + d) }, false);
  const newSlide = () => ({ id: uid("slide"), kind: "content", title: "New slide", layout: "text", bullets: [], notes: "", sources: [], transition: theme.transition, background: null, ai: { rewritten: false },
    elements: [{ id: uid("el"), type: "text", role: "title", x: 64, y: 48, w: 1152, h: 84, z: 3, content: "New slide", style: { fontSize: 40, bold: true, color: theme.heading, fontFamily: theme.heading_font } },
      { id: uid("el"), type: "text", role: "body", x: 64, y: 170, w: 1152, h: 480, z: 2, content: "Add your points here", style: { fontSize: 26, color: theme.body, fontFamily: theme.body_font, list: true, lineHeight: 1.35 } }] });
  const addSlide = () => { commit([...slides.slice(0, idx + 1), newSlide(), ...slides.slice(idx + 1)]); setIdx(idx + 1); };
  const dupSlide = () => { const c = clone(slide); c.id = uid("slide"); c.elements.forEach((e) => (e.id = uid("el"))); commit([...slides.slice(0, idx + 1), c, ...slides.slice(idx + 1)]); setIdx(idx + 1); };
  const delSlide = () => { commit(slides.filter((_, k) => k !== idx)); setIdx(Math.max(0, idx - 1)); setSel(null); };
  const move = (a, b) => { const s = [...slides]; const [x] = s.splice(a, 1); s.splice(b, 0, x); commit(s); setIdx(b); };

  const uploadImg = async (file) => {
    const fd = new FormData(); fd.append("file", file);
    try {
      const { data } = await api.post(`/assets/upload?presentation_id=${pid}`, fd);
      if (imgMode.current === "replace" && el) changeEl(el.id, { asset_id: data.asset_id, url: data.url, attribution: "Uploaded by user", prompt: null }, false);
      else addEl({ type: "image", x: 760, y: 180, w: 420, h: 300, asset_id: data.asset_id, url: data.url, alt: file.name, fit: "cover", attribution: "Uploaded by user", style: {} });
    } catch (e) { toast.error(errMsg(e)); }
  };
  const changeLayout = async (layout) => {
    setBusy("layout");
    try { const { data } = await api.post(`/presentations/${pid}/slides/${slide.id}/layout`, { slide, layout }); commit(slides.map((s, k) => (k === idx ? data : s))); setSel(null); }
    catch (e) { toast.error(errMsg(e)); } setBusy(null);
  };
  const changeTheme = async (key) => {
    setBusy("theme");
    try { const { data } = await api.post(`/presentations/${pid}/theme`, { theme: key, slides }); setTheme(data.theme_data); commit(data.slides); toast.success(`${data.theme_data.name} applied`); }
    catch (e) { toast.error(errMsg(e)); } setBusy(null);
  };
  const narrate = async () => {
    setBusy("narr");
    try { await save(); const { data } = await api.post(`/presentations/${pid}/slides/${slide.id}/narration`, { text: slide.notes }); setSlide({ audio_url: data.audio_url }); toast.success("Narration generated"); }
    catch (e) { toast.error(errMsg(e)); } setBusy(null);
  };
  const applyAI = (d) => {
    if (d.action === "reorder") { commit(d.order.map((k) => slides[k])); setIdx(0); return; }
    if (d.action === "add_slide") { commit([...slides.slice(0, idx + 1), d.slide, ...slides.slice(idx + 1)]); setIdx(idx + 1); return; }
    commit(slides.map((s, k) => (k === idx ? d.slide : s)));
  };

  return (
    <TooltipProvider delayDuration={300}>
      <div className="h-screen flex flex-col bg-background">
        <header className="h-14 border-b flex items-center gap-1 px-3 bg-card">
          <Button variant="ghost" size="icon" onClick={() => { if (!dirty || window.confirm("You have unsaved changes. Leave anyway?")) nav(`/review/${pid}`); }} data-testid="editor-back-button"><ArrowLeft className="w-4 h-4" /></Button>
          <Input value={title} onChange={(e) => { setTitle(e.target.value); setDirty(true); }} className="w-56 h-9 font-semibold border-transparent hover:border-input" data-testid="editor-title-input" />
          <div className="w-px h-6 bg-border mx-2" />
          <Tool icon={Undo2} label="Undo (Ctrl+Z)" onClick={undo} id="undo-button" disabled={!hist.past.length} />
          <Tool icon={Redo2} label="Redo (Ctrl+Shift+Z)" onClick={redo} id="redo-button" disabled={!hist.future.length} />
          <div className="w-px h-6 bg-border mx-2" />
          <Tool icon={Type} label="Add text" id="add-text-button" onClick={() => addEl({ type: "text", role: "body", x: 160, y: 300, w: 600, h: 90, content: "New text", style: { fontSize: 28, color: theme.body, fontFamily: theme.body_font, lineHeight: 1.35 } })} />
          <Tool icon={ImageIcon} label="Add image" id="add-image-button" onClick={() => { imgMode.current = "add"; fileRef.current.click(); }} />
          <Tool icon={Square} label="Add rectangle" id="add-shape-button" onClick={() => addEl({ type: "shape", shape: "rect", x: 200, y: 200, w: 240, h: 140, style: { fill: theme.accent, radius: 16 } })} />
          <Tool icon={Circle} label="Add circle" id="add-circle-button" onClick={() => addEl({ type: "shape", shape: "ellipse", x: 300, y: 260, w: 160, h: 160, style: { fill: theme.accent2 || theme.accent } })} />
          <Tool icon={BarChart3} label="Add chart (enter your own data)" id="add-chart-button" onClick={() => addEl({ type: "chart", chartType: "bar", x: 640, y: 180, w: 560, h: 420, data: [{ label: "Item 1", value: 0 }, { label: "Item 2", value: 0 }], caption: "User-entered data", style: { color: theme.accent, color2: theme.accent2 } })} />
          <Tool icon={Workflow} label="Add diagram" id="add-diagram-button" onClick={() => addEl({ type: "diagram", kind: "flowchart", x: 64, y: 300, w: 1152, h: 220, nodes: ["Step 1", "Step 2", "Step 3"], style: { color: theme.accent, fill: theme.surface, text: theme.heading } })} />
          <Tool icon={Sigma} label="Add equation" id="add-equation-button" onClick={() => addEl({ type: "equation", x: 160, y: 300, w: 800, h: 100, latex: "E = mc^2", style: { color: theme.heading, fontSize: 34 } })} />
          <div className="w-px h-6 bg-border mx-2" />
          <Select value={theme.key} onValueChange={changeTheme}>
            <SelectTrigger className="w-44 h-9" data-testid="editor-theme-select">{busy === "theme" ? <Loader2 className="w-4 h-4 animate-spin" /> : <Palette className="w-4 h-4" />}<SelectValue /></SelectTrigger>
            <SelectContent>{themes.map((t) => <SelectItem key={t.key} value={t.key}>{t.name}</SelectItem>)}</SelectContent>
          </Select>
          <div className="ml-auto flex items-center gap-2">
            <span className="text-xs text-muted-foreground hidden md:block" data-testid="save-status">{saving ? "Saving…" : dirty ? "Unsaved changes" : savedAt ? `Saved ${savedAt.toLocaleTimeString()}` : "All changes saved"}</span>
            <ThemeSwitch />
            <Button variant={right === "ai" ? "default" : "outline"} size="sm" onClick={() => setRight(right === "ai" ? "props" : "ai")} data-testid="toggle-assistant-button"><Wand2 className="w-4 h-4 mr-1" />AI</Button>
            <Button variant="outline" size="sm" onClick={async () => { if (dirty) await save(); nav(`/present/${pid}?start=${idx}`); }} data-testid="editor-preview-button"><Play className="w-4 h-4 mr-1" />Preview</Button>
            <Button size="sm" onClick={() => save("Manual save")} disabled={saving} data-testid="editor-save-button">{saving ? <Loader2 className="w-4 h-4 mr-1 animate-spin" /> : <Save className="w-4 h-4 mr-1" />}Save</Button>
          </div>
          <input ref={fileRef} type="file" accept="image/*" hidden onChange={(e) => { if (e.target.files[0]) uploadImg(e.target.files[0]); e.target.value = ""; }} data-testid="editor-image-input" />
        </header>
        <div className="flex-1 flex min-h-0">
          <aside className="w-[200px] border-r overflow-auto bg-card/50 hidden md:block"><SlideList slides={slides} theme={theme} idx={idx} setIdx={(k) => { setIdx(k); setSel(null); }} onAdd={addSlide} onDup={dupSlide} onDel={delSlide} onMove={move} /></aside>
          <main ref={canvasBox} className="flex-1 overflow-auto bg-secondary/40 grid place-items-center p-6" data-testid="editor-canvas-area">
            {slide && <div className="shadow-2xl rounded-xl"><SlideRenderer slide={slide} theme={theme} width={cw} editable selectedId={sel} onSelect={setSel} onElementChange={changeEl} testId="editor-canvas" /></div>}
            <p className="mt-3 text-xs text-muted-foreground">Click an element to select · drag to move · corner handle to resize · click selected text to edit</p>
          </main>
          <aside className="w-[300px] border-l overflow-auto bg-card hidden lg:block">
            {right === "ai" ? <AssistantPanel pid={pid} slides={slides} idx={idx} theme={theme} onApply={applyAI} /> : (
              <PropertiesPanel slide={slide} el={el} setEl={(patch) => changeEl(sel, patch, false)} setSlide={setSlide} onLayer={layer} onDelete={delEl} onLayout={changeLayout} layoutBusy={busy === "layout"}
                onReplaceImage={() => { imgMode.current = "replace"; fileRef.current.click(); }} onNarrate={narrate} narrating={busy === "narr"} />
            )}
          </aside>
        </div>
      </div>
    </TooltipProvider>
  );
}
