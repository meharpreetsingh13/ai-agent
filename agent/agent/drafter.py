"""
Turns raw source material (transcript, intake form, FHIR context) into
per-field draft text. This module never touches the screen or eCW -- it
only produces text that later gets shown to the clinician for approval.

Each field is drafted independently with its own prompt_hint, and the model
is explicitly told to flag uncertainty rather than smooth it over -- for
clinical documentation, an honest "unclear from transcript" beats a
plausible-sounding guess.
"""
from __future__ import annotations
import json
import os
from dataclasses import dataclass

from agent.config import InstructionSet, FieldSpec

SYSTEM_PROMPT = """You are drafting ONE field of a clinical note for a licensed \
clinician to review before it is entered into the patient's chart. You are not \
making clinical decisions -- you are structuring what was actually said into \
the requested field.

Rules, no exceptions:
1. Only include information that is actually present in the provided source \
material. Never infer, extrapolate, or fill in "typical" findings that weren't \
mentioned.
2. If the source material is ambiguous, incomplete, or silent on something the \
field would normally cover, say so explicitly rather than guessing -- e.g. \
"Not discussed in visit" rather than inventing a negative finding.
3. If you are not confident the draft is accurate, set "low_confidence": true \
and briefly say why in "confidence_note".
4. Use standard clinical documentation conventions for the field type, but \
stay strictly grounded in the source.
5. Respond ONLY with JSON: {"text": "...", "low_confidence": bool, "confidence_note": "..."}
"""


@dataclass
class FieldDraft:
    field_id: str
    text: str
    low_confidence: bool
    confidence_note: str


def draft_field(field: FieldSpec, source_text: str, fhir_context: str | None,
                 client=None) -> FieldDraft:
    if client is None:
        import anthropic
        client = anthropic.Anthropic()  # picks up ANTHROPIC_API_KEY from env

    user_prompt = f"""Field: {field.label}
Instructions for this field: {field.prompt_hint or "(none given)"}
{f"Max length: ~{field.max_words} words" if field.max_words else ""}

--- Visit source material ---
{source_text}

--- Existing chart context (read-only, for grounding only) ---
{fhir_context or "(none provided)"}
"""

    resp = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_prompt}],
    )
    raw = "".join(b.text for b in resp.content if getattr(b, "type", None) == "text")
    raw = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()

    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        # Fail safe: surface as low-confidence rather than silently dropping
        parsed = {"text": raw, "low_confidence": True,
                   "confidence_note": "Model did not return valid JSON; showing raw output."}

    return FieldDraft(
        field_id=field.field_id,
        text=parsed.get("text", ""),
        low_confidence=bool(parsed.get("low_confidence", False)),
        confidence_note=parsed.get("confidence_note", ""),
    )


def draft_instruction_set(iset: InstructionSet, source_text: str,
                           fhir_context: str | None = None) -> list[FieldDraft]:
    import anthropic
    client = anthropic.Anthropic()
    drafts = []
    for field in iset.fields:
        if field.fill_strategy != "llm_extract":
            continue  # other strategies (e.g. static/copy_from_fhir) can be added here
        drafts.append(draft_field(field, source_text, fhir_context, client=client))
    return drafts
