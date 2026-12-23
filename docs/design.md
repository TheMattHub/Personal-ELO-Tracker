# Design

Lunch on a checked tablecloth by day, a card table after hours by night. Chess pieces,
kitchen jokes, big friendly numbers. It should feel like a board game, and stay quick.

All names below live in `static/css/base.css` and work in both themes. Use them instead of
new colours, and check both themes and a 390 px phone.

## Colours

| For | Names |
| --- | --- |
| House colours, as fills | `--tomato` `--basil` `--mustard` `--plum`, with text in `--on-tomato` and so on |
| Page and boxes | `--bg` `--surface` `--surface-2` (inset) `--surface-3` (track, divider fill) |
| Text | `--ink` `--ink-2` `--muted` |
| Lines | `--line` `--line-strong` |
| Links, active things | `--accent` `--accent-strong` `--accent-soft` `--accent-line` |
| Second accent | `--accent-2` `--accent-2-soft` `--accent-2-line` |
| Meaning | `--success` `--danger` `--warning` `--info`, each with `-soft` |
| Medals | `--gold` `--silver` `--bronze`, each with `-soft` |
| Chess sides | `--white-side` `--black-side` |

`--accent`, `--success` and the like are for text and icons. The house colours are for areas.

## Type

`--font-display` (Caprasimo) for `h1`, `h2` and numbers people brag about (`.numeral`).
`--font-body` (Figtree) for everything else. Nothing below 0.78rem.

## Parts

- **Buttons:** `.button`, plus `.button-secondary` `.button-basil` `.button-mustard`
  `.button-ghost` `.button-danger-ghost`, and `.button-small` `.button-large` `.button-block`.
  One tomato button per view.
- **Boxes:** `.card` is flat. `.tile` and `a.card` have a hard bottom edge (`--edge`), which
  means "you can press this", so never put that edge on something that does nothing.
  `.card-tomato` `.card-basil` `.card-mustard` `.card-plum` are for the one thing to notice.
- **Small parts:** `.chip` (`-accent` `-success` `-danger` `-warning` `-info` `-gold`),
  `.section-head`, `.card-title`, `.stat-tile`, `.empty-state`, `.menu` with `.menu-panel`.
- **Lists:** `game_row` from `groups/_games.html` for a finished game, `.roster` for people.
- **Dates:** `day()` and `month()` in templates, never the stored text.
- **Tablecloth:** `.cloth` on an area, `.cloth-edge` as a strip. Set `--check` for its size.
- **Icons:** `{{ icon('name') }}` from `_icons.html`.
- **Shape and motion:** `--radius-sm` `--radius-md` `--radius-lg`, `--gap`, `--shadow-2` for
  things that float, `--spring` for a playful overshoot.

## Pages

`templates/_nav.html` lists the club's pages by section. Add a page there and it appears in
the header, the phone tab bar and the section's row of tabs. Anything fixed to the bottom of
the screen must sit above `--tabbar-h`. The page to set up a game has no red plus: one red button
at the bottom, the one that starts the game.

Finished work celebrates itself once: new medals pop up on the dashboard, a profile, the
coffee page and a game just saved, at most three at a time. Never on a page someone is
working in.

## 3D

The chessboard has its own 3D scene and library, described in `assets/pieces/README.md`.
Everywhere else:

`static/scene3d.js` draws chess pieces with plain WebGL, without a library. Add
`<div class="scene3d"><canvas data-scene3d="piece" aria-hidden="true" data-pieces='[{"piece": "knight", "color": "#1f6b4a"}]'></canvas></div>`,
give the wrapper a size, and load the file in `{% block scripts %}`. The comment at the top of
the file lists the scenes and options. It must stay decoration: without WebGL 2 the canvas is
hidden, and with reduced motion it stands still. One or two canvases per page at most.
