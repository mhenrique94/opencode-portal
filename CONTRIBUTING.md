# Contributing to Portal

**English** | [Português (pt-BR)](CONTRIBUTING.pt-BR.md)

Thank you for your interest in contributing! Issues and pull requests are welcome.

## Scope

- **Bugs and suggestions:** open an issue using the templates in `.github/ISSUE_TEMPLATE/`
  — English ([`bug_report.md`](.github/ISSUE_TEMPLATE/bug_report.md),
  [`feature_request.md`](.github/ISSUE_TEMPLATE/feature_request.md)) or pt-BR
  ([`bug_report.pt-BR.md`](.github/ISSUE_TEMPLATE/bug_report.pt-BR.md),
  [`feature_request.pt-BR.md`](.github/ISSUE_TEMPLATE/feature_request.pt-BR.md)).
- **Large changes** (new commands, host contract changes, broad refactors): open an issue
  first to align on the design and avoid rework.
- **Small fixes and documentation:** feel free to go straight to the pull request.

## Requirements

- Python 3.10+ and git.
- No external dependencies: the project uses only the standard library.
- Linux client; OpenCode host on Linux or Windows.
- Testing does not require installing the symlinks described in [README.md](README.md).

## Running the tests

```bash
# compiles the script and tests
python3 -m compileall bin/oc-portal tests

# full suite (410 tests; ~2.5 min locally)
python3 -m unittest discover -s tests

# a single file (example)
python3 -m unittest discover -s tests -p 'test_queue.py' -v
```

CI (`.github/workflows/tests.yml`) runs `python3 -m compileall bin/oc-portal` and the full
suite on Ubuntu with Python 3.10 on `push` to `main` and on `pull_request`.

## Project standards

- `bin/oc-portal` is a single Python script with no runtime dependencies; keep Python 3.10
  compatibility and do not add external libraries.
- Behavior changes require a regression test in `tests/` and an update to `README.md` and
  `README.pt-BR.md`; when the change affects agent usage, also update
  `skills/portal/SKILL.md` and/or `commands/portal.md`.
- **Language:** documentation is canonical in English; when a pt-BR mirror exists, changes
  update both files in the pair. Issues, pull requests, and commit messages may be written
  in English or pt-BR; existing pt-BR history is not rewritten. Behavior changes update
  `README.md` and `README.pt-BR.md` and, when applicable, `skills/portal/SKILL.md` and
  `commands/portal.md`. Code and identifiers follow the existing pattern.
- Preserve the project's security rule: the token never appears in output, logs, `argv`,
  JSON, or error messages.

## Secrets and privacy

- **Never** commit tokens, real pairing links, `.env` files, credentials, or logs with an
  `Authorization` header.
- Use obvious dummy values in examples, tests, and fixtures.
- Do not read or print local token files (for example,
  `~/.local/share/opencode/remote/*.token`).
- Vulnerabilities must be reported privately, per [SECURITY.md](SECURITY.md); do not open
  a public issue with sensitive details.

## Branch and commit workflow

1. Update local `main` (`git switch main && git pull`).
2. Create a branch from it with a descriptive prefix (`feat/`, `fix/`, `docs/`, `test/`,
   `refactor/`, `ci/`).
3. Make small, focused commits, with messages in English or pt-BR.
4. Never push directly to `main`.
5. Before the PR, run `git diff --check`, `python3 -m compileall bin/oc-portal tests`, and
   the test suite.

## Pull request

Open the PR against `main` following the template in
[`.github/PULL_REQUEST_TEMPLATE.md`](.github/PULL_REQUEST_TEMPLATE.md) (pt-BR:
[`.github/PULL_REQUEST_TEMPLATE/pull_request_template.pt-BR.md`](.github/PULL_REQUEST_TEMPLATE/pull_request_template.pt-BR.md),
selected with `?template=pull_request_template.pt-BR.md`).
Include:

- a summary of what changed and the motivation (related issue, if any);
- how it was tested (`compileall`, full suite, and/or targeted test);
- the completed template checklist, including confirmation that there are no secrets.

CI must be green before merge.

## License

By contributing, you agree that your contributions will be licensed under the
[MIT](LICENSE), the same license as the project.
