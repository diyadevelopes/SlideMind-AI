import asyncio
import json
import os
from pathlib import Path
import requests
from core.config import EMERGENT_LLM_KEY, APP_NAME

STORAGE_BASE = (os.environ.get("INTEGRATION_PROXY_URL") or "").strip() or "https://integrations.emergentagent.com"
STORAGE_URL = STORAGE_BASE.rstrip("/") + "/objstore/api/v1/storage"
LOCAL_STORAGE_DIR = Path(__file__).parent.parent / ".local_storage"
_key = None


def init_storage(force: bool = False):
    global _key
    LOCAL_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    if _key and not force:
        return _key
    if os.environ.get("USE_REMOTE_STORAGE") != "true":
        _key = "local"
        return _key
    try:
        r = requests.post(f"{STORAGE_URL}/init", json={"emergent_key": EMERGENT_LLM_KEY}, timeout=5)
        r.raise_for_status()
        _key = r.json()["storage_key"]
        return _key
    except Exception:
        _key = "local"
        return _key


def _local_put(path: str, data: bytes, ctype: str) -> dict:
    full = LOCAL_STORAGE_DIR / path
    full.parent.mkdir(parents=True, exist_ok=True)
    full.write_bytes(data)
    full.with_suffix(full.suffix + ".meta.json").write_text(json.dumps({"content_type": ctype}))
    return {"path": path, "size": len(data)}


def _local_get(path: str):
    full = LOCAL_STORAGE_DIR / path
    meta_file = full.with_suffix(full.suffix + ".meta.json")
    ctype = "application/octet-stream"
    if meta_file.exists():
        try:
            ctype = json.loads(meta_file.read_text()).get("content_type", ctype)
        except Exception:
            pass
    return full.read_bytes(), ctype


def _put(path, data, ctype):
    key = init_storage()
    if key == "local":
        return _local_put(path, data, ctype)
    try:
        r = requests.put(f"{STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": key, "Content-Type": ctype}, data=data, timeout=30)
        if r.status_code == 404:
            r = requests.put(f"{STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": init_storage(True), "Content-Type": ctype}, data=data, timeout=30)
        r.raise_for_status()
        return r.json()
    except Exception:
        return _local_put(path, data, ctype)


def _get(path):
    local_file = LOCAL_STORAGE_DIR / path
    if local_file.exists():
        return _local_get(path)
    key = init_storage()
    if key == "local":
        return _local_get(path)
    try:
        r = requests.get(f"{STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": key}, timeout=30)
        r.raise_for_status()
        return r.content, r.headers.get("Content-Type", "application/octet-stream")
    except Exception:
        return _local_get(path)


async def put_object(path: str, data: bytes, ctype: str) -> dict:
    return await asyncio.to_thread(_put, f"{APP_NAME}/{path}", data, ctype)


async def get_object(path: str):
    return await asyncio.to_thread(_get, path)
