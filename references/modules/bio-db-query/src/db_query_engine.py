"""
db_query_engine.py  —  高性能异步数据库查询引擎 (v4.1)
==========================================================
Architecture
------------
- asyncio + aiohttp  (replaces ThreadPoolExecutor)
- L1 in-memory LRU cache  (TTL=1h, 500 entries, thread-safe)
- L2 disk cache           (TTL=7 days, JSON files)
- Per-DB independent timeouts  (P0=5s, P1=10s, P2=20s, P3=30s)
- Global connection pool reuse (aiohttp.ClientSession)
- Graceful sync wrapper  (run_parallel / http_get / http_post)
  so all existing adapters work without modification
- fast_mode: only P0+P1 DBs, target <15 s wall-clock

Zero LLM API calls — pure Python.
"""

from __future__ import annotations

import os
import json
import time
import asyncio
import hashlib
import logging
import threading
import collections
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

# ── Optional aiohttp ──────────────────────────────────────────────────────────
try:
    import aiohttp
    _AIOHTTP_AVAILABLE = True
except ImportError:
    _AIOHTTP_AVAILABLE = False

import requests  # fallback + sync helpers

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("db_query_engine")

# ── Priority tier timeouts (seconds) ─────────────────────────────────────────
TIER_TIMEOUTS: Dict[str, int] = {
    "P0": 5,
    "P1": 10,
    "P2": 20,
    "P3": 30,
}
DEFAULT_TIMEOUT = 30

# DB → priority tier (mirrors query_orchestrator.PRIORITY_TIERS)
DB_PRIORITY_MAP: Dict[str, str] = {
    # P0
    "ncbi": "P0", "ncbi_gene": "P0",
    "uniprot": "P0",
    "ensembl": "P0",
    # P1
    "gtex": "P1",
    "string": "P1",
    "kegg": "P1",
    "opentargets": "P1",
    "clinvar": "P1",
    "chembl": "P1",
    "pdb": "P1",
    # P2
    "alphafold": "P2",
    "reactome": "P2",
    "gprofiler": "P2",
    "gnomad": "P2",
    "gwas": "P2",
    "disgenet": "P2",
    "mirdb": "P2",
    "mirtarbase": "P2",
    "cpg": "P2",
    "phosphosite": "P2",
    "dbptm": "P2",
    "rmbase": "P2",
    "m6a": "P2",
    "sirna": "P2",
    "primer": "P2",
    "geo": "P2",
    # P3
    "encori": "P3",
    "circbase": "P3",
    "circfunbase": "P3",
    "circrna": "P3",
    "lncrna": "P3",
    "lnc2cancer": "P3",
    "postar": "P3",
    "rnadisease": "P3",
    "timer": "P3",
    "tisidb": "P3",
    "immport": "P3",
    "hmdb": "P3",
    "pharmgkb": "P3",
    "ttd": "P3",
    "drugbank": "P3",
    "omim": "P3",
    "pubchem": "P3",
    "herb": "P3",
    "default": "P3",
}


def _get_tier(db_key: str) -> str:
    key = db_key.lower()
    for k, tier in DB_PRIORITY_MAP.items():
        if k in key:
            return tier
    return "P3"


def _get_timeout(db_key: str, override: Optional[int] = None) -> int:
    if override is not None:
        return override
    return TIER_TIMEOUTS.get(_get_tier(db_key), DEFAULT_TIMEOUT)


