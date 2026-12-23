/* Plays random games with static/play/rules.js and prints everything it said, so that
   test_variants.py can compare it with the server's rules. Arguments: games and moves per mode. */
import { readFileSync } from "node:fs";

const source = readFileSync(new URL("../elo_club/static/play/rules.js", import.meta.url), "utf8");
const { Game, VARIANTS } = await import(`data:text/javascript,${encodeURIComponent(source)}`);
const [games, length] = process.argv.slice(2).map(Number);
const starts = JSON.parse(readFileSync(0, "utf8"));

let seed = 20261223;
const random = (below) => {
  seed = (seed * 1103515245 + 12345) % 2147483648;
  return Math.floor((seed / 2147483648) * below);
};

const report = [];
for (const variant of Object.keys(VARIANTS)) {
  for (let number = 0; number < games; number += 1) {
    const start = variant === "chess960" ? starts[number % starts.length] : null;
    const game = new Game(variant, start);
    const turns = [];
    let ending = null;
    while (!ending && turns.length < length) {
      const legal = game.legal().map((move) => move.uci);
      /* Takes one piece in three chances, so that the endings are reached. */
      const captures = legal.filter((uci) => uci[1] !== "@" && game.position.board[game.position.parse(uci)[1]] !== " ");
      const choice = captures.length && random(3) === 0 ? captures : legal;
      let uci = choice[random(choice.length)];
      if (variant === "duck") {
        const after = game.position.copy();
        after.apply(after.parse(uci));
        const free = after.board.map((piece, square) => (piece === " " ? square : -1)).filter((square) => square >= 0);
        const square = free[random(free.length)];
        if (!after.goal()) uci += `@${"abcdefgh"[square % 8]}${Math.floor(square / 8) + 1}`;
      }
      const { notation } = game.play(uci);
      ending = game.ending();
      turns.push([legal.sort().join(" "), uci, notation, ending]);
    }
    report.push({ variant, start, turns });
  }
}
console.log(JSON.stringify(report));
