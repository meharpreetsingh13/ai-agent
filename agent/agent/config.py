"""
Loads and validates instruction-set YAML files.

This is the ONLY place field lists are read from. If a field isn't declared
here, nothing downstream can touch it -- reader, drafter, and executor all
iterate off this parsed structure rather than discovering fields dynamically.
"""
from __future__ import annotations
import yaml
from dataclasses import dataclass, field
from pathlib import Path


class ConfigError(Exception):
    pass


@dataclass
class FieldSpec:
    field_id: str
    label: str
    locator: dict
    required: bool = False
    fill_strategy: str = "llm_extract"
    prompt_hint: str = ""
    max_words: int | None = None
    flags_low_confidence: bool = False


@dataclass
class PostAction:
    action: str
    locator: dict
    condition: str
    note: str = ""


@dataclass
class InstructionSet:
    id: str
    description: str
    trigger: dict
    source: dict
    approval: dict
    fields: list[FieldSpec] = field(default_factory=list)
    post_actions: list[PostAction] = field(default_factory=list)

    def field_ids(self) -> list[str]:
        return [f.field_id for f in self.fields]

    def get_field(self, field_id: str) -> FieldSpec:
        for f in self.fields:
            if f.field_id == field_id:
                return f
        raise ConfigError(f"Field '{field_id}' not declared in instruction set '{self.id}'")


def load_instruction_sets(path: str | Path) -> dict[str, InstructionSet]:
    path = Path(path)
    if not path.exists():
        raise ConfigError(f"Instruction file not found: {path}")

    raw = yaml.safe_load(path.read_text())
    if not raw or "instruction_sets" not in raw:
        raise ConfigError("YAML must contain a top-level 'instruction_sets' list")

    result: dict[str, InstructionSet] = {}
    for entry in raw["instruction_sets"]:
        _validate_entry(entry)
        fields_ = [
            FieldSpec(
                field_id=f["field_id"],
                label=f["label"],
                locator=f["locator"],
                required=f.get("required", False),
                fill_strategy=f.get("fill_strategy", "llm_extract"),
                prompt_hint=f.get("prompt_hint", ""),
                max_words=f.get("max_words"),
                flags_low_confidence=f.get("flags_low_confidence", False),
            )
            for f in entry.get("fields", [])
        ]
        post_actions = [
            PostAction(
                action=p["action"],
                locator=p["locator"],
                condition=p.get("condition", "after_approval"),
                note=p.get("note", ""),
            )
            for p in entry.get("post_actions", [])
        ]
        iset = InstructionSet(
            id=entry["id"],
            description=entry.get("description", ""),
            trigger=entry.get("trigger", {}),
            source=entry.get("source", {}),
            approval=entry.get("approval", {"mode": "full_batch", "require_explicit_click": True}),
            fields=fields_,
            post_actions=post_actions,
        )
        if not iset.approval.get("require_explicit_click", True):
            raise ConfigError(
                f"Instruction set '{iset.id}': require_explicit_click cannot be disabled. "
                "This agent does not support unattended writes."
            )
        result[iset.id] = iset
    return result


def _validate_entry(entry: dict) -> None:
    for required_key in ("id", "fields"):
        if required_key not in entry:
            raise ConfigError(f"Instruction set missing required key: '{required_key}'")
    if not entry["fields"]:
        raise ConfigError(f"Instruction set '{entry['id']}' has no fields declared")
    for f in entry["fields"]:
        for k in ("field_id", "label", "locator"):
            if k not in f:
                raise ConfigError(f"Field in '{entry['id']}' missing required key: '{k}'")
