"""Command line interface."""

from __future__ import annotations

import argparse
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List, Optional

from . import __version__, paths, state
from .desktop_entry import ParseError, parse
from .paths import ResolveError, Source

BEGIN_MARKER = (
    "### Anything between here and the comment below will become the contents of the drop-in file"
)
DISCARD_MARKER = "### Lines below this comment will be discarded"


class Abort(Exception):
    """Exit with an error message."""


def warn(message: str) -> None:
    print(f"desktopctl: {message}", file=sys.stderr)


# ---------------------------------------------------------------------------
# Helpers


def not_found(desktop_id: str, ctx: state.Context) -> Abort:
    needle = desktop_id[: -len(".desktop")].lower()
    matches = [i for i in ctx.known_ids() if needle in i.lower()][:5]
    hint = "".join(f"\n  {shlex.quote(i)}" for i in matches)
    return Abort(f"no desktop entry {desktop_id} found" + (f"\nDid you mean:{hint}" if hint else ""))


def inspect_existing(arg: str, ctx: state.Context) -> state.Managed:
    """Inspect the entry named by ``arg``; it must have an original."""
    entry = state.inspect(paths.resolve_arg(arg), ctx)
    if entry.source is None:
        raise not_found(entry.id, ctx)
    return entry


def dropin_name(name: Optional[str]) -> str:
    name = name or "override"
    if "/" in name or name.startswith(".") or not name.strip():
        raise Abort(f"invalid drop-in name: {name!r}")
    return name if name.endswith(".conf") else f"{name}.conf"


def editor_command() -> List[str]:
    for var in ("VISUAL", "EDITOR"):
        value = os.environ.get(var, "").strip()
        if value:
            return shlex.split(value)
    for name in ("nano", "vi"):
        if shutil.which(name):
            return [name]
    raise Abort("no editor found; set $VISUAL or $EDITOR")


def commented(text: str) -> List[str]:
    return [f"# {line}" if line else "#" for line in text.splitlines()]


def make_template(dropin: Path, content: str, source: Source, others: List[Path]) -> str:
    lines = [f"### Editing {dropin}", BEGIN_MARKER, ""]
    lines += content.rstrip("\n").splitlines()
    lines += ["", DISCARD_MARKER, "", f"### {source.path}"]
    lines += commented(state.read_text(source.path))
    for other in others:
        lines += ["", f"### {other}"]
        lines += commented(state.read_text(other))
    return "\n".join(lines) + "\n"


def extract(text: str) -> str:
    lines = text.splitlines()
    if BEGIN_MARKER in lines:
        lines = lines[lines.index(BEGIN_MARKER) + 1 :]
    if DISCARD_MARKER in lines:
        lines = lines[: lines.index(DISCARD_MARKER)]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines) + "\n" if lines else ""


def run_editor(template: str, desktop_id: str) -> str:
    fd, tmp = tempfile.mkstemp(prefix=f"{desktop_id[: -len('.desktop')]}.", suffix=".desktop")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", errors="surrogateescape") as f:
            f.write(template)
        result = subprocess.run([*editor_command(), tmp], check=False)
        if result.returncode != 0:
            raise Abort(f"editor exited with status {result.returncode}, aborting")
        return Path(tmp).read_text(encoding="utf-8", errors="surrogateescape")
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass


def ask_retry() -> bool:
    if not sys.stdin.isatty():
        return False
    try:
        answer = input("Edit again? [Y/n] ").strip().lower()
    except EOFError:
        return False
    return answer in ("", "y", "yes")


def sync_one(desktop_id: str, ctx: state.Context) -> Optional[str]:
    return state.sync(state.inspect(desktop_id, ctx))


# ---------------------------------------------------------------------------
# Commands


def cmd_edit(args: argparse.Namespace) -> int:
    ctx = state.Context()
    entry = inspect_existing(args.id, ctx)
    desktop_id, source = entry.id, entry.source
    assert source is not None

    dropin = paths.dropin_dir(desktop_id) / dropin_name(args.drop_in)
    current = state.read_text(dropin) if dropin.exists() else None
    others = [p for p in paths.dropin_files(desktop_id) if p != dropin]

    content = current if current is not None else "[Desktop Entry]\n"
    while True:
        edited = extract(run_editor(make_template(dropin, content, source, others), desktop_id))
        try:
            parsed = parse(edited, strict=True, filename=str(dropin))
            break
        except ParseError as e:
            warn(str(e))
            if not ask_retry():
                raise Abort("drop-in not saved")
            content = edited

    if not parsed.has_entries():
        if current is not None:
            dropin.unlink()
            _rmdir_if_empty(dropin.parent)
            print(f"Removed {dropin}")
        else:
            print("No changes.")
    elif edited != current:
        state.write_atomic(dropin, edited)
        print(f"Saved {dropin}")

    action = sync_one(desktop_id, state.Context())
    if action:
        print(f"{entry.target}: {action}")
        state.refresh_desktop_database()
    return 0


