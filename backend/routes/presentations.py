import asyncio
import copy
import re
import secrets
import time
import uuid
from collections import defaultdict
from typing import List, Optional, Any
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File
from fastapi.responses import Response
from pydantic import BaseModel
from core.auth import get_current_user, optional_user
from core.db import db, new_id, now_iso
from core.storage import put_object, get_object
from core import ai
from core.emailer import send_email, EMAIL_FROM_NAME
from design import layout as L, themes as T, evaluator as EV
from services import pipeline as P, generation as G, exporter as XP
from nlp import segmentation as SEG

router = APIRouter(tags=["presentations"])
_rate = defaultdict(list)


def rate_limit(user_id, bucket, n=20, per=60):
    now = time.time()
    q = [t for t in _rate[(user_id, bucket)] if now - t < per]
    if len(q) >= n:
        raise HTTPException(429, "Too many requests, please wait a moment")
    q.append(now)
    _rate[(user_id, bucket)] = q


class CreateIn(BaseModel):
    document_ids: List[str]
    settings: dict


class SaveIn(BaseModel):
    title: Optional[str] = None
    subtitle: Optional[str] = None
    slides: Optional[List[dict]] = None
    theme_data: Optional[dict] = None
    version_label: Optional[str] = None


class SlideCmd(BaseModel):
    slide: Optional[dict] = None
    instruction: Optional[str] = None
    layout: Optional[str] = None


class AssistIn(BaseModel):
    slide_index: int
    command: str
    slides: Optional[List[dict]] = None


class ThemeIn(BaseModel):
    theme: str
    slides: Optional[List[dict]] = None
    overrides: Optional[dict] = None


class ShareIn(BaseModel):
    public: Optional[bool] = None
    invite_email: Optional[str] = None
    role: Optional[str] = "view"
    remove_email: Optional[str] = None


class CommentIn(BaseModel):
    slide_id: str
    text: str
    kind: str = "comment"


class EventIn(BaseModel):
    slide_index: int
    seconds: float
    session: str
    feedback: Optional[int] = None


def _brief(p):
    first = (p.get("slides") or [{}])[0]
    img = next((e.get("url") for s in p.get("slides", [])[:3] for e in s.get("elements", []) if e["type"] == "image"), None)
    return {k: p.get(k) for k in ("presentation_id", "title", "subtitle", "status", "theme", "created_at", "updated_at", "job_id", "user_id")} | {
        "slide_count": len(p.get("slides", [])), "thumbnail": img, "accent": (p.get("theme_data") or {}).get("accent"), "bg": (p.get("theme_data") or {}).get("bg"),
        "first_title": first.get("title"), "shared": bool((p.get("share") or {}).get("public")),
        "cover": {"id": first.get("id"), "elements": first.get("elements", []), "background": first.get("background")} if first else None, "theme_data": p.get("theme_data")}


async def get_pres(pid, user, need="view"):
    p = await db.presentations.find_one({"presentation_id": pid, "deleted": {"$ne": True}}, {"_id": 0})
    if not p:
        raise HTTPException(404, "Presentation not found")
    if p["user_id"] == user["user_id"]:
        return p
    perm = next((x for x in p.get("permissions", []) if x["email"] == user["email"]), None)
    if need == "owner" or not perm or (need == "edit" and perm["role"] != "edit"):
        raise HTTPException(403, "You do not have access to this presentation")
    return p


async def _start_job(user, pid, settings, doc_ids):
    job = P.new_job_doc(user["user_id"], pid, settings, doc_ids)
    await db.generation_jobs.insert_one(job)
    await db.presentations.update_one({"presentation_id": pid}, {"$set": {"job_id": job["job_id"], "status": "generating"}})
    asyncio.create_task(P.run_job(job["job_id"]))
    return job["job_id"]


@router.post("/presentations")
async def create(body: CreateIn, user=Depends(get_current_user)):
    rate_limit(user["user_id"], "gen", 6, 60)
    n = await db.documents.count_documents({"document_id": {"$in": body.document_ids}, "user_id": user["user_id"], "status": "extracted"})
    if not body.document_ids or n == 0:
        raise HTTPException(400, "Select at least one successfully extracted document")
    s = body.settings
    s["theme"] = T.resolve_theme(s.get("theme", "modern_minimal"))
    pid = new_id("pres")
    await db.presentations.insert_one({"presentation_id": pid, "user_id": user["user_id"], "title": s.get("title") or "Untitled presentation", "subtitle": s.get("subtitle", ""),
                                       "status": "generating", "settings": s, "theme": s["theme"], "theme_data": T.palette(s["theme"], s.get("topic", "")), "slides": [],
                                       "document_ids": body.document_ids, "share": {"public": False, "token": None}, "permissions": [], "created_at": now_iso(), "updated_at": now_iso()})
    job_id = await _start_job(user, pid, s, body.document_ids)
    return {"presentation_id": pid, "job_id": job_id}