# ── L1 In-memory LRU cache (thread-safe) ─────────────────────────────────────
class _LRUCache:
    """Thread-safe LRU cache with per-entry TTL."""

    def __init__(self, maxsize: int = 500, ttl: int = 3600):
        self._maxsize = maxsize
        self._ttl = ttl
        self._cache: collections.OrderedDict = collections.OrderedDict()
        self._lock = threading.Lock()

    def _key(self, url: str, params: dict) -> str:
        raw = url + json.dumps(params, sort_keys=True)
        return hashlib.md5(raw.encode()).hexdigest()

    def get(self, url: str, params: dict) -> Tuple[bool, Any]:
        k = self._key(url, params)
        with self._lock:
            if k not in self._cache:
                return False, None
            entry_time, value = self._cache[k]
            if time.time() - entry_time > self._ttl:
                del self._cache[k]
                return False, None
            # Move to end (most recently used)
            self._cache.move_to_end(k)
            return True, value

    def set(self, url: str, params: dict, value: Any) -> None:
        k = self._key(url, params)
        with self._lock:
            if k in self._cache:
                self._cache.move_to_end(k)
            self._cache[k] = (time.time(), value)
            if len(self._cache) > self._maxsize:
                self._cache.popitem(last=False)  # evict oldest

    def clear(self) -> None:
        with self._lock:
            self._cache.clear()

    def stats(self) -> Dict:
        with self._lock:
            return {"size": len(self._cache), "maxsize": self._maxsize, "ttl": self._ttl}


L1_CACHE = _LRUCache(
    maxsize=int(os.environ.get("BIO_L1_CACHE_SIZE", 500)),
    ttl=int(os.environ.get("BIO_L1_CACHE_TTL", 3600)),
)

# ── L2 Disk cache ─────────────────────────────────────────────────────────────
CACHE_DIR = Path(os.environ.get("BIO_CACHE_DIR", Path.home() / ".bio_db_cache"))
CACHE_DIR.mkdir(parents=True, exist_ok=True)
CACHE_TTL_SECONDS = int(os.environ.get("BIO_CACHE_TTL", 86400 * 7))


def _disk_key(url: str, params: dict, suffix: str = "") -> str:
    raw = url + json.dumps(params, sort_keys=True) + suffix
    return hashlib.md5(raw.encode()).hexdigest()


def _disk_get(key: str) -> Optional[Any]:
    path = CACHE_DIR / f"{key}.json"
    if path.exists():
        age = time.time() - path.stat().st_mtime
        if age < CACHE_TTL_SECONDS:
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
    return None


def _disk_set(key: str, data: Any) -> None:
    path = CACHE_DIR / f"{key}.json"
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    except Exception:
        pass


# ── Rate limiter (token bucket, thread-safe) ──────────────────────────────────
class RateLimiter:
    def __init__(self, calls_per_second: float):
        self.min_interval = 1.0 / max(calls_per_second, 0.01)
        self._lock = threading.Lock()
        self._last_call = 0.0

    def wait(self):
        with self._lock:
            elapsed = time.time() - self._last_call
            wait_time = self.min_interval - elapsed
            if wait_time > 0:
                time.sleep(wait_time)
            self._last_call = time.time()


_RATE_LIMITERS: Dict[str, RateLimiter] = {
    "ncbi":           RateLimiter(3.0),
    "uniprot":        RateLimiter(2.0),
    "ensembl":        RateLimiter(10.0),
    "pdb":            RateLimiter(5.0),
    "alphafold":      RateLimiter(2.0),
    "gtex":           RateLimiter(2.0),
    "string":         RateLimiter(1.0),
    "jaspar":         RateLimiter(2.0),
    "kegg":           RateLimiter(2.0),
    "reactome":       RateLimiter(3.0),
    "chembl":         RateLimiter(3.0),
    "pubchem":        RateLimiter(5.0),
    "gwas":           RateLimiter(2.0),
    "disgenet":       RateLimiter(1.0),
    "opentargets":    RateLimiter(3.0),
    "gnomad":         RateLimiter(1.0),
    "encori":         RateLimiter(1.0),
    "circbase":       RateLimiter(1.0),
    "circfunbase":    RateLimiter(1.0),
    "circrna":        RateLimiter(1.0),
    "lncrna":         RateLimiter(1.0),
    "lnc2cancer":     RateLimiter(1.0),
    "postar":         RateLimiter(1.0),
    "rnadisease":     RateLimiter(1.0),
    "timer":          RateLimiter(1.0),
    "tisidb":         RateLimiter(1.0),
    "immport":        RateLimiter(1.0),
    "hmdb":           RateLimiter(2.0),
    "pharmgkb":       RateLimiter(2.0),
    "ttd":            RateLimiter(1.0),
    "drugbank":       RateLimiter(1.0),
    "omim":           RateLimiter(1.0),
    "default":        RateLimiter(2.0),
}

