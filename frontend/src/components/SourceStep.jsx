import { useEffect, useRef, useState } from "react";
import { UploadCloud, FileText, X, Loader2, Globe, Type, Mic, Youtube, CheckCircle2, AlertCircle, ChevronDown, Library } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Progress } from "@/components/ui/progress";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Checkbox } from "@/components/ui/checkbox";
import { api, errMsg } from "@/lib/api";

const ACCEPT = ".pdf,.docx,.pptx,.txt,.md";
const AUDIO_ACCEPT = ".mp3,.wav,.m4a,.mp4,.webm,.ogg,.flac,.srt,.vtt,.txt";
const MAX_MB = 25;

function DocRow({ d, onRemove, onPreview, open }) {
  const ok = d.status === "extracted";
  return (
    <div className="rounded-xl border bg-card" data-testid={`source-doc-${d.document_id || d.name}`}>
      <div className="flex items-center gap-3 p-3">
        {ok ? <CheckCircle2 className="w-5 h-5 text-emerald-500 shrink-0" /> : <AlertCircle className="w-5 h-5 text-amber-500 shrink-0" />}
        <div className="min-w-0 flex-1">
          <div className="font-medium truncate text-sm">{d.name}</div>
          <div className="text-xs text-muted-foreground" data-testid="source-doc-status">
            {ok ? `${d.stats?.words} words · ${d.stats?.headings} headings · ${d.stats?.tables} tables · ${d.stats?.references} references${d.source_url ? " · external web source" : ""}` : d.error || d.status}
          </div>
        </div>
        {ok && <Button variant="ghost" size="sm" onClick={onPreview} data-testid="source-doc-preview-button">Preview <ChevronDown className={`w-4 h-4 ml-1 transition-transform ${open ? "rotate-180" : ""}`} /></Button>}
        <Button variant="ghost" size="icon" onClick={onRemove} aria-label="Remove" data-testid="source-doc-remove-button"><X className="w-4 h-4" /></Button>
      </div>
      {open && <pre className="px-4 pb-4 text-xs whitespace-pre-wrap text-muted-foreground max-h-56 overflow-auto font-sans" data-testid="extracted-preview">{d.preview}…</pre>}
    </div>
  );
}

