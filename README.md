# SlideMind AI
**Automatic Multimedia Presentation Generation Using NLP** (Final-year B.Tech CSE project)
*Transform Documents and Ideas into Intelligent Multimedia Presentations.*

## Stack
| Layer | Technology |
|---|---|
| Frontend | React 19, Tailwind, shadcn/ui, Recharts, KaTeX |
| Backend | FastAPI (async), background asyncio jobs |
| Database | MongoDB (platform constraint, replaces PostgreSQL; same 23 entities as collections with indexes) |
| NLP | scikit-learn (TF-IDF, TruncatedSVD/LSA, K-Means, silhouette), NetworkX (TextRank), spaCy `en_core_web_sm` (NER, dependency SVO), langdetect |
| Documents | PyMuPDF (PDF + tables + PDF→PPT), python-docx, python-pptx, BeautifulSoup (URLs) |
| Generative AI | Claude Opus 5.5 (text), Gemini Nano Banana (images), OpenAI tts-1 (narration) via Emergent universal key |
| Export | python-pptx (native editable text/shapes/charts), ReportLab (PDF), standalone HTML |
| Auth | Emergent-managed Google sign-in, httpOnly session cookie, role-based admin |
| Storage | Emergent object storage (uploads, images, audio) |
| Email | Emergent managed Resend (collaborator invitations) |

## Run
Services are supervisor-managed: backend `0.0.0.0:8001` (all routes under `/api`), frontend `:3000`.
```
cd backend && pip install -r requirements.txt && python -m spacy download en_core_web_sm
cd frontend && yarn install
```
Backend env (`backend/.env`): `MONGO_URL, DB_NAME, CORS_ORIGINS, EMERGENT_LLM_KEY, LLM_PROVIDER, LLM_MODEL, IMAGE_MODEL, TTS_MODEL, EMERGENT_EMAIL_KEY, EMAIL_FROM_NAME, ADMIN_EMAILS, MAX_UPLOAD_MB`.
Switch AI providers by changing `LLM_PROVIDER`/`LLM_MODEL` only (`core/ai.py` is the single abstraction).

Unit tests: `cd backend && python -m pytest tests -q` (NLP engine, layout rules, palette contrast, ROUGE, baselines).
Interactive API docs: `/docs` on the backend (FastAPI OpenAPI). 

## Module map
```
backend/
  core/      config, db (indexes), auth (Google session, RBAC), storage, ai (provider abstraction), emailer
  nlp/       extract (PDF/DOCX/PPTX/TXT/URL+SSRF guard) · preprocess · analysis (TF-IDF, LSA, TextRank, topics, NER, relations) · segmentation (hybrid + baselines)
  design/    themes (10 themes, palette generator, WCAG contrast) · layout (rule/score layout engine + element placement) · evaluator (quality, ROUGE, similarity)
  services/  pipeline (16-stage job orchestrator) · generation (grounded LLM prompts, images, study) · exporter (PPTX/PDF/HTML)
  routes/    documents · presentations (CRUD, jobs, editor ops, assistant, versions, export, share, comments, analytics, assets) · admin (+ research lab)
frontend/src/
  pages/     Landing, Login, Dashboard, NewPresentation (Upload→Configure→Generate), Progress, Review, Editor, Present, SharedView, Settings, Admin, Research
  components/ SlideRenderer (JSON→canvas, drag/resize), Slideshow (presenter view), EditorPanels, AssistantPanel, ReviewPanels, SourceStep, ConfigStep
```
See `docs/ARCHITECTURE.md` for algorithms, data model, API and evaluation methodology, and `docs/CHECKLIST.md` for feature status.
