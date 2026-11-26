import { useEffect, useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { ShieldCheck, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Logo, ThemeSwitch } from "@/components/AppShell";
import { useAuth, startGoogleLogin } from "@/context/AuthContext";
import { api, errMsg } from "@/lib/api";
import { toast } from "sonner";

export default function Login() {
  const { user, loading, setUser } = useAuth();
  const navigate = useNavigate();
  const [name, setName] = useState("Local Admin");
  const [email, setEmail] = useState("admin@localhost.dev");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => { document.title = "Sign in · SlideMind AI"; }, []);
  if (!loading && user) return <Navigate to="/dashboard" replace />;

  const handleLocalLogin = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const { data } = await api.post("/auth/local-login", { name, email });
      setUser(data);
      navigate("/dashboard", { replace: true });
    } catch (err) {
      toast.error(errMsg(err, "Local login failed"));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen grid lg:grid-cols-2">
      <div className="flex flex-col p-8 sm:p-12">
        <div className="flex items-center justify-between"><Logo /><ThemeSwitch /></div>
        <div className="my-auto max-w-sm w-full mx-auto fade-up">
          <h1 className="text-3xl font-bold tracking-tight">Welcome to SlideMind</h1>
          <p className="mt-3 text-muted-foreground">Sign in to upload documents and generate presentations. New accounts are created automatically.</p>
          <form onSubmit={handleLocalLogin} className="mt-8 space-y-3">
            <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Your name" required />
            <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Email address" required />
            <Button type="submit" size="lg" className="w-full h-12 rounded-xl gap-2 font-semibold" disabled={submitting} data-testid="local-login-button">
              <Sparkles className="w-4 h-4" />
              {submitting ? "Signing in..." : "Continue on Localhost"}
            </Button>
          </form>
          <div className="relative my-6 flex items-center justify-center text-xs uppercase text-muted-foreground">
            <span className="bg-background px-2">or</span>
          </div>
          <Button size="lg" variant="outline" className="w-full h-12 rounded-xl gap-3 font-semibold" onClick={startGoogleLogin} data-testid="google-login-button">
            <svg width="18" height="18" viewBox="0 0 48 48"><path fill="#FFC107" d="M43.6 20.5H42V20H24v8h11.3C33.7 32.7 29.2 36 24 36c-6.6 0-12-5.4-12-12s5.4-12 12-12c3 0 5.8 1.1 7.9 3l5.7-5.7C34 6.1 29.3 4 24 4 12.9 4 4 12.9 4 24s8.9 20 20 20 20-8.9 20-20c0-1.3-.1-2.4-.4-3.5z"/><path fill="#FF3D00" d="m6.3 14.7 6.6 4.8C14.7 15.1 19 12 24 12c3 0 5.8 1.1 7.9 3l5.7-5.7C34 6.1 29.3 4 24 4 16.3 4 9.7 8.3 6.3 14.7z"/><path fill="#4CAF50" d="M24 44c5.2 0 9.9-2 13.4-5.2l-6.2-5.2C29.2 35.1 26.7 36 24 36c-5.2 0-9.6-3.3-11.3-7.9l-6.5 5C9.5 39.6 16.2 44 24 44z"/><path fill="#1976D2" d="M43.6 20.5H42V20H24v8h11.3c-.8 2.2-2.2 4.2-4.1 5.6l6.2 5.2C37 39.2 44 34 44 24c0-1.3-.1-2.4-.4-3.5z"/></svg>
            Continue with Google
          </Button>
          <p className="mt-6 text-xs text-muted-foreground flex items-start gap-2"><ShieldCheck className="w-4 h-4 shrink-0" /> Sessions are stored in a secure http-only cookie for 7 days. Your documents are private to your account unless you share them.</p>
        </div>
      </div>
      <div className="hidden lg:flex relative overflow-hidden bg-indigo-950 text-white p-14 grain">
        <div className="absolute -bottom-32 -right-32 w-[520px] h-[520px] rounded-full bg-violet-600/40 blur-3xl" />
        <div className="relative mt-auto max-w-md">
          <div className="text-sm uppercase tracking-[0.2em] text-indigo-300">16-stage pipeline</div>
          <p className="mt-4 text-3xl font-bold leading-snug">Extraction → NLP analysis → segmentation → layout → generation → evaluation.</p>
          <p className="mt-4 text-indigo-200">Every stage is visible while it runs, so you always know what the system actually did.</p>
        </div>
      </div>
    </div>
  );
}
