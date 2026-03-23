"""Financial, market status, and macro schema tests."""

import pytest
from datetime import date, datetime, timezone

from app.schemas.financial import (
    StockPrice,
    DailyPrice,
    PriceHistory,
    FinancialStatement,
    FinancialReport,
    DartFiling,
    DartFilingList,
)
from app.schemas.market_status import TradingStatus
from app.schemas.macro import MacroIndicator, MacroSnapshot


class TestStockPrice:
    def test_creation(self):
        sp = StockPrice(stock_code="005930", price=72000, change=-1000, change_pct=-1.37)
        assert sp.price == 72000
        assert sp.change_pct == -1.37
        assert sp.volume == 0  # default

    def test_zero_price(self):
        sp = StockPrice(stock_code="005930", price=0)
        assert sp.price == 0


class TestDailyPrice:
    def test_creation(self):
        dp = DailyPrice(
            date=date(2026, 3, 20),
            open_price=72000,
            high=73000,
            low=71000,
            close=72500,
            volume=10000000,
        )
        assert dp.close == 72500


class TestPriceHistory:
    def test_creation(self):
        ph = PriceHistory(
            stock_code="005930",
            period_start=date(2026, 3, 1),
            period_end=date(2026, 3, 20),
            prices=[],
        )
        assert ph.stock_code == "005930"
        assert len(ph.prices) == 0


class TestFinancialStatement:
    def test_with_amounts(self):
        fs = FinancialStatement(
            account_name="매출액",
            current_amount=280000000000000,
            previous_amount=260000000000000,
        )
        assert fs.current_amount == 280000000000000
        assert fs.consolidated is True

    def test_with_none_amounts(self):
        fs = FinancialStatement(account_name="테스트")
        assert fs.current_amount is None


class TestFinancialReport:
    def test_creation(self):
        fr = FinancialReport(
            stock_code="005930",
            company_name="삼성전자",
            fiscal_year="2025",
            statements=[
                FinancialStatement(account_name="매출액", current_amount=100),
            ],
        )
        assert len(fr.statements) == 1
        assert fr.report_type_label == "사업보고서"


class TestDartFiling:
    def test_creation(self):
        df = DartFiling(
            corp_name="삼성전자",
            report_nm="사업보고서",
            rcept_dt="20260315",
        )
        assert df.rcept_dt == "20260315"


class TestTradingStatus:
    def test_normal(self):
        ts = TradingStatus(stock_code="005930")
        assert ts.has_risk is False
        assert ts.listing_status == "정상"

    def test_managed(self):
        ts = TradingStatus(stock_code="123456", is_managed=True)
        assert ts.has_risk is True

    def test_multiple_risks(self):
        ts = TradingStatus(
            stock_code="123456",
            is_managed=True,
            is_suspended=True,
        )
        assert ts.has_risk is True


class TestMacroIndicator:
    def test_creation(self):
        mi = MacroIndicator(
            stat_code="722Y001",
            stat_name="기준금리",
            value=3.0,
            unit="%",
        )
        assert mi.value == 3.0


class TestMacroSnapshot:
    def test_creation(self):
        ms = MacroSnapshot(base_rate=3.0, usd_krw=1350.5, cpi_yoy=2.1)
        assert ms.base_rate == 3.0
        assert ms.usd_krw == 1350.5

    def test_empty(self):
        ms = MacroSnapshot()
        assert ms.base_rate is None
