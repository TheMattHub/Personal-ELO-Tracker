# Contributing

Thanks for considering a contribution — bug reports, features, and cleanups are all welcome.

## Setup

```bash
scripts/setup_dev.sh               # creates .venv; on Windows, install both requirements files
.venv/bin/python scripts/demo.py   # the app with demo players, on http://127.0.0.1:5000
```

## Running tests

```bash
.venv/bin/python -m pytest -n auto tests   # or: python -m unittest discover -s tests
.venv/bin/ruff check
tests/cloudflare/run.sh                    # the app on the Python that Cloudflare uses
```

Please add or update tests for any behavior change. The tests drive the app through its real
routes, so most features already have a pattern in [tests/](tests/) you can follow.
[CLAUDE.md](CLAUDE.md) explains how the code is laid out.

## Making a change

1. Open an issue first for anything non-trivial (new feature, schema change, UI
   redesign) so we can agree on the approach before you invest time in it. Small fixes
   and typos can go straight to a PR.
2. Keep PRs focused — one logical change per PR is easier to review.
3. Match the existing style: no framework/build step for CSS or JS, no ORM (raw SQL via
   `get_db()`), and translations added to `elo_club/locales/` for any new user-facing string.
4. Make sure the tests and `ruff check` pass before opening the PR.
5. Describe what changed and why in the PR description; screenshots are appreciated for
   UI changes.

## Reporting bugs / requesting features

Use the issue templates. For security vulnerabilities, see [SECURITY.md](SECURITY.md)
instead of opening a public issue.
