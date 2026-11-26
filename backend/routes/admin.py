import asyncio
import csv
import io
import time
from typing import List, Optional
import numpy as np
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from core.auth import get_current_user, require_admin
from core.db import db, new_id, now_iso
from core import ai
from core.config import MAX_UPLOAD_MB
from design import themes as T, evaluator as EV
from nlp import preprocess, analysis as A, segmentation as SEG

router = APIRouter(tags=["admin", "research"])


class RoleIn(BaseModel):
    role: Optional[str] = None
    disabled: Optional[bool] = None


class ThemeToggle(BaseModel):
    disabled: List[str]


class ExperimentIn(BaseModel):
    document_ids: List[str]
    n_slides: int = 8
    reference_summary: Optional[str] = None
    tune_weights: bool = True


@router.get("/admin/stats")
async def stats(admin=Depends(require_admin)):
    jobs = await db.generation_jobs.find({}, {"_id": 0, "status": 1, "total_ms": 1, "created_at": 1}).to_list(5000)
    by_day = {}
    for j in jobs:
        d = j["created_at"][:10]
        by_day[d] = by_day.get(d, 0) + 1
    done = [j["total_ms"] for j in jobs if j.get("total_ms")]
    storage = await db.media_assets.aggregate([{"$match": {"is_deleted": False}}, {"$group": {"_id": "$origin", "n": {"$sum": 1}, "bytes": {"$sum": "$size"}}}]).to_list(20)
    docs_bytes = await db.documents.aggregate([{"$group": {"_id": None, "bytes": {"$sum": "$size"}, "n": {"$sum": 1}}}]).to_list(1)
    return {"users": await db.users.count_documents({}), "presentations": await db.presentations.count_documents({"deleted": {"$ne": True}}),
            "documents": await db.documents.count_documents({}), "exports": await db.exported_files.count_documents({}),
            "jobs": {s: sum(1 for j in jobs if j["status"] == s) for s in ("completed", "failed", "running", "cancelled", "queued")},
            "avg_job_seconds": round(float(np.mean(done)) / 1000, 1) if done else None, "jobs_by_day": [{"day": k, "jobs": v} for k, v in sorted(by_day.items())[-14:]],
            "storage": [{"origin": s["_id"], "count": s["n"], "bytes": s["bytes"]} for s in storage], "document_bytes": (docs_bytes[0]["bytes"] if docs_bytes else 0),
            "providers": ai.status()}


@router.get("/admin/users")
async def users(admin=Depends(require_admin)):
    items = await db.users.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    for u in items:
        u["presentations"] = await db.presentations.count_documents({"user_id": u["user_id"], "deleted": {"$ne": True}})
    return items


@router.patch("/admin/users/{uid}")
async def update_user(uid: str, body: RoleIn, admin=Depends(require_admin)):
    if uid == admin["user_id"]:
        raise HTTPException(400, "You cannot change your own role or status")
    upd = {}
    if body.role in ("admin", "user"):
        upd["role"] = body.role
    if body.disabled is not None:
        upd["disabled"] = body.disabled
        if body.disabled:
            await db.user_sessions.delete_many({"user_id": uid})
    await db.users.update_one({"user_id": uid}, {"$set": upd})
    return await db.users.find_one({"user_id": uid}, {"_id": 0})


@router.get("/admin/jobs")
async def jobs(status: str = "", admin=Depends(require_admin)):
    flt = {"status": status} if status else {}
    items = await db.generation_jobs.find(flt, {"_id": 0, "settings": 0}).sort("created_at", -1).to_list(200)
    emails = {u["user_id"]: u["email"] for u in await db.users.find({}, {"_id": 0, "user_id": 1, "email": 1}).to_list(1000)}
    for j in items:
        j["user_email"] = emails.get(j["user_id"])
    return items


@router.get("/admin/settings")
async def get_settings(admin=Depends(require_admin)):
    th = await db.settings.find_one({"key": "themes"}, {"_id": 0}) or {"disabled": []}
    return {"themes": [{"key": k, "name": v["name"], "enabled": k not in th["disabled"]} for k, v in T.THEMES.items()], "max_upload_mb": MAX_UPLOAD_MB,
            "rate_limits": {"generation_per_min": 6, "ai_edits_per_min": 20}, "providers": ai.status()}


