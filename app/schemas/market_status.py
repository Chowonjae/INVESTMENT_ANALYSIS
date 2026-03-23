"""Market status schemas for KIND/KRX provider."""

from datetime import datetime, timezone

from pydantic import BaseModel, Field

from app.schemas.common import DataSource


class TradingStatus(BaseModel):
    """종목 거래 상태."""
    stock_code: str
    company_name: str = ""
    is_managed: bool = Field(False, description="관리종목 여부")
    is_caution: bool = Field(False, description="투자주의환기 여부")
    is_suspended: bool = Field(False, description="거래정지 여부")
    is_unfaithful: bool = Field(False, description="불성실공시 여부")
    listing_status: str = Field("정상", description="상장상태")
    managed_reason: str = Field("", description="관리종목 지정 사유")
    caution_reason: str = Field("", description="투자주의환기 사유")
    as_of: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    source: DataSource = DataSource.KIND_KRX

    @property
    def has_risk(self) -> bool:
        return self.is_managed or self.is_caution or self.is_suspended or self.is_unfaithful
