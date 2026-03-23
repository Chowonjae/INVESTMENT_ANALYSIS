"""Macroeconomic data schemas for ECOS provider."""

from datetime import datetime, timezone

from pydantic import BaseModel, Field

from app.schemas.common import DataSource


class MacroIndicator(BaseModel):
    """단일 거시 지표 시계열 값."""
    stat_code: str = Field("", description="통계표코드")
    stat_name: str = Field("", description="통계표명")
    item_code: str = Field("", description="통계항목코드")
    item_name: str = Field("", description="통계항목명")
    time: str = Field("", description="시점 (YYYYMM or YYYYMMDD)")
    value: float | None = None
    unit: str = ""


class MacroDataResult(BaseModel):
    """ECOS 조회 결과."""
    indicators: list[MacroIndicator] = Field(default_factory=list)
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    source: DataSource = DataSource.ECOS


class MacroSnapshot(BaseModel):
    """주요 거시 지표 스냅샷 (리서치 응답용)."""
    base_rate: float | None = Field(None, description="기준금리 (%)")
    usd_krw: float | None = Field(None, description="원/달러 환율")
    cpi_yoy: float | None = Field(None, description="소비자물가 전년비 (%)")
    as_of: str = Field("", description="기준 시점")
