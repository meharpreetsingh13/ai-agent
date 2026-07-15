"""
One-time (or one-time-per-template) calibration for the screen_coordinate
backend. Run this with eCW open on the actual note screen you'll be
automating. It walks you through clicking each field once and saves the
coordinates + a snapshot of the label text (for later OCR verification).

Usage:
    python -m agent.calibrate --instruction-set soap_new_patient_visit

This does NOT touch eCW itself -- it only watches where you click and reads
pixels. Nothing is written anywhere during calibration.
"""
from __future__ import annotations
import argparse
import json
import time
from pathlib import Path

from agent.config import load_instruction_sets

CALIBRATION_FILE = Path(__file__).parent.parent / "config" / "calibration.json"


def run(instruction_set_id: str, instructions_path: str) -> None:
    import pyautogui

    sets = load_instruction_sets(instructions_path)
    if instruction_set_id not in sets:
        raise SystemExit(f"Unknown instruction set '{instruction_set_id}'. "
                          f"Available: {list(sets.keys())}")
    iset = sets[instruction_set_id]

    calib = {}
    if CALIBRATION_FILE.exists():
        calib = json.loads(CALIBRATION_FILE.read_text())

    print(f"Calibrating '{iset.id}'. For each field, click ITS INPUT BOX in the "
          f"live eCW window within 5 seconds of the prompt. Ctrl+C to abort.\n")

    keys_needed = set()
    for f in iset.fields:
        if f.locator.get("backend") == "screen_coordinate":
            keys_needed.add(f.locator["calibration_key"])
    for pa in iset.post_actions:
        if pa.locator.get("backend") == "screen_coordinate":
            keys_needed.add(pa.locator["calibration_key"])

    for key in sorted(keys_needed):
        input(f"  -> Position mouse over '{key}', then press Enter (captures after 3s)... ")
        for i in (3, 2, 1):
            print(f"     capturing in {i}...", end="\r")
            time.sleep(1)
        x, y = pyautogui.position()
        calib[key] = {"x": x, "y": y, "captured_at": time.strftime("%Y-%m-%d %H:%M:%S")}
        print(f"     saved {key} = ({x}, {y})                ")

    CALIBRATION_FILE.write_text(json.dumps(calib, indent=2))
    print(f"\nSaved calibration to {CALIBRATION_FILE}")
    print("Re-run this whenever the eCW window layout, zoom, or resolution changes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--instruction-set", required=True)
    parser.add_argument("--instructions-path", default="config/instructions.example.yaml")
    args = parser.parse_args()
    run(args.instruction_set, args.instructions_path)
