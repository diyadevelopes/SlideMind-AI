import { useRef } from "react";
import katex from "katex";
import { BarChart, Bar, LineChart, Line, PieChart, Pie, Cell, XAxis, YAxis, CartesianGrid, Tooltip, ScatterChart, Scatter } from "recharts";
import { assetUrl } from "@/lib/api";

export const W = 1280, H = 720;

function TextEl({ el, editable, onText }) {
  const st = el.style || {};
  const lines = (el.content || "").split("\n");
  const css = {
    fontSize: st.fontSize, color: st.color, fontWeight: st.bold ? 700 : 400, fontStyle: st.italic ? "italic" : "normal",
    textDecoration: st.underline ? "underline" : "none", textAlign: st.align, lineHeight: st.lineHeight || 1.35, fontFamily: `'${st.fontFamily}', sans-serif`,
    width: "100%", height: "100%", overflow: "hidden", whiteSpace: "pre-wrap",
  };
  if (editable) {
    return (
      <div className="slide-text-edit" style={css} contentEditable suppressContentEditableWarning data-testid={`slide-text-${el.id}`}
        onPointerDown={(e) => e.stopPropagation()} onBlur={(e) => onText(e.currentTarget.innerText.replace(/\n{2,}/g, "\n").replace(/\n$/, ""))}>
        {el.content}
      </div>
    );
  }
  return (
    <div style={css}>
      {lines.map((l, i) => st.list && l.trim() ? (
        <div key={i} style={{ display: "flex", gap: "0.55em", marginBottom: "0.35em" }}>
          <span style={{ width: "0.42em", height: "0.42em", borderRadius: 99, background: "currentColor", opacity: 0.55, marginTop: "0.5em", flexShrink: 0 }} />
          <span>{l}</span>
        </div>
      ) : <div key={i}>{l || "\u00A0"}</div>)}
    </div>
  );
}

function ChartEl({ el }) {
  const st = el.style || {};
  const data = (el.data || []).map((d) => ({ name: d.label, value: Number(d.value) }));
  const w = el.w, h = el.h - (el.caption ? 30 : 0);
  const palette = [st.color || "#4F46E5", st.color2 || "#A5B4FC", "#22D3EE", "#F59E0B", "#10B981", "#EC4899", "#64748B", "#8B5CF6"];
  const axis = { tick: { fontSize: 14, fill: "#64748B" } };
  let chart;
  if (el.chartType === "pie" || el.chartType === "doughnut") {
    chart = (
      <PieChart width={w} height={h}>
        <Pie data={data} dataKey="value" nameKey="name" outerRadius={Math.min(w, h) / 2.6} innerRadius={el.chartType === "doughnut" ? Math.min(w, h) / 5 : 0} label={({ name, value }) => `${name}: ${value}`} isAnimationActive={false}>
          {data.map((_, i) => <Cell key={i} fill={palette[i % palette.length]} />)}
        </Pie>
      </PieChart>
    );
  } else if (el.chartType === "line") {
    chart = <LineChart width={w} height={h} data={data}><CartesianGrid strokeDasharray="3 3" opacity={0.3} /><XAxis dataKey="name" {...axis} /><YAxis {...axis} /><Tooltip /><Line dataKey="value" stroke={palette[0]} strokeWidth={3} isAnimationActive={false} /></LineChart>;
  } else if (el.chartType === "scatter") {
    chart = <ScatterChart width={w} height={h}><CartesianGrid opacity={0.3} /><XAxis dataKey="name" {...axis} /><YAxis dataKey="value" {...axis} /><Scatter data={data} fill={palette[0]} isAnimationActive={false} /></ScatterChart>;
  } else {
    chart = <BarChart width={w} height={h} data={data}><CartesianGrid strokeDasharray="3 3" opacity={0.3} vertical={false} /><XAxis dataKey="name" {...axis} /><YAxis {...axis} /><Tooltip /><Bar dataKey="value" fill={palette[0]} radius={[8, 8, 0, 0]} isAnimationActive={false} /></BarChart>;
  }
  return <div>{chart}{el.caption && <div style={{ fontSize: 13, color: "#64748B", textAlign: "center" }}>{el.caption}</div>}</div>;
}

function DiagramEl({ el }) {
  const st = el.style || {};
  const nodes = el.nodes || [];
  const box = { border: `2px solid ${st.color}`, background: st.fill, color: st.text, borderRadius: 16, padding: "14px 16px", fontSize: 20, fontWeight: 600, textAlign: "center", display: "flex", alignItems: "center", justifyContent: "center" };
  if (el.kind === "timeline") {
    return (
      <div style={{ position: "relative", height: "100%", display: "flex", alignItems: "center" }}>
        <div style={{ position: "absolute", left: 0, right: 0, top: "50%", height: 4, background: st.color, borderRadius: 4 }} />
        {nodes.map((n, i) => (
          <div key={i} style={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", gap: 12, position: "relative", justifyContent: i % 2 ? "flex-start" : "flex-end", height: "100%" }}>
            <div style={{ ...box, fontSize: 17, order: i % 2 ? 2 : 0, maxWidth: "92%" }}>{n}</div>
            <div style={{ width: 22, height: 22, borderRadius: 99, background: st.color, border: "4px solid white", position: "absolute", top: "calc(50% - 11px)" }} />
          </div>
        ))}
      </div>
    );
  }
  if (el.kind === "concept") {
    return (
      <div style={{ display: "grid", gridTemplateColumns: `repeat(${Math.min(3, nodes.length)}, 1fr)`, gap: 18, height: "100%", alignContent: "center" }}>
        {nodes.map((n, i) => <div key={i} style={{ ...box, minHeight: 90 }}><span style={{ color: st.color, marginRight: 10 }}>◆</span>{n}</div>)}
      </div>
    );
  }
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 10, height: "100%" }}>
      {nodes.map((n, i) => (
        <div key={i} style={{ display: "contents" }}>
          <div style={{ ...box, flex: 1, height: 150 }}>{n}</div>
          {i < nodes.length - 1 && <div style={{ color: st.color, fontSize: 32, fontWeight: 700 }}>→</div>}
        </div>
      ))}
    </div>
  );
}

