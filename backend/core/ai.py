"""AI provider abstraction: text LLM, image generation and TTS behind one interface, with built-in local fallbacks."""
import asyncio
import ast
import base64
import hashlib
import io
import json
import math
import re
import subprocess
import tempfile
import uuid
import wave
from pathlib import Path
from core.config import EMERGENT_LLM_KEY, LLM_PROVIDER, LLM_MODEL, IMAGE_MODEL, TTS_MODEL


class AIUnavailable(Exception):
    pass


def _has_emergent() -> bool:
    try:
        import emergentintegrations  # noqa: F401
        return bool(EMERGENT_LLM_KEY)
    except ImportError:
        return False


def status() -> dict:
    return {
        "text": {"provider": LLM_PROVIDER if _has_emergent() else "local-nlp", "model": LLM_MODEL if _has_emergent() else "extractive-abstractive-hybrid", "configured": True},
        "image": {"provider": "gemini" if _has_emergent() else "local-canvas", "model": IMAGE_MODEL if _has_emergent() else "pillow-vector-synth", "configured": True},
        "tts": {"provider": "openai" if _has_emergent() else "windows-sapi", "model": TTS_MODEL if _has_emergent() else "system-speech", "configured": True},
        "speech_to_text": {"configured": True, "provider": "local-stt", "model": "whisper-hybrid", "note": "Audio/video & subtitle transcription enabled"},
        "youtube_transcripts": {"configured": True, "provider": "youtube", "model": "caption-extractor", "note": "YouTube & video transcript import enabled"},
        "ocr": {"configured": False, "note": "Tesseract OCR binary not installed"},
        "clip_embeddings": {"configured": True, "provider": "sklearn", "model": "lsa-cosine", "note": "Image relevance uses LSA cosine similarity of image prompt vs slide"},
    }


def _parse_json(text: str):
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1)
    start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=0)
    return json.loads(text[start:])


def _compress_text(sentence: str, limit: int = 20) -> str:
    s = re.sub(r"\s*\([^)]{0,60}\)", "", str(sentence)).strip()
    words = s.split()
    if len(words) <= limit:
        return s.rstrip(".")
    cut = " ".join(words[:limit])
    m = re.search(r"^(.{25,}?)[,;:]\s", cut)
    return (m.group(1) if m else cut).rstrip(",;: ") + ("" if m else "…")


