import { useEffect, useRef } from "react";
import { BrowserRouter, Routes, Route, Navigate, useLocation, useNavigate } from "react-router-dom";
import { Toaster } from "@/components/ui/sonner";
import { AuthProvider, useAuth } from "@/context/AuthContext";
import { api } from "@/lib/api";
import AppShell from "@/components/AppShell";
import Landing from "@/pages/Landing";
import Login from "@/pages/Login";
import Dashboard from "@/pages/Dashboard";
import NewPresentation from "@/pages/NewPresentation";
import Progress from "@/pages/Progress";
import Review from "@/pages/Review";
import Editor from "@/pages/Editor";
import Present from "@/pages/Present";
import SharedView from "@/pages/SharedView";
import Settings from "@/pages/Settings";
import Admin from "@/pages/Admin";
import Research from "@/pages/Research";
import { Loader2 } from "lucide-react";

const Spinner = () => (
  <div className="min-h-screen grid place-items-center" data-testid="auth-loading">
    <Loader2 className="w-6 h-6 animate-spin text-primary" />
  </div>
);

function AuthCallback() {
  const done = useRef(false);
  const navigate = useNavigate();
  const { setUser } = useAuth();
  useEffect(() => {
    if (done.current) return;
    done.current = true;
    const sid = new URLSearchParams(window.location.hash.slice(1)).get("session_id");
    api.post("/auth/session", { session_id: sid })
      .then(({ data }) => {
        setUser(data);
        window.history.replaceState(null, "", "/dashboard");
        navigate("/dashboard", { replace: true, state: { user: data } });
      })
      .catch(() => navigate("/login", { replace: true }));
  }, [navigate, setUser]);
  return <Spinner />;
}

function Protected({ children, admin }) {
  const { user, loading } = useAuth();
  const loc = useLocation();
  if (loading) return <Spinner />;
  if (!user) return <Navigate to="/login" replace state={{ from: loc.pathname }} />;
  if (admin && user.role !== "admin") return <Navigate to="/dashboard" replace />;
  return children;
}

const shell = (el, admin) => <Protected admin={admin}><AppShell>{el}</AppShell></Protected>;

function AppRouter() {
  const location = useLocation();
  if (location.hash?.includes("session_id=")) return <AuthCallback />;
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/login" element={<Login />} />
      <Route path="/s/:token" element={<SharedView />} />
      <Route path="/dashboard" element={shell(<Dashboard />)} />
      <Route path="/new" element={shell(<NewPresentation />)} />
      <Route path="/progress/:jobId" element={shell(<Progress />)} />
      <Route path="/review/:pid" element={shell(<Review />)} />
      <Route path="/editor/:pid" element={<Protected><Editor /></Protected>} />
      <Route path="/present/:pid" element={<Protected><Present /></Protected>} />
      <Route path="/settings" element={shell(<Settings />)} />
      <Route path="/research" element={shell(<Research />)} />
      <Route path="/admin" element={shell(<Admin />, true)} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AppRouter />
        <Toaster richColors position="top-right" />
      </AuthProvider>
    </BrowserRouter>
  );
}
