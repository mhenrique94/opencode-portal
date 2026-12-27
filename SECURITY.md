# Security Policy

**English** | [Português (pt-BR)](SECURITY.pt-BR.md)

## Supported versions

Security fixes are applied to the `0.1.x` line (the project's current version).

## How to report a vulnerability

Use GitHub Private Vulnerability Reporting: with the repository public, go to
**Security → Report a vulnerability** (GitHub Security Advisories). The channel becomes
available after the repository is published and Private Vulnerability Reporting is
enabled; meanwhile, if you need to report something, open an issue **without sensitive
details** asking for a private channel.

Do not open a public issue with details of an exploitable vulnerability.

### What never to include

- Pairing token or host access token.
- Pairing link (including the QR code text) or `Authorization` header.
- Contents of token files (`~/.local/share/opencode/remote/<alias>.token`) or `.env`.

If a credential leaks, consider it compromised and rotate it as soon as possible:
`oc-portal pair <alias> --url <url>` receives the new token over `stdin` (never in an
argument or URL), and after confirming that `/api/info` responds 200, remove the old
file.

### What to include in the report

- `oc-portal` version (`oc-portal --version`).
- OpenCode version on the host (when relevant to the problem).
- Client and host operating systems.
- Steps to reproduce, expected behavior, and impact.
- **Redacted** logs, without tokens, pairing links, or authentication headers.

## Response expectation

Support is best-effort, with no guaranteed timeline. Thank you for reporting privately
and helping keep Portal secure.