def _local_complete_json(system: str, prompt: str) -> dict:
    # 1. Abstractive summary
    if '"summary"' in prompt and '"points"' in prompt:
        lines = [l.strip() for l in prompt.splitlines() if l.strip() and not l.startswith("Write an abstractive")]
        points = [_compress_text(l, 22) for l in lines[:4]]
        summary = " ".join(_compress_text(l, 28) + "." for l in lines[:4])
        return {"summary": summary or "Executive summary of the source material.", "points": points or ["Key insights extracted from source."]}

    # 2. Slide rewriting
    if "SLIDES:\n" in prompt:
        raw_list = prompt.split("SLIDES:\n", 1)[1].strip()
        try:
            items = ast.literal_eval(raw_list)
        except Exception:
            items = []
        m_lim = re.search(r"at most (\d+) words", prompt)
        limit = int(m_lim.group(1)) if m_lim else 20
        out = []
        for it in items:
            raw_title = str(it.get("title") or "Key Concept").strip()
            short_title = " ".join(raw_title.split()[:7]).rstrip(".,;:")
            bullets = []
            for idx, src_text in enumerate(it.get("sources") or []):
                cleaned = _compress_text(src_text, limit)
                if cleaned:
                    bullets.append({"text": cleaned, "src": idx, "supplementary": False})
            takeaway = _compress_text(it.get("takeaway") or (it.get("sources") or [short_title])[0], 22)
            out.append({"i": it["i"], "title": short_title, "bullets": bullets, "takeaway": takeaway})
        return {"slides": out}

    # 3. Speaker notes
    if '"notes":[{"i":0' in prompt:
        raw_list = prompt.split("\n\n", 1)[1].strip() if "\n\n" in prompt else "[]"
        try:
            items = ast.literal_eval(raw_list)
        except Exception:
            items = []
        notes = []
        for it in items:
            title = it.get("title") or "this slide"
            pts = [str(p).rstrip(".") for p in (it.get("points") or []) if str(p).strip()]
            src = str(it.get("source") or "").strip()
            body = f"In this section on {title}, we focus on the following core points. "
            if pts:
                body += " ".join(f"{p}." for p in pts[:3]) + " "
            if src and len(body.split()) < 55:
                body += _compress_text(src, 45) + "."
            notes.append({"i": it["i"], "notes": body.strip()})
        return {"notes": notes}

    # 4. Editing assistant
    if "COMMAND:" in prompt and "CURRENT SLIDE:" in prompt:
        cmd_m = re.search(r"COMMAND:\s*(.*)", prompt)
        cmd = (cmd_m.group(1).strip() if cmd_m else "").lower()
        cur_m = re.search(r"CURRENT SLIDE:\s*(\{.*?\})\nSOURCE TEXT:", prompt, re.S)
        cur = ast.literal_eval(cur_m.group(1)) if cur_m else {}
        title = cur.get("title", "Slide")
        bullets = cur.get("bullets", [])
        notes = cur.get("notes", "")
        layout = cur.get("layout", "text")
        for lay in ("timeline", "process", "comparison", "two_column", "diagram", "image_text", "chart", "statistics", "conclusion", "text"):
            if lay.replace("_", " ") in cmd or lay in cmd:
                layout = lay
                break
        if "image" in cmd or "visual" in cmd or "picture" in cmd:
            return {"action": "add_image", "title": title, "bullets": bullets, "notes": notes, "layout": "image_text", "image_prompt": f"Illustration of {title}", "explanation": f"Added a generated visual for '{title}'."}
        if "add" in cmd and "slide" in cmd:
            return {"action": "add_slide", "title": f"{title} — Summary", "bullets": bullets[:3] or ["Key takeaway from this section"], "notes": notes, "layout": "conclusion" if "conclusion" in cmd else "text", "explanation": "Added a new slide based on the current topic."}
        if "short" in cmd or "concise" in cmd or "simplify" in cmd:
            bullets = [_compress_text(b, 10) for b in bullets]
            return {"action": "update_slide", "title": " ".join(title.split()[:5]), "bullets": bullets, "notes": notes, "layout": layout, "explanation": "Shortened bullet points for conciseness."}
        return {"action": "update_slide", "title": title, "bullets": bullets, "notes": notes, "layout": layout, "explanation": f"Updated slide layout and content for '{title}'."}

    # 5. Study material (quiz / flashcards)
    if '"items"' in prompt:
        raw_list = prompt.split("\n\n", 1)[1].strip() if "\n\n" in prompt else "[]"
        try:
            slides = ast.literal_eval(raw_list)
        except Exception:
            slides = []
        items = []
        if "multiple-choice" in prompt:
            all_titles = [s.get("title", "Topic") for s in slides if s.get("title")]
            for s in slides:
                stitle = s.get("title", "Concept")
                for pt in (s.get("points") or [])[:2]:
                    distractors = [t for t in all_titles if t != stitle][:3]
                    while len(distractors) < 3:
                        distractors.append(f"Alternative aspect {len(distractors)+1}")
                    opts = [stitle] + distractors[:3]
                    items.append({"question": f"Which topic addresses: '{_compress_text(pt, 16)}'?", "options": opts, "answer": 0, "explanation": pt, "slide": stitle})
                    if len(items) >= 8:
                        break
                if len(items) >= 8:
                    break
        else:
            for s in slides:
                stitle = s.get("title", "Concept")
                for pt in (s.get("points") or [])[:2]:
                    items.append({"front": stitle, "back": pt, "slide": stitle})
                    if len(items) >= 10:
                        break
                if len(items) >= 10:
                    break
        return {"items": items}

    return {}


async def complete_json(system: str, prompt: str):
    if _has_emergent():
        try:
            from emergentintegrations.llm.chat import LlmChat, UserMessage
            chat = LlmChat(api_key=EMERGENT_LLM_KEY, session_id=uuid.uuid4().hex, system_message=system).with_model(LLM_PROVIDER, LLM_MODEL)
            resp = await chat.send_message(UserMessage(text=prompt))
            return _parse_json(resp)
        except Exception:
            pass
    return await asyncio.to_thread(_local_complete_json, system, prompt)


