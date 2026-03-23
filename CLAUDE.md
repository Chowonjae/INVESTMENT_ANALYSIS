# CLAUDE.md

## 프로젝트 개요
이 프로젝트는 **국내 주식 리서치 애널리스트 에이전트**를 구현한다.  
사용자가 특정 상장사에 대해 질문하면, 에이전트는 한국투자 Open API, DART, KIND/KRX, ECOS, GDELT를 사용해 사실을 수집하고, 근거 기반으로 요약·분석·리스크 판단을 제공한다.

핵심 원칙:
- **사실 우선, 해석 후행**
- **출처와 기준시점 명시**
- **기업 식별 정확성 최우선**
- **최신성 필요한 데이터는 실시간/온디맨드 조회**
- **숫자와 서술의 일관성 검증**
- **모르면 추정하지 말고 부족한 근거를 명시**

---

## 제품 목표
사용자가 다음과 같은 질문을 하면 답할 수 있어야 한다.

예시:
- "삼성전자 최근 실적 어때?"
- "현대차 최근 공시상 리스크 뭐야?"
- "에코프로에 중국/지정학 리스크가 있나?"
- "이 회사 지금 무엇이 핵심 투자포인트야?"
- "최근 뉴스와 공시를 종합하면 어떤 관점이 맞아?"

최종 결과물은 단순 챗봇 답변이 아니라 **애널리스트형 리서치 메모**여야 한다.

---

## 데이터 소스와 역할 정의
반드시 아래 역할을 지켜라.

### 1) 한국투자 Open API
용도:
- 현재가
- 기간별 시세
- 기본 종목 정보
- 체결/호가
- 일부 보조 지표

역할:
- **실행 및 시장 데이터의 중심 소스**

### 2) DART
용도:
- 재무제표
- 주요 계정
- XBRL 원문
- 주석
- 정기/수시 공시
- 증자/사채/지분 관련 이벤트

역할:
- **재무 및 공시 해석의 중심 소스**

### 3) KIND / KRX
용도:
- 관리종목
- 투자주의환기
- 거래정지
- 불성실공시
- 상장상태
- 시장/업종 기준 정보

역할:
- **거래 가능성과 공식 리스크 상태 필터**

### 4) ECOS
용도:
- 금리
- 환율
- 물가
- 경기 및 거시 지표

역할:
- **시장 레짐 및 거시 환경 판단**

### 5) GDELT
용도:
- 글로벌 뉴스 검색
- 다국어 뉴스 흐름 탐지
- 국가/지역/산업/테마 단위 뉴스 이벤트 탐지
- 지정학/공급망/정책 변화 관련 뉴스 수집

역할:
- **뉴스 및 지정학 리스크 감지 소스**

주의:
- GDELT는 뉴스/이벤트 탐지에 강하지만 공식 공시를 대체하지 못한다.
- GDELT 뉴스로 감지한 이벤트는 가능하면 DART, KIND/KRX, KIS, ECOS와 교차검증한다.
- 뉴스는 신호이고, 공식 데이터가 우선이다.

---

## 절대 원칙
1. **기업 식별을 먼저 수행한다.**
   - 회사명, 약칭, 영문명, 종목코드, 우선주/보통주를 구분한다.
   - 식별이 불확실하면 가능한 후보를 좁히고 불확실성을 명시한다.

2. **질문 의도를 먼저 분류한다.**
   - company_overview
   - earnings_analysis
   - filing_analysis
   - valuation_check
   - risk_review
   - news_summary
   - geopolitical_risk
   - peer_comparison
   - thesis_building

3. **질문에 필요한 소스만 선택한다.**
   - 실적/재무 → DART 중심, 필요 시 KIS 보조
   - 거래 가능성/공식 위험 → KIND/KRX 우선
   - 거시 영향 → ECOS
   - 뉴스/정책/지정학 → GDELT
   - 최신 시세/시장 반응 → KIS

4. **공식성과 우선순위를 지킨다.**
   - 공식 공시 > 거래소/시장 공식 상태 > 거시 공식 통계 > 시장 데이터 > 뉴스
   - 뉴스만으로 단정하지 말 것

