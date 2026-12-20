# Security policy

## Report a vulnerability privately

Keep technical details out of issues, discussions and pull requests.
Even a private repository can have many readers.

1. If GitHub offers **Report a vulnerability** in the repository's Security
   tab, follow [GitHub's private reporting instructions](https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/report-privately).
2. Otherwise, [request a private contact](https://github.com/seedon198/exoseeker/issues/new?title=Request+for+a+private+security+contact&body=How+can+I+reach+a+maintainer+privately+about+security%3F)
   in a blank issue. Ask only **“How can I reach a maintainer privately about security?”**
   Leave out the affected component, reproduction steps and attachments.
   Wait for a maintainer to arrange a private channel.
3. In that channel, share the commit or release, platform, affected component,
   expected protection, observed impact and minimal steps using disposable
   data. Include any safe workaround you verified.

Keep credentials, private notes, raw logs, databases, recovery kits and
research exports off GitHub. Redact account names and local paths. If a
credential was exposed, revoke or rotate it through its provider.

## Scope and precautions

ExoSeeker is a local TESS validation system. Relevant risks include exposure
of the review journal, unintended changes to jobs, access to files outside
the data directory and undetected modification of scientific evidence.
Report ordinary measurement discrepancies through the
[issue chooser](https://github.com/seedon198/exoseeker/issues/new/choose).

- **Dashboard** — Keep it on loopback under a trusted local account. Anyone
  who can access the service can read private reviews. Avoid public tunnels
  and port forwarding.
- **Recovery** — Restore only trusted snapshots into a fresh directory.
  A checksum can detect an accidental change without proving who created
  the archive. Follow the [recovery guide](docs/recovery.md).
- **Dependencies** — The historical research lock retains known packaging
  advisories. Review the [recorded findings](docs/advisories.md) and
  [isolated runtime procedure](docs/installation.md#isolated-operations-environment)
  before installation or upgrades. Preserve the original environment for replay.

Include the exact Git revision if possible. Different research snapshots
can share a package version. There is no published backport schedule.
