"""
The only module in this codebase allowed to send keystrokes/clicks to the
live eCW window. Every function here requires an explicit `approved=True`
argument passed in from the preview UI's confirm handler -- there is no
code path that reaches pyautogui.typewrite() without a human click having
happened first.

Design choice: approval is checked HERE, not just in the UI layer, so that
even a bug in the web preview can't accidentally let an unapproved field
through. Belt and suspenders.
"""
from __future__ import annotations
import time

from agent.config import FieldSpec, PostAction
from agent.locators import resolve, click_field, LocatorError
from agent import audit


class ExecutionError(Exception):
    pass


def execute_field(field: FieldSpec, text: str, approved: bool, approved_by: str) -> None:
    if not approved:
        raise ExecutionError(
            f"Refusing to write field '{field.field_id}': not marked approved. "
            "This should never happen if called from the preview UI -- if you "
            "see this, something upstream is broken."
        )

    resolved = resolve(field.field_id, field.locator)

    try:
        if resolved.backend == "screen_coordinate":
            _execute_screen(resolved, text, expected_label=field.label)
        elif resolved.backend == "accessibility_name":
            raise NotImplementedError(
                "Wire pywinauto here: find the app window once at startup, "
                "pass its handle through, then app.child_window(auto_id=resolved.selector)"
                ".set_text(text)"
            )
        elif resolved.backend == "dom_selector":
            raise NotImplementedError(
                "Wire Playwright here: page.fill(resolved.selector, text)"
            )
        else:
            raise ExecutionError(f"Unsupported backend for field '{field.field_id}'")

    except LocatorError as e:
        audit.log_event("error", field_id=field.field_id, error=str(e))
        raise
    else:
        audit.log_event(
            "executed",
            field_id=field.field_id,
            text=text,
            approved_by=approved_by,
        )


def _execute_screen(resolved, text: str, expected_label: str) -> None:
    import pyautogui

    click_field(resolved, ocr_verify_label=expected_label)

    # Clear existing content in the field before typing -- select-all + type,
    # rather than appending, so partial/stale content can't survive underneath.
    pyautogui.hotkey("ctrl", "a")
    time.sleep(0.05)
    pyautogui.typewrite(text, interval=0.01)
    time.sleep(0.1)


def execute_post_action(action: PostAction, approved_by: str) -> None:
    if action.condition != "after_approval":
        return  # only after_approval actions are ever auto-run
    resolved = resolve("post_action", action.locator)

    if action.action == "click":
        click_field(resolved)
        audit.log_event("executed", field_id="post_action", action="click",
                         note=action.note, approved_by=approved_by)
    else:
        raise ExecutionError(f"Unknown post action type '{action.action}'")
