# Pieces for the 3D board

The app never runs anything in this folder. It holds what the files in
`elo_club/static/play/` are made from.

| File | Makes |
| --- | --- |
| `build.py` and `cards.py`, with helpers in `shapes.py` | `sets/<set>.bin`: the six pieces of a set, modelled in Blender |
| `previews.cjs` | `sets/<look>-<flavour>.webp`: the pictures in the picker, and `suit-<suit>.webp` |
| `three.js` | `three-0.188.0.js`: the parts of three.js the board uses |

## Change or add pieces

Blender comes as a Python package, so there is nothing to install by hand (Python 3.13):

```bash
uv venv --python 3.13 /tmp/blender
uv pip install --python /tmp/blender bpy==5.3.1 scikit-image
cd assets/pieces
/tmp/blender/bin/python build.py lunch   # one set, about half a minute; no name builds all
node previews.cjs lunch:trattoria        # needs Playwright; no name photographs every look
```

A piece is a list of parts. Each part has a slot, a number that a look turns into a colour and
a finish. The slots of a set are listed above its functions in `build.py`. One square is one
unit wide, and a piece should stay within 0.4 of its middle. Aim for 5,000 triangles or fewer
per piece and 130 KB per set.

## Add a look

- **Another flavour of a set:** add it to `static/play/looks.js` and to `looks` and `swatches`
  in `templates/play/game.html`, translate its name, then run `previews.cjs`.
- **Another set:** also write six functions in `build.py`. If none of the five kinds (`wood`,
  `food`, `jelly`, `cubes`, `cards`) fits, give the new kind an entry wherever `moves.js`, `bits.js` and
  `sounds.js` list them: how it gives, breaks, falls and sounds.

`tests/test_play.py` checks that the page, `looks.js` and the files agree.

## On a phone

A board on a phone is about 6.5 cm wide, so `stage.js` draws it differently when it is narrower than
560 px (`SMALL`), or low on a touch screen. Bigger boards must not change.

- The camera looks almost straight down, so the squares are large. Only the pieces are drawn leaning
  back (`lean()`), so you see them from the front. Taps and shadows do not lean.
- Pieces grow until they fill their square, and those with a face look at the player.
- Every piece has a line around it, dark for White and light for Black. `phone.lines` in `looks.js`
  gives both the same one where the board would swallow the other.
- `phone` in a flavour replaces colours where pieces melt into their squares.
- While something moves, a slow phone gets fewer pixels. The still picture always gets all of them.

Judge a new look at the size of a phone, not zoomed in, with a game half played.

## The duck

`duck` is a set with one piece, `d`, for duck chess. It has the same paint in every look (`DUCK` in
`looks.js`) and is only fetched for games that need it. `build.py duck` makes it.

## Italian cards

The look `carte` has no set of its own. Each side plays a suit: `coppe`, `spade`, `denari` or
`bastoni`, all in `cards.py`. The queen is the ace, the king the re, the knight the cavallo, the
bishop the fante, the rook the three, and the pawns are single symbols. The table is a flavour,
but the colours of the pieces belong to the suit (`SUITS` in `looks.js`). Suits are stored with
the game (`white_suit`, `black_suit`), so both players see them. They have more detail than the
other sets, up to 185 KB each.

## Update three.js

```bash
npm install --prefix /tmp/three three@0.188.0
NODE_PATH=/tmp/three/node_modules cloudflare/front/node_modules/.bin/esbuild assets/pieces/three.js \
  --bundle --minify --format=esm --target=es2022 --legal-comments=none \
  --banner:js='/*! Parts of three.js 0.188.0. MIT licence, copyright 2010-2026 three.js authors, see LICENSE-three.txt. */' \
  --outfile=elo_club/static/play/three-0.188.0.js
```

Put the new version in the file's name, and change the name in `game.html` and `previews.cjs`.
