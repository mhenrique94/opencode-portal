## Summary

Describe what changed and how to review.

## Motivation

Related issue (`Closes #...`) or context for the change.

## How it was tested

- [ ] `python3 -m compileall bin/oc-portal tests`
- [ ] `python3 -m unittest discover -s tests`
- [ ] Targeted test (specify file/command):

## Checklist

- [ ] No tokens, pairing links, `.env`, or logs with `Authorization` in the diff.
- [ ] Updated both `README.md` and `README.pt-BR.md` if behavior or usage changed.
- [ ] `skills/portal/SKILL.md` and/or `commands/portal.md` updated if applicable.
- [ ] `git diff --check` has no errors.
- [ ] CI is green.