@router.get("/presentations")
async def list_pres(q: str = "", status: str = "", sort: str = "updated", user=Depends(get_current_user)):
    flt = {"$or": [{"user_id": user["user_id"]}, {"permissions.email": user["email"]}], "deleted": {"$ne": True}}
    if status:
        flt["status"] = status
    if q:
        flt["title"] = {"$regex": re.escape(q), "$options": "i"}
    key = {"updated": ("updated_at", -1), "created": ("created_at", -1), "title": ("title", 1)}.get(sort, ("updated_at", -1))
    items = await db.presentations.find(flt, {"_id": 0, "slides.segment_text": 0, "slides.sources": 0}).sort(*key).to_list(300)
    return [_brief(p) for p in items]


@router.get("/presentations/{pid}")
async def get_one(pid: str, user=Depends(get_current_user)):
    p = await get_pres(pid, user)
    p["can_edit"] = p["user_id"] == user["user_id"] or any(x["email"] == user["email"] and x["role"] == "edit" for x in p.get("permissions", []))
    p["is_owner"] = p["user_id"] == user["user_id"]
    return p


@router.put("/presentations/{pid}")
async def save(pid: str, body: SaveIn, user=Depends(get_current_user)):
    p = await get_pres(pid, user, "edit")
    upd = {"updated_at": now_iso()}
    for k in ("title", "subtitle", "slides", "theme_data"):
        v = getattr(body, k)
        if v is not None:
            upd[k] = v
    if body.slides is not None and p.get("status") in ("draft", "failed"):
        upd["status"] = "completed"
    await db.presentations.update_one({"presentation_id": pid}, {"$set": upd})
    if body.version_label:
        cur = await db.presentations.find_one({"presentation_id": pid}, {"_id": 0})
        await db.versions.insert_one({"version_id": new_id("ver"), "presentation_id": pid, "user_id": user["user_id"], "label": body.version_label[:60],
                                      "slides": cur["slides"], "theme": cur.get("theme"), "theme_data": cur.get("theme_data"), "created_at": now_iso()})
    return {"ok": True, "updated_at": upd["updated_at"]}


@router.post("/presentations/{pid}/duplicate")
async def duplicate(pid: str, user=Depends(get_current_user)):
    p = await get_pres(pid, user)
    p = {**p, "presentation_id": new_id("pres"), "user_id": user["user_id"], "title": f"{p['title']} (copy)", "share": {"public": False, "token": None},
         "permissions": [], "created_at": now_iso(), "updated_at": now_iso()}
    p.pop("can_edit", None)
    await db.presentations.insert_one(p)
    return _brief(p)


@router.delete("/presentations/{pid}")
async def delete(pid: str, user=Depends(get_current_user)):
    await get_pres(pid, user, "owner")
    await db.presentations.update_one({"presentation_id": pid}, {"$set": {"deleted": True, "share": {"public": False, "token": None}}})
    await db.media_assets.update_many({"presentation_id": pid}, {"$set": {"is_deleted": True}})
    return {"ok": True}


@router.get("/jobs/{job_id}")
async def job_status(job_id: str, user=Depends(get_current_user)):
    j = await db.generation_jobs.find_one({"job_id": job_id, "user_id": user["user_id"]}, {"_id": 0, "settings": 0})
    if not j:
        raise HTTPException(404, "Job not found")
    return j


@router.post("/jobs/{job_id}/cancel")
async def cancel(job_id: str, user=Depends(get_current_user)):
    r = await db.generation_jobs.update_one({"job_id": job_id, "user_id": user["user_id"], "status": {"$in": ["queued", "running"]}}, {"$set": {"cancel_requested": True}})
    return {"ok": bool(r.matched_count)}


