"""Lightweight physical workspace slots: NA main, EU main and a demo sandbox."""
from __future__ import annotations

import re
from contextvars import ContextVar, Token
from pathlib import Path
from typing import Mapping

VALID_SLOTS: tuple[str, ...] = ("na_main", "eu_main", "sandbox")
DEFAULT_SLOT = "na_main"
SLOT_HEADERS: tuple[str, ...] = ("x-adg-workspace", "x-sage-workspace")

workspace_slot_var: ContextVar[str] = ContextVar("adg_workspace_slot", default=DEFAULT_SLOT)

_SAFE_SLOT = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_ALIASES = {
    "na": "na_main", "na_main": "na_main", "north_america": "na_main", "na_west": "na_main",
    "eu": "eu_main", "eu_main": "eu_main", "europe": "eu_main", "eu_west": "eu_main",
    "sandbox": "sandbox", "demo": "sandbox",
}
_PATH_ALIASES: tuple[tuple[str, str], ...] = (
    ("na", "na_main"), ("eu", "eu_main"), ("sandbox", "sandbox"), ("demo", "sandbox"),
)


def resolve_request_slot(raw_value: str) -> str:
    """Normalize an untrusted workspace header into one of the fixed whitelist slots."""
    cleaned = str(raw_value or "").strip().lower().rstrip("*").strip()
    if not cleaned or ".." in cleaned or "/" in cleaned or "\\" in cleaned or not _SAFE_SLOT.fullmatch(cleaned):
        return DEFAULT_SLOT
    if cleaned in _ALIASES:
        return _ALIASES[cleaned]
    for prefix, slot in _PATH_ALIASES:
        if cleaned.startswith(prefix):
            return slot
    return DEFAULT_SLOT


def resolve_slot_from_headers(headers: Mapping[str, str]) -> str:
    lowered = {str(k).lower(): v for k, v in dict(headers).items()}
    for name in SLOT_HEADERS:
        value = lowered.get(name)
        if value:
            return resolve_request_slot(value)
    return DEFAULT_SLOT


def current_slot() -> str:
    value = workspace_slot_var.get()
    return value if value in VALID_SLOTS else DEFAULT_SLOT


def set_current_slot(slot: str) -> Token[str]:
    return workspace_slot_var.set(resolve_request_slot(slot))


def reset_current_slot(token: Token[str]) -> None:
    workspace_slot_var.reset(token)


def slot_db_path(root_db_path: str, slot: str) -> str:
    normalized = resolve_request_slot(slot)
    if normalized == DEFAULT_SLOT:
        return str(root_db_path)
    root = Path(root_db_path)
    suffix = root.suffix or ".duckdb"
    stem = root.name[:-len(suffix)] if root.suffix else root.name
    return str(root.with_name(f"{stem}__{normalized}{suffix}"))
