"""Text preprocessing: cleaning, normalisation, tokenisation, duplicate detection, language detection."""
import re
import hashlib
import unicodedata

SENT_SPLIT = re.compile(r"(?<=[.!?\u0964])\s+(?=[\"'(\[]?[A-Z0-9\u0900-\u097F])")
WORD_RE = re.compile(r"[A-Za-z\u0900-\u097F][A-Za-z0-9\u0900-\u097F\-+#.]*[A-Za-z0-9\u0900-\u097F+#]|[A-Za-z\u0900-\u097F]")
ABBREV = re.compile(r"\b(e\.g|i\.e|et al|Fig|fig|Eq|eq|vs|Dr|Mr|Mrs|Prof|No|approx)\.$")


def clean(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", " ", text)
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    text = re.sub(r"https?://\S+", lambda m: m.group(0), text)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def sentences(text: str):
    parts = SENT_SPLIT.split(clean(text))
    out, buf = [], ""
    for p in parts:
        buf = f"{buf} {p}".strip() if buf else p
        if ABBREV.search(buf):
            continue
        if len(buf.split()) >= 3:
            out.append(buf)
            buf = ""
    if buf:
        if out and len(buf.split()) < 3:
            out[-1] += " " + buf
        else:
            out.append(buf)
    return out


def words(text: str):
    return WORD_RE.findall(text)


def fingerprint(s: str) -> str:
    return hashlib.md5(re.sub(r"\W+", "", s.lower()).encode()).hexdigest()


def detect_language(text: str) -> str:
    if len(re.findall(r"[\u0900-\u097F]", text)) > len(text) * 0.2:
        return "hi"
    try:
        from langdetect import detect, DetectorFactory
        DetectorFactory.seed = 0
        return detect(text[:5000])
    except Exception:
        return "en"


def build_units(docs):
    """Turn extracted docs into paragraph units and sentence records, preserving source references."""
    units, sents, seen = [], [], set()
    dup_count = 0
    for d in docs:
        heading = d.get("name")
        for bi, b in enumerate(d["blocks"]):
            if b["type"] == "heading":
                heading = b["text"]
                continue
            if b["type"] in ("reference",):
                continue
            txt = clean(b["text"])
            if len(txt) < 15 and b["type"] != "list":
                continue
            fp = fingerprint(txt)
            if fp in seen:
                dup_count += 1
                continue
            seen.add(fp)
            uid = len(units)
            unit = {"uid": uid, "doc_id": d["document_id"], "doc_name": d.get("name"), "block": bi, "page": b.get("page"),
                    "heading": heading, "type": b["type"], "text": txt, "sent_ids": []}
            for s in (sentences(txt) if b["type"] != "table" else [txt.replace("\n", "; ")]):
                unit["sent_ids"].append(len(sents))
                sents.append({"sid": len(sents), "uid": uid, "text": s, "doc_id": d["document_id"], "page": b.get("page"), "heading": heading})
            units.append(unit)
    return units, sents, dup_count
