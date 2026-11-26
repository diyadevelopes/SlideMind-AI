"""Generation job orchestrator: runs the 16-stage hybrid NLP + generative pipeline as a background task."""
import asyncio
import logging
import time
import uuid
import numpy as np
from core.db import db, new_id, now_iso
from core import ai
from nlp import preprocess, analysis as A, segmentation as SEG
from nlp import semantic_structure as SS
from design import layout as L, themes as T, evaluator as EV
from services import generation as G

log = logging.getLogger("pipeline")
STAGES = [("extraction", "Document extraction"), ("preprocessing", "Text preprocessing"), ("nlp_analysis", "NLP analysis"),
          ("keywords", "Keyword extraction"), ("topics", "Topic identification"), ("entities", "Entity recognition"),
          ("semantic", "Semantic analysis"), ("summarization", "Summarization"), ("segmentation", "Slide segmentation"),
          ("sequencing", "Slide sequencing"), ("visuals", "Visual retrieval"), ("layout", "Layout selection"),
          ("generation", "Slide generation"), ("notes", "Speaker notes generation"), ("evaluation", "Quality evaluation"),
          ("assembly", "Presentation assembly")]


class Cancelled(Exception):
    pass


def new_job_doc(user_id, presentation_id, settings, document_ids):
    return {"job_id": new_id("job"), "user_id": user_id, "presentation_id": presentation_id, "settings": settings, "document_ids": document_ids,
            "status": "queued", "progress": 0, "current_stage": None, "error": None, "warnings": [], "cancel_requested": False,
            "stages": [{"key": k, "label": l, "status": "pending", "detail": None, "ms": None} for k, l in STAGES], "created_at": now_iso(), "updated_at": now_iso()}


async def _stage(job_id, idx, status, detail=None, ms=None):
    upd = {f"stages.{idx}.status": status, "updated_at": now_iso(), "current_stage": STAGES[idx][0]}
    if detail is not None:
        upd[f"stages.{idx}.detail"] = detail
    if ms is not None:
        upd[f"stages.{idx}.ms"] = ms
    if status == "done":
        upd["progress"] = round(100 * (idx + 1) / len(STAGES))
    await db.generation_jobs.update_one({"job_id": job_id}, {"$set": upd})


async def _warn(job_id, msg):
    await db.generation_jobs.update_one({"job_id": job_id}, {"$push": {"warnings": msg}})


def build_slide(plan, layout, scores, theme):
    s = {"id": f"slide_{uuid.uuid4().hex[:8]}", "kind": plan["kind"], "title": plan["title"], "subtitle": plan.get("subtitle", ""), "layout": layout,
         "layout_scores": scores, "bullets": plan.get("bullets", []), "takeaway": plan.get("takeaway", ""), "sources": plan.get("sources", []),
         "keywords": plan.get("keywords", []), "segment_text": plan.get("segment_text", ""), "section": plan.get("section"), "image": plan.get("image"),
         "document_type": plan.get("document_type"),
         "slide_intent": plan.get("slide_intent"),
         "timeline_events": plan.get("timeline_events", []),
         "chart": plan.get("chart"), "diagram": plan.get("diagram"), "equations": plan.get("equations", []), "notes": plan.get("notes", ""),
         "transition": theme.get("transition", "fade"), "background": None, "ai": plan.get("ai", {"rewritten": False}), "score": plan.get("score"), "video_url": plan.get("video_url")}
    s["elements"] = L.build_elements(s, layout, theme)
    return s


async def run_job(job_id: str):
    job = await db.generation_jobs.find_one({"job_id": job_id}, {"_id": 0})
    st = job["settings"]
    offline = bool(st.get("offline_mode"))
    extras = st.get("elements", {})
    ctx = {}
    await db.generation_jobs.update_one({"job_id": job_id}, {"$set": {"status": "running", "started_at": now_iso()}})
    pid = job["presentation_id"]
    t_all = time.time()
    try:
        for idx, (key, _) in enumerate(STAGES):
            j = await db.generation_jobs.find_one({"job_id": job_id}, {"cancel_requested": 1})
            if j.get("cancel_requested"):
                raise Cancelled()
            await _stage(job_id, idx, "running")
            t0 = time.time()
            detail = await STAGE_FUNCS[key](ctx, job, st, offline, extras)
            await _stage(job_id, idx, "done", detail, int((time.time() - t0) * 1000))
        await db.generation_jobs.update_one({"job_id": job_id}, {"$set": {"status": "completed", "progress": 100, "finished_at": now_iso(), "total_ms": int((time.time() - t_all) * 1000)}})
    except Cancelled:
        await db.generation_jobs.update_one({"job_id": job_id}, {"$set": {"status": "cancelled", "finished_at": now_iso()}})
        await db.presentations.update_one({"presentation_id": pid}, {"$set": {"status": "draft"}})
    except Exception as e:
        log.exception("job failed")
        cur = (await db.generation_jobs.find_one({"job_id": job_id}, {"current_stage": 1}))["current_stage"]
        i = [k for k, _ in STAGES].index(cur) if cur else 0
        await _stage(job_id, i, "failed", str(e)[:300])
        await db.generation_jobs.update_one({"job_id": job_id}, {"$set": {"status": "failed", "error": str(e)[:500], "failed_stage": cur, "finished_at": now_iso()}})
        await db.presentations.update_one({"presentation_id": pid}, {"$set": {"status": "failed"}})


