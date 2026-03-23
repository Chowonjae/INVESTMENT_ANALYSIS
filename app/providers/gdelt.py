"""GDELT DOC 2.0 API provider adapter.

GDELT는 뉴스/이벤트 탐지에 사용되며,
공식 공시를 대체하지 않는다 (CLAUDE.md 규칙).
"""

import logging
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import settings
from app.providers.base import BaseProvider
from app.schemas.common import ProviderQuery
from app.schemas.news import GdeltRawArticle, GdeltSearchResult, NewsArticle

logger = logging.getLogger(__name__)


class GdeltProvider(BaseProvider):
    """GDELT DOC 2.0 API adapter."""

    def __init__(self) -> None:
        self._base_url = settings.gdelt_base_url
        self._max_records = settings.gdelt_max_records
        self._default_timespan = settings.gdelt_default_timespan
        self._timeout = settings.http_timeout_sec

    @property
    def source_name(self) -> str:
        return "GDELT"

    def _build_query_string(self, query: ProviderQuery) -> str:
        """검색어 조합: 기업명 OR 영문명 + 추가 키워드."""
        terms: list[str] = []
        # 기업 이름들
        names = [query.company.company_name]
        if query.company.company_name_en:
            names.append(query.company.company_name_en)
        if query.company.short_name and query.company.short_name != query.company.company_name:
            names.append(query.company.short_name)

        # OR 조합
        name_query = " OR ".join(f'"{n}"' for n in names)
        terms.append(f"({name_query})")

        # 추가 키워드 (AND)
        for kw in query.keywords:
            terms.append(f'"{kw}"')

        return " ".join(terms)

    def _build_params(self, query: ProviderQuery) -> dict[str, str]:
        q = self._build_query_string(query)
        params = {
            "query": q,
            "mode": "ArtList",
            "maxrecords": str(min(query.max_records, 250)),
            "timespan": query.timespan or self._default_timespan,
            "format": "json",
        }
        # 언어 필터 (GDELT sourcelang 형식)
        if query.languages:
            lang_filter = " OR ".join(f"sourcelang:{lang.lower()}" for lang in query.languages)
            params["query"] += f" ({lang_filter})"
        return params

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    async def _fetch(self, params: dict[str, str]) -> dict[str, Any]:
        """HTTP GET with retry/backoff."""
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            logger.info(
                "GDELT request: query=%s timespan=%s",
                params.get("query", "")[:100],
                params.get("timespan", ""),
            )
            t0 = time.perf_counter()
            response = await client.get(self._base_url, params=params)
            elapsed_ms = (time.perf_counter() - t0) * 1000
            response.raise_for_status()
            data = response.json()
            logger.info(
                "GDELT response: status=%d elapsed=%.0fms articles=%d",
                response.status_code, elapsed_ms, len(data.get("articles", [])),
            )
            return data

    async def search(self, query: ProviderQuery) -> dict[str, Any]:
        """GDELT DOC 2.0 API 호출, raw JSON 반환."""
        params = self._build_params(query)
        try:
            raw = await self._fetch(params)
            return raw
        except httpx.HTTPStatusError as e:
            logger.error("GDELT HTTP error: status=%s url=%s", e.response.status_code, e.request.url)
            return {"articles": [], "error": str(e)}
        except Exception as e:
            logger.error("GDELT request failed: %s", e)
            return {"articles": [], "error": str(e)}

    def normalize(self, raw_data: dict[str, Any]) -> GdeltSearchResult:
        """Raw GDELT 응답 → GdeltSearchResult 정규화."""
        articles: list[NewsArticle] = []
        for item in raw_data.get("articles", []):
            raw_article = GdeltRawArticle(**item)
            normalized = self._normalize_article(raw_article)
            if normalized:
                articles.append(normalized)

        return GdeltSearchResult(
            query_terms=[],  # caller가 설정
            timespan="",
            total_articles=len(articles),
            articles=articles,
        )

    async def search_and_normalize(self, query: ProviderQuery) -> GdeltSearchResult:
        """검색 + 정규화를 한번에 수행."""
        raw = await self.search(query)
        result = self.normalize(raw)
        result.query_terms = [query.company.company_name]
        result.timespan = query.timespan
        return result

    @staticmethod
    def _normalize_article(raw: GdeltRawArticle) -> NewsArticle | None:
        """단일 기사 정규화."""
        if not raw.url or not raw.title:
            return None

        # seendate 파싱: "20260322T120000Z" → datetime
        published_at = _parse_gdelt_date(raw.seendate)
        if published_at is None:
            return None

        return NewsArticle(
            url=raw.url,
            title=raw.title,
            published_at=published_at,
            domain=raw.domain,
            language=raw.language,
            source_country=raw.sourcecountry,
            image_url=raw.socialimage,
        )


def _parse_gdelt_date(date_str: str) -> datetime | None:
    """GDELT date format: '20260322T120000Z' → datetime (UTC)."""
    if not date_str:
        return None
    try:
        # Remove trailing Z and parse
        clean = date_str.rstrip("Z")
        dt = datetime.strptime(clean, "%Y%m%dT%H%M%S")
        return dt.replace(tzinfo=timezone.utc)
    except ValueError:
        logger.warning("Failed to parse GDELT date: %s", date_str)
        return None
