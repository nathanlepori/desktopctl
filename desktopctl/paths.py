"""XDG base directories and desktop file ID resolution."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List

APP_NAME = "desktopctl"


class ResolveError(Exception):
    pass


@dataclass(frozen=True)
class Source:
    """An original desktop file found in ``$XDG_DATA_DIRS``."""

    id: str
    path: Path
    rel: Path  # path relative to its applications/ directory
    user: bool = False  # lives in $XDG_DATA_HOME/applications (or the stash)


def _env_dir(var: str, default: Path) -> Path:
    value = os.environ.get(var, "")
    # The spec says relative paths are invalid and must be ignored.
    return Path(value) if value and os.path.isabs(value) else default


def data_home() -> Path:
    return _env_dir("XDG_DATA_HOME", Path.home() / ".local" / "share")


def config_home() -> Path:
    return _env_dir("XDG_CONFIG_HOME", Path.home() / ".config")


def data_dirs() -> List[Path]:
    """``$XDG_DATA_DIRS`` without ``$XDG_DATA_HOME`` (where we write)."""
    raw = os.environ.get("XDG_DATA_DIRS", "") or "/usr/local/share:/usr/share"
    home = os.path.normpath(data_home())
    result: List[Path] = []
    seen = {home}
    for item in raw.split(":"):
        if not item or not os.path.isabs(item):
            continue
        norm = os.path.normpath(item)
        if norm not in seen:
            seen.add(norm)
            result.append(Path(norm))
    return result


def user_applications_dir() -> Path:
    return data_home() / "applications"


def stash_dir() -> Path:
    """Where the originals of overridden user entries are kept."""
    return data_home() / APP_NAME / "originals"


def dropin_root() -> Path:
    return config_home() / APP_NAME


def dropin_dir(desktop_id: str) -> Path:
    return dropin_root() / f"{desktop_id}.d"


def dropin_files(desktop_id: str) -> List[Path]:
    directory = dropin_dir(desktop_id)
    if not directory.is_dir():
        return []
    return sorted(
        (p for p in directory.iterdir() if p.suffix == ".conf" and p.is_file()),
        key=lambda p: p.name,
    )


def dropin_ids() -> List[str]:
    root = dropin_root()
    if not root.is_dir():
        return []
    return sorted(
        p.name[: -len(".d")]
        for p in root.iterdir()
        if p.is_dir() and p.name.endswith(".desktop.d")
    )


def scan_applications(apps_dir: Path) -> Dict[str, Path]:
    """Map desktop file IDs to paths for one applications/ directory."""
    result: Dict[str, Path] = {}
    if not apps_dir.is_dir():
        return result
    for root, dirs, files in os.walk(apps_dir):
        dirs.sort()
        for name in sorted(files):
            if not name.endswith(".desktop"):
                continue
            path = Path(root) / name
            desktop_id = "-".join(path.relative_to(apps_dir).parts)
            result.setdefault(desktop_id, path)
    return result


def all_sources() -> Dict[str, Source]:
    """All system desktop files by ID; earlier data dirs take precedence."""
    result: Dict[str, Source] = {}
    for directory in data_dirs():
        apps = directory / "applications"
        for desktop_id, path in scan_applications(apps).items():
            if desktop_id not in result:
                result[desktop_id] = Source(desktop_id, path, path.relative_to(apps))
    return result


def user_entries() -> Dict[str, Path]:
    return scan_applications(user_applications_dir())


def resolve_arg(arg: str) -> str:
    """Turn ``firefox``, ``firefox.desktop`` or a path into a desktop file ID."""
    if os.sep not in arg:
        return arg if arg.endswith(".desktop") else f"{arg}.desktop"

    path = Path(arg).expanduser().absolute()
    if path.suffix != ".desktop":
        raise ResolveError(f"{arg}: not a .desktop file")
    for directory in [data_home(), *data_dirs()]:
        apps = directory / "applications"
        try:
            rel = path.relative_to(apps)
        except ValueError:
            continue
        return "-".join(rel.parts)
    raise ResolveError(f"{arg}: not inside an applications directory in $XDG_DATA_DIRS")
