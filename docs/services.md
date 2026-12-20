# Background services

## Development Mac deployment

**Stopped on 2026-12-20 at 04:21 UTC.** Both services were unloaded
using the CLI. The two user LaunchAgent definitions remain installed.
They can load again at a later GUI login. Check the manager before
assuming a service is running.

Two macOS user LaunchAgents were installed and loaded at 18:18 UTC on
2026-12-19. The worker handles **bounded TESS validation** and supervises
the [offline calibration](calibration.md). The [dashboard](http://127.0.0.1:8766/)
runs separately on IPv4 loopback. Both resolve this checkout's `data/`
directory. The worker stores snapshots in `backups/` on the same Mac.
Keep an independent copy on another volume. No survey is enabled.

From the checkout, check these services without launching anything.

```sh
domain="gui/$(id -u)"
launchctl print "$domain/local.exoseeker.worker"
launchctl print "$domain/local.exoseeker.dashboard"
.venv/bin/exoseeker status
.venv/bin/exoseeker soak
```

For a deliberate graceful stop, run `.venv/bin/exoseeker stop`. Wait for
the worker to release its lock before upgrading. To load the installed
pair again, use the exact dashboard port and backup destination.

```sh
.venv/bin/exoseeker start --port 8766 --backup-dir "$PWD/backups"
```

The [CLI](../src/exoseeker/login.py) recognizes matching, owner-controlled
definitions for both roles under `~/Library/LaunchAgents/`. It checks the
executable, store path, labels and supported arguments. A single matching
definition requires explicit `launchctl` management. A matching pair uses
`bootstrap` or `bootout`. Start checks the worker PID and fresh heartbeat
and waits for a dashboard listener. Start does not change installed options.
Stop unloads both jobs for this session. The definitions remain eligible
at a later login. For a persistent pause of processing, see [operations](operations.md).

[User LaunchAgents](https://support.apple.com/guide/terminal/apdc6c1077b-5d5d-4d35-9c19-60f2397b2369/mac)
belong to the GUI login session. After reboot the user must sign in.
Terminal and browser closure leave the services running. Sleep suspends
work. Shutdown stops it. Consult `man launchctl` and `man launchd.plist`
for native lifecycle details. For a deliberate stop use the manager or the
matching CLI. A bare process signal may cause automatic restart.

## Provision a new machine

Skip this procedure on an already installed system. Start with the
[locked installation](installation.md) or [restore a snapshot](recovery.md).
Choose a stable checkout, a normal account and a local SQLite store.
On macOS, prefer a path such as `~/src/exoseeker`. This Mac's checkout
under Documents worked during the measured session. [Apple's file access
controls](https://support.apple.com/guide/security/secddd1d86a6/web) may
limit background access to Documents, Desktop, Downloads, iCloud Drive or
network volumes. Avoid granting broad disk access. Resolve permissions and
mounts before deployment.

The following previews reproduce this deployment's choices. Set `data`
to the actual directory holding the restored `state.sqlite` if different.
Choose a reliable backup volume outside the store. Omit `--calibration`
for a worker without the synthetic experiment. The experiment requires
the exact trusted code, three verified FITS objects and a dedicated
`results/calibration/` under the checkout. Never share that directory
between unrelated stores.

```sh
data="$PWD/data"
backups="$PWD/backups"
.venv/bin/python scripts/service.py worker --root "$data" --backup-dir "$backups" --calibration
.venv/bin/python scripts/service.py dashboard --root "$data" --port 8766
```

The [helper](../scripts/service.py) prints definitions to stdout and
diagnostics to stderr. Native previews run `plutil -lint` or
[`systemd-analyze --user verify`](https://www.freedesktop.org/software/systemd/man/258/systemd-analyze.html)
on temporary files. Use `--manager systemd` or `--manager launchd` for a
cross-platform preview without native verification. Successful rendering
alone says nothing about mounted volumes or actual service access.

Stop foreground workers or detached sessions before activation. To install,
repeat the chosen preview commands with `--install` appended. The helper
creates owner-only definitions and refuses to replace existing files.
It never runs activation commands. Installation on macOS makes a job
eligible to load at a subsequent login. After installing both roles, use
the matching `start` command above with the chosen port, backup directory
and store. Use `--root "$data"` before `start` when selecting another store.

Both managers execute the installed console program directly, with absolute
paths and the checkout as working directory. The helper translates
`--calibration` into `worker --calibration-project <absolute checkout>`.
Both roles request automatic restart, a 60-second throttle or restart
delay and a 180-second stop timeout. After a path change rebuild the
environment in its new location. Preserve previous definitions outside
the manager's search path before installing replacements.

### Native macOS control of one role

```sh
domain="gui/$(id -u)"
role=worker
label="local.exoseeker.$role"
plist="$HOME/Library/LaunchAgents/$label.plist"
launchctl bootstrap "$domain" "$plist"
launchctl print "$domain/$label"
```

Use `role=dashboard` and recompute the label and path for the other
service. Run `launchctl bootout "$domain/$label"` to unload the selected
role. To keep it off at future logins, also use `launchctl disable
"$domain/$label"`. Re-enable with `launchctl enable "$domain/$label"`
before bootstrapping. If startup fails, inspect the last exit code, privacy
settings, port availability, resolved paths and foreground command with
the service stopped.

### Linux systemd user manager

Use systemctl for installed Linux units. The ExoSeeker CLI's detached
launcher does not manage systemd. The helper writes under
[`$XDG_CONFIG_HOME/systemd/user`](https://www.freedesktop.org/software/systemd/man/247/systemd.unit.html),
defaulting to `~/.config/systemd/user`. It rejects Linux paths containing
double quotes, backslashes, percent or dollar signs to avoid ambiguous
unit expansion.

```sh
role=worker
unit="exoseeker-$role.service"
systemctl --user daemon-reload
systemctl --user enable --now "$unit"
systemctl --user status "$unit"
journalctl --user -u "$unit" -n 50
loginctl show-user "$(id -un)" -p Linger
```

Repeat with `role=dashboard` if installed. Use `systemctl --user stop
"$unit"` or `systemctl --user start "$unit"` for a single role, or
`systemctl --user disable --now "$unit"` to disable future starts and stop
it now. With [lingering](https://www.freedesktop.org/software/systemd/man/249/loginctl.html)
enabled the user manager can start at boot and survive logout. Otherwise
plan for login-dependent operation. The helper leaves this host-wide
account setting unchanged.

## Verification scope

On macOS 26.7.2 both definitions passed syntax checks. Two repeated
starts reused the running PIDs. A separate temporary launchd worker
restarted after SIGTERM. Both installed jobs were observed running via
`launchctl print` during the same login. Linux units passed rendering and
argument checks including paths with spaces. A scratch installation
test verified mode 0600 and rejection of existing files. A path assertion
initially used an unresolved temporary path and passed after comparing
canonical paths. Native Linux activation, macOS logout/login, reboot,
physical power loss and multi-day stability remain unverified.
See the [acceptance record](implementation_status.md).
