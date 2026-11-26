import { useState } from "react";
import { Bold, Italic, Underline, AlignLeft, AlignCenter, AlignRight, ArrowUp, ArrowDown, Trash2, Loader2, Volume2, Plus, Copy, GripVertical } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Toggle } from "@/components/ui/toggle";
import SlideRenderer from "@/components/SlideRenderer";
import { assetUrl } from "@/lib/api";

const FONTS = ["Plus Jakarta Sans", "Inter", "Montserrat", "Open Sans", "Merriweather", "Source Sans 3", "Poppins", "Nunito", "Space Grotesk", "IBM Plex Sans", "Manrope"];
const LAYOUTS = ["text", "image_text", "full_image", "two_column", "comparison", "timeline", "process", "diagram", "chart", "statistics", "equation", "title", "conclusion", "references"];
const Num = ({ label, v, on, id }) => <div><Label className="text-[11px] text-muted-foreground">{label}</Label><Input type="number" value={Math.round(v)} onChange={(e) => on(Number(e.target.value))} className="h-8" data-testid={id} /></div>;

export function SlideList({ slides, theme, idx, setIdx, onAdd, onDup, onDel, onMove }) {
  const [dragFrom, setDragFrom] = useState(null);
  return (
    <div className="flex flex-col gap-2 p-3" data-testid="editor-slide-list">
      <div className="flex gap-1">
        <Button size="sm" variant="outline" className="flex-1" onClick={onAdd} data-testid="add-slide-button"><Plus className="w-4 h-4" /></Button>
        <Button size="sm" variant="outline" className="flex-1" onClick={onDup} data-testid="duplicate-slide-button"><Copy className="w-4 h-4" /></Button>
        <Button size="sm" variant="outline" className="flex-1" disabled={slides.length < 2} onClick={onDel} data-testid="delete-slide-button"><Trash2 className="w-4 h-4" /></Button>
      </div>
      {slides.map((s, k) => (
        <div key={s.id} draggable onDragStart={() => setDragFrom(k)} onDragOver={(e) => e.preventDefault()} onDrop={() => { if (dragFrom !== null && dragFrom !== k) onMove(dragFrom, k); setDragFrom(null); }}
          onClick={() => setIdx(k)} className={`group relative cursor-pointer rounded-lg border-2 transition-colors ${k === idx ? "border-indigo-600" : "border-transparent hover:border-border"}`} data-testid={`editor-thumb-${k}`}>
          <span className="absolute left-1 top-1 z-10 text-[10px] font-bold bg-background/80 rounded px-1">{k + 1}</span>
          <GripVertical className="absolute right-1 top-1 z-10 w-3.5 h-3.5 opacity-0 group-hover:opacity-70" />
          <SlideRenderer slide={s} theme={theme} width={168} />
        </div>
      ))}
    </div>
  );
}

function TextProps({ el, set }) {
  const st = el.style || {};
  const sst = (k, v) => set({ style: { ...st, [k]: v } });
  return (
    <div className="space-y-3">
      <Select value={st.fontFamily} onValueChange={(v) => sst("fontFamily", v)}><SelectTrigger className="h-8" data-testid="prop-font-family"><SelectValue placeholder="Font" /></SelectTrigger><SelectContent>{FONTS.map((f) => <SelectItem key={f} value={f}>{f}</SelectItem>)}</SelectContent></Select>
      <div className="grid grid-cols-2 gap-2">
        <Num label="Font size" v={st.fontSize || 20} on={(v) => sst("fontSize", v)} id="prop-font-size" />
        <div><Label className="text-[11px] text-muted-foreground">Color</Label><Input type="color" value={st.color || "#000000"} onChange={(e) => sst("color", e.target.value)} className="h-8 p-1" data-testid="prop-font-color" /></div>
      </div>
      <div className="flex gap-1 flex-wrap">
        <Toggle size="sm" pressed={!!st.bold} onPressedChange={(v) => sst("bold", v)} data-testid="prop-bold"><Bold className="w-4 h-4" /></Toggle>
        <Toggle size="sm" pressed={!!st.italic} onPressedChange={(v) => sst("italic", v)} data-testid="prop-italic"><Italic className="w-4 h-4" /></Toggle>
        <Toggle size="sm" pressed={!!st.underline} onPressedChange={(v) => sst("underline", v)} data-testid="prop-underline"><Underline className="w-4 h-4" /></Toggle>
        {[["left", AlignLeft], ["center", AlignCenter], ["right", AlignRight]].map(([a, I]) => <Toggle key={a} size="sm" pressed={st.align === a} onPressedChange={() => sst("align", a)} data-testid={`prop-align-${a}`}><I className="w-4 h-4" /></Toggle>)}
        <Toggle size="sm" pressed={!!st.list} onPressedChange={(v) => sst("list", v)} data-testid="prop-bullets">• List</Toggle>
      </div>
      <Num label="Line spacing ×100" v={(st.lineHeight || 1.35) * 100} on={(v) => sst("lineHeight", v / 100)} id="prop-line-height" />
      <div><Label className="text-[11px] text-muted-foreground">Text (one bullet per line)</Label><Textarea rows={5} value={el.content} onChange={(e) => set({ content: e.target.value })} data-testid="prop-text-content" /></div>
    </div>
  );
}