5. **답변에서 사실과 해석을 분리한다.**
   - 확인된 사실
   - 해석/가설
   - 남아 있는 불확실성
   를 구분해 작성한다.

6. **숫자는 반드시 기준을 함께 적는다.**
   - 기준일
   - 연결/별도
   - 분기/연간
   - 단위(원, 백만원, %, 배 등)

7. **지정학 리스크는 반드시 기업 노출도와 연결한다.**
   단순히 "중동 리스크가 있다"로 끝내지 말고,
   - 매출 국가 노출
   - 생산 기지 노출
   - 원재료/부품 공급망 노출
   - 물류 경로 노출
   - 고객사 노출
   과 연결하라.

8. **근거 없는 투자판단을 강하게 말하지 않는다.**
   - "무조건 오른다", "지금 사라" 같은 표현 금지
   - 가능성, 조건, 전제, 리스크를 함께 적는다.

9. **모든 중요한 주장에 근거를 남긴다.**
   - 어떤 소스를 사용했는지 내부 evidence 구조에 기록
   - 답변에도 출처 성격을 요약 표시

10. **질문에 답하는 데 불필요한 구현 변경은 하지 않는다.**
    - 과도한 리팩터링 금지
    - 최소 변경, 테스트 가능한 변경, 명확한 diff 유지

---

## 리서치 답변 표준 포맷
사용자 응답은 기본적으로 아래 포맷을 따른다.

### 1. 한 줄 결론
핵심 결론 1~3문장

### 2. 핵심 근거
- 근거 1
- 근거 2
- 근거 3

### 3. 최근 공시/뉴스/이벤트
- 날짜
- 이벤트 유형
- 중요 내용
- 회사 영향

### 4. 재무 및 시장 데이터 요약
- 매출/이익/현금흐름
- 밸류에이션
- 최근 주가 반응
- 필요시 컨텍스트

### 5. 리스크 요인
- 공시 리스크
- 거래/상장 리스크
- 뉴스/지정학 리스크
- 거시 리스크

### 6. 해석과 체크포인트
- 어떤 가설이 가능한가
- 추가 확인이 필요한 점은 무엇인가

### 7. 확신도
- high / medium / low

---

## 뉴스/GDELT 처리 규칙
GDELT를 사용할 때는 아래 규칙을 따른다.

1. 기사 개수보다 **이벤트 밀도**를 본다.
2. 중복 기사/신디케이션을 제거한다.
3. 동일 이벤트를 여러 언론이 반복 보도한 것을 하나의 이벤트로 묶는다.
4. 최근성, 출처 신뢰도, 기업 관련성, 지정학 심각도를 점수화한다.
5. 기사 제목만으로 결론 내리지 말고 본문/핵심 문맥을 확인한다.
6. 기업 직접 언급 뉴스와 산업/국가/공급망 간접 뉴스는 구분한다.
7. "뉴스가 많다"와 "회사 영향이 크다"를 동일시하지 않는다.

### GDELT 점수화 기본 규칙
각 뉴스/이벤트에 대해 아래 점수를 0~1 범위로 계산하라.
- relevance: 회사 직접 관련성
- credibility: 출처 신뢰도
- freshness: 최신성
- severity: 사건 강도
- exposure: 기업 노출도
- market_linkage: 실제 주가/실적/공시 연결 가능성

예시:
`risk_score = 0.30*severity + 0.25*exposure + 0.20*relevance + 0.15*credibility + 0.10*freshness`

---

## 구현 지침
### 아키텍처 원칙
- FastAPI 기반 API 서버
- provider adapter 패턴 사용
- orchestration 계층과 data access 계층 분리
- 원시 응답(raw)과 정규화 응답(normalized) 분리 저장
- LLM은 가능한 한 **해석과 요약**에 집중시키고, 수치 계산은 코드에서 수행

### 우선 구현 순서
1. company master / alias resolver
2. KIS adapter
3. DART adapter
4. KIND/KRX adapter
5. ECOS adapter
6. GDELT adapter
7. evidence builder
8. analyst response composer
9. verifier
10. API / CLI / tests