async def s_extraction(ctx, job, st, offline, ex):
    docs = await db.documents.find({"document_id": {"$in": job["document_ids"]}, "user_id": job["user_id"]}, {"_id": 0}).to_list(20)
    docs = [d for d in docs if d.get("extracted", {}).get("blocks")]
    if not docs:
        raise ValueError("No extracted text available in the selected documents")
    ctx["docs"] = [{"document_id": d["document_id"], "name": d["name"], "blocks": d["extracted"]["blocks"], "meta": d["extracted"].get("metadata", {})} for d in docs]
    ctx["references"] = [b["text"] for d in docs for b in d["extracted"]["blocks"] if b["type"] == "reference"][:12]
    return f"{len(docs)} document(s), {sum(len(d['extracted']['blocks']) for d in docs)} structural blocks, {len(ctx['references'])} references"


async def s_preprocess(ctx, job, st, offline, ex):
    units, sents, dups = preprocess.build_units(ctx["docs"])
    if len(sents) < 3:
        raise ValueError("Not enough text to build a presentation (need at least 3 sentences)")
    ctx.update(units=units, sents=sents, texts=[s["text"] for s in sents])
    full = " ".join(ctx["texts"])
    ctx["lang"] = preprocess.detect_language(full)
    ctx["full"] = full
    return f"{len(units)} paragraphs, {len(sents)} sentences, {len(preprocess.words(full))} tokens, {dups} duplicates removed, language={ctx['lang']}"


async def s_nlp(ctx, job, st, offline, ex):
    emb, vec, svd = await asyncio.to_thread(A.embed, ctx["texts"])
    ctx.update(emb=emb, vec=vec, svd=svd)
    fl = A.flesch(ctx["full"])
    ctx["stats"] = {"sentences": len(ctx["texts"]), "words": len(ctx["full"].split()), "avg_sentence_len": round(len(ctx["full"].split()) / len(ctx["texts"]), 1), "flesch": fl, "embedding_dims": int(emb.shape[1])}
    ctx["document_type"] = SS.detect_document_type(
    ctx["full"],
    [b for d in ctx["docs"] for b in d["blocks"]])
    return (
        f"LSA sentence embeddings ({emb.shape[1]} dims), "
        f"Flesch reading ease {fl}, "
        f"document type={ctx['document_type']}")


async def s_keywords(ctx, job, st, offline, ex):
    ctx["keywords"] = await asyncio.to_thread(A.tfidf_keywords, ctx["texts"], "en" if ctx["lang"] in ("en", "unknown") else ctx["lang"])
    return "Top: " + ", ".join(k["term"] for k in ctx["keywords"][:8])


async def s_topics(ctx, job, st, offline, ex):
    ctx["topics"] = await asyncio.to_thread(A.topics, ctx["texts"], ctx["emb"], ctx["lang"])
    t = ctx["topics"]
    return f"{t['k']} topics (K-Means, silhouette={t['silhouette']}): " + ", ".join(x["label"] for x in t["topics"])


async def s_entities(ctx, job, st, offline, ex):
    ctx["entities"] = await asyncio.to_thread(A.entities, ctx["full"])
    return ", ".join(f"{k}: {len(v)}" for k, v in ctx["entities"].items()) or "No entities found"


async def s_semantic(ctx, job, st, offline, ex):
    emb = ctx["emb"]
    ctx["tr"] = await asyncio.to_thread(A.textrank, emb)
    sim = emb @ emb.T
    np.fill_diagonal(sim, 0)
    pairs = np.argwhere(np.triu(sim) > 0.9)
    sents = ctx["sents"]
    cross = [(int(a), int(b)) for a, b in pairs if sents[a]["doc_id"] != sents[b]["doc_id"]]
    ctx["relationships"] = A.relationships(ctx["texts"], ctx["keywords"])
    ctx["svo"] = await asyncio.to_thread(A.svo_relations, ctx["full"])
    ctx["redundancy"] = {"near_duplicate_pairs": int(len(pairs)), "cross_document_overlaps": [{"a": sents[a]["text"][:160], "b": sents[b]["text"][:160]} for a, b in cross[:8]]}
    return f"TextRank graph built, {len(ctx['relationships']['edges'])} concept relations, {len(pairs)} redundant pairs, {len(cross)} cross-document overlaps"


