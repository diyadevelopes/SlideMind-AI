import { useEffect, useState, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import { Plus, Search, MoreHorizontal, Copy, Trash2, Download, Pencil, Eye, Loader2, Presentation as PIcon, AlertTriangle } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger, DropdownMenuSeparator } from "@/components/ui/dropdown-menu";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import SlideRenderer from "@/components/SlideRenderer";
import { useAuth } from "@/context/AuthContext";
import { api, errMsg, fmtDate, downloadExport } from "@/lib/api";

const STATUS = { completed: "bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300", generating: "bg-indigo-100 text-indigo-700 dark:bg-indigo-900/40 dark:text-indigo-300", failed: "bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300", draft: "bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300" };

function Card({ p, onAction }) {
  const nav = useNavigate();
  const open = () => nav(p.status === "generating" && p.job_id ? `/progress/${p.job_id}` : `/review/${p.presentation_id}`);
  return (
    <div className="group rounded-2xl border bg-card overflow-hidden hover:-translate-y-1 hover:shadow-lg transition-[transform,box-shadow] fade-up" data-testid={`presentation-card-${p.presentation_id}`}>
      <button className="block w-full aspect-video bg-secondary relative overflow-hidden" onClick={open} data-testid={`open-presentation-${p.presentation_id}`}>
        {p.cover?.elements?.length ? <SlideRenderer slide={p.cover} theme={p.theme_data} width={420} /> : (
          <div className="absolute inset-0 grid place-items-center text-muted-foreground">{p.status === "generating" ? <Loader2 className="w-6 h-6 animate-spin" /> : p.status === "failed" ? <AlertTriangle className="w-6 h-6" /> : <PIcon className="w-6 h-6" />}</div>
        )}
      </button>
      <div className="p-4">
        <div className="flex items-start gap-2">
          <h3 className="font-semibold leading-snug line-clamp-2 flex-1" data-testid="presentation-card-title">{p.title}</h3>
          <DropdownMenu>
            <DropdownMenuTrigger asChild><Button variant="ghost" size="icon" className="-mr-2 -mt-1" data-testid={`card-menu-${p.presentation_id}`}><MoreHorizontal className="w-4 h-4" /></Button></DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem onClick={open} data-testid="card-open"><Eye className="w-4 h-4 mr-2" />Open</DropdownMenuItem>
              <DropdownMenuItem onClick={() => onAction("rename", p)} data-testid="card-rename"><Pencil className="w-4 h-4 mr-2" />Rename</DropdownMenuItem>
              <DropdownMenuItem onClick={() => onAction("duplicate", p)} data-testid="card-duplicate"><Copy className="w-4 h-4 mr-2" />Duplicate</DropdownMenuItem>
              <DropdownMenuItem disabled={!p.slide_count} onClick={() => onAction("download", p)} data-testid="card-download"><Download className="w-4 h-4 mr-2" />Download PPTX</DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem className="text-red-600" onClick={() => onAction("delete", p)} data-testid="card-delete"><Trash2 className="w-4 h-4 mr-2" />Delete</DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          <span className={`px-2 py-0.5 rounded-full font-medium capitalize ${STATUS[p.status] || STATUS.draft}`}>{p.status}</span>
          <span>{p.slide_count} slides</span><span>·</span><span title={`Created ${fmtDate(p.created_at)}`}>Edited {fmtDate(p.updated_at)}</span>
        </div>
      </div>
    </div>
  );
}

