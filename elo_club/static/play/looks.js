/* How the 3D board can look: sets of pieces, three flavours each. With the Italian cards,
   each side also has a suit, which decides its pieces.

   A paint is [colour, roughness, metalness, glow, pattern], one for each slot of the set. The
   slots are listed in assets/pieces/build.py. `only` changes slots of single pieces.
   `phone` replaces colours where the board is small and pieces would melt into their squares.
   There, every piece also has a line around it, dark for White and light for Black. `lines` gives
   both the same one, on boards that swallow the other.
   Names are translated in templates/play/game.html, under the same keys. */

const CREAM = ["#fff4df", 0.35];
const INK = ["#241a1c", 0.3];
const GOLD = ["#f2b84b", 0.24, 1];
const STEEL = ["#dfe4ea", 0.2, 1];

const woodSide = (wood, felt, dark, metal = GOLD) => ({ all: [[wood, 0.38, 0, 0, 1], [felt, 0.95], [dark, 0.35], metal] });
const jellySide = (body, belly, hat, gem, eye = "#ffffff", glow = 0) => ({
  all: [[body, 0.16, 0, glow], [belly, 0.2], [eye, 0.12, 0, glow], ["#231a2e", 0.1], hat, [gem, 0.1, 0, 0.25]],
});
const cubeSide = (body, light, dark, glow, shine = 1) => ({ all: [[body, 0.35, 0, 0.03], [light, 0.35, 0, 0.12 * shine], [dark, 0.3], [glow, 0.4, 0, shine]] });

/* The kitchen: what each dish is made of, whoever plays it. */
const kitchen = ({ plate, band, coffee = "#4a2412", egg, stripe, gingerbread, icing, cake, chilli, leaf, rice, case_, cream, cherry, mill, metal = GOLD, hair = "#ffffff" }) => ({
  all: [[plate, 0.16], [cream, 0.5], [case_, 0.6], [cherry, 0.15], INK, metal],
  only: {
    p: { 1: [egg, 0.45], 2: [stripe, 0.3] },
    r: { 1: [band, 0.25], 2: [coffee, 0.12], 3: ["#f3dcb8", 0.7] },
    n: { 1: [gingerbread, 0.75], 2: [cake, 0.8], 3: [icing, 0.4] },
    b: { 1: [chilli, 0.14], 2: [leaf, 0.5], 3: [rice, 0.7] },
    k: { 0: [hair, 0.6], 1: [mill, 0.3, 0, 0, 1] },
  },
});

/* Whoever plays white stands on ivory and dresses lightly, black stands on ebony. So a game of
   coppe against coppe stays readable. */
const SKIN = ["#f0b98f", 0.55];
const cardSide = (black, { suit, second, cloth, trim, leaf = "#4f9a3c", rough = 0.3, metal = 0, grain = 0, hair }) => ({
  all: [
    [black ? "#2c2024" : "#fbf0d6", 0.3], [suit, rough, metal, 0, grain], [second, 0.35, metal && 0.6, 0, grain], SKIN,
    [cloth, 0.6], [trim, 0.4], [hair ?? (black ? "#1d1412" : "#6b3d20"), 0.6], GOLD, [leaf, 0.5],
  ],
  only: { n: { 6: [black ? "#120c0d" : "#7a4a28", 0.6] } },
});
const SUITS = {
  coppe: {
    white: cardSide(false, { suit: "#f5b93a", second: "#d8322b", cloth: "#fff1d2", trim: "#d8322b", rough: 0.24, metal: 0.55 }),
    black: cardSide(true, { suit: "#b3262b", second: "#f0b63f", cloth: "#5e1a2c", trim: "#e39a2c", rough: 0.24, metal: 0.25 }),
  },
  spade: {
    white: cardSide(false, { suit: "#e8f0f8", second: "#2f7fd0", cloth: "#cfe4f8", trim: "#2f7fd0", rough: 0.22, metal: 0.45 }),
    black: cardSide(true, { suit: "#8fb0d8", second: "#d8322b", cloth: "#1f3566", trim: "#c8322b", rough: 0.22, metal: 0.45 }),
  },
  denari: {
    white: cardSide(false, { suit: "#ffd24a", second: "#2f8f5b", cloth: "#fff0b8", trim: "#d8432b", rough: 0.24, metal: 0.6 }),
    black: cardSide(true, { suit: "#f0843a", second: "#2fb08a", cloth: "#6b3410", trim: "#d8322b", rough: 0.3, metal: 0.3 }),
  },
  bastoni: {
    surface: { pattern: "wood" },
    white: cardSide(false, { suit: "#d9a05a", second: "#f3d9a4", cloth: "#dff0c4", trim: "#4f9a3c", leaf: "#6fbf45", rough: 0.55, grain: 1 }),
    black: cardSide(true, { suit: "#6a3f24", second: "#b98550", cloth: "#1f4a30", trim: "#c8a02e", leaf: "#2f8f3f", rough: 0.55, grain: 1 }),
  },
};