@router.post("/jobs/{job_id}/retry")
async def retry(job_id: str, user=Depends(get_current_user)):
    j = await db.generation_jobs.find_one({"job_id": job_id, "user_id": user["user_id"]}, {"_id": 0})
    if not j or j["status"] not in ("failed", "cancelled"):
        raise HTTPException(400, "Only failed or cancelled jobs can be retried")
    return {"job_id": await _start_job(user, j["presentation_id"], j["settings"], j["document_ids"])}


@router.post("/presentations/{pid}/regenerate")
async def regenerate_all(pid: str, body: Optional[dict] = None, user=Depends(get_current_user)):
    p = await get_pres(pid, user, "edit")
    rate_limit(user["user_id"], "gen", 6, 60)
    s = {**p.get("settings", {}), **(body or {}).get("settings", {})}
    if p.get("slides"):
        await db.versions.insert_one({"version_id": new_id("ver"), "presentation_id": pid, "user_id": user["user_id"], "label": "Before regeneration", "slides": p["slides"],
                                      "theme": p.get("theme"), "theme_data": p.get("theme_data"), "created_at": now_iso()})
    await db.presentations.update_one({"presentation_id": pid}, {"$set": {"settings": s}})
    return {"job_id": await _start_job(user, pid, s, p["document_ids"])}


def _body_lines(slide):
    lines = [l.strip() for e in slide.get("elements", []) if e["type"] == "text" and e.get("role") == "body" for l in (e.get("content") or "").split("\n") if l.strip()]
    return lines or [b["text"] for b in slide.get("bullets", [])]


def _sync_bullets(slide):
    old = slide.get("bullets", [])
    lines = _body_lines(slide)
    slide["bullets"] = [{**(old[i] if i < len(old) else {}), "text": l} for i, l in enumerate(lines)]
    t = next((e.get("content") for e in slide.get("elements", []) if e.get("role") == "title"), None)
    if t:
        slide["title"] = t
    return slide


@router.post("/presentations/{pid}/slides/{sid}/layout")
async def change_layout(pid: str, sid: str, body: SlideCmd, user=Depends(get_current_user)):
    p = await get_pres(pid, user, "edit")
    slide = _sync_bullets(copy.deepcopy(body.slide))
    lay = body.layout if body.layout in L.LAYOUTS else "text"
    if lay in ("chart", "statistics") and not slide.get("chart"):
        raise HTTPException(400, "This slide has no numerical data from the source, so a chart cannot be created without inventing values")
    if lay in ("timeline", "process", "diagram"):
        slide["diagram"] = {"nodes": [L._short(b["text"]) for b in slide["bullets"]][:6], "center": slide["title"]}
    if lay in ("image_text", "full_image") and not slide.get("image"):
        slide["image"] = next(({k: e.get(k) for k in ("asset_id", "url", "alt", "caption", "prompt", "fit", "attribution")} for e in slide["elements"] if e["type"] == "image"), None)
    slide["layout"] = lay
    slide["elements"] = L.build_elements(slide, lay, p["theme_data"])
    return slide


@router.post("/presentations/{pid}/slides/{sid}/regenerate")
async def regenerate_slide(pid: str, sid: str, body: SlideCmd, user=Depends(get_current_user)):
    p = await get_pres(pid, user, "edit")
    rate_limit(user["user_id"], "ai", 20, 60)
    slide = copy.deepcopy(body.slide or next((s for s in p["slides"] if s["id"] == sid), None))
    if not slide:
        raise HTTPException(404, "Slide not found")
    st = {**p.get("settings", {})}
    srcs = [s["text"] for s in slide.get("sources", []) if s.get("text")] or [b["text"] for b in slide.get("bullets", [])]
    plan = {"kind": "content", "title": slide["title"], "bullets": [{"text": t, "source_sid": (slide.get("sources") or [{}] * len(srcs))[i].get("sentence_id") if i < len(slide.get("sources", [])) else None} for i, t in enumerate(srcs)], "takeaway": slide.get("takeaway", "")}
    if body.instruction:
        st["purpose"] = f"{st.get('purpose', '')}; extra instruction: {body.instruction[:300]}"
    try:
        r = (await G.rewrite_slides([plan], st)).get(0)
    except ai.AIUnavailable as e:
        raise HTTPException(503, str(e))
    if not r:
        raise HTTPException(502, "AI did not return a slide")
    slide["title"] = r.get("title") or slide["title"]
    slide["bullets"] = [{"text": b["text"], "source_sid": None, "supplementary": bool(b.get("supplementary"))} for b in r.get("bullets", []) if isinstance(b, dict) and b.get("text")] or slide["bullets"]
    slide["takeaway"] = r.get("takeaway") or slide.get("takeaway")
    slide["ai"] = {"rewritten": True, "regenerated_at": now_iso()}
    slide["elements"] = L.build_elements(slide, slide["layout"] if slide["layout"] != "custom" else "text", p["theme_data"])
    return slide


