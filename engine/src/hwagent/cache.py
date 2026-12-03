"""SQLite TTL cache for supplier lookups (stock, price, datasheets)."""
import json
import sqlite3
import time
from pathlib import Path

from . import tools
from typing import Any, Callable

DEFAULT_PATH = tools.CACHE_DIR / "suppliers.sqlite"  # not relative to the working directory


class Cache:
    def __init__(self, path: Path | str = DEFAULT_PATH):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path))
        self.db.execute("create table if not exists kv (k text primary key, v text, at real)")

    def get(self, key: str, ttl: float) -> Any | None:
        row = self.db.execute("select v, at from kv where k=?", (key,)).fetchone()
        if row and time.time() - row[1] <= ttl:
            return json.loads(row[0])
        return None

    def put(self, key: str, value: Any) -> None:
        self.db.execute("insert or replace into kv values (?,?,?)", (key, json.dumps(value), time.time()))
        self.db.commit()

    def fetch(self, key: str, ttl: float, loader: Callable[[], Any], offline: bool = False) -> Any:
        """Fresh hit -> cached. Miss -> loader(). Loader failure or offline -> stale value if any."""
        hit = self.get(key, ttl)
        if hit is not None:
            return hit
        stale = self.get(key, float("inf"))
        if offline:
            if stale is None:
                raise LookupError(f"offline and no cached value for {key}")
            return stale
        try:
            value = loader()
        except Exception:
            if stale is not None:  # shortcut: serve stale on any supplier error, add rate-limit-specific handling later
                return stale
            raise
        self.put(key, value)
        return value


def part_key(supplier: str, mpn: str, region: str = "global") -> str:
    return f"{supplier}:{region}:{mpn}".lower()