function ElementView({ el, shareToken, editable, onText }) {
  const st = el.style || {};
  switch (el.type) {
    case "text": return <TextEl el={el} editable={editable} onText={onText} />;
    case "shape": return <div style={{ width: "100%", height: "100%", background: st.fill, borderRadius: el.shape === "ellipse" ? "50%" : st.radius || 0, opacity: st.opacity ?? 1, border: st.stroke ? `2px solid ${st.stroke}` : undefined }} />;
    case "image": return (
      <figure style={{ width: "100%", height: "100%", margin: 0, position: "relative" }}>
        <img src={assetUrl(el.url, shareToken)} alt={el.alt || ""} draggable={false} style={{ width: "100%", height: "100%", objectFit: el.fit || "cover", objectPosition: el.position || "center", borderRadius: st.radius ?? 18, filter: st.filter }} />
        {el.caption && <figcaption style={{ position: "absolute", bottom: 8, left: 8, right: 8, fontSize: 13, color: "#fff", background: "rgba(0,0,0,.45)", padding: "4px 10px", borderRadius: 8 }}>{el.caption}</figcaption>}
      </figure>
    );
    case "chart": return <ChartEl el={el} />;
    case "diagram": return <DiagramEl el={el} />;
    case "equation": return <div style={{ fontSize: st.fontSize || 32, color: st.color, height: "100%", display: "flex", alignItems: "center" }} dangerouslySetInnerHTML={{ __html: katex.renderToString(el.latex || "", { throwOnError: false, displayMode: true }) }} />;
    case "video": return <a href={el.url} target="_blank" rel="noopener noreferrer" style={{ fontSize: 18, color: st.color || "#4F46E5", fontWeight: 600 }} onPointerDown={(e) => e.stopPropagation()}>▶ Watch related video</a>;
    case "icon": return <div style={{ fontSize: el.h * 0.8, color: st.color, lineHeight: 1 }}>{el.glyph || "●"}</div>;
    default: return null;
  }
}

export default function SlideRenderer({ slide, theme, width = 640, selectedId, onSelect, editable, onElementChange, shareToken, animate, testId }) {
  const scale = width / W;
  const drag = useRef(null);
  if (!slide) return null;
  const bg = slide.background || theme?.bg || "#fff";

  const startDrag = (e, el, mode) => {
    if (!editable) return;
    e.stopPropagation();
    onSelect?.(el.id);
    drag.current = { id: el.id, mode, sx: e.clientX, sy: e.clientY, ox: el.x, oy: el.y, ow: el.w, oh: el.h };
    const move = (ev) => {
      const d = drag.current;
      if (!d) return;
      const dx = (ev.clientX - d.sx) / scale, dy = (ev.clientY - d.sy) / scale;
      const snap = (v) => Math.round(v / 8) * 8;
      onElementChange(d.id, d.mode === "move" ? { x: snap(d.ox + dx), y: snap(d.oy + dy) } : { w: Math.max(24, snap(d.ow + dx)), h: Math.max(16, snap(d.oh + dy)) }, true);
    };
    const up = () => { drag.current = null; window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); onElementChange(el.id, {}, false); };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  const els = [...(slide.elements || [])].sort((a, b) => (a.z || 1) - (b.z || 1));
  return (
    <div data-testid={testId} style={{ width, height: H * scale, overflow: "hidden", position: "relative", borderRadius: 12 * Math.max(scale, 0.4), background: bg }}
      onPointerDown={() => editable && onSelect?.(null)}>
      <div key={animate ? slide.id : undefined} className={animate ? `tr-${slide.transition || "fade"}` : ""}
        style={{ width: W, height: H, transform: `scale(${scale})`, transformOrigin: "top left", position: "absolute", left: 0, top: 0 }}>
        {els.map((el) => (
          <div key={el.id} onPointerDown={(e) => startDrag(e, el, "move")}
            style={{ position: "absolute", left: el.x, top: el.y, width: el.w, height: el.h, zIndex: el.z || 1, cursor: editable ? "move" : "default",
              outline: editable && selectedId === el.id ? "3px solid #6366F1" : "none", outlineOffset: 4 }}>
            <ElementView el={el} shareToken={shareToken} editable={editable && selectedId === el.id && el.type === "text"} onText={(content) => onElementChange(el.id, { content }, false)} />
            {editable && selectedId === el.id && (
              <div onPointerDown={(e) => startDrag(e, el, "resize")} data-testid="element-resize-handle"
                style={{ position: "absolute", right: -10, bottom: -10, width: 20, height: 20, background: "#6366F1", borderRadius: 6, cursor: "nwse-resize", border: "3px solid white" }} />
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
