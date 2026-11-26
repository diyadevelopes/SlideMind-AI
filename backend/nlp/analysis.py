"""NLP analysis: TF-IDF keywords, LSA embeddings, TextRank, topic clustering, NER, relationships, research sections."""
import re
from collections import Counter, defaultdict
import numpy as np
import networkx as nx
from sklearn.feature_extraction.text import TfidfVectorizer, ENGLISH_STOP_WORDS
from sklearn.decomposition import TruncatedSVD
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import normalize

_nlp = None
RESEARCH_SECTIONS = [
    ("abstract", ["abstract", "summary"]), ("introduction", ["introduction", "background", "overview"]),
    ("problem", ["problem", "motivation", "challenge"]), ("objectives", ["objective", "aim", "goal", "contribution"]),
    ("literature", ["literature", "related work", "prior work", "survey"]), ("methodology", ["method", "approach", "proposed", "model", "architecture", "algorithm", "system design"]),
    ("experiments", ["experiment", "setup", "dataset", "implementation", "evaluation"]), ("results", ["result", "performance", "analysis"]),
    ("findings", ["finding", "discussion"]), ("limitations", ["limitation", "threat"]), ("future", ["future", "conclusion", "concluding"]),
]
EQ_RE = re.compile(r"(\$[^$]{3,80}\$|\\\(.{3,80}?\\\)|\b[A-Za-z_]\w{0,10}\s*=\s*[^.;,]{3,60}[\+\-\*/\^\u03a3\u221a\u2211][^.;]{0,40})")
NUM_PAIR = re.compile(r"([A-Z][A-Za-z0-9 \-/&]{1,30}?)\s*(?:[:=\u2013-]|was|is|of|at|reached|with)\s*(\d+(?:\.\d+)?)\s*(%|percent|ms|s|kg|million|billion|k)?", re.I)
YEAR_RE = re.compile(r"\b(1[5-9]\d\d|20\d\d)\b")


def spacy_nlp():
    global _nlp
    if _nlp is None:
        try:
            import spacy
            _nlp = spacy.load("en_core_web_sm", disable=["lemmatizer"])
            _nlp.max_length = 400000
        except Exception:
            _nlp = False
    return _nlp or None


def tfidf_keywords(texts, lang="en", top=20):
    stop = list(ENGLISH_STOP_WORDS) if lang == "en" else None
    vec = TfidfVectorizer(ngram_range=(1, 3), stop_words=stop, sublinear_tf=True, min_df=1, max_df=0.9 if len(texts) > 10 else 1.0,
                          token_pattern=r"(?u)\b[A-Za-z\u0900-\u097F][A-Za-z0-9\u0900-\u097F\-]+\b")
    m = vec.fit_transform(texts)
    scores = np.asarray(m.sum(axis=0)).ravel()
    terms = vec.get_feature_names_out()
    order = scores.argsort()[::-1]
    picked = []
    for i in order:
        t = terms[i]
        if any(t in p or p in t for p, _ in picked) or t.isdigit():
            continue
        picked.append((t, float(scores[i])))
        if len(picked) >= top:
            break
    mx = picked[0][1] if picked else 1
    return [{"term": t, "score": round(s / mx, 3)} for t, s in picked]


def embed(texts, dims=100):
    """Semantic sentence embeddings via Latent Semantic Analysis (TF-IDF + truncated SVD), L2-normalised."""
    vec = TfidfVectorizer(ngram_range=(1, 2), stop_words="english", sublinear_tf=True)
    try:
        m = vec.fit_transform(texts)
    except ValueError:
        return np.zeros((len(texts), 1)), vec, None
    k = max(1, min(dims, m.shape[0] - 1, m.shape[1] - 1))
    if k < 2:
        return normalize(m.toarray()), vec, None
    svd = TruncatedSVD(n_components=k, random_state=42)
    return normalize(svd.fit_transform(m)), vec, svd


def project(vec, svd, texts):
    m = vec.transform(texts)
    return normalize(svd.transform(m) if svd is not None else m.toarray())


def textrank(emb):
    n = len(emb)
    if n == 0:
        return np.array([])
    if n == 1:
        return np.array([1.0])
    sim = np.clip(emb @ emb.T, 0, 1)
    np.fill_diagonal(sim, 0)
    g = nx.from_numpy_array(sim)
    pr = nx.pagerank(g, weight="weight", max_iter=200)
    s = np.array([pr[i] for i in range(n)])
    return s / s.max()


