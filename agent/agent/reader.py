"""
Reads the CURRENT value of a field before the agent proposes writing to it.
This matters for two reasons:
  1. The diff/preview screen should show "old -> new", not just "new".
  2. If a field is already non-empty, that's a signal someone already
     documented it -- the agent should flag it rather than silently
     overwrite, even pre-approval.
"""
from __future__ import annotations
from dataclasses import dataclass

from agent.locators import resolve, ResolvedField


@dataclass
class FieldState:
    field_id: str
    current_text: str
    already_populated: bool


def read_field(field_id: str, locator: dict) -> FieldState:
    resolved = resolve(field_id, locator)

    if resolved.backend == "screen_coordinate":
        current = _read_via_ocr(resolved)
    elif resolved.backend == "accessibility_name":
        current = _read_via_accessibility(resolved)
    elif resolved.backend == "dom_selector":
        current = _read_via_dom(resolved)
    else:
        current = ""

    return FieldState(
        field_id=field_id,
        current_text=current,
        already_populated=bool(current.strip()),
    )


def _read_via_ocr(resolved: ResolvedField) -> str:
    """Best-effort OCR read of whatever is currently in the field box.
    Treat this as a heuristic, not ground truth -- OCR on small text fields
    is imperfect. Its main job is detecting 'this looks non-empty', not
    transcribing perfectly."""
    try:
        import pytesseract
        from PIL import Image
        import mss
    except ImportError:
        return ""  # OCR deps not installed; caller should still function

    w = resolved.width or 400
    h = resolved.height or 30
    region = {"left": resolved.x, "top": resolved.y, "width": w, "height": h}
    with mss.mss() as sct:
        shot = sct.grab(region)
        img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
    return pytesseract.image_to_string(img).strip()


def _read_via_accessibility(resolved: ResolvedField) -> str:
    raise NotImplementedError(
        "Wire this to your pywinauto app instance -- see executor.py for the "
        "pattern (needs a live app handle, not just a selector string)."
    )


def _read_via_dom(resolved: ResolvedField) -> str:
    raise NotImplementedError(
        "Wire this to your Playwright page instance -- see executor.py."
    )
