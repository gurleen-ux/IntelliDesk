from datetime import timedelta
from typing import Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.clock import SystemClock
from app.models.pipeline import MonitoringEvent


demo_mode = False


def record(db: Session, metric: str, value: float = 1.0, label: Optional[str] = None) -> None:
    db.add(MonitoringEvent(metric=metric, value=float(value), label=label, is_demo=demo_mode, created_at=SystemClock.get_now()))
    db.commit()


def _avg(db: Session, metric: str, since) -> Optional[float]:
    v = db.query(func.avg(MonitoringEvent.value)).filter(MonitoringEvent.metric == metric, MonitoringEvent.created_at >= since).scalar()
    return round(float(v), 3) if v is not None else None


def summary(db: Session, hours: int = 24) -> Dict:
    now = SystemClock.get_now()
    since = now - timedelta(hours=hours)
    q = db.query(MonitoringEvent).filter(MonitoringEvent.created_at >= since)
    chats = q.filter(MonitoringEvent.metric == "chat_latency_ms").count()
    failures = q.filter(MonitoringEvent.metric == "ai_failure").count()
    p95 = None
    lat = [r[0] for r in q.filter(MonitoringEvent.metric == "chat_latency_ms").with_entities(MonitoringEvent.value).all()]
    if lat:
        lat.sort()
        p95 = round(lat[min(len(lat) - 1, int(len(lat) * 0.95))], 1)
    buckets: Dict[str, Dict[str, List[float]]] = {}
    for e in q.filter(MonitoringEvent.metric.in_(["chat_latency_ms", "grounding", "sentiment_confidence"])).all():
        key = e.created_at.strftime("%m-%d %H:00")
        buckets.setdefault(key, {"lat": [], "conf": []})
        (buckets[key]["lat"] if e.metric == "chat_latency_ms" else buckets[key]["conf"]).append(e.value)
    trends = [{"time": k, "latency": round(sum(v["lat"]) / len(v["lat"]), 1) if v["lat"] else None,
               "confidence": round(100 * sum(v["conf"]) / len(v["conf"]), 1) if v["conf"] else None}
              for k, v in sorted(buckets.items())]
    return {
        "window_hours": hours,
        "chat_requests": chats,
        "avg_latency_ms": _avg(db, "chat_latency_ms", since),
        "p95_latency_ms": p95,
        "avg_rag_latency_ms": _avg(db, "rag_latency_ms", since),
        "avg_llm_latency_ms": _avg(db, "llm_latency_ms", since),
        "ai_failures": failures,
        "ai_failure_rate_pct": round(100 * failures / chats, 2) if chats else 0.0,
        "avg_grounding_confidence": _avg(db, "grounding", since),
        "avg_sentiment_confidence": _avg(db, "sentiment_confidence", since),
        "escalations": q.filter(MonitoringEvent.metric == "escalation").count(),
        "kb_job_failures": q.filter(MonitoringEvent.metric == "kb_job_failure").count(),
        "latency_trends": trends,
    }