NCBI_API_KEY = os.environ.get("NCBI_API_KEY", "")
if NCBI_API_KEY:
    _RATE_LIMITERS["ncbi"] = RateLimiter(10.0)


def _get_limiter(db_key: str) -> RateLimiter:
    key = db_key.lower()
    for k in _RATE_LIMITERS:
        if k in key:
            return _RATE_LIMITERS[k]
    return _RATE_LIMITERS["default"]


# ── Sync HTTP session (fallback + adapters) ───────────────────────────────────
SESSION = requests.Session()
SESSION.headers.update({
    "User-Agent": "bio_db_query_skill/4.1 (academic research)",
    "Accept": "application/json",
})


def http_get(
    url: str,
    params: Optional[Dict] = None,
    headers: Optional[Dict] = None,
    db_key: str = "default",
    retries: int = 3,
    timeout: Optional[int] = None,
    use_cache: bool = True,
    return_text: bool = False,
) -> Optional[Any]:
    """
    Sync GET with L1+L2 cache, rate limiting, retry, per-DB timeout.
    Cache is checked BEFORE rate-limiter to avoid unnecessary waits.
    Backward-compatible with all v4 adapters.
    """
    params = params or {}
    if db_key == "ncbi" and NCBI_API_KEY:
        params["api_key"] = NCBI_API_KEY

    timeout = timeout or _get_timeout(db_key)
    suffix = "_text" if return_text else ""
    cache_key = _disk_key(url + suffix, params)

    # ── Cache checks FIRST (before rate-limiter) ──────────────────────────────
    if use_cache:
        hit, val = L1_CACHE.get(url + suffix, params)
        if hit:
            logger.debug(f"L1 hit: {url}")
            return val
        cached = _disk_get(cache_key)
        if cached is not None:
            logger.debug(f"L2 hit: {url}")
            L1_CACHE.set(url + suffix, params, cached)
            return cached

    limiter = _get_limiter(db_key)
    for attempt in range(retries):
        try:
            limiter.wait()
            resp = SESSION.get(url, params=params, headers=headers, timeout=timeout)
            if resp.status_code == 429:
                wait = 2 ** (attempt + 2)
                logger.warning(f"Rate limited by {db_key}, waiting {wait}s")
                time.sleep(wait)
                continue
            if resp.status_code in (404, 400):
                logger.debug(f"[{db_key}] {resp.status_code} for {url}")
                return None
            resp.raise_for_status()
            data = resp.text if return_text else _try_json(resp)
            if use_cache:
                _disk_set(cache_key, data)
                L1_CACHE.set(url + suffix, params, data)
            return data
        except requests.exceptions.Timeout:
            logger.warning(f"[{db_key}] Timeout ({timeout}s) attempt {attempt+1}/{retries}")
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
        except requests.exceptions.RequestException as e:
            wait = 2 ** attempt
            logger.warning(f"[{db_key}] attempt {attempt+1}/{retries} failed: {e}. Retry in {wait}s")
            time.sleep(wait)
    logger.error(f"[{db_key}] All {retries} attempts failed for {url}")
    return None


