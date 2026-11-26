# SlideMind AI — Technical Documentation

## 1. Problem, objectives, scope
Manual slide preparation from long documents is slow and inconsistent. SlideMind converts unstructured sources into structured, editable, audience-specific, source-grounded presentations. Scope: PDF/DOCX/PPTX/TXT/pasted text/web pages, English + Hindi (+ other languages via the LLM), 10 themes, PPTX/PDF/HTML export. Out of scope in this deployment: OCR (Tesseract not installed), speech-to-text, YouTube transcripts, CLIP, BERTScore (marked as unavailable in the UI).

## 2. Architecture
```mermaid
flowchart LR
  UI[React SPA] -->|/api REST, cookie session| API[FastAPI routers]
  API --> EXT[nlp.extract]
  API --> JOB[services.pipeline (async job)]
  JOB --> PRE[nlp.preprocess] --> ANA[nlp.analysis] --> SEG[nlp.segmentation]
  SEG --> LAY[design.layout] --> GEN[services.generation (LLM, images)]
  GEN --> EV[design.evaluator] --> DB[(MongoDB)]
  API --> XP[services.exporter] 
  GEN --> OBJ[(Object storage)]
```
Traditional NLP decides **what** goes on each slide (selection, segmentation, ordering, layout); generative AI only decides **how it is worded** (titles, condensed bullets, notes, translations, assistant edits). Offline mode skips every generative step.

## 3. NLP pipeline (16 stages, each timed and shown live)
1 Extraction (structure-aware blocks: heading/paragraph/list/table/caption/reference with page) · 2 Preprocessing (NFKC normalisation, de-hyphenation, regex sentence splitter aware of abbreviations and Devanagari danda, word tokens, exact-duplicate removal, language detection) · 3 NLP analysis (LSA sentence embeddings = TF-IDF(1–2 grams) → TruncatedSVD ≤100 dims, L2-normalised; Flesch) · 4 Keywords (TF-IDF 1–3-gram keyphrases with sub-phrase de-duplication) · 5 Topics (K-Means, k∈[2,8] chosen by silhouette; labels from cluster TF-IDF; UMass coherence) · 6 NER (spaCy + acronym/technology patterns) · 7 Semantic (TextRank via PageRank on cosine graph; near-duplicate pairs >0.9; cross-document overlaps; keyword co-occurrence graph; dependency SVO relations) · 8 Summarisation (TextRank extractive top-6; LLM abstractive constrained to those sentences) · 9 Segmentation · 10 Sequencing · 11 Visual retrieval · 12 Layout selection · 13 Slide generation · 14 Speaker notes · 15 Quality evaluation · 16 Assembly (presentation, analysis, evaluation and version 1 stored).

## 4. Hybrid slide-segmentation algorithm (proposed)
For each paragraph unit *u*: I_u = 0.6·max TextRank(u) + 0.4·keyword-hit ratio; R_u = cos(emb_u, document centroid); C_u = words/sentence/35 + 5·digit density + 0.5·proper-noun density; all min-max normalised.
**S_u = α·I_u + β·R_u + γ·C_u** (defaults α=0.5, β=0.3, γ=0.2; γ shifted by audience, e.g. +0.15 researchers, −0.15 school).
Slide budget N from duration (≈ duration × density factor + 2, capped by document length) or explicit count; N_content = N − fixed slides (title, summary, conclusion, agenda if N≥9, references if present).
Agglomerative adjacent merging: while segments > N_content merge the adjacent pair maximising `cos(a,b) − 0.35·[heading boundary] − 1.0·[document boundary] + 0.25·(1 − size/cap) − 2·[size>cap]` with cap = 1.8·total/N. If nothing is mergeable the lowest-S segment is dropped (content allocation). Bullets per slide = density base × (0.75 + 0.5·S/S_max), chosen by TextRank, kept in source order. Research mode re-orders by canonical section order. Multiple documents are grouped by dominant topic. Weights are tuned in the Research Lab over a grid with objective 0.5·coherence + 0.3·boundary alignment + 0.2·separation.

Baselines: (1) fixed word-count chunks of ⌈words/N⌉; (2) contiguous runs of K-Means topic labels merged to N. Metrics: intra-slide coherence, inter-slide separation, paragraph/heading boundary alignment, size balance, keyword coverage, ROUGE-1/2/L vs abstract or user reference, processing time.

