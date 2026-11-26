import { useEffect, useState } from "react";
import { Loader2, RefreshCw, Download, Share2, Copy, RotateCcw, MessageSquare, Check, GitCompare } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { api, errMsg, fmtDate, downloadExport } from "@/lib/api";

const Score = ({ label, v, hint }) => (
  <div className="rounded-xl border p-3" title={hint}>
    <div className="text-xs text-muted-foreground capitalize">{label.replace(/_/g, " ")}</div>
    <div className="mt-1 text-xl font-bold">{v ?? "n/a"}</div>
    {v != null && <div className="mt-2 h-1.5 rounded bg-secondary"><div className="h-full rounded bg-indigo-500" style={{ width: `${v}%` }} /></div>}
  </div>
);

export function SourcesPanel({ slide, docs }) {
  if (!slide) return null;
  const name = (id) => docs?.find((d) => d.document_id === id)?.name || id;
  return (
    <div className="space-y-3" data-testid="sources-panel">
      {slide.ai?.rewritten && <p className="text-xs rounded-lg bg-accent text-accent-foreground p-2">Wording refined by AI from the source sentences below.{slide.ai?.supplementary?.length ? ` ${slide.ai.supplementary.length} bullet(s) contain supplementary AI explanation.` : ""}</p>}
      {(slide.sources || []).filter((s) => s.text).map((s, i) => (
        <blockquote key={i} className="rounded-xl border-l-4 border-indigo-500 bg-secondary/50 p-3 text-sm">
          <p className="leading-relaxed">“{s.text}”</p>
          <footer className="mt-2 text-xs text-muted-foreground">{name(s.document_id)}{s.page ? ` · page ${s.page}` : ""}{s.heading ? ` · ${s.heading}` : ""}</footer>
        </blockquote>
      ))}
      {!(slide.sources || []).some((s) => s.text) && <p className="text-sm text-muted-foreground">This slide is structural (title / agenda / conclusion / references) or was created manually.</p>}
    </div>
  );
}

export function AnalysisPanel({ pid }) {
  const [a, setA] = useState(null);
  useEffect(() => { api.get(`/presentations/${pid}/analysis`).then(({ data }) => setA(data)); }, [pid]);
  if (!a) return <Loader2 className="w-5 h-5 animate-spin" />;
  if (!a.keywords) return <p className="text-sm text-muted-foreground">No NLP analysis stored for this presentation.</p>;
  return (
    <div className="space-y-6 text-sm" data-testid="analysis-panel">
      <div><h4 className="font-semibold mb-2">Summary ({a.summary?.method})</h4>{a.summary?.abstractive && <p className="leading-relaxed mb-2">{a.summary.abstractive}</p>}<details><summary className="cursor-pointer text-muted-foreground">Extractive (TextRank) sentences</summary><ul className="list-disc pl-5 mt-2 space-y-1">{a.summary?.extractive?.map((s, i) => <li key={i}>{s}</li>)}</ul></details></div>
      <div><h4 className="font-semibold mb-2">Keywords (TF-IDF)</h4><div className="flex flex-wrap gap-1.5">{a.keywords.map((k) => <span key={k.term} className="rounded-full bg-accent text-accent-foreground px-2.5 py-1 text-xs" style={{ opacity: 0.5 + k.score / 2 }}>{k.term}</span>)}</div></div>
      <div><h4 className="font-semibold mb-2">Topics (K-Means · silhouette {a.topics?.silhouette ?? "n/a"} · UMass {a.topics?.coherence ?? "n/a"})</h4>{a.topics?.topics?.map((t) => <div key={t.id} className="mb-1.5"><b>{t.label}</b> <span className="text-muted-foreground">({t.size} sentences) — {t.terms?.join(", ")}</span></div>)}</div>
      <div><h4 className="font-semibold mb-2">Entities (spaCy NER)</h4>{Object.entries(a.entities || {}).map(([g, list]) => <div key={g} className="mb-1.5"><b className="capitalize">{g}:</b> <span className="text-muted-foreground">{list.slice(0, 8).map((e) => e.text).join(", ")}</span></div>)}</div>
      <div><h4 className="font-semibold mb-2">Semantic relationships</h4><ul className="space-y-1">{a.relationships?.edges?.slice(0, 10).map((e, i) => <li key={i}>{e.source} <span className="text-muted-foreground">↔ ({e.weight})</span> {e.target}</li>)}{a.svo?.slice(0, 6).map((r, i) => <li key={`s${i}`} className="text-muted-foreground">{r.source} → <i>{r.relation}</i> → {r.target}</li>)}</ul></div>
      <div><h4 className="font-semibold mb-2">Segmentation & redundancy</h4><p className="text-muted-foreground">Intra-slide coherence {a.segmentation?.intra_coherence} · boundary alignment {a.segmentation?.paragraph_boundary_alignment} · near-duplicate pairs {a.redundancy?.near_duplicate_pairs} · cross-document overlaps {a.redundancy?.cross_document_overlaps?.length}</p></div>
    </div>
  );
}

