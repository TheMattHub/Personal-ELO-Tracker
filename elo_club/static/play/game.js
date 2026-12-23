/* One game on the board. The server is the referee: this page shows its state, plays the
   player's own moves at once, and puts them back if the server disagrees. */

import { Chess } from "./chess-1.4.0.js";

const root = document.querySelector("[data-play-game]");
const parts = JSON.parse(root.dataset.parts);
const [{ Board, pieceImage }, { Sounds }] = await Promise.all([import(root.dataset.boardSrc), import(root.dataset.soundsSrc)]);
const find = (selector) => root.querySelector(selector);
const findAll = (selector) => [...root.querySelectorAll(selector)];

const texts = JSON.parse(root.dataset.texts);
const names = JSON.parse(root.dataset.names);
const { seat, url } = root.dataset;
const increment = Number(root.dataset.increment) * 1000;
const say = (key, values = {}) => texts[key].replace(/\{(\w+)\}/g, (_, name) => values[name] ?? "");

let state = JSON.parse(root.dataset.state);
let receivedAt = performance.now();
let sending = null; // The move on its way to the server.
let offline = false;
let viewing = null; // The move being looked back at, or null for the current position.
let shownPly = -1;
const chess = new Chess();
const played = []; // What chess.move() returned for each move. Asking chess.history() replays the game.

const sides = ["white", "black"];
const other = (side) => (side === "white" ? "black" : "white");
const turn = () => (chess.turn() === "w" ? "white" : "black");
const mayMove = () => state.status === "playing" && !sending && viewing === null && (seat === "both" || seat === turn());

/* --- Preferences and sound ------------------------------------------------ */

/* 3D from the start where it works, except for people who are saving data. */
const canBeReal = "DecompressionStream" in window && "WebGL2RenderingContext" in window;
const settings = { flip: false, deep: !navigator.connection?.saveData, sound: true, table: "face", look: "club", flavour: "walnut", suit: null };
try {
  Object.assign(settings, JSON.parse(localStorage.getItem("play")), { flip: false });
} catch { /* Private windows may refuse. The defaults are fine. */ }
function remember() {
  try {
    localStorage.setItem("play", JSON.stringify(settings));
  } catch { /* See above. */ }
}

