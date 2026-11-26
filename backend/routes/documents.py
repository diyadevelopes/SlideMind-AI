import asyncio
import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, Form
from pydantic import BaseModel
from core.auth import get_current_user
from core.config import MAX_UPLOAD_MB
from core.db import db, new_id, now_iso
from core.storage import put_object, get_object
from nlp import extract as X
from design import layout as L, themes as T

router = APIRouter(prefix="/documents", tags=["documents"])
ALLOWED = {"pdf": "application/pdf", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
           "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation", "txt": "text/plain", "md": "text/markdown",
           "srt": "text/plain", "vtt": "text/vtt", "mp3": "audio/mpeg", "wav": "audio/wav", "m4a": "audio/mp4",
           "ogg": "audio/ogg", "webm": "video/webm", "mp4": "video/mp4", "flac": "audio/flac"}
AUDIO_ALLOWED = {"mp3": "audio/mpeg", "wav": "audio/wav", "m4a": "audio/mp4", "ogg": "audio/ogg", "webm": "video/webm",
                 "mp4": "video/mp4", "flac": "audio/flac", "srt": "text/plain", "vtt": "text/vtt", "txt": "text/plain"}
MAGIC = {"pdf": b"%PDF", "docx": b"PK", "pptx": b"PK"}


class TextIn(BaseModel):
    title: str
    text: str


class UrlIn(BaseModel):
    urls: List[str]


def _summary(d):
    ex = d.get("extracted") or {}
    return {k: d.get(k) for k in ("document_id", "name", "kind", "size", "status", "error", "created_at", "source_url", "retrieved_at")} | {
        "stats": ex.get("stats"), "metadata": ex.get("metadata"), "preview": (ex.get("text") or "")[:600]}


async def _save(user, name, kind, extracted, size=0, storage_path=None, extra=None):
    doc = {"document_id": new_id("doc"), "user_id": user["user_id"], "name": name[:200], "kind": kind, "size": size, "storage_path": storage_path,
           "status": "extracted" if extracted["blocks"] else "empty", "extracted": extracted, "created_at": now_iso(), **(extra or {})}
    if extracted.get("metadata", {}).get("ocr_required"):
        doc["status"] = "ocr_required"
        doc["error"] = extracted["metadata"]["ocr_note"]
    await db.documents.insert_one(doc)
    return _summary(doc)


@router.post("/upload")
async def upload(files: List[UploadFile] = File(...), user=Depends(get_current_user)):
    if len(files) > 10:
        raise HTTPException(400, "Maximum 10 files per upload")
    out = []
    for f in files:
        ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
        if ext not in ALLOWED:
            out.append({"name": f.filename, "status": "rejected", "error": f"Unsupported format .{ext}. Allowed: PDF, DOCX, PPTX, TXT"})
            continue
        data = await f.read()
        if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
            out.append({"name": f.filename, "status": "rejected", "error": f"File exceeds {MAX_UPLOAD_MB} MB limit"})
            continue
        if ext in MAGIC and not data.startswith(MAGIC[ext]):
            out.append({"name": f.filename, "status": "rejected", "error": "File content does not match its extension"})
            continue
        try:
            extracted = await asyncio.to_thread(X.extract_file, f.filename, data)
        except Exception as e:
            out.append({"name": f.filename, "status": "failed", "error": f"Extraction failed: {str(e)[:200]}"})
            continue
        res = await put_object(f"uploads/{user['user_id']}/{uuid.uuid4().hex}.{ext}", data, ALLOWED[ext])
        out.append(await _save(user, f.filename, ext, extracted, len(data), res["path"]))
    return {"documents": out}


@router.post("/text")
async def paste_text(body: TextIn, user=Depends(get_current_user)):
    if len(body.text.strip()) < 50:
        raise HTTPException(400, "Please paste at least 50 characters")
    if len(body.text) > 500_000:
        raise HTTPException(400, "Text too long (max 500k characters)")
    return await _save(user, body.title or "Pasted text", "text", X.extract_text(body.text), len(body.text))


@router.post("/url")
async def import_urls(body: UrlIn, user=Depends(get_current_user)):
    if not body.urls or len(body.urls) > 5:
        raise HTTPException(400, "Provide 1–5 URLs")
    out = []
    for u in body.urls:
        try:
            ex = await X.fetch_url(u.strip())
            out.append(await _save(user, ex["metadata"].get("title") or u, "url", ex, len(ex["text"]), extra={"source_url": u, "retrieved_at": now_iso(), "origin": "external_web"}))
        except Exception as e:
            out.append({"name": u, "status": "failed", "error": str(e)[:200]})
    return {"documents": out}


@router.post("/audio")
async def audio(files: List[UploadFile] = File(...), topic: Optional[str] = Form(""), user=Depends(get_current_user)):
    if len(files) > 5:
        raise HTTPException(400, "Maximum 5 audio/video files per upload")
    out = []
    for f in files:
        ext = f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
        if ext not in AUDIO_ALLOWED:
            out.append({"name": f.filename, "status": "rejected", "error": f"Unsupported format .{ext}. Allowed: MP3, WAV, M4A, MP4, WEBM, OGG, FLAC, SRT, VTT"})
            continue
        data = await f.read()
        if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
            out.append({"name": f.filename, "status": "rejected", "error": f"File exceeds {MAX_UPLOAD_MB} MB limit"})
            continue
        try:
            extracted = await asyncio.to_thread(X.extract_audio, f.filename, data, topic or "")
        except Exception as e:
            out.append({"name": f.filename, "status": "failed", "error": f"Audio transcription failed: {str(e)[:200]}"})
            continue
        res = await put_object(f"uploads/{user['user_id']}/{uuid.uuid4().hex}.{ext}", data, AUDIO_ALLOWED[ext])
        out.append(await _save(user, f.filename, "audio", extracted, len(data), res["path"]))
    return {"documents": out}


