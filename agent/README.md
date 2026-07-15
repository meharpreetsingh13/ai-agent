# eCW Documentation Agent

Reads a visit transcript, drafts SOAP note fields, shows you a diff before
anything touches eCW, and only writes fields you individually approve.

## How it fits together

```
config/instructions.example.yaml   <- you edit this: what fields, what prompts, when
        |
agent/config.py                    -> parses + validates (rejects unattended-write configs)
        |
agent/reader.py                    -> reads CURRENT field state (for the diff)
agent/drafter.py                   -> Claude drafts proposed text per field
agent/diff_engine.py               -> builds old-vs-new comparison
        |
preview_ui/server.py               -> localhost review page, YOU click approve/reject per field
        |
agent/executor.py                  -> writes ONLY approved fields, logs everything
agent/audit.py                     -> append-only log of every proposed/approved/executed action
```

## Setup

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=your_key_here     # needs BAA coverage if this touches real PHI, see below
```

If you're on the `screen_coordinate` backend (Citrix / remote desktop --
most common case), install Tesseract OCR at the system level too:
`sudo apt install tesseract-ocr` (Linux) or the Windows installer.

## First run: calibration

Before the agent can find fields on a Citrix/remote screen, you have to show
it where they are, once per note template:

```bash
python -m agent.calibrate --instruction-set soap_new_patient_visit
```

This just watches your mouse -- it doesn't touch eCW. Re-run it any time the
window layout, zoom, or screen resolution changes, because pixel coordinates
don't survive a resize.

## Running it

```bash
python main.py run soap_new_patient_visit \
  --source transcripts/visit_001.txt \
  --approved-by "Dr. Singh" \
  --port 5151
```

Opens `http://127.0.0.1:5151`. Review each field, approve or skip, then hit
the write button. Only approved fields get typed. Everything is logged to
`logs/audit_YYYY-MM-DD.jsonl`.

## Adding a new note type / new instructions

Copy a block in `config/instructions.example.yaml`, give it a new `id`,
change the `fields` list. That's the entire "instruction set" -- no code
changes needed for a new template, just new YAML.

## What this deliberately does NOT do

- **Never final-signs a note.** The example post-action saves as draft only.
  Keep it that way -- signing is an attestation and should stay a deliberate
  human action, not a button the agent can reach.
- **Never writes an unapproved field.** Enforced in three places
  independently (UI, `execute_field()`, and config validation rejects any
  instruction set that tries to disable the approval gate) so one bug
  doesn't remove the whole safety property.
- **Never invents content the transcript doesn't support.** The drafting
  prompt explicitly tells the model to flag gaps rather than fill them —
  check the `low_confidence` flag before approving those fields.

## Before this touches a real patient chart

Three things outside the code, in order:

1. **Ask your practice's eCW admin / compliance lead first.** Screen
   automation against a live PHI system should have sign-off, same as any
   other tool that reads/writes the chart. This is a "did anyone approve
   this" conversation, not just a "does it work" one.
2. **BAA with Anthropic** (or whatever model provider) before any real
   transcript with patient info goes through the API. Test with synthetic/
   fake transcripts until that's in place.
3. **Test on a sandbox/dummy patient record first.** Run it end-to-end
   against a test chart, check the audit log, check the OCR verification
   actually catches a deliberately-shifted window, before it ever sees a
   real visit.

## Known gaps to wire up yourself

- `accessibility_name` (pywinauto) and `dom_selector` (Playwright) backends
  are stubbed with `NotImplementedError` in `locators.py`, `reader.py`, and
  `executor.py` — only `screen_coordinate` is fully wired, since that's the
  backend that works regardless of whether eCW is Citrix-streamed, local
  desktop, or web. Fill in the other two only if you confirm you have that
  kind of access (native desktop app or browser version).
- FHIR context pulling (`--fhir-context`) currently expects a pre-fetched
  text file — hook this up to the read-only FHIR API from the earlier
  conversation once you have API credentials.