function MediaProps({ el, set, onReplaceImage }) {
  if (el.type === "image") return (
    <div className="space-y-3">
      <img src={assetUrl(el.url)} alt="" className="rounded-lg w-full aspect-video object-cover" />
      <Select value={el.fit || "cover"} onValueChange={(v) => set({ fit: v })}><SelectTrigger className="h-8" data-testid="prop-image-fit"><SelectValue /></SelectTrigger><SelectContent><SelectItem value="cover">Crop to fill</SelectItem><SelectItem value="contain">Fit (no crop)</SelectItem></SelectContent></Select>
      <Select value={el.position || "center"} onValueChange={(v) => set({ position: v })}><SelectTrigger className="h-8" data-testid="prop-image-crop-focus"><SelectValue /></SelectTrigger><SelectContent>{["center", "top", "bottom", "left", "right"].map((x) => <SelectItem key={x} value={x}>Focus: {x}</SelectItem>)}</SelectContent></Select>
      <Input placeholder="Alt text" value={el.alt || ""} onChange={(e) => set({ alt: e.target.value })} data-testid="prop-image-alt" />
      <Input placeholder="Caption" value={el.caption || ""} onChange={(e) => set({ caption: e.target.value })} data-testid="prop-image-caption" />
      <Button size="sm" variant="outline" className="w-full" onClick={onReplaceImage} data-testid="replace-image-button">Replace image</Button>
      {el.attribution && <p className="text-[11px] text-muted-foreground">{el.attribution}{el.relevance != null && ` · semantic relevance ${el.relevance}`}</p>}
    </div>
  );
  if (el.type === "chart") return (
    <div className="space-y-2">
      <Select value={el.chartType || "bar"} onValueChange={(v) => set({ chartType: v })}><SelectTrigger className="h-8" data-testid="prop-chart-type"><SelectValue /></SelectTrigger><SelectContent>{["bar", "line", "pie", "doughnut", "scatter"].map((x) => <SelectItem key={x} value={x}>{x}</SelectItem>)}</SelectContent></Select>
      {(el.data || []).map((d, k) => (
        <div key={k} className="flex gap-1"><Input className="h-8" value={d.label} onChange={(e) => set({ data: el.data.map((x, j) => (j === k ? { ...x, label: e.target.value } : x)) })} /><Input className="h-8 w-20" type="number" value={d.value} onChange={(e) => set({ data: el.data.map((x, j) => (j === k ? { ...x, value: Number(e.target.value) } : x)) })} /><Button size="icon" variant="ghost" className="h-8 w-8" onClick={() => set({ data: el.data.filter((_, j) => j !== k) })}><Trash2 className="w-3 h-3" /></Button></div>
      ))}
      <Button size="sm" variant="outline" onClick={() => set({ data: [...(el.data || []), { label: `Item ${(el.data || []).length + 1}`, value: 0 }] })} data-testid="chart-add-row">Add row</Button>
      <Input placeholder="Caption / data source" value={el.caption || ""} onChange={(e) => set({ caption: e.target.value })} />
    </div>
  );
  if (el.type === "diagram") return (
    <div className="space-y-2">
      <Select value={el.kind} onValueChange={(v) => set({ kind: v })}><SelectTrigger className="h-8" data-testid="prop-diagram-kind"><SelectValue /></SelectTrigger><SelectContent><SelectItem value="flowchart">Flowchart / process</SelectItem><SelectItem value="timeline">Timeline</SelectItem><SelectItem value="concept">Concept map</SelectItem></SelectContent></Select>
      <Textarea rows={5} value={(el.nodes || []).join("\n")} onChange={(e) => set({ nodes: e.target.value.split("\n") })} data-testid="prop-diagram-nodes" />
    </div>
  );
  if (el.type === "equation") return <Input value={el.latex} onChange={(e) => set({ latex: e.target.value })} data-testid="prop-equation-latex" />;
  if (el.type === "shape") return (
    <div className="grid grid-cols-2 gap-2">
      <div><Label className="text-[11px] text-muted-foreground">Fill</Label><Input type="color" value={el.style?.fill || "#4F46E5"} onChange={(e) => set({ style: { ...el.style, fill: e.target.value } })} className="h-8 p-1" data-testid="prop-shape-fill" /></div>
      <Num label="Corner radius" v={el.style?.radius || 0} on={(v) => set({ style: { ...el.style, radius: v } })} id="prop-shape-radius" />
    </div>
  );
  return null;
}

