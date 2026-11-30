"""Applying drop-ins to a desktop entry, following systemd's rules.

* ``Key=value`` replaces the value of single-value keys.
* For list keys (the plural types in the Desktop Entry spec) ``Key=a;b;``
  appends to the existing list.
* An empty assignment ``Key=`` resets the key. A later assignment starts
  from scratch; if nothing follows, the key is left out entirely.
* Localized variants (``Name[de]``) are independent keys with the same type
  as their base key.
* Groups missing from the original are created.
"""

from __future__ import annotations

import copy
from typing import Iterable, List

from .desktop_entry import DesktopEntry

LIST_KEYS = frozenset(
    {
        "Actions",
        "Categories",
        "Implements",
        "Keywords",
        "MimeType",
        "NotShowIn",
        "OnlyShowIn",
    }
)


def base_key(key: str) -> str:
    return key.split("[", 1)[0]


def is_list_key(key: str) -> bool:
    return base_key(key) in LIST_KEYS


def split_list(value: str) -> List[str]:
    """Split a ``;``-separated list, honouring ``\\;`` escapes."""
    items: List[str] = []
    current: List[str] = []
    escaped = False
    for ch in value:
        if escaped:
            current.append(ch)
            escaped = False
        elif ch == "\\":
            current.append(ch)
            escaped = True
        elif ch == ";":
            items.append("".join(current))
            current = []
        else:
            current.append(ch)
    if current:
        items.append("".join(current))
    return [item for item in items if item]


def join_list(items: Iterable[str]) -> str:
    return "".join(f"{item};" for item in items)


def apply_dropin(entry: DesktopEntry, dropin: DesktopEntry) -> None:
    """Apply ``dropin`` to ``entry`` in place."""
    for dropin_group in dropin.groups:
        target = entry.group(dropin_group.name) or entry.add_group(dropin_group.name)
        for item in dropin_group.entries():
            value = item.value or ""
            if value == "":
                target.set(item.key, None)
                continue
            if not is_list_key(item.key):
                target.set(item.key, value)
                continue
            existing = target.find(item.key)
            items = split_list(value)
            if existing is not None and existing.value is not None:
                items = split_list(existing.value) + items
            target.set(item.key, join_list(items))


def merge(original: DesktopEntry, dropins: Iterable[DesktopEntry]) -> DesktopEntry:
    result = copy.deepcopy(original)
    for dropin in dropins:
        apply_dropin(result, dropin)
    return result