async def s_summary(ctx, job, st, offline, ex):
    tr = ctx["tr"]
    top = sorted(np.argsort(-tr)[:6].tolist())
    extractive = [ctx["texts"][i] for i in top]
    ctx["summary"] = {"extractive": extractive, "extractive_ids": top, "abstractive": None, "points": [], "method": "TextRank"}
    if offline:
        return "TextRank extractive summary (offline mode: abstractive step skipped)"
    try:
        data = await G.abstractive_summary(extractive, st)
        ctx["summary"].update(abstractive=data.get("summary"), points=data.get("points", []), method="TextRank + LLM abstractive")
        return "TextRank extractive + LLM abstractive summary"
    except ai.AIUnavailable as e:
        await _warn(job["job_id"], f"Abstractive summary fell back to TextRank: {e}")
        return "TextRank extractive summary (LLM unavailable, used local NLP fallback)"


async def s_segment(ctx, job, st, offline, ex):
    n_total = SEG.target_slides(st, ctx["stats"]["words"], len(ctx["units"]))
    fixed = 3 + (1 if ex.get("references", True) and ctx["references"] else 0) + (1 if n_total >= 9 else 0)
    n_content = max(1, n_total - fixed)
    w = st.get("weights") or SEG.DEFAULT_WEIGHTS
    research = st.get("research_mode") or st.get("purpose") == "research"
    segs = await asyncio.to_thread(SEG.hybrid_segment, ctx["units"], ctx["sents"], ctx["emb"], ctx["tr"], ctx["keywords"], n_content, w, st.get("audience", "general"), research)
    mx = max(s["score"] for s in segs) or 1
    ctx["plans"] = [SEG.plan_slide(s, ctx["units"], ctx["sents"], ctx["tr"], ctx["keywords"], st.get("density", "balanced"), 0.75 + 0.5 * s["score"] / mx) for s in segs]
    ctx["plans"] = [
        SS.enrich_plan(p, ctx["document_type"])
        for p in ctx["plans"]]
    ctx["seg_metrics"] = SEG.segmentation_metrics(segs, ctx["sents"], ctx["emb"])
    ctx["n_total"] = n_total
    return f"Target {n_total} slides ({st.get('duration', 10)} min); hybrid S=αI+βR+γC (α={w['alpha']}, β={w['beta']}, γ={w['gamma']}) produced {len(segs)} content segments, coherence={ctx['seg_metrics'].get('intra_coherence')}"


async def s_sequence(ctx, job, st, offline, ex):
    plans = ctx["plans"]
    if len(ctx["docs"]) > 1:
        lab = ctx["topics"]["labels"]
        first = {}
        for i, p in enumerate(plans):
            dom = max(set(lab[j] for j in p["sent_ids"]), key=[lab[j] for j in p["sent_ids"]].count)
            first.setdefault(dom, i)
            p["_topic"] = dom
        plans.sort(key=lambda p: (first[p["_topic"]], plans.index(p)))
    seen = set()
    for p in plans:
        if p["title"] in seen:
            alt = next((k.title() for k in p["keywords"] if k.title() not in seen), None)
            p["title"] = f"{p['title']}: {alt}" if alt else f"{p['title']} (cont.)"
        seen.add(p["title"])
    title = st.get("title") or ctx["docs"][0]["meta"].get("title") or ctx["docs"][0]["name"].rsplit(".", 1)[0]
    deck = [{"kind": "title", "title": title, "subtitle": st.get("subtitle") or ", ".join(k["term"].title() for k in ctx["keywords"][:3]), "bullets": [], "keywords": [k["term"] for k in ctx["keywords"][:4]], "takeaway": ctx["summary"]["extractive"][0], "segment_text": " ".join(ctx["summary"]["extractive"]), "score": 1}]
    if ctx["n_total"] >= 9:
        deck.append({"kind": "agenda", "title": "Agenda", "bullets": [{"text": p["title"]} for p in plans[:8]], "sources": []})
    summ = ctx["summary"]
    deck.append({"kind": "summary", "title": "Executive Summary", "bullets": [{"text": t, "source_sid": i} for t, i in zip(summ["extractive"][:5], summ["extractive_ids"][:5])],
                 "takeaway": summ["extractive"][0], "segment_text": " ".join(summ["extractive"]),
                 "sources": [{"document_id": ctx["sents"][i]["doc_id"], "page": ctx["sents"][i]["page"], "heading": ctx["sents"][i]["heading"], "sentence_id": i, "text": ctx["sents"][i]["text"][:400]} for i in summ["extractive_ids"][:5]]})
    deck += plans
    takeaways = [p["takeaway"] for p in sorted(plans, key=lambda p: -p["score"])[:4]]
    deck.append({"kind": "conclusion", "title": "Conclusion", "bullets": [{"text": t} for t in takeaways], "takeaway": summ.get("abstractive") or summ["extractive"][0], "segment_text": " ".join(takeaways), "sources": [],
                 "video_url": st.get("video_url") if ex.get("video_links") and str(st.get("video_url", "")).startswith("https://") else None})
    if ex.get("references", True) and ctx["references"]:
        deck.append({"kind": "references", "title": "References", "bullets": [{"text": r} for r in ctx["references"][:8]], "sources": [], "note": "Extracted verbatim from the source documents"})
    ctx["deck"] = deck
    return f"{len(deck)} slides: title → {'agenda → ' if ctx['n_total'] >= 9 else ''}summary → {len(plans)} content → conclusion{' → references' if deck[-1]['kind'] == 'references' else ''}" + (" (research section order)" if st.get("research_mode") or st.get("purpose") == "research" else "")


