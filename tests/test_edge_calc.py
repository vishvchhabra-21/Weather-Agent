"""Unit tests for edge calculation (TR-01, ≥3 cases)."""
import pytest

from agents.market_scanner import compute_edge
from data.openmeteo import prob_in_range


def test_yes_edge():
    edge, side = compute_edge(model_prob=0.78, yes_price=0.64)
    assert edge == pytest.approx(0.14, abs=1e-3)
    assert side == "YES"


def test_no_edge():
    # model_prob 0.28 vs yes 0.36 → NO side has +0.08 edge.
    edge, side = compute_edge(model_prob=0.28, yes_price=0.36)
    assert edge == pytest.approx(0.08, abs=1e-3)
    assert side == "NO"


def test_no_signal_below_threshold():
    edge, side = compute_edge(model_prob=0.52, yes_price=0.50)
    assert edge < 0.10  # below the MIN_EDGE_PCT trading threshold


def test_zero_edge_exact():
    edge, side = compute_edge(model_prob=0.50, yes_price=0.50)
    assert edge == 0.0
    assert side == "YES"


def test_prob_in_range_sums_subbuckets():
    # A 3°F market range should sum its three 1°F sub-buckets.
    probs = {"72-73": 0.10, "73-74": 0.30, "74-75": 0.25, "75-76": 0.05}
    # range [73, 76) covers midpoints 73.5, 74.5, 75.5 → 0.30+0.25+0.05.
    assert prob_in_range(probs, 73, 76) == pytest.approx(0.60, abs=1e-6)


def test_prob_in_range_excludes_outside():
    probs = {"60-61": 0.5, "90-91": 0.5}
    assert prob_in_range(probs, 70, 80) == 0.0
