"""Line-preserving parser and serializer for XDG desktop entry files.

``configparser`` is deliberately not used: it lowercases keys, treats ``;``
as a comment character and drops comments and formatting. This parser keeps
every line of the original file so that untouched parts are written back
byte-for-byte.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional, Union

KEY_RE = re.compile(r"^[A-Za-z0-9-]+(\[[^\[\]=\s]+\])?$")
GROUP_RE = re.compile(r"^\[([^\[\]\x00-\x1f\x7f]+)\]$")


class ParseError(ValueError):
    def __init__(self, message: str, lineno: int, filename: Optional[str] = None):
        super().__init__(message)
        self.message = message
        self.lineno = lineno
        self.filename = filename

    def __str__(self) -> str:
        return f"{self.filename or '<input>'}:{self.lineno}: {self.message}"


@dataclass
class Entry:
    """A ``Key=value`` line.

    ``raw`` holds the original text while the entry is unmodified, so it can
    be written back unchanged. ``value`` is ``None`` when the key has been
    reset by an empty assignment and should not be written at all.
    """

    key: str
    value: Optional[str]
    raw: Optional[str] = None

    def render(self) -> Optional[str]:
        if self.value is None:
            return None
        if self.raw is not None:
            return self.raw
        return f"{self.key}={self.value}"


# Comments, blank lines and (in lenient mode) unparseable lines are kept as
# plain strings.
Line = Union[str, Entry]


@dataclass
class Group:
    name: str
    header: str
    lines: List[Line] = field(default_factory=list)

    def entries(self) -> List[Entry]:
        return [line for line in self.lines if isinstance(line, Entry)]

    def find(self, key: str) -> Optional[Entry]:
        for line in self.lines:
            if isinstance(line, Entry) and line.key == key:
                return line
        return None

    def set(self, key: str, value: Optional[str]) -> Entry:
        """Set ``key`` in place, or add it after the group's last entry."""
        entry = self.find(key)
        if entry is not None:
            entry.value = value
            entry.raw = None
            return entry
        entry = Entry(key, value)
        index = 0
        for i, line in enumerate(self.lines):
            if isinstance(line, Entry):
                index = i + 1
        self.lines.insert(index, entry)
        return entry


@dataclass
class DesktopEntry:
    preamble: List[str] = field(default_factory=list)
    groups: List[Group] = field(default_factory=list)

    def group(self, name: str) -> Optional[Group]:
        for group in self.groups:
            if group.name == name:
                return group
        return None

    def add_group(self, name: str) -> Group:
        # Keep a blank line between groups for readability.
        if self.groups:
            last = self.groups[-1]
            if not (last.lines and last.lines[-1] == ""):
                last.lines.append("")
        elif self.preamble and self.preamble[-1] != "":
            self.preamble.append("")
        group = Group(name, f"[{name}]")
        self.groups.append(group)
        return group

    def has_entries(self) -> bool:
        return any(group.entries() for group in self.groups)

    def render(self) -> str:
        out: List[str] = list(self.preamble)
        for group in self.groups:
            out.append(group.header)
            for line in group.lines:
                text = line.render() if isinstance(line, Entry) else line
                if text is not None:
                    out.append(text)
        return "\n".join(out) + "\n" if out else ""


def parse(text: str, strict: bool = False, filename: Optional[str] = None) -> DesktopEntry:
    """Parse desktop entry text.

    In lenient mode (used for system files we don't own) lines that don't
    parse are preserved as-is. In strict mode (used for drop-ins) they raise
    ``ParseError``.
    """
    result = DesktopEntry()
    current: Optional[Group] = None

    def keep(line: str) -> None:
        (current.lines if current is not None else result.preamble).append(line)

    def fail(message: str, lineno: int) -> None:
        raise ParseError(message, lineno, filename)

    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()

        if not stripped or stripped.startswith("#"):
            keep(line)
            continue

        if stripped.startswith("["):
            match = GROUP_RE.match(stripped)
            if match:
                current = Group(match.group(1), line)
                result.groups.append(current)
            elif strict:
                fail(f"invalid group header: {stripped}", lineno)
            else:
                keep(line)
            continue

        if "=" in line:
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.lstrip(" ")
            if not KEY_RE.match(key):
                if strict:
                    fail(f"invalid key: {key!r}", lineno)
                keep(line)
            elif current is None:
                if strict:
                    fail("key before the first group header (add e.g. [Desktop Entry])", lineno)
                keep(line)
            else:
                current.lines.append(Entry(key, value, raw=line))
            continue

        if strict:
            fail(f"expected 'Key=value', group header or comment: {stripped}", lineno)
        keep(line)

    return result
