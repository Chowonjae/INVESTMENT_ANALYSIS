"""Country exposure service tests."""

import pytest

from app.services.country_exposure import (
    CompanyExposure,
    compute_exposure_score,
    get_exposure,
)


class TestGetExposure:
    def test_samsung(self):
        exp = get_exposure("005930")
        assert exp is not None
        assert "US" in exp.revenue_countries
        assert "CN" in exp.revenue_countries
        assert len(exp.production_locations) > 0

    def test_ecopro(self):
        exp = get_exposure("086520")
        assert exp is not None
        assert "CN" in exp.revenue_countries

    def test_unknown(self):
        exp = get_exposure("999999")
        assert exp is None


class TestComputeExposureScore:
    def test_matching_countries(self):
        exp = CompanyExposure(
            revenue_countries={"US": 0.30, "CN": 0.25, "EU": 0.15},
            production_locations=["KR", "CN"],
        )
        # CN이 매출(0.25) + 생산(+0.2) = 0.45
        score = compute_exposure_score(exp, ["CN"])
        assert score == pytest.approx(0.45, abs=0.01)

    def test_no_matching(self):
        exp = CompanyExposure(
            revenue_countries={"US": 0.30, "CN": 0.25},
            production_locations=["KR"],
        )
        score = compute_exposure_score(exp, ["JP"])
        assert score == 0.0  # JP not in revenue_countries

    def test_multiple_countries(self):
        exp = CompanyExposure(
            revenue_countries={"US": 0.30, "CN": 0.25, "EU": 0.15},
        )
        score = compute_exposure_score(exp, ["US", "CN"])
        assert score == pytest.approx(0.55, abs=0.01)

    def test_empty_countries(self):
        exp = CompanyExposure(revenue_countries={"US": 0.5})
        score = compute_exposure_score(exp, [])
        assert score == 0.3  # 기본값

    def test_capped_at_1(self):
        exp = CompanyExposure(
            revenue_countries={"US": 0.5, "CN": 0.4, "EU": 0.3},
            production_locations=["US", "CN"],
        )
        score = compute_exposure_score(exp, ["US", "CN", "EU"])
        assert score <= 1.0