export default function Dashboard() {
  const { user } = useAuth();
  const nav = useNavigate();
  const [items, setItems] = useState(null);
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("all");
  const [sort, setSort] = useState("updated");
  const [dialog, setDialog] = useState(null);
  const [name, setName] = useState("");

  const load = useCallback(async () => {
    try {
      const { data } = await api.get("/presentations", { params: { q, sort, status: status === "all" ? "" : status } });
      setItems(data);
    } catch (e) { toast.error(errMsg(e)); setItems([]); }
  }, [q, sort, status]);
  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [load]);

  const onAction = async (kind, p) => {
    try {
      if (kind === "rename") { setName(p.title); setDialog({ kind, p }); }
      if (kind === "delete") setDialog({ kind, p });
      if (kind === "duplicate") { await api.post(`/presentations/${p.presentation_id}/duplicate`); toast.success("Duplicated"); load(); }
      if (kind === "download") { toast.info("Preparing PPTX…"); await downloadExport(p.presentation_id, "pptx"); }
    } catch (e) { toast.error(errMsg(e)); }
  };
  const confirm = async () => {
    try {
      if (dialog.kind === "rename") await api.put(`/presentations/${dialog.p.presentation_id}`, { title: name });
      if (dialog.kind === "delete") await api.delete(`/presentations/${dialog.p.presentation_id}`);
      toast.success(dialog.kind === "rename" ? "Renamed" : "Deleted");
      setDialog(null); load();
    } catch (e) { toast.error(errMsg(e)); }
  };

  return (
    <div>
      <div className="flex flex-wrap items-end gap-4 justify-between">
        <div>
          <p className="text-sm text-muted-foreground">Welcome back</p>
          <h1 className="text-3xl sm:text-4xl font-bold tracking-tight" data-testid="dashboard-welcome">{user?.name?.split(" ")[0]}, what are we presenting today?</h1>
        </div>
        <Button size="lg" className="rounded-xl h-11 hover:-translate-y-0.5 transition-transform" onClick={() => nav("/new")} data-testid="create-presentation-button"><Plus className="w-4 h-4 mr-1" />New presentation</Button>
      </div>
      <div className="mt-10 flex flex-wrap items-center gap-3">
        <Tabs value={status} onValueChange={setStatus}>
          <TabsList data-testid="dashboard-filter-tabs">
            <TabsTrigger value="all" data-testid="filter-all">All</TabsTrigger>
            <TabsTrigger value="completed" data-testid="filter-completed">Completed</TabsTrigger>
            <TabsTrigger value="draft" data-testid="filter-drafts">Drafts</TabsTrigger>
            <TabsTrigger value="generating" data-testid="filter-generating">In progress</TabsTrigger>
            <TabsTrigger value="failed" data-testid="filter-failed">Failed</TabsTrigger>
          </TabsList>
        </Tabs>
        <div className="relative ml-auto w-full sm:w-72">
          <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
          <Input className="pl-9 rounded-xl" placeholder="Search presentations" value={q} onChange={(e) => setQ(e.target.value)} data-testid="dashboard-search-input" />
        </div>
        <Select value={sort} onValueChange={setSort}>
          <SelectTrigger className="w-44 rounded-xl" data-testid="dashboard-sort-select"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value="updated">Last modified</SelectItem><SelectItem value="created">Date created</SelectItem><SelectItem value="title">Title A–Z</SelectItem></SelectContent>
        </Select>
      </div>
      <div className="mt-8 grid sm:grid-cols-2 xl:grid-cols-3 gap-6" data-testid="presentations-grid">
        {items === null && [0, 1, 2].map((i) => <Skeleton key={i} className="aspect-[4/3] rounded-2xl" />)}
        {items?.map((p) => <Card key={p.presentation_id} p={p} onAction={onAction} />)}
      </div>
      {items?.length === 0 && (
        <div className="mt-6 rounded-2xl border border-dashed p-16 text-center" data-testid="dashboard-empty-state">
          <PIcon className="w-8 h-8 mx-auto text-indigo-500" />
          <h3 className="mt-4 font-semibold text-lg">{q || status !== "all" ? "No presentations match" : "No presentations yet"}</h3>
          <p className="mt-2 text-sm text-muted-foreground">Upload a document and SlideMind will plan the slides for you.</p>
          <Button className="mt-6 rounded-xl" onClick={() => nav("/new")} data-testid="empty-create-button">Create your first presentation</Button>
        </div>
      )}
      <Dialog open={!!dialog} onOpenChange={(o) => !o && setDialog(null)}>
        <DialogContent>
          <DialogHeader><DialogTitle>{dialog?.kind === "rename" ? "Rename presentation" : "Delete presentation?"}</DialogTitle></DialogHeader>
          {dialog?.kind === "rename" ? <Input value={name} onChange={(e) => setName(e.target.value)} data-testid="rename-input" /> : <p className="text-sm text-muted-foreground">“{dialog?.p.title}” and its share links will be removed.</p>}
          <DialogFooter><Button variant="outline" onClick={() => setDialog(null)}>Cancel</Button><Button variant={dialog?.kind === "delete" ? "destructive" : "default"} onClick={confirm} data-testid="dialog-confirm-button">{dialog?.kind === "rename" ? "Save" : "Delete"}</Button></DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
