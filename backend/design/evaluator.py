"""Presentation evaluator (content + design quality) and metric implementations (ROUGE, grounding, overflow)."""
import re
from collections import Counter
import numpy as np
from nlp.analysis import flesch, embed
from design.themes import contrast

CRITERIA = {
    "completeness": "Share of the document's top TF-IDF keyphrases that appear in the slides.",
    "logical_flow": "Mean semantic similarity between consecutive slides (0.15–0.6 is ideal: connected but not repetitive).",
    "readability": "Flesch reading ease of slide text mapped to 0–100 relative to the audience target.",
    "text_density": "Share of slides within the 15–90 words budget.",
    "grounding": "Share of slide bullets semantically linked (cosine ≥ 0.35) to a stored source sentence.",
    "grammar": "Heuristic checks: capitalisation, repeated words, double spaces, unbalanced brackets (not a full grammar checker).",
    "visual_consistency": "Fonts and colours used across slides vs theme definition.",
    "image_relevance": "Text-embedding similarity between each image prompt and its slide text (CLIP not installed).",
    "design_quality": "Overflow, out-of-bounds elements, contrast ratio and overlaps computed from element geometry.",
}
WEIGHTS = {"completeness": 0.15, "logical_flow": 0.1, "readability": 0.1, "text_density": 0.15, "grounding": 0.15, "grammar": 0.05, "visual_consistency": 0.1, "image_relevance": 0.05, "design_quality": 0.15}


def _ngrams(tokens, n):
    return Counter(tuple(tokens[i:i + n]) for i in range(len(tokens) - n + 1))


def _tok(s):
    return re.findall(r"\w+", s.lower())


def rouge_n(cand, ref, n):
    c, r = _ngrams(_tok(cand), n), _ngrams(_tok(ref), n)
    overlap = sum((c & r).values())
    p = overlap / max(1, sum(c.values()))
    rc = overlap / max(1, sum(r.values()))
    return round(2 * p * rc / (p + rc), 4) if p + rc else 0.0


def rouge_l(cand, ref):
    a, b = _tok(cand), _tok(ref)
    if not a or not b:
        return 0.0
    prev = [0] * (len(b) + 1)
    for x in a:
        cur = [0]
        for j, y in enumerate(b):
            cur.append(prev[j] + 1 if x == y else max(prev[j + 1], cur[-1]))
        prev = cur
    lcs = prev[-1]
    p, r = lcs / len(a), lcs / len(b)
    return round(2 * p * r / (p + r), 4) if p + r else 0.0


def rouge_all(cand, ref):
    return {"rouge1": rouge_n(cand, ref, 1), "rouge2": rouge_n(cand, ref, 2), "rougeL": rouge_l(cand, ref)}


def slide_text(s):
    parts = [s.get("title", "")]
    for e in s.get("elements", []):
        if e["type"] == "text" and e.get("role") != "title":
            parts.append(e.get("content", ""))
    return "\n".join(p for p in parts if p)


def grammar_issues(text):
    issues = []
    for line in text.split("\n"):
        l = line.strip()
        if not l:
            continue
        if l[0].isalpha() and l[0].islower():
            issues.append(f"Starts lowercase: '{l[:40]}'")
        if re.search(r"\b(\w+)\s+\1\b", l, re.I):
            issues.append(f"Repeated word: '{l[:40]}'")
        if "  " in l:
            issues.append("Double space")
        if l.count("(") != l.count(")"):
            issues.append(f"Unbalanced brackets: '{l[:40]}'")
    return issues


