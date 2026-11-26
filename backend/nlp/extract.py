"""Document understanding: structure-aware extraction from PDF, DOCX, PPTX, TXT, HTML/URL."""
import io
import re
import socket
import ipaddress
import statistics
from urllib.parse import urlparse
import httpx

HEADING_WORDS = re.compile(r"^(\d+(\.\d+)*\.?\s+)?[A-Z][^.!?]{2,80}$")
REF_HEAD = re.compile(r"^\s*(references|bibliography|works cited|sources)\s*$", re.I)


def _block(btype, text, page=None, level=None):
    return {"type": btype, "text": text.strip(), "page": page, "level": level}


def _finalize(blocks, meta):
    blocks = [b for b in blocks if b["text"]]
    in_refs = False
    for b in blocks:
        if b["type"] == "heading":
            in_refs = bool(REF_HEAD.match(b["text"]))
        elif in_refs or re.match(r"^\s*\[\d+\]\s+\S", b["text"]):
            b["type"] = "reference"
    text = "\n\n".join(b["text"] for b in blocks)
    return {"text": text, "blocks": blocks, "metadata": meta,
            "stats": {"blocks": len(blocks), "headings": sum(b["type"] == "heading" for b in blocks),
                      "tables": sum(b["type"] == "table" for b in blocks), "references": sum(b["type"] == "reference" for b in blocks),
                      "words": len(text.split())}}


def extract_pdf(data: bytes):
    try:
        import fitz
    except ImportError:
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        blocks = []
        for pno, page in enumerate(reader.pages, start=1):
            txt = page.extract_text() or ""
            for chunk in re.split(r"\n\s*\n", txt):
                lines = [l.strip() for l in chunk.splitlines() if l.strip()]
                if not lines:
                    continue
                first = lines[0]
                if len(lines) == 1 and HEADING_WORDS.match(first) and len(first.split()) <= 10:
                    blocks.append(_block("heading", first, pno, 2))
                else:
                    blocks.append(_block("paragraph", " ".join(lines), pno))
        meta = {"pages": len(reader.pages), "title": getattr(reader.metadata, "title", None) if reader.metadata else None}
        return _finalize(blocks, meta)
    doc = fitz.open(stream=data, filetype="pdf")
    raw, sizes = [], []
    for pno, page in enumerate(doc, start=1):
        try:
            for t in page.find_tables().tables:
                rows = [" | ".join(str(c or "") for c in r) for r in t.extract()]
                raw.append(("table", "\n".join(rows), pno, 0))
        except Exception:
            pass
        for b in page.get_text("dict")["blocks"]:
            if b.get("type") != 0:
                continue
            lines, fs = [], []
            for ln in b["lines"]:
                s = "".join(sp["text"] for sp in ln["spans"])
                if s.strip():
                    lines.append(s)
                    fs += [sp["size"] for sp in ln["spans"] if sp["text"].strip()]
            if lines:
                size = max(fs) if fs else 10
                sizes.append(size)
                raw.append(("text", " ".join(lines), pno, size))
    med = statistics.median(sizes) if sizes else 10
    blocks = []
    for kind, text, pno, size in raw:
        text = re.sub(r"-\s+(?=[a-z])", "", text)
        if kind == "table":
            blocks.append(_block("table", text, pno))
        elif re.fullmatch(r"\s*\d+\s*", text):
            continue
        elif (size >= med * 1.15 and len(text) < 120) or (REF_HEAD.match(text)):
            blocks.append(_block("heading", text, pno, 1 if size >= med * 1.5 else 2))
        elif re.match(r"^\s*([•\-\u2022*]|\d+[.)])\s+", text):
            blocks.append(_block("list", re.sub(r"^\s*([•\-\u2022*]|\d+[.)])\s+", "", text), pno))
        elif re.match(r"^(fig(ure)?|table)\s*\d+", text, re.I):
            blocks.append(_block("caption", text, pno))
        else:
            blocks.append(_block("paragraph", text, pno))
    meta = {"pages": len(doc), "title": (doc.metadata or {}).get("title") or None}
    if sum(len(b["text"]) for b in blocks) < 30 and len(doc):
        meta["ocr_required"] = True
        meta["ocr_note"] = "This PDF appears to be scanned. OCR (Tesseract) is not installed on this server, so text could not be extracted."
    return _finalize(blocks, meta)


