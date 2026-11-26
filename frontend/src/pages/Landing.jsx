import { useNavigate } from "react-router-dom";
import { ArrowRight, FileText, Brain, Layers, Image as ImageIcon, LayoutTemplate, ShieldCheck, Sparkles, FileType, Globe, Presentation, BarChart3, Quote } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Accordion, AccordionContent, AccordionItem, AccordionTrigger } from "@/components/ui/accordion";
import { Logo, ThemeSwitch } from "@/components/AppShell";
import SlideRenderer from "@/components/SlideRenderer";
import { useAuth } from "@/context/AuthContext";

const T = { bg: "#FFFFFF", heading: "#1E1B4B", body: "#3F3F5A", accent: "#6D28D9", surface: "#EEF0FB" };
const demoSlide = {
  id: "demo", elements: [
    { id: "a", type: "text", role: "title", x: 64, y: 48, w: 1152, h: 84, z: 3, content: "How Transformers Changed NLP", style: { fontSize: 42, bold: true, color: T.heading, fontFamily: "Plus Jakarta Sans" } },
    { id: "b", type: "shape", x: 64, y: 136, w: 96, h: 6, style: { fill: T.accent } },
    { id: "c", type: "text", role: "body", x: 64, y: 180, w: 560, h: 220, content: "Self-attention captures long-range context\nParallel training on large corpora\nPretrain once, fine-tune for many tasks", style: { fontSize: 24, color: T.body, list: true, fontFamily: "Plus Jakarta Sans" } },
    { id: "d", type: "chart", x: 680, y: 170, w: 536, h: 300, chartType: "bar", data: [{ label: "RNN", value: 71 }, { label: "LSTM", value: 78 }, { label: "Transformer", value: 91 }], caption: "Illustrative example values", style: { color: T.accent } },
    { id: "e", type: "diagram", kind: "flowchart", x: 64, y: 500, w: 1152, h: 170, nodes: ["Extract", "Analyse", "Segment", "Design", "Export"], style: { color: "#4F46E5", fill: T.surface, text: T.heading } },
  ],
};

const FEATURES = [
  { icon: Brain, t: "Hybrid NLP engine", d: "TF-IDF, TextRank, K-Means topics, spaCy NER and LSA embeddings understand your document before any AI writes a word." },
  { icon: Layers, t: "Intelligent segmentation", d: "Slides are planned with an importance × relevance × complexity score — never fixed word counts." },
  { icon: LayoutTemplate, t: "Adaptive layouts", d: "A deterministic rule engine picks charts, timelines, processes or comparisons from the content itself." },
  { icon: ImageIcon, t: "Multimedia intelligence", d: "Semantic image generation, charts from real numbers, diagrams, equations and narration." },
  { icon: ShieldCheck, t: "Source grounded", d: "Every bullet links back to its page and heading. AI-added explanations are labelled as such." },
  { icon: BarChart3, t: "Quality evaluator", d: "Completeness, flow, readability, density and design checks with transparent criteria." },
];
const STEPS = ["Upload documents, paste text or import URLs", "Choose audience, duration, theme and extras", "Watch the 16-stage pipeline work in real time", "Review, edit with AI and export to PPTX, PDF or HTML"];
const THEMES = [["Modern Minimal", "#FFFFFF", "#4F46E5"], ["Academic", "#FDFCF8", "#7C2D12"], ["Dark Professional", "#0F1117", "#818CF8"], ["Technology & AI", "#0A0F1F", "#22D3EE"], ["Business Pitch", "#FFFFFF", "#059669"], ["Educational", "#FFFDF5", "#F59E0B"]];
const FAQ = [
  ["Does SlideMind just send my document to ChatGPT?", "No. Extraction, keyword extraction, summarisation (TextRank), topic clustering, entity recognition, slide segmentation and layout selection run locally as classic NLP. A language model is only used to polish wording, write notes and power the assistant — and offline mode skips it entirely."],
  ["Will it invent numbers or citations?", "Charts are only built from numbers found in your source, references are copied verbatim, and every slide keeps links to its source sentences."],
  ["Which formats can I export?", "Editable PPTX (native text, shapes and charts), vector PDF and a standalone HTML slideshow."],
  ["Can I use it for my research paper?", "Yes. Research mode orders slides by abstract, problem, method, results, limitations and future work, and the Research Lab compares the segmentation algorithm with baselines."],
];

