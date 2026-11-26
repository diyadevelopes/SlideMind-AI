"""Generative layer: LLM rewriting, notes, assistant, study material, images. Grounded on extracted source text."""
import asyncio
import re
from core import ai
from core.db import db, new_id, now_iso
from core.storage import put_object
from nlp.analysis import embed

LANG_NAMES = {"en": "English", "hi": "Hindi", "es": "Spanish", "fr": "French", "de": "German", "ta": "Tamil", "te": "Telugu", "bn": "Bengali", "mr": "Marathi"}
AUDIENCE_DESC = {"school": "school students (simple words, concrete examples)", "university": "university students", "researchers": "researchers (precise, technical)",
                 "professors": "professors (rigorous, concise)", "business": "business professionals (outcome-focused)", "general": "a general audience (plain language)",
                 "beginners": "beginners", "technical": "a technical audience"}
WORD_LIMIT = {"concise": 14, "balanced": 20, "detailed": 28}

GROUNDING_RULES = ("Rules: use ONLY facts present in the provided source sentences. Never invent numbers, names, dates, citations or page numbers. "
                   "If you add a short clarifying explanation that is not in the source, set supplementary=true for that bullet. Return strict JSON only.")


def _audience(settings):
    a = settings.get("audience", "general")
    return settings.get("custom_audience") or AUDIENCE_DESC.get(a, a)


def compress(sentence: str, limit: int) -> str:
    s = re.sub(r"\s*\([^)]{0,60}\)", "", sentence).strip()
    words = s.split()
    if len(words) <= limit:
        return s.rstrip(".")
    cut = " ".join(words[:limit])
    m = re.search(r"^(.{25,}?)[,;:]\s", cut)
    return (m.group(1) if m else cut).rstrip(",;: ") + ("" if m else "…")


async def rewrite_slides(plans, settings):
    lang = LANG_NAMES.get(settings.get("language", "en"), settings.get("language", "en"))
    items = [{"i": i, "kind": p["kind"], "title": p["title"], "sources": [b["text"] for b in p["bullets"]], "takeaway": p.get("takeaway", "")} for i, p in enumerate(plans) if p["kind"] in ("content", "summary", "conclusion")]
    sys = f"You are an expert presentation writer. Write slides for {_audience(settings)} with purpose '{settings.get('purpose', 'educational')}', in {lang}. Keep technical terms accurate (keep English technical terms in brackets when translating). {GROUNDING_RULES}"
    prompt = (f"Rewrite each slide into a short title (<= 8 words) and bullet points of at most {WORD_LIMIT[settings.get('density', 'balanced')]} words each. "
              "Keep one bullet per source sentence where possible and give src = index of the source sentence used. Also give a one-sentence takeaway.\n"
              'Return {"slides":[{"i":0,"title":"...","bullets":[{"text":"...","src":0,"supplementary":false}],"takeaway":"..."}]}\n\nSLIDES:\n' + str(items))
    data = await ai.complete_json(sys, prompt)
    return {s["i"]: s for s in data.get("slides", []) if isinstance(s, dict) and "i" in s}


async def speaker_notes(slides, settings):
    lang = LANG_NAMES.get(settings.get("language", "en"), "English")
    items = [{"i": i, "title": s["title"], "points": [b["text"] for b in s.get("bullets", [])], "source": s.get("segment_text", "")[:900]} for i, s in enumerate(slides)]
    sys = f"You write speaker notes in {lang} for {_audience(settings)}. Each note: 60-120 words, conversational, explains the slide using the source. {GROUNDING_RULES}"
    data = await ai.complete_json(sys, 'Return {"notes":[{"i":0,"notes":"..."}]}\n\n' + str(items))
    return {n["i"]: n["notes"] for n in data.get("notes", []) if isinstance(n, dict)}


async def abstractive_summary(extractive: list, settings):
    lang = LANG_NAMES.get(settings.get("language", "en"), "English")
    data = await ai.complete_json(f"You summarise documents faithfully in {lang}. {GROUNDING_RULES}",
                                  'Write an abstractive executive summary (80-130 words) and 4 key points from these top-ranked source sentences. Return {"summary":"...","points":["..."]}\n\n' + "\n".join(extractive))
    return data


