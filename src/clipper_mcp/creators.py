"""Creator allowlist: who you clip, whether you have permission, and how to frame/credit them."""
from __future__ import annotations

from typing import Any

import yaml

from .workspace import creators_file

PERMISSION_LEVELS = {
    "clipping_program": "Creator runs a clipping/rewards program — clipping is invited (follow its rules).",
    "permission": "Creator (or their team) gave you permission.",
    "public_ok": "Creator has publicly said clipping their content is fine.",
    "unknown": "No known permission — higher risk of claims/strikes. Consider asking first.",
    "denied": "Creator asked not to be clipped. Do not post.",
}

DEFAULTS: dict[str, Any] = {
    "platforms": {},
    "permission_status": "unknown",
    "permission_source": "",
    "credit": "",
    "layout": "blur-pad",
    "facecam_box": None,
    "gameplay_box": None,
    "notes": "",
}


def _load() -> dict:
    data = yaml.safe_load(creators_file().read_text(encoding="utf-8")) or {}
    data.setdefault("creators", [])
    return data


def _save(data: dict) -> None:
    creators_file().write_text(
        yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )


def list_creators() -> list[dict]:
    return [{**DEFAULTS, **c} for c in _load()["creators"]]


def _norm(s: str | None) -> str:
    return (s or "").lower().lstrip("@").replace(" ", "")


def find_creator(name_or_channel: str | None, platform: str | None = None) -> dict | None:
    """Match by handle, any platform handle, or display name (case-insensitive)."""
    key = _norm(name_or_channel)
    if not key:
        return None
    for c in list_creators():
        candidates = [c.get("handle")] + list((c.get("platforms") or {}).values()) + list(
            c.get("aliases") or []
        )
        if platform and (c.get("platforms") or {}).get(platform):
            candidates.insert(0, c["platforms"][platform])
        if any(_norm(x) == key for x in candidates if x):
            return c
    return None


def upsert_creator(handle: str, **fields: Any) -> dict:
    data = _load()
    status = fields.get("permission_status")
    if status is not None and status not in PERMISSION_LEVELS:
        raise ValueError(f"permission_status must be one of {sorted(PERMISSION_LEVELS)}")
    for c in data["creators"]:
        if _norm(c.get("handle")) == _norm(handle):
            for k, v in fields.items():
                if v is None:
                    continue
                if k == "platforms" and isinstance(v, dict):
                    c.setdefault("platforms", {}).update(v)
                else:
                    c[k] = v
            _save(data)
            return {**DEFAULTS, **c}
    new = {"handle": handle, **{k: v for k, v in fields.items() if v is not None}}
    data["creators"].append(new)
    _save(data)
    return {**DEFAULTS, **new}


def permission_report(channel: str | None, platform: str | None) -> dict:
    c = find_creator(channel, platform)
    if not c:
        return {
            "in_allowlist": False,
            "permission_status": "unknown",
            "advice": PERMISSION_LEVELS["unknown"]
            + " Add them with creators_upsert once you know their stance.",
        }
    status = c.get("permission_status", "unknown")
    return {
        "in_allowlist": True,
        "handle": c["handle"],
        "permission_status": status,
        "advice": PERMISSION_LEVELS.get(status, ""),
        "credit": c.get("credit") or f"@{c['handle']}",
        "layout": c.get("layout"),
    }
