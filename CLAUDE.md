# Lunchbreak ELO

A game-like ELO tracker for friends, colleagues or any group. Keep the tone funny and
light. Flask, SQLite, Jinja, plain CSS and JavaScript: no build step, no ORM.

## Commands

```bash
scripts/setup_dev.sh                       # create or update .venv
.venv/bin/python scripts/demo.py           # app with demo players on port 5000, prints logins
.venv/bin/python -m pytest -n auto tests   # about 10 seconds
.venv/bin/ruff check
tests/cloudflare/run.sh                    # the app on the Python that Cloudflare uses
```

## Where things are

- `elo_club/routes/<area>.py`: one file per area. Views only read the request, call a
  service and render. Endpoint names are the function names, without a prefix.
- `elo_club/services/<area>.py`: the rules and queries behind an area.
- `elo_club/elo.py`: rating maths. Every change replays the group's matches and writes only
  the rows that differ.
- `elo_club/schema.py`: all tables. For a new column, change `SCHEMA_SQL` and add it to
  `ADDED_COLUMNS`; for a new table with user data, also add it to `TRACKED_TABLES`, or
  exports will miss it.
- `elo_club/storage.py`: the two databases, a SQLite file and a Cloudflare Durable Object.
- `elo_club/access.py`, `security.py`, `invites.py`: who may do what.
- `elo_club/services/play.py`, `static/play/`: the in-app board. The server checks every move and
  clock. Hosted, `cloudflare/front/src/live-game.js` pushes changes. Elsewhere the page polls.
- The rules exist twice, and must agree: `chess_rules.py` with `chess_variants.py` on the server,
  `static/play/rules.js` in the browser. `tests/test_variants.py` plays random games with both.
  A new mode is a class in each, an entry in `BOARD_MODES` (`definitions.py`) and its endings in
  `game.html`. Moves are UCI text, plus `N@f3` (drop), `e2e4@d5` (duck) and king-takes-rook
  castling in Chess960. A game with `rated = 0` never becomes a match.
- Braccio Mente (2 against 2) is a live game with `team = 1`: `white_user_id` and `black_user_id` are
  the Mente, the `*_partner_user_id` columns the Braccio, and `called` holds the named piece until it
  has moved. `player_to_act` says whose turn it is. It works with every mode.
- The computer opponents: `elo_club/services/bots.py` (who they are, how strong), `static/play/bot.js`
  (when they move and talk), `static/play/brain.js` (the chess engine, in a Web Worker on the player's
  phone). Their games have `live_games.bot`, never become a match and never touch the ELO. After a change
  to their strength, run `node scripts/bot_ladder.mjs`.
- The 3D board, all in `static/play/`: `stage.js` (scene, camera, touch), `moves.js` (animations
  per piece and per set), `looks.js` (colours of each look), `bits.js` (particles), `sounds.js`.
  They get each other and their URLs from `game.js`: a plain `import` between them would miss the
  version in the URL and go stale. `board.js` stays underneath for keyboards and screen readers.
  Narrow boards are drawn differently, see "On a phone" in `assets/pieces/README.md`.
- `assets/pieces/`: Blender scripts that make the pieces in `static/play/sets/`, and the README
  for adding a look. Never edit the `.bin` files or `three-*.js` by hand.
- `elo_club/services/demo.py`: the public demo (`DEMO=1`, on for elo.matteobrunetti.eu). It may
  only delete clubs with a `demo_expires_at` and people with `is_guest`. A new table with a
  `group_id` must be added to `_delete_clubs`, and new foreign keys to `DEMO_INDEX_SQL`.
- `elo_club/locales/{it,fr,es}.py`: translations, keyed by the English text.
- `elo_club/definitions.py`: achievements, as families with levels. After a change there, run
  `scripts/draw_icons.py`, which draws every medal and avatar. Never edit those SVGs by hand.
- `elo_club/static/css/`: loaded in the order listed in `base.html`. Later files win.
- `docs/design.md`: the look. Names for colours, buttons and cards, and how the menu works.
- `cloudflare/`, `scripts/build_cloudflare.py`: hosting. See `docs/hosting.md`.

## Rules that are easy to break

- It must run on Cloudflare: pure-Python packages only, no files, threads, subprocesses or
  outgoing network calls in a request, at most 100 `?` in a query, and no `BEGIN` or
  `COMMIT` in SQL. Use `get_db()` and `db.commit()`. Uncommitted writes are rolled back.
- A package goes in both `requirements.txt` and `cloudflare/app/pyproject.toml`; then run
  `uv lock` in `cloudflare/app`.
- Use `group_membership_or_404` or `group_admin_required` in every group view, and filter by
  `group_id` in every query that takes an id from the request.
- Anything that changes data is a POST. The cross-site check covers it, so forms need no token.
- The security policy blocks inline event handlers. Put behaviour in a `.js` file and use
  `data-` attributes.
- Wrap interface text in `t("...")` (templates) or `tr("...")` (Python) and add it to all
  three locale files. Never pass text that people typed through them.
- Say "club" in the interface. Only the code calls it a group.
- Pages must work on a phone at 390 px, in the dark theme, and with reduced motion.
- Never commit exports, snapshots or databases: they hold emails and password hashes.