async def s_visuals(ctx, job, st, offline, ex):
    theme = T.palette(T.resolve_theme(st.get("theme", "modern_minimal")), ctx["keywords"][0]["term"] if ctx["keywords"] else "")
    ctx["theme"] = theme
    if offline or not ex.get("images", True):
        return "Skipped (images disabled or offline mode)"
    imgs, errors = await G.images_for(job["user_id"], ctx["deck"], theme, job["presentation_id"], limit=int(st.get("max_images", 4)))
    for i, img in imgs.items():
        ctx["deck"][i]["image"] = img
    for e in errors:
        await _warn(job["job_id"], f"Image generation failed: {e}")
    return f"{len(imgs)} images generated & scored by semantic relevance" + (f", {len(errors)} failed" if errors else "")


async def s_layout(ctx, job, st, offline, ex):
    allow = {"charts": ex.get("charts", True), "diagrams": ex.get("diagrams", True) or ex.get("infographics", True), "equations": ex.get("equations", True)}
    counts = {}
    for p in ctx["deck"]:
        if p["kind"] == "content":
            ch = L.build_chart(p)
            if ch:
                p["chart"] = ch
        lay, scores = L.select_layout(p, allow)
        if lay in ("timeline", "process", "diagram"):
            p["diagram"] = L.build_diagram(p, lay)
        if lay in ("chart", "statistics") and not p.get("chart"):
            lay = "text"
        p["layout"], p["layout_scores"] = lay, scores
        counts[lay] = counts.get(lay, 0) + 1
    return "Rule-based scoring: " + ", ".join(f"{k}×{v}" for k, v in counts.items())


async def s_generate(ctx, job, st, offline, ex):
    deck = ctx["deck"]
    limit = G.WORD_LIMIT[st.get("density", "balanced")]
    rewritten = {}
    if not offline:
        try:
            rewritten = await G.rewrite_slides(deck, st)
        except ai.AIUnavailable as e:
            await _warn(job["job_id"], f"LLM rewrite fell back to extractive compression: {e}")
            rewritten = {}
    for i, p in enumerate(deck):
        r = rewritten.get(i)
        if r and r.get("bullets"):
            src = p.get("bullets", [])
            new = []
            for b in r["bullets"]:
                if not isinstance(b, dict) or not b.get("text"):
                    continue
                k = b.get("src")
                sid = src[k].get("source_sid") if isinstance(k, int) and 0 <= k < len(src) else None
                new.append({"text": b["text"], "source_sid": sid, "supplementary": bool(b.get("supplementary"))})
            p["bullets"] = new or p["bullets"]
            if p["kind"] == "content" and r.get("title"):
                p["title"] = r["title"]
            p["takeaway"] = r.get("takeaway") or p.get("takeaway")
            p["ai"] = {"rewritten": True, "supplementary": [j for j, b in enumerate(new) if b["supplementary"]]}
        elif p["kind"] in ("content", "summary", "conclusion"):
            p["bullets"] = [{**b, "text": G.compress(b["text"], limit)} for b in p["bullets"]]
            p["ai"] = {"rewritten": False, "method": "extractive compression"}
    ctx["slides"] = [build_slide(p, p["layout"], p.get("layout_scores", {}), ctx["theme"]) for p in deck]
    return f"{len(ctx['slides'])} slides " + ("rewritten by LLM with source grounding" if rewritten else "built from extractive compression (offline)")


