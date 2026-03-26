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


from comparator import majority_vote
from models import ModelFieldResult, Vote, FieldResult


class TestMajorityVote:
    def test_unanimous_string(self):
        votes = {
            "model-a": ModelFieldResult(value="Müller GmbH", quote="q1"),
            "model-b": ModelFieldResult(value="Müller GmbH", quote="q2"),
            "model-c": ModelFieldResult(value="Müller GmbH", quote="q3"),
        }
        result = majority_vote(votes, "string")
        assert result.value == "Müller GmbH"
        assert result.confidence == "high"
        assert result.agreement == "3/3"

    def test_majority_with_one_dissent(self):
        votes = {
            "a": ModelFieldResult(value=50000, quote="q1"),
            "b": ModelFieldResult(value=50000, quote="q2"),
            "c": ModelFieldResult(value=50000, quote="q3"),
            "d": ModelFieldResult(value=55000, quote="q4"),
            "e": ModelFieldResult(value=50000, quote="q5"),
        }
        result = majority_vote(votes, "number")
        assert result.value == 50000
        assert result.confidence == "high"
        assert result.agreement == "4/5"

    def test_medium_confidence(self):
        votes = {
            "a": ModelFieldResult(value=50000, quote="q1"),
            "b": ModelFieldResult(value=50000, quote="q2"),
            "c": ModelFieldResult(value=50000, quote="q3"),
            "d": ModelFieldResult(value=55000, quote="q4"),
            "e": ModelFieldResult(value=60000, quote="q5"),
        }
        result = majority_vote(votes, "number")
        assert result.value == 50000
        assert result.confidence == "medium"
        assert result.agreement == "3/5"

    def test_low_confidence(self):
        votes = {
            "a": ModelFieldResult(value="A Corp", quote="q1"),
            "b": ModelFieldResult(value="B Corp", quote="q2"),
            "c": ModelFieldResult(value="C Corp", quote="q3"),
            "d": ModelFieldResult(value="D Corp", quote="q4"),
            "e": ModelFieldResult(value="E Corp", quote="q5"),
        }
        result = majority_vote(votes, "string")
        assert result.confidence == "low"

    def test_null_abstention(self):
        votes = {
            "a": ModelFieldResult(value=50000, quote="q1"),
            "b": ModelFieldResult(value=50000, quote="q2"),
            "c": ModelFieldResult(value=50000, quote="q3"),
            "d": ModelFieldResult(value=55000, quote="q4"),
            "e": ModelFieldResult(value=None, quote=None),
        }
        result = majority_vote(votes, "number")
        assert result.value == 50000
        assert result.confidence == "medium"
        assert result.agreement == "3/4"

    def test_all_null(self):
        votes = {
            "a": ModelFieldResult(value=None, quote=None),
            "b": ModelFieldResult(value=None, quote=None),
        }
        result = majority_vote(votes, "string")
        assert result.value is None
        assert result.confidence == "low"
        assert result.agreement == "0/0"

    def test_votes_preserved_in_output(self):
        votes = {
            "a": ModelFieldResult(value="Test", quote="quote-a"),
            "b": ModelFieldResult(value="Test", quote="quote-b"),
        }
        result = majority_vote(votes, "string")
        assert "a" in result.votes
        assert result.votes["a"].quote == "quote-a"
