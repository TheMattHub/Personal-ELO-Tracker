/* Checks the computer opponent's rules and judgement. Run by test_bots.py with the bots' levels. */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const file = new URL("../elo_club/static/play/brain.js", import.meta.url);
const createBrain = new Function(`${readFileSync(file, "utf8")}; return createBrain;`)();
const brain = createBrain();
const rules = readFileSync(new URL("../elo_club/static/play/rules.js", import.meta.url), "utf8");
const { Game, VARIANTS, squareName } = await import(`data:text/javascript,${encodeURIComponent(rules)}`);
const strong = { depth: 12, nodes: 300000, ms: 20000, exact: true };

/* https://www.chessprogramming.org/Perft_Results */
for (const [fen, depth, expected] of [
  ["rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", 4, 197281],
  ["r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1", 3, 97862],
  ["8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1", 5, 674624],
  ["r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1", 4, 422333],
  ["rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8", 3, 62379],
]) {
  brain.setUp(fen);
  assert.equal(brain.perft(depth), expected, fen);
}

/* In every mode it knows the same moves as rules.js, along random games. */
let seed = 20261223;
const random = (below) => {
  seed = (seed * 1103515245 + 12345) % 2147483648;
  return Math.floor((seed / 2147483648) * below);
};
const withDuck = (game, uci) => {
  const after = game.position.copy();
  after.apply(after.parse(uci));
  if (after.goal()) return uci;
  const free = [...after.board.keys()].filter((square) => after.board[square] === " ");
  return `${uci}@${squareName(free[random(free.length)])}`;
};
const mixed = "nrbkqbrn/pppppppp/8/8/8/8/PPPPPPPP/NRBKQBRN w KQkq - 0 1";
for (const variant of Object.keys(VARIANTS)) {
  const start = variant === "chess960" ? mixed : undefined;
  for (let number = 0; number < 6; number += 1) {
    const game = new Game(variant, start);
    const moves = [];
    while (moves.length < 110) {
      const legal = game.legal().map(({ uci }) => uci);
      assert.deepEqual(brain.legal(moves, start, variant).sort(), legal.sort(), `${variant}: ${moves.join(" ")}`);
      if (game.ending()) break;
      const uci = legal[random(legal.length)];
      moves.push(variant === "duck" ? withDuck(game, uci) : uci);
      assert.ok(game.play(moves.at(-1)));
    }
  }
}
/* The duck may stand on the square a pawn just jumped over. Then nobody takes in passing. */
const guarded = ["e2e4@a3", "a7a6@h6", "e4e5@a3", "d7d5@d6"];
assert.ok(!brain.legal(guarded, undefined, "duck").includes("e5d6"));

/* Each goal is one move away, and it takes it. */
for (const [variant, start, move] of [
  ["kingofthehill", "k7/8/8/8/8/3K4/7r/r7 w - - 0 1", /^d3[de]4$/],
  ["atomic", "4k3/3p4/8/8/8/8/8/K2R4 w - - 0 1", /^d1d7$/],
  ["duck", "4k3/8/8/8/8/8/8/K3R3 w - - 0 1", /^e1e8$/],
  ["racingkings", "8/3K4/8/8/8/8/k7/8 w - - 0 1", /^d7[cde]8$/],
  ["antichess", "8/8/8/8/1p6/P7/8/8 w - - 0 1", /^a3b4$/],
]) assert.match(brain.think({ variant, start, moves: [], level: strong }).move, move, variant);

/* It finds a mate in two, takes a free queen, and does not walk into mate. */
for (const [start, move] of [
  ["r1bq2r1/b4pk1/p1pp1p2/1p2pP2/1P2P1PB/3P4/1PPQ2P1/R3K2R w KQ - 0 1", "d2h6"],
  ["2rr3k/pp3pp1/1nnqbN1p/3pN3/2pP4/2P3Q1/PPB4P/R4RK1 w - - 0 1", "g3g6"],
  ["4k3/8/8/3q4/4P3/8/8/4K3 w - - 0 1", "e4d5"],
]) {
  assert.equal(brain.think({ moves: [], start, level: strong }).move, move, start);
}
/* It can win what is won: a queen and a rook against a bare king. */
for (const start of ["8/8/8/3k4/8/8/8/KQ6 w - - 0 1", "8/8/8/3k4/8/8/8/KR6 w - - 0 1"]) {
  const moves = [];
  for (let answer; moves.length < 100; moves.push(answer.move)) {
    answer = brain.think({ moves, start, level: { ...strong, nodes: 60000 } });
    if (!answer.move) break;
  }
  assert.ok(moves.length < 100 && brain.inCheck(), `${start}: ${moves.join(" ")}`);
}

/* Every bot plays every mode, and its own moves are legal. */
for (const variant of Object.keys(VARIANTS)) {
  const start = variant === "chess960" ? mixed : undefined;
  for (const level of JSON.parse(process.argv[2] ?? "[]")) {
    const game = new Game(variant, start);
    const moves = [];
    while (moves.length < 24 && !game.ending()) {
      const { move } = brain.think({ variant, start, moves, level: { ...level, nodes: 1500 } });
      moves.push(move);
      assert.ok(game.play(move), `${variant}: ${moves.join(" ")}`);
    }
  }
}
console.log("The computer thinks straight.");