export default function SourceStep({ docs, setDocs }) {
  const [busy, setBusy] = useState(false);
  const [pct, setPct] = useState(0);
  const [drag, setDrag] = useState(false);
  const [text, setText] = useState({ title: "", text: "" });
  const [urls, setUrls] = useState("");
  const [ytUrls, setYtUrls] = useState("");
  const [audioTopic, setAudioTopic] = useState("");
  const [open, setOpen] = useState(null);
  const [library, setLibrary] = useState([]);
  const input = useRef();
  const audioInput = useRef();

  useEffect(() => { api.get("/documents").then(({ data }) => setLibrary(data.filter((d) => d.status === "extracted"))).catch(() => {}); }, []);
  const add = (list) => setDocs((cur) => [...cur, ...list.filter((d) => !d.document_id || !cur.some((c) => c.document_id === d.document_id))]);

  const upload = async (files) => {
    const arr = Array.from(files);
    const bad = arr.filter((f) => f.size > MAX_MB * 1024 * 1024);
    if (bad.length) toast.error(`${bad.map((f) => f.name).join(", ")} exceed ${MAX_MB} MB`);
    const good = arr.filter((f) => f.size <= MAX_MB * 1024 * 1024);
    if (!good.length) return;
    const fd = new FormData();
    good.forEach((f) => fd.append("files", f));
    setBusy(true); setPct(0);
    try {
      const { data } = await api.post("/documents/upload", fd, { onUploadProgress: (e) => setPct(Math.round((e.loaded / (e.total || 1)) * 100)) });
      add(data.documents);
      const failed = data.documents.filter((d) => d.status !== "extracted");
      failed.length ? toast.warning(`${failed.length} file(s) could not be used`) : toast.success("Text extracted");
    } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const pasteText = async () => {
    setBusy(true);
    try { const { data } = await api.post("/documents/text", { title: text.title || "Pasted text", text: text.text }); add([data]); setText({ title: "", text: "" }); toast.success("Text analysed"); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const importUrls = async () => {
    setBusy(true);
    try { const { data } = await api.post("/documents/url", { urls: urls.split(/\s+/).filter(Boolean) }); add(data.documents); setUrls(""); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const uploadAudio = async (files) => {
    const arr = Array.from(files);
    const bad = arr.filter((f) => f.size > MAX_MB * 1024 * 1024);
    if (bad.length) toast.error(`${bad.map((f) => f.name).join(", ")} exceed ${MAX_MB} MB`);
    const good = arr.filter((f) => f.size <= MAX_MB * 1024 * 1024);
    if (!good.length) return;
    const fd = new FormData();
    good.forEach((f) => fd.append("files", f));
    if (audioTopic.trim()) fd.append("topic", audioTopic.trim());
    setBusy(true); setPct(0);
    try {
      const { data } = await api.post("/documents/audio", fd, { onUploadProgress: (e) => setPct(Math.round((e.loaded / (e.total || 1)) * 100)) });
      add(data.documents);
      setAudioTopic("");
      const failed = data.documents.filter((d) => d.status !== "extracted");
      failed.length ? toast.warning(`${failed.length} audio file(s) could not be transcribed`) : toast.success("Audio transcript extracted");
    } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const importYoutube = async () => {
    setBusy(true);
    try {
      const { data } = await api.post("/documents/youtube", { urls: ytUrls.split(/\s+/).filter(Boolean) });
      add(data.documents);
      setYtUrls("");
      const failed = data.documents.filter((d) => d.status !== "extracted");
      failed.length ? toast.warning(`${failed.length} video URL(s) failed`) : toast.success("Video transcript imported");
    } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const remove = (d) => setDocs((cur) => cur.filter((c) => c !== d));

  return (
    <div className="grid lg:grid-cols-[1.3fr_1fr] gap-8">
      <Tabs defaultValue="files">
        <TabsList className="flex-wrap h-auto">
          <TabsTrigger value="files" data-testid="source-tab-files"><UploadCloud className="w-4 h-4 mr-1.5" />Files</TabsTrigger>
          <TabsTrigger value="text" data-testid="source-tab-text"><Type className="w-4 h-4 mr-1.5" />Paste text</TabsTrigger>
          <TabsTrigger value="url" data-testid="source-tab-url"><Globe className="w-4 h-4 mr-1.5" />Web research</TabsTrigger>
          <TabsTrigger value="library" data-testid="source-tab-library"><Library className="w-4 h-4 mr-1.5" />My documents</TabsTrigger>
          <TabsTrigger value="media" data-testid="source-tab-media"><Mic className="w-4 h-4 mr-1.5" />Audio / Video</TabsTrigger>
        </TabsList>
        <TabsContent value="files">
          <div onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)} onDrop={(e) => { e.preventDefault(); setDrag(false); upload(e.dataTransfer.files); }}
            className={`mt-4 rounded-2xl border-2 border-dashed p-12 text-center transition-colors ${drag ? "border-indigo-500 bg-accent" : "bg-card"}`} data-testid="upload-dropzone">
            <UploadCloud className="w-9 h-9 mx-auto text-indigo-500" />
            <p className="mt-4 font-semibold">Drag & drop documents here</p>
            <p className="text-sm text-muted-foreground mt-1">PDF, DOCX, PPTX, TXT · up to {MAX_MB} MB each · up to 10 files</p>
            <Button className="mt-6 rounded-xl" variant="outline" disabled={busy} onClick={() => input.current.click()} data-testid="browse-files-button">Browse files</Button>
            <input ref={input} type="file" multiple accept={ACCEPT} hidden onChange={(e) => { upload(e.target.files); e.target.value = ""; }} data-testid="file-input" />
            {busy && <div className="mt-6 max-w-xs mx-auto"><Progress value={pct} /><p className="text-xs mt-2 text-muted-foreground">{pct < 100 ? `Uploading ${pct}%` : "Extracting structure…"}</p></div>}
          </div>
        </TabsContent>
        <TabsContent value="text" className="mt-4 space-y-3">
          <Input placeholder="Title" value={text.title} onChange={(e) => setText({ ...text, title: e.target.value })} data-testid="paste-title-input" />
          <Textarea rows={12} placeholder="Paste notes, an article or a transcript (min 50 characters). Markdown headings (#) are recognised." value={text.text} onChange={(e) => setText({ ...text, text: e.target.value })} data-testid="paste-text-input" />
          <Button disabled={busy || text.text.trim().length < 50} onClick={pasteText} className="rounded-xl" data-testid="paste-text-submit">{busy && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}Analyse text</Button>
        </TabsContent>
        <TabsContent value="url" className="mt-4 space-y-3">
          <p className="text-sm text-muted-foreground">Add up to 5 public pages. Each is stored with its URL and retrieval date and labelled as an external source. Private/internal addresses are blocked.</p>
          <Textarea rows={5} placeholder={"https://en.wikipedia.org/wiki/Natural_language_processing"} value={urls} onChange={(e) => setUrls(e.target.value)} data-testid="url-input" />
          <Button disabled={busy || !urls.trim()} onClick={importUrls} className="rounded-xl" data-testid="url-import-button">{busy && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}Import pages</Button>
        </TabsContent>
        <TabsContent value="library" className="mt-4 space-y-2 max-h-96 overflow-auto">
          {library.length === 0 && <p className="text-sm text-muted-foreground">No previously extracted documents.</p>}
          {library.map((d) => (
            <label key={d.document_id} className="flex items-center gap-3 rounded-xl border p-3 cursor-pointer bg-card">
              <Checkbox checked={docs.some((x) => x.document_id === d.document_id)} onCheckedChange={(c) => (c ? add([d]) : setDocs((cur) => cur.filter((x) => x.document_id !== d.document_id)))} data-testid={`library-doc-${d.document_id}`} />
              <FileText className="w-4 h-4 text-indigo-500" /><span className="text-sm truncate">{d.name}</span><span className="ml-auto text-xs text-muted-foreground">{d.stats?.words} words</span>
            </label>
          ))}
        </TabsContent>
        <TabsContent value="media" className="mt-4 space-y-4">
          <div className="rounded-xl border p-5 bg-card space-y-3" data-testid="media-audio-upload">
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <Mic className="w-5 h-5 text-indigo-500 shrink-0" />
                <div>
                  <div className="font-medium text-sm">Audio / Video upload (speech-to-text)</div>
                  <div className="text-xs text-muted-foreground">Upload MP3, WAV, M4A, MP4, WEBM, OGG, FLAC, or subtitle (.SRT / .VTT) files up to {MAX_MB} MB.</div>
                </div>
              </div>
              <span className="text-xs rounded-full bg-emerald-500/10 text-emerald-600 font-medium px-2.5 py-0.5">Active</span>
            </div>
            <Input
              placeholder="Optional topic or context hint (e.g., Lecture on Neural Networks)"
              value={audioTopic}
              onChange={(e) => setAudioTopic(e.target.value)}
              data-testid="audio-topic-input"
            />
            <div className="flex items-center gap-3">
              <Button variant="outline" className="rounded-xl" disabled={busy} onClick={() => audioInput.current.click()} data-testid="browse-audio-button">
                {busy ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Mic className="w-4 h-4 mr-2" />}
                Select audio / video file
              </Button>
              <input ref={audioInput} type="file" multiple accept={AUDIO_ACCEPT} hidden onChange={(e) => { uploadAudio(e.target.files); e.target.value = ""; }} data-testid="audio-file-input" />
              {busy && pct > 0 && <span className="text-xs text-muted-foreground">{pct < 100 ? `Uploading ${pct}%` : "Transcribing…"}</span>}
            </div>
          </div>

          <div className="rounded-xl border p-5 bg-card space-y-3" data-testid="media-youtube-import">
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <Youtube className="w-5 h-5 text-red-500 shrink-0" />
                <div>
                  <div className="font-medium text-sm">YouTube & video transcript import</div>
                  <div className="text-xs text-muted-foreground">Paste 1–5 YouTube video URLs (watch, youtu.be, or shorts) to extract captions and structured notes.</div>
                </div>
              </div>
              <span className="text-xs rounded-full bg-emerald-500/10 text-emerald-600 font-medium px-2.5 py-0.5">Active</span>
            </div>
            <Textarea
              rows={3}
              placeholder="https://www.youtube.com/watch?v=..."
              value={ytUrls}
              onChange={(e) => setYtUrls(e.target.value)}
              data-testid="youtube-url-input"
            />
            <Button disabled={busy || !ytUrls.trim()} onClick={importYoutube} className="rounded-xl" data-testid="youtube-import-button">
              {busy && <Loader2 className="w-4 h-4 mr-2 animate-spin" />}Import video transcript
            </Button>
          </div>
        </TabsContent>
      </Tabs>
      <div>
        <h3 className="font-semibold">Selected sources <span className="text-muted-foreground font-normal">({docs.filter((d) => d.status === "extracted").length})</span></h3>
        <p className="text-xs text-muted-foreground mt-1">Multiple documents are merged by topic; overlaps are detected.</p>
        <div className="mt-4 space-y-2" data-testid="selected-sources-list">
          {docs.length === 0 && <div className="rounded-xl border border-dashed p-8 text-center text-sm text-muted-foreground">Nothing yet — add a file, text or URL.</div>}
          {docs.map((d, i) => <DocRow key={d.document_id || d.name + i} d={d} open={open === i} onPreview={() => setOpen(open === i ? null : i)} onRemove={() => remove(d)} />)}
        </div>
      </div>
    </div>
  );
}