def http_post(
    url: str,
    json_body: Optional[Dict] = None,
    json_data: Optional[Dict] = None,
    data: Optional[Dict] = None,
    headers: Optional[Dict] = None,
    db_key: str = "default",
    retries: int = 3,
    timeout: Optional[int] = None,
    use_cache: bool = True,
) -> Optional[Any]:
    """
    Sync POST with L1+L2 cache, rate limiting, retry, per-DB timeout.
    Cache checked BEFORE rate-limiter. json_data is alias for json_body.
    """
    payload = json_body or json_data
    timeout = timeout or _get_timeout(db_key)
    _cache_body = payload or data or {}
    cache_key = _disk_key(url, _cache_body)

    # ── Cache checks FIRST ────────────────────────────────────────────────────
    if use_cache:
        hit, val = L1_CACHE.get(url, _cache_body)
        if hit:
            return val
        cached = _disk_get(cache_key)
        if cached is not None:
            L1_CACHE.set(url, _cache_body, cached)
            return cached

    limiter = _get_limiter(db_key)
    for attempt in range(retries):
        try:
            limiter.wait()
            resp = SESSION.post(url, json=payload, data=data,
                                headers=headers, timeout=timeout)
            if resp.status_code == 429:
                wait = 2 ** (attempt + 2)
                time.sleep(wait)
                continue
            if resp.status_code in (404, 400):
                return None
            resp.raise_for_status()
            result = _try_json(resp)
            if use_cache:
                _disk_set(cache_key, result)
                L1_CACHE.set(url, payload or data or {}, result)
            return result
        except requests.exceptions.Timeout:
            logger.warning(f"[{db_key}] POST Timeout ({timeout}s) attempt {attempt+1}/{retries}")
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
        except requests.exceptions.RequestException as e:
            wait = 2 ** attempt
            logger.warning(f"[{db_key}] POST attempt {attempt+1}/{retries} failed: {e}")
            time.sleep(wait)
    return None


def _try_json(resp: requests.Response) -> Any:
    try:
        return resp.json()
    except Exception:
        return resp.text


# ── Async engine (aiohttp) ────────────────────────────────────────────────────
_ASYNC_SESSION: Optional[Any] = None  # aiohttp.ClientSession
_ASYNC_SESSION_LOCK = asyncio.Lock() if False else None  # created lazily per-loop


async def _get_async_session() -> Any:
    """
    Get or create a shared aiohttp.ClientSession (per event loop, thread-safe).
    Uses a per-loop lock to prevent duplicate session creation.
    """
    global _ASYNC_SESSION
    if not _AIOHTTP_AVAILABLE:
        raise RuntimeError("aiohttp not installed; run: pip install aiohttp")

    # Fast path: session exists and is open
    if _ASYNC_SESSION is not None and not _ASYNC_SESSION.closed:
        return _ASYNC_SESSION

    # Slow path: create session (use asyncio.Lock for coroutine safety)
    # We store the lock on the loop to avoid cross-loop issues
    loop = asyncio.get_event_loop()
    lock_attr = "_bio_db_session_lock"
    if not hasattr(loop, lock_attr):
        setattr(loop, lock_attr, asyncio.Lock())
    async with getattr(loop, lock_attr):
        # Double-check after acquiring lock
        if _ASYNC_SESSION is None or _ASYNC_SESSION.closed:
            connector = aiohttp.TCPConnector(
                limit=100,          # max total connections
                limit_per_host=8,   # max per host (up from 5)
                ttl_dns_cache=300,
                enable_cleanup_closed=True,
                force_close=False,  # keep-alive
            )
            _ASYNC_SESSION = aiohttp.ClientSession(
                connector=connector,
                headers={
                    "User-Agent": "bio_db_query_skill/4.2 (academic research)",
                    "Accept": "application/json",
                },
                timeout=aiohttp.ClientTimeout(total=60),
            )
    return _ASYNC_SESSION


