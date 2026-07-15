"""
CLI entry point.

Usage:
    python main.py run soap_new_patient_visit --source transcripts/visit_001.txt --approved-by "Dr. Singh"

This will:
  1. Load the named instruction set
  2. Read current on-screen field state (for the diff)
  3. Draft proposed values with Claude
  4. Launch a local review page at http://127.0.0.1:5151
  5. Wait for you to approve/reject fields in the browser
  6. Only write approved fields, only after you click the button
"""
from __future__ import annotations
import argparse
import sys
from pathlib import Path

from agent.config import load_instruction_sets, ConfigError
from agent.reader import read_field
from agent.drafter import draft_field
from agent.diff_engine import build_review
from preview_ui.server import start_review


def run(instruction_set_id: str, instructions_path: str, source_path: str,
        approved_by: str, fhir_context_path: str | None, port: int) -> None:
    try:
        sets = load_instruction_sets(instructions_path)
    except ConfigError as e:
        sys.exit(f"Config error: {e}")

    if instruction_set_id not in sets:
        sys.exit(f"Unknown instruction set '{instruction_set_id}'. Available: {list(sets.keys())}")
    iset = sets[instruction_set_id]

    source_text = Path(source_path).read_text()
    fhir_context = Path(fhir_context_path).read_text() if fhir_context_path else None

    print(f"Reading current field state for '{iset.id}'...")
    reviews = []
    for field in iset.fields:
        try:
            state = read_field(field.field_id, field.locator)
        except Exception as e:
            print(f"  Warning: could not read current state of '{field.field_id}' ({e}). "
                  f"Proceeding with empty baseline -- diff will show blank -> proposed.")
            from agent.reader import FieldState
            state = FieldState(field_id=field.field_id, current_text="", already_populated=False)

        print(f"  Drafting '{field.label}'...")
        draft = draft_field(field, source_text, fhir_context)
        reviews.append(build_review(field, state, draft))

    print(f"\nOpening review page at http://127.0.0.1:{port} -- approve fields there.")
    print("Nothing will be written to eCW until you click through the approval there.\n")
    start_review(iset, reviews, approved_by=approved_by, port=port)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)

    run_p = sub.add_parser("run")
    run_p.add_argument("instruction_set_id")
    run_p.add_argument("--instructions-path", default="config/instructions.example.yaml")
    run_p.add_argument("--source", required=True, help="Path to transcript/source text file")
    run_p.add_argument("--fhir-context", default=None, help="Optional path to pulled FHIR context text")
    run_p.add_argument("--approved-by", required=True, help="Clinician name, goes into audit log")
    run_p.add_argument("--port", type=int, default=5151)

    args = parser.parse_args()
    if args.command == "run":
        run(args.instruction_set_id, args.instructions_path, args.source,
            args.approved_by, args.fhir_context, args.port)