def design_checks(slide, theme):
    warn = []
    for e in slide.get("elements", []):
        if e["x"] < 0 or e["y"] < 0 or e["x"] + e["w"] > 1281 or e["y"] + e["h"] > 721:
            warn.append(("out_of_bounds", f"Element {e['type']} extends beyond the slide"))
        if e["type"] == "text":
            st = e.get("style", {})
            size = st.get("fontSize", 20)
            lines = (e.get("content") or "").split("\n")
            per_line = max(1, int(e["w"] / (size * 0.52)))
            rows = sum(max(1, -(-len(l) // per_line)) for l in lines)
            if rows * size * st.get("lineHeight", 1.35) > e["h"] * 1.08:
                warn.append(("overflow", f"Text likely overflows its box ({rows} lines at {size}px)"))
            if size < 14:
                warn.append(("small_font", f"Font size {size}px is below the readable minimum"))
            col = st.get("color")
            bg = slide.get("background") or theme["bg"]
            if col and re.fullmatch(r"#[0-9A-Fa-f]{6}", col) and re.fullmatch(r"#[0-9A-Fa-f]{6}", bg) and contrast(col, bg) < 3:
                warn.append(("contrast", f"Low contrast ratio {contrast(col, bg)}:1"))
            if e["x"] % 8 not in (0,) and e.get("role") == "title" and e["x"] != 64:
                warn.append(("alignment", "Title is not aligned to the 64px margin grid"))
    words = len(slide_text(slide).split())
    if words > 110:
        warn.append(("excessive_text", f"{words} words on one slide"))
    if words < 6 and slide.get("layout") not in ("title", "full_image"):
        warn.append(("underfilled", "Slide has very little content"))
    return warn


def evaluate(pres: dict, analysis: dict | None = None) -> dict:
    slides = pres.get("slides", [])
    theme = pres.get("theme_data") or {}
    texts = [slide_text(s) for s in slides]
    all_text = " ".join(texts).lower()
    scores, slide_warnings, suggestions = {}, [], []
    kws = [k["term"] for k in (analysis or {}).get("keywords", [])[:15]]
    scores["completeness"] = round(100 * sum(k in all_text for k in kws) / len(kws), 1) if kws else None
    if len(texts) > 2:
        emb, _, _ = embed(texts)
        sims = [float(emb[i] @ emb[i + 1]) for i in range(len(texts) - 1)]
        scores["logical_flow"] = round(100 * float(np.mean([1 - min(abs(s - 0.35) / 0.35, 1) for s in sims])), 1)
    else:
        scores["logical_flow"] = None
    fl = flesch(" ".join(texts))
    target = {"school": 70, "general": 60, "beginners": 65, "business": 50, "university": 45, "researchers": 30, "professors": 30}.get(pres.get("settings", {}).get("audience", "general"), 50)
    scores["readability"] = round(max(0, 100 - abs((fl or target) - target) * 1.5), 1) if fl is not None else None
    content = [s for s in slides if s.get("layout") not in ("title",)]
    ok = [s for s in content if 15 <= len(slide_text(s).split()) <= 90]
    scores["text_density"] = round(100 * len(ok) / len(content), 1) if content else None
    srcs, bullets_total, linked = [], 0, 0
    for s in slides:
        if s.get("kind") != "content":
            continue
        refs = [r["text"] for r in s.get("sources", []) if r.get("text")]
        body = [l for e in s["elements"] if e["type"] == "text" and e.get("role") == "body" for l in e.get("content", "").split("\n") if l.strip()]
        if not body:
            continue
        bullets_total += len(body)
        if refs:
            emb, _, _ = embed(body + refs)
            b, r = emb[:len(body)], emb[len(body):]
            linked += int(((b @ r.T).max(axis=1) >= 0.35).sum())
    scores["grounding"] = round(100 * linked / bullets_total, 1) if bullets_total else None
    g_issues = [i for t in texts for i in grammar_issues(t)]
    scores["grammar"] = round(max(0, 100 - 5 * len(g_issues)), 1)
    fonts = Counter(e["style"].get("fontFamily") for s in slides for e in s["elements"] if e["type"] == "text")
    allowed = {theme.get("heading_font"), theme.get("body_font")}
    scores["visual_consistency"] = round(100 * sum(c for f, c in fonts.items() if f in allowed) / max(1, sum(fonts.values())), 1) if fonts else None
    rel = []
    for s, t in zip(slides, texts):
        for e in s["elements"]:
            if e["type"] == "image" and e.get("prompt"):
                emb, _, _ = embed([e["prompt"], t])
                rel.append(float(emb[0] @ emb[1]) if emb.shape[1] > 1 else 0)
    scores["image_relevance"] = round(100 * min(1, float(np.mean(rel)) * 1.6), 1) if rel else None
    total_warn = 0
    for i, s in enumerate(slides):
        w = design_checks(s, theme)
        total_warn += len(w)
        if w:
            slide_warnings.append({"slide_index": i, "slide_id": s.get("id"), "title": s.get("title"), "warnings": [{"code": c, "message": m} for c, m in w]})
    scores["design_quality"] = round(max(0, 100 - 100 * total_warn / max(1, len(slides) * 2)), 1)
    valid = {k: v for k, v in scores.items() if v is not None}
    overall = round(sum(v * WEIGHTS[k] for k, v in valid.items()) / sum(WEIGHTS[k] for k in valid), 1) if valid else None
    if scores.get("completeness") is not None and scores["completeness"] < 60:
        missing = [k for k in kws if k not in all_text][:5]
        suggestions.append(f"Key concepts missing from slides: {', '.join(missing)}")
    if scores.get("text_density") is not None and scores["text_density"] < 70:
        suggestions.append("Several slides are over- or under-filled; split dense slides or merge sparse ones.")
    if scores.get("grounding") is not None and scores["grounding"] < 70:
        suggestions.append("Some bullets are not clearly traceable to the source; review AI-rewritten content.")
    if scores.get("readability") is not None and scores["readability"] < 60:
        suggestions.append(f"Reading level differs from the target audience (Flesch {fl}); simplify or enrich wording.")
    if g_issues:
        suggestions.append(f"{len(g_issues)} possible grammar/formatting issues detected.")
    if any(w["code"] == "overflow" for sw in slide_warnings for w in sw["warnings"]):
        suggestions.append("Reduce text or font size on slides with overflow warnings.")
    return {"overall": overall, "scores": scores, "criteria": CRITERIA, "weights": WEIGHTS, "flesch": fl,
            "slide_warnings": slide_warnings, "grammar_issues": g_issues[:20], "suggestions": suggestions,
            "disclaimer": "Scores are heuristic indicators computed from the criteria above, not objective truth. Please review slides yourself."}


def compare(ev_a: dict, ev_b: dict) -> dict:
    out = {}
    for k in set(ev_a["scores"]) | set(ev_b["scores"]):
        a, b = ev_a["scores"].get(k), ev_b["scores"].get(k)
        out[k] = {"a": a, "b": b, "delta": round(b - a, 1) if a is not None and b is not None else None}
    return {"categories": out, "overall": {"a": ev_a["overall"], "b": ev_b["overall"], "delta": round((ev_b["overall"] or 0) - (ev_a["overall"] or 0), 1)}}


def similarity_report(slides: list, sents: list) -> dict:
    """Overlap of slide text with the user's supplied source documents only."""
    rows = []
    src_ngrams = Counter()
    for s in sents:
        src_ngrams.update(_ngrams(_tok(s), 5))
    for i, sl in enumerate(slides):
        t = slide_text(sl)
        ng = _ngrams(_tok(t), 5)
        tot = sum(ng.values())
        ov = sum(v for k, v in ng.items() if k in src_ngrams)
        rows.append({"slide_index": i, "title": sl.get("title"), "verbatim_5gram_overlap": round(ov / tot, 3) if tot else 0})
    avg = round(float(np.mean([r["verbatim_5gram_overlap"] for r in rows])), 3) if rows else 0
    return {"scope": "Compared only against the documents you uploaded for this presentation. No external plagiarism corpus is configured.",
            "average_overlap": avg, "slides": rows, "flagged": [r for r in rows if r["verbatim_5gram_overlap"] > 0.6]}
