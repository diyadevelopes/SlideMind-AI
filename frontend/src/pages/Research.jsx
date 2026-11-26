import { useEffect, useState } from "react";
import { toast } from "sonner";
import { FlaskConical, Loader2, Download } from "lucide-react";
import { BarChart, Bar, XAxis, YAxis, Tooltip, Legend, ResponsiveContainer } from "recharts";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Checkbox } from "@/components/ui/checkbox";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, errMsg, fmtDate, BACKEND_URL } from "@/lib/api";

const METRICS = ["intra_coherence", "inter_separation", "paragraph_boundary_alignment", "size_balance", "keyword_coverage"];

function ResultTable({ e }) {
  return (
    <Table className="text-xs"><TableHeader><TableRow><TableHead>Method</TableHead><TableHead>Slides</TableHead>{METRICS.map((m) => <TableHead key={m}>{m.replace(/_/g, " ")}</TableHead>)}<TableHead>ROUGE-L</TableHead><TableHead>ms</TableHead></TableRow></TableHeader>
      <TableBody>{e.results.map((r) => <TableRow key={r.method} className={r.method.startsWith("Proposed") ? "bg-accent/50 font-medium" : ""}><TableCell>{r.method}</TableCell><TableCell>{r.segments}</TableCell>{METRICS.map((m) => <TableCell key={m}>{r[m] ?? "—"}</TableCell>)}<TableCell>{r.rouge?.rougeL ?? "—"}</TableCell><TableCell>{r.processing_ms}</TableCell></TableRow>)}</TableBody></Table>
  );
}

