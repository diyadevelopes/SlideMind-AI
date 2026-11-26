import { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, X, Maximize, StickyNote, Timer, Volume2 } from "lucide-react";
import SlideRenderer from "@/components/SlideRenderer";
import { assetUrl } from "@/lib/api";

export const useViewport = () => {
  const [vp, setVp] = useState({ w: window.innerWidth, h: window.innerHeight });
  useEffect(() => { const r = () => setVp({ w: window.innerWidth, h: window.innerHeight }); window.addEventListener("resize", r); return () => window.removeEventListener("resize", r); }, []);
  return vp;
};

export default function Slideshow({ slides, theme, start = 0, onExit, shareToken, presenter = true, onSlideTime, footer }) {
  const [i, setI] = useState(start);
  const [notes, setNotes] = useState(false);
  const [sec, setSec] = useState(0);
  const vp = useViewport();
  const enter = useRef(Date.now());
  const root = useRef();
  const go = (n) => setI((cur) => {
    const nx = Math.max(0, Math.min(slides.length - 1, typeof n === "function" ? n(cur) : n));
    if (nx !== cur) { onSlideTime?.(cur, (Date.now() - enter.current) / 1000); enter.current = Date.now(); }
    return nx;
  });

  useEffect(() => { const t = setInterval(() => setSec((s) => s + 1), 1000); return () => clearInterval(t); }, []);
  useEffect(() => {
    const k = (e) => {
      if (["ArrowRight", "PageDown", " "].includes(e.key)) { e.preventDefault(); go((x) => x + 1); }
      if (["ArrowLeft", "PageUp"].includes(e.key)) go((x) => x - 1);
      if (e.key === "Home") go(0);
      if (e.key === "End") go(slides.length - 1);
      if (e.key === "Escape" && !document.fullscreenElement) onExit?.();
      if (e.key.toLowerCase() === "n" && presenter) setNotes((v) => !v);
      if (e.key.toLowerCase() === "f") root.current?.requestFullscreen?.();
    };
    window.addEventListener("keydown", k); return () => window.removeEventListener("keydown", k);
  }); // eslint-disable-line
  useEffect(() => () => onSlideTime?.(i, (Date.now() - enter.current) / 1000), []); // eslint-disable-line

  const showNotes = notes && presenter;
  const avail = showNotes ? { w: vp.w * 0.66, h: vp.h - 80 } : { w: vp.w, h: vp.h - 64 };
  const width = Math.min(avail.w - 32, ((avail.h - 16) * 16) / 9);
  const s = slides[i];
  const mm = String(Math.floor(sec / 60)).padStart(2, "0"), ss = String(sec % 60).padStart(2, "0");

  return (
    <div ref={root} className="fixed inset-0 bg-neutral-950 text-white flex flex-col" data-testid="slideshow">
      <div className="flex-1 flex items-center justify-center gap-6 px-4 min-h-0" onClick={() => go((x) => x + 1)}>
        <SlideRenderer slide={s} theme={theme} width={width} animate shareToken={shareToken} testId="slideshow-slide" />
        {showNotes && (
          <div className="w-[30vw] h-full py-6 flex flex-col gap-4" onClick={(e) => e.stopPropagation()} data-testid="presenter-view">
            {slides[i + 1] && <div><div className="text-xs text-neutral-400 mb-1">Next</div><SlideRenderer slide={slides[i + 1]} theme={theme} width={Math.min(360, vp.w * 0.28)} shareToken={shareToken} /></div>}
            <div className="flex-1 overflow-auto rounded-xl bg-neutral-900 p-4 text-base leading-relaxed" data-testid="presenter-notes">{s.notes || <span className="text-neutral-500">No speaker notes</span>}</div>
          </div>
        )}
      </div>
      <div className="h-14 flex items-center gap-2 px-4 bg-neutral-900/80" onClick={(e) => e.stopPropagation()}>
        <button className="p-2 rounded-lg hover:bg-white/10" onClick={() => go((x) => x - 1)} data-testid="slideshow-prev"><ChevronLeft className="w-5 h-5" /></button>
        <span className="text-sm tabular-nums w-16 text-center" data-testid="slideshow-counter">{i + 1} / {slides.length}</span>
        <button className="p-2 rounded-lg hover:bg-white/10" onClick={() => go((x) => x + 1)} data-testid="slideshow-next"><ChevronRight className="w-5 h-5" /></button>
        <span className="ml-3 text-sm text-neutral-400 flex items-center gap-1.5 tabular-nums" data-testid="presentation-timer"><Timer className="w-4 h-4" />{mm}:{ss}</span>
        {s.audio_url && <audio key={s.id} src={assetUrl(s.audio_url, shareToken)} controls className="h-8 ml-3" data-testid="slideshow-audio" />}
        {s.audio_url && <Volume2 className="w-4 h-4 text-neutral-400" />}
        <div className="ml-auto flex items-center gap-1">
          {footer}
          {presenter && <button className={`p-2 rounded-lg hover:bg-white/10 ${notes ? "bg-white/10" : ""}`} onClick={() => setNotes(!notes)} data-testid="toggle-notes-button" title="Presenter view (N)"><StickyNote className="w-5 h-5" /></button>}
          <button className="p-2 rounded-lg hover:bg-white/10" onClick={() => (document.fullscreenElement ? document.exitFullscreen() : root.current.requestFullscreen())} data-testid="fullscreen-button" title="Full screen (F)"><Maximize className="w-5 h-5" /></button>
          {onExit && <button className="p-2 rounded-lg hover:bg-white/10" onClick={onExit} data-testid="exit-slideshow-button"><X className="w-5 h-5" /></button>}
        </div>
      </div>
    </div>
  );
}