def cmd_cat(args: argparse.Namespace) -> int:
    ctx = state.Context()
    entry = state.inspect(paths.resolve_arg(args.id), ctx)
    if entry.source is None and not entry.dropins:
        raise not_found(entry.id, ctx)

    blocks = []
    if entry.source is not None:
        blocks.append(f"# {entry.source.path}\n{state.read_text(entry.source.path)}")
    else:
        blocks.append(f"# {entry.id}: original desktop file not found\n")
    for path in entry.dropins:
        blocks.append(f"# {path}\n{state.read_text(path)}")
    sys.stdout.write("\n".join(b if b.endswith("\n") else b + "\n" for b in blocks))
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    entry = inspect_existing(args.id, state.Context())
    assert entry.source is not None
    if entry.status == state.INVALID:
        raise Abort(entry.error or "invalid drop-in")
    sys.stdout.write(entry.expected or state.read_text(entry.source.path))
    return 0


def cmd_revert(args: argparse.Namespace) -> int:
    entry = state.inspect(paths.resolve_arg(args.id), state.Context())
    actions = state.revert(entry)
    if not actions:
        print(f"{entry.id} has no drop-ins.")
        return 0
    print("\n".join(actions))
    state.refresh_desktop_database()
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    ctx = state.Context()
    rows = []
    for desktop_id in ctx.managed_ids():
        entry = state.inspect(desktop_id, ctx)
        rows.append((desktop_id, entry.status, str(len(entry.dropins))))
    if not rows:
        print("No desktop entries with drop-ins.")
        return 0
    header = ("ID", "STATUS", "DROP-INS")
    widths = [max(len(r[i]) for r in [header, *rows]) for i in range(2)]
    for row in [header, *rows]:
        print(f"{row[0]:<{widths[0]}}  {row[1]:<{widths[1]}}  {row[2]}")
    return 0


def cmd_sync(args: argparse.Namespace) -> int:
    ctx = state.Context()
    ids = [paths.resolve_arg(a) for a in args.ids] if args.ids else ctx.managed_ids()
    failed = changed = False
    for desktop_id in ids:
        try:
            action = sync_one(desktop_id, ctx)
        except state.DesktopctlError as e:
            warn(f"{desktop_id}: {e}")
            failed = True
            continue
        if action:
            print(f"{desktop_id}: {action}")
            changed = True
    if changed:
        state.refresh_desktop_database()
    return 1 if failed else 0


def _rmdir_if_empty(directory: Path) -> None:
    try:
        directory.rmdir()
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Entry point


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="desktopctl",
        description="Override XDG desktop entries with systemd-style drop-ins.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")
    sub.required = True

    p = sub.add_parser("edit", help="edit a drop-in and regenerate the user entry")
    p.add_argument("id", help="desktop file ID (firefox, firefox.desktop) or path")
    p.add_argument("--drop-in", metavar="NAME", help="drop-in file name (default: override)")
    p.set_defaults(func=cmd_edit)

    p = sub.add_parser("cat", help="show the original file and its drop-ins")
    p.add_argument("id")
    p.set_defaults(func=cmd_cat)

    p = sub.add_parser("show", help="show the merged result")
    p.add_argument("id")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("revert", help="remove drop-ins and the generated entry")
    p.add_argument("id")
    p.set_defaults(func=cmd_revert)

    p = sub.add_parser("list", help="list entries with drop-ins and their status")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("sync", help="regenerate stale entries (all if no IDs given)")
    p.add_argument("ids", nargs="*", metavar="id")
    p.set_defaults(func=cmd_sync)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (Abort, ResolveError, state.DesktopctlError) as e:
        warn(str(e))
        return 1
    except OSError as e:
        warn(f"{e.filename or ''}: {e.strerror or e}".lstrip(": "))
        return 1
    except KeyboardInterrupt:
        return 130
