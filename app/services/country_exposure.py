"""Company-country exposure mapping.

MVP: 주요 기업 하드코딩.
향후: DART 재무제표 주석에서 지역별 매출 자동 추출.
"""

from pydantic import BaseModel, Field


class CompanyExposure(BaseModel):
    """기업의 국가/공급망 노출도."""
    revenue_countries: dict[str, float] = Field(
        default_factory=dict, description="국가코드 → 매출 비중 (0~1)"
    )
    production_locations: list[str] = Field(
        default_factory=list, description="생산기지 국가코드 목록"
    )
    key_suppliers: list[str] = Field(default_factory=list)
    key_customers: list[str] = Field(default_factory=list)
    supply_chain_risks: list[str] = Field(default_factory=list)


# 주요 기업 노출도 (MVP 하드코딩, 추정치)
_EXPOSURE_DB: dict[str, CompanyExposure] = {
    "005930": CompanyExposure(  # 삼성전자
        revenue_countries={"US": 0.30, "CN": 0.25, "EU": 0.15, "KR": 0.20, "OTHER": 0.10},
        production_locations=["KR", "VN", "US", "CN", "IN"],
        key_suppliers=["ASML", "Tokyo Electron", "Lam Research", "SK Materials"],
        key_customers=["Apple", "Qualcomm", "NVIDIA", "Dell"],
        supply_chain_risks=["반도체 장비 네덜란드 의존", "EUV 독점 공급", "메모리 가격 사이클"],
    ),
    "000660": CompanyExposure(  # SK하이닉스
        revenue_countries={"CN": 0.35, "US": 0.25, "KR": 0.15, "OTHER": 0.25},
        production_locations=["KR", "CN"],
        key_suppliers=["ASML", "Tokyo Electron"],
        key_customers=["Apple", "NVIDIA", "Microsoft"],
        supply_chain_risks=["중국 생산기지 지정학 리스크", "HBM 수요 의존"],
    ),
    "005380": CompanyExposure(  # 현대자동차
        revenue_countries={"US": 0.30, "KR": 0.20, "EU": 0.20, "IN": 0.10, "OTHER": 0.20},
        production_locations=["KR", "US", "CZ", "TR", "IN", "ID"],
        key_suppliers=["현대모비스", "LG에너지솔루션", "한온시스템"],
        key_customers=["개인소비자", "렌터카사"],
        supply_chain_risks=["미국 IRA 보조금 정책", "EU 탄소규제", "배터리 공급"],
    ),
    "086520": CompanyExposure(  # 에코프로
        revenue_countries={"KR": 0.50, "CN": 0.25, "EU": 0.15, "OTHER": 0.10},
        production_locations=["KR", "HU"],
        key_suppliers=["리튬/니켈 광산사"],
        key_customers=["삼성SDI", "SK온"],
        supply_chain_risks=["리튬 가격 변동", "중국 원재료 의존", "EU 배터리 규제"],
    ),
    "247540": CompanyExposure(  # 에코프로비엠
        revenue_countries={"KR": 0.55, "EU": 0.25, "US": 0.10, "OTHER": 0.10},
        production_locations=["KR", "HU"],
        key_suppliers=["에코프로", "리튬/니켈 공급사"],
        key_customers=["삼성SDI"],
        supply_chain_risks=["양극재 가격 변동", "EU IRA 동향"],
    ),
    "035420": CompanyExposure(  # NAVER
        revenue_countries={"KR": 0.65, "JP": 0.25, "OTHER": 0.10},
        production_locations=["KR"],
        key_suppliers=[],
        key_customers=["광고주", "SME"],
        supply_chain_risks=["일본 LINE 규제", "AI 투자 경쟁"],
    ),
    "035720": CompanyExposure(  # 카카오
        revenue_countries={"KR": 0.90, "OTHER": 0.10},
        production_locations=["KR"],
        key_suppliers=[],
        key_customers=["국내 이용자"],
        supply_chain_risks=["국내 규제 리스크", "플랫폼 독점 규제"],
    ),
    "373220": CompanyExposure(  # LG에너지솔루션
        revenue_countries={"US": 0.35, "EU": 0.25, "KR": 0.20, "CN": 0.10, "OTHER": 0.10},
        production_locations=["KR", "US", "PL", "CN", "ID"],
        key_suppliers=["리튬/니켈 광산사", "에코프로비엠"],
        key_customers=["GM", "현대차", "Tesla", "Ford"],
        supply_chain_risks=["IRA 보조금 불확실성", "리튬 가격", "GM 합작 리스크"],
    ),
    "006400": CompanyExposure(  # 삼성SDI
        revenue_countries={"EU": 0.35, "US": 0.25, "KR": 0.20, "OTHER": 0.20},
        production_locations=["KR", "HU", "US"],
        key_suppliers=["에코프로비엠", "포스코퓨처엠"],
        key_customers=["BMW", "Rivian", "현대차"],
        supply_chain_risks=["EU 배터리 규제", "전고체 배터리 전환"],
    ),
    "042700": CompanyExposure(  # 한화에어로스페이스
        revenue_countries={"KR": 0.50, "US": 0.20, "EU": 0.15, "OTHER": 0.15},
        production_locations=["KR"],
        key_suppliers=["방산 부품사"],
        key_customers=["대한민국 국방부", "폴란드", "사우디"],
        supply_chain_risks=["방산 수출 정책", "지정학 리스크 수혜/영향"],
    ),
}


def get_exposure(stock_code: str) -> CompanyExposure | None:
    """기업의 국가/공급망 노출도 조회. 없으면 None."""
    return _EXPOSURE_DB.get(stock_code)


def compute_exposure_score(
    exposure: CompanyExposure,
    mentioned_countries: list[str],
) -> float:
    """뉴스에서 언급된 국가와 기업 노출도의 교차 점수.

    Returns: 0.0~1.0
    """
    if not exposure.revenue_countries or not mentioned_countries:
        return 0.3  # 기본값

    total_exposure = 0.0
    for country in mentioned_countries:
        country_upper = country.upper()
        total_exposure += exposure.revenue_countries.get(country_upper, 0.0)

    # 생산기지 교차
    prod_match = any(
        c.upper() in [p.upper() for p in exposure.production_locations]
        for c in mentioned_countries
    )
    if prod_match:
        total_exposure += 0.2

    return min(1.0, total_exposure)
