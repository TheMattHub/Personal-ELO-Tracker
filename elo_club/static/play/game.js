/* One game on the board. The server is the referee: this page shows its state, plays the
   player's own moves at once, and puts them back if the server disagrees. */

const root = document.querySelector("[data-play-game]");
const parts = JSON.parse(root.dataset.parts);
const [{ Board, pieceImage }, { Sounds }, { Game, piecesOf, squareName }] = await Promise.all([root.dataset.boardSrc, root.dataset.soundsSrc, root.dataset.rulesSrc].map((src) => import(src)));
const find = (selector) => root.querySelector(selector);
const findAll = (selector) => [...root.querySelectorAll(selector)];

const texts = JSON.parse(root.dataset.texts);
const names = JSON.parse(root.dataset.names);
const { seat, url } = root.dataset;
/* Braccio Mente: "mente" calls a piece, "braccio" moves it, "both" holds the phone for everyone. */
const { role } = root.dataset;
const chairs = JSON.parse(root.dataset.chairs ?? "{}");
const increment = Number(root.dataset.increment) * 1000;
const say = (key, values = {}) => texts[key].replace(/\{(\w+)\}/g, (_, name) => values[name] ?? "");

let state = JSON.parse(root.dataset.state);
let receivedAt = performance.now();
let sending = null; // The move on its way to the server.
let offline = false;
let viewing = null; // The move being looked back at, or null for the current position.
let shownPly = -1;
const { variant } = state;
const game = new Game(variant, state.start);
let unfinished = null; // In duck chess: the move that still waits for its duck, as { uci, position, change }.

