"""Agent tool definitions for Claude Tool Use.

각 도구는 Anthropic Messages API의 tools 파라미터에 전달된다.
Claude가 질문을 분석하고 필요한 도구를 자율적으로 선택한다.
"""

AGENT_TOOLS = [
    {
        "name": "resolve_company",
        "description": (
            "회사명, 종목코드, 또는 약칭으로 정규 기업 식별자를 반환합니다. "
            "반드시 다른 도구를 호출하기 전에 이 도구로 기업을 먼저 식별해야 합니다. "
            "예: '삼성전자', '005930', '삼전', 'Samsung Electronics'"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "회사명, 종목코드(6자리), 또는 약칭/별명"
                }
            },
            "required": ["query"]
        }
    },
    {
        "name": "get_stock_price",
        "description": (
            "한국투자 Open API를 통해 종목의 현재가, 등락률, 거래량, 시가총액 등 "
            "실시간 시장 데이터를 조회합니다."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "stock_code": {
                    "type": "string",
                    "description": "6자리 종목코드 (예: 005930)"
                },
                "include_history": {
                    "type": "boolean",
                    "description": "True면 최근 일봉 데이터도 함께 반환"
                }
            },
            "required": ["stock_code"]
        }
    },
    {
        "name": "get_financials",
        "description": (
            "DART에서 재무제표를 조회합니다. 매출액, 영업이익, 당기순이익, 자산총계 등 "
            "주요 재무 항목을 반환합니다. 연결/별도 재무제표 선택 가능."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "stock_code": {
                    "type": "string",
                    "description": "6자리 종목코드"
                },
                "fiscal_year": {
                    "type": "string",
                    "description": "사업연도 (예: '2025'). 미지정 시 전년도"
                },
                "report_type": {
                    "type": "string",
                    "enum": ["annual", "half", "q1", "q3"],
                    "description": "보고서 유형. annual=사업보고서, half=반기, q1=1분기, q3=3분기"
                },
                "consolidated": {
                    "type": "boolean",
                    "description": "True=연결재무제표, False=별도재무제표"
                }
            },
            "required": ["stock_code"]
        }
    },
    {
        "name": "search_filings",
        "description": (
            "DART에서 최근 공시 목록을 검색합니다. "
            "정기/수시공시, 증자, 사채, 지분 관련 이벤트 등을 확인할 수 있습니다."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "stock_code": {
                    "type": "string",
                    "description": "6자리 종목코드"
                },
                "days_back": {
                    "type": "integer",
                    "description": "최근 며칠간의 공시를 검색할지 (기본 90일)"
                }
            },
            "required": ["stock_code"]
        }
    },
    {
        "name": "search_news",
        "description": (
            "GDELT를 통해 기업 관련 뉴스를 검색합니다. "
            "뉴스 기사 목록, 이벤트 그룹핑, 리스크 점수를 반환합니다. "
            "지정학 리스크, 산업 동향, 기업 이슈 파악에 사용합니다."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "company_name": {
                    "type": "string",
                    "description": "검색할 기업명 (한글 또는 영문)"
                },
                "company_name_en": {
                    "type": "string",
                    "description": "영문 기업명 (함께 검색)"
                },
                "keywords": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "추가 검색 키워드 (예: ['중국', '수출규제'])"
                },
                "timespan": {
                    "type": "string",
                    "description": "검색 기간 (예: '7d', '30d')"
                }
            },
            "required": ["company_name"]
        }
    },
    {
        "name": "check_trading_status",
        "description": (
            "KIND/KRX에서 종목의 거래 가능성을 확인합니다. "
            "관리종목, 투자주의환기, 거래정지, 불성실공시 여부를 반환합니다."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "stock_code": {
                    "type": "string",
                    "description": "6자리 종목코드"
                },
                "company_name": {
                    "type": "string",
                    "description": "회사명 (로깅/표시용)"
                }
            },
            "required": ["stock_code"]
        }
    },
    {
        "name": "get_macro_indicators",
        "description": (
            "ECOS(한국은행)에서 주요 거시경제 지표를 조회합니다. "
            "기준금리, 원/달러 환율, 소비자물가지수(CPI) 등을 반환합니다."
        ),
        "input_schema": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },
    {
        "name": "get_country_exposure",
        "description": (
            "기업의 국가별 매출 노출도, 생산기지 위치, 핵심 공급업체/고객, "
            "공급망 리스크 정보를 조회합니다. 지정학 리스크 분석에 필수적입니다."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "stock_code": {
                    "type": "string",
                    "description": "6자리 종목코드"
                }
            },
            "required": ["stock_code"]
        }
    },
]
