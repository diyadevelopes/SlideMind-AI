import copy
import json
import re
import socket
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from motor.motor_asyncio import AsyncIOMotorClient
from core.config import MONGO_URL, DB_NAME

LOCAL_DB_FILE = Path(__file__).resolve().parent.parent / ".local_db.json"


def _can_connect_mongo(url: str) -> bool:
    try:
        p = urlparse(url)
        host = p.hostname or "127.0.0.1"
        port = p.port or 27017
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(0.5)
            return s.connect_ex((host, port)) == 0
    except Exception:
        return False


def _get_nested(doc: dict, key: str):
    cur = doc
    for part in key.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        elif isinstance(cur, list):
            if part.isdigit() and int(part) < len(cur):
                cur = cur[int(part)]
            else:
                return [x.get(part) for x in cur if isinstance(x, dict) and part in x]
        else:
            return None
    return cur


def _set_nested(doc: dict, key: str, val, match_filter: dict = None):
    parts = key.split(".")
    cur = doc
    for i, part in enumerate(parts[:-1]):
        if part == "$" and isinstance(cur, list) and match_filter:
            idx = 0
            for k, v in match_filter.items():
                if "." in k:
                    sub_k = k.split(".", 1)[1]
                    for j, item in enumerate(cur):
                        if isinstance(item, dict) and item.get(sub_k) == v:
                            idx = j
                            break
            cur = cur[idx]
        elif isinstance(cur, list) and part.isdigit():
            cur = cur[int(part)]
        else:
            if part not in cur or not isinstance(cur[part], (dict, list)):
                cur[part] = {}
            cur = cur[part]
    last = parts[-1]
    if isinstance(cur, list) and last.isdigit():
        cur[int(last)] = copy.deepcopy(val)
    elif isinstance(cur, dict):
        cur[last] = copy.deepcopy(val)


def _match(doc: dict, flt: dict) -> bool:
    if not flt:
        return True
    for k, cond in flt.items():
        if k == "$or":
            if not any(_match(doc, sub) for sub in cond):
                return False
            continue
        val = _get_nested(doc, k)
        if isinstance(cond, dict):
            for op, target in cond.items():
                if op == "$in":
                    if isinstance(val, list):
                        if not any(v in target for v in val):
                            return False
                    elif val not in target:
                        return False
                elif op == "$ne":
                    if val == target:
                        return False
                elif op == "$regex":
                    flags = re.I if "i" in cond.get("$options", "") else 0
                    if not re.search(target, str(val or ""), flags):
                        return False
        else:
            if isinstance(val, list) and not isinstance(cond, list):
                if cond not in val:
                    return False
            elif val != cond:
                return False
    return True


def _project(doc: dict, proj: dict | None) -> dict:
    res = copy.deepcopy(doc)
    res.pop("_id", None)
    if not proj:
        return res
    includes = {k for k, v in proj.items() if k != "_id" and v}
    excludes = {k for k, v in proj.items() if k != "_id" and not v}
    if includes:
        out = {}
        for k in includes:
            top = k.split(".")[0]
            if top in res:
                out[top] = res[top]
        return out
    for k in excludes:
        if "." not in k:
            res.pop(k, None)
    return res


class _UpdateResult:
    def __init__(self, matched: int, modified: int):
        self.matched_count = matched
        self.modified_count = modified


class _LocalCursor:
    def __init__(self, docs: list):
        self._docs = docs

    def sort(self, key: str, direction: int = 1):
        self._docs.sort(key=lambda d: str(d.get(key) or ""), reverse=(direction < 0))
        return self

    async def to_list(self, limit: int = 1000):
        return self._docs[:limit] if limit else self._docs


