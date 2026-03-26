import pytest
from comparator import compare_values


class TestCompareStrings:
    def test_exact_match(self):
        assert compare_values("Müller GmbH", "Müller GmbH", "string") is True

    def test_case_insensitive(self):
        assert compare_values("müller gmbh", "Müller GmbH", "string") is True

    def test_minor_typo(self):
        # "Muller GmbH" vs "Müller GmbH" — Levenshtein similarity > 90%
        assert compare_values("Muller GmbH", "Müller GmbH", "string") is True

    def test_different_strings(self):
        assert compare_values("Schmidt AG", "Müller GmbH", "string") is False


class TestCompareNumbers:
    def test_exact_match(self):
        assert compare_values(50000, 50000, "number") is True

    def test_within_tolerance(self):
        # 50500 vs 50000 = 1% difference, within ±2%
        assert compare_values(50500, 50000, "number") is True

    def test_outside_tolerance(self):
        # 55000 vs 50000 = 10% difference
        assert compare_values(55000, 50000, "number") is False

    def test_zero_values(self):
        assert compare_values(0, 0, "number") is True

    def test_zero_vs_nonzero(self):
        assert compare_values(0, 100, "number") is False


class TestCompareDates:
    def test_exact_match(self):
        assert compare_values("2025-01-15", "2025-01-15", "date") is True

    def test_different_format(self):
        assert compare_values("15.01.2025", "2025-01-15", "date") is True

    def test_different_dates(self):
        assert compare_values("2025-01-15", "2025-01-16", "date") is False


class TestCompareArrays:
    def test_exact_match(self):
        assert compare_values(
            ["Müller GmbH", "Schmidt AG"],
            ["Müller GmbH", "Schmidt AG"],
            "array",
        ) is True

    def test_different_order(self):
        assert compare_values(
            ["Schmidt AG", "Müller GmbH"],
            ["Müller GmbH", "Schmidt AG"],
            "array",
        ) is True

    def test_partial_overlap_below_threshold(self):
        # 2/3 = 67% intersection, below 90%
        assert compare_values(
            ["Müller GmbH", "Schmidt AG"],
            ["Müller GmbH", "Schmidt AG", "Weber KG"],
            "array",
        ) is False

    def test_empty_arrays(self):
        assert compare_values([], [], "array") is True