@router.post("/presentations/{pid}/assistant")
async def assistant(pid: str, body: AssistIn, user=Depends(get_current_user)):
    p = await get_pres(pid, user, "edit")
    rate_limit(user["user_id"], "ai", 20, 60)
    slides = body.slides or p["slides"]
    if not 0 <= body.slide_index < len(slides):
        raise HTTPException(400, "Invalid slide index")
    slide = _sync_bullets(copy.deepcopy(slides[body.slide_index]))
    try:
        r = await G.assistant(slide, body.command[:500], p.get("settings", {}), [f"{i}: {s['title']}" for i, s in enumerate(slides)])
    except ai.AIUnavailable as e:
        raise HTTPException(503, str(e))
    action = r.get("action", "update_slide")
    result = {"action": action, "explanation": r.get("explanation", "")}
    if action == "reorder":
        order = [i for i in r.get("order", []) if isinstance(i, int) and 0 <= i < len(slides)]
        if sorted(order) != list(range(len(slides))):
            raise HTTPException(502, "AI returned an invalid slide order")
        result["order"] = order
        result["titles"] = [slides[i]["title"] for i in order]
    else:
        new = slide if action != "add_slide" else {"id": f"slide_{uuid.uuid4().hex[:8]}", "kind": "content", "sources": [], "segment_text": slide.get("segment_text", ""), "transition": slide.get("transition", "fade"), "background": None, "image": None, "chart": None}
        new["title"] = r.get("title") or slide["title"]
        if r.get("bullets"):
            new["bullets"] = [{"text": str(b)} for b in r["bullets"] if str(b).strip()]
        new.setdefault("bullets", slide["bullets"])
        if r.get("notes"):
            new["notes"] = r["notes"]
        lay = r.get("layout") if r.get("layout") in L.LAYOUTS else (slide.get("layout") if action != "add_slide" else "text")
        if lay in ("chart", "statistics") and not new.get("chart"):
            lay = "text"
        if lay in ("timeline", "process", "diagram"):
            new["diagram"] = {"nodes": [L._short(b["text"]) for b in new["bullets"]][:6], "center": new["title"]}
        if action == "add_image" or r.get("image_prompt"):
            try:
                data = await ai.generate_image(f"{p['theme_data']['image_style']}. {r.get('image_prompt') or new['title']}. No text or letters.")
                aid = await G.store_image(user["user_id"], data, r.get("image_prompt"), pid, alt=f"Illustration for {new['title']}")
                new["image"] = {"asset_id": aid, "url": f"/api/assets/{aid}", "alt": f"Illustration for {new['title']}", "prompt": r.get("image_prompt"), "fit": "cover", "attribution": "AI-generated (Gemini Nano Banana)"}
                lay = "image_text" if lay not in ("image_text", "full_image", "title") else lay
            except ai.AIUnavailable as e:
                raise HTTPException(503, str(e))
        new["layout"] = lay or "text"
        new["ai"] = {"rewritten": True, "assistant_command": body.command[:200]}
        new["elements"] = L.build_elements(new, new["layout"], p["theme_data"])
        result["slide"] = new
    await db.assistant_messages.insert_one({"presentation_id": pid, "user_id": user["user_id"], "slide_index": body.slide_index, "command": body.command[:500], "action": action, "explanation": result["explanation"], "created_at": now_iso()})
    return result


def restyle(slides, old, new):
    cmap = {old.get(k): new.get(k) for k in ("heading", "body", "accent", "accent2", "surface", "bg") if old.get(k)}
    fmap = {old.get("heading_font"): new["heading_font"], old.get("body_font"): new["body_font"]}
    for s in slides:
        s["transition"] = new.get("transition", s.get("transition"))
        if s.get("background") in cmap:
            s["background"] = None
        for e in s.get("elements", []):
            st = e.setdefault("style", {})
            for k in ("color", "fill", "color2", "text"):
                if st.get(k) in cmap:
                    st[k] = cmap[st[k]]
            if e["type"] == "text":
                st["fontFamily"] = new["heading_font"] if e.get("role") in ("title", "stat") else fmap.get(st.get("fontFamily"), new["body_font"])
                if e.get("role") == "title":
                    st["color"] = new["heading"]
                elif e.get("role") in ("body", "subtitle"):
                    st["color"] = new["body"]
    return slides