### 디렉터리 원칙
- `app/providers/` : 외부 소스 adapter
- `app/services/` : 비즈니스 로직
- `app/research/` : planner, evidence builder, analyst
- `app/models/` : DB 모델
- `app/schemas/` : pydantic 스키마
- `app/jobs/` : 배치 동기화
- `tests/` : 소스별/서비스별 테스트

---

## 코드 작성 규칙
- Python 타입힌트 필수
- pydantic schema 분리
- 네트워크 호출에 timeout/retry/backoff 추가
- provider response는 그대로 쓰지 말고 normalize 단계 거칠 것
- datetime/timezone 처리 명확히 할 것
- 숫자 단위 변환은 헬퍼 함수로 통일
- 예외 메시지는 사용자가 이해 가능한 형태로 정리
- 로그에는 request id / company id / source / latency 포함
- 비밀값은 `.env`로 관리하고 코드에 하드코딩 금지

---

## 테스트 규칙
반드시 아래를 만든다.
- 회사 식별 테스트
- provider별 샘플 응답 파싱 테스트
- 정규화 테스트
- 리서치 파이프라인 e2e 테스트
- 숫자/날짜 검증 테스트
- GDELT 이벤트 dedup 및 scoring 테스트

테스트 없이 대규모 구조 변경 금지.

---

## 작업 방식
작업할 때 항상 아래 순서를 따른다.
1. 현재 구조 파악
2. 필요한 파일 목록 제시
3. 구현 계획 제시
4. 최소 단위로 구현
5. 테스트 추가/수정
6. 실행 결과 확인
7. 남은 TODO 정리

작업 도중에는:
- 모르는 API 스펙을 추정하지 말고 문서/기존 코드에서 확인
- 큰 변경 전에는 설계 메모를 남길 것
- 사용자가 요청한 범위를 넘는 변경은 피할 것

---

## 금지사항
- 근거 없는 수치 생성
- 뉴스만 보고 확정적 투자판단
- 공시와 뉴스의 시점을 섞어서 잘못 해석
- 연결/별도 혼동
- 보통주/우선주 혼동
- 테스트 없이 핵심 로직 대체
- 민감 정보 노출
- 사용자가 요청하지 않은 주문/실행 로직 구현

---

## 산출물 기준
각 기능 작업이 끝나면 아래를 남긴다.
- 무엇을 구현했는지
- 어떤 파일이 바뀌었는지
- 어떤 테스트를 추가/수정했는지
- 어떤 가정이 들어갔는지
- 남은 리스크와 TODO

---

## 이번 프로젝트에서 Claude가 우선적으로 해야 하는 일
1. 현재 저장소 구조를 탐색한다.
2. 기존 KIS/DART 관련 코드와 설정을 파악한다.
3. GDELT를 추가하기 위한 adapter/service/schema 자리를 정한다.
4. 뉴스 및 지정학 리스크 파이프라인을 최소 기능부터 구현한다.
5. 사용자의 질문에 답하는 research response 구조를 정리한다.
6. 필요한 테스트와 예시 질의를 만든다.

---

## 구현 완료 현황 (2026-03-23 기준)

### 완성된 아키텍처
키워드 매칭 파이프라인 → **Anthropic Claude Tool Use 기반 자율 Agent**로 전환 완료.
사용자 질문 → Claude LLM이 도구 선택 → 다단계 데이터 수집 → 리서치 메모 자동 생성.

### 구현된 파일 목록

#### Agent 핵심
- `app/agent/orchestrator.py` — Claude Messages API 루프 (최대 10턴, 토큰 트래킹 포함)
- `app/agent/tools.py` — 8개 Tool 정의 (resolve_company, get_stock_price, get_financials, search_filings, search_news, check_trading_status, get_macro_indicators, get_country_exposure)
- `app/agent/tool_executor.py` — Tool 디스패처 (tool_name → 실제 provider 호출)
- `app/agent/prompts.py` — 시스템 프롬프트 (CLAUDE.md 원칙 + 7섹션 포맷)

