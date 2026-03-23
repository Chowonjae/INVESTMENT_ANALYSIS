"""FastAPI application entry point."""

import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path

from app.config import settings
from app.database import init_db
from app.logging_config import new_request_id, set_request_id, setup_logging
from app.routers.chat import router as chat_router
from app.routers.research import router as research_router

_STATIC_DIR = Path(__file__).parent / "static"
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: 로깅 초기화 → DB 초기화."""
    setup_logging(log_level=settings.log_level)
    logger.info("=== Investment Analysis Agent starting up ===")
    await init_db()
    logger.info("Startup complete. agent_enabled=%s default_model=%s",
                settings.agent_enabled, settings.default_model or settings.anthropic_model)
    yield
    logger.info("=== Investment Analysis Agent shutting down ===")


app = FastAPI(
    title="Investment Analysis Agent",
    description="국내 주식 리서치 애널리스트 에이전트 API",
    version="0.1.0",
    lifespan=lifespan,
)


# ── Request ID + 요청/응답 로깅 미들웨어 ──────────────────────────────────────

@app.middleware("http")
async def logging_middleware(request: Request, call_next):
    rid = new_request_id()
    set_request_id(rid)

    # 헬스체크·정적파일은 DEBUG로만 기록
    path = request.url.path
    is_noisy = path in ("/health", "/") or path.startswith("/static")

    start = time.perf_counter()
    if not is_noisy:
        logger.info(">> %s %s", request.method, path)

    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000

    if is_noisy:
        logger.debug("<< %s %s %d (%.0fms)",
                     request.method, path, response.status_code, elapsed_ms)
    else:
        level = logging.WARNING if response.status_code >= 400 else logging.INFO
        logger.log(level, "<< %s %s %d (%.0fms)",
                   request.method, path, response.status_code, elapsed_ms)

    return response


app.include_router(research_router)
app.include_router(chat_router)
app.mount("/static", StaticFiles(directory=str(_STATIC_DIR)), name="static")


@app.get("/")
async def index():
    """채팅 UI 메인 페이지."""
    return FileResponse(str(_STATIC_DIR / "index.html"))


@app.get("/health")
async def health():
    return {"status": "ok", "version": "0.1.0"}