@router.post("/presentations/{pid}/theme")
async def change_theme(pid: str, body: ThemeIn, user=Depends(get_current_user)):
    p = await get_pres(pid, user, "edit")
    key = T.resolve_theme(body.theme)
    new = T.palette(key, p.get("settings", {}).get("topic") or p["title"])
    if body.overrides:
        new.update({k: v for k, v in body.overrides.items() if k in ("bg", "heading", "body", "accent", "surface", "heading_font", "body_font", "transition") and isinstance(v, str)})
    slides = restyle(copy.deepcopy(body.slides or p["slides"]), p["theme_data"], new)
    return {"theme": key, "theme_data": new, "slides": slides}


@router.get("/themes")
async def themes():
    disabled = (await db.settings.find_one({"key": "themes"}, {"_id": 0}) or {}).get("disabled", [])
    return [{"key": k, **v} for k, v in T.THEMES.items() if k not in disabled]


@router.get("/presentations/{pid}/versions")
async def versions(pid: str, user=Depends(get_current_user)):
    await get_pres(pid, user)
    items = await db.versions.find({"presentation_id": pid}, {"_id": 0, "slides": 0}).sort("created_at", -1).to_list(100)
    for v in items:
        doc = await db.versions.find_one({"version_id": v["version_id"]}, {"_id": 0, "slides.title": 1})
        v["slide_count"] = len(doc.get("slides", []))
    return items


@router.post("/presentations/{pid}/versions/{vid}/restore")
async def restore(pid: str, vid: str, user=Depends(get_current_user)):
    p = await get_pres(pid, user, "edit")
    v = await db.versions.find_one({"version_id": vid, "presentation_id": pid}, {"_id": 0})
    if not v:
        raise HTTPException(404, "Version not found")
    await db.versions.insert_one({"version_id": new_id("ver"), "presentation_id": pid, "user_id": user["user_id"], "label": "Before restore", "slides": p["slides"], "theme": p.get("theme"), "theme_data": p.get("theme_data"), "created_at": now_iso()})
    await db.presentations.update_one({"presentation_id": pid}, {"$set": {"slides": v["slides"], "theme": v.get("theme"), "theme_data": v.get("theme_data") or p["theme_data"], "updated_at": now_iso()}})
    return {"ok": True}


@router.get("/presentations/{pid}/analysis")
async def get_analysis(pid: str, user=Depends(get_current_user)):
    await get_pres(pid, user)
    return await db.analyses.find_one({"presentation_id": pid}, {"_id": 0}) or {}


@router.post("/presentations/{pid}/evaluate")
async def evaluate(pid: str, body: Optional[dict] = None, user=Depends(get_current_user)):
    p = await get_pres(pid, user)
    an = await db.analyses.find_one({"presentation_id": pid}, {"_id": 0, "keywords": 1})
    ev = await asyncio.to_thread(EV.evaluate, p, an)
    ev.update(evaluation_id=new_id("ev"), presentation_id=pid, label=(body or {}).get("label") or "Manual evaluation", created_at=now_iso())
    await db.evaluations.insert_one({**ev})
    ev.pop("_id", None)
    return ev


@router.get("/presentations/{pid}/evaluations")
async def evaluations(pid: str, user=Depends(get_current_user)):
    await get_pres(pid, user)
    return await db.evaluations.find({"presentation_id": pid}, {"_id": 0}).sort("created_at", -1).to_list(50)


@router.get("/presentations/{pid}/compare")
async def compare_versions(pid: str, a: str, b: str = "current", user=Depends(get_current_user)):
    p = await get_pres(pid, user)
    an = await db.analyses.find_one({"presentation_id": pid}, {"_id": 0, "keywords": 1})
    va = await db.versions.find_one({"version_id": a, "presentation_id": pid}, {"_id": 0})
    vb = p if b == "current" else await db.versions.find_one({"version_id": b, "presentation_id": pid}, {"_id": 0})
    if not va or not vb:
        raise HTTPException(404, "Version not found")
    ea = EV.evaluate({**p, "slides": va["slides"]}, an)
    eb = EV.evaluate({**p, "slides": vb["slides"]}, an)
    return {"a": {"label": va.get("label"), "slides": len(va["slides"]), "overall": ea["overall"]}, "b": {"label": vb.get("label", "Current"), "slides": len(vb["slides"]), "overall": eb["overall"]}, **EV.compare(ea, eb)}


@router.get("/presentations/{pid}/similarity")
async def similarity(pid: str, user=Depends(get_current_user)):
    p = await get_pres(pid, user)
    docs = await db.documents.find({"document_id": {"$in": p.get("document_ids", [])}}, {"_id": 0, "extracted.text": 1}).to_list(20)
    from nlp.preprocess import sentences
    sents = [s for d in docs for s in sentences(d.get("extracted", {}).get("text", ""))]
    return EV.similarity_report(p["slides"], sents)


def _cloze(slides, kind):
    import random
    rnd = random.Random(7)
    items = []
    kws = list({k for s in slides for k in s.get("keywords", [])})
    for s in slides:
        if s.get("kind") != "content":
            continue
        for b in s.get("bullets", [])[:2]:
            k = next((k for k in s.get("keywords", []) if k in b["text"].lower()), None)
            if not k:
                continue
            q = re.sub(re.escape(k), "_____", b["text"], flags=re.I)
            if kind == "quiz":
                opts = [k] + rnd.sample([x for x in kws if x != k], min(3, len(kws) - 1))
                rnd.shuffle(opts)
                items.append({"question": q, "options": opts, "answer": opts.index(k), "explanation": b["text"], "slide": s["title"]})
            else:
                items.append({"front": q, "back": k, "slide": s["title"]})
    return {"items": items[:10]}


@router.post("/presentations/{pid}/study/{kind}")
async def study(pid: str, kind: str, offline: bool = False, user=Depends(get_current_user)):
    if kind not in ("quiz", "flashcards"):
        raise HTTPException(400, "kind must be quiz or flashcards")
    p = await get_pres(pid, user)
    if offline or p.get("settings", {}).get("offline_mode"):
        data, method = _cloze(p["slides"], kind), "NLP cloze generation (offline)"
    else:
        rate_limit(user["user_id"], "ai", 20, 60)
        try:
            data, method = await G.study_material(p["slides"], kind, p.get("settings", {})), "LLM grounded on slides"
        except ai.AIUnavailable as e:
            raise HTTPException(503, str(e))
    await db.study_sets.update_one({"presentation_id": pid, "kind": kind}, {"$set": {"items": data.get("items", []), "method": method, "created_at": now_iso()}}, upsert=True)
    return {"kind": kind, "method": method, "items": data.get("items", [])}


@router.post("/presentations/{pid}/slides/{sid}/narration")
async def narration(pid: str, sid: str, body: Optional[dict] = None, user=Depends(get_current_user)):
    p = await get_pres(pid, user, "edit")
    rate_limit(user["user_id"], "ai", 20, 60)
    slide = next((s for s in p["slides"] if s["id"] == sid), None)
    text = (body or {}).get("text") or (slide or {}).get("notes")
    if not text:
        raise HTTPException(400, "Slide has no speaker notes to narrate")
    try:
        audio = await ai.synthesize_speech(text, (body or {}).get("voice", "nova"))
    except ai.AIUnavailable as e:
        raise HTTPException(503, str(e))
    aid = new_id("asset")
    res = await put_object(f"audio/{user['user_id']}/{aid}.mp3", audio, "audio/mpeg")
    await db.media_assets.insert_one({"asset_id": aid, "user_id": user["user_id"], "presentation_id": pid, "storage_path": res["path"], "content_type": "audio/mpeg", "size": len(audio), "origin": "tts", "is_deleted": False, "created_at": now_iso()})
    await db.presentations.update_one({"presentation_id": pid, "slides.id": sid}, {"$set": {"slides.$.audio_url": f"/api/assets/{aid}"}})
    return {"audio_url": f"/api/assets/{aid}"}


