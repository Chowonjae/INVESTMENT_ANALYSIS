"""Chat session & message API endpoints.

세션별 채팅 관리, 메시지 저장, 토큰/비용 추적.
다중 LLM 공급자(Anthropic, Google, OpenAI, DeepSeek, Ollama) 지원.
"""

import json
import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.agent.pricing import ModelPricing, all_models, calc_cost, get_pricing
from app.config import settings
from app.database import get_db

router = APIRouter(prefix="/chat", tags=["chat"])
logger = logging.getLogger(__name__)


# ── Schemas ──────────────────────────────────────────────────────────────────

class SessionOut(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str
    message_count: int = 0


class MessageOut(BaseModel):
    id: str
    session_id: str
    role: str
    content: str
    tools_called: list[dict[str, Any]] = Field(default_factory=list)
    total_turns: int = 0
    model: str = ""
    tokens_input: int = 0
    tokens_output: int = 0
    cost_usd: float = 0.0
    error: str = ""
    created_at: str


class SessionDetail(BaseModel):
    session: SessionOut
    messages: list[MessageOut]


class SendMessageReq(BaseModel):
    content: str = Field(..., min_length=2, description="사용자 질문")
    model: str = Field(default="", description="사용할 모델 ID (비어 있으면 기본값)")
    timespan: str = Field(default="7d", description="뉴스 검색 기간 (1d/7d/30d/60d)")


class SendMessageResp(BaseModel):
    user_message: MessageOut
    assistant_message: MessageOut


class ModelInfo(BaseModel):
    model_id: str
    label: str
    provider: str
    input_per_mtok: float
    output_per_mtok: float
    note: str
    available: bool


class ModelsResp(BaseModel):
    models: list[ModelInfo]
    default_model: str


# ── Helper: 공급자별 API 키 설정 여부 ─────────────────────────────────────────

def _is_provider_available(provider: str) -> bool:
    if provider == "anthropic":
        return bool(settings.anthropic_api_key)
    if provider == "google":
        return bool(settings.google_api_key)
    return False


def _default_model_id() -> str:
    if settings.default_model:
        return settings.default_model
    return settings.anthropic_model


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/models", response_model=ModelsResp)
async def list_models():
    """사용 가능한 LLM 모델 목록 및 가격 반환."""
    infos: list[ModelInfo] = []
    for m in all_models():
        infos.append(ModelInfo(
            model_id=m.model_id,
            label=m.label,
            provider=m.provider,
            input_per_mtok=m.input_per_mtok,
            output_per_mtok=m.output_per_mtok,
            note=m.note,
            available=_is_provider_available(m.provider),
        ))
    return ModelsResp(models=infos, default_model=_default_model_id())


@router.post("/sessions", response_model=SessionOut)
async def create_session():
    """새 채팅 세션 생성."""
    now = datetime.now(timezone.utc).isoformat()
    session_id = str(uuid.uuid4())
    db = await get_db()
    try:
        await db.execute(
            "INSERT INTO sessions (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (session_id, "", now, now),
        )
        await db.commit()
    finally:
        await db.close()
    logger.info("Session created: session_id=%s", session_id)
    return SessionOut(id=session_id, title="", created_at=now, updated_at=now)


@router.get("/sessions", response_model=list[SessionOut])
async def list_sessions():
    """전체 세션 목록 (최신순)."""
    db = await get_db()
    try:
        cursor = await db.execute("""
            SELECT s.*, COUNT(m.id) as message_count
            FROM sessions s
            LEFT JOIN messages m ON m.session_id = s.id
            GROUP BY s.id
            ORDER BY s.updated_at DESC
        """)
        rows = await cursor.fetchall()
    finally:
        await db.close()
    logger.debug("List sessions: count=%d", len(rows))
    return [
        SessionOut(
            id=r["id"],
            title=r["title"],
            created_at=r["created_at"],
            updated_at=r["updated_at"],
            message_count=r["message_count"],
        )
        for r in rows
    ]


@router.get("/sessions/{session_id}", response_model=SessionDetail)
async def get_session(session_id: str):
    """세션 상세 (메시지 포함)."""
    db = await get_db()
    try:
        cursor = await db.execute("SELECT * FROM sessions WHERE id = ?", (session_id,))
        session_row = await cursor.fetchone()
        if not session_row:
            logger.warning("Session not found: session_id=%s", session_id)
            raise HTTPException(status_code=404, detail="세션을 찾을 수 없습니다.")

        cursor = await db.execute(
            "SELECT * FROM messages WHERE session_id = ? ORDER BY created_at ASC",
            (session_id,),
        )
        msg_rows = await cursor.fetchall()
        msg_count = len(msg_rows)
    finally:
        await db.close()

    logger.debug("Get session: session_id=%s messages=%d", session_id, msg_count)

    session_out = SessionOut(
        id=session_row["id"],
        title=session_row["title"],
        created_at=session_row["created_at"],
        updated_at=session_row["updated_at"],
        message_count=msg_count,
    )

    messages = [
        MessageOut(
            id=r["id"],
            session_id=r["session_id"],
            role=r["role"],
            content=r["content"],
            tools_called=json.loads(r["tools_called"] or "[]"),
            total_turns=r["total_turns"],
            model=r["model"],
            tokens_input=r["tokens_input"],
            tokens_output=r["tokens_output"],
            cost_usd=r["cost_usd"],
            error=r["error"],
            created_at=r["created_at"],
        )
        for r in msg_rows
    ]

    return SessionDetail(session=session_out, messages=messages)


@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str):
    """세션 삭제 (메시지 포함)."""
    db = await get_db()
    try:
        await db.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
        cursor = await db.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        await db.commit()
        if cursor.rowcount == 0:
            logger.warning("Delete session not found: session_id=%s", session_id)
            raise HTTPException(status_code=404, detail="세션을 찾을 수 없습니다.")
    finally:
        await db.close()
    logger.info("Session deleted: session_id=%s", session_id)
    return {"ok": True}


