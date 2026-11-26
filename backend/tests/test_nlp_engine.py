import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import os
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from nlp import extract, preprocess, analysis as A, segmentation as SEG
from design import layout as L, themes as T, evaluator as EV

DOC = """# Machine Learning Overview

Machine learning is defined as a field of artificial intelligence that enables systems to learn from data. It refers to algorithms that improve with experience.

## Supervised Learning
Supervised learning uses labelled data. First, data is collected. Then, features are extracted. Next, a model is trained. Finally, the model is evaluated on test data.

## Results
Accuracy reached 92%. Precision was 88%. Recall was 85%. F1 Score was 86%.

## History
In 1957 the perceptron was introduced. In 1986 backpropagation was popularised. In 2012 deep learning achieved a breakthrough. In 2017 transformers were proposed.

## Comparison
Supervised learning versus unsupervised learning: supervised needs labels whereas unsupervised does not. Advantages of supervised learning include accuracy; disadvantages include labelling cost.
"""


def _prep():
    ex = extract.extract_text(DOC)
    units, sents, _ = preprocess.build_units([{"document_id": "d1", "name": "doc", "blocks": ex["blocks"]}])
    texts = [s["text"] for s in sents]
    emb, _, _ = A.embed(texts)
    return ex, units, sents, texts, emb


def test_extraction_structure():
    ex = extract.extract_text(DOC)
    assert ex["stats"]["headings"] >= 5


def test_sentences_and_keywords():
    _, units, sents, texts, emb = _prep()
    assert len(sents) >= 15
    kws = A.tfidf_keywords(texts)
    assert any("learning" in k["term"] for k in kws)


def test_textrank_and_hybrid_segmentation_respects_headings():
    _, units, sents, texts, emb = _prep()
    tr = A.textrank(emb)
    segs = SEG.hybrid_segment(units, sents, emb, tr, A.tfidf_keywords(texts), 5)
    assert 1 <= len(segs) <= 5
    m = SEG.segmentation_metrics(segs, sents, emb)
    assert m["paragraph_boundary_alignment"] == 1.0


def test_layout_rules_deterministic():
    base = {"kind": "content", "bullets": [{"text": "a"}] * 3, "equations": [], "numeric": [], "years": []}
    chart = {**base, "segment_text": "x", "numeric": [{"label": "A", "value": 1}, {"label": "B", "value": 2}, {"label": "C", "value": 3}]}
    assert L.select_layout(chart, {})[0] == "chart"
    tl = {**base, "segment_text": "y", "years": ["1957", "1986", "2012"]}
    assert L.select_layout(tl, {})[0] == "timeline"
    proc = {**base, "segment_text": "First collect. Then train. Next evaluate. Finally deploy."}
    assert L.select_layout(proc, {})[0] == "process"
    cmp_ = {**base, "segment_text": "A versus B, whereas C. Advantages and disadvantages."}
    assert L.select_layout(cmp_, {})[0] == "comparison"


def test_numeric_extraction_no_invention():
    pairs = A.numeric_pairs("Accuracy reached 92%. Precision was 88%.")
    assert [p["value"] for p in pairs] == [92.0, 88.0]


def test_palette_contrast():
    for k in T.THEMES:
        p = T.palette(k, "machine learning")
        assert p["contrast_accent"] >= 3.0


def test_rouge():
    assert EV.rouge_n("the cat sat", "the cat sat", 1) == 1.0
    assert EV.rouge_l("a b c d", "a c d") > 0.8


def test_baselines():
    _, units, sents, texts, emb = _prep()
    assert len(SEG.fixed_segment(sents, 4)) >= 3
    tp = A.topics(texts, emb)
    assert len(SEG.topic_segment(sents, tp["labels"], 4)) <= 4
