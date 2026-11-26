"""Slide planning: duration optimiser, hybrid importance/semantic segmentation (proposed) and two baselines."""
import math
import re
import numpy as np
from sklearn.preprocessing import normalize
from nlp.analysis import research_section, RESEARCH_SECTIONS, numeric_pairs, years, detect_equations

DEFAULT_WEIGHTS = {"alpha": 0.5, "beta": 0.3, "gamma": 0.2}
DENSITY_BULLETS = {"concise": 3, "balanced": 4, "detailed": 6}
AUDIENCE_COMPLEXITY = {"school": -0.15, "general": -0.1, "beginners": -0.15, "university": 0.0, "business": -0.05, "professors": 0.1, "researchers": 0.15, "technical": 0.1}
SECTION_ORDER = {name: i for i, (name, _) in enumerate(RESEARCH_SECTIONS)}


def target_slides(settings: dict, total_words: int, n_units: int) -> int:
    sc = settings.get("slide_count", "auto")
    dur = settings.get("duration") or 10
    if sc == "auto":
        density_factor = {"concise": 1.0, "balanced": 0.9, "detailed": 0.75}[settings.get("density", "balanced")]
        n = round(dur * density_factor) + 2
        n = min(n, max(4, total_words // 60 + 4))
    elif isinstance(sc, str) and "-" in sc:
        lo, hi = [int(x) for x in sc.split("-")]
        n = min(hi, max(lo, round(dur * 0.9) + 2))
    else:
        n = int(sc)
    return max(3, min(40, n))


def _unit_vectors(units, emb):
    vecs = []
    for u in units:
        v = emb[u["sent_ids"]].mean(axis=0) if u["sent_ids"] else np.zeros(emb.shape[1])
        vecs.append(v)
    return normalize(np.array(vecs))


def _minmax(x):
    x = np.asarray(x, dtype=float)
    return (x - x.min()) / (x.max() - x.min()) if x.max() > x.min() else np.ones_like(x) * 0.5


def unit_scores(units, sents, emb, tr, keywords, weights, audience):
    uv = _unit_vectors(units, emb)
    centroid = normalize(uv.mean(axis=0, keepdims=True))[0]
    kw = [k["term"] for k in keywords[:15]]
    I, R, C = [], [], []
    for i, u in enumerate(units):
        ranks = tr[u["sent_ids"]] if u["sent_ids"] else np.array([0])
        low = u["text"].lower()
        kw_hit = sum(t in low for t in kw) / max(1, len(kw))
        I.append(0.6 * float(ranks.max()) + 0.4 * kw_hit)
        R.append(float(uv[i] @ centroid))
        wl = len(u["text"].split()) / max(1, len(u["sent_ids"]))
        num = len(re.findall(r"\d", u["text"])) / max(1, len(u["text"]))
        caps = len(re.findall(r"\b[A-Z][A-Za-z]+", u["text"])) / max(1, len(u["text"].split()))
        C.append(min(1, wl / 35) + num * 5 + caps * 0.5)
    I, R, C = _minmax(I), _minmax(R), _minmax(C)
    c_adj = AUDIENCE_COMPLEXITY.get(audience, 0)
    S = weights["alpha"] * I + weights["beta"] * R + max(0, weights["gamma"] + c_adj) * C
    return uv, I, R, C, S


def hybrid_segment(units, sents, emb, tr, keywords, n_target, weights=None, audience="general", research_mode=False):
    """Proposed method: S_i = aI_i + bR_i + yC_i with semantic merge of adjacent units respecting topic boundaries."""
    weights = weights or DEFAULT_WEIGHTS
    if not units:
        return []
    uv, I, R, C, S = unit_scores(units, sents, emb, tr, keywords, weights, audience)
    total_words = sum(len(u["text"].split()) for u in units)
    cap = max(80, 1.8 * total_words / max(1, n_target))
    segs = [{"units": [i], "vec": uv[i].copy(), "words": len(units[i]["text"].split())} for i in range(len(units))]

    def merge_score(a, b):
        sim = float(a["vec"] @ b["vec"])
        ha, hb = units[a["units"][-1]]["heading"], units[b["units"][0]]["heading"]
        boundary = 0 if ha == hb else -0.35
        doc_boundary = -1.0 if units[a["units"][-1]]["doc_id"] != units[b["units"][0]]["doc_id"] else 0
        small = 0.25 * (1 - min(1, (a["words"] + b["words"]) / cap))
        over = -2.0 if a["words"] + b["words"] > cap else 0
        return sim + boundary + doc_boundary + small + over

    while len(segs) > n_target:
        scores = [merge_score(segs[i], segs[i + 1]) for i in range(len(segs) - 1)]
        if not scores:
            break
        i = int(np.argmax(scores))
        if scores[i] < -1.5:
            # nothing sensibly mergeable: drop the least important segment instead (content allocation)
            seg_s = [float(np.mean(S[s["units"]])) for s in segs]
            segs.pop(int(np.argmin(seg_s)))
            continue
        a, b = segs[i], segs[i + 1]
        segs[i] = {"units": a["units"] + b["units"], "vec": normalize((a["vec"] * a["words"] + b["vec"] * b["words"]).reshape(1, -1))[0], "words": a["words"] + b["words"]}
        segs.pop(i + 1)

    out = []
    for s in segs:
        sids = [sid for ui in s["units"] for sid in units[ui]["sent_ids"]]
        out.append({"sent_ids": sids, "units": s["units"], "score": float(np.mean(S[s["units"]])),
                    "I": float(np.mean(I[s["units"]])), "R": float(np.mean(R[s["units"]])), "C": float(np.mean(C[s["units"]]))})
    if research_mode:
        out.sort(key=lambda g: (SECTION_ORDER.get(research_section(units[g["units"][0]]["heading"]), 99), g["units"][0]))
    return out


def fixed_segment(sents, n_target):
    """Baseline 1: fixed word-count chunks."""
    total = sum(len(s["text"].split()) for s in sents)
    size = max(1, math.ceil(total / max(1, n_target)))
    segs, cur, cw = [], [], 0
    for s in sents:
        cur.append(s["sid"])
        cw += len(s["text"].split())
        if cw >= size:
            segs.append({"sent_ids": cur})
            cur, cw = [], 0
    if cur:
        segs.append({"sent_ids": cur})
    return segs


def topic_segment(sents, labels, n_target):
    """Baseline 2: contiguous runs of the same topic cluster."""
    segs = []
    for s, lab in zip(sents, labels):
        if segs and segs[-1]["label"] == lab:
            segs[-1]["sent_ids"].append(s["sid"])
        else:
            segs.append({"label": lab, "sent_ids": [s["sid"]]})
    while len(segs) > n_target:
        i = min(range(len(segs) - 1), key=lambda k: len(segs[k]["sent_ids"]) + len(segs[k + 1]["sent_ids"]))
        segs[i]["sent_ids"] += segs[i + 1]["sent_ids"]
        segs.pop(i + 1)
    return segs


def segmentation_metrics(segs, sents, emb):
    if not segs:
        return {}
    cents, intra = [], []
    for g in segs:
        v = emb[g["sent_ids"]]
        c = normalize(v.mean(axis=0, keepdims=True))[0]
        cents.append(c)
        intra.append(float((v @ c).mean()))
    inter = [float(cents[i] @ cents[i + 1]) for i in range(len(cents) - 1)]
    bounds = [g["sent_ids"][0] for g in segs[1:]]
    aligned = sum(1 for b in bounds if b > 0 and sents[b]["uid"] != sents[b - 1]["uid"])
    heading_aligned = sum(1 for b in bounds if b > 0 and sents[b]["heading"] != sents[b - 1]["heading"])
    sizes = np.array([sum(len(sents[i]["text"].split()) for i in g["sent_ids"]) for g in segs])
    return {"segments": len(segs), "intra_coherence": round(float(np.mean(intra)), 4),
            "inter_separation": round(1 - float(np.mean(inter)), 4) if inter else None,
            "paragraph_boundary_alignment": round(aligned / len(bounds), 4) if bounds else 1.0,
            "heading_boundary_alignment": round(heading_aligned / len(bounds), 4) if bounds else 1.0,
            "size_balance": round(1 - float(sizes.std() / sizes.mean()), 4) if sizes.mean() else None,
            "mid_sentence_splits": 0}


def plan_slide(seg, units, sents, tr, keywords, density, allocation=1.0):
    sids = seg["sent_ids"]
    k = max(2, round(DENSITY_BULLETS[density] * allocation))
    top = sorted(sids, key=lambda i: -tr[i])[:k]
    top = sorted(top)
    head_counts = {}
    for i in sids:
        h = sents[i]["heading"]
        head_counts[h] = head_counts.get(h, 0) + 1
    heading = max(head_counts, key=head_counts.get) if head_counts else None
    text = " ".join(sents[i]["text"] for i in sids)
    low = text.lower()
    kws = [kk["term"] for kk in keywords if kk["term"] in low][:6]
    title = heading if heading and len(heading) < 80 and not re.match(r"^[\w\-. ]+\.(pdf|docx|txt|pptx)$", heading, re.I) else (kws[0].title() if kws else "Key Points")
    title = re.sub(r"^\d+(\.\d+)*\.?\s+", "", title)
    take = max(sids, key=lambda i: tr[i])
    sources = []
    for i in top:
        s = sents[i]
        sources.append({"document_id": s["doc_id"], "page": s["page"], "heading": s["heading"], "sentence_id": i, "text": s["text"][:400]})
    return {"kind": "content", "title": title, "bullets": [{"text": sents[i]["text"], "source_sid": i} for i in top],
            "takeaway": sents[take]["text"], "sources": sources, "keywords": kws, "score": round(seg.get("score", 0), 4),
            "segment_text": text[:3500], "numeric": numeric_pairs(text), "years": years(text), "equations": detect_equations(text),
            "section": research_section(heading), "sent_ids": sids}