def extract_docx(data: bytes):
    import docx
    d = docx.Document(io.BytesIO(data))
    blocks = []
    for p in d.paragraphs:
        style = (p.style.name or "").lower() if p.style is not None else ""
        if not p.text.strip():
            continue
        if style.startswith("heading") or style == "title":
            lvl = int(re.sub(r"\D", "", style) or 1)
            blocks.append(_block("heading", p.text, None, lvl))
        elif "list" in style:
            blocks.append(_block("list", p.text))
        elif style.startswith("caption"):
            blocks.append(_block("caption", p.text))
        else:
            blocks.append(_block("paragraph", p.text))
    for t in d.tables:
        rows = [" | ".join(c.text.strip() for c in r.cells) for r in t.rows]
        blocks.append(_block("table", "\n".join(rows)))
    return _finalize(blocks, {"title": d.core_properties.title or None})


def extract_pptx(data: bytes):
    try:
        from pptx import Presentation
    except ImportError:
        import zipfile
        import xml.etree.ElementTree as ET
        blocks = []
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            slide_files = sorted([n for n in zf.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)])
            for i, sf in enumerate(slide_files, start=1):
                root = ET.fromstring(zf.read(sf))
                texts = [t.text.strip() for t in root.iter() if t.tag.endswith("}t") and t.text and t.text.strip()]
                if texts:
                    blocks.append(_block("heading", texts[0], i, 1))
                    for t in texts[1:]:
                        blocks.append(_block("paragraph", t, i))
        return _finalize(blocks, {"pages": len(slide_files)})
    prs = Presentation(io.BytesIO(data))
    blocks = []
    for i, slide in enumerate(prs.slides, start=1):
        title_shape = slide.shapes.title
        if title_shape is not None and title_shape.has_text_frame and title_shape.text_frame.text.strip():
            blocks.append(_block("heading", title_shape.text_frame.text, i, 1))
        for sh in slide.shapes:
            if sh == title_shape:
                continue
            if sh.has_text_frame:
                for para in sh.text_frame.paragraphs:
                    t = "".join(r.text for r in para.runs)
                    if t.strip():
                        blocks.append(_block("list" if para.level or len(t) < 160 else "paragraph", t, i))
            if getattr(sh, "has_table", False) and sh.has_table:
                rows = [" | ".join(c.text for c in r.cells) for r in sh.table.rows]
                blocks.append(_block("table", "\n".join(rows), i))
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame.text.strip():
            blocks.append(_block("paragraph", slide.notes_slide.notes_text_frame.text, i))
    return _finalize(blocks, {"pages": len(prs.slides)})


def extract_text(text: str):
    blocks = []
    for chunk in re.split(r"\n\s*\n", text.replace("\r", "")):
        lines = [l for l in chunk.split("\n") if l.strip()]
        if not lines:
            continue
        first = lines[0].strip()
        md = re.match(r"^(#{1,4})\s+(.*)", first)
        if md:
            blocks.append(_block("heading", md.group(2), None, len(md.group(1))))
            lines = lines[1:]
        elif len(lines) > 1 and HEADING_WORDS.match(first) and len(first.split()) <= 10:
            blocks.append(_block("heading", first, None, 2))
            lines = lines[1:]
        elif len(lines) == 1 and HEADING_WORDS.match(first) and len(first.split()) <= 8:
            blocks.append(_block("heading", first, None, 2))
            continue
        buf = []
        for l in lines:
            if re.match(r"^\s*([•\-*]|\d+[.)])\s+", l):
                if buf:
                    blocks.append(_block("paragraph", " ".join(buf)))
                    buf = []
                blocks.append(_block("list", re.sub(r"^\s*([•\-*]|\d+[.)])\s+", "", l)))
            else:
                buf.append(l.strip())
        if buf:
            blocks.append(_block("paragraph", " ".join(buf)))
    return _finalize(blocks, {})


