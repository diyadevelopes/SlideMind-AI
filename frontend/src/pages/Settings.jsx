import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { ShieldCheck, Trash2, LogOut } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle, AlertDialogTrigger } from "@/components/ui/alert-dialog";
import { useAuth, applyUiTheme } from "@/context/AuthContext";
import { AUDIENCES } from "@/components/ConfigStep";
import { api, errMsg, fmtDate } from "@/lib/api";

const Card = ({ title, children }) => <section className="rounded-2xl border bg-card p-6 space-y-4"><h2 className="font-semibold">{title}</h2>{children}</section>;

export default function Settings() {
  const { user, setUser, logout } = useAuth();
  const nav = useNavigate();
  const [name, setName] = useState(user.name);
  const [prefs, setPrefs] = useState({ language: "en", ui_theme: "light", default_theme: "modern_minimal", default_audience: "university", ...user.preferences });
  const [usage, setUsage] = useState(null);
  const [themes, setThemes] = useState([]);
  const [sessions, setSessions] = useState(null);
  useEffect(() => { api.get("/usage").then((r) => setUsage(r.data)); api.get("/themes").then((r) => setThemes(r.data)); api.get("/auth/sessions").then((r) => setSessions(r.data)); }, []);
  const save = async () => {
    try { const { data } = await api.patch("/auth/profile", { name, preferences: prefs }); setUser(data); applyUiTheme(prefs.ui_theme); toast.success("Settings saved"); } catch (e) { toast.error(errMsg(e)); }
  };
  const sel = (k, opts, id) => <Select value={prefs[k]} onValueChange={(v) => setPrefs({ ...prefs, [k]: v })}><SelectTrigger data-testid={id}><SelectValue /></SelectTrigger><SelectContent>{opts.map(([v, l]) => <SelectItem key={v} value={v}>{l}</SelectItem>)}</SelectContent></Select>;

  return (
    <div className="max-w-3xl space-y-6">
      <h1 className="text-3xl font-bold tracking-tight">Profile & settings</h1>
      <Card title="Profile">
        <div className="flex items-center gap-4">{user.picture && <img src={user.picture} alt="" className="w-14 h-14 rounded-full" />}<div><div className="font-semibold">{user.email}</div><div className="text-xs text-muted-foreground">Google account · role: {user.role} · joined {fmtDate(user.created_at)}</div></div></div>
        <div><Label>Display name</Label><Input value={name} onChange={(e) => setName(e.target.value)} data-testid="profile-name-input" /></div>
      </Card>
      <Card title="Preferences">
        <div className="grid sm:grid-cols-2 gap-4">
          <div><Label>Default language</Label>{sel("language", [["en", "English"], ["hi", "Hindi"], ["es", "Spanish"], ["fr", "French"], ["de", "German"]], "pref-language-select")}</div>
          <div><Label>Interface theme</Label>{sel("ui_theme", [["light", "Light"], ["dark", "Dark"]], "pref-ui-theme-select")}</div>
          <div><Label>Default presentation theme</Label>{sel("default_theme", themes.map((t) => [t.key, t.name]), "pref-default-theme-select")}</div>
          <div><Label>Default audience</Label>{sel("default_audience", AUDIENCES.filter(([v]) => v !== "custom"), "pref-audience-select")}</div>
        </div>
        <Button onClick={save} className="rounded-xl" data-testid="save-settings-button">Save settings</Button>
      </Card>
      <Card title="Usage overview">
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3" data-testid="usage-overview">{usage && Object.entries(usage).map(([k, v]) => <div key={k} className="rounded-xl bg-secondary/60 p-3"><div className="text-2xl font-bold">{v}</div><div className="text-xs text-muted-foreground capitalize">{k}</div></div>)}</div>
        <Button variant="outline" onClick={() => nav("/dashboard")} data-testid="saved-projects-button">Open saved projects</Button>
      </Card>
      <Card title="Account security">
        <p className="text-sm text-muted-foreground flex gap-2"><ShieldCheck className="w-4 h-4 shrink-0 mt-0.5" />Sign-in is handled by Google — SlideMind never stores a password. Manage your password and 2-step verification in your Google account.</p>
        <p className="text-sm">Active sessions: <b data-testid="active-sessions-count">{sessions?.count ?? "…"}</b></p>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={async () => { await api.post("/auth/logout-all"); await logout(); nav("/login"); }} data-testid="logout-all-button"><LogOut className="w-4 h-4 mr-2" />Sign out everywhere</Button>
          <AlertDialog>
            <AlertDialogTrigger asChild><Button variant="destructive" data-testid="delete-data-button"><Trash2 className="w-4 h-4 mr-2" />Delete my documents & presentations</Button></AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader><AlertDialogTitle>Delete all your data?</AlertDialogTitle><AlertDialogDescription>All documents, presentations, share links and media will be removed from your account. This cannot be undone.</AlertDialogDescription></AlertDialogHeader>
              <AlertDialogFooter><AlertDialogCancel>Cancel</AlertDialogCancel><AlertDialogAction onClick={async () => { await api.delete("/account/data"); toast.success("Your data was deleted"); nav("/dashboard"); }} data-testid="confirm-delete-data">Delete</AlertDialogAction></AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        </div>
      </Card>
    </div>
  );
}
