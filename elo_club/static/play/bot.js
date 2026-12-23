/* The computer at the table: when it thinks, when it moves and what it says. How it thinks is in
   brain.js, and who it is comes from services/bots.py. game.js tells it about every change. */

const WORTH = { p: 1, n: 3, b: 3, r: 5, q: 9 };
/* Good advice, whoever sits across the board. */
const ADVISER = { depth: 40, nodes: 300000, ms: 1200, exact: true };

export class Bot {
  /* seat: the computer's colour. bubble: where its words appear. play(uci): make its move. */
  constructor({ address, bot, seat, bubble, play }) {
    Object.assign(this, { address, bot, seat, bubble, play });
    this.asked = 0;
    this.waiting = new Map();
    this.position = null; // The moves it is thinking about, or has answered.
    this.heard = null; // How many moves it has seen.
  }

  ask(question) {
    this.worker ??= this.hire();
    this.asked += 1;
    this.worker.postMessage({ ...question, id: this.asked });
    return new Promise((resolve, reject) => this.waiting.set(this.asked, { resolve, reject }));
  }

  hire() {
    const worker = new Worker(this.address);
    worker.addEventListener("message", ({ data }) => {
      this.waiting.get(data.id)?.resolve(data);
      this.waiting.delete(data.id);
    });
    worker.addEventListener("error", (event) => {
      console.warn("The computer lost its train of thought.", event.message);
      for (const { reject } of this.waiting.values()) reject(new Error("bot"));
      this.waiting.clear();
      this.worker = null;
      this.position = null;
      worker.terminate();
    });
    return worker;
  }

  /* After every change. `game` is what the brain needs: { variant, start, moves }. `history` has the
     moves with what they captured. `ready` is false while the player's move is on its way to the server. */
  async follow({ game, history, turn, playing, ready }) {
    this.react(history, playing, game.variant);
    this.ready = ready;
    const position = game.moves.join(" ");
    this.current = playing && turn === this.seat ? position : null;
    if (this.current === null) this.position = null;
    if (this.current === null || this.position === position) {
      this.hurry?.();
      return;
    }
    this.position = position;
    try {
      const [{ move }] = await Promise.all([
        this.ask({ ...game, level: this.bot.level }),
        new Promise((resolve) => setTimeout(resolve, this.bot.pause * (0.75 + Math.random() * 0.5))),
      ]);
      while (this.current === position && !this.ready) await new Promise((resolve) => { this.hurry = resolve; });
      if (this.current === position && move) this.play(move);
    } catch {
      /* A new worker gets another try, but not for ever. */
      this.failures = (this.failures ?? 0) + 1;
      if (this.failures < 4) setTimeout(() => this.follow({ game, history, turn, playing, ready: this.ready }), 800);
    }
  }

  react(history, playing, variant) {
    const before = this.heard;
    this.heard = history.length;
    if (!playing) return;
    if (before === null || history.length < before) {
      if (history.length < 2) this.say("hello");
      return;
    }
    /* In antichess it is good to lose a piece, so nobody complains. */
    if (history.length === before || variant === "antichess") return;
    const { captured } = history.at(-1);
    if ((WORTH[captured] ?? 0) < 3) return;
    const byBot = history.length % 2 === (this.seat === "white" ? 1 : 0);
    this.say(byBot ? "takes" : "ouch");
  }

  say(line) {
    this.tell(this.bot.lines[line] ?? line);
  }

  tell(text) {
    this.bubble.textContent = text;
    this.bubble.hidden = false;
    clearTimeout(this.quiet);
    this.quiet = setTimeout(() => { this.bubble.hidden = true; }, 5000);
  }

  /* The best move for the player. */
  async advise(game) {
    return (await this.ask({ ...game, level: ADVISER })).move;
  }

  /* Would it take a draw? Only when it is losing, or when nothing has happened for a long time. */
  async wantsDraw(game, turn) {
    const { score } = await this.ask({ ...game, level: { ...ADVISER, nodes: 80000 } });
    const mine = turn === this.seat ? score : -score;
    return mine < -120 || (mine < 40 && game.moves.length > 80);
  }
}
