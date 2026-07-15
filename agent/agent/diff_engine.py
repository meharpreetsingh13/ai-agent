from __future__ import annotations
from dataclasses import dataclass

from agent.reader import FieldState
from agent.drafter import FieldDraft
from agent.config import FieldSpec


@dataclass
class FieldReview:
    field_id: str
    label: str
    current_text: str
    proposed_text: str
    already_populated: bool
    low_confidence: bool
    confidence_note: str
    required: bool
    # populated during the review session, not at build time:
    status: str = "pending"   # pending | approved | rejected | edited
    final_text: str = ""


def build_review(field: FieldSpec, state: FieldState, draft: FieldDraft) -> FieldReview:
    return FieldReview(
        field_id=field.field_id,
        label=field.label,
        current_text=state.current_text,
        proposed_text=draft.text,
        already_populated=state.already_populated,
        low_confidence=draft.low_confidence,
        confidence_note=draft.confidence_note,
        required=field.required,
        final_text=draft.text,
    )
