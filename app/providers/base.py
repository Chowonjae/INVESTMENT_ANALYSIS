"""Base provider interface for all external data sources."""

from abc import ABC, abstractmethod
from typing import Any

from app.schemas.common import ProviderQuery


class BaseProvider(ABC):
    """Abstract base class for data source providers."""

    @property
    @abstractmethod
    def source_name(self) -> str:
        """Provider 이름 (예: 'GDELT', 'KIS')."""
        ...

    @abstractmethod
    async def search(self, query: ProviderQuery) -> dict[str, Any]:
        """원시 데이터 검색. 정규화 전 raw 결과 반환."""
        ...

    @abstractmethod
    def normalize(self, raw_data: dict[str, Any]) -> Any:
        """Raw 응답을 정규화된 스키마로 변환."""
        ...