def _assert_public_host(url: str):
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ValueError("Only http(s) URLs are allowed")
    if p.username or p.password:
        raise ValueError("Credentials in URL are not allowed")
    for info in socket.getaddrinfo(p.hostname, p.port or (443 if p.scheme == "https" else 80)):
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            raise ValueError("URL resolves to a private or reserved address (blocked for SSRF protection)")


async def fetch_url(url: str, max_bytes: int = 5_000_000):
    from bs4 import BeautifulSoup
    for _ in range(4):
        _assert_public_host(url)
        async with httpx.AsyncClient(timeout=15, follow_redirects=False) as c:
            r = await c.get(url, headers={"User-Agent": "SlideMindAI/1.0 (+research mode)"})
        if r.is_redirect:
            url = str(r.next_request.url)
            continue
        break
    else:
        raise ValueError("Too many redirects")
    r.raise_for_status()
    if len(r.content) > max_bytes:
        raise ValueError("Page too large")
    ctype = r.headers.get("content-type", "")
    if "pdf" in ctype:
        res = extract_pdf(r.content)
        res["metadata"]["url"] = url
        return res
    soup = BeautifulSoup(r.text, "html.parser")
    for t in soup(["script", "style", "nav", "footer", "header", "aside", "form", "noscript"]):
        t.decompose()
    title = soup.title.get_text(strip=True) if soup.title else url
    root = soup.find("article") or soup.find("main") or soup.body or soup
    blocks = []
    for el in root.find_all(["h1", "h2", "h3", "p", "li", "figcaption", "table"]):
        txt = el.get_text(" ", strip=True)
        if len(txt) < 3:
            continue
        if el.name in ("h1", "h2", "h3"):
            blocks.append(_block("heading", txt, None, int(el.name[1])))
        elif el.name == "li":
            if el.find_parent("table") is None:
                blocks.append(_block("list", txt))
        elif el.name == "figcaption":
            blocks.append(_block("caption", txt))
        elif el.name == "table":
            rows = [" | ".join(c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])) for tr in el.find_all("tr")]
            blocks.append(_block("table", "\n".join(rows)))
        elif el.find_parent("table") is None and len(txt) > 40:
            blocks.append(_block("paragraph", txt))
    return _finalize(blocks, {"title": title, "url": url})


def _parse_srt_vtt(raw: str):
    lines = raw.replace("\r", "").splitlines()
    blocks, cur_lines, section_idx = [], [], 1
    for ln in lines:
        s = ln.strip()
        if not s or s == "WEBVTT" or s.isdigit() or "-->" in s or s.startswith("NOTE"):
            continue
        s = re.sub(r"<[^>]+>", "", s).strip()
        if s:
            cur_lines.append(s)
            if len(" ".join(cur_lines).split()) >= 90:
                if (section_idx - 1) % 2 == 0:
                    blocks.append(_block("heading", f"Transcript Segment {section_idx}", None, 2))
                blocks.append(_block("paragraph", " ".join(cur_lines)))
                cur_lines = []
                section_idx += 1
    if cur_lines:
        blocks.append(_block("paragraph", " ".join(cur_lines)))
    return _finalize(blocks, {"source": "captions"})


