/* Checks the computer opponent's rules and judgement. Run by test_bots.py with the bots' levels. */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const file = new URL("../elo_club/static/play/brain.js", import.meta.url);
const createBrain = new Function(`${readFileSync(file, "utf8")}; return createBrain;`)();
const brain = createBrain();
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

/* Every bot plays legal moves from start to end, and forgets nothing between two questions. */
for (const level of JSON.parse(process.argv[2] ?? "[]")) {
  const quick = { ...level, nodes: Math.min(level.nodes ?? Infinity, 4000) };
  const moves = [];
  for (let ply = 0; ply < 60; ply += 1) {
    const { move } = brain.think({ moves, level: quick });
    if (!move) break;
    moves.push(move);
  }
  brain.isDrawn(moves); // Throws when one of them was not legal.
}
console.log("The computer thinks straight.");
