"""Unit tests for the Kelly Criterion (TR-01, ≥5 cases) — RULE 5: exact formula."""
import pytest

from agents.risk_engine import kelly_fraction


class TestKelly:
    def test_positive_edge(self):
        # model_prob=0.78, price=0.64 → real edge → positive, bounded Kelly.
        f = kelly_fraction(0.78, 0.64)
        assert f > 0, "Should have positive Kelly when there is edge"
        assert f < 1, "Kelly should never exceed 1.0"

    def test_no_edge(self):
        # model_prob == price → essentially zero Kelly.
        f = kelly_fraction(0.64, 0.64)
        assert f < 0.01

    def test_negative_edge(self):
        # model_prob < price → no bet (clamped to 0).
        f = kelly_fraction(0.50, 0.64)
        assert f == 0.0

    def test_extreme_high_prob(self):
        f = kelly_fraction(0.95, 0.50)
        assert 0 < f <= 1.0

    def test_known_value(self):
        # p=0.60, price=0.50 → b=1.0, f=(1*0.6-0.4)/1 = 0.20.
        f = kelly_fraction(0.60, 0.50)
        assert abs(f - 0.20) < 1e-3

    def test_known_value_2(self):
        # p=0.78, price=0.64 → b=(0.36/0.64)=0.5625,
        # f=(0.5625*0.78-0.22)/0.5625 = (0.43875-0.22)/0.5625 = 0.38889.
        f = kelly_fraction(0.78, 0.64)
        assert abs(f - 0.388889) < 1e-4

    @pytest.mark.parametrize("price", [0.0, 1.0, -0.1, 1.5])
    def test_degenerate_prices_return_zero(self, price):
        assert kelly_fraction(0.7, price) == 0.0
