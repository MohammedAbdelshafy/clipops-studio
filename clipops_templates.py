"""Project templates (enhancement 7): per-client style as validated JSON."""
from __future__ import annotations

import json
from pathlib import Path
import re

FIELDS = {"name", "hook_style", "caption_style", "font", "accent", "text",
          "background", "logo", "preset", "profile"}
_HEX = re.compile(r"#[0-9A-Fa-f]{6}$")
_SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,63}$")


def validate_template(data):
    if not isinstance(data, dict):
        raise ValueError("template must be a JSON object")
    unknown = set(data) - FIELDS
    if unknown:
        raise ValueError(f"unknown template fields: {sorted(unknown)}")
    if not _SAFE_NAME.match(str(data.get("name", ""))):
        raise ValueError("template name must be 1-64 safe characters")
    for key in ("accent", "text", "background"):
        if key in data and not _HEX.match(str(data[key])):
            raise ValueError(f"{key} must be #RRGGBB")
    if data.get("profile") not in (None, "final", "preview"):
        raise ValueError("profile must be final or preview")
    if "preset" in data:
        from clipops_presets import get_preset
        get_preset(data["preset"])  # raises on unknown preset
    return dict(data)


def save_template(directory, data):
    data = validate_template(data)
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (data["name"].strip().replace(" ", "-").lower() + ".json")
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def load_template(path):
    return validate_template(json.loads(Path(path).read_text(encoding="utf-8")))


def list_templates(directory):
    directory = Path(directory)
    if not directory.is_dir():
        return []
    out = []
    for path in sorted(directory.glob("*.json")):
        try:
            out.append(load_template(path))
        except (ValueError, json.JSONDecodeError):
            continue  # skip corrupt templates, never crash the list
    return out