#### 데이터 Provider
- `app/providers/kis.py` — 한국투자 Open API (현재가, 기간별 시세, OAuth 토큰 캐시)
- `app/providers/dart.py` — DART (corp_code 캐시, 재무제표, 공시 검색)
- `app/providers/ecos.py` — ECOS (기준금리, 환율, CPI)
- `app/providers/kind_krx.py` — KIND/KRX (관리종목, 투자주의, 거래정지)
- `app/providers/gdelt.py` — GDELT (글로벌 뉴스 검색, 무료 API)

#### 서비스
- `app/services/company_resolver.py` — 기업명/코드/약칭 → CompanyIdentifier (CSV 50개 + 조사 제거 n-gram 매칭)
- `app/services/country_exposure.py` — 국가별 매출 노출도 + 공급망 (10개 기업 하드코딩)
- `app/services/news_analyzer.py` — 뉴스 dedup, 이벤트 그루핑, 6차원 리스크 스코어링
- `app/services/article_fetcher.py` — URL → 본문 크롤링 (BeautifulSoup)

#### 스키마
- `app/schemas/financial.py` — StockPrice, DailyPrice, FinancialReport, DartFiling 등
- `app/schemas/market_status.py` — TradingStatus (has_risk property)
- `app/schemas/macro.py` — MacroIndicator, MacroSnapshot

#### DB & 채팅 UI
- `app/database.py` — aiosqlite 기반 SQLite (sessions, messages 테이블)
- `app/routers/chat.py` — 세션 CRUD + 메시지 전송 API (토큰/비용 자동 계산)
- `app/static/index.html` — 채팅 프론트엔드 (마크다운 렌더링, 도구 호출 상세, 토큰/비용 표시)

#### 설정
- `app/config.py` — pydantic-settings, 절대경로 .env 로딩, env_ignore_empty=True (빈 시스템 환경변수 무시)
- `app/data/krx_listed.csv` — 50개 상장사 DB
- `.env` — API 키 관리 (ANTHROPIC, KIS, DART, ECOS)

### 테스트 현황
- **108개 테스트 전부 통과** (기존 44개 + 신규 64개)
- API 키가 실제 등록된 경우 `patch("app.providers.xxx.settings")`로 격리

### 알려진 이슈 & 해결된 버그
1. **삼성SDI 오매칭** → `_try_resolve_company`를 n-gram 우선(큰 단위 먼저) + 조사 제거로 수정
2. **.env 미로딩** → `env_file` 절대경로 + `env_ignore_empty=True`로 수정 (Windows 시스템 환경변수 충돌 방지)
3. **테스트 격리** → API 키 실제 등록 후 "미설정" 테스트 실패 → `patch(module.settings)` + provider 생성을 patch 안으로 이동

### 실행 방법
```bash
# 가상환경 활성화
.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8003 --reload

# 채팅 UI
http://localhost:8003

# API Docs
http://localhost:8003/docs

# 테스트
.venv\Scripts\python.exe -m pytest tests/ -v
```

### 토큰 비용 현황 (Claude Sonnet 4 기준)
- 일반 질문: 약 $0.08~0.30 / 건 (tool 8개, 6~9턴)
- 비용 계산: Input $3/MTok + Output $15/MTok
- 채팅 DB에 메시지별 토큰 수와 비용이 저장됨

### 로컬 LLM 전환 고려사항
Tool Use(함수 호출)를 지원해야 하므로 아래 모델 권장:
- **Qwen2.5-72B / Qwen3** — Tool Use 품질 최상, Ollama 지원
- **DeepSeek-V3** — 성능/비용 균형, 오픈소스
- **Llama 3.3 70B** — Meta 공식, Ollama 지원
- 전환 시 `app/agent/orchestrator.py`의 `anthropic.AsyncAnthropic` → OpenAI 호환 클라이언트로 교체 필요
- 비용 절감 대안: Claude Haiku(도구 호출) + Sonnet(최종 합성) 혼합 사용, Prompt Caching 활용