export function PropertiesPanel({ slide, el, setEl, setSlide, onLayer, onDelete, onLayout, onReplaceImage, onNarrate, narrating, layoutBusy }) {
  if (el) return (
    <div className="p-4 space-y-4" data-testid="element-properties">
      <div className="flex items-center justify-between"><h3 className="font-semibold capitalize text-sm">{el.type} properties</h3><Button size="icon" variant="ghost" onClick={onDelete} data-testid="delete-element-button"><Trash2 className="w-4 h-4 text-red-500" /></Button></div>
      <div className="grid grid-cols-2 gap-2">
        <Num label="X" v={el.x} on={(v) => setEl({ x: v })} id="prop-x" /><Num label="Y" v={el.y} on={(v) => setEl({ y: v })} id="prop-y" />
        <Num label="Width" v={el.w} on={(v) => setEl({ w: v })} id="prop-w" /><Num label="Height" v={el.h} on={(v) => setEl({ h: v })} id="prop-h" />
      </div>
      <div className="flex gap-2"><Button size="sm" variant="outline" className="flex-1" onClick={() => onLayer(1)} data-testid="bring-forward-button"><ArrowUp className="w-3.5 h-3.5 mr-1" />Forward</Button><Button size="sm" variant="outline" className="flex-1" onClick={() => onLayer(-1)} data-testid="send-backward-button"><ArrowDown className="w-3.5 h-3.5 mr-1" />Back</Button></div>
      {el.type === "text" ? <TextProps el={el} set={setEl} /> : <MediaProps el={el} set={setEl} onReplaceImage={onReplaceImage} />}
    </div>
  );
  return (
    <div className="p-4 space-y-4" data-testid="slide-properties">
      <h3 className="font-semibold text-sm">Slide properties</h3>
      <div><Label className="text-[11px] text-muted-foreground">Layout (content is preserved)</Label>
        <Select value={slide.layout} onValueChange={onLayout}><SelectTrigger className="h-9" data-testid="layout-select">{layoutBusy && <Loader2 className="w-4 h-4 animate-spin" />}<SelectValue /></SelectTrigger><SelectContent>{LAYOUTS.map((l) => <SelectItem key={l} value={l}>{l.replace("_", " ")}</SelectItem>)}{slide.layout === "custom" && <SelectItem value="custom">custom</SelectItem>}</SelectContent></Select></div>
      <div className="grid grid-cols-2 gap-2">
        <div><Label className="text-[11px] text-muted-foreground">Background</Label><Input type="color" value={slide.background || "#ffffff"} onChange={(e) => setSlide({ background: e.target.value })} className="h-8 p-1" data-testid="slide-background-input" /></div>
        <div><Label className="text-[11px] text-muted-foreground">Transition</Label><Select value={slide.transition || "fade"} onValueChange={(v) => setSlide({ transition: v })}><SelectTrigger className="h-8" data-testid="slide-transition-select"><SelectValue /></SelectTrigger><SelectContent>{["fade", "slide", "zoom", "none"].map((t) => <SelectItem key={t} value={t}>{t}</SelectItem>)}</SelectContent></Select></div>
      </div>
      {slide.background && <Button size="sm" variant="ghost" onClick={() => setSlide({ background: null })}>Reset background to theme</Button>}
      <div><Label className="text-[11px] text-muted-foreground">Speaker notes</Label><Textarea rows={8} value={slide.notes || ""} onChange={(e) => setSlide({ notes: e.target.value })} data-testid="speaker-notes-input" /></div>
      <Button size="sm" variant="outline" className="w-full" disabled={!slide.notes || narrating} onClick={onNarrate} data-testid="generate-narration-button">{narrating ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Volume2 className="w-4 h-4 mr-2" />}Generate narration from notes</Button>
      {slide.audio_url && <audio controls src={assetUrl(slide.audio_url)} className="w-full" data-testid="narration-audio" />}
    </div>
  );
}
