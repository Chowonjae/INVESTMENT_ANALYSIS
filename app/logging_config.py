"""중앙 로깅 설정.

- 콘솔 핸들러 (INFO 이상)
- 파일 핸들러 (DEBUG 이상, RotatingFileHandler 10MB × 5개)
- Request ID 컨텍스트 (contextvars) → 로그 레코드에 자동 주입
- 사용법:
    from app.logging_config import setup_logging, get_request_id, set_request_id
    setup_logging(log_level="INFO")          # main.py 시작 시 1회 호출
    set_request_id("req-abc123")             # 미들웨어에서 요청마다 설정
"""

import logging
import logging.handlers
import uuid
from contextvars import ContextVar
from pathlib import Path

# ── Request ID 컨텍스트 ───────────────────────────────────────────────────────

_request_id_var: ContextVar[str] = ContextVar("request_id", default="-")


def get_request_id() -> str:
    return _request_id_var.get()


def set_request_id(rid: str) -> None:
    _request_id_var.set(rid)


def new_request_id() -> str:
    """짧은 8자리 request ID 생성."""
    return uuid.uuid4().hex[:8]


# ── Custom Filter: 로그 레코드에 request_id 주입 ─────────────────────────────

class _RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = get_request_id()  # type: ignore[attr-defined]
        return True


# ── 로그 포맷 ─────────────────────────────────────────────────────────────────

_CONSOLE_FMT = (
    "%(asctime)s [%(levelname)-8s] %(name)-35s [rid=%(request_id)s] %(message)s"
)
_FILE_FMT = (
    "%(asctime)s [%(levelname)-8s] %(name)s [rid=%(request_id)s] %(message)s"
)
_DATE_FMT = "%Y-%m-%d %H:%M:%S"


# ── setup_logging ─────────────────────────────────────────────────────────────

def setup_logging(
    log_level: str = "INFO",
    log_dir: Path | None = None,
) -> None:
    """로깅 초기화. 앱 시작 시 1회 호출한다.

    Args:
        log_level: 콘솔·파일 기본 레벨 (DEBUG/INFO/WARNING/ERROR)
        log_dir: 로그 파일 저장 디렉터리 (None이면 프로젝트 루트 /logs)
    """
    if log_dir is None:
        log_dir = Path(__file__).parent.parent / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    numeric_level = getattr(logging, log_level.upper(), logging.INFO)
    rid_filter = _RequestIdFilter()

    # ── 콘솔 핸들러 ───────────────────────────────────────────────────────────
    console_handler = logging.StreamHandler()
    console_handler.setLevel(numeric_level)
    console_handler.setFormatter(logging.Formatter(_CONSOLE_FMT, datefmt=_DATE_FMT))
    console_handler.addFilter(rid_filter)

    # ── 파일 핸들러 (app.log) ─────────────────────────────────────────────────
    file_handler = logging.handlers.RotatingFileHandler(
        filename=log_dir / "app.log",
        maxBytes=10 * 1024 * 1024,   # 10 MB
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter(_FILE_FMT, datefmt=_DATE_FMT))
    file_handler.addFilter(rid_filter)

    # ── 루트 로거 구성 ────────────────────────────────────────────────────────
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)          # 핸들러 레벨로 필터링

    # 중복 핸들러 방지 (reload 상황 대비)
    if not root.handlers:
        root.addHandler(console_handler)
        root.addHandler(file_handler)
    else:
        root.handlers.clear()
        root.addHandler(console_handler)
        root.addHandler(file_handler)

    # ── 외부 라이브러리 노이즈 억제 ──────────────────────────────────────────
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("anthropic").setLevel(logging.WARNING)
    logging.getLogger("openai").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("aiosqlite").setLevel(logging.WARNING)

    logging.getLogger(__name__).info(
        "Logging initialized: level=%s log_dir=%s", log_level, log_dir
    )
