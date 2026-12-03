
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.init_db import init_db
from app.api.v1 import api_router
from app.core.migrations import ensure_schema

ensure_schema()


@asynccontextmanager
async def lifespan(app: FastAPI):
    db = SessionLocal()
    try:
        init_db(db)
    finally:
        db.close()

    from app.core.signup_codes import announce
    announce()

    from app.services import ai_provider as _ap
    try:
        _p = _ap.get_llm_provider()
        print(
            f"AI model: {_p.name} {getattr(_p, 'model', '')}",
            flush=True
        )
    except _ap.ProviderUnavailableError as _e:
        print(
            f"AI model: NOT CONNECTED ({_e}). "
            "Log in as admin, open Settings, then AI model connection.",
            flush=True
        )

    import threading
    from app.core.warmup import warm_up
    threading.Thread(target=warm_up, daemon=True).start()

    if settings.ENABLE_SCHEDULER:
        from app.core import scheduler
        scheduler.start()

    yield

    if settings.ENABLE_SCHEDULER:
        scheduler.stop()


app = FastAPI(
    title=settings.PROJECT_NAME,
    description=settings.PROJECT_DESCRIPTION,
    version=settings.VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        *settings.CORS_ORIGINS,
        "https://intelli-desk-roan.vercel.app",
    ],
    allow_origin_regex=(
        r"^https://intelli-desk-[a-z0-9]+-"
        r"gurleens-projects-6985d1b2\.vercel\.app$"
    ),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.API_V1_STR)


@app.get("/")
def root():
    return {
        "message": "Welcome to IntelliDesk API",
        "docs_url": "/docs",
        "health_check": f"{settings.API_V1_STR}/health",
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )
