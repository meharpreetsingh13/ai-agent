"""
Backend-specific field location.

Three backends, pick whichever matches how the practice actually accesses
eCW:

  screen_coordinate  -> Citrix / remote desktop / anything where you can only
                        see pixels. Requires one-time calibration (see
                        calibrate.py) to record where each field lives on
                        screen. Verified with OCR before every write so a
                        shifted window doesn't cause a mis-fill.

  accessibility_name -> eCW installed as a native local Windows app (not
                        Citrix-streamed). Uses pywinauto to find controls by
                        name/automation-id, which is far more reliable than
                        pixels because it doesn't drift if the window moves.

  dom_selector        -> eCW web version, browser-based. Uses Playwright.
                        Most robust option if it's available to you.
"""
from __future__ import annotations
import json
import time
from dataclasses import dataclass
from pathlib import Path

CALIBRATION_FILE = Path(__file__).parent.parent / "config" / "calibration.json"


class LocatorError(Exception):
    pass


@dataclass
class ResolvedField:
    field_id: str
    backend: str
    # for screen_coordinate:
    x: int | None = None
    y: int | None = None
    width: int | None = None
    height: int | None = None
    # for accessibility_name / dom_selector:
    selector: str | None = None


def _load_calibration() -> dict:
    if not CALIBRATION_FILE.exists():
        return {}
    return json.loads(CALIBRATION_FILE.read_text())


def resolve(field_id: str, locator: dict) -> ResolvedField:
    """Turn a locator spec from the instruction YAML into something the
    reader/executor can act on."""
    backend = locator.get("backend")
    if backend == "screen_coordinate":
        calib = _load_calibration()
        key = locator.get("calibration_key")
        if key not in calib:
            raise LocatorError(
                f"No calibration found for '{key}'. Run: python -m agent.calibrate "
                f"and click on the '{field_id}' field when prompted."
            )
        c = calib[key]
        return ResolvedField(field_id=field_id, backend=backend,
                              x=c["x"], y=c["y"], width=c.get("width", 0), height=c.get("height", 0))

    elif backend == "accessibility_name":
        return ResolvedField(field_id=field_id, backend=backend, selector=locator.get("value"))

    elif backend == "dom_selector":
        return ResolvedField(field_id=field_id, backend=backend, selector=locator.get("value"))

    else:
        raise LocatorError(f"Unknown locator backend '{backend}' for field '{field_id}'")


def click_field(resolved: ResolvedField, ocr_verify_label: str | None = None) -> None:
    """Clicks into a field. Raises LocatorError rather than clicking blind if
    OCR verification is requested and fails -- better to stop than to type
    into the wrong box."""
    if resolved.backend == "screen_coordinate":
        import pyautogui
        if ocr_verify_label:
            _verify_label_at(resolved, ocr_verify_label)
        pyautogui.click(resolved.x, resolved.y)
        time.sleep(0.15)

    elif resolved.backend == "accessibility_name":
        # Requires an active pywinauto app/window handle passed in via context;
        # kept minimal here -- see executor.py for the wiring.
        raise NotImplementedError("Wire this to your pywinauto app instance in executor.py")

    elif resolved.backend == "dom_selector":
        raise NotImplementedError("Wire this to your Playwright page instance in executor.py")


def _verify_label_at(resolved: ResolvedField, expected_label: str) -> None:
    """OCR-check the region just above/left of the target coordinate to
    confirm the field label matches what we expect, before typing anything.
    This is the guardrail against 'window moved half an inch and now we're
    typing the HPI into the allergies box.'"""
    import pytesseract
    from PIL import Image
    import mss

    pad = 40
    region = {
        "left": max(0, resolved.x - 150),
        "top": max(0, resolved.y - pad),
        "width": 300,
        "height": pad,
    }
    with mss.mss() as sct:
        shot = sct.grab(region)
        img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
    text = pytesseract.image_to_string(img).strip().lower()

    if expected_label.lower() not in text:
        raise LocatorError(
            f"OCR verification failed for field near ({resolved.x},{resolved.y}): "
            f"expected label containing '{expected_label}', saw '{text[:60]}'. "
            "Aborting write -- window may have moved. Re-run calibration."
        )
