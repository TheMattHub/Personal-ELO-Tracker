/* One game on the board. The server is the referee: this page shows its state, plays the
   player's own moves at once, and puts them back if the server disagrees. */

import { Chess } from "./chess-1.4.0.js";

const root = document.querySelector("[data-play-game]");
const { Board, pieceImage } = await import(root.dataset.boardSrc);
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

const settings = { flip: false, deep: false, sound: true, table: "face" };
try {
  Object.assign(settings, JSON.parse(localStorage.getItem("play")), { flip: false });
} catch { /* Private windows may refuse. The defaults are fine. */ }
function remember() {
  try {
    localStorage.setItem("play", JSON.stringify(settings));
  } catch { /* See above. */ }
}

let audio = null;
document.addEventListener("pointerdown", () => {
  audio ??= new (window.AudioContext || window.webkitAudioContext)();
  audio.resume();
});
/* A knock on wood: short, filtered noise. */
function knock(pitch, delay = 0, loudness = 0.5) {
  if (!settings.sound || !audio || audio.state !== "running") return;
  const length = audio.sampleRate * 0.07;
  const buffer = audio.createBuffer(1, length, audio.sampleRate);
  const samples = buffer.getChannelData(0);
  for (let i = 0; i < length; i += 1) samples[i] = (Math.random() * 2 - 1) * (1 - i / length) ** 6;
  const source = new AudioBufferSourceNode(audio, { buffer });
  const filter = new BiquadFilterNode(audio, { type: "bandpass", frequency: pitch, Q: 3 });
  const gain = new GainNode(audio, { gain: loudness * 4 });
  source.connect(filter).connect(gain).connect(audio.destination);
  source.start(audio.currentTime + delay);
}
function moveSound(notation) {
  knock(notation.includes("x") ? 420 : 760);
  if (notation.includes("x")) knock(900, 0.05);
  if (/[+#]/.test(notation)) knock(1500, 0.11, 0.7);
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
  if (!mayMove()) return;
  const ply = state.moves.length;
  const mover = turn();
  const now = clocks();
  played.push(chess.move(uciMove(uci)));
  state.moves.push(uci);
  if (state.clock) {
    if (state.clock.running) now[mover] += increment;
    state.clock = { ...now, running: ply + 1 >= 2 ? other(mover) : null };
    receivedAt = performance.now();
  }
  sending = { move: uci, ply };
  render();
  send("move", sending);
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
    [0, 0.15, 0.3].forEach((delay) => knock(1100, delay));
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

function render() {
  catchUp();
  const history = played;
  const ply = viewing ?? history.length;
  const move = history[ply - 1];
  const shown = ply === history.length ? chess : new Chess(ply ? history[ply - 1].after : undefined);
  const position = new Map();
  for (const row of shown.board()) for (const piece of row) if (piece) position.set(piece.square, piece);

  const flipped = flippedNow();
  board.flip(flipped);
  const top = find(`[data-bar="${flipped ? "white" : "black"}"]`);
  const bottom = find(`[data-bar="${flipped ? "black" : "white"}"]`);
  if (top.parentNode !== find("[data-bars-top]")) {
    find("[data-bars-top]").replaceChildren(top);
    find("[data-bars-bottom]").replaceChildren(bottom);
  }
  const king = [...position.values()].find((piece) => piece.type === "k" && piece.color === shown.turn());
  const loser = state.result && state.result !== "draw" && viewing === null ? other(state.result)[0] : null;
  board.show(position, {
    lastMove: move ? [move.from, move.to] : [],
    check: shown.inCheck() ? king.square : null,
    fallen: loser && [...position.values()].find((piece) => piece.type === "k" && piece.color === loser).square,
  });
  if (shownPly >= 0 && ply > shownPly && move) moveSound(move.san);
  shownPly = ply;

  const isFace = seat === "both" && settings.table === "face" && state.status === "playing";
  root.classList.toggle("is-face", isFace);
  root.classList.toggle("is-playing", state.status === "playing");
  root.classList.toggle("is-interactive", mayMove());
  find("[data-board]").classList.toggle("is-deep", settings.deep && !isFace);
  find('[data-toggle="deep"]').hidden = isFace;

  drawTaken(history.slice(0, ply));
  drawMoves(history, ply);
  drawActions(history.length);
  drawEnd();
  if (!offline) setStatus(statusText());
  document.title = `${seat && seat !== "both" && mayMove() ? "● " : ""}${names.white ?? "?"} – ${names.black ?? "?"}`;
  tick();
  stayAwake();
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
  if (undo) undo.disabled = !ply || Boolean(sending);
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

let celebrated = state.status === "finished";
function drawEnd() {
  const card = find("[data-end]");
  const over = state.status === "finished";
  card.hidden = !over;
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
  const rematch = find("[data-rematch] span");
  if (rematch && state.rematch_id) {
    const winner = state.result === "draw" ? null : state.result;
    if (!askedRematch) rematch.textContent = say("rematch_wanted", { name: names[seat === "both" ? other(winner ?? "white") : other(seat)] });
  }
  if (!celebrated) {
    celebrated = true;
    const won = state.result === seat || (seat !== "white" && seat !== "black" && state.result !== "draw");
    if (won) confetti();
    knock(300, 0.1, 1);
    knock(220, 0.3, 1);
    card.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }
}

function confetti() {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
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
  if (dataset.toggle) {
    settings[dataset.toggle] = !settings[dataset.toggle];
    remember();
    showToggles();
    render();
  }
  if ("rematch" in dataset) startRematch();
});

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
  if (event.target.returnValue) send("draw");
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
  findAll("[data-toggle]").forEach((button) => button.setAttribute("aria-pressed", settings[button.dataset.toggle]));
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
render();
setInterval(tick, 100);
if (root.dataset.live && !isSettled()) connect();
if (!isSettled()) setTimeout(poll, pause());
