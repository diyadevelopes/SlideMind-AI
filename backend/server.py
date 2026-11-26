import logging
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

load_dotenv(BACKEND_DIR / ".env")

from fastapi import FastAPI, APIRouter, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.cors import CORSMiddleware
from core.db import db, ensure_indexes, now_iso
from core.auth import router as auth_router
from core.storage import init_storage
from routes.documents import router as docs_router
from routes.presentations import router as pres_router
from routes.admin import router as admin_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

FRONTEND_BUILD_DIR = BACKEND_DIR.parent / "frontend" / "build"
_mongo_proc = None


def _ensure_local_mongodb():
    global _mongo_proc
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        if s.connect_ex(("127.0.0.1", 27017)) == 0:
            return
    mongod_candidates = [
        Path(r"C:\Program Files\MongoDB\Server\8.0\bin\mongod.exe"),
        Path(r"C:\Program Files\MongoDB\Server\7.0\bin\mongod.exe"),
        Path(r"C:\Program Files\MongoDB\Server\6.0\bin\mongod.exe"),
    ]
    mongod = next((p for p in mongod_candidates if p.exists()), None)
    if not mongod:
        logger.warning("mongod.exe not found in default paths; assuming external MongoDB")
        return
    data_dir = BACKEND_DIR / ".mongo_data"
    data_dir.mkdir(parents=True, exist_ok=True)
    log_file = data_dir / "mongod.log"
    logger.info(f"Starting local MongoDB from {mongod} (dbpath={data_dir})")
    _mongo_proc = subprocess.Popen(
        [str(mongod), "--dbpath", str(data_dir), "--port", "27017", "--bind_ip", "127.0.0.1", "--logpath", str(log_file)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(5):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.3)
            if s.connect_ex(("127.0.0.1", 27017)) == 0:
                logger.info("Local MongoDB is ready on 127.0.0.1:27017")
                return
        time.sleep(0.2)


app = FastAPI(title="SlideMind AI API", version="1.0.0", description="Hybrid NLP + generative AI presentation generation")
api = APIRouter(prefix="/api")


@api.get("/")
async def root():
    return {"service": "SlideMind AI", "status": "ok"}


for r in (auth_router, docs_router, pres_router, admin_router):
    api.include_router(r)
app.include_router(api)

app.add_middleware(CORSMiddleware, allow_credentials=True, allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","), allow_methods=["*"], allow_headers=["*"],
                   expose_headers=["Content-Disposition", "X-Export-Validation"])


@app.on_event("startup")
async def startup():
    await ensure_indexes()
    r = await db.generation_jobs.update_many({"status": {"$in": ["queued", "running"]}}, {"$set": {"status": "failed", "error": "Interrupted by a server restart — press Retry to resume", "finished_at": now_iso()}})
    if r.modified_count:
        logger.info(f"Recovered {r.modified_count} interrupted jobs")
    try:
        init_storage()
    except Exception as e:
        logger.error(f"Storage init failed: {e}")
    try:
        from nlp.analysis import spacy_nlp
        spacy_nlp()
    except Exception as e:
        logger.error(f"spaCy load failed: {e}")


@app.on_event("shutdown")
async def shutdown():
    global _mongo_proc
    from core.db import client
    client.close()
    if _mongo_proc is not None and _mongo_proc.poll() is None:
        _mongo_proc.terminate()


if (FRONTEND_BUILD_DIR / "static").exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_BUILD_DIR / "static")), name="static")


@app.get("/{full_path:path}", include_in_schema=False)
async def serve_spa(full_path: str):
    if full_path.startswith("api/") or full_path in ("api", "docs", "redoc", "openapi.json"):
        raise HTTPException(404, "Not found")
    if FRONTEND_BUILD_DIR.exists():
        candidate = (FRONTEND_BUILD_DIR / full_path).resolve()
        if full_path and candidate.is_file() and str(candidate).startswith(str(FRONTEND_BUILD_DIR.resolve())):
            return FileResponse(str(candidate))
        index_file = FRONTEND_BUILD_DIR / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
    return {"service": "SlideMind AI", "status": "ok", "note": "Frontend build not found"}


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
