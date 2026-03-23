"""Company identification and alias resolution.

CSV 파일에서 상장사 목록을 로딩하고, 코드/한글/영문/약칭/별명으로 매핑.
CSV가 없으면 하드코딩 fallback 사용.
"""

import csv
import logging
from pathlib import Path

from app.schemas.common import CompanyIdentifier, Market, ShareType

logger = logging.getLogger(__name__)

# CSV 파일 경로
_CSV_PATH = Path(__file__).parent.parent / "data" / "krx_listed.csv"

# 하드코딩 fallback (CSV 로딩 실패 시)
_FALLBACK_DB: list[dict] = [
    {"stock_code": "005930", "company_name": "삼성전자", "company_name_en": "Samsung Electronics",
     "short_name": "삼성전자", "market": "KOSPI", "share_type": "보통주", "aliases": "삼전,samsung,samsung electronics"},
    {"stock_code": "000660", "company_name": "SK하이닉스", "company_name_en": "SK Hynix",
     "short_name": "SK하이닉스", "market": "KOSPI", "share_type": "보통주", "aliases": "하이닉스,sk hynix,skhynix"},
    {"stock_code": "005380", "company_name": "현대자동차", "company_name_en": "Hyundai Motor",
     "short_name": "현대차", "market": "KOSPI", "share_type": "보통주", "aliases": "현대차,hyundai,hyundai motor"},
]

_MARKET_MAP = {"KOSPI": Market.KOSPI, "KOSDAQ": Market.KOSDAQ, "KONEX": Market.KONEX}
_SHARE_MAP = {"보통주": ShareType.COMMON, "우선주": ShareType.PREFERRED}


class CompanyResolver:
    """기업명/코드/약칭 → CompanyIdentifier 변환."""

    def __init__(self) -> None:
        self._by_code: dict[str, dict] = {}
        self._alias_map: dict[str, str] = {}  # alias(lower) → stock_code
        self._load()

    def _load(self) -> None:
        """CSV 로딩 시도, 실패 시 fallback."""
        entries = self._load_from_csv()
        if not entries:
            logger.warning("CSV not found or empty, using fallback DB")
            entries = _FALLBACK_DB

        for entry in entries:
            self._register(entry)
        logger.info("CompanyResolver loaded %d companies", len(self._by_code))

    def _load_from_csv(self) -> list[dict]:
        """CSV 파일에서 기업 목록 로딩."""
        if not _CSV_PATH.exists():
            return []
        entries: list[dict] = []
        try:
            with open(_CSV_PATH, encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    entries.append(row)
        except Exception as e:
            logger.error("Failed to load CSV: %s", e)
            return []
        return entries

    def _register(self, entry: dict) -> None:
        code = entry.get("stock_code", "").strip()
        if not code:
            return

        self._by_code[code] = entry

        # 정식명, 약칭, 영문명 매핑
        for field in ["company_name", "short_name", "company_name_en"]:
            val = entry.get(field, "").strip()
            if val:
                self._alias_map[val.lower()] = code

        # aliases (쉼표 구분)
        aliases_str = entry.get("aliases", "")
        if aliases_str:
            for alias in aliases_str.split(","):
                alias = alias.strip().lower()
                if alias:
                    self._alias_map[alias] = code

    def resolve(self, query: str) -> CompanyIdentifier | None:
        """사용자 입력을 CompanyIdentifier로 변환. 못 찾으면 None."""
        q = query.strip().lower()

        # 종목코드로 직접 조회
        if q in self._by_code:
            return self._to_identifier(self._by_code[q])

        # alias 매핑
        if q in self._alias_map:
            code = self._alias_map[q]
            return self._to_identifier(self._by_code[code])

        # 부분 매칭: query가 alias를 포함하는 경우만 허용 (alias가 query의 prefix인 경우)
        # alias.startswith(q) 방향은 너무 느슨하여 제거 ("삼성"→"삼성전자" 오매칭 방지)
        # 최소 2글자 이상의 query에서만 적용
        if len(q) >= 2:
            for alias, code in self._alias_map.items():
                if q.startswith(alias) and len(alias) >= 2:
                    return self._to_identifier(self._by_code[code])

        return None

    def resolve_or_raise(self, query: str) -> CompanyIdentifier:
        result = self.resolve(query)
        if result is None:
            raise ValueError(f"기업을 식별할 수 없습니다: '{query}'. 종목코드 또는 정확한 회사명을 사용해 주세요.")
        return result

    def get_search_terms(self, company: CompanyIdentifier) -> list[str]:
        """GDELT 등 외부 검색에 사용할 검색어 목록 생성."""
        terms = [company.company_name]
        if company.company_name_en:
            terms.append(company.company_name_en)
        if company.short_name and company.short_name != company.company_name:
            terms.append(company.short_name)
        return terms

    @staticmethod
    def _to_identifier(entry: dict) -> CompanyIdentifier:
        market_str = entry.get("market", "")
        market = _MARKET_MAP.get(market_str) if isinstance(market_str, str) else market_str
        share_str = entry.get("share_type", "보통주")
        share_type = _SHARE_MAP.get(share_str, ShareType.COMMON) if isinstance(share_str, str) else share_str

        return CompanyIdentifier(
            stock_code=entry.get("stock_code", "").strip(),
            company_name=entry.get("company_name", "").strip(),
            company_name_en=entry.get("company_name_en", "").strip(),
            short_name=entry.get("short_name", "").strip(),
            market=market,
            share_type=share_type,
        )