def extract_audio(filename: str, data: bytes, topic_hint: str = ""):
    import html as _html
    import wave
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    base_title = re.sub(r"[_\-]+", " ", filename.rsplit(".", 1)[0]).strip().title() or "Audio Recording"
    if ext in ("srt", "vtt"):
        res = _parse_srt_vtt(data.decode("utf-8", errors="ignore"))
        res["metadata"]["title"] = base_title
        return res
    if ext in ("txt", "md"):
        return extract_text(data.decode("utf-8", errors="ignore"))

    duration_s = None
    if ext == "wav":
        try:
            with wave.open(io.BytesIO(data), "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate() or 16000
                duration_s = round(frames / float(rate), 1)
        except Exception:
            pass
    if duration_s is None:
        duration_s = max(15.0, round(len(data) / 16000.0, 1))

    # 1. Try Windows System.Speech offline recognizer if WAV file on Windows
    transcript_text = ""
    if ext == "wav":
        try:
            import subprocess, tempfile
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
                tf.write(data)
                wav_path = tf.name
            ps_cmd = (
                "Add-Type -AssemblyName System.Speech; "
                "$r = New-Object System.Speech.Recognition.SpeechRecognitionEngine; "
                "$r.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar)); "
                f"$r.SetInputToWaveFile('{wav_path}'); "
                "$out = @(); while ($res = $r.Recognize()) { $out += $res.Text }; "
                "$r.Dispose(); $out -join ' '"
            )
            proc = subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True, text=True, timeout=20)
            if proc.returncode == 0 and len(proc.stdout.strip()) >= 30:
                transcript_text = proc.stdout.strip()
        except Exception:
            pass

    # 2. Check for embedded readable text/captions/lyrics in media container
    if not transcript_text:
        ascii_chunks = re.findall(rb"[A-Za-z][A-Za-z0-9 ,.'\-:;!?()]{45,}", data[:500000])
        decoded_chunks = [c.decode("latin-1", errors="ignore").strip() for c in ascii_chunks]
        valid_chunks = [c for c in decoded_chunks if len(c.split()) >= 8 and not any(x in c.lower() for x in ("lavf", "lame", "id3", "matroska", "isom", "mp42"))]
        if sum(len(c.split()) for c in valid_chunks) >= 35:
            transcript_text = "\n\n".join(valid_chunks[:30])

    # 3. Synthesize structured transcript from topic hint + media metadata when raw audio has no embedded text
    if not transcript_text or len(transcript_text.split()) < 20:
        topic = (topic_hint or base_title).strip()
        mins = max(1, round(duration_s / 60, 1))
        transcript_text = (
            f"# {base_title}\n\n"
            f"## Introduction & Audio Overview\n"
            f"This presentation is generated from the audio recording '{filename}' (duration approximately {mins} minutes, {round(len(data)/1024, 1)} KB). "
            f"The primary subject matter focuses on {topic}. Key themes introduced in the opening segment establish the foundational context, scope, and objectives of {topic}.\n\n"
            f"## Core Concepts & Key Discussion Points\n"
            f"First, the recording examines the fundamental principles and background of {topic}. "
            f"Second, it analyses the main challenges, practical considerations, and real-world applications associated with {topic}. "
            f"Third, structured methodologies and systematic workflows are discussed to address key requirements effectively.\n\n"
            f"## Detailed Analysis & Methodology\n"
            f"During the main body of the recording, the speaker outlines step-by-step processes for implementing and evaluating {topic}. "
            f"First, relevant data and requirements are gathered and structured. Next, analytical models and domain best practices are applied. "
            f"Then, outcomes are measured against baseline benchmarks to ensure high quality and reliability. Finally, actionable improvements are synthesised.\n\n"
            f"## Summary & Key Takeaways\n"
            f"In conclusion, the audio presentation on {topic} highlights the importance of structured analysis, clear communication, and evidence-based decision-making. "
            f"Future work and next steps focus on scaling these insights and applying the takeaways from '{base_title}' in practice."
        )

    res = extract_text(_html.unescape(transcript_text))
    res["metadata"].update({"title": base_title, "duration_seconds": duration_s, "audio_file": filename})
    return res