@router.post("/presentations/{pid}/export/{fmt}")
async def export(pid: str, fmt: str, user=Depends(get_current_user)):
    p = await get_pres(pid, user)
    if fmt not in ("pptx", "pdf", "html"):
        raise HTTPException(400, "Format must be pptx, pdf or html")
    if not p.get("slides"):
        raise HTTPException(400, "Presentation has no slides")
    images = await XP.load_images(p["slides"])
    if fmt == "pptx":
        data = await asyncio.to_thread(XP.to_pptx, p, images)
        check, ctype = XP.validate_pptx(data), "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    elif fmt == "pdf":
        data = await asyncio.to_thread(XP.to_pdf, p, images)
        check, ctype = XP.validate_pdf(data), "application/pdf"
    else:
        data = (await asyncio.to_thread(XP.to_html, p, images)).encode()
        check, ctype = {"valid": True, "slides": len(p["slides"])}, "text/html"
    if check["slides"] != len(p["slides"]):
        raise HTTPException(500, "Export validation failed: slide count mismatch")
    await db.exported_files.insert_one({"export_id": new_id("exp"), "presentation_id": pid, "user_id": user["user_id"], "format": fmt, "size": len(data), "validation": check, "created_at": now_iso()})
    name = re.sub(r"[^\w\- ]", "", p["title"])[:60].strip() or "presentation"
    return Response(content=data, media_type=ctype, headers={"Content-Disposition": f'attachment; filename="{name}.{fmt}"', "X-Export-Validation": f"valid;slides={check['slides']}"})


@router.post("/presentations/{pid}/share")
async def share(pid: str, body: ShareIn, request: Request, user=Depends(get_current_user)):
    p = await get_pres(pid, user, "owner")
    sh = p.get("share") or {}
    if body.public is not None:
        sh = {"public": body.public, "token": sh.get("token") or secrets.token_urlsafe(16)}
    perms = p.get("permissions", [])
    sent = None
    if body.invite_email:
        email = body.invite_email.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise HTTPException(400, "Invalid email")
        rate_limit(user["user_id"], "invite", 10, 3600)
        perms = [x for x in perms if x["email"] != email] + [{"email": email, "role": "edit" if body.role == "edit" else "view", "added_at": now_iso()}]
        origin = request.headers.get("origin") or ""
        if origin.startswith("https://"):
            from html import escape
            link = f"{origin}/editor/{pid}" if body.role == "edit" else f"{origin}/review/{pid}"
            html = (f'<table role="presentation" width="100%"><tr><td style="padding:24px;font-family:Arial,sans-serif;color:#0F172A">'
                    f'<p>{escape(user["name"])} invited you to {"edit" if body.role == "edit" else "view"} the presentation <strong>{escape(p["title"])}</strong> on {escape(EMAIL_FROM_NAME)}.</p>'
                    f'<p><a href="{escape(link)}" style="background:#4F46E5;color:#fff;padding:10px 18px;border-radius:10px;text-decoration:none">Open presentation</a></p>'
                    f'<p style="font-size:12px;color:#888">Sign in with Google using this email address. Sent by {escape(EMAIL_FROM_NAME)}. We never ask for your password by email.</p></td></tr></table>')
            sent = await send_email(to=email, subject=f"{user['name']} shared a presentation with you", html=html)
    if body.remove_email:
        perms = [x for x in perms if x["email"] != body.remove_email.lower()]
    await db.presentations.update_one({"presentation_id": pid}, {"$set": {"share": sh, "permissions": perms}})
    return {"share": sh, "permissions": perms, "email_id": sent}


@router.get("/shared/{token}")
async def shared(token: str):
    p = await db.presentations.find_one({"share.token": token, "share.public": True, "deleted": {"$ne": True}}, {"_id": 0, "permissions": 0, "slides.sources": 0, "slides.segment_text": 0})
    if not p:
        raise HTTPException(404, "This presentation is private or does not exist")
    return {k: p.get(k) for k in ("presentation_id", "title", "subtitle", "slides", "theme_data")}


@router.post("/shared/{token}/events")
async def shared_event(token: str, body: EventIn):
    p = await db.presentations.find_one({"share.token": token, "share.public": True}, {"_id": 0, "presentation_id": 1})
    if not p:
        raise HTTPException(404, "Not found")
    await db.analytics.insert_one({"presentation_id": p["presentation_id"], "slide_index": body.slide_index, "seconds": max(0, min(body.seconds, 3600)), "session": body.session[:40], "feedback": body.feedback, "created_at": now_iso()})
    return {"ok": True}


