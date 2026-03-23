"""LLM 공급자 추상화 레이어.

Anthropic Claude와 OpenAI-compatible API(Gemini 등)를
단일 인터페이스로 통합한다.

Gemini 3.x는 tool call 시 thought_signature를 필요로 하므로,
raw tool_call 데이터를 보존하여 다음 턴에 전달한다.
"""

import json
import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


def _strip_nulls(obj: Any) -> Any:
    """dict/list에서 None 값을 재귀적으로 제거. Gemini가 null 거부하므로 필요."""
    if isinstance(obj, dict):
        return {k: _strip_nulls(v) for k, v in obj.items() if v is not None}
    if isinstance(obj, list):
        return [_strip_nulls(item) for item in obj]
    return obj


# ── 정규화된 응답 타입 ─────────────────────────────────────────────────────────

@dataclass
class ToolCallResult:
    """단일 tool 호출 결과 (정규화)."""
    id: str
    name: str
    input: dict[str, Any]
    raw: dict[str, Any] = field(default_factory=dict)  # provider raw 데이터 보존


@dataclass
class LLMResponse:
    """LLM 응답 (정규화). 공급자 무관하게 동일한 구조."""
    stop_reason: str          # "end_turn" | "tool_use" | "error"
    text: str = ""            # end_turn 시 최종 텍스트
    tool_calls: list[ToolCallResult] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    error: str = ""
    raw_assistant_message: dict[str, Any] = field(default_factory=dict)  # 원본 메시지 보존


# ── 추상 기반 클래스 ──────────────────────────────────────────────────────────