class _LocalCollection:
    def __init__(self, db_store: "_LocalDB", name: str):
        self._db = db_store
        self._name = name

    def _rows(self) -> list:
        return self._db._data.setdefault(self._name, [])

    async def create_index(self, *args, **kwargs):
        return "ok"

    async def find_one(self, flt: dict = None, proj: dict = None):
        for r in self._rows():
            if _match(r, flt or {}):
                return _project(r, proj)
        return None

    def find(self, flt: dict = None, proj: dict = None):
        matched = [_project(r, proj) for r in self._rows() if _match(r, flt or {})]
        return _LocalCursor(matched)

    async def insert_one(self, doc: dict):
        d = copy.deepcopy(doc)
        d.setdefault("_id", uuid.uuid4().hex)
        self._rows().append(d)
        self._db._save()
        return d

    async def update_one(self, flt: dict, upd: dict, upsert: bool = False):
        for r in self._rows():
            if _match(r, flt):
                self._apply_update(r, upd, flt)
                self._db._save()
                return _UpdateResult(1, 1)
        if upsert:
            new_doc = {k: v for k, v in flt.items() if not k.startswith("$") and "." not in k and not isinstance(v, dict)}
            self._apply_update(new_doc, upd, flt)
            self._rows().append(new_doc)
            self._db._save()
            return _UpdateResult(1, 1)
        return _UpdateResult(0, 0)

    async def update_many(self, flt: dict, upd: dict):
        matched = 0
        for r in self._rows():
            if _match(r, flt):
                self._apply_update(r, upd, flt)
                matched += 1
        if matched:
            self._db._save()
        return _UpdateResult(matched, matched)

    def _apply_update(self, doc: dict, upd: dict, flt: dict):
        for k, v in upd.get("$set", {}).items():
            _set_nested(doc, k, v, flt)
        for k, v in upd.get("$push", {}).items():
            arr = _get_nested(doc, k)
            if not isinstance(arr, list):
                _set_nested(doc, k, [copy.deepcopy(v)], flt)
            else:
                arr.append(copy.deepcopy(v))

    async def delete_one(self, flt: dict):
        rows = self._rows()
        for i, r in enumerate(rows):
            if _match(r, flt):
                rows.pop(i)
                self._db._save()
                return _UpdateResult(1, 1)
        return _UpdateResult(0, 0)

    async def delete_many(self, flt: dict):
        rows = self._rows()
        keep = [r for r in rows if not _match(r, flt)]
        removed = len(rows) - len(keep)
        if removed:
            self._db._data[self._name] = keep
            self._db._save()
        return _UpdateResult(removed, removed)

    async def count_documents(self, flt: dict):
        return sum(1 for r in self._rows() if _match(r, flt or {}))

    def aggregate(self, pipeline: list):
        rows = [copy.deepcopy(r) for r in self._rows()]
        for stage in pipeline:
            if "$match" in stage:
                rows = [r for r in rows if _match(r, stage["$match"])]
            elif "$group" in stage:
                grp = stage["$group"]
                id_expr = grp.get("_id")
                buckets = {}
                for r in rows:
                    key = r.get(id_expr[1:]) if isinstance(id_expr, str) and id_expr.startswith("$") else id_expr
                    b = buckets.setdefault(key, {"_id": key})
                    for fk, fexpr in grp.items():
                        if fk == "_id":
                            continue
                        if isinstance(fexpr, dict) and "$sum" in fexpr:
                            s_target = fexpr["$sum"]
                            inc = r.get(s_target[1:], 0) if isinstance(s_target, str) and s_target.startswith("$") else int(s_target)
                            b[fk] = b.get(fk, 0) + (inc or 0)
                rows = list(buckets.values())
        return _LocalCursor(rows)


class _LocalDB:
    def __init__(self, path: Path):
        self._path = path
        self._data = {}
        if path.exists():
            try:
                self._data = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                self._data = {}

    def _save(self):
        try:
            self._path.write_text(json.dumps(self._data), encoding="utf-8")
        except Exception:
            pass

    def __getattr__(self, name: str):
        return _LocalCollection(self, name)


class _HybridDBProxy:
    def __init__(self):
        self._motor_client = None
        self._motor_db = None
        self._local_db = _LocalDB(LOCAL_DB_FILE)
        self._use_motor = None

    def _active(self):
        if self._use_motor is None:
            self._use_motor = _can_connect_mongo(MONGO_URL)
            if self._use_motor:
                self._motor_client = AsyncIOMotorClient(MONGO_URL, serverSelectionTimeoutMS=1500)
                self._motor_db = self._motor_client[DB_NAME]
        return self._motor_db if self._use_motor else self._local_db

    def __getattr__(self, name: str):
        return getattr(self._active(), name)

    def close(self):
        if self._motor_client is not None:
            self._motor_client.close()


client = _HybridDBProxy()
db = client


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def ensure_indexes():
    for col, key, kw in [
        (db.users, "user_id", {"unique": True, "sparse": True}),
        (db.users, "email", {"unique": True, "sparse": True}),
        (db.user_sessions, "session_token", {"unique": True, "sparse": True}),
        (db.documents, [("user_id", 1), ("created_at", -1)], {}),
        (db.presentations, [("user_id", 1), ("updated_at", -1)], {}),
        (db.presentations, "share_token", {}),
        (db.generation_jobs, [("user_id", 1), ("created_at", -1)], {}),
        (db.versions, [("presentation_id", 1), ("created_at", -1)], {}),
        (db.media_assets, "asset_id", {"unique": True, "sparse": True}),
        (db.analytics, [("presentation_id", 1), ("created_at", -1)], {}),
        (db.comments, "presentation_id", {}),
        (db.evaluations, "presentation_id", {}),
    ]:
        try:
            await col.create_index(key, **kw)
        except Exception:
            pass
