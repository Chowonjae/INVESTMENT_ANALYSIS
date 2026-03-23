"""Agent orchestrator tests."""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from app.agent.orchestrator import ResearchAgent, AgentResponse
from app.agent.llm_providers import LLMResponse, ToolCallResult


class TestAgentConfigCheck:
    def test_unconfigured_raises(self):
        with patch("app.agent.orchestrator.settings") as mock_settings:
            mock_settings.anthropic_api_key = ""
            mock_settings.anthropic_model = "claude-sonnet-4-20250514"
            mock_settings.agent_max_turns = 10
            agent = ResearchAgent()
            with pytest.raises(ValueError, match="Anthropic API key not configured"):
                agent._check_configured()


class TestAgentResponse:
    def test_default_response(self):
        resp = AgentResponse()
        assert resp.content == ""
        assert resp.tools_called == []
        assert resp.total_turns == 0
        assert resp.error == ""

    def test_filled_response(self):
        resp = AgentResponse(
            content="삼성전자 분석 결과...",
            tools_called=[{"tool": "resolve_company", "input": {"query": "삼성전자"}, "turn": 1}],
            total_turns=3,
            model="claude-sonnet-4-20250514",
        )
        assert "삼성전자" in resp.content
        assert len(resp.tools_called) == 1
        assert resp.total_turns == 3


def _make_mock_provider(responses: list[LLMResponse]) -> MagicMock:
    """주어진 LLMResponse 목록을 순서대로 반환하는 mock provider 생성."""
    mock_provider = MagicMock()
    mock_provider.chat = AsyncMock(side_effect=responses)

    # build_assistant_content: tool_calls → Anthropic 형식 content 블록 반환
    def _build_content(resp: LLMResponse):
        blocks = []
        if resp.text:
            blocks.append({"type": "text", "text": resp.text})
        for tc in resp.tool_calls:
            blocks.append({
                "type": "tool_use",
                "id": tc.id,
                "name": tc.name,
                "input": tc.input,
            })
        return blocks

    mock_provider.build_assistant_content = MagicMock(side_effect=_build_content)
    return mock_provider


class TestAgentResearch:
    @pytest.mark.asyncio
    async def test_end_turn_response(self):
        """LLM이 end_turn으로 응답하면 최종 텍스트 반환."""
        end_turn_resp = LLMResponse(
            stop_reason="end_turn",
            text="삼성전자는 반도체 선두 기업입니다.",
            input_tokens=100,
            output_tokens=50,
        )
        mock_provider = _make_mock_provider([end_turn_resp])

        with patch("app.agent.orchestrator.settings") as mock_settings:
            mock_settings.anthropic_api_key = "test-key"
            mock_settings.anthropic_model = "claude-sonnet-4-20250514"
            mock_settings.agent_max_turns = 10
            mock_settings.default_model = ""

            agent = ResearchAgent()

            with patch("app.agent.orchestrator.get_provider", return_value=mock_provider):
                result = await agent.research("삼성전자 소개해줘")

        assert "삼성전자" in result.content
        assert result.total_turns == 1
        assert result.error == ""
        assert result.tokens_input == 100
        assert result.tokens_output == 50

    @pytest.mark.asyncio
    async def test_tool_use_then_end_turn(self):
        """LLM이 tool_use 후 end_turn하는 2턴 시나리오."""
        tool_use_resp = LLMResponse(
            stop_reason="tool_use",
            tool_calls=[
                ToolCallResult(id="tool_1", name="resolve_company", input={"query": "삼성전자"})
            ],
            input_tokens=80,
            output_tokens=20,
        )
        end_turn_resp = LLMResponse(
            stop_reason="end_turn",
            text="삼성전자(005930)는 KOSPI 상장 기업입니다.",
            input_tokens=200,
            output_tokens=100,
        )
        mock_provider = _make_mock_provider([tool_use_resp, end_turn_resp])

        with patch("app.agent.orchestrator.settings") as mock_settings:
            mock_settings.anthropic_api_key = "test-key"
            mock_settings.anthropic_model = "claude-sonnet-4-20250514"
            mock_settings.agent_max_turns = 10
            mock_settings.default_model = ""

            agent = ResearchAgent()

            with patch("app.agent.orchestrator.get_provider", return_value=mock_provider):
                result = await agent.research("삼성전자 뭐하는 회사야?")

        assert result.total_turns == 2
        assert len(result.tools_called) == 1
        assert result.tools_called[0]["tool"] == "resolve_company"
        assert "005930" in result.content
        assert result.tokens_input == 280
        assert result.tokens_output == 120

    @pytest.mark.asyncio
    async def test_api_error_handling(self):
        """LLM API 에러 시 에러 응답."""
        error_resp = LLMResponse(
            stop_reason="error",
            error="Rate limit exceeded",
        )
        mock_provider = _make_mock_provider([error_resp])

        with patch("app.agent.orchestrator.settings") as mock_settings:
            mock_settings.anthropic_api_key = "test-key"
            mock_settings.anthropic_model = "claude-sonnet-4-20250514"
            mock_settings.agent_max_turns = 10
            mock_settings.default_model = ""

            agent = ResearchAgent()

            with patch("app.agent.orchestrator.get_provider", return_value=mock_provider):
                result = await agent.research("테스트 질문")

        assert "LLM API 호출 실패" in result.error
        assert result.total_turns == 1

    @pytest.mark.asyncio
    async def test_timespan_passed_to_executor(self):
        """timespan 파라미터가 ToolExecutor에 전달되는지 확인."""
        end_turn_resp = LLMResponse(stop_reason="end_turn", text="완료")
        mock_provider = _make_mock_provider([end_turn_resp])

        with patch("app.agent.orchestrator.settings") as mock_settings:
            mock_settings.anthropic_api_key = "test-key"
            mock_settings.anthropic_model = "claude-sonnet-4-20250514"
            mock_settings.agent_max_turns = 10
            mock_settings.default_model = ""

            agent = ResearchAgent()

            with patch("app.agent.orchestrator.get_provider", return_value=mock_provider):
                with patch("app.agent.orchestrator.ToolExecutor") as MockExecutor:
                    await agent.research("테스트", timespan="30d")
                    MockExecutor.assert_called_once_with(default_timespan="30d")
