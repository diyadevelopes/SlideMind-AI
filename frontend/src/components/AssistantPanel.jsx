import { useState } from "react";
import { Send, Loader2, Check, X, Wand2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import SlideRenderer from "@/components/SlideRenderer";
import { api, errMsg } from "@/lib/api";

const QUICK = ["Make this slide more professional", "Reduce the content by 40%", "Add more technical details", "Make the language simpler", "Convert this into a flowchart", "Make it suitable for university students", "Generate a better title", "Add a relevant image", "Create a conclusion slide", "Improve the presentation flow"];

export default function AssistantPanel({ pid, slides, idx, theme, onApply }) {
  const [msgs, setMsgs] = useState([]);
  const [cmd, setCmd] = useState("");
  const [busy, setBusy] = useState(false);

  const send = async (command) => {
    if (!command.trim()) return;
    setMsgs((m) => [...m, { role: "user", text: command }]);
    setCmd(""); setBusy(true);
    try {
      const { data } = await api.post(`/presentations/${pid}/assistant`, { slide_index: idx, command, slides });
      setMsgs((m) => [...m, { role: "ai", data, status: "pending" }]);
    } catch (e) { setMsgs((m) => [...m, { role: "error", text: errMsg(e) }]); }
    setBusy(false);
  };
  const decide = (k, ok) => {
    const m = msgs[k];
    if (ok) { onApply(m.data); toast.success("Change applied"); }
    setMsgs((all) => all.map((x, j) => (j === k ? { ...x, status: ok ? "accepted" : "rejected" } : x)));
  };

  return (
    <div className="flex flex-col h-full" data-testid="ai-assistant-panel">
      <div className="p-4 border-b"><h3 className="font-semibold flex items-center gap-2"><Wand2 className="w-4 h-4 text-indigo-500" />AI assistant</h3><p className="text-xs text-muted-foreground mt-1">Working on slide {idx + 1}. Preview every change before accepting.</p></div>
      <div className="flex-1 overflow-auto p-4 space-y-3">
        {msgs.length === 0 && <div className="flex flex-wrap gap-1.5">{QUICK.map((q) => <button key={q} onClick={() => send(q)} className="text-xs rounded-full border px-2.5 py-1 hover:bg-secondary transition-colors" data-testid="assistant-quick-command">{q}</button>)}</div>}
        {msgs.map((m, k) => m.role === "user" ? <div key={k} className="ml-8 rounded-2xl rounded-br-sm bg-indigo-600 text-white text-sm p-3">{m.text}</div>
          : m.role === "error" ? <div key={k} className="rounded-xl bg-red-50 dark:bg-red-950/30 text-red-700 dark:text-red-300 text-sm p-3" data-testid="assistant-error">{m.text}</div>
          : (
            <div key={k} className="rounded-2xl border bg-card p-3 space-y-2 text-sm" data-testid="assistant-response">
              <p>{m.data.explanation || m.data.action}</p>
              {m.data.slide && <SlideRenderer slide={m.data.slide} theme={theme} width={300} />}
              {m.data.order && <ol className="list-decimal pl-5 text-xs">{m.data.titles.map((t, j) => <li key={j}>{t}</li>)}</ol>}
              {m.status === "pending" ? (
                <div className="flex gap-2"><Button size="sm" onClick={() => decide(k, true)} data-testid="assistant-accept-button"><Check className="w-4 h-4 mr-1" />Accept</Button><Button size="sm" variant="outline" onClick={() => decide(k, false)} data-testid="assistant-reject-button"><X className="w-4 h-4 mr-1" />Reject</Button></div>
              ) : <p className="text-xs text-muted-foreground capitalize">{m.status}</p>}
            </div>
          ))}
        {busy && <div className="flex items-center gap-2 text-sm text-muted-foreground"><Loader2 className="w-4 h-4 animate-spin" />Thinking…</div>}
      </div>
      <div className="p-3 border-t flex gap-2">
        <Textarea rows={2} value={cmd} onChange={(e) => setCmd(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(cmd); } }} placeholder="e.g. Make the language simpler" data-testid="assistant-input" />
        <Button size="icon" disabled={busy || !cmd.trim()} onClick={() => send(cmd)} data-testid="assistant-send-button"><Send className="w-4 h-4" /></Button>
      </div>
    </div>
  );
}
