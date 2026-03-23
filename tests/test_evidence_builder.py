"""Evidence builder integration tests with mocked GDELT."""

import pytest
from unittest.mock import AsyncMock, patch
from datetime import datetime, timezone

from app.research.evidence_builder import EvidenceBuilder
from app.schemas.common import CompanyIdentifier, DataSource, Market


SAMSUNG = CompanyIdentifier(
    stock_code="005930",
    company_name="삼성전자",
    company_name_en="Samsung Electronics",
    market=Market.KOSPI,
)

MOCK_GDELT_RAW = {
    "articles": [
        {
            "url": "https://reuters.com/samsung-1",
            "title": "Samsung Electronics expands chip factory",
            "seendate": "20260320T090000Z",
            "domain": "reuters.com",
            "language": "English",
            "sourcecountry": "United States",
            "url_mobile": "",
            "socialimage": "",
        },
        {
            "url": "https://mk.co.kr/samsung-2",
            "title": "삼성전자 반도체 공장 증설 확정",
            "seendate": "20260320T100000Z",
            "domain": "mk.co.kr",
            "language": "Korean",
            "sourcecountry": "South Korea",
            "url_mobile": "",
            "socialimage": "",
        },
    ]
}


@pytest.mark.asyncio
async def test_build_with_gdelt():
    """GDELT 소스로 evidence 수집 e2e 테스트 (mock)."""
    builder = EvidenceBuilder()

    with patch.object(builder._gdelt, "_fetch", new_callable=AsyncMock) as mock_fetch:
        mock_fetch.return_value = MOCK_GDELT_RAW

        bundle = await builder.build(
            company=SAMSUNG,
            sources=[DataSource.GDELT],
            query_text="삼성전자 최근 뉴스",
            timespan="7d",
        )

    assert DataSource.GDELT in bundle.sources_used
    assert bundle.gdelt_result is not None
    assert bundle.gdelt_result.total_articles == 2
    assert bundle.geopolitical_risk is not None
    assert len(bundle.items) > 0


@pytest.mark.asyncio
async def test_build_with_unimplemented_source():
    """미구현 소스 요청 시 에러 기록."""
    builder = EvidenceBuilder()

    with patch.object(builder._gdelt, "_fetch", new_callable=AsyncMock) as mock_fetch:
        mock_fetch.return_value = {"articles": []}

        bundle = await builder.build(
            company=SAMSUNG,
            sources=[DataSource.GDELT, DataSource.DART],
            timespan="7d",
        )

    assert DataSource.GDELT in bundle.sources_used
    assert any("DART" in e for e in bundle.errors)


@pytest.mark.asyncio
async def test_build_gdelt_error_handling():
    """GDELT API 오류 시 빈 결과 반환 (search가 내부에서 에러를 잡음)."""
    builder = EvidenceBuilder()

    with patch.object(builder._gdelt, "_fetch", new_callable=AsyncMock) as mock_fetch:
        mock_fetch.side_effect = Exception("Connection timeout")

        bundle = await builder.build(
            company=SAMSUNG,
            sources=[DataSource.GDELT],
            timespan="7d",
        )

    # search()가 에러를 잡고 빈 articles로 반환하므로 정상 처리됨
    assert DataSource.GDELT in bundle.sources_used
    assert bundle.gdelt_result is not None
    assert bundle.gdelt_result.total_articles == 0
