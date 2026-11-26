import { Link, NavLink, useNavigate } from "react-router-dom";
import { useState } from "react";
import { LayoutGrid, Plus, FlaskConical, Settings, Shield, LogOut, Moon, Sun, Menu, X } from "lucide-react";
import { useAuth, applyUiTheme } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";

export const Logo = ({ small }) => (
  <span className="flex items-center gap-2 font-extrabold tracking-tight" data-testid="app-logo">
    <span className="grid place-items-center w-8 h-8 rounded-xl bg-gradient-to-br from-violet-600 to-indigo-600 text-white text-sm shadow-md">S</span>
    {!small && <span className="text-lg">SlideMind<span className="text-indigo-600 dark:text-indigo-400"> AI</span></span>}
  </span>
);

const NAV = [
  { to: "/dashboard", label: "Presentations", icon: LayoutGrid, id: "nav-dashboard" },
  { to: "/new", label: "Create new", icon: Plus, id: "nav-new" },
  { to: "/research", label: "Research lab", icon: FlaskConical, id: "nav-research" },
  { to: "/settings", label: "Settings", icon: Settings, id: "nav-settings" },
];

export function ThemeSwitch() {
  const [dark, setDark] = useState(document.documentElement.classList.contains("dark"));
  return (
    <Button variant="ghost" size="icon" data-testid="ui-theme-toggle" aria-label="Toggle dark mode"
      onClick={() => { applyUiTheme(dark ? "light" : "dark"); setDark(!dark); }}>
      {dark ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
    </Button>
  );
}

function SideNav({ onNav }) {
  const { user, logout } = useAuth();
  const nav = useNavigate();
  const items = user?.role === "admin" ? [...NAV, { to: "/admin", label: "Admin", icon: Shield, id: "nav-admin" }] : NAV;
  return (
    <div className="flex flex-col h-full p-5 gap-1">
      <Link to="/dashboard" className="mb-8 px-2" onClick={onNav}><Logo /></Link>
      {items.map(({ to, label, icon: Icon, id }) => (
        <NavLink key={to} to={to} onClick={onNav} data-testid={id}
          className={({ isActive }) => `flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-colors ${isActive ? "bg-accent text-accent-foreground" : "text-muted-foreground hover:bg-secondary hover:text-foreground"}`}>
          <Icon className="w-4 h-4" /> {label}
        </NavLink>
      ))}
      <div className="mt-auto flex items-center gap-3 p-3 rounded-2xl bg-secondary/60">
        {user?.picture ? <img src={user.picture} alt="" className="w-9 h-9 rounded-full" /> : <div className="w-9 h-9 rounded-full bg-indigo-200" />}
        <div className="min-w-0 flex-1">
          <div className="text-sm font-semibold truncate" data-testid="sidebar-user-name">{user?.name}</div>
          <div className="text-xs text-muted-foreground truncate">{user?.role === "admin" ? "Administrator" : user?.email}</div>
        </div>
        <Button variant="ghost" size="icon" data-testid="logout-button" aria-label="Log out" onClick={async () => { await logout(); nav("/"); }}>
          <LogOut className="w-4 h-4" />
        </Button>
      </div>
    </div>
  );
}

export default function AppShell({ children }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="min-h-screen flex bg-background">
      <aside className="hidden lg:block w-[252px] shrink-0 border-r bg-card/60 sticky top-0 h-screen">
        <SideNav />
      </aside>
      {open && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div className="absolute inset-0 bg-black/40" onClick={() => setOpen(false)} />
          <aside className="absolute left-0 top-0 h-full w-[260px] bg-card shadow-xl"><SideNav onNav={() => setOpen(false)} /></aside>
        </div>
      )}
      <div className="flex-1 min-w-0">
        <header className="sticky top-0 z-30 flex items-center justify-between gap-3 px-5 sm:px-8 h-16 border-b backdrop-blur-xl bg-background/75">
          <Button variant="ghost" size="icon" className="lg:hidden" onClick={() => setOpen(!open)} data-testid="mobile-menu-button">
            {open ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
          </Button>
          <div className="lg:hidden"><Logo small /></div>
          <div className="ml-auto flex items-center gap-2"><ThemeSwitch /></div>
        </header>
        <main className="px-5 sm:px-8 py-8 max-w-[1400px]">{children}</main>
      </div>
    </div>
  );
}
