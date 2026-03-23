"""News/GDELT normalized schemas."""

from datetime import datetime, timezone

from pydantic import BaseModel, Field


class GdeltRawArticle(BaseModel):
    """GDELT DOC 2.0 API raw article structure."""
    url: str = ""
    url_mobile: str = ""
    title: str = ""
    seendate: str = ""
    socialimage: str = ""
    domain: str = ""
    language: str = ""
    sourcecountry: str = ""


class NewsArticle(BaseModel):
    """정규화된 뉴스 기사."""
    url: str
    title: str
    published_at: datetime
    domain: str
    language: str = ""
    source_country: str = ""
    image_url: str = ""

    # Analysis fields (populated by news_analyzer)
    is_direct_mention: bool = False
    relevance_keywords: list[str] = Field(default_factory=list)


class NewsEvent(BaseModel):
    """Dedup 후 하나의 이벤트로 묶인 뉴스 그룹."""
    event_id: str
    representative_title: str
    articles: list[NewsArticle]
    first_seen: datetime
    last_seen: datetime
    article_count: int = 0
    unique_domains: list[str] = Field(default_factory=list)

    def model_post_init(self, __context: object) -> None:
        if not self.article_count:
            self.article_count = len(self.articles)
        if not self.unique_domains:
            self.unique_domains = list({a.domain for a in self.articles})


class GdeltSearchResult(BaseModel):
    """GDELT 검색 전체 결과."""
    query_terms: list[str]
    timespan: str
    total_articles: int = 0
    articles: list[NewsArticle] = Field(default_factory=list)
    events: list[NewsEvent] = Field(default_factory=list)
    fetched_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
