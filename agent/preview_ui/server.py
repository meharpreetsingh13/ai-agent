"""
Local-only Flask app (binds to 127.0.0.1, never exposed to network) that
shows the clinician a diff/preview of every field the agent wants to write,
and only calls the executor once they explicitly click approve.

This is intentionally a single-user, single-session tool -- it holds review
state in memory, not a database, because it's meant to be run once per note
while the clinician is sitting at the machine, not as a background service.
"""
from __future__ import annotations
from flask import Flask, request, jsonify, render_template_string

from agent import audit, executor
from agent.config import InstructionSet
from agent.diff_engine import FieldReview

app = Flask(__name__)

STATE = {"iset": None, "reviews": [], "approved_by": None}

PAGE = """
<!doctype html>
<html><head>
<title>eCW Note Review -- {{ iset.description }}</title>
<style>
  body { font-family: system-ui, sans-serif; max-width: 900px; margin: 30px auto; background:#111; color:#eee; }
  .field { border: 1px solid #333; border-radius: 8px; padding: 14px; margin-bottom: 14px; background:#1a1a1a; }
  .field.low-confidence { border-color: #a85c00; }
  .field.populated { border-color: #7a2020; }
  .label { font-weight: 600; font-size: 15px; margin-bottom: 4px; }
  .flag { display:inline-block; font-size:11px; padding:2px 8px; border-radius:10px; margin-left:8px; }
  .flag.warn { background:#a85c00; }
  .flag.pop { background:#7a2020; }
  textarea { width: 100%; min-height: 70px; background:#0d0d0d; color:#eee; border:1px solid #444; border-radius:4px; padding:8px; font-family: inherit; }
  .current { font-size: 12px; color:#999; margin-top:4px; white-space: pre-wrap; }
  .controls { margin-top: 8px; }
  button { padding: 6px 14px; border-radius: 5px; border: none; cursor: pointer; margin-right: 8px; }
  .approve { background:#1e6b3e; color:white; }
  .reject { background:#6b1e1e; color:white; }
  .approve.active { outline: 3px solid #3fd17a; }
  .reject.active { outline: 3px solid #d13f3f; }
  #execute { position: sticky; bottom: 20px; width: 100%; padding: 16px; font-size: 16px; background:#2255aa; color:white; margin-top: 20px; }
  #execute:disabled { background: #444; cursor: not-allowed; }
  .note { font-size:13px; color:#bbb; }
</style>
</head>
<body>
<h2>{{ iset.description }}</h2>
<p class="note">Review each field. Nothing is written to eCW until you approve individual fields and click the button at the bottom. Fields you don't approve are simply skipped.</p>

{% for r in reviews %}
<div class="field {{ 'low-confidence' if r.low_confidence else '' }} {{ 'populated' if r.already_populated else '' }}" id="field-{{ r.field_id }}">
  <div class="label">
    {{ r.label }}
    {% if r.required %}<span style="color:#d13f3f">*</span>{% endif %}
    {% if r.low_confidence %}<span class="flag warn">low confidence: {{ r.confidence_note }}</span>{% endif %}
    {% if r.already_populated %}<span class="flag pop">field already has content</span>{% endif %}
  </div>
  {% if r.already_populated %}
  <div class="current">Current content: {{ r.current_text }}</div>
  {% endif %}
  <textarea id="text-{{ r.field_id }}">{{ r.proposed_text }}</textarea>
  <div class="controls">
    <button class="approve" onclick="setStatus('{{ r.field_id }}','approved')">Approve</button>
    <button class="reject" onclick="setStatus('{{ r.field_id }}','rejected')">Skip this field</button>
    <span id="status-{{ r.field_id }}" style="font-size:12px;color:#999;">not yet reviewed</span>
  </div>
</div>
{% endfor %}

<button id="execute" disabled onclick="executeApproved()">Write approved fields to eCW</button>

<script>
const statuses = {};
{% for r in reviews %} statuses["{{ r.field_id }}"] = "pending"; {% endfor %}

function setStatus(fieldId, status) {
  statuses[fieldId] = status;
  document.getElementById('status-' + fieldId).innerText = status;
  document.getElementById('field-' + fieldId).querySelector('.approve').classList.toggle('active', status === 'approved');
  document.getElementById('field-' + fieldId).querySelector('.reject').classList.toggle('active', status === 'rejected');
  const allReviewed = Object.values(statuses).every(s => s !== 'pending');
  document.getElementById('execute').disabled = !allReviewed;
}

async function executeApproved() {
  const payload = [];
  for (const [fieldId, status] of Object.entries(statuses)) {
    payload.push({
      field_id: fieldId,
      status: status,
      text: document.getElementById('text-' + fieldId).value
    });
  }
  document.getElementById('execute').innerText = 'Writing...';
  document.getElementById('execute').disabled = true;
  const resp = await fetch('/execute', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({fields: payload})
  });
  const result = await resp.json();
  document.getElementById('execute').innerText = result.ok
    ? 'Done -- ' + result.written + ' field(s) written'
    : 'Error: ' + result.error;
}
</script>
</body></html>
"""


def start_review(iset: InstructionSet, reviews: list[FieldReview], approved_by: str, port: int = 5151):
    STATE["iset"] = iset
    STATE["reviews"] = reviews
    STATE["approved_by"] = approved_by
    for r in reviews:
        audit.log_event("proposed", field_id=r.field_id, proposed_text=r.proposed_text,
                         low_confidence=r.low_confidence)
    app.run(host="127.0.0.1", port=port, debug=False)


@app.route("/")
def index():
    return render_template_string(PAGE, iset=STATE["iset"], reviews=STATE["reviews"])


@app.route("/execute", methods=["POST"])
def execute():
    payload = request.get_json()
    iset = STATE["iset"]
    approved_by = STATE["approved_by"]
    written = 0
    try:
        for item in payload["fields"]:
            field_id, status, text = item["field_id"], item["status"], item["text"]
            if status != "approved":
                audit.log_event("rejected", field_id=field_id)
                continue
            field = iset.get_field(field_id)
            audit.log_event("approved", field_id=field_id, final_text=text, approved_by=approved_by)
            executor.execute_field(field, text, approved=True, approved_by=approved_by)
            written += 1

        # only run post-actions (e.g. save-draft click) if at least one field was written
        if written > 0:
            for pa in iset.post_actions:
                executor.execute_post_action(pa, approved_by=approved_by)

        return jsonify({"ok": True, "written": written})
    except Exception as e:
        audit.log_event("error", error=str(e))
        return jsonify({"ok": False, "error": str(e)}), 500