class BaseLLMProvider(ABC):
    """모든 LLM 공급자가 구현해야 하는 인터페이스."""

    @abstractmethod
    async def chat(
        self,
        messages: list[dict[str, Any]],  # Anthropic 형식 메시지 히스토리
        tools: list[dict[str, Any]],      # Anthropic 형식 tool 정의
        system: str,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        """LLM 호출 후 정규화된 응답 반환."""
        ...

    def build_assistant_content(self, response: LLMResponse) -> list[dict[str, Any]]:
        """응답을 Anthropic 형식 assistant content 블록으로 변환 (메시지 히스토리 추가용)."""
        blocks: list[dict[str, Any]] = []
        if response.text:
            blocks.append({"type": "text", "text": response.text})
        for tc in response.tool_calls:
            block: dict[str, Any] = {
                "type": "tool_use",
                "id": tc.id,
                "name": tc.name,
                "input": tc.input,
            }
            # provider raw 데이터 보존 (thought_signature 등)
            if tc.raw:
                block["_raw"] = tc.raw
            blocks.append(block)
        return blocks


# ── Anthropic 공급자 ──────────────────────────────────────────────────────────

class AnthropicProvider(BaseLLMProvider):
    """Anthropic Claude API."""

    def __init__(self, api_key: str, model_id: str) -> None:
        self._api_key = api_key
        self._model_id = model_id

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        system: str,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        import anthropic

        logger.debug(
            "Anthropic chat: model=%s messages=%d tools=%d",
            self._model_id, len(messages), len(tools),
        )
        t0 = time.perf_counter()
        client = anthropic.AsyncAnthropic(api_key=self._api_key)
        try:
            response = await client.messages.create(
                model=self._model_id,
                max_tokens=max_tokens,
                system=system,
                tools=tools,  # type: ignore[arg-type]
                messages=messages,  # type: ignore[arg-type]
            )
        except Exception as e:
            elapsed_ms = (time.perf_counter() - t0) * 1000
            logger.error(
                "Anthropic API error: model=%s elapsed=%.0fms error=%s",
                self._model_id, elapsed_ms, e,
            )
            return LLMResponse(stop_reason="error", error=str(e))

        elapsed_ms = (time.perf_counter() - t0) * 1000
        input_tokens = getattr(getattr(response, "usage", None), "input_tokens", 0)
        output_tokens = getattr(getattr(response, "usage", None), "output_tokens", 0)

        logger.info(
            "Anthropic response: model=%s stop=%s in=%d out=%d elapsed=%.0fms",
            self._model_id, response.stop_reason, input_tokens, output_tokens, elapsed_ms,
        )

        if response.stop_reason == "tool_use":
            tool_calls = []
            text_parts = []
            for block in response.content:
                if block.type == "tool_use":
                    tool_calls.append(ToolCallResult(
                        id=block.id,
                        name=block.name,
                        input=dict(block.input),
                    ))
                elif block.type == "text":
                    text_parts.append(block.text)
            return LLMResponse(
                stop_reason="tool_use",
                text=" ".join(text_parts),
                tool_calls=tool_calls,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            )

        # end_turn
        text = ""
        for block in response.content:
            if block.type == "text":
                text += block.text
        return LLMResponse(
            stop_reason="end_turn",
            text=text,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )


# ── OpenAI-compatible 공급자 ──────────────────────────────────────────────────

class OpenAICompatibleProvider(BaseLLMProvider):
    """OpenAI SDK 기반 범용 공급자.

    지원:
    - Google Gemini (api_base="https://generativelanguage.googleapis.com/v1beta/openai/")

    Gemini 3.x 대응:
    - raw tool_call 데이터(thought_signature 포함)를 보존하여 다음 턴에 전달
    - assistant 메시지 원본을 raw_assistant_message에 저장
    """

    def __init__(self, api_key: str, model_id: str, api_base: str) -> None:
        self._api_key = api_key
        self._model_id = model_id
        self._api_base = api_base

    def _convert_tools(self, tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Anthropic 형식 tools → OpenAI 형식."""
        result = []
        for tool in tools:
            result.append({
                "type": "function",
                "function": {
                    "name": tool["name"],
                    "description": tool.get("description", ""),
                    "parameters": tool.get("input_schema", {
                        "type": "object",
                        "properties": {},
                    }),
                },
            })
        return result

    def _convert_messages(
        self, messages: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Anthropic 형식 messages → OpenAI 형식.

        _raw_assistant_message가 있으면 원본 메시지를 사용하여
        thought_signature 등 provider 고유 필드를 보존한다.
        """
        result: list[dict[str, Any]] = []

        for msg in messages:
            role = msg["role"]
            content = msg["content"]

            # _raw_assistant_message가 있으면 핵심 필드만 추출하여 사용
            # (raw tool_calls에 thought_signature가 포함됨)
            if role == "assistant" and "_raw_assistant_message" in msg:
                raw_msg = msg["_raw_assistant_message"]
                clean_msg: dict[str, Any] = {
                    "role": "assistant",
                    "content": raw_msg.get("content") or "",
                }
                # raw tool_calls 보존 (thought_signature, extra fields 유지)
                raw_tcs = raw_msg.get("tool_calls")
                if raw_tcs:
                    # null 값 재귀 제거
                    clean_msg["tool_calls"] = _strip_nulls(raw_tcs)
                result.append(clean_msg)
                continue

            if isinstance(content, str):
                result.append({"role": role, "content": content})
                continue

            # content is a list
            if role == "user":
                tool_results = [c for c in content if c.get("type") == "tool_result"]
                text_parts = [c for c in content if c.get("type") == "text"]

                for tr in tool_results:
                    result.append({
                        "role": "tool",
                        "tool_call_id": tr["tool_use_id"],
                        "content": tr.get("content", ""),
                    })

                if text_parts:
                    combined = " ".join(t["text"] for t in text_parts)
                    result.append({"role": "user", "content": combined})

            elif role == "assistant":
                text_parts = [c for c in content if c.get("type") == "text"]
                tool_uses = [c for c in content if c.get("type") == "tool_use"]

                assistant_msg: dict[str, Any] = {"role": "assistant"}
                if text_parts:
                    assistant_msg["content"] = " ".join(t["text"] for t in text_parts)
                else:
                    # Gemini는 null을 허용하지 않으므로 빈 문자열 사용
                    assistant_msg["content"] = ""

                if tool_uses:
                    tc_list = []
                    for tu in tool_uses:
                        if "_raw" in tu and tu["_raw"]:
                            # raw tool_call 보존 (thought_signature 포함)
                            tc_list.append(tu["_raw"])
                        else:
                            tc_list.append({
                                "id": tu["id"],
                                "type": "function",
                                "function": {
                                    "name": tu["name"],
                                    "arguments": json.dumps(tu["input"], ensure_ascii=False),
                                },
                            })
                    assistant_msg["tool_calls"] = tc_list

                result.append(assistant_msg)

        return result

    async def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        system: str,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        from openai import AsyncOpenAI

        logger.debug(
            "OpenAI-compat chat: model=%s base=%s messages=%d tools=%d",
            self._model_id, self._api_base, len(messages), len(tools),
        )
        t0 = time.perf_counter()
        client = AsyncOpenAI(api_key=self._api_key, base_url=self._api_base)

        openai_messages: list[dict[str, Any]] = []
        if system:
            openai_messages.append({"role": "system", "content": system})
        openai_messages.extend(self._convert_messages(messages))

        openai_tools = self._convert_tools(tools) if tools else []

        kwargs: dict[str, Any] = {
            "model": self._model_id,
            "max_tokens": max_tokens,
            "messages": openai_messages,
        }
        if openai_tools:
            kwargs["tools"] = openai_tools
            kwargs["tool_choice"] = "auto"

        try:
            response = await client.chat.completions.create(**kwargs)
        except Exception as e:
            elapsed_ms = (time.perf_counter() - t0) * 1000
            logger.error(
                "OpenAI-compat API error: model=%s elapsed=%.0fms error=%s",
                self._model_id, elapsed_ms, e,
            )
            return LLMResponse(stop_reason="error", error=str(e))

        elapsed_ms = (time.perf_counter() - t0) * 1000
        choice = response.choices[0]
        usage = response.usage

        input_tokens = getattr(usage, "prompt_tokens", 0) if usage else 0
        output_tokens = getattr(usage, "completion_tokens", 0) if usage else 0

        finish_reason = choice.finish_reason  # "stop" | "tool_calls" | "length"

        logger.info(
            "OpenAI-compat response: model=%s finish=%s in=%d out=%d elapsed=%.0fms",
            self._model_id, finish_reason, input_tokens, output_tokens, elapsed_ms,
        )

        # 원본 assistant 메시지 보존 (thought_signature 등)
        raw_assistant_message: dict[str, Any] = {}
        try:
            raw_assistant_message = choice.message.model_dump()
        except Exception:
            pass

        if finish_reason == "tool_calls":
            tool_calls: list[ToolCallResult] = []
            raw_tcs = choice.message.tool_calls or []
            for tc in raw_tcs:
                try:
                    input_data = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    input_data = {}

                # raw tool_call 보존 (thought_signature 포함)
                raw_tc: dict[str, Any] = {}
                try:
                    raw_tc = tc.model_dump()
                except Exception:
                    raw_tc = {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments or "{}",
                        },
                    }

                tool_calls.append(ToolCallResult(
                    id=tc.id,
                    name=tc.function.name,
                    input=input_data,
                    raw=raw_tc,
                ))

            text = choice.message.content or ""
            return LLMResponse(
                stop_reason="tool_use",
                text=text,
                tool_calls=tool_calls,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                raw_assistant_message=raw_assistant_message,
            )

        text = choice.message.content or ""
        return LLMResponse(
            stop_reason="end_turn",
            text=text,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            raw_assistant_message=raw_assistant_message,
        )

    def build_assistant_content(self, response: LLMResponse) -> list[dict[str, Any]]:
        """OpenAI 응답 → Anthropic 형식 변환 + raw 메시지 보존."""
        blocks = super().build_assistant_content(response)

        # raw assistant message를 _raw_assistant_message에 저장
        # _convert_messages에서 원본을 복원할 때 사용
        if blocks and response.raw_assistant_message:
            # 특수 마커 블록 추가 (orchestrator가 messages에 넣을 때 함께 저장)
            blocks.append({
                "type": "_raw_marker",
                "_raw_assistant_message": response.raw_assistant_message,
            })

        return blocks


# ── 공급자 팩토리 ─────────────────────────────────────────────────────────────

def get_provider(model_id: str) -> BaseLLMProvider:
    """모델 ID → 적절한 LLM 공급자 반환."""
    from app.agent.pricing import get_pricing
    from app.config import settings

    pricing = get_pricing(model_id)
    if pricing is None:
        raise ValueError(f"알 수 없는 모델: {model_id}")

    provider = pricing.provider

    if provider == "anthropic":
        if not settings.anthropic_api_key:
            raise ValueError(
                "Anthropic API 키가 설정되지 않았습니다. "
                ".env에 ANTHROPIC_API_KEY를 설정하세요."
            )
        return AnthropicProvider(
            api_key=settings.anthropic_api_key,
            model_id=model_id,
        )

    if provider == "google":
        if not settings.google_api_key:
            raise ValueError(
                "Google API 키가 설정되지 않았습니다. "
                ".env에 GOOGLE_API_KEY를 설정하세요."
            )
        return OpenAICompatibleProvider(
            api_key=settings.google_api_key,
            model_id=model_id,
            api_base=pricing.api_base,
        )

    raise ValueError(f"지원하지 않는 공급자: {provider}")