export function QualityPanel({ pid, onJump }) {
  const [ev, setEv] = useState(null);
  const [busy, setBusy] = useState(false);
  const [versions, setVersions] = useState([]);
  const [cmp, setCmp] = useState(null);
  const [sim, setSim] = useState(null);
  const load = async () => { const { data } = await api.get(`/presentations/${pid}/evaluations`); setEv(data[0] || null); api.get(`/presentations/${pid}/versions`).then((r) => setVersions(r.data)); };
  useEffect(() => { load(); }, [pid]); // eslint-disable-line
  const run = async () => { setBusy(true); try { const { data } = await api.post(`/presentations/${pid}/evaluate`, {}); setEv(data); } catch (e) { toast.error(errMsg(e)); } setBusy(false); };
  const compare = async (vid) => { try { const { data } = await api.get(`/presentations/${pid}/compare`, { params: { a: vid, b: "current" } }); setCmp(data); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <div className="space-y-5 text-sm" data-testid="quality-panel">
      <div className="flex items-center gap-3">
        <div className="text-4xl font-extrabold text-indigo-600 dark:text-indigo-400" data-testid="quality-overall-score">{ev?.overall ?? "—"}</div>
        <div className="text-xs text-muted-foreground flex-1">Overall heuristic score / 100<br />{ev && fmtDate(ev.created_at)}</div>
        <Button size="sm" variant="outline" onClick={run} disabled={busy} data-testid="re-evaluate-button">{busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <RefreshCw className="w-4 h-4" />}<span className="ml-1.5">Re-evaluate</span></Button>
      </div>
      {ev && <>
        <div className="grid grid-cols-2 gap-2">{Object.entries(ev.scores).map(([k, v]) => <Score key={k} label={k} v={v} hint={ev.criteria?.[k]} />)}</div>
        {ev.suggestions?.length > 0 && <div><h4 className="font-semibold mb-2">Improvement suggestions</h4><ul className="list-disc pl-5 space-y-1">{ev.suggestions.map((s, i) => <li key={i}>{s}</li>)}</ul></div>}
        {ev.slide_warnings?.length > 0 && <div><h4 className="font-semibold mb-2">Slide warnings</h4>{ev.slide_warnings.map((w) => <button key={w.slide_index} onClick={() => onJump?.(w.slide_index)} className="block text-left w-full rounded-lg hover:bg-secondary p-2"><b>Slide {w.slide_index + 1}:</b> {w.warnings.map((x) => x.message).join("; ")}</button>)}</div>}
        {ev.summary_rouge?.rouge1 != null && <p className="text-muted-foreground">Summary vs abstract — ROUGE-1 {ev.summary_rouge.rouge1}, ROUGE-2 {ev.summary_rouge.rouge2}, ROUGE-L {ev.summary_rouge.rougeL}</p>}
        <p className="text-xs text-muted-foreground italic">{ev.disclaimer}</p>
      </>}
      <div className="border-t pt-4">
        <h4 className="font-semibold mb-2 flex items-center gap-2"><GitCompare className="w-4 h-4" />Compare with a previous version</h4>
        <Select onValueChange={compare}><SelectTrigger data-testid="compare-version-select"><SelectValue placeholder="Choose version" /></SelectTrigger><SelectContent>{versions.map((v) => <SelectItem key={v.version_id} value={v.version_id}>{v.label} · {fmtDate(v.created_at)}</SelectItem>)}</SelectContent></Select>
        {cmp && <table className="w-full mt-3 text-xs" data-testid="compare-table"><thead><tr className="text-muted-foreground"><th className="text-left">Metric</th><th>{cmp.a.label}</th><th>Current</th><th>Δ</th></tr></thead><tbody>{[["overall", cmp.overall], ...Object.entries(cmp.categories)].map(([k, v]) => <tr key={k} className="border-t"><td className="py-1 capitalize">{k.replace(/_/g, " ")}</td><td className="text-center">{v.a ?? "—"}</td><td className="text-center">{v.b ?? "—"}</td><td className={`text-center font-semibold ${v.delta > 0 ? "text-emerald-600" : v.delta < 0 ? "text-red-600" : ""}`}>{v.delta ?? "—"}</td></tr>)}</tbody></table>}
      </div>
      <div className="border-t pt-4">
        <Button size="sm" variant="outline" onClick={async () => setSim((await api.get(`/presentations/${pid}/similarity`)).data)} data-testid="similarity-check-button">Check similarity with sources</Button>
        {sim && <div className="mt-3 text-xs space-y-1" data-testid="similarity-report"><p className="text-muted-foreground">{sim.scope}</p><p>Average verbatim 5-gram overlap: <b>{Math.round(sim.average_overlap * 100)}%</b> · {sim.flagged.length} slide(s) above 60%</p></div>}
      </div>
    </div>
  );
}

export function StudyPanel({ pid }) {
  const [data, setData] = useState({});
  const [busy, setBusy] = useState(null);
  const [flip, setFlip] = useState({});
  const [ans, setAns] = useState({});
  const gen = async (kind) => { setBusy(kind); try { const { data: d } = await api.post(`/presentations/${pid}/study/${kind}`); setData((x) => ({ ...x, [kind]: d })); } catch (e) { toast.error(errMsg(e)); } setBusy(null); };
  return (
    <div className="space-y-4 text-sm" data-testid="study-panel">
      <div className="flex gap-2"><Button size="sm" onClick={() => gen("quiz")} disabled={!!busy} data-testid="generate-quiz-button">{busy === "quiz" && <Loader2 className="w-4 h-4 mr-1 animate-spin" />}Generate quiz</Button><Button size="sm" variant="outline" onClick={() => gen("flashcards")} disabled={!!busy} data-testid="generate-flashcards-button">{busy === "flashcards" && <Loader2 className="w-4 h-4 mr-1 animate-spin" />}Flashcards</Button></div>
      {data.quiz && <div className="space-y-3" data-testid="quiz-list"><p className="text-xs text-muted-foreground">{data.quiz.method}</p>{data.quiz.items.map((q, i) => (
        <div key={i} className="rounded-xl border p-3"><p className="font-medium">{i + 1}. {q.question}</p><div className="mt-2 grid gap-1">{q.options?.map((o, j) => <button key={j} onClick={() => setAns({ ...ans, [i]: j })} className={`text-left rounded-lg px-2 py-1 border ${ans[i] === j ? (j === q.answer ? "bg-emerald-100 border-emerald-400 dark:bg-emerald-900/40" : "bg-red-100 border-red-300 dark:bg-red-900/40") : "hover:bg-secondary"}`}>{o}</button>)}</div>{ans[i] != null && <p className="mt-2 text-xs text-muted-foreground">{q.explanation}</p>}</div>))}</div>}
      {data.flashcards && <div className="grid gap-2" data-testid="flashcards-list">{data.flashcards.items.map((c, i) => <button key={i} onClick={() => setFlip({ ...flip, [i]: !flip[i] })} className="rounded-xl border p-4 text-left min-h-20 bg-card hover:bg-secondary transition-colors">{flip[i] ? <b>{c.back}</b> : c.front}<div className="text-[10px] mt-2 text-muted-foreground">{flip[i] ? "answer" : "tap to flip"} · {c.slide}</div></button>)}</div>}
    </div>
  );
}

export function VersionsPanel({ pid, onRestored }) {
  const [items, setItems] = useState([]);
  const load = () => api.get(`/presentations/${pid}/versions`).then(({ data }) => setItems(data));
  useEffect(() => { load(); }, [pid]); // eslint-disable-line
  const restore = async (v) => { await api.post(`/presentations/${pid}/versions/${v}/restore`); toast.success("Version restored"); load(); onRestored?.(); };
  return (
    <ul className="space-y-2 text-sm" data-testid="versions-panel">
      {items.map((v) => <li key={v.version_id} className="flex items-center gap-3 rounded-xl border p-3"><div className="flex-1"><div className="font-medium">{v.label}</div><div className="text-xs text-muted-foreground">{fmtDate(v.created_at)} · {v.slide_count} slides</div></div><Button size="sm" variant="ghost" onClick={() => restore(v.version_id)} data-testid={`restore-version-${v.version_id}`}><RotateCcw className="w-4 h-4 mr-1" />Restore</Button></li>)}
      {!items.length && <p className="text-muted-foreground">No versions yet. Saving with a label creates one.</p>}
    </ul>
  );
}

export function CommentsPanel({ pid, slide, canEdit }) {
  const [items, setItems] = useState([]);
  const [text, setText] = useState("");
  const [kind, setKind] = useState("comment");
  const load = () => api.get(`/presentations/${pid}/comments`).then(({ data }) => setItems(data));
  useEffect(() => { load(); }, [pid]); // eslint-disable-line
  const add = async () => { await api.post(`/presentations/${pid}/comments`, { slide_id: slide.id, text, kind }); setText(""); load(); };
  const mine = items.filter((c) => c.slide_id === slide?.id);
  return (
    <div className="space-y-3 text-sm" data-testid="comments-panel">
      {mine.map((c) => <div key={c.comment_id} className={`rounded-xl border p-3 ${c.resolved ? "opacity-50" : ""}`}><div className="flex items-center gap-2 text-xs text-muted-foreground"><b className="text-foreground">{c.author}</b>{c.kind === "suggestion" && <span className="rounded bg-amber-100 text-amber-800 px-1.5">suggestion</span>}<span className="ml-auto">{fmtDate(c.created_at)}</span></div><p className="mt-1">{c.text}</p>{canEdit && !c.resolved && <button className="mt-1 text-xs text-indigo-600 flex items-center gap-1" onClick={async () => { await api.patch(`/presentations/${pid}/comments/${c.comment_id}`); load(); }}><Check className="w-3 h-3" />Resolve</button>}</div>)}
      <Textarea rows={2} placeholder="Comment on this slide…" value={text} onChange={(e) => setText(e.target.value)} data-testid="comment-input" />
      <div className="flex gap-2"><Select value={kind} onValueChange={setKind}><SelectTrigger className="w-36"><SelectValue /></SelectTrigger><SelectContent><SelectItem value="comment">Comment</SelectItem><SelectItem value="suggestion">Suggestion</SelectItem></SelectContent></Select><Button size="sm" disabled={!text.trim()} onClick={add} data-testid="add-comment-button"><MessageSquare className="w-4 h-4 mr-1" />Post</Button></div>
    </div>
  );
}

export function ExportMenu({ pid }) {
  const [busy, setBusy] = useState(null);
  const run = async (fmt) => { setBusy(fmt); try { const v = await downloadExport(pid, fmt); toast.success(`${fmt.toUpperCase()} exported (${v})`); } catch (e) { toast.error("Export failed"); } setBusy(null); };
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild><Button variant="outline" className="rounded-xl" data-testid="export-menu-button">{busy ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Download className="w-4 h-4 mr-2" />}{busy ? `Exporting ${busy.toUpperCase()}…` : "Export"}</Button></DropdownMenuTrigger>
      <DropdownMenuContent>
        <DropdownMenuItem onClick={() => run("pptx")} data-testid="export-pptx">Editable PowerPoint (.pptx)</DropdownMenuItem>
        <DropdownMenuItem onClick={() => run("pdf")} data-testid="export-pdf">PDF document</DropdownMenuItem>
        <DropdownMenuItem onClick={() => run("html")} data-testid="export-html">HTML slideshow</DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

export function ShareDialog({ pres, onChange }) {
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("view");
  const [busy, setBusy] = useState(false);
  const link = pres.share?.token ? `${window.location.origin}/s/${pres.share.token}` : null;
  const update = async (body) => { setBusy(true); try { const { data } = await api.post(`/presentations/${pres.presentation_id}/share`, body); onChange(data); if (body.invite_email) { toast.success(data.email_id ? "Invitation email sent" : "Access granted"); setEmail(""); } } catch (e) { toast.error(errMsg(e)); } setBusy(false); };
  return (
    <Dialog>
      <DialogTrigger asChild><Button variant="outline" className="rounded-xl" disabled={!pres.is_owner} data-testid="share-button"><Share2 className="w-4 h-4 mr-2" />Share</Button></DialogTrigger>
      <DialogContent>
        <DialogHeader><DialogTitle>Share “{pres.title}”</DialogTitle></DialogHeader>
        <div className="flex items-center justify-between rounded-xl border p-3"><div><div className="font-medium text-sm">Public view link</div><div className="text-xs text-muted-foreground">Anyone with the link can view (no editing). Viewing analytics are collected with notice.</div></div><Switch checked={!!pres.share?.public} onCheckedChange={(v) => update({ public: v })} data-testid="public-share-switch" /></div>
        {pres.share?.public && link && <div className="flex gap-2"><Input readOnly value={link} data-testid="share-link-input" /><Button variant="outline" onClick={() => { navigator.clipboard.writeText(link); toast.success("Link copied"); }} data-testid="copy-share-link"><Copy className="w-4 h-4" /></Button></div>}
        <div className="space-y-2"><div className="font-medium text-sm">Invite collaborators</div><div className="flex gap-2"><Input placeholder="name@example.com" value={email} onChange={(e) => setEmail(e.target.value)} data-testid="invite-email-input" /><Select value={role} onValueChange={setRole}><SelectTrigger className="w-28"><SelectValue /></SelectTrigger><SelectContent><SelectItem value="view">Can view</SelectItem><SelectItem value="edit">Can edit</SelectItem></SelectContent></Select><Button disabled={busy || !email} onClick={() => update({ invite_email: email, role })} data-testid="invite-button">Invite</Button></div></div>
        <ul className="text-sm space-y-1">{(pres.permissions || []).map((p) => <li key={p.email} className="flex items-center gap-2"><span className="flex-1">{p.email}</span><span className="text-xs text-muted-foreground">{p.role}</span><Button size="sm" variant="ghost" onClick={() => update({ remove_email: p.email })}>Remove</Button></li>)}</ul>
      </DialogContent>
    </Dialog>
  );
}
