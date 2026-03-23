"""Financial data schemas for KIS and DART providers."""

from datetime import date, datetime, timezone

from pydantic import BaseModel, Field

from app.schemas.common import DataSource


class StockPrice(BaseModel):
    """현재가/실시간 시장 데이터 (KIS)."""
    stock_code: str
    price: int = Field(..., description="현재가 (원)")
    change: int = Field(0, description="전일 대비 (원)")
    change_pct: float = Field(0.0, description="등락률 (%)")
    volume: int = Field(0, description="거래량")
    trade_value: int = Field(0, description="거래대금 (원)")
    market_cap: int = Field(0, description="시가총액 (억원)")
    high: int = Field(0, description="고가")
    low: int = Field(0, description="저가")
    open_price: int = Field(0, description="시가")
    prev_close: int = Field(0, description="전일 종가")
    as_of: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    source: DataSource = DataSource.KIS


class DailyPrice(BaseModel):
    """일봉 데이터."""
    date: date
    open_price: int
    high: int
    low: int
    close: int
    volume: int
    change_pct: float = 0.0


class PriceHistory(BaseModel):
    """기간별 시세 결과."""
    stock_code: str
    period_start: date
    period_end: date
    prices: list[DailyPrice] = Field(default_factory=list)
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class FinancialStatement(BaseModel):
    """재무제표 단일 항목 (DART)."""
    account_name: str = Field(..., description="계정과목명")
    current_amount: int | None = Field(None, description="당기금액 (원)")
    previous_amount: int | None = Field(None, description="전기금액 (원)")
    unit: str = "원"
    consolidated: bool = Field(True, description="연결=True, 별도=False")


class FinancialReport(BaseModel):
    """DART 재무제표 결과."""
    corp_code: str = Field("", description="DART 고유 기업코드 (8자리)")
    stock_code: str
    company_name: str
    fiscal_year: str = Field(..., description="사업연도 (예: 2025)")
    report_type: str = Field("11011", description="보고서 코드")
    report_type_label: str = Field("사업보고서", description="보고서명")
    consolidated: bool = True
    statements: list[FinancialStatement] = Field(default_factory=list)
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class DartFiling(BaseModel):
    """DART 공시 검색 결과 항목."""
    corp_code: str = ""
    corp_name: str = ""
    rcept_no: str = Field("", description="접수번호")
    report_nm: str = Field("", description="보고서명")
    rcept_dt: str = Field("", description="접수일자 (YYYYMMDD)")
    flr_nm: str = Field("", description="공시제출인명")
    rm: str = Field("", description="비고")


class DartFilingList(BaseModel):
    """DART 공시 검색 결과."""
    total_count: int = 0
    filings: list[DartFiling] = Field(default_factory=list)
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