const sounds = new Sounds(() => settings.sound);
document.addEventListener("pointerdown", () => sounds.unlock());
/* For the flat board. On the 3D one, the pieces make their own noise. */
function moveSound(notation) {
  sounds.play(notation.includes("x") ? "hit" : "step");
  if (/[+#]/.test(notation)) sounds.play("check", { delay: 0.12 });
}

/* --- Board ----------------------------------------------------------------- */

const board = new Board(find("[data-board]"), {
  targets(square) {
    if (!mayMove() || chess.get(square)?.color !== chess.turn()) return null;
    return chess.moves({ square, verbose: true }).map((move) => move.to);
  },
  onMove(from, to) {
    const promotes = chess.moves({ square: from, verbose: true }).some((move) => move.to === to && move.promotion);
    if (promotes) askPromotion(from, to);
    else play(from + to);
  },
  describe(square, piece) {
    if (!piece) return `${square}, ${texts.empty}`;
    return `${square}, ${texts[piece.color === "w" ? "white" : "black"]} ${texts.pieces[piece.type]}`;
  },
});

/* The 3D board. Its parts are fetched when it is first wanted, while the flat one is in use. */
const calm = matchMedia("(prefers-reduced-motion: reduce)");
let stage = null;
let raising = null;
let losses = 0;
async function raiseStage() {
  const frame = find("[data-stage]");
  frame.classList.add("is-dressing");
  let fresh = null;
  try {
    const { sets, ...files } = parts;
    const loaded = await Promise.all(Object.entries(files).map(async ([name, address]) => [name, await import(address)]));
    const { three: THREE, stage: { Stage }, ...modules } = Object.fromEntries(loaded);
    if (!modules.looks.LOOKS[settings.look]?.flavours[settings.flavour]) Object.assign(settings, { look: "club", flavour: "walnut" });
    const canvas = document.createElement("canvas");
    find("[data-real]").replaceChildren(canvas);
    fresh = new Stage({ THREE, ...modules, sounds, addresses: { sets } }, canvas, { calm: calm.matches });
    fresh.buzz = (pattern) => { if (settings.sound) navigator.vibrate?.(pattern); };
    fresh.onLost = () => { if (stage === fresh) lowerStage(); };
    await fresh.dress(settings.look, settings.flavour, suitsNow());
    stage = fresh;
  } catch (error) {
    console.warn("The 3D board is not available.", error);
    fresh?.destroy();
    find("[data-real]").replaceChildren();
    find('[data-toggle="deep"]').hidden = find("[data-looks]").hidden = true;
    settings.deep = false; // Not remembered: next time it may work.
  }
  frame.classList.remove("is-dressing");
  raising = null;
  render();
}
function lowerStage() {
  board.attach(null);
  stage?.destroy();
  stage = null;
  find("[data-real]").replaceChildren();
  /* Phones take the graphics away from pages in the background. Build it again, but not for ever. */
  losses += 1;
  if (losses > 3) settings.deep = false;
  render();
}
calm.addEventListener("change", () => { if (stage) stage.calm = calm.matches; });

/* The suits of the Italian cards. Who has not picked one gets a suit the other does not have. */
function suitsNow() {
  const { white: mine, black: theirs } = state.suits;
  const white = mine ?? (theirs === "denari" ? "coppe" : "denari");
  return { white, black: theirs ?? (white === "bastoni" ? "spade" : "bastoni") };
}
let offeredSuit = false;
function dealSuits() {
  if (settings.look !== "carte" || !settings.deep) return;
  /* The suit somebody likes to play goes along to their next game. */
  if (settings.suit && !offeredSuit && state.suits[seat] === null && state.status !== "cancelled") {
    offeredSuit = true;
    send("suit", { suit: settings.suit });
  }
  const { white, black } = suitsNow();
  if (stage && (stage.suits.white !== white || stage.suits.black !== black)) dressUp(settings.look, settings.flavour);
}

/* Flat or 3D, as the settings and the way of sitting want it. */
function chooseBoard(isFace) {
  const wanted = settings.deep && canBeReal && !isFace;
  if (wanted && !stage) raising ??= raiseStage();
  const real = wanted && Boolean(stage);
  find("[data-stage]").classList.toggle("is-3d", real);
  if (real && board.stage !== stage) {
    stage.resize();
    board.attach(stage);
  } else if (!real && board.stage) board.attach(null);
}

const uciMove = (uci) => ({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });

function askPromotion(from, to) {
  const picker = find("[data-promotion]");
  picker.replaceChildren(
    ...["q", "n", "r", "b"].map((type) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = `piece-${chess.turn()}`;
      button.setAttribute("aria-label", texts.pieces[type]);
      button.append(pieceImage(type));
      button.addEventListener("click", () => {
        picker.hidden = true;
        play(from + to + type);
      });
      return button;
    }),
  );
  picker.hidden = false;
  picker.firstChild.focus();
}

function play(uci) {
  if (mayMove()) commit(uci);
}
function commit(uci) {
  viewing = null;
  const ply = state.moves.length;
  const mover = turn();
  const now = clocks();
  played.push(chess.move(uciMove(uci)));
  state.moves.push(uci);
  if (state.clock) {
    if (state.clock.running) now[mover] += increment;
    state.clock = { ...now, running: ply + 1 >= 2 && other(mover) !== bot?.seat ? other(mover) : null };
    receivedAt = performance.now();
  }
  sending = { move: uci, ply };
  render();
  send("move", sending);
}

/* --- The computer -------------------------------------------------------------

   It thinks on this phone (bot.js) and its moves go to the server like any others. */

const asGame = () => ({ moves: [...state.moves] });
let bot = null;
if (root.dataset.bot && seat) {
  const { Bot } = await import(root.dataset.botSrc);
  bot = new Bot({ address: root.dataset.brainSrc, bot: JSON.parse(root.dataset.bot), seat: other(seat), bubble: find("[data-bubble]"), play: commit });
}
const tellBot = () => bot?.follow({ game: asGame(), history: played, turn: turn(), playing: state.status === "playing", ready: !sending });

async function showHint(button) {
  if (!mayMove()) return;
  button.disabled = true;
  const ply = state.moves.length;
  setStatus(texts.thinking);
  const uci = await bot.advise(asGame()).catch(() => null);
  button.disabled = false;
  if (!uci || ply !== state.moves.length || !mayMove()) return;
  await send("hint");
  const [from, to] = [uci.slice(0, 2), uci.slice(2, 4)];
  setStatus(say("hint", { piece: texts.pieces[chess.get(from).type], from, to }));
  board.select(from, [to]);
}
async function askBotForDraw() {
  if (await bot.wantsDraw(asGame(), turn()).catch(() => false)) send("draw");
  else bot.tell(texts.no_draw);
}

/* --- Talking to the server -------------------------------------------------- */

async function request(path, options) {
  const response = await fetch(url + path, { ...options, headers: { Accept: "application/json" } });
  if (response.status === 204) return null;
  if (!response.headers.get("Content-Type")?.includes("application/json")) {
    /* Signed out, or no longer in the group. Asking again would not help. */
    if (response.status < 500) throw new Error("reload");
    throw new Error("server");
  }
  return response.json();
}

async function send(action, fields = {}) {
  try {
    const answer = await request(`/${action}`, { method: "POST", body: new URLSearchParams(fields) });
    offline = false;
    if (action === "move") sending = null;
    receive(answer, action === "move");
    if (answer.message) setStatus(answer.message);
  } catch (error) {
    if (failed(error)) return;
    /* Moves carry their number, so sending one twice is harmless. */
    if (action === "move") setTimeout(() => send(action, fields), 1500);
  }
}

function failed(error) {
  offline = true;
  setStatus(error.message === "reload" ? texts.reload : texts.offline);
  return error.message === "reload";
}

function receive(next, force = false) {
  if (!next || next.id !== state.id || (!force && next.version <= state.version)) return;
  if (next.version < state.version) return;
  if (state.status === "waiting" && next.status === "playing") {
    /* The other chair is taken. The page brings the name, rating and stakes. */
    location.reload();
    return;
  }
  if (sending && next.moves.length <= sending.ply && next.status === "playing") return;
  const before = state.moves.length;
  state = next;
  receivedAt = performance.now();
  if (state.moves.length > before && viewing !== null && state.status === "playing") viewing = null;
  render();
}

async function refresh() {
  try {
    const answer = await request(`/state?v=${state.version}`);
    if (offline) {
      offline = false;
      render();
    }
    receive(answer);
  } catch (error) {
    return failed(error);
  }
  return false;
}

/* Hosted, the server pushes changes through a socket. Elsewhere the page asks often,
   which costs nothing on a local network. */
let socket = null;
let socketFailures = 0;
function connect() {
  const address = new URL(`${url}/live`, location.href);
  address.protocol = address.protocol === "https:" ? "wss:" : "ws:";
  const current = new WebSocket(address);
  current.addEventListener("open", () => {
    socket = current;
    socketFailures = 0;
    refresh();
  });
  current.addEventListener("message", (event) => {
    if (event.data === "changed") refresh();
    else receive(JSON.parse(event.data));
  });
  current.addEventListener("close", () => {
    socket = null;
    socketFailures += 1;
    if (!isSettled()) setTimeout(connect, Math.min(30000, 1000 * 2 ** socketFailures));
  });
}

const openedAt = performance.now();
const isSettled = () =>
  state.status === "cancelled" || (state.status === "finished" && (state.rematch_id || performance.now() - openedAt > 3600000));
function pause() {
  if (socket) return 20000;
  const hosted = root.dataset.live ? 4 : 1;
  if (document.hidden) return 5000 * hosted;
  if (state.status !== "playing") return 2000 * hosted;
  return (mayMove() && seat !== "" ? 1500 : 500) * hosted;
}
async function poll() {
  if (!sending && (await refresh())) return;
  if (!isSettled()) setTimeout(poll, pause());
}

/* --- Clocks ------------------------------------------------------------------ */

function clocks() {
  if (!state.clock) return {};
  const passed = performance.now() - receivedAt;
  return Object.fromEntries(
    sides.map((side) => [side, Math.max(0, state.clock[side] - (state.clock.running === side ? passed : 0))]),
  );
}
function clockText(ms) {
  if (ms < 20000) return (Math.floor(ms / 100) / 10).toFixed(1);
  const seconds = Math.ceil(ms / 1000);
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}
let flagAsked = 0;
let warned = false;
function tick() {
  if (!state.clock) return;
  const left = clocks();
  const { running } = state.clock;
  for (const side of sides) {
    const node = find(`[data-clock="${side}"]`);
    node.textContent = clockText(left[side]);
    node.classList.toggle("is-running", state.status === "playing" && running === side);
    node.classList.toggle("is-low", left[side] < 20000);
  }
  if (state.status !== "playing" || !running) return;
  if (left[running] < 10000 && !warned && (seat === running || seat === "both")) {
    warned = true;
    sounds.play("warn");
  }
  if (left[running] === 0 && !sending && performance.now() - flagAsked > 1000) {
    flagAsked = performance.now();
    send("flag");
  }
}

/* --- Drawing the page --------------------------------------------------------- */

/* Make the local game match the server's list of moves. */
function catchUp() {
  const same = played.findIndex((move, index) => move.lan !== state.moves[index]);
  while (same >= 0 && played.length > same) {
    chess.undo();
    played.pop();
  }
  for (const uci of state.moves.slice(played.length)) played.push(chess.move(uciMove(uci)));
}

function setStatus(text) {
  find("[data-status]").textContent = text;
}

function statusText() {
  if (viewing !== null) return say("review", { move: Math.ceil(viewing / 2) });
  if (state.status === "waiting") return texts.waiting;
  if (state.status === "cancelled") return state.reason === "declined" ? texts.declined : texts.cancelled;
  if (state.status === "finished") return "";
  const mover = turn();
  if (seat === mover) return chess.inCheck() ? texts.your_check : texts.you_move;
  const thinking = say("they_move", { name: names[mover] });
  return seat ? thinking : `${texts.watching}. ${thinking}`;
}

function flippedNow() {
  let flipped = seat === "black";
  if (seat === "both" && settings.table === "pass" && state.status === "playing") flipped = turn() === "black";
  return flipped !== settings.flip;
}

let ended = state.status === "finished";
/* Animations keep up with fast games. */
function hurry() {
  if (!state.clock || state.status !== "playing") return 1;
  const left = Math.min(...Object.values(clocks()));
  return left < 20000 ? 0.5 : left < 60000 ? 0.75 : 1;
}

function render() {
  catchUp();
  const history = played;
  const ply = viewing ?? history.length;
  const move = history[ply - 1];
  const shown = ply === history.length ? chess : new Chess(ply ? history[ply - 1].after : undefined);
  const position = new Map();
  for (const row of shown.board()) for (const piece of row) if (piece) position.set(piece.square, piece);

  const isFace = seat === "both" && settings.table === "face" && state.status === "playing";
  chooseBoard(isFace);
  const forward = shownPly >= 0 && ply === shownPly + 1;
  const flipped = flippedNow();
  board.flip(flipped, forward && settings.table === "pass" ? 0.9 : 0);
  const top = find(`[data-bar="${flipped ? "white" : "black"}"]`);
  const bottom = find(`[data-bar="${flipped ? "black" : "white"}"]`);
  if (top.parentNode !== find("[data-bars-top]")) {
    find("[data-bars-top]").replaceChildren(top);
    find("[data-bars-bottom]").replaceChildren(bottom);
  }
  const king = [...position.values()].find((piece) => piece.type === "k" && piece.color === shown.turn());
  const loser = state.result && state.result !== "draw" && viewing === null ? other(state.result)[0] : null;
  /* The board knows a mate before the server has answered. Everybody else ends games by hand. */
  const over = viewing === null && (state.status === "finished" || chess.isGameOver());
  const winner = chess.isCheckmate() ? other(turn())[0] : state.result && state.result !== "draw" ? state.result[0] : null;
  board.show(position, {
    key: `${ply} ${move?.lan} ${over}`,
    lastMove: move ? [move.from, move.to] : [],
    move: forward ? move : null,
    check: shown.inCheck() ? king.square : null,
    fallen: loser && [...position.values()].find((piece) => piece.type === "k" && piece.color === loser).square,
    start: ply === 0 && state.status === "playing",
    ending: over && !ended ? { winner } : null,
    hurry: hurry(),
  });
  ended ||= over;
  if (!board.stage && shownPly >= 0 && ply > shownPly && move) moveSound(move.san);
  shownPly = ply;

  root.classList.toggle("is-face", isFace);
  root.classList.toggle("is-playing", state.status === "playing");
  root.classList.toggle("is-interactive", mayMove());
  find('[data-toggle="deep"]').setAttribute("aria-pressed", settings.deep && !isFace);

  drawTaken(history.slice(0, ply));
  drawMoves(history, ply);
  drawActions(history.length);
  drawEnd();
  if (!offline) setStatus(statusText());
  document.title = `${seat && seat !== "both" && mayMove() ? "● " : ""}${names.white ?? "?"} – ${names.black ?? "?"}`;
  tick();
  stayAwake();
  dealSuits();
  tellBot();
}

const worth = { p: 1, n: 3, b: 3, r: 5, q: 9 };
function drawTaken(history) {
  const lead = { white: 0, black: 0 };
  const taken = { white: [], black: [] };
  for (const move of history) {
    const side = move.color === "w" ? "white" : "black";
    if (move.captured) {
      taken[side].push(move.captured);
      lead[side] += worth[move.captured];
    }
    if (move.promotion) lead[side] += worth[move.promotion] - 1;
  }
  for (const side of sides) {
    const ahead = lead[side] - lead[other(side)];
    find(`[data-taken="${side}"]`).replaceChildren(
      ...taken[side].sort((a, b) => worth[a] - worth[b]).map((type) => {
        const image = pieceImage(type);
        image.classList.add(side === "white" ? "piece-b" : "piece-w");
        return image;
      }),
      ahead > 0 ? `+${ahead}` : "",
    );
  }
}

let drawnMoves = "";
function drawMoves(history, ply) {
  const list = find("[data-moves]");
  const signature = state.moves.join(" ");
  if (signature !== drawnMoves) {
    drawnMoves = signature;
    const rows = [];
    history.forEach((move, index) => {
      if (index % 2 === 0) rows.push(document.createElement("li"));
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = move.san;
      button.dataset.ply = index + 1;
      rows.at(-1).append(button);
    });
    list.replaceChildren(...rows);
  }
  for (const button of list.querySelectorAll("button")) {
    const current = Number(button.dataset.ply) === ply;
    button.classList.toggle("is-current", current);
    if (current) list.scrollTop = button.offsetTop - list.clientHeight / 2;
  }
}

function drawActions(ply) {
  const playing = state.status === "playing";
  findAll("[data-while-playing]").forEach((node) => { node.hidden = !playing; });
  findAll("[data-before-start]").forEach((node) => { node.hidden = ply >= 2; });
  findAll("[data-after-start]").forEach((node) => { node.hidden = ply < 2; });
  const undo = find('[data-do="undo"]');
  if (undo) undo.disabled = !ply || Boolean(sending) || (bot && !state.moves[bot.seat === "white" ? 1 : 0]);
  const hint = find("[data-hint]");
  if (hint) hint.disabled = !mayMove();
  const helped = find("[data-helped]");
  if (helped) {
    helped.hidden = !state.helped;
    find("[data-unhelped]").hidden = state.helped;
  }
  const drawButton = find('[data-ask="draw"]');
  if (drawButton) drawButton.disabled = Boolean(state.draw_offer);
  const offer = find("[data-offer]");
  offer.hidden = !(playing && state.draw_offer);
  if (state.draw_offer) {
    const mine = state.draw_offer === seat;
    find("[data-offer-text]").textContent = mine ? texts.offered : say("drawer", { name: names[state.draw_offer] });
    offer.querySelector(".button-row").hidden = mine || !seat;
  }
  if (state.status === "cancelled") find(".play-waiting")?.remove();
}

let curtain = null; // The timer that keeps the result back while the last move plays.
let celebrated = state.status === "finished";
function drawEnd() {
  const card = find("[data-end]");
  const over = state.status === "finished";
  card.hidden = !over || curtain !== null;
  root.classList.toggle("is-over", over);
  if (!over) return;
  find("[data-end-title]").textContent =
    state.result === "draw" ? texts.draw : say("wins", { name: names[state.result] });
  find("[data-end-reason]").textContent = texts.reasons[state.reason] ?? "";
  const ratings = find("[data-end-ratings]");
  ratings.replaceChildren();
  if (state.rating) {
    for (const side of sides) {
      const rating = state.rating[side];
      if (!rating) continue;
      const line = document.createElement("p");
      const name = document.createElement("span");
      name.textContent = names[side];
      const total = document.createElement("b");
      total.className = "numeral";
      total.textContent = rating.after;
      const change = document.createElement("span");
      change.className = `delta ${rating.delta > 0 ? "delta-up" : rating.delta < 0 ? "delta-down" : "delta-flat"}`;
      change.textContent = rating.delta > 0 ? `▲ +${rating.delta}` : rating.delta < 0 ? `▼ ${rating.delta}` : "—";
      line.append(name, total, change);
      ratings.append(line);
    }
  } else if (state.pending) ratings.textContent = texts.pending;
  else if (texts.practice) ratings.textContent = state.result === seat && !state.helped ? texts.crown : texts.practice;
  const rematch = find("[data-rematch] span");
  if (rematch && state.rematch_id) {
    const winner = state.result === "draw" ? null : state.result;
    if (!askedRematch) rematch.textContent = say("rematch_wanted", { name: names[seat === "both" ? other(winner ?? "white") : other(seat)] });
  }
  if (celebrated) return;
  celebrated = true;
  if (state.result !== "draw") bot?.say(state.result === bot.seat ? "wins" : "loses");
  if (board.stage && !board.stage.calm) {
    /* First the king falls. The verdict can wait for that. */
    card.hidden = true;
    curtain = setTimeout(() => {
      curtain = null;
      card.hidden = false;
      card.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }, state.result === "draw" ? 2200 : 4000);
    return;
  }
  const won = state.result === seat || (seat !== "white" && seat !== "black" && state.result !== "draw");
  if (won) confetti();
  sounds.play("win");
  card.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

function confetti() {
  if (calm.matches) return;
  const box = document.createElement("div");
  box.className = "play-confetti";
  box.setAttribute("aria-hidden", "true");
  for (let i = 0; i < 36; i += 1) {
    const bit = document.createElement("i");
    bit.textContent = "♟♞♝♜♛♚☕"[i % 7];
    bit.style.cssText = `left:${Math.random() * 100}%;--turn:${Math.random() * 900 - 450}deg;--drift:${Math.random() * 30 - 15}vw;animation-delay:${Math.random() * 0.7}s;font-size:${1 + Math.random() * 1.4}rem`;
    box.append(bit);
  }
  document.body.append(box);
  setTimeout(() => box.remove(), 4500);
}

let wakeLock = null;
async function stayAwake() {
  const wanted = state.status === "playing" && seat && !document.hidden;
  if (wanted && !wakeLock && navigator.wakeLock) {
    wakeLock = "asking";
    try {
      wakeLock = await navigator.wakeLock.request("screen");
      wakeLock.addEventListener("release", () => { wakeLock = null; });
    } catch {
      wakeLock = null;
    }
  } else if (!wanted && wakeLock?.release) wakeLock.release();
}

/* --- Buttons --------------------------------------------------------------------- */

function look(ply) {
  const last = state.moves.length;
  viewing = ply >= last ? null : Math.max(0, ply);
  render();
}
const step = {
  first: () => look(0),
  back: () => look((viewing ?? state.moves.length) - 1),
  next: () => look((viewing ?? state.moves.length) + 1),
  last: () => look(Infinity),
};

let askedRematch = false;
root.addEventListener("click", (event) => {
  const button = event.target.closest("button");
  if (!find("[data-promotion]").contains(event.target) && !button?.dataset.square) find("[data-promotion]").hidden = true;
  if (!button) return;
  const { dataset } = button;
  if (dataset.do) send(dataset.do);
  if (dataset.step) step[dataset.step]();
  if (dataset.ply) look(Number(dataset.ply));
  if (dataset.ask) find(`[data-dialog="${dataset.ask}"]`).showModal();
  if ("looks" in dataset) {
    wantReal();
    showLooks();
    find('[data-dialog="looks"]').showModal();
  }
  if (dataset.suit) {
    const { color } = button.closest("[data-suits]").dataset;
    if (seat !== "both") settings.suit = dataset.suit;
    state.suits = { ...state.suits, [color]: dataset.suit };
    offeredSuit = true;
    send("suit", { suit: dataset.suit, color });
    dressUp("carte", settings.look === "carte" ? settings.flavour : "osteria");
  }
  if (dataset.flavour) dressUp(button.closest("[data-look]").dataset.look, dataset.flavour);
  if (dataset.toggle) {
    /* Face to face needs the flat board, so asking for 3D there means passing the phone. */
    if (dataset.toggle === "deep" && button.getAttribute("aria-pressed") === "false") wantReal();
    else settings[dataset.toggle] = !settings[dataset.toggle];
    remember();
    showToggles();
    render();
  }
  if ("rematch" in dataset) startRematch();
  if ("hint" in dataset) showHint(button);
});

function wantReal() {
  settings.deep = true;
  if (root.classList.contains("is-face")) {
    settings.table = "pass";
    find('[name="table-mode"][value="pass"]').checked = true;
  }
  remember();
  render();
}
function showLooks() {
  const suits = suitsNow();
  for (const row of findAll("[data-suits]")) {
    row.querySelectorAll("button").forEach((button) => button.setAttribute("aria-pressed", settings.look === "carte" && button.dataset.suit === suits[row.dataset.color]));
  }
  for (const card of findAll("[data-look]")) {
    const current = card.dataset.look === settings.look;
    card.classList.toggle("is-current", current);
    card.querySelectorAll(".play-flavours button").forEach((button) => button.setAttribute("aria-pressed", current && button.dataset.flavour === settings.flavour));
    if (!current) continue;
    card.querySelectorAll("[data-picture]").forEach((picture) => { picture.hidden = picture.dataset.picture !== settings.flavour; });
    card.firstElementChild.dataset.flavour = settings.flavour;
  }
}
async function dressUp(look, flavour) {
  Object.assign(settings, { look, flavour });
  remember();
  showLooks();
  if (raising) await raising;
  const frame = find("[data-stage]");
  frame.classList.add("is-dressing");
  try {
    await stage?.dress(settings.look, settings.flavour, suitsNow());
  } catch {
    setStatus(texts.offline);
  }
  frame.classList.remove("is-dressing");
}

async function startRematch() {
  askedRematch = true;
  try {
    const answer = await request("/rematch", { method: "POST" });
    if (answer.rematch_id && !answer.message) location.assign(url.replace(/\d+$/, answer.rematch_id));
    else setStatus(answer.message ?? "");
  } catch (error) {
    failed(error);
  }
  askedRematch = false;
}

find('[data-dialog="resign"]').addEventListener("close", (event) => {
  if (event.target.returnValue) send("resign", { color: event.target.returnValue });
  event.target.returnValue = "";
});
find('[data-dialog="draw"]').addEventListener("close", (event) => {
  if (event.target.returnValue) {
    if (bot) askBotForDraw();
    else send("draw");
  }
  event.target.returnValue = "";
});
findAll('[name="table-mode"]').forEach((input) => {
  input.checked = input.value === settings.table;
  input.addEventListener("change", () => {
    settings.table = input.value;
    remember();
    render();
  });
});
function showToggles() {
  for (const name of ["flip", "sound"]) find(`[data-toggle="${name}"]`).setAttribute("aria-pressed", settings[name]);
}
document.addEventListener("keydown", (event) => {
  if (event.target.closest?.("input, dialog")) return;
  if (event.key === "ArrowLeft") step.back();
  if (event.key === "ArrowRight") step.next();
});
document.addEventListener("visibilitychange", () => {
  if (document.hidden) return;
  stayAwake();
  if (!sending) refresh();
});

showToggles();
if (!canBeReal) find('[data-toggle="deep"]').hidden = find("[data-looks]").hidden = true;
render();
setInterval(tick, 100);
if (root.dataset.live && !isSettled()) connect();
if (!isSettled()) setTimeout(poll, pause());
