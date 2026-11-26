import { useEffect, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Loader2 } from "lucide-react";
import Slideshow from "@/components/Slideshow";
import { api } from "@/lib/api";

export default function Present() {
  const { pid } = useParams();
  const [sp] = useSearchParams();
  const nav = useNavigate();
  const [p, setP] = useState(null);
  useEffect(() => { api.get(`/presentations/${pid}`).then(({ data }) => setP(data)).catch(() => nav("/dashboard")); }, [pid, nav]);
  if (!p) return <div className="fixed inset-0 bg-neutral-950 grid place-items-center"><Loader2 className="w-6 h-6 animate-spin text-white" /></div>;
  return <Slideshow slides={p.slides} theme={p.theme_data} start={Number(sp.get("start") || 0)} onExit={() => nav(-1)} />;
}
