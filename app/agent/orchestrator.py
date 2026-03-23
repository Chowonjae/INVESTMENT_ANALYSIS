"""Agent orchestrator: LLM Tool Use 기반 자율 리서치 에이전트.

사용자 질문 → LLM이 도구 선택 → 데이터 수집 → 리서치 메모 생성.
Anthropic, Google Gemini, OpenAI, DeepSeek, Ollama 지원.
"""

import logging
import time
from dataclasses import dataclass, field
from typing import Any

from app.agent.llm_providers import BaseLLMProvider, get_provider
from app.agent.prompts import SYSTEM_PROMPT
from app.agent.tool_executor import ToolExecutor
from app.agent.tools import AGENT_TOOLS
from app.config import settings

logger = logging.getLogger(__name__)


@dataclass
class AgentResponse:
    """Agent 최종 응답."""
    content: str = ""
    tools_called: list[dict[str, Any]] = field(default_factory=list)
    total_turns: int = 0
    model: str = ""
    error: str = ""
    tokens_input: int = 0
    tokens_output: int = 0


class ResearchAgent:
    """자율 리서치 에이전트.

    LLM이 도구를 선택하여 데이터를 수집하고 리서치 메모를 작성한다.
    Agent 루프: 최대 max_turns 회까지 tool_use ↔ tool_result 반복.
    모델과 timespan을 research() 호출 시 지정 가능.
    """

    def __init__(self) -> None:
        self._max_turns = settings.agent_max_turns

    def _check_configured(self) -> None:
        """최소 1개 LLM API 키가 설정되어 있는지 확인."""
        if not settings.anthropic_api_key:
            raise ValueError(
                "Anthropic API key not configured. "
                "Set ANTHROPIC_API_KEY in .env to use the agent."
            )

    def _resolve_model(self, model: str) -> str:
        """사용할 모델 ID 결정. 비어 있으면 설정값 사용."""
        if model:
            return model
        if settings.default_model:
            return settings.default_model
        return settings.anthropic_model

    async def research(
        self,
        user_query: str,
        model: str = "",
        timespan: str = "7d",
    ) -> AgentResponse:
        """사용자 질문에 대한 리서치 수행.

        Args:
            user_query: 사용자 질문
            model: 사용할 모델 ID (비어 있으면 설정값 사용)
            timespan: 뉴스 검색 기간 (1d/7d/30d/60d 등)
        """
        model_id = self._resolve_model(model)
        query_preview = user_query[:60] + ("..." if len(user_query) > 60 else "")

        logger.info(
            "Research start: model=%s timespan=%s query=%r",
            model_id, timespan, query_preview,
        )
        t_start = time.perf_counter()

        try:
            llm: BaseLLMProvider = get_provider(model_id)
        except ValueError as e:
            logger.error("Provider init failed: model=%s error=%s", model_id, e)
            return AgentResponse(error=str(e), model=model_id)

        tool_executor = ToolExecutor(default_timespan=timespan)

        messages: list[dict[str, Any]] = [
            {"role": "user", "content": user_query}
        ]
        tools_called: list[dict[str, Any]] = []
        total_input_tokens = 0
        total_output_tokens = 0

        for turn in range(self._max_turns):
            t_turn = time.perf_counter()
            logger.info(
                "Turn %d/%d start: model=%s messages=%d",
                turn + 1, self._max_turns, model_id, len(messages),
            )

            response = await llm.chat(
                messages=messages,
                tools=AGENT_TOOLS,
                system=SYSTEM_PROMPT,
                max_tokens=4096,
            )

            turn_ms = (time.perf_counter() - t_turn) * 1000

            # 토큰 누적
            total_input_tokens += response.input_tokens
            total_output_tokens += response.output_tokens

            logger.info(
                "Turn %d/%d done: stop=%s in=%d out=%d elapsed=%.0fms",
                turn + 1, self._max_turns, response.stop_reason,
                response.input_tokens, response.output_tokens, turn_ms,
            )

            if response.stop_reason == "error":
                logger.error(
                    "LLM error at turn %d/%d: model=%s error=%s",
                    turn + 1, self._max_turns, model_id, response.error,
                )
                return AgentResponse(
                    error=f"LLM API 호출 실패: {response.error}",
                    tools_called=tools_called,
                    total_turns=turn + 1,
                    model=model_id,
                    tokens_input=total_input_tokens,
                    tokens_output=total_output_tokens,
                )

            if response.stop_reason == "tool_use":
                # assistant 메시지 히스토리에 추가 (Anthropic 형식)
                assistant_content = llm.build_assistant_content(response)

                # _raw_marker에서 원본 메시지 추출 (Gemini thought_signature 보존)
                raw_assistant_msg = None
                clean_content = []
                for block in assistant_content:
                    if block.get("type") == "_raw_marker":
                        raw_assistant_msg = block.get("_raw_assistant_message")
                    else:
                        clean_content.append(block)

                msg_entry: dict[str, Any] = {"role": "assistant", "content": clean_content}
                if raw_assistant_msg:
                    msg_entry["_raw_assistant_message"] = raw_assistant_msg
                messages.append(msg_entry)

                # 도구 실행 및 결과 수집
                tool_names = [tc.name for tc in response.tool_calls]
                logger.info(
                    "Turn %d tools called: %s",
                    turn + 1, ", ".join(tool_names),
                )

                tool_results = []
                for tc in response.tool_calls:
                    result_str = await tool_executor.execute(tc.name, tc.input)

                    tools_called.append({
                        "tool": tc.name,
                        "input": tc.input,
                        "turn": turn + 1,
                    })

                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": tc.id,
                        "content": result_str,
                    })

                    logger.debug(
                        "Tool result: %s result_len=%d preview=%r",
                        tc.name, len(result_str), result_str[:120],
                    )

                messages.append({"role": "user", "content": tool_results})
                continue

            # end_turn: 최종 응답
            if response.stop_reason == "end_turn":
                elapsed_ms = (time.perf_counter() - t_start) * 1000
                logger.info(
                    "Research done: model=%s turns=%d tools=%d "
                    "in=%d out=%d elapsed=%.0fms content_len=%d",
                    model_id, turn + 1, len(tools_called),
                    total_input_tokens, total_output_tokens,
                    elapsed_ms, len(response.text),
                )
                return AgentResponse(
                    content=response.text,
                    tools_called=tools_called,
                    total_turns=turn + 1,
                    model=model_id,
                    tokens_input=total_input_tokens,
                    tokens_output=total_output_tokens,
                )

            logger.warning(
                "Unexpected stop_reason=%s at turn %d/%d",
                response.stop_reason, turn + 1, self._max_turns,
            )
            break

        # max_turns 초과
        elapsed_ms = (time.perf_counter() - t_start) * 1000
        logger.warning(
            "Max turns exceeded: model=%s turns=%d in=%d out=%d elapsed=%.0fms",
            model_id, self._max_turns, total_input_tokens, total_output_tokens, elapsed_ms,
        )
        return AgentResponse(
            content="분석이 완료되지 못했습니다. 질문을 더 구체적으로 해주세요.",
            tools_called=tools_called,
            total_turns=self._max_turns,
            model=model_id,
            error="Max turns exceeded",
            tokens_input=total_input_tokens,
            tokens_output=total_output_tokens,
        )
