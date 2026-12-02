from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.core.database import get_db
from app.core.clock import SystemClock
from app.core.config import settings

router = APIRouter(prefix="/health", tags=["Health"])

@router.get("")
def health_check(db: Session = Depends(get_db)):
    db_status = "error"
    try:
        db.execute(text("SELECT 1"))
        db_status = "connected"
    except Exception as e:
        db_status = f"unhealthy: {str(e)}"

    now = SystemClock.get_now()
    is_bh = SystemClock.is_business_hours(now)
    is_wk = SystemClock.is_weekend(now)
    is_mw = SystemClock.is_maintenance_window(now)

    return {
        "status": "healthy" if db_status == "connected" else "degraded",
        "service": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "database": db_status,
        "clock": {
            "current_time": now.isoformat(),
            "is_simulated": SystemClock.is_simulated(),
            "is_business_hours": is_bh,
            "is_weekend": is_wk,
            "is_maintenance_window": is_mw,
        },
        "modules": {
            "task_1_sentiment_escalation": "active",
            "task_2_ticket_sla_management": "active",
            "task_3_knowledge_pipeline": "active",
            "task_4_rag_citations": "active",
            "task_5_multimodal_ocr": "active",
            "task_6_multilingual_sessions": "active",
        },
    }