export default function Landing() {
  const nav = useNavigate();
  const { user } = useAuth();
  const go = () => nav(user ? "/new" : "/login");
  return (
    <div className="min-h-screen bg-background">
      <header className="sticky top-0 z-40 backdrop-blur-xl bg-background/75 border-b">
        <div className="max-w-7xl mx-auto px-6 h-16 flex items-center gap-8">
          <Logo />
          <nav className="hidden md:flex gap-6 text-sm text-muted-foreground">
            <a href="#features" className="hover:text-foreground transition-colors">Features</a>
            <a href="#how" className="hover:text-foreground transition-colors">How it works</a>
            <a href="#templates" className="hover:text-foreground transition-colors">Templates</a>
            <a href="#faq" className="hover:text-foreground transition-colors">FAQ</a>
          </nav>
          <div className="ml-auto flex items-center gap-2">
            <ThemeSwitch />
            <Button variant="ghost" onClick={() => nav(user ? "/dashboard" : "/login")} data-testid="landing-login-button">{user ? "Dashboard" : "Log in"}</Button>
          </div>
        </div>
      </header>

      <section className="relative overflow-hidden grain">
        <div className="absolute -top-40 -right-40 w-[600px] h-[600px] rounded-full bg-violet-300/30 dark:bg-violet-700/20 blur-3xl" />
        <div className="max-w-7xl mx-auto px-6 pt-20 pb-24 grid lg:grid-cols-[1.05fr_1fr] gap-14 items-center relative">
          <div className="fade-up">
            <span className="inline-flex items-center gap-2 rounded-full border bg-card px-3 py-1 text-xs font-semibold text-indigo-700 dark:text-indigo-300"><Sparkles className="w-3.5 h-3.5" /> NLP + Generative AI</span>
            <h1 className="mt-6 text-4xl sm:text-5xl lg:text-6xl font-extrabold tracking-tight leading-[1.05]">Transform documents and ideas into <span className="text-indigo-600 dark:text-indigo-400">intelligent</span> presentations.</h1>
            <p className="mt-6 text-base sm:text-lg text-muted-foreground max-w-xl leading-relaxed">SlideMind AI reads your papers, notes and reports, understands their structure, and plans editable, source-grounded multimedia slides for exactly your audience and time slot.</p>
            <div className="mt-9 flex flex-wrap gap-3">
              <Button size="lg" className="rounded-xl h-12 px-6 hover:-translate-y-0.5 transition-transform" onClick={go} data-testid="hero-create-button">Create presentation <ArrowRight className="w-4 h-4 ml-1" /></Button>
              <Button size="lg" variant="outline" className="rounded-xl h-12 px-6" onClick={() => document.getElementById("features").scrollIntoView({ behavior: "smooth" })} data-testid="hero-features-button">Explore features</Button>
            </div>
          </div>
          <div className="fade-up relative" style={{ animationDelay: ".15s" }}>
            <div className="rounded-3xl border bg-card p-3 shadow-[0_30px_80px_-30px_rgba(79,70,229,.45)] rotate-[1.2deg]">
              <SlideRenderer slide={demoSlide} theme={T} width={600} testId="hero-preview-slide" />
            </div>
            <div className="absolute -bottom-6 -left-6 rounded-2xl border bg-card px-4 py-3 shadow-lg text-sm">
              <div className="font-semibold">Layout: chart</div><div className="text-muted-foreground text-xs">3 numeric values detected in source</div>
            </div>
          </div>
        </div>
      </section>

      <section id="features" className="max-w-7xl mx-auto px-6 py-24">
        <h2 className="text-3xl sm:text-4xl font-bold tracking-tight max-w-2xl">Three intelligence pillars, one guided workflow.</h2>
        <div className="mt-14 grid sm:grid-cols-2 lg:grid-cols-3 gap-5">
          {FEATURES.map(({ icon: I, t, d }, i) => (
            <div key={t} className="fade-up rounded-2xl border bg-card p-7 hover:-translate-y-1 transition-transform" style={{ animationDelay: `${i * 0.05}s` }}>
              <I className="w-6 h-6 text-indigo-600 dark:text-indigo-400" /><h3 className="mt-5 font-semibold text-lg">{t}</h3><p className="mt-2 text-sm text-muted-foreground leading-relaxed">{d}</p>
            </div>
          ))}
        </div>
      </section>

      <section id="how" className="bg-card border-y">
        <div className="max-w-7xl mx-auto px-6 py-24 grid lg:grid-cols-2 gap-14">
          <div>
            <h2 className="text-3xl sm:text-4xl font-bold tracking-tight">How it works</h2>
            <ol className="mt-10 space-y-6">
              {STEPS.map((s, i) => <li key={s} className="flex gap-5"><span className="w-9 h-9 shrink-0 rounded-xl bg-accent text-accent-foreground grid place-items-center font-bold">{i + 1}</span><p className="pt-1.5">{s}</p></li>)}
            </ol>
          </div>
          <div>
            <h3 className="font-semibold text-lg">Supported sources</h3>
            <div className="mt-6 grid grid-cols-2 sm:grid-cols-3 gap-3">
              {[["PDF", FileText], ["DOCX", FileType], ["PPTX", Presentation], ["TXT / Markdown", FileText], ["Web pages", Globe], ["Pasted text", Quote]].map(([n, I]) => (
                <div key={n} className="rounded-xl border p-4 flex items-center gap-3 text-sm font-medium"><I className="w-4 h-4 text-indigo-600" />{n}</div>
              ))}
            </div>
            <p className="mt-4 text-xs text-muted-foreground">Audio, YouTube transcripts and OCR for scanned PDFs are shown as unavailable until their providers are configured.</p>
          </div>
        </div>
      </section>

      <section id="templates" className="max-w-7xl mx-auto px-6 py-24">
        <h2 className="text-3xl sm:text-4xl font-bold tracking-tight">Ten themes with controlled palettes</h2>
        <div className="mt-12 grid sm:grid-cols-2 lg:grid-cols-3 gap-5">
          {THEMES.map(([n, bg, ac]) => (
            <div key={n} className="rounded-2xl border overflow-hidden">
              <div className="aspect-video p-6 flex flex-col justify-end" style={{ background: bg }}>
                <div className="w-10 h-1.5 rounded" style={{ background: ac }} />
                <div className="mt-3 font-bold text-xl" style={{ color: bg === "#0F1117" || bg === "#0A0F1F" ? "#F8FAFC" : "#0F172A" }}>{n}</div>
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="bg-card border-y">
        <div className="max-w-7xl mx-auto px-6 py-24">
          <div className="flex items-baseline gap-3"><h2 className="text-3xl font-bold tracking-tight">What students say</h2><span className="text-xs rounded-full bg-secondary px-2 py-0.5" data-testid="demo-testimonials-label">Demo content</span></div>
          <div className="mt-10 grid md:grid-cols-3 gap-5">
            {[["My 40-page seminar report became a 12-slide deck with proper source references.", "Demo user · B.Tech CSE"], ["The research mode put methodology and results in the right order automatically.", "Demo user · M.Tech researcher"], ["Charts only show numbers from my report, which my guide appreciated.", "Demo user · MBA student"]].map(([q, a]) => (
              <figure key={a} className="rounded-2xl border p-7 bg-background"><blockquote className="leading-relaxed">“{q}”</blockquote><figcaption className="mt-5 text-sm text-muted-foreground">{a}</figcaption></figure>
            ))}
          </div>
        </div>
      </section>

      <section id="faq" className="max-w-3xl mx-auto px-6 py-24">
        <h2 className="text-3xl font-bold tracking-tight">FAQ</h2>
        <Accordion type="single" collapsible className="mt-8">
          {FAQ.map(([q, a], i) => <AccordionItem key={q} value={`f${i}`}><AccordionTrigger data-testid={`faq-${i}`}>{q}</AccordionTrigger><AccordionContent className="text-muted-foreground leading-relaxed">{a}</AccordionContent></AccordionItem>)}
        </Accordion>
      </section>

      <footer className="border-t">
        <div className="max-w-7xl mx-auto px-6 py-10 flex flex-wrap items-center gap-4 text-sm text-muted-foreground">
          <Logo /><span>Automatic Multimedia Presentation Generation Using NLP — Final-year B.Tech CSE project.</span><span className="ml-auto">© {new Date().getFullYear()} SlideMind AI</span>
        </div>
      </footer>
    </div>
  );
}