export default function Research() {
  const [docs, setDocs] = useState([]);
  const [selected, setSelected] = useState([]);
  const [n, setN] = useState(8);
  const [ref, setRef] = useState("");
  const [busy, setBusy] = useState(false);
  const [exps, setExps] = useState([]);
  const [sum, setSum] = useState(null);
  const load = () => { api.get("/research/experiments").then((r) => setExps(r.data)); api.get("/research/summary").then((r) => setSum(r.data)); };
  useEffect(() => { api.get("/documents").then((r) => setDocs(r.data.filter((d) => d.status === "extracted"))); load(); }, []);
  const run = async () => {
    setBusy(true);
    try { await api.post("/research/experiments", { document_ids: selected, n_slides: n, reference_summary: ref || null, tune_weights: true }); toast.success("Experiment completed"); load(); }
    catch (e) { toast.error(errMsg(e)); } setBusy(false);
  };
  const chart = sum ? Object.entries(sum.methods).map(([m, v]) => ({ method: m.split(":")[0], coherence: v.intra_coherence, alignment: v.paragraph_boundary_alignment, coverage: v.keyword_coverage })) : [];
  const latest = exps[0];

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end gap-3"><div className="flex-1"><h1 className="text-3xl font-bold tracking-tight">Research lab</h1><p className="text-muted-foreground mt-1 text-sm max-w-2xl">Compare Baseline 1 (fixed word-count), Baseline 2 (topic segmentation) and the proposed hybrid S = αI + βR + γC segmentation on the same documents and slide budget. All numbers are computed from real runs.</p></div>
        <Button variant="outline" onClick={() => window.open(`${BACKEND_URL}/api/research/report.csv`, "_blank")} data-testid="export-research-csv"><Download className="w-4 h-4 mr-2" />Export CSV report</Button></div>
      <section className="rounded-2xl border bg-card p-6 grid lg:grid-cols-[1fr_320px] gap-6">
        <div><Label>Test documents</Label><div className="mt-2 max-h-56 overflow-auto space-y-1.5">{docs.map((d) => <label key={d.document_id} className="flex items-center gap-2 text-sm"><Checkbox checked={selected.includes(d.document_id)} onCheckedChange={(c) => setSelected(c ? [...selected, d.document_id] : selected.filter((x) => x !== d.document_id))} data-testid={`research-doc-${d.document_id}`} />{d.name}<span className="text-xs text-muted-foreground">({d.stats?.words} words)</span></label>)}{!docs.length && <p className="text-sm text-muted-foreground">Upload documents first via Create new.</p>}</div></div>
        <div className="space-y-3"><div><Label>Slide budget</Label><Input type="number" min={3} max={30} value={n} onChange={(e) => setN(Number(e.target.value))} data-testid="research-slide-budget" /></div><div><Label>Reference summary (ground truth, optional)</Label><Textarea rows={3} value={ref} onChange={(e) => setRef(e.target.value)} placeholder="If empty, the document abstract is used when present" data-testid="research-reference-input" /></div>
          <Button className="w-full rounded-xl" disabled={busy || !selected.length} onClick={run} data-testid="run-experiment-button">{busy ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <FlaskConical className="w-4 h-4 mr-2" />}Run experiment</Button></div>
      </section>
      {latest && <section className="space-y-4" data-testid="latest-experiment"><h2 className="font-semibold text-lg">Latest experiment · {latest.documents.join(", ")} · {fmtDate(latest.created_at)}</h2><div className="rounded-2xl border bg-card p-4 overflow-auto"><ResultTable e={latest} /></div>
        <div className="grid lg:grid-cols-2 gap-4"><div className="rounded-2xl border bg-card p-4 text-sm"><h3 className="font-semibold mb-2">Weight tuning (objective = 0.5·coherence + 0.3·alignment + 0.2·separation)</h3><Table className="text-xs"><TableHeader><TableRow><TableHead>α</TableHead><TableHead>β</TableHead><TableHead>γ</TableHead><TableHead>Objective</TableHead><TableHead>Coherence</TableHead></TableRow></TableHeader><TableBody>{latest.tuning.map((t, k) => <TableRow key={k} className={k === 0 ? "font-semibold bg-accent/50" : ""}><TableCell>{t.alpha}</TableCell><TableCell>{t.beta}</TableCell><TableCell>{t.gamma}</TableCell><TableCell>{t.objective}</TableCell><TableCell>{t.intra_coherence}</TableCell></TableRow>)}</TableBody></Table></div>
          <div className="rounded-2xl border bg-card p-4 text-sm space-y-1"><h3 className="font-semibold mb-2">Topic identification & notes</h3><p>Topics: {latest.topics.k} · silhouette {latest.topics.silhouette ?? "n/a"} · UMass coherence {latest.topics.coherence_umass ?? "n/a"}</p><p>Document: {latest.document_stats.sentences} sentences · {latest.document_stats.paragraphs} paragraphs · NLP time {latest.nlp_ms} ms</p><p>ROUGE reference: {latest.reference || "none available"}</p><p className="text-muted-foreground">{latest.bertscore_note}</p><p className="text-muted-foreground">CLIP image relevance is not installed; image relevance uses text-embedding similarity. Human evaluation should complement these metrics.</p></div></div></section>}
      {sum && <section className="grid lg:grid-cols-2 gap-4">
        <div className="rounded-2xl border bg-card p-4 h-80"><h3 className="font-semibold mb-2 text-sm">Average across {sum.experiments} experiment(s)</h3><ResponsiveContainer width="100%" height="88%"><BarChart data={chart}><XAxis dataKey="method" fontSize={11} /><YAxis domain={[0, 1]} fontSize={11} /><Tooltip /><Legend /><Bar dataKey="coherence" fill="#4F46E5" /><Bar dataKey="alignment" fill="#8B5CF6" /><Bar dataKey="coverage" fill="#22D3EE" /></BarChart></ResponsiveContainer></div>
        <div className="rounded-2xl border bg-card p-4 overflow-auto"><h3 className="font-semibold mb-2 text-sm">Generated presentations</h3><Table className="text-xs" data-testid="generated-metrics-table"><TableHeader><TableRow><TableHead>Title</TableHead><TableHead>Slides</TableHead><TableHead>Time (s)</TableHead><TableHead>Quality</TableHead><TableHead>Grounding</TableHead><TableHead>Image rel.</TableHead><TableHead>Overflow</TableHead><TableHead>Align. viol.</TableHead></TableRow></TableHeader><TableBody>{sum.generated.map((g, k) => <TableRow key={k}><TableCell className="max-w-[160px] truncate">{g.title}</TableCell><TableCell>{g.slides}</TableCell><TableCell>{g.processing_s}</TableCell><TableCell>{g.overall}</TableCell><TableCell>{g.grounding ?? "—"}</TableCell><TableCell>{g.image_relevance ?? "—"}</TableCell><TableCell>{g.overflow}</TableCell><TableCell>{g.alignment_violations}</TableCell></TableRow>)}</TableBody></Table></div>
      </section>}
      {exps.length > 1 && <section className="space-y-3"><h2 className="font-semibold">Earlier experiments</h2>{exps.slice(1, 6).map((e) => <div key={e.experiment_id} className="rounded-2xl border bg-card p-4 overflow-auto"><div className="text-sm font-medium mb-2">{e.documents.join(", ")} · {fmtDate(e.created_at)}</div><ResultTable e={e} /></div>)}</section>}
    </div>
  );
}
