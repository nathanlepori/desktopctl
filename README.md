> [!WARNING]
> **This project is AI-generated.**
>
> All of the code, tests, and documentation in this repository were generated
> by an AI language model. It may contain bugs, insecure code, or incorrect
> documentation. Review it and test it against your own desktop environment
> before relying on it. Use at your own risk.

# desktopctl

Override XDG desktop entries with systemd-style drop-ins, without copying and
hand-maintaining the whole `.desktop` file.

`desktopctl edit firefox` opens an editor (like `systemctl edit`). Your changes
are stored as a drop-in, merged with the system file, and the result is
written to `~/.local/share/applications/`, where it takes priority over the
system entry.

Requires Python ≥ 3.9. No third-party dependencies.

## Usage

```
desktopctl edit <id> [--drop-in NAME]   edit a drop-in (default: override.conf)
desktopctl cat <id>                     show the original file and its drop-ins
desktopctl show <id>                    show the merged result
desktopctl revert <id>                  remove drop-ins and the generated entry
desktopctl list                         list entries with drop-ins and their status
desktopctl sync [id...]                 regenerate stale entries (all if no IDs)
```

`<id>` is a desktop file ID (`firefox`, `firefox.desktop`, `kde-foo.desktop`)
or a path to a `.desktop` file.

Run it without installing via `python3 -m desktopctl`, or install with
`pipx install .` / `pip install --user .`.

## Files

| Path | Purpose |
|---|---|
| `$XDG_CONFIG_HOME/desktopctl/<id>.d/*.conf` | drop-ins, applied in filename order |
| `$XDG_DATA_HOME/applications/<id>` | generated file (do not edit) |
| `$XDG_DATA_HOME/desktopctl/originals/` | originals of overridden user entries |

Generated files contain an `X-Desktopctl-Source` key pointing to the original.

### User entries

Entries that already live in `~/.local/share/applications` (your own, or ones
created by applications such as emulators or Steam) can't be shadowed, because
no directory has higher priority. desktopctl moves the original to
`~/.local/share/desktopctl/originals/` (keeping its subdirectory) and writes
the generated file in its place:

```
desktopctl edit 'RPCS3-God of War® III'
```

- If the application rewrites the entry, `desktopctl sync` adopts the new
  version as the original and reapplies the drop-ins.
- If the application deletes the entry, it shows as `orphaned`. It is not
  recreated. `desktopctl revert` cleans up.
- `revert`, or removing the last drop-in, moves the original back.

Desktop file IDs follow the spec: a file in a subdirectory, e.g.
`RPCS3/God of War® III.desktop`, has the ID `RPCS3-God of War® III.desktop`.
If you don't know the exact ID, try part of the name and desktopctl will
suggest matches.

## Drop-in syntax

Drop-ins use normal desktop entry syntax and must start with a group header,
e.g. `[Desktop Entry]`. Merging follows systemd's rules:

- `Key=value` replaces the value. New keys and groups are added.
- List keys (`Actions`, `Categories`, `Implements`, `Keywords`, `MimeType`,
  `NotShowIn`, `OnlyShowIn`) are **appended to**.
- An empty assignment `Key=` resets the key. Follow it with a new assignment
  to replace a list; on its own it removes the key.
- Localized keys (`Name[de]`) are independent keys.

```ini
[Desktop Entry]
Exec=env MOZ_ENABLE_WAYLAND=1 firefox %u
# add a category
Categories=Network;
# replace the keyword list
Keywords=
Keywords=browser;web;
# remove a key
StartupWMClass=
```

## Keeping entries up to date

When a package update changes the original file, the generated copy becomes
stale (`desktopctl list` shows `stale`). Run `desktopctl sync` to regenerate.
If the original was uninstalled (`orphaned`), `sync` removes the generated
file and keeps your drop-ins.

## Tests

```
python3 -m unittest discover -s tests -t .
```

## License

GPL-3.0-only. See [LICENSE](LICENSE).
