"""Persistent experiment and contextual-bandit statistics store."""
import json
import sqlite3
import time
from pathlib import Path
from contextlib import contextmanager

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "adaptive_learning.sqlite3"


@contextmanager
def db_session():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("""CREATE TABLE IF NOT EXISTS experiments (
        id TEXT PRIMARY KEY, created REAL NOT NULL, category TEXT NOT NULL, state TEXT NOT NULL,
        action TEXT NOT NULL, policy TEXT NOT NULL, selection TEXT NOT NULL, epsilon REAL NOT NULL,
        decision TEXT NOT NULL, metrics TEXT NOT NULL, feedback TEXT, reward REAL,
        reward_source TEXT, learning_weight REAL NOT NULL DEFAULT 0, content TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS arm_stats (
        context_key TEXT NOT NULL, action TEXT NOT NULL, count REAL NOT NULL DEFAULT 0,
        reward_sum REAL NOT NULL DEFAULT 0, benchmark_count INTEGER NOT NULL DEFAULT 0,
        subjective_count INTEGER NOT NULL DEFAULT 0, failures REAL NOT NULL DEFAULT 0,
        successes REAL NOT NULL DEFAULT 0, PRIMARY KEY(context_key, action))""")
    try:
        yield db
        db.commit()
    finally:
        db.close()


