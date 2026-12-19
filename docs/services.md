# Optional background services

These user services are for **bounded validation work only**. The worker processes queued controls, waits when idle and attempts backups while unpaused and within resource limits. It does not poll for unknown stars or launch discovery. The separate local review dashboard listens on [127.0.0.1:8765](http://127.0.0.1:8765/). Both use the same local data directory. Do not forward that port, particularly on a shared machine.

## Preview first

Use a normal account. Run from a stable local checkout. On macOS, prefer a location such as `~/src/exoseeker`. This development checkout under Documents may be inaccessible to a background agent, even when terminal commands work. [Apple's file access controls](https://support.apple.com/guide/security/secddd1d86a6/web) also cover Desktop, Downloads, iCloud Drive and network volumes. Avoid granting broad disk access. After moving code, rebuild the virtual environment at its final path and regenerate services. Keep existing science data and backups intact.

```sh
uv sync --locked --no-editable --reinstall-package exoseeker
data="$HOME/.local/share/exoseeker/data"
backups="$HOME/.local/share/exoseeker/backups"
.venv/bin/python scripts/service.py worker --root "$data" --backup-dir "$backups"
.venv/bin/python scripts/service.py dashboard --root "$data"
```

Choose the actual data directory holding your existing `state.sqlite` to resume work. The examples above point to a new location unless already in use. Keep the live SQLite database on local storage. Use a separate, reliable backup directory. The same-disk example does not protect against disk failure. Copy verified snapshots to independent storage, monitor free space and review backup accumulation. Automatic retention is pending.

The helper prints the proposed file to stdout and diagnostics to stderr. Native previews run `plutil -lint` or [`systemd-analyze --user verify`](https://www.freedesktop.org/software/systemd/man/258/systemd-analyze.html) on a temporary file. Use `--manager systemd` or `--manager launchd` to preview another OS without native verification. A passing syntax check cannot test privacy permissions, backup mounts, port availability or process startup.

## Install only when ready

Stop any existing worker using this database before activation. Use `.venv/bin/exoseeker stop` for a pair launched with the start command. Use the same shell variables as above. Dashboard installation is optional. The helper refuses to replace existing files. It writes owner-only files with absolute, resolved paths and runs no activation command. **Installing a macOS agent makes it eligible to start at a subsequent login.**

```sh
.venv/bin/python scripts/service.py worker --root "$data" --backup-dir "$backups" --install
.venv/bin/python scripts/service.py dashboard --root "$data" --install
```

The services execute `.venv/bin/exoseeker --root "$data" worker --backup-dir "$backups"` and `.venv/bin/exoseeker --root "$data" dashboard` independently. There is no shell or package installation at runtime. Both request automatic restart, a 60-second throttle or restart delay, and a 180-second stop timeout. Use the manager's stop command for shutdown. Sending a process signal alone can trigger an automatic restart. After interruption, inspect worker status, expired leases and checkpoints.

### macOS launchd

[User agents](https://support.apple.com/guide/terminal/apdc6c1077b-5d5d-4d35-9c19-60f2397b2369/mac) run in the GUI login session. Terminal and browser closure are independent of that session. After reboot the user must sign in. No service runs during sleep or while powered off. See the installed `man launchctl` and `man launchd.plist` for the native lifecycle.

```sh
domain="gui/$(id -u)"
role=worker
label="local.exoseeker.$role"
plist="$HOME/Library/LaunchAgents/$label.plist"
launchctl bootstrap "$domain" "$plist"
launchctl print "$domain/$label"
```

Repeat with `role=dashboard` to activate that service too, recalculating `label` and `plist`. For the currently selected role, stop with `launchctl bootout "$domain/$label"`. To keep it off across subsequent logins, also run `launchctl disable "$domain/$label"`. Re-enable with `launchctl enable "$domain/$label"` before bootstrapping again. If startup fails, inspect the last exit code, macOS background-item settings, access to the resolved paths and the foreground command with the service stopped.

### Linux systemd user manager

The unit path is under [`$XDG_CONFIG_HOME/systemd/user`](https://www.freedesktop.org/software/systemd/man/247/systemd.unit.html), defaulting to `~/.config/systemd/user`. The helper rejects Linux paths containing double quotes, backslashes, percent or dollar signs to avoid ambiguous unit expansion.

```sh
role=worker
unit="exoseeker-$role.service"
systemctl --user daemon-reload
systemctl --user enable --now "$unit"
systemctl --user status "$unit"
journalctl --user -u "$unit" -n 50
loginctl show-user "$(id -un)" -p Linger
```

Repeat with `role=dashboard` if desired. Stop with `systemctl --user stop "$unit"`, start with `systemctl --user start "$unit"`, or disable future starts and stop with `systemctl --user disable --now "$unit"`. With [lingering](https://www.freedesktop.org/software/systemd/man/249/loginctl.html) enabled the user manager can start at boot and survive logout. Otherwise plan for login-dependent operation. The helper does not change this host-wide account setting. Ensure the home directory and backup volume are mounted when the manager starts.

## Operational checks and test scope

Check `"$data/worker.log"` for stage outcomes. With the dashboard running, `curl --fail http://127.0.0.1:8765/api/status` should show a fresh worker state and persisted job counts. To validate lifecycle on a deployment machine, record the state before and after closing the dashboard and terminal, restarting the worker during a control run, and rebooting. Verify the same database, checkpoint reuse and a restorable backup. For upgrades, stop services first and preserve previous definitions outside the manager's search directory before installing revised definitions.

On 2026-12-19 UTC, macOS 26.7.2 previewed both roles and `plutil` accepted both files. Both Linux units rendered and passed local argument and section assertions, including paths with spaces. Five malformed inputs were rejected. A temporary scratch-file test verified 0600 permissions and refusal to overwrite. The first assertion used an unresolved macOS temporary path and passed after comparing canonical paths. Linux native verification, real installation, manager activation, login/logout, reboot and extended unattended service tests remain unverified. No background service was installed or enabled by these checks.
