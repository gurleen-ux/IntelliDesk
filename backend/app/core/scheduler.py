import logging
from apscheduler.schedulers.background import BackgroundScheduler

from app.core.database import SessionLocal

logger = logging.getLogger(__name__)
_scheduler = None


def _tick():
    from app.services.escalation import EscalationEngine
    from app.services.kb_pipeline import KBPipeline
    from app.services.ticket import TicketService
    db = SessionLocal()
    try:
        for name, fn in (("kb_pipeline", KBPipeline.run_cycle), ("sla", TicketService.check_all_tickets_sla),
                         ("unresolved_negative", EscalationEngine.check_unresolved_negative_conversations)):
            try:
                fn(db)
            except Exception:
                db.rollback()
                logger.exception("scheduler task %s failed", name)
        try:
            from app.services.ocr_jobs import run_ocr_maintenance
            run_ocr_maintenance(db)
        except ImportError:
            pass
        except Exception:
            db.rollback()
            logger.exception("scheduler task ocr failed")
    finally:
        db.close()


def start():
    global _scheduler
    if _scheduler is None:
        _scheduler = BackgroundScheduler(daemon=True)
        _scheduler.add_job(_tick, "interval", seconds=60, id="intellidesk_tick", max_instances=1, coalesce=True)
        _scheduler.start()
        logger.info("Background scheduler started (60s tick)")


def stop():
    global _scheduler
    if _scheduler:
        _scheduler.shutdown(wait=False)
        _scheduler = None
