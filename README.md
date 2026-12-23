# Lunchbreak ELO

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A self-hosted chess ELO tracker for your club. Built originally to settle lunch-break
chess arguments at work, it works just as well for any group of friends, a club, or a
gaming meetup: create personal accounts, join private clubs by invite, customize a
player identity, log matches, run mini tournaments, track coffee bets, and export
standings without relying on spreadsheets.

<p align="center">
  <img src="docs/screenshots/dashboard.png" width="760" alt="Club dashboard with podium, leaderboard, and activity stats">
  <br>
  <sub>Club dashboard: podium, leaderboard, belt holder, and coffee balance at a glance</sub>
</p>

<table>
  <tr>
    <td align="center" width="33%">
      <img src="docs/screenshots/rating-history.png" width="260" alt="Club statistics with rating history"><br>
      <sub><b>Rating history</b><br>per-player ELO over time</sub>
    </td>
    <td align="center" width="33%">
      <img src="docs/screenshots/profile.png" width="260" alt="Player profile customization screen"><br>
      <sub><b>Player profiles</b><br>avatars, taglines, achievements</sub>
    </td>
    <td align="center" width="33%">
      <img src="docs/screenshots/coffee-ledger.png" width="260" alt="Coffee ledger tracking side-bets"><br>
      <sub><b>Coffee ledger</b><br>track who owes the next round</sub>
    </td>
  </tr>
</table>

<p align="center"><sub>Shown with the fictional demo dataset — see <a href="demo-data/sample-snapshot.json">demo-data/sample-snapshot.json</a>.</sub></p>

## Feature set

- **Built-in chessboard**: play on two phones or share one, with clocks, a 3D view and rematches. The result feeds the ELO by itself.
- **Ten ways to play it**: classic, King of the Hill, Atomic, Duck chess, Crazyhouse, Three-check, Antichess, Chess960, Horde and Racing Kings. For the ELO or just for fun.
- **Braccio Mente on the board**: 2 against 2, on four phones or one. The Mente names a piece, the Braccio moves it.
- Private, invite-code-only workspaces (optionally restricted by email domain)
- Match logging, editing, and deletion with automatic ELO recalculation
- **Computer opponents**: a kitchen of six appliances, from a toaster to Nonna 3000. They think on your phone, never touch the ELO, and give a crown to whoever beats them.
- Leaderboard with wins, draws, games played, and last rating movement
- Season support, including optional rating resets
- Rivalry and activity stats, head-to-head player comparisons
- Player cards with photos or drawn characters, taglines, bio, and favorite opening
- Match suggestions based on freshness and close ratings, plus a challenge system
- Tournament creation and tracking (Swiss, knockout, round-robin), counting towards the ELO if you like
- "Braccio Mente" / One Arm, One Brain 2v2 team matches with their own separate ELO ladder
- King-of-the-hill style belt tracking
- Weekly missions, achievements, and team competitions
- Match confirmation workflow for player-submitted results
- PGN import/export and PGN storage on matches
- Coffee ledger for friendly side-bets, and a winner wall / hall of fame
- Invite links with QR codes, and backups you can restore with one click
- CSV exports for reporting
- Four-language UI (English, Italian, French, Spanish)

## Quick start

```bash
python -m venv .venv
.venv\Scripts\activate   # or: source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000` and create an account. The first account runs the site.

To look around a club that already has players and matches, run `python scripts/demo.py`
instead. It prints the accounts to sign in with, and forgets everything when it stops.

## Put it online

A laptop works for trying it out, but friends lose access when it sleeps or its address
changes. [docs/hosting.md](docs/hosting.md) shows how to run the app for free on Cloudflare
under your own domain, or with Docker on a server. [handover.md](handover.md) shows how to
take your data along.

## Default workflow

1. Create an account, then a club.
2. Open the `Invite` page and share the link or the QR code. It takes people straight into
   the club.
3. Let members customize their profiles, and start recording matches.
4. Use tournaments, matchup suggestions, and the coffee ledger to keep things lively.
5. For Braccio Mente / One Arm, One Brain matches, log the caller as `mente` and the
   teammate as `braccio` for each side — this ladder never touches the standard 1v1 ELO.

## How it is built

Flask, SQLite, Jinja templates and plain CSS and JavaScript, with no build step.
[CLAUDE.md](CLAUDE.md) maps the code. Settings are listed in [`.env.example`](.env.example).

## Contributing

Contributions are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md) for how to set up a
dev environment, run the tests, and submit a pull request. Please also read the
[Code of Conduct](CODE_OF_CONDUCT.md). Found a security issue? See
[SECURITY.md](SECURITY.md) instead of opening a public issue.

## License

MIT — see [LICENSE](LICENSE).
