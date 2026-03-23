"""LLM 모델별 토큰 가격 테이블.

단위: USD per 1M tokens (입력/출력 구분).
지원 공급자: Anthropic Claude, Google Gemini
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelPricing:
    model_id: str
    label: str
    provider: str          # anthropic | google
    input_per_mtok: float  # USD per 1M input tokens
    output_per_mtok: float # USD per 1M output tokens
    api_base: str = ""     # OpenAI-compatible endpoint (비어 있으면 기본값)
    note: str = ""


_GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta/openai/"

# ── 모델 카탈로그 ──────────────────────────────────────────────────────────────
# 가격은 각 회사 공식 페이지 기준 (2025-03 시점)
_CATALOG: list[ModelPricing] = [
    # ── Anthropic Claude ───────────────────────────────────────────────────────
    ModelPricing(
        model_id="claude-sonnet-4-20250514",
        label="Claude Sonnet 4",
        provider="anthropic",
        input_per_mtok=3.0,
        output_per_mtok=15.0,
        note="고품질 / 기본 추천",
    ),
    ModelPricing(
        model_id="claude-haiku-3-5-20241022",
        label="Claude Haiku 3.5",
        provider="anthropic",
        input_per_mtok=0.8,
        output_per_mtok=4.0,
        note="빠름 / 저렴",
    ),
    ModelPricing(
        model_id="claude-opus-4-20250514",
        label="Claude Opus 4",
        provider="anthropic",
        input_per_mtok=15.0,
        output_per_mtok=75.0,
        note="최고 품질 / 고가",
    ),
    # ── Google Gemini (OpenAI-compatible endpoint) ─────────────────────────────
    ModelPricing(
        model_id="gemini-3.1-pro-preview",
        label="Gemini 3.1 Pro",
        provider="google",
        input_per_mtok=2.0,
        output_per_mtok=12.0,
        api_base=_GEMINI_BASE,
        note="최신 최고 품질 / 2026.02 출시",
    ),
    ModelPricing(
        model_id="gemini-2.5-pro",
        label="Gemini 2.5 Pro",
        provider="google",
        input_per_mtok=1.25,
        output_per_mtok=10.0,
        api_base=_GEMINI_BASE,
        note="안정 Pro",
    ),
    ModelPricing(
        model_id="gemini-2.5-flash",
        label="Gemini 2.5 Flash",
        provider="google",
        input_per_mtok=0.15,
        output_per_mtok=0.60,
        api_base=_GEMINI_BASE,
        note="빠름 / 저렴 / 안정",
    ),
    ModelPricing(
        model_id="gemini-3.1-flash-lite-preview",
        label="Gemini 3.1 Flash Lite",
        provider="google",
        input_per_mtok=0.25,
        output_per_mtok=1.50,
        api_base=_GEMINI_BASE,
        note="최저가 / 2026.03 출시",
    ),
]

# model_id → ModelPricing 빠른 조회
_INDEX: dict[str, ModelPricing] = {m.model_id: m for m in _CATALOG}


def get_pricing(model_id: str) -> ModelPricing | None:
    """모델 ID로 가격 정보 조회. 없으면 None."""
    return _INDEX.get(model_id)


def calc_cost(model_id: str, tokens_input: int, tokens_output: int) -> float:
    """토큰 수 → USD 비용 계산. 알 수 없는 모델이면 0 반환."""
    pricing = get_pricing(model_id)
    if pricing is None:
        return 0.0
    return round(
        tokens_input / 1_000_000 * pricing.input_per_mtok
        + tokens_output / 1_000_000 * pricing.output_per_mtok,
        6,
    )


def all_models() -> list[ModelPricing]:
    """전체 모델 목록 반환."""
    return list(_CATALOG)