def record_experiment(record: dict) -> None:
    with db_session() as db:
        db.execute("""INSERT INTO experiments(id,created,category,state,action,policy,selection,epsilon,
            decision,metrics,content) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (record["id"], time.time(), record["category"], json.dumps(record["state"]),
             record["action"], record["policy"], record["selection"], record["epsilon"],
             json.dumps(record["decision"]), json.dumps(record["metrics"]),
             json.dumps(record["content"]) if record.get("content") is not None else None))


def experiment(experiment_id: str) -> dict | None:
    with db_session() as db:
        row = db.execute("SELECT * FROM experiments WHERE id=?", (experiment_id,)).fetchone()
    return _decode(row) if row else None


def update_feedback(experiment_id: str, feedback: dict, reward: float, source: str, weight: float, failure: bool) -> bool:
    with db_session() as db:
        row = db.execute("SELECT category,state,action,feedback FROM experiments WHERE id=?", (experiment_id,)).fetchone()
        if not row or row["feedback"] is not None:
            return False
        context_key = json.loads(row["state"])["context_key"]
        updated = db.execute("UPDATE experiments SET feedback=?, reward=?, reward_source=?, learning_weight=? WHERE id=? AND feedback IS NULL",
                   (json.dumps(feedback), reward, source, weight, experiment_id))
        if updated.rowcount != 1:
            return False
        db.execute("""INSERT INTO arm_stats(context_key,action,count,reward_sum,benchmark_count,subjective_count,failures,successes)
            VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(context_key,action) DO UPDATE SET
            count=count+excluded.count,reward_sum=reward_sum+excluded.reward_sum,
            benchmark_count=benchmark_count+excluded.benchmark_count,
            subjective_count=subjective_count+excluded.subjective_count,
            failures=failures+excluded.failures,successes=successes+excluded.successes""",
            (context_key, row["action"], weight, reward * weight,
             1 if source == "benchmark" else 0, 1 if source == "user" else 0,
             weight if failure else 0, weight if reward >= .65 and not failure else 0))
    return True


def stats_for(context_key: str) -> dict[str, dict]:
    with db_session() as db:
        rows = db.execute("SELECT action,count,reward_sum,benchmark_count,subjective_count,failures FROM arm_stats WHERE context_key=?", (context_key,)).fetchall()
    return {r["action"]: {"effective_count": r["count"], "mean_reward": r["reward_sum"] / r["count"] if r["count"] else None,
                          "benchmark_feedback": r["benchmark_count"], "subjective_feedback": r["subjective_count"],
                          "failure_rate": r["failures"] / r["count"] if r["count"] else 0} for r in rows}


def dashboard(limit: int = 100) -> dict:
    with db_session() as db:
        rows = db.execute("SELECT * FROM experiments ORDER BY created DESC LIMIT ?", (limit,)).fetchall()
        all_stats = db.execute("SELECT context_key,action,count,reward_sum,benchmark_count,subjective_count,failures,successes FROM arm_stats").fetchall()
        totals = db.execute("""SELECT COUNT(*) total,
            SUM(CASE WHEN selection='explored' THEN 1 ELSE 0 END) explored,
            SUM(CASE WHEN selection='exploited' THEN 1 ELSE 0 END) exploited,
            SUM(CASE WHEN feedback IS NOT NULL THEN reward*learning_weight END)/NULLIF(SUM(CASE WHEN feedback IS NOT NULL THEN learning_weight END),0) avg_reward,
            SUM(CASE WHEN feedback IS NOT NULL THEN 1 ELSE 0 END) feedback_count FROM experiments""").fetchone()
    decoded = [_decode(r) for r in rows]
    arms = {}
    for r in all_stats:
        arm = arms.setdefault(r["action"], {"action": r["action"], "effective_count": 0, "reward_sum": 0,
                                             "benchmark_feedback": 0, "subjective_feedback": 0, "categories": {}})
        arm["effective_count"] += r["count"]
        arm["reward_sum"] += r["reward_sum"]
        arm["benchmark_feedback"] += r["benchmark_count"]
        arm["subjective_feedback"] += r["subjective_count"]
        arm["failures"] = arm.get("failures", 0) + r["failures"]
        arm["successes"] = arm.get("successes", 0) + r["successes"]
        arm["categories"][r["context_key"]] = r["count"]
    for arm in arms.values():
        arm["mean_reward"] = arm["reward_sum"] / arm["effective_count"] if arm["effective_count"] else None
        arm["failure_rate"] = arm.pop("failures", 0) / arm["effective_count"] if arm["effective_count"] else 0
        arm["success_rate"] = arm.pop("successes", 0) / arm["effective_count"] if arm["effective_count"] else 0
        del arm["reward_sum"]
    trend = [{"experiment_id": r["id"], "created": r["created"], "reward": r["reward"],
              "action": r["action"], "selection": r["selection"]} for r in reversed(decoded) if r["reward"] is not None]
    categories = {}
    model_tiers = {}
    token_trend = []
    for row in reversed(decoded):
        c = categories.setdefault(row["category"], {"category": row["category"], "experiments": 0, "feedback_count": 0,
                         "reward_sum": 0.0, "feedback_weight": 0.0, "token_savings_sum": 0, "constraint_passes": 0,
                         "quality_sum": 0.0, "quality_count": 0, "latency_sum": 0.0, "latency_count": 0,
                         "api_cost_savings_sum": 0.0, "api_cost_count": 0})
        c["experiments"] += 1
        c["token_savings_sum"] += row["metrics"].get("saved_tokens", 0)
        c["constraint_passes"] += int(row["metrics"].get("constraint_preservation") == "pass")
        f = row["feedback"]
        if f is not None:
            c["feedback_count"] += 1
            c["reward_sum"] += (row["reward"] or 0) * row["learning_weight"]
            c["feedback_weight"] += row["learning_weight"]
            quality = f.get("benchmark_quality")
            if quality is None and f.get("quality_rating") is not None:
                quality = (f["quality_rating"] - 1) / 4
            if quality is None and f.get("task_satisfied") is not None:
                quality = 1.0 if f["task_satisfied"] else 0.0
            if quality is not None:
                c["quality_sum"] += quality
                c["quality_count"] += 1
            if f.get("actual_latency_ms") is not None:
                c["latency_sum"] += f["actual_latency_ms"]
                c["latency_count"] += 1
            if f.get("actual_cost_usd") is not None and f.get("baseline_cost_usd") is not None:
                c["api_cost_savings_sum"] += f["baseline_cost_usd"] - f["actual_cost_usd"]
                c["api_cost_count"] += 1
        tier = row["decision"].get("model_routing", {}).get("recommended_tier", "unknown")
        model_tiers[tier] = model_tiers.get(tier, 0) + 1
        token_trend.append({"experiment_id": row["id"], "created": row["created"],
                            "saved_tokens": row["metrics"].get("saved_tokens", 0),
                            "action": row["action"], "category": row["category"]})
    for c in categories.values():
        c["average_reward"] = c["reward_sum"] / c["feedback_weight"] if c["feedback_weight"] else None
        c["average_user_or_benchmark_quality"] = c["quality_sum"] / c["quality_count"] if c["quality_count"] else None
        c["average_model_latency_ms"] = c["latency_sum"] / c["latency_count"] if c["latency_count"] else None
        c["average_api_cost_savings_usd"] = c["api_cost_savings_sum"] / c["api_cost_count"] if c["api_cost_count"] else None
        c["static_constraint_pass_rate"] = c["constraint_passes"] / c["experiments"] if c["experiments"] else None
        del c["reward_sum"], c["feedback_weight"], c["quality_sum"], c["latency_sum"], c["api_cost_savings_sum"]
    total_count = totals["total"] or 0
    explored_count = totals["explored"] or 0
    return {"totals": dict(totals), "strategy_stats": sorted(arms.values(), key=lambda a: (a["mean_reward"] is not None,
                                                                                             a["mean_reward"] if a["mean_reward"] is not None else -1,
                                                                                             a["effective_count"]), reverse=True),
            "exploration_rate": explored_count / total_count if total_count else 0,
            "model_selection_distribution": model_tiers, "category_performance": list(categories.values()),
            "token_savings_trend": token_trend, "reward_trend": trend, "experiments": decoded,
            "evidence_note": "Rewards are based only on recorded feedback. Subjective user feedback is lower-weight and is not treated as ground-truth accuracy."}


def _decode(row) -> dict:
    d = dict(row)
    for key in ("state", "decision", "metrics", "feedback", "content"):
        if d.get(key) is not None:
            d[key] = json.loads(d[key])
    return d