const sides = ["white", "black"];
const other = (side) => (side === "white" ? "black" : "white");
const sideOf = (color) => (color === "w" ? "white" : "black");
const turn = () => game.turn;
const mayAct = () => state.status === "playing" && !sending && viewing === null && (seat === "both" || seat === turn());
const mayMove = () => mayAct() && (!state.team || (Boolean(state.called) && role !== "mente"));
const mayCall = () => mayAct() && state.team && !state.called && role !== "braccio";
/* The kind of piece a legal move uses. */
const kindOf = (move) => move.drop ?? piecesOf(game.position).get(move.from).type;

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
function moveSound({ notation, captured, blast }) {
  sounds.play(blast.length ? "boom" : captured ? "hit" : "step");
  if (/[+#]/.test(notation)) sounds.play("check", { delay: 0.12 });
}

/* --- Board ----------------------------------------------------------------- */

const ZONES = {
  kingofthehill: { kind: "hill", squares: ["d4", "e4", "d5", "e5"] },
  racingkings: { kind: "finish", squares: [..."abcdefgh"].map((file) => `${file}8`) },
};
const isMine = (square) => {
  const piece = piecesOf(game.position).get(square);
  return Boolean(piece) && piece.color !== "d" && sideOf(piece.color) === turn();
};
const board = new Board(find("[data-board]"), {
  zone: ZONES[variant],
  targets(square) {
    if (!mayMove() || unfinished || !isMine(square)) return null;
    if (state.team && piecesOf(game.position).get(square).type !== state.called) return null;
    return [...new Set(game.legal().filter((move) => move.from === square).map((move) => move.to))];
  },
  onMove(from, to) {
    const kinds = game.legal().filter((move) => move.from === from && move.to === to).map((move) => move.promotion);
    if (kinds[0]) askPromotion(from, to, kinds);
    else play(from + to);
  },
  describe(square, piece) {
    if (!piece) return `${square}, ${texts.empty}`;
    if (piece.type === "duck") return `${square}, ${texts.pieces.duck}`;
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
  /* The page starts anew when a team is complete, so the 3D board can wait for that. */
  const wanted = settings.deep && canBeReal && !isFace && !(state.team && state.status === "waiting");
  if (wanted && !stage) raising ??= raiseStage();
  const real = wanted && Boolean(stage);
  find("[data-stage]").classList.toggle("is-3d", real);
  if (real && board.stage !== stage) {
    stage.resize();
    board.attach(stage);
  } else if (!real && board.stage) board.attach(null);
}

function askPromotion(from, to, kinds) {
  const picker = find("[data-promotion]");
  picker.replaceChildren(
    ...["q", "n", "r", "b", "k"].filter((type) => kinds.includes(type)).map((type) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = `piece-${turn()[0]}`;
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
  if (variant === "duck" && !uci.includes("@") && needsDuck(uci)) return;
  commit(uci);
}
function commit(uci) {
  viewing = null;
  const ply = state.moves.length;
  const mover = turn();
  const now = clocks();
  if (!game.play(uci)) return;
  unfinished = null;
  state.called = null;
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

/* Duck chess: show the move, then ask where the duck goes. Taking the king needs no duck. */
function needsDuck(uci) {
  const position = game.position.copy();
  const move = position.parse(uci);
  position.apply(move);
  if (position.goal()) return false;
  unfinished = { uci, position, change: game.describe(game.position, position, move, uci, "") };
  render();
  return true;
}
function askForDuck() {
  const { uci, position, change } = unfinished;
  const free = position.board.flatMap((piece, square) => (piece === " " ? [squareName(square)] : []));
  board.ask(free, (square) => play(`${uci}@${square}`), (square) => {
    /* Tapping the piece again takes the move back. */
    if (square === change.to) {
      unfinished = null;
      render();
    } else setStatus(texts.duck_there);
    return true;
  });
}

/* Crazyhouse: the pieces next to a name can be dropped. */
function drawPockets(position) {
  if (variant !== "crazyhouse") return;
  for (const side of sides) {
    const pocket = position.pockets[side === "white" ? 0 : 1];
    const usable = mayMove() && turn() === side;
    const allowed = (kind) => usable && (!state.team || state.called === kind);
    find(`[data-pocket="${side}"]`).replaceChildren(...[..."pnbrq"].map((kind) => {
      const count = [...pocket].filter((one) => one === kind).length;
      const button = document.createElement("button");
      button.type = "button";
      button.className = `piece-${side[0]}`;
      button.disabled = !count || !allowed(kind);
      button.classList.toggle("is-empty", !count);
      button.setAttribute("aria-label", `${say("drop", { piece: texts.pieces[kind] })} (${count})`);
      button.append(pieceImage(kind));
      if (count > 1) button.append(Object.assign(document.createElement("b"), { textContent: count }));
      button.addEventListener("click", () => takeFromPocket(button, kind));
      return button;
    }));
  }
}
function takeFromPocket(button, kind) {
  const again = button.classList.contains("is-selected");
  findAll("[data-pocket] .is-selected").forEach((node) => node.classList.remove("is-selected"));
  if (again || !mayMove()) {
    board.select(null);
    return;
  }
  button.classList.add("is-selected");
  sounds.play("pick");
  board.ask(game.legal().filter((move) => move.drop === kind).map((move) => move.to), (square) => play(`${kind.toUpperCase()}@${square}`), () => {
    button.classList.remove("is-selected");
    return false;
  });
}

/* --- Braccio Mente ----------------------------------------------------------- */

const capital = (word) => word[0].toUpperCase() + word.slice(1);
const actor = (part) => chairs[part === "mente" ? turn() : `${turn()}_partner`];
function call(piece) {
  if (!mayCall()) return;
  state.called = piece;
  render();
  send("call", { piece, ply: state.moves.length });
}
/* The buttons of the Mente, and what everybody hears. */
let heard = state.called;
function drawCall() {
  if (!state.team) return;
  const panel = find("[data-call]");
  const callable = mayCall() ? new Set(game.legal().map(kindOf)) : null;
  if (panel) {
    const key = callable && `${turn()} ${[...callable]}`;
    panel.hidden = !callable;
    if (callable && panel.dataset.key !== key) {
      panel.dataset.key = key;
      panel.replaceChildren(...[..."pnbrqk"].map((kind) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = `piece-${turn()[0]}`;
        button.disabled = !callable.has(kind);
        button.append(pieceImage(kind), Object.assign(document.createElement("span"), { textContent: capital(texts.pieces[kind]) }));
        button.addEventListener("click", () => call(kind));
        return button;
      }));
    }
  }
  const called = state.status === "playing" && viewing === null && !unfinished ? state.called : null;
  for (const side of sides) {
    const bubble = find(`[data-said="${side}"]`);
    bubble.hidden = !called || side !== turn();
    if (called) bubble.textContent = `${capital(texts.pieces[called])}!`;
    for (const part of ["", "_partner"]) {
      const acts = state.status === "playing" && side === turn() && Boolean(part) === Boolean(state.called);
      find(`[data-chair="${side}${part}"]`).classList.toggle("is-acting", acts);
    }
  }
  const squares = called ? [...new Set(game.legal().filter((move) => move.from && kindOf(move) === called).map((move) => move.from))] : [];
  board.offer(squares);
  if (called && called !== heard) {
    if (board.stage) board.stage.call(squares, `${capital(texts.pieces[called])}!`);
    else sounds.play("call");
  }
  heard = called;
}
function teamStatus() {
  const piece = texts.pieces[state.called];
  if (role === "both") return state.called ? say("moving", { name: actor("braccio"), piece }) : say("call_shared", { name: actor("mente") });
  if (seat === turn()) {
    if (role === "mente") return state.called ? say("moving", { name: actor("braccio"), piece }) : texts.call;
    return state.called ? say("your_piece", { piece: capital(piece) }) : say("hands_off", { name: actor("mente") });
  }
  return state.called ? say("moving", { name: actor("braccio"), piece }) : say("calling", { name: actor("mente") });
}

/* --- The computer -------------------------------------------------------------

   It thinks on this phone (bot.js) and its moves go to the server like any others. */

const asGame = () => ({ variant, start: state.start ?? undefined, moves: [...state.moves] });
let bot = null;
if (root.dataset.bot && seat) {
  const { Bot } = await import(root.dataset.botSrc);
  bot = new Bot({ address: root.dataset.brainSrc, bot: JSON.parse(root.dataset.bot), seat: other(seat), bubble: find("[data-bubble]"), play: commit });
}
const tellBot = () => bot?.follow({ game: asGame(), history: game.moves, turn: turn(), playing: state.status === "playing", ready: !sending });

async function showHint(button) {
  if (!mayMove()) return;
  button.disabled = true;
  const ply = state.moves.length;
  setStatus(texts.thinking);
  const uci = await bot.advise(asGame()).catch(() => null);
  button.disabled = false;
  if (!uci || ply !== state.moves.length || !mayMove()) return;
  await send("hint");
  /* On a phone the button is below the board. */
  find("[data-stage]").scrollIntoView({ block: "nearest", behavior: calm.matches ? "auto" : "smooth" });
  if (uci[1] === "@") {
    const kind = uci[0].toLowerCase();
    board.ask([uci.slice(2)], (square) => play(`${uci[0]}@${square}`));
    setStatus(say("hint_drop", { piece: texts.pieces[kind], to: uci.slice(2) }));
    return;
  }
  const [from, to, duck] = [uci.slice(0, 2), uci.slice(2, 4), uci.split("@")[1]];
  setStatus(say(duck ? "hint_duck" : "hint", { piece: texts.pieces[piecesOf(game.position).get(from).type], from, to, duck }));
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
    receive(answer, action === "move" || action === "call");
    if (answer.message) setStatus(answer.message);
  } catch (error) {
    if (failed(error)) return;
    /* Moves carry their number, so sending one twice is harmless. */
    if (action === "move" || action === "call") setTimeout(() => send(action, fields), 1500);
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
  if (state.status === "waiting" && next.team && next.version !== state.version) {
    location.reload(); // Somebody sat down or stood up.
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
  return ((mayMove() || mayCall()) && seat !== "" ? 1500 : 500) * hosted;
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
  const same = game.moves.findIndex((move, index) => move.uci !== state.moves[index]);
  while (same >= 0 && game.moves.length > same) game.undo();
  if (game.moves.length < state.moves.length || !mayMove()) unfinished = null;
  for (const uci of state.moves.slice(game.moves.length)) game.play(uci);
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
  if (unfinished) return texts.duck_now;
  if (state.team) return seat ? teamStatus() : `${texts.watching}. ${teamStatus()}`;
  if (seat === mover) return game.position.inCheck() ? texts.your_check : texts.you_move;
  const thinking = say("they_move", { name: names[mover] });
  return seat ? thinking : `${texts.watching}. ${thinking}`;
}

function flippedNow() {
  /* Both sides race the same way, so everybody sees the board from there. */
  if (variant === "racingkings") return settings.flip;
  let flipped = seat === "black";
  if (seat === "both" && (state.team || settings.table === "pass") && state.status === "playing") flipped = turn() === "black";
  return flipped !== settings.flip;
}

/* Endings after which no king has a reason to lie down. */
const STANDING = ["hill", "race", "all_gone", "stuck_wins"];
let ended = state.status === "finished";
/* Animations keep up with fast games. */
function hurry() {
  if (!state.clock || state.status !== "playing") return 1;
  const left = Math.min(...Object.values(clocks()));
  return left < 20000 ? 0.5 : left < 60000 ? 0.75 : 1;
}

function render() {
  catchUp();
  const history = game.moves;
  const ply = viewing ?? history.length;
  const half = unfinished && viewing === null;
  const move = half ? unfinished.change : history[ply - 1];
  const shown = half ? unfinished.position : game.positions[ply];
  const position = piecesOf(shown);

  const isFace = seat === "both" && !state.team && settings.table === "face" && state.status === "playing";
  chooseBoard(isFace);
  const step_ = half ? ply + 0.5 : ply;
  /* A move that was already on the board and now has its duck does not need to be played again. */
  const forward = shownPly >= 0 && (step_ === shownPly + 0.5 ? half : step_ === shownPly + 1);
  const flipped = flippedNow();
  board.flip(flipped, shownPly >= 0 && step_ > shownPly && (state.team || settings.table === "pass") ? 0.9 : 0);
  const top = find(`[data-bar="${flipped ? "white" : "black"}"]`);
  const bottom = find(`[data-bar="${flipped ? "black" : "white"}"]`);
  if (top.parentNode !== find("[data-bars-top]")) {
    find("[data-bars-top]").replaceChildren(top);
    find("[data-bars-bottom]").replaceChildren(bottom);
  }
  const kingOf = (color) => [...position].find(([, piece]) => piece.type === "k" && piece.color === color)?.[0] ?? null;
  /* The board knows a mate before the server has answered. Everybody else ends games by hand. */
  const end = viewing === null && !half ? (state.status === "finished" ? [state.reason, state.result] : game.ending()) : null;
  const over = Boolean(end);
  const [reason, result] = end ?? [];
  const winner = result && result !== "draw" ? result[0] : null;
  const toMove = shown.whiteToMove ? "w" : "b";
  board.show(position, {
    key: `${step_} ${move?.uci} ${over}`,
    lastMove: move ? [move.from, move.to].filter(Boolean) : [],
    move: forward ? move : null,
    check: shown.inCheck() ? kingOf(toMove) : null,
    checks: shown.checks ? shown.checks[toMove === "w" ? 1 : 0] : 0,
    fallen: winner && !STANDING.includes(reason) ? kingOf(winner === "w" ? "b" : "w") : null,
    start: ply === 0 && !half && state.status === "playing",
    ending: over && !ended ? { winner, reason } : null,
    hurry: hurry(),
  });
  ended ||= over;
  if (!board.stage && shownPly >= 0 && step_ > shownPly && move) moveSound(move);
  shownPly = step_;
  if (half) askForDuck();

  root.classList.toggle("is-face", isFace);
  root.classList.toggle("is-playing", state.status === "playing");
  root.classList.toggle("is-interactive", mayMove());
  find('[data-toggle="deep"]').setAttribute("aria-pressed", settings.deep && !isFace);

  drawTaken(history.slice(0, ply), shown);
  drawPockets(shown);
  drawMoves(history, ply);
  drawActions(history.length);
  drawEnd();
  drawCall();
  if (!offline) setStatus(statusText());
  document.title = `${seat && seat !== "both" && (mayMove() || mayCall()) ? "● " : ""}${names.white ?? "?"} – ${names.black ?? "?"}`;
  tick();
  stayAwake();
  dealSuits();
  tellBot();
}

const worth = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 0 };
function drawTaken(history, position) {
  if (variant === "crazyhouse") return;
  const taken = { white: [], black: [] };
  for (const move of history) for (const piece of move.taken) taken[other(sideOf(piece.color))].push(piece.type);
  const lead = { white: 0, black: 0 };
  for (const piece of piecesOf(position).values()) if (piece.color !== "d") lead[sideOf(piece.color)] += worth[piece.type];
  for (const side of sides) {
    const ahead = ["antichess", "horde"].includes(variant) ? 0 : lead[side] - lead[other(side)];
    /* A horde does not fit next to a name. */
    const many = taken[side].length > 16;
    const pieces = taken[side].sort((a, b) => worth[a] - worth[b]).slice(many ? -8 : 0).map((type) => {
      const image = pieceImage(type);
      image.classList.add(side === "white" ? "piece-b" : "piece-w");
      return image;
    });
    find(`[data-taken="${side}"]`).replaceChildren(many ? `${taken[side].length} ×` : "", ...pieces, ahead > 0 ? `+${ahead}` : "");
    if (position.checks) {
      const count = position.checks[side === "white" ? 0 : 1];
      const node = find(`[data-checks="${side}"]`);
      node.textContent = "⚡".repeat(count) + "·".repeat(3 - count);
      node.setAttribute("aria-label", say("checks", { count }));
    }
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
      button.textContent = move.notation.replace(/(.)@/, variant === "duck" ? "$1 🦆" : "$1@");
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
  if (undo) undo.disabled = (!ply && !state.called) || Boolean(sending) || (bot && !state.moves[bot.seat === "white" ? 1 : 0]);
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
    for (const side of ["white", "white_partner", "black", "black_partner"]) {
      const rating = state.rating[side];
      if (!rating) continue;
      const line = document.createElement("p");
      const name = document.createElement("span");
      name.textContent = chairs[side] ?? names[side];
      const total = document.createElement("b");
      total.className = "numeral";
      total.textContent = rating.after;
      const change = document.createElement("span");
      change.className = `delta ${rating.delta > 0 ? "delta-up" : rating.delta < 0 ? "delta-down" : "delta-flat"}`;
      change.textContent = rating.delta > 0 ? `▲ +${rating.delta}` : rating.delta < 0 ? `▼ ${rating.delta}` : "—";
      line.append(name, total, change);
      ratings.append(line);
    }
  } else if (texts.practice) ratings.textContent = state.result === seat && !state.helped ? texts.crown : texts.practice;
  else if (!state.rated) ratings.textContent = texts.casual;
  else if (state.pending) ratings.textContent = texts.pending;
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
  if (dataset.sit) send("sit", { chair: dataset.sit });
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