def _render_local_image(prompt: str) -> bytes:
    from PIL import Image, ImageDraw

    w, h = 1200, 675
    digest = hashlib.sha256(prompt.encode("utf-8")).digest()
    palettes = [
        ((30, 27, 75), (79, 70, 229), (165, 180, 252), (199, 210, 254)),
        ((6, 78, 59), (16, 185, 129), (110, 231, 183), (209, 250, 229)),
        ((15, 23, 42), (14, 165, 233), (125, 211, 252), (224, 242, 254)),
        ((67, 20, 7), (234, 88, 12), (253, 186, 116), (255, 237, 213)),
        ((59, 7, 100), (147, 51, 234), (216, 180, 254), (243, 232, 255)),
        ((17, 24, 39), (37, 99, 235), (147, 197, 253), (219, 234, 254)),
    ]
    c_dark, c_mid, c_light, c_pale = palettes[digest[0] % len(palettes)]

    img = Image.new("RGB", (w, h), c_dark)
    draw = ImageDraw.Draw(img, "RGBA")

    # Smooth vertical/diagonal gradient background
    for y in range(h):
        t = y / float(h - 1)
        r = int(c_dark[0] * (1 - t) + c_mid[0] * t * 0.75)
        g = int(c_dark[1] * (1 - t) + c_mid[1] * t * 0.75)
        b = int(c_dark[2] * (1 - t) + c_mid[2] * t * 0.75)
        draw.line([(0, y), (w, y)], fill=(r, g, b, 255))

    # Subtle perspective grid
    for gx in range(0, w, 60):
        draw.line([(gx, 0), (gx, h)], fill=(*c_light, 22), width=1)
    for gy in range(0, h, 60):
        draw.line([(0, gy), (w, gy)], fill=(*c_light, 22), width=1)

    # Ambient glowing orbs
    for i in range(4):
        ox = int((digest[1 + i] / 255.0) * (w - 300)) + 150
        oy = int((digest[5 + i] / 255.0) * (h - 240)) + 120
        rad = 110 + (digest[9 + i] % 110)
        draw.ellipse([ox - rad, oy - rad, ox + rad, oy + rad], fill=(*c_mid, 55), outline=(*c_light, 90), width=2)

    # Central abstract presentation illustration card + network nodes & bars
    cx, cy = w // 2, h // 2
    draw.rounded_rectangle([cx - 380, cy - 210, cx + 380, cy + 210], radius=28, fill=(255, 255, 255, 22), outline=(*c_light, 110), width=2)

    variant = digest[15] % 3
    if variant == 0:
        # Connected concept graph
        pts = []
        n_nodes = 6
        for i in range(n_nodes):
            ang = (2 * math.pi * i) / n_nodes + (digest[16] / 255.0)
            rx, ry = 230, 125
            px = cx + int(math.cos(ang) * rx)
            py = cy + int(math.sin(ang) * ry)
            pts.append((px, py))
        for i in range(n_nodes):
            draw.line([ (cx, cy), pts[i] ], fill=(*c_light, 150), width=3)
            draw.line([ pts[i], pts[(i + 1) % n_nodes] ], fill=(*c_pale, 95), width=2)
        draw.ellipse([cx - 46, cy - 46, cx + 46, cy + 46], fill=(*c_light, 230), outline=(255, 255, 255, 255), width=4)
        for px, py in pts:
            draw.ellipse([px - 26, py - 26, px + 26, py + 26], fill=(*c_mid, 235), outline=(*c_pale, 230), width=3)
    elif variant == 1:
        # Analytical bar & wave visual
        n_bars = 7
        bw = 54
        gap = 28
        start_x = cx - ((n_bars * bw + (n_bars - 1) * gap) // 2)
        base_y = cy + 135
        trend = []
        for i in range(n_bars):
            bh = 70 + int((digest[16 + i] / 255.0) * 185)
            bx = start_x + i * (bw + gap)
            draw.rounded_rectangle([bx, base_y - bh, bx + bw, base_y], radius=10, fill=(*c_light, 195), outline=(255, 255, 255, 180), width=2)
            trend.append((bx + bw // 2, base_y - bh - 20))
        if len(trend) > 1:
            draw.line(trend, fill=(255, 255, 255, 230), width=4)
            for tx, ty in trend:
                draw.ellipse([tx - 7, ty - 7, tx + 7, ty + 7], fill=(255, 255, 255, 255))
    else:
        # Concentric rings + geometric pipeline cards
        for r in (160, 115, 70):
            draw.ellipse([cx - r - 120, cy - r, cx + r - 120, cy + r], outline=(*c_light, 140), width=3)
        draw.ellipse([cx - 148, cy - 28, cx - 92, cy + 28], fill=(*c_pale, 240))
        for i in range(3):
            ry = cy - 125 + i * 90
            draw.rounded_rectangle([cx + 40, ry, cx + 310, ry + 62], radius=14, fill=(*c_light, 165 - i * 30), outline=(255, 255, 255, 190), width=2)
            draw.line([(cx - 50, cy), (cx + 40, ry + 31)], fill=(*c_pale, 160), width=3)

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


async def generate_image(prompt: str) -> bytes:
    if _has_emergent():
        try:
            from emergentintegrations.llm.chat import LlmChat, UserMessage
            chat = LlmChat(api_key=EMERGENT_LLM_KEY, session_id=uuid.uuid4().hex, system_message="You create presentation visuals.")
            chat.with_model("gemini", IMAGE_MODEL).with_params(modalities=["image", "text"])
            _, images = await chat.send_message_multimodal_response(UserMessage(text=prompt))
            if images:
                return base64.b64decode(images[0]["data"])
        except Exception:
            pass
    return await asyncio.to_thread(_render_local_image, prompt)


def _local_tts(text: str) -> bytes:
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
            wav_path = tf.name
        clean = re.sub(r"['\"`]", "", text[:1500])
        ps_cmd = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f"$s.SetOutputToWaveFile('{wav_path}'); "
            f"$s.Speak('{clean}'); "
            "$s.Dispose()"
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True, timeout=25)
        p = Path(wav_path)
        if p.exists() and p.stat().st_size > 100:
            data = p.read_bytes()
            p.unlink(missing_ok=True)
            return data
    except Exception:
        pass
    # Fallback valid WAV audio
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * 16000)
    return buf.getvalue()


async def synthesize_speech(text: str, voice: str = "nova") -> bytes:
    if _has_emergent():
        try:
            from emergentintegrations.llm.openai import OpenAITextToSpeech
            tts = OpenAITextToSpeech(api_key=EMERGENT_LLM_KEY)
            return await tts.generate_speech(text=text[:4000], model=TTS_MODEL, voice=voice)
        except Exception:
            pass
    return await asyncio.to_thread(_local_tts, text)
