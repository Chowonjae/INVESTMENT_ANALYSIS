"""Application configuration loaded from environment variables."""

from pathlib import Path
from pydantic_settings import BaseSettings

# config.py 위치(app/) 기준으로 .env 절대경로 계산
_ENV_FILE = Path(__file__).parent.parent / ".env"


class Settings(BaseSettings):
    # GDELT
    gdelt_base_url: str = "https://api.gdeltproject.org/api/v2/doc/doc"
    gdelt_max_records: int = 50
    gdelt_default_timespan: str = "7d"
    gdelt_request_interval_sec: float = 5.0

    # KIS (한국투자 Open API)
    kis_app_key: str = ""
    kis_app_secret: str = ""
    kis_base_url: str = "https://openapi.koreainvestment.com:9443"
    kis_token_cache_sec: int = 86000

    # DART
    dart_api_key: str = ""
    dart_base_url: str = "https://opendart.fss.or.kr/api"

    # ECOS
    ecos_api_key: str = ""
    ecos_base_url: str = "https://ecos.bok.or.kr/api"

    # KIND/KRX
    kind_krx_base_url: str = "https://kind.krx.co.kr"

    # Anthropic (Agent LLM)
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-20250514"
    agent_max_turns: int = 10
    agent_enabled: bool = True

    # Multi-provider LLM
    google_api_key: str = ""        # Gemini via OpenAI-compatible endpoint
    openai_api_key: str = ""        # OpenAI GPT
    deepseek_api_key: str = ""      # DeepSeek
    ollama_base_url: str = "http://localhost:11434"  # Ollama 로컬 서버
    default_model: str = ""         # 비어 있으면 anthropic_model 사용

    # App
    log_level: str = "INFO"
    http_timeout_sec: float = 30.0
    http_max_retries: int = 3

    model_config = {
        "env_file": str(_ENV_FILE),
        "env_file_encoding": "utf-8",
        # 시스템에 빈 문자열("")로 등록된 환경변수가 .env 값을 덮어쓰지 않도록 설정
        "env_ignore_empty": True,
    }


settings = Settings()
