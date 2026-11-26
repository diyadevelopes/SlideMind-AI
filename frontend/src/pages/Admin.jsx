import { useEffect, useState } from "react";
import { toast } from "sonner";
import { CheckCircle2, XCircle } from "lucide-react";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { api, errMsg, fmtDate } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";

const Stat = ({ l, v }) => <div className="rounded-2xl border bg-card p-5"><div className="text-xs text-muted-foreground">{l}</div><div className="text-3xl font-bold mt-1">{v ?? "—"}</div></div>;
const kb = (b) => (b > 1e6 ? `${(b / 1e6).toFixed(1)} MB` : `${Math.round((b || 0) / 1e3)} KB`);

export default function Admin() {
  const { user } = useAuth();
  const [s, setS] = useState(null);
  const [users, setUsers] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [jf, setJf] = useState("");
  const [cfg, setCfg] = useState(null);
  const loadUsers = () => api.get("/admin/users").then((r) => setUsers(r.data));
  useEffect(() => { api.get("/admin/stats").then((r) => setS(r.data)); loadUsers(); api.get("/admin/settings").then((r) => setCfg(r.data)); }, []);
  useEffect(() => { api.get("/admin/jobs", { params: { status: jf } }).then((r) => setJobs(r.data)); }, [jf]);
  const upd = async (uid, body) => { try { await api.patch(`/admin/users/${uid}`, body); loadUsers(); toast.success("User updated"); } catch (e) { toast.error(errMsg(e)); } };
  const toggleTheme = async (key, enabled) => {
    const disabled = cfg.themes.filter((t) => (t.key === key ? !enabled : !t.enabled)).map((t) => t.key);
    const { data } = await api.put("/admin/themes", { disabled });
    setCfg({ ...cfg, themes: cfg.themes.map((t) => ({ ...t, enabled: !data.disabled.includes(t.key) })) });
  };
  if (!s) return null;
  return (
    <div className="space-y-8">
      <h1 className="text-3xl font-bold tracking-tight">Admin</h1>
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4" data-testid="admin-stats">
        <Stat l="Users" v={s.users} /><Stat l="Presentations" v={s.presentations} /><Stat l="Documents" v={s.documents} /><Stat l="Failed jobs" v={s.jobs.failed} /><Stat l="Avg job time (s)" v={s.avg_job_seconds} />
      </div>
      <Tabs defaultValue="overview">
        <TabsList><TabsTrigger value="overview">Analytics</TabsTrigger><TabsTrigger value="users" data-testid="admin-tab-users">Users</TabsTrigger><TabsTrigger value="jobs" data-testid="admin-tab-jobs">Jobs</TabsTrigger><TabsTrigger value="providers" data-testid="admin-tab-providers">AI providers</TabsTrigger><TabsTrigger value="themes" data-testid="admin-tab-themes">Themes</TabsTrigger><TabsTrigger value="system">Storage & system</TabsTrigger></TabsList>
        <TabsContent value="overview" className="rounded-2xl border bg-card p-6 h-80">
          <h3 className="font-semibold mb-4">Generation jobs per day</h3>
          <ResponsiveContainer width="100%" height="85%"><BarChart data={s.jobs_by_day}><XAxis dataKey="day" fontSize={12} /><YAxis allowDecimals={false} fontSize={12} /><Tooltip /><Bar dataKey="jobs" fill="#4F46E5" radius={[6, 6, 0, 0]} /></BarChart></ResponsiveContainer>
        </TabsContent>
        <TabsContent value="users">
          <Table data-testid="admin-users-table"><TableHeader><TableRow><TableHead>User</TableHead><TableHead>Role</TableHead><TableHead>Presentations</TableHead><TableHead>Joined</TableHead><TableHead>Status</TableHead></TableRow></TableHeader>
            <TableBody>{users.map((u) => (
              <TableRow key={u.user_id}><TableCell><div className="font-medium">{u.name}</div><div className="text-xs text-muted-foreground">{u.email}</div></TableCell>
                <TableCell><Button size="sm" variant="outline" disabled={u.user_id === user.user_id} onClick={() => upd(u.user_id, { role: u.role === "admin" ? "user" : "admin" })} data-testid={`toggle-role-${u.user_id}`}>{u.role}</Button></TableCell>
                <TableCell>{u.presentations}</TableCell><TableCell>{fmtDate(u.created_at)}</TableCell>
                <TableCell><Switch checked={!u.disabled} disabled={u.user_id === user.user_id} onCheckedChange={(v) => upd(u.user_id, { disabled: !v })} data-testid={`toggle-active-${u.user_id}`} /></TableCell></TableRow>
            ))}</TableBody></Table>
        </TabsContent>
        <TabsContent value="jobs" className="space-y-3">
          <div className="flex gap-2">{["", "running", "completed", "failed", "cancelled"].map((f) => <Button key={f} size="sm" variant={jf === f ? "default" : "outline"} onClick={() => setJf(f)} data-testid={`jobs-filter-${f || "all"}`}>{f || "all"}</Button>)}</div>
          <Table><TableHeader><TableRow><TableHead>Job</TableHead><TableHead>User</TableHead><TableHead>Status</TableHead><TableHead>Progress</TableHead><TableHead>Duration</TableHead><TableHead>Error</TableHead></TableRow></TableHeader>
            <TableBody>{jobs.map((j) => <TableRow key={j.job_id}><TableCell className="font-mono text-xs">{j.job_id}<div className="text-muted-foreground">{fmtDate(j.created_at)}</div></TableCell><TableCell className="text-xs">{j.user_email}</TableCell><TableCell>{j.status}</TableCell><TableCell>{j.progress}%</TableCell><TableCell>{j.total_ms ? `${(j.total_ms / 1000).toFixed(1)} s` : "—"}</TableCell><TableCell className="text-xs text-red-600 max-w-xs">{j.failed_stage && `[${j.failed_stage}] `}{j.error}</TableCell></TableRow>)}</TableBody></Table>
        </TabsContent>
        <TabsContent value="providers" className="grid sm:grid-cols-2 gap-3" data-testid="provider-status">
          {Object.entries(s.providers).map(([k, v]) => <div key={k} className="rounded-xl border bg-card p-4 flex gap-3">{v.configured ? <CheckCircle2 className="w-5 h-5 text-emerald-500" /> : <XCircle className="w-5 h-5 text-muted-foreground" />}<div><div className="font-medium capitalize">{k.replace(/_/g, " ")}</div><div className="text-xs text-muted-foreground">{v.provider ? `${v.provider} · ${v.model}` : v.note}</div></div></div>)}
        </TabsContent>
        <TabsContent value="themes" className="grid sm:grid-cols-2 gap-2">
          {cfg?.themes.map((t) => <label key={t.key} className="rounded-xl border bg-card p-3 flex items-center justify-between text-sm">{t.name}<Switch checked={t.enabled} disabled={t.key === "modern_minimal"} onCheckedChange={(v) => toggleTheme(t.key, v)} data-testid={`theme-toggle-${t.key}`} /></label>)}
        </TabsContent>
        <TabsContent value="system" className="space-y-4">
          <div className="grid sm:grid-cols-3 gap-3">{s.storage.map((x) => <Stat key={x.origin} l={`${x.origin} (${x.count})`} v={kb(x.bytes)} />)}<Stat l="Uploaded documents" v={kb(s.document_bytes)} /></div>
          <div className="rounded-xl border bg-card p-4 text-sm space-y-1"><div>Max upload size: <b>{cfg?.max_upload_mb} MB</b></div><div>Rate limits: {cfg?.rate_limits.generation_per_min} generations/min, {cfg?.rate_limits.ai_edits_per_min} AI edits/min per user</div><div>Exports: {s.exports}</div></div>
        </TabsContent>
      </Tabs>
    </div>
  );
}