@router.post("/sessions/{session_id}/messages", response_model=SendMessageResp)
async def send_message(session_id: str, req: SendMessageReq):
    """메시지 전송 → Agent 실행 → 응답 저장."""
    now = datetime.now(timezone.utc).isoformat()

    # 세션 존재 확인
    db = await get_db()
    try:
        cursor = await db.execute("SELECT id, title FROM sessions WHERE id = ?", (session_id,))
        session_row = await cursor.fetchone()
        if not session_row:
            raise HTTPException(status_code=404, detail="세션을 찾을 수 없습니다.")
    finally:
        await db.close()

    # 사용할 모델 결정
    model_id = req.model or _default_model_id()
    query_preview = req.content[:80] + ("..." if len(req.content) > 80 else "")

    logger.info(
        "Message received: session=%s model=%s timespan=%s query=%r",
        session_id, model_id, req.timespan, query_preview,
    )

    # 1. 사용자 메시지 저장
    user_msg_id = str(uuid.uuid4())
    user_msg = MessageOut(
        id=user_msg_id,
        session_id=session_id,
        role="user",
        content=req.content,
        created_at=now,
    )

    db = await get_db()
    try:
        await db.execute(
            """INSERT INTO messages (id, session_id, role, content, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (user_msg_id, session_id, "user", req.content, now),
        )
        await db.commit()
    finally:
        await db.close()

    # 2. Agent 실행
    t0 = time.perf_counter()

    any_api_key_set = any([
        settings.anthropic_api_key,
        settings.google_api_key,
    ])

    if settings.agent_enabled and any_api_key_set:
        from app.agent.orchestrator import ResearchAgent

        agent = ResearchAgent()
        try:
            result = await agent.research(
                user_query=req.content,
                model=model_id,
                timespan=req.timespan,
            )
        except Exception as e:
            logger.error(
                "Agent raised exception: session=%s model=%s error=%s",
                session_id, model_id, e, exc_info=True,
            )
            result = type("R", (), {
                "content": "",
                "tools_called": [],
                "total_turns": 0,
                "model": model_id,
                "error": str(e),
                "tokens_input": 0,
                "tokens_output": 0,
            })()
    else:
        # Legacy fallback (API 키 없을 때)
        logger.info("Using legacy pipeline (agent_enabled=%s api_key_set=%s)",
                    settings.agent_enabled, any_api_key_set)
        from app.routers.research import _legacy_query
        from pydantic import BaseModel as _BM

        class _Req(_BM):
            query: str
            timespan: str = "7d"
            keywords: list[str] = []

        try:
            legacy_resp = await _legacy_query(_Req(query=req.content, timespan=req.timespan))
            result = type("R", (), {
                "content": legacy_resp.content,
                "tools_called": legacy_resp.tools_called,
                "total_turns": legacy_resp.total_turns,
                "model": legacy_resp.model,
                "error": legacy_resp.error,
                "tokens_input": 0,
                "tokens_output": 0,
            })()
        except HTTPException as e:
            result = type("R", (), {
                "content": "",
                "tools_called": [],
                "total_turns": 0,
                "model": "legacy-pipeline",
                "error": e.detail,
                "tokens_input": 0,
                "tokens_output": 0,
            })()

    elapsed_ms = (time.perf_counter() - t0) * 1000

    # 3. 비용 계산 (모델별 가격 적용)
    final_model = result.model or model_id
    cost = calc_cost(final_model, result.tokens_input, result.tokens_output)

    # 결과 로그
    if result.error:
        logger.warning(
            "Agent finished with error: session=%s model=%s turns=%d "
            "in=%-6d out=%-6d cost=$%.4f elapsed=%.0fms error=%s",
            session_id, final_model, result.total_turns,
            result.tokens_input, result.tokens_output, cost, elapsed_ms,
            result.error,
        )
    else:
        logger.info(
            "Agent done: session=%s model=%s turns=%d "
            "in=%-6d out=%-6d cost=$%.4f elapsed=%.0fms content_len=%d",
            session_id, final_model, result.total_turns,
            result.tokens_input, result.tokens_output, cost, elapsed_ms,
            len(result.content),
        )

    assistant_now = datetime.now(timezone.utc).isoformat()
    assistant_msg_id = str(uuid.uuid4())

    assistant_msg = MessageOut(
        id=assistant_msg_id,
        session_id=session_id,
        role="assistant",
        content=result.content,
        tools_called=result.tools_called,
        total_turns=result.total_turns,
        model=final_model,
        tokens_input=result.tokens_input,
        tokens_output=result.tokens_output,
        cost_usd=cost,
        error=result.error,
        created_at=assistant_now,
    )

    db = await get_db()
    try:
        await db.execute(
            """INSERT INTO messages
               (id, session_id, role, content, tools_called, total_turns, model,
                tokens_input, tokens_output, cost_usd, error, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                assistant_msg_id,
                session_id,
                "assistant",
                result.content,
                json.dumps(result.tools_called, ensure_ascii=False),
                result.total_turns,
                final_model,
                result.tokens_input,
                result.tokens_output,
                cost,
                result.error,
                assistant_now,
            ),
        )

        # 세션 제목 자동 설정 (첫 메시지 기준)
        if not session_row["title"]:
            title = req.content[:50] + ("..." if len(req.content) > 50 else "")
            await db.execute(
                "UPDATE sessions SET title = ?, updated_at = ? WHERE id = ?",
                (title, assistant_now, session_id),
            )
        else:
            await db.execute(
                "UPDATE sessions SET updated_at = ? WHERE id = ?",
                (assistant_now, session_id),
            )

        await db.commit()
    finally:
        await db.close()

    return SendMessageResp(user_message=user_msg, assistant_message=assistant_msg)
