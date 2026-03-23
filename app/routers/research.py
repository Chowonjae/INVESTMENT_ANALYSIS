"""Research API endpoints.

Agent 모드: Claude Tool Use 기반 자율 에이전트
Legacy 모드: 키워드 매칭 기반 파이프라인 (fallback)
"""

from pydantic import BaseModel, Field
from fastapi import APIRouter, HTTPException

from app.config import settings

router = APIRouter(prefix="/research", tags=["research"])


class ResearchQuery(BaseModel):
    query: str = Field(..., min_length=2, description="리서치 질문 (예: '삼성전자 최근 실적 어때?')")
    timespan: str = Field("7d", description="검색 기간 (예: 7d, 30d)")
    keywords: list[str] = Field(default_factory=list, description="추가 검색 키워드")


class AgentResponseModel(BaseModel):
    content: str = ""
    tools_called: list[dict] = Field(default_factory=list)
    total_turns: int = 0
    model: str = ""
    error: str = ""


@router.post("/query", response_model=AgentResponseModel)
async def research_query(req: ResearchQuery) -> AgentResponseModel:
    """기업 리서치 질의 — Agent 모드.

    Claude가 질문을 분석하고, 필요한 도구를 자율적으로 선택·호출하여
    리서치 메모를 생성합니다.

    ANTHROPIC_API_KEY가 미설정이면 legacy 파이프라인으로 자동 fallback.
    """
    if settings.agent_enabled and settings.anthropic_api_key:
        return await _agent_query(req)
    else:
        return await _legacy_query(req)


async def _agent_query(req: ResearchQuery) -> AgentResponseModel:
    """Agent 모드: Claude Tool Use 기반."""
    from app.agent.orchestrator import ResearchAgent

    agent = ResearchAgent()
    try:
        result = await agent.research(req.query)
        return AgentResponseModel(
            content=result.content,
            tools_called=result.tools_called,
            total_turns=result.total_turns,
            model=result.model,
            error=result.error,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Agent error: {e}")


async def _legacy_query(req: ResearchQuery) -> AgentResponseModel:
    """Legacy 모드: 키워드 매칭 파이프라인."""
    from app.research.analyst import ResearchAnalyst
    from app.research.evidence_builder import EvidenceBuilder
    from app.research.planner import ResearchPlanner
    from app.services.company_resolver import CompanyResolver

    resolver = CompanyResolver()
    planner = ResearchPlanner()
    evidence_builder = EvidenceBuilder()
    analyst = ResearchAnalyst()

    # 기업 식별
    company = _try_resolve_company(req.query, resolver)
    if company is None:
        raise HTTPException(
            status_code=400,
            detail="질문에서 기업을 식별할 수 없습니다. 회사명이나 종목코드를 포함해 주세요.",
        )

    intent, sources = planner.plan(req.query)

    bundle = await evidence_builder.build(
        company=company,
        sources=sources,
        query_text=req.query,
        timespan=req.timespan,
        keywords=req.keywords,
    )

    response = analyst.compose(
        company=company,
        query=req.query,
        intent=intent,
        bundle=bundle,
    )

    # Legacy 응답을 AgentResponseModel로 래핑
    import json
    content_lines = [
        f"### 1. 한 줄 결론\n{response.conclusion}\n",
        f"### 2. 핵심 근거\n" + "\n".join(f"- {e}" for e in response.key_evidence) + "\n",
    ]
    if response.risk_factors:
        content_lines.append("### 5. 리스크 요인\n" + "\n".join(
            f"- [{rf.severity}] {rf.description}" for rf in response.risk_factors
        ) + "\n")
    content_lines.append(f"### 7. 확신도\n{response.confidence.value}")

    return AgentResponseModel(
        content="\n".join(content_lines),
        tools_called=[],
        total_turns=0,
        model="legacy-pipeline",
    )


def _try_resolve_company(query: str, resolver):
    """질문 텍스트에서 기업을 식별.

    전략:
    1. 전체 질문 그대로 시도
    2. 한국어 조사를 제거한 토큰화
    3. n-gram을 가장 긴 것부터 시도 (큰 단위 우선 매칭)
    4. 공백 제거 버전도 함께 시도 ("삼성 SDI" → "삼성SDI")
    """
    # 조사 제거 패턴 (한국어 조사/어미 접미사)
    _POSTFIXES = ("의", "에", "을", "를", "은", "는", "이", "가", "와", "과",
                  "도", "로", "으로", "에서", "에게", "한테", "까지", "부터",
                  "만", "라도", "이라도", "대해", "대한", "관련", "관해")

    def strip_postfix(token: str) -> str:
        for pf in sorted(_POSTFIXES, key=len, reverse=True):
            if token.endswith(pf) and len(token) > len(pf):
                return token[: -len(pf)]
        return token

    # 1. 전체 쿼리 시도
    result = resolver.resolve(query)
    if result:
        return result

    # 2. 정규화된 토큰 생성 (구두점 제거 + 조사 제거)
    raw_tokens = query.replace("?", "").replace("!", "").replace(",", "").replace(".", "").split()
    tokens = []
    for t in raw_tokens:
        stripped = strip_postfix(t)
        if stripped and stripped not in tokens:
            tokens.append(stripped)

    # 3. n-gram을 가장 긴 것부터 시도
    for size in range(len(tokens), 0, -1):
        for i in range(len(tokens) - size + 1):
            chunk = tokens[i : i + size]

            # 공백 포함 버전 ("삼성 SDI")
            candidate_space = " ".join(chunk)
            result = resolver.resolve(candidate_space)
            if result:
                return result

            # 공백 제거 버전 ("삼성SDI")
            candidate_nospace = "".join(chunk)
            if candidate_nospace != candidate_space:
                result = resolver.resolve(candidate_nospace)
                if result:
                    return result

    return None