async def _async_get(
    url: str,
    params: Dict,
    db_key: str,
    timeout: int,
    retries: int = 2,
    return_text: bool = False,
) -> Optional[Any]:
    """Async GET with retry and per-DB timeout."""
    suffix = "_text" if return_text else ""

    # L1 check
    hit, val = L1_CACHE.get(url + suffix, params)
    if hit:
        return val

    # L2 check
    cache_key = _disk_key(url + suffix, params)
    cached = _disk_get(cache_key)
    if cached is not None:
        L1_CACHE.set(url + suffix, params, cached)
        return cached

    session = await _get_async_session()
    client_timeout = aiohttp.ClientTimeout(total=timeout)

    for attempt in range(retries):
        try:
            async with session.get(url, params=params,
                                   timeout=client_timeout) as resp:
                if resp.status == 429:
                    wait = 2 ** (attempt + 2)
                    logger.warning(f"[{db_key}] async rate limited, wait {wait}s")
                    await asyncio.sleep(wait)
                    continue
                if resp.status in (404, 400):
                    return None
                resp.raise_for_status()
                if return_text:
                    data = await resp.text()
                else:
                    try:
                        data = await resp.json(content_type=None)
                    except Exception:
                        data = await resp.text()
                _disk_set(cache_key, data)
                L1_CACHE.set(url + suffix, params, data)
                return data
        except asyncio.TimeoutError:
            logger.warning(f"[{db_key}] async timeout ({timeout}s) attempt {attempt+1}")
            if attempt < retries - 1:
                await asyncio.sleep(2 ** attempt)
        except Exception as e:
            logger.warning(f"[{db_key}] async attempt {attempt+1} failed: {e}")
            if attempt < retries - 1:
                await asyncio.sleep(2 ** attempt)
    return None


async def _async_post(
    url: str,
    payload: Optional[Dict],
    db_key: str,
    timeout: int,
    retries: int = 2,
) -> Optional[Any]:
    """Async POST with retry."""
    cache_key = _disk_key(url, payload or {})
    hit, val = L1_CACHE.get(url, payload or {})
    if hit:
        return val
    cached = _disk_get(cache_key)
    if cached is not None:
        L1_CACHE.set(url, payload or {}, cached)
        return cached

    session = await _get_async_session()
    client_timeout = aiohttp.ClientTimeout(total=timeout)

    for attempt in range(retries):
        try:
            async with session.post(url, json=payload,
                                    timeout=client_timeout) as resp:
                if resp.status == 429:
                    await asyncio.sleep(2 ** (attempt + 2))
                    continue
                if resp.status in (404, 400):
                    return None
                resp.raise_for_status()
                try:
                    data = await resp.json(content_type=None)
                except Exception:
                    data = await resp.text()
                _disk_set(cache_key, data)
                L1_CACHE.set(url, payload or {}, data)
                return data
        except asyncio.TimeoutError:
            logger.warning(f"[{db_key}] async POST timeout attempt {attempt+1}")
            if attempt < retries - 1:
                await asyncio.sleep(2 ** attempt)
        except Exception as e:
            logger.warning(f"[{db_key}] async POST attempt {attempt+1} failed: {e}")
            if attempt < retries - 1:
                await asyncio.sleep(2 ** attempt)
    return None


# ── Parallel executor (async-first, sync fallback) ────────────────────────────

async def _run_tasks_async(tasks: List[Dict]) -> Dict[str, Any]:
    """
    Run tasks concurrently using asyncio.
    Each task: {"key": str, "fn": callable, "args": list, "kwargs": dict}
    fn can be sync or async.
    """
    async def _wrap(task: Dict) -> Tuple[str, Any]:
        key = task["key"]
        fn = task["fn"]
        args = task.get("args", [])
        kwargs = task.get("kwargs", {})
        try:
            if asyncio.iscoroutinefunction(fn):
                result = await fn(*args, **kwargs)
            else:
                # Run sync function in thread pool to avoid blocking event loop
                loop = asyncio.get_event_loop()
                result = await loop.run_in_executor(None, lambda: fn(*args, **kwargs))
            return key, result
        except Exception as e:
            logger.error(f"Task '{key}' raised: {e}")
            return key, None

    results_list = await asyncio.gather(*[_wrap(t) for t in tasks])
    return dict(results_list)


