import { useEffect, useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { Loader2, Star, Info } from "lucide-react";
import Slideshow from "@/components/Slideshow";
import { api, errMsg } from "@/lib/api";

export default function SharedView() {
  const { token } = useParams();
  const [p, setP] = useState(null);
  const [err, setErr] = useState(null);
  const [rated, setRated] = useState(false);
  const session = useMemo(() => Math.random().toString(36).slice(2, 12), []);
  useEffect(() => { api.get(`/shared/${token}`).then(({ data }) => setP(data)).catch((e) => setErr(errMsg(e))); }, [token]);
  const track = (slide_index, seconds) => { if (seconds > 0.5) api.post(`/shared/${token}/events`, { slide_index, seconds, session }).catch(() => {}); };
  const rate = (n) => { api.post(`/shared/${token}/events`, { slide_index: 0, seconds: 0, session, feedback: n }); setRated(true); };

  if (err) return <div className="min-h-screen grid place-items-center p-8 text-center" data-testid="shared-error"><div><h1 className="text-2xl font-bold">Presentation unavailable</h1><p className="text-muted-foreground mt-2">{err}</p></div></div>;
  if (!p) return <div className="fixed inset-0 bg-neutral-950 grid place-items-center"><Loader2 className="w-6 h-6 animate-spin text-white" /></div>;
  const footer = (
    <div className="flex items-center gap-3 mr-3 text-xs text-neutral-400">
      <span className="hidden md:flex items-center gap-1" data-testid="analytics-notice"><Info className="w-3.5 h-3.5" />Anonymous slide-viewing time is recorded for the author.</span>
      {!rated ? <span className="flex items-center gap-0.5" data-testid="feedback-stars">{[1, 2, 3, 4, 5].map((n) => <button key={n} onClick={() => rate(n)} aria-label={`Rate ${n}`}><Star className="w-4 h-4 hover:fill-amber-400 hover:text-amber-400" /></button>)}</span> : <span>Thanks for the feedback</span>}
    </div>
  );
  return <Slideshow slides={p.slides} theme={p.theme_data} shareToken={token} presenter={false} onSlideTime={track} footer={footer} />;
}