async def store_image(user_id, data: bytes, prompt, presentation_id=None, origin="ai_generated", mime="image/png", alt=""):
    aid = new_id("asset")
    ext = "png" if "png" in mime else ("jpg" if "jpeg" in mime else mime.split("/")[-1])
    res = await put_object(f"assets/{user_id}/{aid}.{ext}", data, mime)
    await db.media_assets.insert_one({"asset_id": aid, "user_id": user_id, "presentation_id": presentation_id, "storage_path": res["path"], "content_type": mime,
                                      "size": len(data), "origin": origin, "prompt": prompt, "alt": alt, "is_deleted": False, "created_at": now_iso()})
    return aid


def image_prompt(plan, theme):
    kws = ", ".join(plan.get("keywords", [])[:4])
    return f"{theme['image_style']}. A presentation visual representing '{plan['title']}'. Key concepts: {kws}. Context: {plan.get('takeaway', '')[:200]}. Absolutely no text, letters or numbers in the image."


async def make_image(user_id, plan, theme, presentation_id):
    prompt = image_prompt(plan, theme)
    data = await ai.generate_image(prompt)
    aid = await store_image(user_id, data, prompt, presentation_id, alt=f"Illustration for {plan['title']}")
    emb, _, _ = embed([prompt, plan.get("segment_text", plan["title"])])
    rel = float(emb[0] @ emb[1]) if emb.shape[1] > 1 else 0.0
    return {"asset_id": aid, "url": f"/api/assets/{aid}", "alt": f"Illustration for {plan['title']}", "caption": "", "prompt": prompt,
            "fit": "cover", "attribution": "AI-generated (Gemini Nano Banana)", "relevance": round(rel, 3)}


async def images_for(user_id, plans, theme, presentation_id, limit=5):
    idx = sorted([i for i, p in enumerate(plans) if p["kind"] in ("content", "title")], key=lambda i: (plans[i]["kind"] != "title", -plans[i].get("score", 0)))[:limit]
    results = await asyncio.gather(*[make_image(user_id, plans[i], theme, presentation_id) for i in idx], return_exceptions=True)
    ok, errors = {}, []
    for i, r in zip(idx, results):
        if isinstance(r, Exception):
            errors.append(str(r)[:160])
        else:
            ok[i] = r
    return ok, errors


async def assistant(slide, command, settings, deck_titles):
    sys = (f"You are SlideMind's editing assistant for {_audience(settings)}. Apply the user's command. "
           "Allowed actions: update_slide (change title/bullets/notes/layout), add_slide (create a new slide, e.g. conclusion), reorder (deck order by slide indices), add_image (give image_prompt). "
           "Layouts: text, image_text, two_column, comparison, timeline, process, diagram, chart, statistics, conclusion. "
           "Never invent statistics or citations; use the slide's source text. Return strict JSON only.")
    prompt = ('Return {"action":"update_slide|add_slide|reorder|add_image","title":"...","bullets":["..."],"notes":"...","layout":"optional","order":[0,1],"image_prompt":"optional","explanation":"one sentence"}\n'
              f"COMMAND: {command}\nCURRENT SLIDE: {{'title': {slide.get('title')!r}, 'bullets': {[b['text'] for b in slide.get('bullets', [])]!r}, 'notes': {slide.get('notes', '')[:600]!r}, 'layout': {slide.get('layout')!r}}}\n"
              f"SOURCE TEXT: {slide.get('segment_text', '')[:2000]!r}\nDECK TITLES (index: title): {deck_titles!r}")
    return await ai.complete_json(sys, prompt)


async def study_material(slides, kind, settings):
    lang = LANG_NAMES.get(settings.get("language", "en"), "English")
    content = [{"title": s["title"], "points": [b["text"] for b in s.get("bullets", [])]} for s in slides if s.get("kind") in ("content", "summary")]
    if kind == "quiz":
        fmt = '{"items":[{"question":"...","options":["a","b","c","d"],"answer":0,"explanation":"...","slide":"title"}]}'
        ask = "Create 8 multiple-choice questions"
    else:
        fmt = '{"items":[{"front":"...","back":"...","slide":"title"}]}'
        ask = "Create 10 study flashcards"
    return await ai.complete_json(f"You create study material in {lang}. {GROUNDING_RULES}", f"{ask} strictly from these slides. Return {fmt}\n\n{content}")
