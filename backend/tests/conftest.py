import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="intellidesk_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP}/test.db"
os.environ["UPLOAD_PATH"] = f"{_TMP}/uploads"
os.environ["DOCUMENT_PATH"] = f"{_TMP}/documents"
os.makedirs(f"{_TMP}/uploads", exist_ok=True)
os.makedirs(f"{_TMP}/documents", exist_ok=True)
os.environ["ENABLE_SCHEDULER"] = "false"

import pytest
from app.core.database import SessionLocal
from app.models.document import Document, DocumentVersion, KnowledgeChunk
from app.models.ticket import Ticket, TicketHistory, Escalation, SLARecord
from app.models.session import Session as CustomerSession, Conversation, Message
from app.models.upload import Upload
from app.core.clock import SystemClock
from app.core.config import settings
from app.core import runtime_config
from app.services.ai_provider import LLMProvider, set_llm_provider_override


class RecordingFakeLLM(LLMProvider):
    name = "fake"

    def __init__(self):
        self.calls = []

    def complete(self, system_prompt, messages):
        self.calls.append({"system": system_prompt, "messages": messages})
        return f"FAKE-REPLY to: {messages[-1]['content'].splitlines()[-1]}"


@pytest.fixture
def fake_llm():
    fake = RecordingFakeLLM()
    set_llm_provider_override(fake)
    yield fake
    set_llm_provider_override(None)

@pytest.fixture(scope="session", autouse=True)
def _seed_test_database():
    from app.core.migrations import ensure_schema
    from app.core.init_db import init_db
    ensure_schema()
    db = SessionLocal()
    try:
        init_db(db)
    finally:
        db.close()
    yield


@pytest.fixture(autouse=True)
def clean_database():
    SystemClock.reset()
    settings.AUTH_ENABLED = False
    db = SessionLocal()
    try:
        runtime_config.reset_all(db)
        from app.models.system import SystemSetting as _SS
        from app.services import ai_provider as _ap
        db.query(_SS).filter(_SS.key == _ap.CONNECTION_KEY).delete()
        db.commit()
        _ap.clear_connection_cache()
        from app.models.pipeline import KBUpdateJob, MonitoringEvent
        from app.models.upload import FileProcessingJob
        from app.models.system import SystemSetting
        db.query(KBUpdateJob).delete()
        db.query(MonitoringEvent).delete()
        db.query(FileProcessingJob).delete()
        db.query(SystemSetting).filter(SystemSetting.key == 'kb_pipeline_state').delete()
        db.query(KnowledgeChunk).delete()
        db.query(DocumentVersion).delete()
        db.query(Document).delete()
        db.query(SLARecord).delete()
        db.query(TicketHistory).delete()
        db.query(Escalation).delete()
        db.query(Ticket).delete()
        db.query(Message).delete()
        db.query(Conversation).delete()
        db.query(CustomerSession).delete()
        db.query(Upload).delete()
        db.commit()
    finally:
        db.close()
    
    yield
    SystemClock.reset()
    set_llm_provider_override(None)