def run_parallel(
    tasks: List[Dict],
    max_workers: int = 16,
    use_async: bool = True,
) -> Dict[str, Any]:
    """
    Run multiple query functions in parallel.

    Each task: {"key": str, "fn": callable, "args": list, "kwargs": dict}
    Returns: {key: result}

    Automatically uses asyncio if available, falls back to ThreadPoolExecutor.
    Backward-compatible with all v4 callers.
    """
    if not tasks:
        return {}

    if use_async and _AIOHTTP_AVAILABLE:
        # Try to get or create an event loop
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # Already inside an async context (e.g. Jupyter)
                # Use ThreadPoolExecutor fallback
                return _run_parallel_sync(tasks, max_workers)
            else:
                return loop.run_until_complete(_run_tasks_async(tasks))
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                return loop.run_until_complete(_run_tasks_async(tasks))
            finally:
                loop.close()
    else:
        return _run_parallel_sync(tasks, max_workers)


def _run_parallel_sync(tasks: List[Dict], max_workers: int = 16) -> Dict[str, Any]:
    """ThreadPoolExecutor fallback."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    results = {}
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_key = {
            executor.submit(t["fn"], *t.get("args", []), **t.get("kwargs", {})): t["key"]
            for t in tasks
        }
        for future in as_completed(future_to_key):
            key = future_to_key[future]
            try:
                results[key] = future.result()
            except Exception as e:
                logger.error(f"Task '{key}' raised: {e}")
                results[key] = None
    return results


# ── Unified result wrapper ────────────────────────────────────────────────────
def make_result(
    database: str,
    query: str,
    data: Any,
    status: str = "ok",
    error: str = "",
) -> Dict:
    return {
        "database": database,
        "query": query,
        "status": status,
        "error": error,
        "data": data,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


# ── Config loader ─────────────────────────────────────────────────────────────
_CONFIG_DIR = Path(__file__).parent.parent / "config"
_DB_REGISTRY = None
_QUERY_TEMPLATES = None


def load_config(name: str) -> Dict:
    path = _CONFIG_DIR / f"{name}.json"
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_db_registry() -> Dict:
    global _DB_REGISTRY
    if _DB_REGISTRY is None:
        _DB_REGISTRY = load_config("databases_registry")
    return _DB_REGISTRY


def get_query_templates() -> Dict:
    global _QUERY_TEMPLATES
    if _QUERY_TEMPLATES is None:
        _QUERY_TEMPLATES = load_config("query_templates")
    return _QUERY_TEMPLATES


# ── Cache management utilities ────────────────────────────────────────────────
def cache_stats() -> Dict:
    """Return L1 + L2 cache statistics."""
    l2_files = list(CACHE_DIR.glob("*.json"))
    l2_size_mb = sum(f.stat().st_size for f in l2_files) / 1024 / 1024
    return {
        "L1": L1_CACHE.stats(),
        "L2": {
            "files": len(l2_files),
            "size_mb": round(l2_size_mb, 2),
            "ttl_days": CACHE_TTL_SECONDS // 86400,
            "dir": str(CACHE_DIR),
        },
    }


def clear_l1_cache() -> None:
    """Clear the in-memory L1 cache."""
    L1_CACHE.clear()
    logger.info("L1 cache cleared")


def clear_l2_cache(older_than_days: int = 0) -> int:
    """Clear disk cache. older_than_days=0 clears all."""
    cutoff = time.time() - older_than_days * 86400
    removed = 0
    for f in CACHE_DIR.glob("*.json"):
        if f.stat().st_mtime < cutoff:
            f.unlink(missing_ok=True)
            removed += 1
    logger.info(f"L2 cache: removed {removed} files")
    return removed
