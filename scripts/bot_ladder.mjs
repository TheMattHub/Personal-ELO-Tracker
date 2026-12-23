/* Plays the computer opponents against each other, each against the next one up, to check that
   the order in elo_club/services/bots.py is right. Takes a few minutes.

     node scripts/bot_ladder.mjs [games per pair] [only the pair that starts with this number, or 0] [mode] */

import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const createBrain = new Function(`${readFileSync(join(root, "elo_club/static/play/brain.js"), "utf8")}; return createBrain;`)();
const python = "import json; from elo_club.services.bots import BOTS; print(json.dumps([[bot.name, bot.level] for bot in BOTS]))";
const bots = JSON.parse(execFileSync(join(root, ".venv/bin/python"), ["-c", python], { cwd: root, encoding: "utf8" }));
const games = Number(process.argv[2] ?? 20);
const variant = process.argv[4] ?? "standard";
const rules = readFileSync(join(root, "elo_club/static/play/rules.js"), "utf8");
const { Game } = await import(`data:text/javascript,${encodeURIComponent(rules)}`);
const only = Number(process.argv[3] ?? 0);
const brains = [createBrain(), createBrain()];

/* 1 when the first bot wins as White, 0 when it loses. Long games count as they stand. */
function play(white, black) {
  const game = new Game(variant);
  const moves = [];
  let score = 0;
  while (moves.length < 240) {
    const ending = game.ending();
    if (ending) return { white: 1, black: 0, draw: 0.5 }[ending[1]];
    const turn = moves.length % 2;
    const answer = brains[turn].think({ variant, moves, level: turn ? black : white });
    if (answer.depth) score = turn ? -answer.score : answer.score;
    if (!game.play(answer.move)) throw new Error(`The rules refuse ${answer.move} after ${moves.join(" ")}`);
    moves.push(answer.move);
  }
  return score > 300 ? 1 : score < -300 ? 0 : 0.5;
}

for (let index = 1; index < bots.length; index += 1) {
  if (only && index !== only) continue;
  const [weakName, weak] = bots[index - 1];
  const [strongName, strong] = bots[index];
  let points = 0;
  for (let game = 0; game < games; game += 1) points += game % 2 ? play(strong, weak) : 1 - play(weak, strong);
  console.log(`${strongName} against ${weakName}: ${points} of ${games}`);
}