async def s_notes(ctx, job, st, offline, ex):
    slides = ctx["slides"]
    if not ex.get("speaker_notes", True):
        return "Skipped (disabled in settings)"
    if offline:
        for s in slides:
            s["notes"] = " ".join(x["text"] for x in s.get("sources", [])[:3]) or s.get("takeaway", "")
        return "Source-derived notes (offline mode)"
    try:
        notes = await G.speaker_notes(slides, st)
        for i, s in enumerate(slides):
            s["notes"] = notes.get(i, s.get("takeaway", ""))
        return f"Notes generated for {len(notes)} slides"
    except ai.AIUnavailable as e:
        await _warn(job["job_id"], f"Speaker notes fell back to source sentences: {e}")
        for s in slides:
            s["notes"] = " ".join(x["text"] for x in s.get("sources", [])[:3]) or s.get("takeaway", "")
        return "Source-derived notes (local NLP fallback)"


async def s_evaluate(ctx, job, st, offline, ex):
    pres = {"slides": ctx["slides"], "theme_data": ctx["theme"], "settings": st}
    an = {"keywords": ctx["keywords"]}
    ctx["evaluation"] = await asyncio.to_thread(EV.evaluate, pres, an)
    abstract = next((b for d in ctx["docs"] for i, b in enumerate(d["blocks"]) if b["type"] == "heading" and "abstract" in b["text"].lower()), None)
    if abstract:
        d0 = ctx["docs"][0]["blocks"]
        k = d0.index(abstract) if abstract in d0 else -1
        ref = d0[k + 1]["text"] if 0 <= k < len(d0) - 1 else None
    else:
        ref = None
    ctx["evaluation"]["summary_rouge"] = {"reference": "document abstract", **EV.rouge_all(" ".join(ctx["summary"]["extractive"]), ref)} if ref else {"reference": None, "note": "No abstract found to use as ground-truth reference"}
    return f"Overall quality {ctx['evaluation']['overall']} / 100, {len(ctx['evaluation']['slide_warnings'])} slides with warnings"


async def s_assemble(ctx, job, st, offline, ex):
    pid = job["presentation_id"]
    analysis = {"analysis_id": new_id("an"), "presentation_id": pid, "user_id": job["user_id"], "keywords": ctx["keywords"], "topics": ctx["topics"], "entities": ctx["entities"],
                "relationships": ctx["relationships"], "svo": ctx["svo"], "summary": ctx["summary"], "stats": ctx["stats"], "language": ctx["lang"],
                "segmentation": ctx["seg_metrics"], "redundancy": ctx["redundancy"], "created_at": now_iso()}
    await db.analyses.delete_many({"presentation_id": pid})
    await db.analyses.insert_one(analysis)
    ev = {**ctx["evaluation"], "evaluation_id": new_id("ev"), "presentation_id": pid, "label": "Generated", "created_at": now_iso()}
    await db.evaluations.insert_one(ev)
    title = ctx["slides"][0]["title"]
    upd = {"slides": ctx["slides"], "title": title, "theme": ctx["theme"]["key"], "theme_data": ctx["theme"], "status": "completed", "updated_at": now_iso(),
           "generation": {"job_id": job["job_id"], "offline": offline, "model": None if offline else ai.status()["text"]["model"], "evaluation_overall": ctx["evaluation"]["overall"]}}
    await db.presentations.update_one({"presentation_id": pid}, {"$set": upd})
    await db.versions.insert_one({"version_id": new_id("ver"), "presentation_id": pid, "user_id": job["user_id"], "label": "AI generated", "slides": ctx["slides"],
                                  "theme": ctx["theme"]["key"], "theme_data": ctx["theme"], "created_at": now_iso()})
    return f"Saved '{title}' with {len(ctx['slides'])} editable slides"


STAGE_FUNCS = {"extraction": s_extraction, "preprocessing": s_preprocess, "nlp_analysis": s_nlp, "keywords": s_keywords, "topics": s_topics, "entities": s_entities,
               "semantic": s_semantic, "summarization": s_summary, "segmentation": s_segment, "sequencing": s_sequence, "visuals": s_visuals, "layout": s_layout,
               "generation": s_generate, "notes": s_notes, "evaluation": s_evaluate, "assembly": s_assemble}