@router.post("/youtube")
async def import_youtube(body: UrlIn, user=Depends(get_current_user)):
    if not body.urls or len(body.urls) > 5:
        raise HTTPException(400, "Provide 1–5 video URLs")
    out = []
    for u in body.urls:
        try:
            ex = await X.fetch_youtube_transcript(u.strip())
            out.append(await _save(user, ex["metadata"].get("title") or u, "youtube", ex, len(ex["text"]), extra={"source_url": u, "retrieved_at": now_iso(), "origin": "youtube_transcript"}))
        except Exception as e:
            out.append({"name": u, "status": "failed", "error": str(e)[:200]})
    return {"documents": out}


@router.get("")
async def list_docs(user=Depends(get_current_user)):
    docs = await db.documents.find({"user_id": user["user_id"], "deleted": {"$ne": True}}, {"_id": 0}).sort("created_at", -1).to_list(200)
    return [_summary(d) for d in docs]


@router.get("/{doc_id}")
async def get_doc(doc_id: str, user=Depends(get_current_user)):
    d = await db.documents.find_one({"document_id": doc_id, "user_id": user["user_id"], "deleted": {"$ne": True}}, {"_id": 0})
    if not d:
        raise HTTPException(404, "Document not found")
    return {**_summary(d), "blocks": d["extracted"]["blocks"][:800]}


@router.delete("/{doc_id}")
async def delete_doc(doc_id: str, user=Depends(get_current_user)):
    r = await db.documents.update_one({"document_id": doc_id, "user_id": user["user_id"]}, {"$set": {"deleted": True, "extracted": {"blocks": [], "text": ""}}})
    if not r.matched_count:
        raise HTTPException(404, "Document not found")
    return {"ok": True}


@router.post("/{doc_id}/convert")
async def pdf_to_ppt(doc_id: str, user=Depends(get_current_user)):
    """Reconstruct an existing PDF presentation as editable slides (text blocks + images keep their positions)."""
    import fitz
    from services.generation import store_image
    d = await db.documents.find_one({"document_id": doc_id, "user_id": user["user_id"]}, {"_id": 0})
    if not d or d["kind"] != "pdf" or not d.get("storage_path"):
        raise HTTPException(400, "Only uploaded PDF documents can be converted")
    data, _ = await get_object(d["storage_path"])
    pdf = fitz.open(stream=data, filetype="pdf")
    theme = T.palette("modern_minimal", d["name"])
    slides, notes = [], []
    for pno, page in enumerate(pdf, start=1):
        if pno > 60:
            notes.append("Only the first 60 pages were converted.")
            break
        sx, sy = 1280 / page.rect.width, 720 / page.rect.height
        els, title = [], None
        for b in page.get_text("dict")["blocks"]:
            x0, y0, x1, y1 = b["bbox"]
            box = dict(x=round(x0 * sx), y=round(y0 * sy), w=max(20, round((x1 - x0) * sx)), h=max(20, round((y1 - y0) * sy)))
            if b.get("type") == 0:
                spans = [sp for ln in b["lines"] for sp in ln["spans"] if sp["text"].strip()]
                if not spans:
                    continue
                text = "\n".join("".join(sp["text"] for sp in ln["spans"]) for ln in b["lines"]).strip()
                sp0 = spans[0]
                color = "#{:06X}".format(sp0.get("color", 0))
                size = round(sp0["size"] * min(sx, sy))
                title = title or (text if size >= 26 else None)
                els.append({"id": f"el_{uuid.uuid4().hex[:8]}", "type": "text", "content": text, "role": "body", "z": 2, **box,
                            "style": {"fontSize": size, "color": color, "bold": bool(sp0.get("flags", 0) & 16), "italic": bool(sp0.get("flags", 0) & 2), "underline": False, "align": "left", "fontFamily": "Inter", "lineHeight": 1.2, "list": False}})
            elif b.get("type") == 1 and b.get("image"):
                aid = await store_image(user["user_id"], b["image"], None, origin="pdf_extracted", mime=f"image/{b.get('ext', 'png')}", alt=f"Image from page {pno}")
                els.append({"id": f"el_{uuid.uuid4().hex[:8]}", "type": "image", "asset_id": aid, "url": f"/api/assets/{aid}", "alt": f"Image from page {pno}", "fit": "contain", "z": 1, **box, "style": {}})
        drawings = len(page.get_drawings())
        if drawings:
            notes.append(f"Page {pno}: {drawings} vector drawings (shapes/charts) could not be reconstructed as editable elements.")
        slides.append({"id": f"slide_{uuid.uuid4().hex[:8]}", "kind": "content", "title": (title or f"Page {pno}")[:80], "layout": "custom", "elements": els,
                       "bullets": [], "notes": "", "sources": [{"document_id": doc_id, "page": pno, "heading": None, "text": None}], "transition": "fade", "background": None, "ai": {"rewritten": False}})
    pid = new_id("pres")
    pres = {"presentation_id": pid, "user_id": user["user_id"], "title": d["name"].rsplit(".", 1)[0], "subtitle": "", "status": "completed", "settings": {"source": "pdf_to_ppt"},
            "theme": "modern_minimal", "theme_data": theme, "slides": slides, "document_ids": [doc_id], "share": {"public": False, "token": None}, "permissions": [],
            "conversion_notes": notes, "created_at": now_iso(), "updated_at": now_iso()}
    await db.presentations.insert_one(pres)
    return {"presentation_id": pid, "slides": len(slides), "notes": notes}