@router.put("/admin/themes")
async def toggle_themes(body: ThemeToggle, admin=Depends(require_admin)):
    dis = [k for k in body.disabled if k in T.THEMES and k != "modern_minimal"]
    await db.settings.update_one({"key": "themes"}, {"$set": {"disabled": dis}}, upsert=True)
    return {"disabled": dis}


def _run_experiment(docs, n, ref, tune):
    t0 = time.time()
    units, sents, _ = preprocess.build_units(docs)
    if len(sents) < 6:
        raise ValueError("Document too short for an experiment (need ≥ 6 sentences)")
    texts = [s["text"] for s in sents]
    emb, _, _ = A.embed(texts)
    tr = A.textrank(emb)
    kws = A.tfidf_keywords(texts)
    tp = A.topics(texts, emb)
    t_nlp = time.time() - t0
    if not ref:
        blocks = docs[0]["blocks"]
        k = next((i for i, b in enumerate(blocks) if b["type"] == "heading" and "abstract" in b["text"].lower()), None)
        ref = blocks[k + 1]["text"] if k is not None and k + 1 < len(blocks) else None

    def score(segs, name, ms):
        m = SEG.segmentation_metrics(segs, sents, emb)
        bullets = []
        for g in segs:
            bullets += [texts[i] for i in sorted(g["sent_ids"], key=lambda i: -tr[i])[:3]]
        content = " ".join(bullets).lower()
        m["keyword_coverage"] = round(sum(k["term"] in content for k in kws[:15]) / max(1, min(15, len(kws))), 4)
        m["rouge"] = EV.rouge_all(" ".join(bullets), ref) if ref else None
        m["processing_ms"] = ms
        m["method"] = name
        return m

    res = []
    t = time.time(); res.append(score(SEG.fixed_segment(sents, n), "Baseline 1: fixed word-count", int((time.time() - t) * 1000)))
    t = time.time(); res.append(score(SEG.topic_segment(sents, tp["labels"], n), "Baseline 2: NLP topic segmentation", int((time.time() - t) * 1000)))
    t = time.time(); res.append(score(SEG.hybrid_segment(units, sents, emb, tr, kws, n), "Proposed: hybrid semantic + importance", int((time.time() - t) * 1000)))
    tuning = []
    if tune:
        for a, b, g in [(0.5, 0.3, 0.2), (0.6, 0.3, 0.1), (0.4, 0.4, 0.2), (0.34, 0.33, 0.33), (0.7, 0.2, 0.1), (0.3, 0.5, 0.2)]:
            segs = SEG.hybrid_segment(units, sents, emb, tr, kws, n, {"alpha": a, "beta": b, "gamma": g})
            m = SEG.segmentation_metrics(segs, sents, emb)
            objective = round(0.5 * m["intra_coherence"] + 0.3 * m["paragraph_boundary_alignment"] + 0.2 * (m["inter_separation"] or 0), 4)
            tuning.append({"alpha": a, "beta": b, "gamma": g, "objective": objective, **{k: m[k] for k in ("intra_coherence", "inter_separation", "paragraph_boundary_alignment")}})
        tuning.sort(key=lambda x: -x["objective"])
    return {"results": res, "tuning": tuning, "topics": {"k": tp["k"], "silhouette": tp["silhouette"], "coherence_umass": tp["coherence"]},
            "document_stats": {"sentences": len(sents), "paragraphs": len(units), "words": sum(len(x.split()) for x in texts)}, "nlp_ms": int(t_nlp * 1000),
            "reference": "provided" if ref else None, "bertscore": None, "bertscore_note": "BERTScore needs a transformer model that is not installed; cosine similarity on LSA embeddings is reported instead."}


@router.post("/research/experiments")
async def run_experiment(body: ExperimentIn, user=Depends(get_current_user)):
    docs = await db.documents.find({"document_id": {"$in": body.document_ids}, "user_id": user["user_id"], "status": "extracted"}, {"_id": 0}).to_list(10)
    if not docs:
        raise HTTPException(400, "Select at least one extracted document")
    d = [{"document_id": x["document_id"], "name": x["name"], "blocks": x["extracted"]["blocks"]} for x in docs]
    try:
        out = await asyncio.to_thread(_run_experiment, d, max(3, min(30, body.n_slides)), body.reference_summary, body.tune_weights)
    except ValueError as e:
        raise HTTPException(400, str(e))
    exp = {"experiment_id": new_id("exp"), "user_id": user["user_id"], "documents": [x["name"] for x in docs], "document_ids": body.document_ids, "n_slides": body.n_slides, **out, "created_at": now_iso()}
    await db.experiments.insert_one({**exp})
    return exp


