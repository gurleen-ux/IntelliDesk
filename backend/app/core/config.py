from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
DOCS_DIR = DATA_DIR / "documents"

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(str(BASE_DIR.parent / ".env"), str(BASE_DIR / ".env")), extra="allow")

    PROJECT_NAME: str = "IntelliDesk"
    PROJECT_DESCRIPTION: str = "AI-Powered Multilingual Customer Support Platform"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    
    DATABASE_URL: str = f"sqlite:///{DATA_DIR}/intellidesk.db"
    
    JWT_SECRET: str = ""
    AUTH_ENABLED: bool = True
    AGENT_SIGNUP_CODE: str = ""
    ADMIN_SIGNUP_CODE: str = ""
    ENABLE_SCHEDULER: bool = True
    CORS_ORIGINS: List[str] = ["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:3000"]
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24
    
    BUSINESS_HOURS_START: str = "09:00"
    BUSINESS_HOURS_END: str = "18:00"
    BUSINESS_DAYS: List[int] = [0, 1, 2, 3, 4]
    
    MAINTENANCE_WINDOW_START: str = "02:00"
    MAINTENANCE_WINDOW_END: str = "04:00"
    
    SESSION_INACTIVITY_TIMEOUT_MINUTES: int = 30
    SESSION_RESTORE_WINDOW_HOURS: int = 24
    
    UPLOAD_PATH: Path = UPLOAD_DIR
    DOCUMENT_PATH: Path = DOCS_DIR
    MAX_UPLOAD_SIZE_MB: int = 10
    FILE_RETENTION_DAYS: int = 7
    
    LLM_PROVIDER: str = "auto"
    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-sonnet-5-5"
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    GEMINI_BASE_URL: str = "https://generativelanguage.googleapis.com/v1beta"
    LLM_BASE_URL: str = ""
    LLM_API_KEY: str = ""
    LLM_MODEL: str = ""
    LLM_TIMEOUT_SECONDS: float = 20.0
    LLM_MAX_TOKENS: int = 700

    SUPPORTED_LANGUAGES: List[str] = ["en", "es", "fr", "hi"]

settings = Settings()

DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
DOCS_DIR.mkdir(parents=True, exist_ok=True)