## 5. Layout-selection algorithm (deterministic, unit-tested)
Features: words, bullets, numeric pairs, years, comparison cues, sequence cues, architecture cues, definitions, equations, image availability. Scores: text 1.0; two_column 1.2 if ≥5 bullets & >220 words; image_text 1.6 (+0.4 definition); full_image 1.3 for sparse slides; chart 2.2+ (≥3 source numbers); statistics 1.5 (1–2 numbers); timeline 1.9+ (≥3 years); process 1.7+ (≥2 sequence cues); diagram 1.65+ (≥2 architecture cues); comparison 1.8+ (≥2 contrast cues); equation 1.75. Highest score wins (ties broken alphabetically). Charts are built only from numbers parsed from the source.

## 6. Design engine
10 themes (colours, heading/body fonts, transitions, image style). Palette generator rotates the accent hue by a topic hash (±18°) and darkens/lightens until WCAG contrast ≥3:1. Elements are placed on a 1280×720 grid with 64px margins; text auto-fits by estimating wrapped lines.

## 7. Evaluator
Categories (0–100): completeness (keyword coverage), logical flow (adjacent-slide similarity near 0.35), readability (Flesch vs audience target), text density (15–90 words), grounding (bullet↔source cosine ≥0.35), grammar heuristics, visual consistency (theme fonts), image relevance (prompt↔slide similarity), design quality (overflow, out-of-bounds, contrast, small fonts, alignment). Weighted overall + slide warnings + suggestions. Scores are heuristic and shown with their criteria.

## 8. Data model (MongoDB collections ≈ requested tables)
users (+preferences = UserProfiles) · user_sessions · documents (+extracted = ExtractedContent) · analyses (Topics, Entities, SemanticRelationships, summary) · presentations (settings = PresentationSettings, slides[] = Slides with elements[] = SlideElements, notes = SpeakerNotes, share + permissions = SharingPermissions, theme_data) · media_assets · versions · generation_jobs · exported_files · comments · analytics · evaluations · experiments · study_sets · assistant_messages · settings (theme management). Themes and layout templates are code-defined (`design/themes.py`, `design/layout.py`).
Slide schema: `{id, kind, title, layout, layout_scores, elements:[{id,type:text|image|shape|chart|diagram|equation|video, x,y,w,h,z, style, content|asset_id|data|nodes|latex}], bullets:[{text, source_sid, supplementary}], sources:[{document_id,page,heading,sentence_id,text}], notes, transition, background, ai, audio_url}`.

## 9. API (all under /api)
Auth: POST /auth/session, GET /auth/me, POST /auth/logout, PATCH /auth/profile, GET /auth/sessions, POST /auth/logout-all.
Documents: POST /documents/upload (multipart), /documents/text, /documents/url, GET /documents, GET/DELETE /documents/{id}, POST /documents/{id}/convert (PDF→PPT).
Presentations: POST/GET /presentations, GET/PUT/DELETE /presentations/{id}, POST …/duplicate, …/regenerate, …/theme, …/assistant, …/evaluate, GET …/evaluations, …/compare, …/similarity, …/analysis, …/versions, POST …/versions/{vid}/restore, POST …/study/{quiz|flashcards}, …/slides/{sid}/layout, …/slides/{sid}/regenerate, …/slides/{sid}/narration, POST …/export/{pptx|pdf|html}, POST …/share, GET/POST …/comments, GET …/analytics.
Jobs: GET /jobs/{id}, POST /jobs/{id}/cancel, POST /jobs/{id}/retry. Sharing: GET /shared/{token}, POST /shared/{token}/events. Assets: POST /assets/upload, GET /assets/{id}. Admin: /admin/stats, /admin/users, /admin/jobs, /admin/settings, /admin/themes. Research: /research/experiments, /research/summary, /research/report.csv. Misc: /themes, /ai/status, /usage, DELETE /account/data.

## 10. Security
Google OAuth session in httpOnly Secure SameSite=None cookie; RBAC (`require_admin`); every presentation access checks owner/permission; file extension + magic-byte + size validation; URL import resolves DNS and blocks private/loopback/link-local/reserved IPs on every redirect hop (SSRF); HTML export escapes all text; per-user rate limits for generation/AI/invites; secrets only in backend env; soft-delete + "delete my data"; interrupted jobs are marked failed on restart and can be retried.

## 11. Limitations & future scope
No OCR/STT/YouTube/CLIP/BERTScore/transformer summariser installed (architecture slots exist in `core/ai.py` status). Collaboration is comment/suggestion + shared edit access, not real-time co-editing. Future: Sentence-BERT embeddings, BERTopic, CLIP re-ranking of multiple image candidates, CRDT live editing, human evaluation questionnaire module.