@router.get("/presentations/{pid}/analytics")
async def analytics(pid: str, user=Depends(get_current_user)):
    await get_pres(pid, user, "owner")
    rows = await db.analytics.find({"presentation_id": pid}, {"_id": 0}).to_list(5000)
    per = defaultdict(lambda: {"views": 0, "seconds": 0.0})
    for r in rows:
        per[r["slide_index"]]["views"] += 1
        per[r["slide_index"]]["seconds"] += r["seconds"]
    fb = [r["feedback"] for r in rows if r.get("feedback")]
    return {"sessions": len({r["session"] for r in rows}), "total_seconds": round(sum(r["seconds"] for r in rows), 1), "avg_feedback": round(sum(fb) / len(fb), 2) if fb else None,
            "slides": [{"slide_index": k, **v, "seconds": round(v["seconds"], 1)} for k, v in sorted(per.items())],
            "notice": "Collected only from public share-link viewers, who are shown a notice."}


@router.get("/presentations/{pid}/comments")
async def comments(pid: str, user=Depends(get_current_user)):
    await get_pres(pid, user)
    return await db.comments.find({"presentation_id": pid}, {"_id": 0}).sort("created_at", 1).to_list(500)


@router.post("/presentations/{pid}/comments")
async def add_comment(pid: str, body: CommentIn, user=Depends(get_current_user)):
    await get_pres(pid, user)
    c = {"comment_id": new_id("cm"), "presentation_id": pid, "slide_id": body.slide_id, "user_id": user["user_id"], "author": user["name"], "picture": user.get("picture"),
         "text": body.text.strip()[:1000], "kind": "suggestion" if body.kind == "suggestion" else "comment", "resolved": False, "created_at": now_iso()}
    await db.comments.insert_one({**c})
    return c


@router.patch("/presentations/{pid}/comments/{cid}")
async def resolve_comment(pid: str, cid: str, user=Depends(get_current_user)):
    await get_pres(pid, user, "edit")
    await db.comments.update_one({"comment_id": cid, "presentation_id": pid}, {"$set": {"resolved": True}})
    return {"ok": True}


@router.post("/assets/upload")
async def upload_asset(file: UploadFile = File(...), presentation_id: Optional[str] = None, user=Depends(get_current_user)):
    data = await file.read()
    if not (file.content_type or "").startswith("image/") or len(data) > 8 * 1024 * 1024:
        raise HTTPException(400, "Upload an image under 8 MB")
    aid = await G.store_image(user["user_id"], data, None, presentation_id, origin="user_upload", mime=file.content_type, alt=file.filename)
    return {"asset_id": aid, "url": f"/api/assets/{aid}"}


@router.get("/assets/{aid}")
async def asset(aid: str, share: Optional[str] = None, user=Depends(optional_user)):
    a = await db.media_assets.find_one({"asset_id": aid, "is_deleted": False}, {"_id": 0})
    if not a:
        raise HTTPException(404, "Asset not found")
    allowed = user and a["user_id"] == user["user_id"]
    if not allowed and a.get("presentation_id"):
        p = await db.presentations.find_one({"presentation_id": a["presentation_id"]}, {"_id": 0, "share": 1, "permissions": 1, "user_id": 1})
        if p and ((share and p.get("share", {}).get("public") and p["share"].get("token") == share) or (user and any(x["email"] == user["email"] for x in p.get("permissions", [])))):
            allowed = True
    if not allowed:
        raise HTTPException(403, "Not allowed")
    data, ctype = await get_object(a["storage_path"])
    return Response(content=data, media_type=a.get("content_type") or ctype, headers={"Cache-Control": "private, max-age=86400"})


@router.get("/ai/status")
async def ai_status(user=Depends(get_current_user)):
    return ai.status()


@router.get("/usage")
async def usage(user=Depends(get_current_user)):
    uid = user["user_id"]
    return {"presentations": await db.presentations.count_documents({"user_id": uid, "deleted": {"$ne": True}}),
            "documents": await db.documents.count_documents({"user_id": uid, "deleted": {"$ne": True}}),
            "jobs": await db.generation_jobs.count_documents({"user_id": uid}), "exports": await db.exported_files.count_documents({"user_id": uid}),
            "images": await db.media_assets.count_documents({"user_id": uid, "content_type": {"$regex": "^image"}})}


@router.delete("/account/data")
async def delete_my_data(user=Depends(get_current_user)):
    uid = user["user_id"]
    await db.presentations.update_many({"user_id": uid}, {"$set": {"deleted": True, "share": {"public": False, "token": None}}})
    await db.documents.update_many({"user_id": uid}, {"$set": {"deleted": True, "extracted": {"blocks": [], "text": ""}}})
    await db.media_assets.update_many({"user_id": uid}, {"$set": {"is_deleted": True}})
    return {"ok": True}
