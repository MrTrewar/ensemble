from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from models import EnsembleResult


@dataclass
class FieldDecision:
    value: Any
    source: str  # model name, "custom", or "ensemble"


@dataclass
class DocumentReview:
    label: str
    result: EnsembleResult
    decisions: dict[str, FieldDecision] = field(default_factory=dict)

    def field_names(self) -> list[str]:
        return list(self.result.result.keys())


class ReviewSession:
    def __init__(self, documents: list[DocumentReview]):
        if not documents:
            raise ValueError("ReviewSession requires at least one document")
        self.documents = documents
        self.current_index = 0

    @property
    def current(self) -> DocumentReview:
        return self.documents[self.current_index]

    @property
    def is_complete(self) -> bool:
        for doc in self.documents:
            if set(doc.decisions.keys()) != set(doc.result.result.keys()):
                return False
        return True

    def go_next(self) -> bool:
        """Returns True if navigation succeeded."""
        if self.current_index < len(self.documents) - 1:
            self.current_index += 1
            return True
        return False

    def go_prev(self) -> bool:
        """Returns True if navigation succeeded."""
        if self.current_index > 0:
            self.current_index -= 1
            return True
        return False
