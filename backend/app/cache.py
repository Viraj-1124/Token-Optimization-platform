"""SQLite exact-result cache with safe semantic-match suggestions only."""
import hashlib, json, sqlite3, time
from difflib import SequenceMatcher
from pathlib import Path
from contextlib import contextmanager

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "layer2_cache.sqlite3"
CACHE_TTL_SECONDS = 24 * 60 * 60


def _connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=5)
    db.execute("CREATE TABLE IF NOT EXISTS results (key TEXT PRIMARY KEY, payload TEXT NOT NULL, created REAL NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS llm_responses (key TEXT PRIMARY KEY, prompt TEXT NOT NULL, response TEXT NOT NULL, created REAL NOT NULL, hits INTEGER NOT NULL DEFAULT 0)")
    db.execute("CREATE TABLE IF NOT EXISTS cache_counts (name TEXT PRIMARY KEY, value INTEGER NOT NULL)")
    return db


@contextmanager
def _db():
    db = _connect()
    try:
        yield db
        db.commit()
    finally:
        db.close()


def key_for(payload: dict) -> str:
    data = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(data.encode()).hexdigest()


def get_exact(key: str):
    with _db() as db:
        row = db.execute("SELECT payload FROM results WHERE key=? AND created>=?", (key, time.time()-CACHE_TTL_SECONDS)).fetchone()
    return json.loads(row[0]) if row else None


def put(key: str, value: dict):
    with _db() as db:
        db.execute("INSERT OR REPLACE INTO results VALUES (?, ?, ?)", (key, json.dumps(value), time.time()))


def similar_queries(query: str, threshold: float = .94) -> list[dict]:
    # Similarity suggestions are never served as cache hits; they require user confirmation.
    with _db() as db:
        rows = db.execute("SELECT key, payload FROM results WHERE created>=? ORDER BY created DESC LIMIT 200", (time.time()-CACHE_TTL_SECONDS,)).fetchall()
    matches = []
    for key, payload in rows:
        data = json.loads(payload)
        previous = data.get("cache_query", "")
        score = SequenceMatcher(None, query.casefold(), previous.casefold()).ratio()
        if score >= threshold and previous != query:
            matches.append({"similarity": round(score, 3), "cache_key": key, "candidate_query": previous[:180], "reused": False})
    return sorted(matches, key=lambda x: x["similarity"], reverse=True)[:3]


def cache_stats() -> dict:
    with _db() as db:
        count = db.execute("SELECT COUNT(*) FROM results WHERE created>=?", (time.time()-CACHE_TTL_SECONDS,)).fetchone()[0]
        responses = db.execute("SELECT COUNT(*), COALESCE(SUM(hits),0) FROM llm_responses WHERE created>=?", (time.time()-CACHE_TTL_SECONDS,)).fetchone()
        lookups = db.execute("SELECT value FROM cache_counts WHERE name='response_lookups'").fetchone()
        hits = db.execute("SELECT value FROM cache_counts WHERE name='response_hits'").fetchone()
    lookup_count = lookups[0] if lookups else 0
    hit_count = hits[0] if hits else 0
    return {"analysis_entries": count, "exact_response_entries": responses[0], "response_lookups": lookup_count,
            "response_hits": hit_count, "response_hit_rate_percent": round(hit_count / lookup_count * 100, 2) if lookup_count else 0,
            "response_hit_rate_window": "since last cache clear", "entry_ttl_hours": CACHE_TTL_SECONDS // 3600,
            "scope": "exact request response cache keyed by prompt, context, model and parameters", "semantic_cache_reuse": False}


def response_key(prompt: str, context: str, model: str, parameters: dict) -> str:
    return key_for({"prompt": prompt, "context": context, "model": model, "parameters": parameters})


def get_response(key: str):
    with _db() as db:
        row = db.execute("SELECT response FROM llm_responses WHERE key=? AND created>=?", (key, time.time()-CACHE_TTL_SECONDS)).fetchone()
        db.execute("INSERT INTO cache_counts(name,value) VALUES('response_lookups',1) ON CONFLICT(name) DO UPDATE SET value=value+1")
        if row:
            db.execute("UPDATE llm_responses SET hits=hits+1 WHERE key=?", (key,))
            db.execute("INSERT INTO cache_counts(name,value) VALUES('response_hits',1) ON CONFLICT(name) DO UPDATE SET value=value+1")
    return json.loads(row[0]) if row else None


def put_response(key: str, prompt: str, response):
    with _db() as db:
        db.execute("INSERT OR REPLACE INTO llm_responses(key,prompt,response,created,hits) VALUES(?,?,?,?,0)",
                   (key, prompt, json.dumps(response, ensure_ascii=False), time.time()))


def clear_cache() -> dict:
    with _db() as db:
        db.execute("DELETE FROM results")
        db.execute("DELETE FROM llm_responses")
        db.execute("DELETE FROM cache_counts")
    return {"cleared": True}
