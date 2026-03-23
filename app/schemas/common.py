"""Common schemas used across the application."""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class Market(str, Enum):
    KOSPI = "KOSPI"
    KOSDAQ = "KOSDAQ"
    KONEX = "KONEX"


class ShareType(str, Enum):
    COMMON = "보통주"
    PREFERRED = "우선주"


class CompanyIdentifier(BaseModel):
    """정규화된 기업 식별자."""
    stock_code: str = Field(..., description="6자리 종목코드 (예: 005930)")
    company_name: str = Field(..., description="정식 회사명")
    company_name_en: str = Field("", description="영문 회사명")
    short_name: str = Field("", description="약칭")
    market: Market | None = Field(None, description="시장 구분")
    share_type: ShareType = Field(ShareType.COMMON, description="보통주/우선주")
    dart_corp_code: str = Field("", description="DART 고유 기업코드 (8자리)")

    @property
    def display_name(self) -> str:
        return f"{self.company_name} ({self.stock_code})"


class QueryIntent(str, Enum):
    """질문 의도 분류."""
    COMPANY_OVERVIEW = "company_overview"
    EARNINGS_ANALYSIS = "earnings_analysis"
    FILING_ANALYSIS = "filing_analysis"
    VALUATION_CHECK = "valuation_check"
    RISK_REVIEW = "risk_review"
    NEWS_SUMMARY = "news_summary"
    GEOPOLITICAL_RISK = "geopolitical_risk"
    PEER_COMPARISON = "peer_comparison"
    THESIS_BUILDING = "thesis_building"


class DataSource(str, Enum):
    """데이터 소스 종류."""
    KIS = "KIS"
    DART = "DART"
    KIND_KRX = "KIND_KRX"
    ECOS = "ECOS"
    GDELT = "GDELT"


class ProviderQuery(BaseModel):
    """Provider에 전달하는 공통 쿼리."""
    company: CompanyIdentifier
    keywords: list[str] = Field(default_factory=list)
    timespan: str = Field("7d", description="검색 기간 (예: 7d, 30d)")
    max_records: int = Field(50, ge=1, le=250)
    languages: list[str] = Field(default_factory=lambda: ["Korean", "English"])


class EvidenceItem(BaseModel):
    """하나의 근거 항목."""
    source: DataSource
    source_detail: str = Field("", description="세부 출처 (예: 기사 URL, 공시번호)")
    timestamp: datetime | None = None
    summary: str = ""
    raw_data: dict | None = Field(None, exclude=True)
    confidence: float = Field(0.5, ge=0.0, le=1.0)