@router.get("/research/experiments")
async def list_experiments(user=Depends(get_current_user)):
    return await db.experiments.find({"user_id": user["user_id"]}, {"_id": 0}).sort("created_at", -1).to_list(100)


@router.get("/research/summary")
async def research_summary(user=Depends(get_current_user)):
    exps = await db.experiments.find({"user_id": user["user_id"]}, {"_id": 0}).to_list(200)
    agg = {}
    for e in exps:
        for r in e["results"]:
            a = agg.setdefault(r["method"], {"runs": 0, "intra_coherence": [], "paragraph_boundary_alignment": [], "keyword_coverage": [], "rougeL": [], "processing_ms": []})
            a["runs"] += 1
            for k in ("intra_coherence", "paragraph_boundary_alignment", "keyword_coverage", "processing_ms"):
                if r.get(k) is not None:
                    a[k].append(r[k])
            if r.get("rouge"):
                a["rougeL"].append(r["rouge"]["rougeL"])
    pres = await db.presentations.find({"user_id": user["user_id"], "deleted": {"$ne": True}, "status": "completed"}, {"_id": 0, "presentation_id": 1, "title": 1, "slides.elements.type": 1, "generation": 1}).to_list(200)
    jobs = await db.generation_jobs.find({"user_id": user["user_id"], "status": "completed"}, {"_id": 0, "presentation_id": 1, "total_ms": 1}).to_list(500)
    ev = await db.evaluations.find({"presentation_id": {"$in": [p["presentation_id"] for p in pres]}, "label": "Generated"}, {"_id": 0, "presentation_id": 1, "scores": 1, "overall": 1, "slide_warnings": 1, "summary_rouge": 1}).to_list(500)
    jm = {j["presentation_id"]: j["total_ms"] for j in jobs}
    rows = []
    for e in ev:
        p = next((x for x in pres if x["presentation_id"] == e["presentation_id"]), None)
        if not p:
            continue
        warns = [w["code"] for sw in e.get("slide_warnings", []) for w in sw["warnings"]]
        rows.append({"title": p["title"], "slides": len(p.get("slides", [])), "processing_s": round(jm.get(e["presentation_id"], 0) / 1000, 1), "overall": e["overall"],
                     "grounding": e["scores"].get("grounding"), "image_relevance": e["scores"].get("image_relevance"), "overflow": warns.count("overflow"),
                     "alignment_violations": warns.count("alignment") + warns.count("out_of_bounds"), "rougeL": (e.get("summary_rouge") or {}).get("rougeL")})
    return {"methods": {k: {"runs": v["runs"], **{m: round(float(np.mean(v[m])), 4) if v[m] else None for m in v if m != "runs"}} for k, v in agg.items()},
            "experiments": len(exps), "generated": rows}


@router.get("/research/report.csv")
async def report_csv(user=Depends(get_current_user)):
    exps = await db.experiments.find({"user_id": user["user_id"]}, {"_id": 0}).to_list(200)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["experiment_id", "documents", "n_slides", "method", "segments", "intra_coherence", "inter_separation", "paragraph_alignment", "heading_alignment", "size_balance", "keyword_coverage", "rouge1", "rouge2", "rougeL", "processing_ms", "topic_silhouette", "topic_coherence_umass"])
    for e in exps:
        for r in e["results"]:
            rg = r.get("rouge") or {}
            w.writerow([e["experiment_id"], "; ".join(e["documents"]), e["n_slides"], r["method"], r["segments"], r["intra_coherence"], r["inter_separation"], r["paragraph_boundary_alignment"], r["heading_boundary_alignment"], r["size_balance"], r["keyword_coverage"], rg.get("rouge1"), rg.get("rouge2"), rg.get("rougeL"), r["processing_ms"], e["topics"]["silhouette"], e["topics"]["coherence_umass"]])
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="slidemind_research_report.csv"'})
