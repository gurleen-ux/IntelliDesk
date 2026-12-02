from sqlalchemy.orm import Session

from app.services.ocr import OCRProcessingService


def run_ocr_maintenance(db: Session) -> dict:
    return {"jobs_run": OCRProcessingService.process_queue(db), "files_deleted": OCRProcessingService.cleanup_expired_files(db)}
