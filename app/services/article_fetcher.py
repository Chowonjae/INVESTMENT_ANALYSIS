"""GDELT article body fetcher.

뉴스 기사 URL에서 본문 텍스트를 추출.
beautifulsoup4 + lxml 기반 HTML 파싱.
"""

import logging
from typing import Any

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import settings

logger = logging.getLogger(__name__)

# 본문 추출 시 무시할 태그
_SKIP_TAGS = {"script", "style", "nav", "header", "footer", "aside", "iframe"}

# Paywall 감지 키워드
_PAYWALL_KEYWORDS = ["subscribe", "subscription", "paywall", "premium", "로그인이 필요"]


class ArticleFetcher:
    """URL에서 기사 본문을 추출."""

    def __init__(self) -> None:
        self._timeout = min(settings.http_timeout_sec, 15.0)

    @retry(stop=stop_after_attempt(2), wait=wait_exponential(min=1, max=3), reraise=True)
    async def fetch_body(self, url: str, max_chars: int = 3000) -> dict[str, Any]:
        """URL에서 본문 텍스트 추출.

        Returns:
            {"url": str, "title": str, "body": str, "char_count": int, "is_paywall": bool}
        """
        try:
            from bs4 import BeautifulSoup
        except ImportError:
            return {
                "url": url,
                "error": "beautifulsoup4가 설치되지 않았습니다. pip install beautifulsoup4 lxml",
            }

        try:
            async with httpx.AsyncClient(
                timeout=self._timeout,
                follow_redirects=True,
                headers={"User-Agent": "Mozilla/5.0 (research bot)"},
            ) as client:
                resp = await client.get(url)
                resp.raise_for_status()
                html = resp.text
        except Exception as e:
            return {"url": url, "error": str(e), "body": ""}

        soup = BeautifulSoup(html, "lxml")

        # 제목 추출
        title = ""
        if soup.title:
            title = soup.title.get_text(strip=True)

        # 불필요한 태그 제거
        for tag in soup.find_all(_SKIP_TAGS):
            tag.decompose()

        # 본문 후보: article, main, 또는 가장 큰 텍스트 블록
        body_text = ""
        for selector in ["article", "main", '[role="main"]', ".article-body", "#article-body"]:
            el = soup.select_one(selector)
            if el:
                body_text = el.get_text(separator="\n", strip=True)
                break

        if not body_text:
            # fallback: 전체 body
            body_tag = soup.find("body")
            if body_tag:
                body_text = body_tag.get_text(separator="\n", strip=True)

        # 길이 제한
        body_text = body_text[:max_chars]

        # Paywall 감지
        is_paywall = any(kw in body_text.lower() for kw in _PAYWALL_KEYWORDS)

        return {
            "url": url,
            "title": title,
            "body": body_text,
            "char_count": len(body_text),
            "is_paywall": is_paywall,
        }

    async def fetch_bodies(
        self, urls: list[str], max_articles: int = 5
    ) -> list[dict[str, Any]]:
        """여러 기사 본문 일괄 추출 (최대 max_articles개)."""
        results = []
        for url in urls[:max_articles]:
            result = await self.fetch_body(url)
            results.append(result)
        return results