export const LOOKS = {
  club: {
    set: "club",
    kind: "wood",
    flavours: {
      walnut: {
        phone: { white: woodSide("#fbe3b8", "#3c7a4e", "#4a2c1b"), black: woodSide("#4a2517", "#3c7a4e", "#1d0f0a"), board: { light: ["#d9b07a", 0.6, 0.35], dark: ["#94603d", 0.6, 0.35] } },
        surface: { pattern: "wood" },
        white: woodSide("#ecc48a", "#3c7a4e", "#4a2c1b"),
        black: woodSide("#5f3423", "#3c7a4e", "#1d0f0a"),
        board: { light: ["#edd0a0", 0.45, 1], dark: ["#8a5434", 0.45, 1], edge: ["#4b2a1a", 0.4, 1], trim: "#d9a441" },
        table: { color: "#24503a", spot: "#3f7d5a", rough: 0.95 },
        sun: "#fff0d8", bits: ["#d9a86a", "#8a5434", "#f3d7a5"], spark: "#ffe08a",
      },
      marble: {
        phone: { board: { light: ["#bdb4a8", 0.35, 0.3], dark: ["#7d5a5e", 0.35, 0.2] } },
        surface: { pattern: "marble", vein: "#8c8f99" },
        blackSurface: { pattern: "marble", vein: "#c9a35a" },
        white: { all: [["#e4ded2", 0.16, 0, 0, 1], ["#7a1f2b", 0.95], ["#b9862f", 0.25, 1], GOLD] },
        black: { all: [["#1c1e25", 0.12, 0, 0, 0.9], ["#7a1f2b", 0.95], GOLD, GOLD] },
        board: { light: ["#cfc8bb", 0.2, 0.7], dark: ["#7d5a5e", 0.2, 0.5], edge: ["#2a2c33", 0.2, 0.5], trim: "#d9a441" },
        table: { color: "#4b1520", spot: "#87303f", rough: 0.9 },
        sun: "#ffffff", bits: ["#f7f4ee", "#9aa0ab", "#e0b557"], spark: "#ffe2a0",
      },
      trophy: {
        phone: { lines: "light" },
        surface: {},
        white: { all: [["#f3bd55", 0.22, 1], ["#23262e", 0.9], ["#8a5a17", 0.3, 1], GOLD] },
        black: { all: [["#56657c", 0.26, 1], ["#23262e", 0.9], ["#1b2028", 0.3, 1], STEEL] },
        board: { light: ["#d5dae2", 0.32], dark: ["#39465a", 0.32], edge: ["#1d222c", 0.3], trim: "#f0b94c" },
        table: { color: "#141a26", spot: "#33425f", rough: 0.7 },
        sun: "#fff6e6", bits: ["#f3bd55", "#aebaca", "#ffffff"], spark: "#ffe2a0",
      },
    },
  },
  lunch: {
    set: "lunch",
    kind: "food",
    flavours: {
      trattoria: {
        phone: { lines: "dark", board: { light: ["#f2dcae", 0.6] } },
        surface: { pattern: "wood" },
        white: kitchen({ plate: "#fffaf0", band: "#5fa04e", egg: "#fff3e0", stripe: "#5fa04e", gingerbread: "#e0a45e", icing: "#ffffff", cake: "#fbe3b0", chilli: "#f4b52e", leaf: "#4f9a3c", rice: "#fffaf0", case_: "#7cc06a", cream: "#fff6e4", cherry: "#e0313c", mill: "#efc98f" }),
        black: kitchen({ plate: "#c23a2e", band: "#fff0d8", egg: "#a8673f", stripe: "#fff0d8", gingerbread: "#74401f", icing: "#ffb0a0", cake: "#4a2416", chilli: "#c81e24", leaf: "#2f7a33", rice: "#f6d9a8", case_: "#a82a26", cream: "#6d3a25", cherry: "#ffcf4a", mill: "#6a2f1d", hair: "#3a221b" }),
        board: { light: ["#fff3da", 0.5], dark: ["#7fae62", 0.5], edge: ["#c58a4e", 0.5, 1], trim: "#8a5a2c" },
        table: { color: "#c9372f", spot: "#fff8ec", rough: 0.9, checked: true },
        sun: "#fff3df", bits: ["#fff3da", "#e0a45e", "#e0313c", "#5fa04e"], spark: "#ffb52e",
      },
      breakfast: {
        phone: { lines: "dark", board: { light: ["#f0e0b8", 0.6] } },
        surface: { pattern: "wood" },
        white: kitchen({ plate: "#fff6d6", band: "#ffb52e", egg: "#fffaf0", stripe: "#ffb52e", gingerbread: "#f0c27a", icing: "#ffffff", cake: "#ffe07a", chilli: "#ffd23c", leaf: "#6fae4a", rice: "#ffffff", case_: "#ffc83c", cream: "#fff2b8", cherry: "#ff7a45", mill: "#f5d9a0" }),
        black: kitchen({ plate: "#4f62c4", band: "#e6ecff", egg: "#93a4ea", stripe: "#ffffff", gingerbread: "#6a4a7c", icing: "#d8e0ff", cake: "#33407f", chilli: "#6a3fb0", leaf: "#3f8f7a", rice: "#d8e0ff", case_: "#3a489a", cream: "#8794e8", cherry: "#ff8fb0", mill: "#4a3f86", hair: "#c4cdfa", metal: STEEL }),
        board: { light: ["#fffaf0", 0.45], dark: ["#8fb8e8", 0.45], edge: ["#f3f0ea", 0.4], trim: "#ffb52e" },
        table: { color: "#f6c443", spot: "#ffe9a6", rough: 0.9, checked: true },
        sun: "#fff8e8", bits: ["#fffaf0", "#ffc83c", "#4f62c4", "#ff7a45"], spark: "#ff8a2a",
      },
      midnight: {
        surface: { pattern: "wood" },
        white: kitchen({ plate: "#d6fff2", band: "#25c39a", egg: "#eafff8", stripe: "#25c39a", gingerbread: "#e6b377", icing: "#c8fff0", cake: "#9af0d8", chilli: "#6fe06a", leaf: "#1f9a7a", rice: "#f0fffa", case_: "#2fd0a6", cream: "#c4ffee", cherry: "#ffd84a", mill: "#7fd9c0" }),
        black: kitchen({ plate: "#e0407f", band: "#ffd0e4", egg: "#ff9cc4", stripe: "#7a1f6a", gingerbread: "#8a3f5a", icing: "#ffc4e0", cake: "#6a1f5a", chilli: "#ff3f6e", leaf: "#7a3fd0", rice: "#ffd0e4", case_: "#a02a80", cream: "#ff7ab4", cherry: "#7af0ff", mill: "#8f2f6a", hair: "#ffc4e0", metal: STEEL }),
        board: { light: ["#c9c2ea", 0.35], dark: ["#54488f", 0.35], edge: ["#2a2150", 0.3], trim: "#8ef0d2" },
        table: { color: "#17122e", spot: "#3a2d6e", rough: 0.8, checked: true },
        sun: "#e6e0ff", bits: ["#8ef0d2", "#ff5f9e", "#ffd84a", "#c9c2ea"], spark: "#b8ffea",
      },
    },
  },
  pals: {
    set: "pals",
    kind: "jelly",
    flavours: {
      berries: {
        phone: { lines: "dark" },
        surface: { rim: 0.4 },
        white: jellySide("#ff9fb8", "#ffd9e2", GOLD, "#ff4f7d"),
        black: jellySide("#4658dc", "#93a2ff", ["#c9d6ff", 0.2, 1], "#7af0ff"),
        board: { light: ["#fff6ea", 0.4], dark: ["#9fdcc0", 0.4], edge: ["#ffffff", 0.35], trim: "#ff9fb8" },
        table: { color: "#8fd3ea", spot: "#d9f4ff", rough: 0.9 },
        sun: "#fffaf0", bits: ["#ff9fb8", "#ffd9e2", "#5a6cf0", "#ffffff"], spark: "#ffb400",
      },
      garden: {
        phone: { lines: "dark" },
        surface: { rim: 0.4 },
        white: jellySide("#c4ea5a", "#eeffba", ["#fff2c4", 0.3], "#ff9a3c"),
        black: jellySide("#7a3fc4", "#c69af5", ["#3a1f6a", 0.2], "#ff7ad0"),
        board: { light: ["#fbf4d4", 0.45], dark: ["#e5a873", 0.45], edge: ["#8a5a3a", 0.5], trim: "#7fc05a" },
        table: { color: "#4c8a3c", spot: "#86b856", rough: 0.95 },
        sun: "#fff6d8", bits: ["#c4ea5a", "#7a3fc4", "#ff9a3c", "#ffffff"], spark: "#fff04a",
      },
      ghosts: {
        surface: { rim: 0.9 },
        white: jellySide("#c8f7e6", "#ffffff", ["#5a4a7a", 0.4], "#7affc4", "#ffffff", 0.3),
        black: jellySide("#ff8420", "#ffc070", ["#4a7a35", 0.6], "#ffe04a", "#ffe9a0", 0.22),
        board: { light: ["#8d83b4", 0.45], dark: ["#40345f", 0.45], edge: ["#211836", 0.5], trim: "#ff8a2a" },
        table: { color: "#150f26", spot: "#3d2b66", rough: 0.9 },
        sun: "#cfd4ff", bits: ["#c8f7e6", "#ff8420", "#7affc4", "#ffe04a"], spark: "#c8ffe8",
      },
    },
  },
  arcade: {
    set: "arcade",
    kind: "cubes",
    flavours: {
      neon: {
        phone: { lines: "light" },
        surface: { rim: 0.35 },
        white: cubeSide("#1fb4e6", "#a6f4ff", "#0a2a3f", "#5ff2ff"),
        black: cubeSide("#d42a8f", "#ffa6dc", "#3a0a2f", "#ff5fc0"),
        board: { light: ["#3a3f7a", 0.3], dark: ["#191b42", 0.3], edge: ["#0c0d24", 0.3], trim: "#7a5fff", lines: "#6f7dff" },
        table: { color: "#07071a", spot: "#231d5c", rough: 0.7, grid: "#7a3fff" },
        sun: "#dfe4ff", bits: ["#35e0ff", "#ff3fa8", "#ffffff", "#7a5fff"], spark: "#c4f6ff",
      },
      pocket: {
        phone: { lines: "dark" },
        surface: { rim: 0.1 },
        white: cubeSide("#dcea96", "#f6ffc4", "#4f6b34", "#ffffd8", 0.35),
        black: cubeSide("#34552f", "#6f9442", "#0f1f10", "#a4c454", 0.3),
        board: { light: ["#b2c763", 0.6], dark: ["#7d9a45", 0.6], edge: ["#c9c6bc", 0.5], trim: "#8a2a5a" },
        table: { color: "#8b8a92", spot: "#c4c2c8", rough: 0.85 },
        sun: "#ffffff", bits: ["#dcea96", "#34552f", "#9cb84c"], spark: "#fbffd8",
      },
      lava: {
        phone: { board: { light: ["#9fb0be", 0.5] } },
        surface: { rim: 0.35 },
        white: cubeSide("#9fdcf7", "#f0fcff", "#3f7aa8", "#d8f8ff", 0.6),
        black: cubeSide("#3a2a2e", "#ff6a1f", "#1a0f12", "#ffb02e"),
        board: { light: ["#c4d3de", 0.4], dark: ["#6a5a5f", 0.5], edge: ["#2a1f24", 0.5], trim: "#ff6a1f" },
        table: { color: "#2a0f0c", spot: "#a83212", rough: 0.9 },
        sun: "#fff0e0", bits: ["#9fdcf7", "#ff6a1f", "#ffffff", "#ffb02e"], spark: "#ffd8a0",
      },
    },
  },
  carte: {
    kind: "cards",
    suits: SUITS,
    flavours: {
      osteria: {
        surface: { pattern: "cards", vein: "#f6d9a0" },
        board: { light: ["#f8ebcb", 0.6], dark: ["#b5342f", 0.55, 1], edge: ["#5a3420", 0.5], trim: "#e0a83c" },
        table: { color: "#1f5a3a", spot: "#3f8a58", rough: 0.95 },
        sun: "#fff0d8", bits: ["#fff8e6", "#d8322b", "#f5b93a", "#2f7fd0"], spark: "#ffc93c",
      },
      piazza: {
        phone: { lines: "dark" },
        surface: { pattern: "cards", vein: "#cfe8ff" },
        board: { light: ["#fdf4dc", 0.55], dark: ["#2f78b8", 0.5, 1], edge: ["#f1d9a8", 0.6], trim: "#d8432b" },
        table: { color: "#d98a52", spot: "#f6c88a", rough: 0.95 },
        sun: "#fff6e2", bits: ["#fff8e6", "#2f78b8", "#ffd24a", "#d8432b"], spark: "#ff7a2a",
      },
      notte: {
        surface: { pattern: "cards", vein: "#e0a83c" },
        board: { light: ["#d9ccb0", 0.4], dark: ["#2c2440", 0.4, 1], edge: ["#1a1420", 0.35], trim: "#e0a83c" },
        table: { color: "#1a0f1c", spot: "#5a2440", rough: 0.9 },
        sun: "#ffe9cc", bits: ["#fff8e6", "#e0a83c", "#b3262b", "#5d7fb0"], spark: "#ffd98a",
      },
    },
  },
};

/* The duck wears the same yellow at every table. */
export const DUCK = [["#ffd21f", 0.22, 0, 0.04], ["#ff7a1a", 0.3], ["#171216", 0.1], ["#ffffff", 0.2, 0, 0.6]];

export function paintFor(side, type) {
  return side.all.map((paint, slot) => side.only?.[type]?.[slot] ?? paint);
}