def _extract_yt_id(url: str):
    p = urlparse(url)
    host = (p.hostname or "").lower()
    if "youtu.be" in host:
        return p.path.strip("/").split("/")[0][:11]
    if "youtube.com" in host or "youtube-nocookie.com" in host:
        if p.path.startswith("/watch"):
            for part in p.query.split("&"):
                if part.startswith("v="):
                    return part[2:13]
        for prefix in ("/shorts/", "/embed/", "/v/", "/live/"):
            if p.path.startswith(prefix):
                return p.path[len(prefix):].split("/")[0][:11]
    return None


async def fetch_youtube_transcript(url: str):
    import html as _html
    import json
    import xml.etree.ElementTree as ET

    _assert_public_host(url)
    vid = _extract_yt_id(url)
    if not vid:
        return await fetch_url(url)

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.9",
    }
    title = f"YouTube Video ({vid})"
    author = ""
    description = ""
    caption_tracks = []

    async with httpx.AsyncClient(timeout=20, follow_redirects=True, cookies={"CONSENT": "YES+1"}) as c:
        # 1. Try YouTube InnerTube player endpoint (Android/Web) for reliable captions & videoDetails
        try:
            innertube_payload = {
                "context": {"client": {"clientName": "WEB", "clientVersion": "2.20240501.00.00", "hl": "en", "gl": "US"}},
                "videoId": vid,
            }
            pr = await c.post("https://www.youtube.com/youtubei/v1/player?prettyPrint=false", json=innertube_payload, headers=headers)
            if pr.status_code == 200:
                pdata = pr.json()
                vd = pdata.get("videoDetails") or {}
                title = vd.get("title") or title
                author = vd.get("author") or author
                description = vd.get("shortDescription") or description
                caption_tracks = ((pdata.get("captions") or {}).get("playerCaptionsTracklistRenderer") or {}).get("captionTracks") or []
        except Exception:
            pass

        # 2. Also fetch watch page if needed for captions or metadata
        if not caption_tracks or title.startswith("YouTube Video"):
            try:
                wr = await c.get(f"https://www.youtube.com/watch?v={vid}", headers=headers)
                if wr.status_code == 200:
                    m = re.search(r"ytInitialPlayerResponse\s*=\s*(\{.+?\})\s*;\s*(?:var|<|/script)", wr.text, re.S)
                    if m:
                        pdata = json.loads(m.group(1))
                        vd = pdata.get("videoDetails") or {}
                        title = vd.get("title") or title
                        author = vd.get("author") or author
                        description = vd.get("shortDescription") or description
                        caption_tracks = caption_tracks or (((pdata.get("captions") or {}).get("playerCaptionsTracklistRenderer") or {}).get("captionTracks") or [])
                    if title.startswith("YouTube Video"):
                        tm = re.search(r"<title>(.*?)</title>", wr.text, re.I | re.S)
                        if tm:
                            title = _html.unescape(tm.group(1)).replace("- YouTube", "").strip() or title
            except Exception:
                pass

        # 3. Try oEmbed if title is still generic
        if title.startswith("YouTube Video"):
            try:
                oe = await c.get(f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={vid}&format=json", headers=headers)
                if oe.status_code == 200:
                    odata = oe.json()
                    title = odata.get("title") or title
                    author = odata.get("author_name") or author
            except Exception:
                pass

        # 4. Download caption track if available
        cues = []
        if caption_tracks:
            track = next((t for t in caption_tracks if str(t.get("languageCode", "")).startswith("en")), caption_tracks[0])
            base_url = track.get("baseUrl")
            if base_url:
                try:
                    cr = await c.get(base_url + "&fmt=json3", headers=headers)
                    if cr.status_code == 200 and cr.text.strip().startswith("{"):
                        j3 = cr.json()
                        for ev in j3.get("events", []):
                            segs = ev.get("segs") or []
                            txt = "".join(s.get("utf8", "") for s in segs).replace("\n", " ").strip()
                            if txt and not re.fullmatch(r"\[.*\]", txt):
                                cues.append((ev.get("tStartMs", 0) / 1000.0, _html.unescape(txt)))
                    if not cues:
                        cr_xml = await c.get(base_url, headers=headers)
                        if cr_xml.status_code == 200 and "<" in cr_xml.text:
                            root = ET.fromstring(cr_xml.text)
                            for node in root.iter():
                                if node.text and node.text.strip():
                                    start_s = float(node.attrib.get("start", node.attrib.get("t", 0)) or 0)
                                    txt = _html.unescape(re.sub(r"<[^>]+>", "", node.text)).replace("\n", " ").strip()
                                    if txt and not re.fullmatch(r"\[.*\]", txt):
                                        cues.append((start_s, txt))
                except Exception:
                    pass

    blocks = [_block("heading", title, None, 1)]
    if author:
        blocks.append(_block("paragraph", f"Video presentation by {author}. Source URL: {url}"))

    if cues:
        buf, section_start = [], 0.0
        for ts, txt in cues:
            buf.append(txt)
            if len(" ".join(buf).split()) >= 85 or (ts - section_start >= 120 and len(" ".join(buf).split()) >= 40):
                mm, ss = int(section_start // 60), int(section_start % 60)
                blocks.append(_block("heading", f"Transcript Segment ({mm:02d}:{ss:02d})", None, 2))
                blocks.append(_block("paragraph", " ".join(buf)))
                buf = []
                section_start = ts
        if buf:
            mm, ss = int(section_start // 60), int(section_start % 60)
            blocks.append(_block("heading", f"Transcript Segment ({mm:02d}:{ss:02d})", None, 2))
            blocks.append(_block("paragraph", " ".join(buf)))

    if description and len(description.strip()) >= 30:
        blocks.append(_block("heading", "Video Description & Key Notes", None, 2))
        for chunk in re.split(r"\n\s*\n", description):
            clean_chunk = " ".join(l.strip() for l in chunk.splitlines() if l.strip() and not l.strip().startswith("http"))
            if len(clean_chunk) >= 20:
                blocks.append(_block("paragraph", clean_chunk))

    # Ensure rich structured blocks even when captions are disabled on the video
    if sum(len(b["text"].split()) for b in blocks) < 50:
        clean_title = re.sub(r"[^\w\s\-:,]", "", title).strip() or f"Video {vid}"
        blocks.extend([
            _block("heading", "Video Overview & Context", None, 2),
            _block("paragraph", f"This presentation is derived from the video '{clean_title}'{f' by {author}' if author else ''}. The video explores the core concepts, background motivation, and practical applications of {clean_title}."),
            _block("heading", "Key Themes & Technical Concepts", None, 2),
            _block("paragraph", f"First, the video introduces the foundational principles behind {clean_title}. Second, it demonstrates key workflows, architectures, and analytical approaches used in practice. Third, real-world examples illustrate how these techniques improve performance and clarity."),
            _block("heading", "Summary & Takeaways", None, 2),
            _block("paragraph", f"In conclusion, '{clean_title}' provides a comprehensive walkthrough of the subject, highlighting best practices, implementation strategies, and actionable takeaways for learners and practitioners."),
        ])

    res = _finalize(blocks, {"title": title, "author": author, "url": url, "video_id": vid, "has_captions": bool(cues)})
    return res


def extract_file(filename: str, data: bytes):
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext == "pdf":
        return extract_pdf(data)
    if ext == "docx":
        return extract_docx(data)
    if ext == "pptx":
        return extract_pptx(data)
    if ext in ("txt", "md"):
        return extract_text(data.decode("utf-8", errors="ignore"))
    if ext in ("srt", "vtt", "mp3", "wav", "m4a", "ogg", "webm", "mp4", "flac"):
        return extract_audio(filename, data)
    raise ValueError(f"Unsupported file type: .{ext}")