def topics(sent_texts, emb, lang="en"):
    n = len(sent_texts)
    if n < 6:
        return {"topics": [{"id": 0, "label": "Main topic", "terms": [], "size": n}], "labels": [0] * n, "silhouette": None, "k": 1, "coherence": None}
    best = (None, -1, None)
    for k in range(2, min(9, n // 3 + 1)):
        km = KMeans(n_clusters=k, n_init=5, random_state=42).fit(emb)
        if len(set(km.labels_)) < 2:
            continue
        s = silhouette_score(emb, km.labels_)
        if s > best[1]:
            best = (k, s, km.labels_)
    if best[0] is None:
        return {"topics": [{"id": 0, "label": "Main topic", "terms": [], "size": n}], "labels": [0] * n, "silhouette": None, "k": 1, "coherence": None}
    k, sil, labels = best
    out, coh = [], []
    for c in range(k):
        texts = [sent_texts[i] for i in range(n) if labels[i] == c]
        kws = tfidf_keywords(texts, lang, top=6) if texts else []
        terms = [x["term"] for x in kws]
        out.append({"id": int(c), "label": terms[0].title() if terms else f"Topic {c + 1}", "terms": terms, "size": len(texts), "subtopics": terms[1:4]})
        coh.append(umass_coherence(terms[:5], sent_texts))
    return {"topics": out, "labels": [int(x) for x in labels], "silhouette": round(float(sil), 4), "k": k,
            "coherence": round(float(np.mean([c for c in coh if c is not None])), 4) if any(c is not None for c in coh) else None}


def umass_coherence(terms, docs):
    if len(terms) < 2:
        return None
    low = [d.lower() for d in docs]
    df = {t: sum(t in d for d in low) for t in terms}
    score, pairs = 0.0, 0
    for i in range(1, len(terms)):
        for j in range(i):
            co = sum(terms[i] in d and terms[j] in d for d in low)
            if df[terms[j]]:
                score += np.log((co + 1) / df[terms[j]])
                pairs += 1
    return score / pairs if pairs else None


def entities(text):
    nlp = spacy_nlp()
    groups = defaultdict(Counter)
    if nlp is not None:
        doc = nlp(text[:300000])
        label_map = {"PERSON": "people", "ORG": "organizations", "GPE": "locations", "LOC": "locations", "DATE": "dates",
                     "PERCENT": "statistics", "MONEY": "statistics", "QUANTITY": "statistics", "CARDINAL": "numbers", "PRODUCT": "technologies",
                     "EVENT": "events", "NORP": "groups", "WORK_OF_ART": "works", "LAW": "laws"}
        for e in doc.ents:
            g = label_map.get(e.label_)
            if g and len(e.text) < 60:
                groups[g][e.text.strip()] += 1
    else:
        for m in re.findall(r"\b\d+(?:\.\d+)?\s*(?:%|percent|ms|s|kg|million|billion|k|\$)\b", text[:300000], re.I):
            groups["statistics"][m.strip()] += 1
        for m in YEAR_RE.findall(text[:300000]):
            groups["dates"][m] += 1
        for m in re.findall(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+)\b", text[:300000]):
            if len(m) < 50:
                groups["organizations"][m] += 1
    for m in re.findall(r"\b([A-Z]{2,}[A-Za-z0-9\-]*|[A-Z][a-z]+[A-Z][A-Za-z]+)\b", text[:300000]):
        if len(m) > 1 and m not in ("THE", "AND", "FOR"):
            groups["technologies"][m] += 1
    return {g: [{"text": t, "count": c} for t, c in cnt.most_common(15)] for g, cnt in groups.items()}


def relationships(sent_texts, keywords, top=30):
    terms = [k["term"] for k in keywords[:20]]
    edges = Counter()
    for s in sent_texts:
        low = s.lower()
        present = [t for t in terms if t in low]
        for i in range(len(present)):
            for j in range(i + 1, len(present)):
                edges[tuple(sorted((present[i], present[j])))] += 1
    return {"nodes": [{"id": t, "weight": k["score"]} for t, k in zip(terms, keywords[:20])],
            "edges": [{"source": a, "target": b, "weight": w, "relation": "co-occurs"} for (a, b), w in edges.most_common(top)]}


def svo_relations(text, limit=15):
    nlp = spacy_nlp()
    out = []
    if nlp is None:
        for m in re.finditer(r"\b([A-Z][A-Za-z0-9 \-]{2,35}?)\s+(uses|enables|improves|reduces|generates|extracts|analyzes|builds|requires|supports|includes|provides|achieves)\s+([A-Za-z0-9 \-]{3,40})", text[:60000]):
            out.append({"source": m.group(1).strip(), "relation": m.group(2).strip(), "target": m.group(3).strip()})
            if len(out) >= limit:
                break
        return out
    doc = nlp(text[:60000])
    for tok in doc:
        if tok.pos_ == "VERB":
            subj = [c for c in tok.children if c.dep_ in ("nsubj", "nsubjpass")]
            obj = [c for c in tok.children if c.dep_ in ("dobj", "attr", "pobj")]
            if subj and obj and not subj[0].is_stop and not obj[0].is_stop:
                out.append({"source": " ".join(w.text for w in subj[0].subtree)[:50], "relation": tok.lemma_ if tok.lemma_ else tok.text,
                            "target": " ".join(w.text for w in obj[0].subtree)[:50]})
        if len(out) >= limit:
            break
    return out


def research_section(heading):
    if not heading:
        return None
    h = heading.lower()
    for name, keys in RESEARCH_SECTIONS:
        if any(k in h for k in keys):
            return name
    return None


def detect_equations(text):
    return list(dict.fromkeys(m.group(0).strip("$ ") for m in EQ_RE.finditer(text)))[:10]


def numeric_pairs(text):
    pairs, seen = [], set()
    for m in NUM_PAIR.finditer(text):
        label = m.group(1).strip(" -:")
        if label.lower() in seen or len(label) < 2 or YEAR_RE.fullmatch(m.group(2)):
            continue
        seen.add(label.lower())
        pairs.append({"label": label[:28], "value": float(m.group(2)), "unit": (m.group(3) or "").strip()})
    return pairs


def years(text):
    return sorted(set(YEAR_RE.findall(text)))


def flesch(text):
    ws = re.findall(r"[A-Za-z]+", text)
    if not ws:
        return None
    sents = max(1, len(re.findall(r"[.!?]+", text)))
    syl = sum(max(1, len(re.findall(r"[aeiouy]+", w.lower()))) for w in ws)
    return round(206.835 - 1.015 * (len(ws) / sents) - 84.6 * (syl / len(ws)), 1)
