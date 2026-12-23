/* The computer opponent's brain. It runs in a Web Worker on the player's phone, so thinking costs
   the server nothing and never freezes the board. Written for this app, without a chess library.

   Ask: { id, moves: ["e2e4", ...], level }. Answer: { id, move, score, depth }, with the score in
   hundredths of a pawn for the side that moves. The levels are in services/bots.py:
     depth, nodes, ms  how far, how many positions and how long to look at most
     noise             how far off its judgement of each move may be, in hundredths of a pawn
     blunder           how often it plays the first thing that comes to mind, from 0 to 1
     style             what it likes: { attack, trades, pawns, greed }, each around 0 to 3

   The server checks every move, so a mistake in here can lose a game but never break one. */

const createBrain = (random = Math.random) => {
  /* --- The board ----------------------------------------------------------------
     128 squares, 16 to a rank, so that `square & 0x88` tells what lies outside.
     A piece is its type plus 8 for Black. */
  const [PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING] = [1, 2, 3, 4, 5, 6];
  const LETTERS = " pnbrqk";
  const KNIGHT_STEPS = [33, 31, 18, 14, -33, -31, -18, -14];
  const STRAIGHT = [16, 1, -16, -1];
  const DIAGONAL = [17, 15, -17, -15];
  const ALL_WAYS = [...STRAIGHT, ...DIAGONAL];
  const SLIDES = { [BISHOP]: DIAGONAL, [ROOK]: STRAIGHT, [QUEEN]: ALL_WAYS };
  const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
  /* What is left of the castling rights (1 K, 2 Q, 4 k, 8 q) after a move from or to a square. */
  const RIGHTS = new Uint8Array(128).fill(15);
  for (const [square, kept] of [[0, 13], [4, 12], [7, 14], [112, 7], [116, 3], [119, 11]]) RIGHTS[square] = kept;

  const board = new Uint8Array(128);
  const kings = [-1, -1];
  let side = 0; // Who moves: 0 White, 1 Black.
  let castling = 0;
  let passant = -1; // The square a pawn just jumped over.
  let quiet = 0; // Half moves since the last capture or pawn move.
  let hashA = 0;
  let hashB = 0;
  let early = 0; // Pieces and their places, for the opening and for the endgame. White is positive.
  let late = 0;
  let phase = 0; // 24 with all pieces on the board, 0 with only kings and pawns.

  /* The same numbers every time, so that two runs agree. */
  let seed = 20261223;
  const scramble = () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let mixed = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    mixed = (mixed + Math.imul(mixed ^ (mixed >>> 7), 61 | mixed)) ^ mixed;
    return (mixed ^ (mixed >>> 14)) | 0;
  };
  const keysA = Int32Array.from({ length: 16 * 128 }, scramble);
  const keysB = Int32Array.from({ length: 16 * 128 }, scramble);
  const SIDE = [scramble(), scramble()];

  /* --- What things are worth ------------------------------------------------------ */
  const WORTH = [0, 90, 320, 335, 490, 970, 0];
  const PHASE = [0, 0, 1, 1, 2, 4, 0];
  const earlyValue = new Int16Array(16 * 128);
  const lateValue = new Int16Array(16 * 128);
  for (let square = 0; square < 128; square += 1) {
    if (square & 0x88) continue;
    const file = square & 7;
    const rank = square >> 4;
    const across = 3.5 - Math.abs(file - 3.5);
    const middle = across + 3.5 - Math.abs(rank - 3.5);
    const inCentre = across === 3;
    const shelter = [16, 30, 14, -8, -4, -4, 34, 20][file];
    const places = {
      [PAWN]: [
        (rank - 1) * (file > 4 || file < 2 ? 1 : 5) + (inCentre ? [0, -22, 4, 20, 18, 14, 14][rank] ?? 0 : 0) + (file === 2 && rank === 3 ? 8 : 0),
        12 + (rank - 1) ** 2 * 3,
      ],
      [KNIGHT]: [middle * 9 - 34 - (rank ? 0 : 10), middle * 7 - 30],
      [BISHOP]: [middle * 5 - 14 - (rank ? 0 : 14), middle * 4 - 12],
      [ROOK]: [(rank === 6 ? 20 : 0) + across * 3 - 4, (rank === 6 ? 12 : 0) + 25],
      [QUEEN]: [middle * 2 - 4 - (rank > 1 && rank < 6 ? 6 : 0), middle * 6 - 14],
      [KING]: [rank ? -22 * rank - 6 : shelter, middle * 11 - 38],
    };
    for (const type of [PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING]) {
      const mirrored = square ^ 0x70;
      earlyValue[type * 128 + square] = WORTH[type] + places[type][0];
      lateValue[type * 128 + square] = WORTH[type] + places[type][1];
      earlyValue[(type | 8) * 128 + mirrored] = -(WORTH[type] + places[type][0]);
      lateValue[(type | 8) * 128 + mirrored] = -(WORTH[type] + places[type][1]);
    }
  }

  /* --- Making and taking back moves -------------------------------------------------
     Everything a move changes goes through put(), which keeps a log. Taking back a move
     plays that log backwards. */
  const log = new Int32Array(4096);
  let logged = 0;
  const past = []; // One entry per move made: what put() does not log.
  let made = 0;

  function put(square, piece) {
    const old = board[square];
    log[logged++] = (square << 8) | old;
    if (old) {
      const at = old * 128 + square;
      hashA ^= keysA[at];
      hashB ^= keysB[at];
      early -= earlyValue[at];
      late -= lateValue[at];
      phase -= PHASE[old & 7];
      if ((old & 7) === KING) kings[old >> 3] = -1;
    }
    board[square] = piece;
    if (piece) {
      const at = piece * 128 + square;
      hashA ^= keysA[at];
      hashB ^= keysB[at];
      early += earlyValue[at];
      late += lateValue[at];
      phase += PHASE[piece & 7];
      if ((piece & 7) === KING) kings[piece >> 3] = square;
    }
  }

  /* Rights and the en passant square are part of the position too. Empty piece codes serve as keys. */
  function stir() {
    hashA ^= keysA[castling] ^ (passant < 0 ? 0 : keysA[1024 + passant]);
    hashB ^= keysB[castling] ^ (passant < 0 ? 0 : keysB[1024 + passant]);
  }

  /* A move is one number: from, to, what a pawn becomes, and whether it is special. */
  const [EN_PASSANT, CASTLE, JUMP] = [1 << 17, 1 << 18, 1 << 19];
  const from = (move) => move & 127;
  const to = (move) => (move >> 7) & 127;
  const becomes = (move) => (move >> 14) & 7;

  function make(move) {
    const frame = (past[made] ??= {});
    frame.logged = logged;
    frame.castling = castling;
    frame.passant = passant;
    frame.quiet = quiet;
    frame.hashA = hashA;
    frame.hashB = hashB;
    frame.early = early;
    frame.late = late;
    frame.phase = phase;
    frame.white = kings[0];
    frame.black = kings[1];
    made += 1;
    stir();
    if (move) {
      const source = from(move);
      const target = to(move);
      const piece = board[source];
      quiet = (piece & 7) === PAWN || board[target] ? 0 : quiet + 1;
      if (move & EN_PASSANT) put(target + (side ? 16 : -16), 0);
      put(source, 0);
      put(target, becomes(move) ? becomes(move) | (side << 3) : piece);
      if (move & CASTLE) {
        const corner = target > source ? target + 1 : target - 2;
        const rook = board[corner];
        put(corner, 0);
        put((source + target) >> 1, rook);
      }
      castling &= RIGHTS[source] & RIGHTS[target];
    }
    passant = move & JUMP ? (from(move) + to(move)) >> 1 : -1;
    stir();
    side ^= 1;
    hashA ^= SIDE[0];
    hashB ^= SIDE[1];
  }

  function unmake() {
    made -= 1;
    const frame = past[made];
    while (logged > frame.logged) {
      logged -= 1;
      board[log[logged] >> 8] = log[logged] & 255;
    }
    ({ castling, passant, quiet, hashA, hashB, early, late, phase } = frame);
    kings[0] = frame.white;
    kings[1] = frame.black;
    side ^= 1;
  }

  function setUp(fen) {
    for (let square = 0; square < 128; square += 1) if (board[square]) put(square, 0);
    const [rows, turn, rights, jumped, still] = fen.split(" ");
    hashA = hashB = early = late = phase = made = 0;
    rows.split("/").forEach((row, index) => {
      let square = (7 - index) * 16;
      for (const letter of row) {
        if (letter > "0" && letter < "9") square += Number(letter);
        else {
          const type = LETTERS.indexOf(letter.toLowerCase());
          put(square, type | (letter === letter.toLowerCase() ? 8 : 0));
          square += 1;
        }
      }
    });
    side = turn === "b" ? 1 : 0;
    if (side) {
      hashA ^= SIDE[0];
      hashB ^= SIDE[1];
    }
    castling = [..."KQkq"].reduce((sum, right, index) => sum + (rights.includes(right) ? 1 << index : 0), 0);
    passant = jumped === "-" ? -1 : squareOf(jumped);
    quiet = Number(still ?? 0);
    stir();
    logged = 0;
  }

  /* --- The rules ---------------------------------------------------------------------- */
  function attacked(square, by) {
    const color = by << 3;
    const behind = by ? 16 : -16;
    for (const step of [behind - 1, behind + 1]) {
      const at = square + step;
      if (!(at & 0x88) && board[at] === (PAWN | color)) return true;
    }
    for (let i = 0; i < 8; i += 1) {
      const at = square + KNIGHT_STEPS[i];
      if (!(at & 0x88) && board[at] === (KNIGHT | color)) return true;
    }
    for (let i = 0; i < 8; i += 1) {
      const step = ALL_WAYS[i];
      let at = square + step;
      if (at & 0x88) continue;
      if (board[at] === (KING | color)) return true;
      while (!(at & 0x88) && !board[at]) at += step;
      if (at & 0x88) continue;
      const piece = board[at];
      if (piece === (QUEEN | color) || piece === ((i < 4 ? ROOK : BISHOP) | color)) return true;
    }
    return false;
  }
  const inCheck = (color = side) => kings[color] >= 0 && attacked(kings[color], color ^ 1);
  /* After make(): did that move leave its own king hanging? */
  const isIllegal = () => inCheck(side ^ 1);

  /* Fills `list` with moves that may still leave the king hanging. Returns how many. */
  function generate(list, onlyLoud) {
    let count = 0;
    const own = side << 3;
    const forward = side ? -16 : 16;
    for (let source = 0; source < 120; source += 1) {
      if (source & 0x88) {
        source += 7;
        continue;
      }
      const piece = board[source];
      if (!piece || (piece & 8) !== own) continue;
      const type = piece & 7;
      if (type === PAWN) {
        const ahead = source + forward;
        const last = side ? ahead < 16 : ahead > 111;
        if (!board[ahead]) {
          if (last) for (let kind = QUEEN; kind >= KNIGHT; kind -= 1) list[count++] = source | (ahead << 7) | (kind << 14);
          else if (!onlyLoud) {
            list[count++] = source | (ahead << 7);
            const jump = ahead + forward;
            if (source >> 4 === (side ? 6 : 1) && !board[jump]) list[count++] = source | (jump << 7) | JUMP;
          }
        }
        for (let step = -1; step < 2; step += 2) {
          const target = ahead + step;
          if (target & 0x88) continue;
          if (target === passant) list[count++] = source | (target << 7) | EN_PASSANT;
          else if (board[target] && (board[target] & 8) !== own) {
            if (last) for (let kind = QUEEN; kind >= KNIGHT; kind -= 1) list[count++] = source | (target << 7) | (kind << 14);
            else list[count++] = source | (target << 7);
          }
        }
      } else if (type === KNIGHT || type === KING) {
        const steps = type === KNIGHT ? KNIGHT_STEPS : ALL_WAYS;
        for (let i = 0; i < 8; i += 1) {
          const target = source + steps[i];
          if (target & 0x88) continue;
          if (board[target] ? (board[target] & 8) !== own : !onlyLoud) list[count++] = source | (target << 7);
        }
        if (type === KING && !onlyLoud && castling) count = castle(list, count, source);
      } else {
        const steps = SLIDES[type];
        for (let i = 0; i < steps.length; i += 1) {
          let target = source + steps[i];
          while (!(target & 0x88) && !board[target]) {
            if (!onlyLoud) list[count++] = source | (target << 7);
            target += steps[i];
          }
          if (!(target & 0x88) && (board[target] & 8) !== own) list[count++] = source | (target << 7);
        }
      }
    }
    return count;
  }

  function castle(list, start, king) {
    let count = start;
    const enemy = side ^ 1;
    const [short, long] = side ? [4, 8] : [1, 2];
    if (castling & short && !board[king + 1] && !board[king + 2] && !attacked(king, enemy) && !attacked(king + 1, enemy)) {
      list[count++] = king | ((king + 2) << 7) | CASTLE;
    }
    if (castling & long && !board[king - 1] && !board[king - 2] && !board[king - 3] && !attacked(king, enemy) && !attacked(king - 1, enemy)) {
      list[count++] = king | ((king - 2) << 7) | CASTLE;
    }
    return count;
  }

  function legalMoves() {
    const list = [];
    const count = generate(list, false);
    return list.slice(0, count).filter((move) => {
      make(move);
      const fine = !isIllegal();
      unmake();
      return fine;
    });
  }

  const squareOf = (name) => name.charCodeAt(0) - 97 + (Number(name[1]) - 1) * 16;
  const nameOf = (square) => String.fromCharCode(97 + (square & 7)) + ((square >> 4) + 1);
  const textOf = (move) => nameOf(from(move)) + nameOf(to(move)) + (becomes(move) ? LETTERS[becomes(move)] : "");

  /* --- Judging a position ------------------------------------------------------------------ */
  let style = {};
  let self = 0; // The side the style belongs to.
  const files = [new Uint8Array(10), new Uint8Array(10)]; // Pawns on each file, with a margin on both sides.
  const PASSED = [0, 6, 10, 22, 40, 70, 110, 0];

  function isPassed(square, color) {
    const forward = color ? -16 : 16;
    const enemy = PAWN | ((color ^ 1) << 3);
    for (let at = square + forward; !(at & 0x88); at += forward) {
      if (board[at] === enemy) return false;
      if (!((at - 1) & 0x88) && board[at - 1] === enemy) return false;
      if (!((at + 1) & 0x88) && board[at + 1] === enemy) return false;
    }
    return true;
  }
  const distance = (a, b) => Math.max(Math.abs((a & 7) - (b & 7)), Math.abs((a >> 4) - (b >> 4)));

  /* From White's side, then turned around for whoever moves. */
  function judge() {
    let opening = early;
    let ending = late;
    files[0].fill(0);
    files[1].fill(0);
    let pawns = 0;
    for (let square = 16; square < 112; square += 1) {
      if (square & 0x88) {
        square += 7;
        continue;
      }
      if ((board[square] & 7) === PAWN) {
        files[board[square] >> 3][(square & 7) + 1] += 1;
        pawns += 1;
      }
    }
    const bishops = [0, 0];
    const pieces = [0, 0];
    const attack = style.attack ?? 0;
    for (let square = 0; square < 120; square += 1) {
      if (square & 0x88) {
        square += 7;
        continue;
      }
      const piece = board[square];
      if (!piece) continue;
      const color = piece >> 3;
      const type = piece & 7;
      const sign = color ? -1 : 1;
      const file = (square & 7) + 1;
      const mine = files[color];
      if (type === PAWN) {
        if (mine[file] > 1) {
          opening -= sign * 5;
          ending -= sign * 12;
        }
        if (!mine[file - 1] && !mine[file + 1]) {
          opening -= sign * 11;
          ending -= sign * 9;
        }
        if (!files[color ^ 1][file] && isPassed(square, color)) {
          const rank = color ? 7 - (square >> 4) : square >> 4;
          opening += (sign * PASSED[rank]) >> 1;
          ending += sign * PASSED[rank];
          if (kings[color ^ 1] >= 0 && kings[color] >= 0) {
            ending += sign * (distance(kings[color ^ 1], square) - distance(kings[color], square)) * rank;
          }
        }
        continue;
      }
      if (type === KING) {
        const ahead = square + (color ? -16 : 16);
        for (let at = ahead - 1; at <= ahead + 1; at += 1) {
          if (!(at & 0x88) && board[at] === (PAWN | (color << 3))) opening += sign * 11;
          if (!(at & 0x88) && !mine[(at & 7) + 1]) opening -= sign * 13;
        }
        continue;
      }
      pieces[color] += 1;
      if (type === BISHOP) bishops[color] += 1;
      if (type === ROOK && !mine[file]) {
        opening += sign * (files[color ^ 1][file] ? 10 : 20);
        ending += sign * 6;
      }
      if (type === BISHOP || type === ROOK) {
        const steps = SLIDES[type];
        let reach = 0;
        for (let i = 0; i < 4; i += 1) {
          for (let at = square + steps[i]; !(at & 0x88); at += steps[i]) {
            reach += 1;
            if (board[at]) break;
          }
        }
        opening += sign * reach * (type === BISHOP ? 4 : 2);
        ending += sign * reach * 3;
      }
      const target = kings[color ^ 1];
      if (target >= 0) {
        const near = 7 - distance(square, target);
        opening += sign * near * (type === QUEEN ? 4 : 2);
        if (attack && color === self) opening += sign * near * near * attack;
      }
    }
    for (const color of [0, 1]) if (bishops[color] > 1) ending += color ? -40 : 40;
    const weight = Math.min(phase, 24);
    let score = (opening * weight + ending * (24 - weight)) / 24;
    /* A bare king has to be driven to the edge, where the others can mate it. */
    if (weight < 12 && !pawns && kings[0] >= 0 && kings[1] >= 0 && Boolean(pieces[0]) !== Boolean(pieces[1])) {
      const loser = pieces[0] ? 1 : 0;
      const king = kings[loser];
      const edge = Math.abs((king & 7) - 3.5) + Math.abs((king >> 4) - 3.5);
      score += (loser ? 1 : -1) * (edge * 14 + (14 - 2 * distance(kings[0], kings[1])) * 6);
    }
    if (style.trades) score += (self ? -1 : 1) * style.trades * (14 - pieces[0] - pieces[1]) * 6;
    if (style.pawns) score += (self ? -1 : 1) * style.pawns * advance(self) * 3;
    if (style.greed) score += (self ? -1 : 1) * style.greed * (16 - pieces[self ^ 1] * 2) * 5;
    return (side ? -score : score) | 0;
  }
  function advance(color) {
    let total = 0;
    for (let square = 16; square < 112; square += 1) {
      if (board[square] === (PAWN | (color << 3)) && !(square & 0x88)) total += color ? 6 - (square >> 4) : (square >> 4) - 1;
    }
    return total;
  }

  /* --- Looking ahead ------------------------------------------------------------------------- */
  const MATE = 30000;
  const SIZE = 1 << 18;
  const memory = {
    a: new Int32Array(SIZE), b: new Int32Array(SIZE), move: new Int32Array(SIZE),
    score: new Int16Array(SIZE), depth: new Int8Array(SIZE), kind: new Uint8Array(SIZE),
  };
  const [EXACT, AT_LEAST, AT_MOST] = [1, 2, 3];
  const MAX_PLY = 64;
  const lists = Array.from({ length: MAX_PLY + 40 }, () => new Int32Array(300));
  const ranks = Array.from({ length: MAX_PLY + 40 }, () => new Int32Array(300));
  const killers = new Int32Array(2 * (MAX_PLY + 40));
  const habit = new Int32Array(16 * 128); // Quiet moves that worked elsewhere, by piece and target.
  let nodes = 0;
  let limit = { nodes: Infinity, until: Infinity };
  class Enough extends Error {}
  const enough = new Enough();

  function rate(list, scores, count, best, ply) {
    for (let i = 0; i < count; i += 1) {
      const move = list[i];
      const target = board[to(move)];
      if (move === best) scores[i] = 1 << 30;
      else if (target || becomes(move)) {
        scores[i] = (1 << 24) + WORTH[target & 7] * 16 + (becomes(move) === QUEEN ? 9000 : 0) - (board[from(move)] & 7);
        if (becomes(move) && becomes(move) !== QUEEN) scores[i] = -1;
      } else if (move === killers[ply * 2]) scores[i] = 1 << 23;
      else if (move === killers[ply * 2 + 1]) scores[i] = (1 << 23) - 1;
      else scores[i] = habit[board[from(move)] * 128 + to(move)];
    }
  }
  function next(list, scores, index, count) {
    let best = index;
    for (let i = index + 1; i < count; i += 1) if (scores[i] > scores[best]) best = i;
    const move = list[best];
    list[best] = list[index];
    scores[best] = scores[index];
    list[index] = move;
    return move;
  }

  function isRepeated() {
    for (let back = 4; back <= quiet && back <= made; back += 2) {
      const frame = past[made - back];
      if (frame.hashA === hashA && frame.hashB === hashB) return true;
    }
    return false;
  }
  function count() {
    nodes += 1;
    if (nodes > limit.nodes || ((nodes & 1023) === 0 && performance.now() > limit.until)) throw enough;
  }

  /* Only captures, until things are calm. Stops the search from judging in the middle of a trade. */
  function settle(alpha, beta, ply) {
    count();
    const calm = judge();
    if (calm >= beta || ply >= MAX_PLY + 30) return calm;
    let best = calm;
    let low = Math.max(alpha, calm);
    const list = lists[ply];
    const scores = ranks[ply];
    const total = generate(list, true);
    rate(list, scores, total, 0, ply);
    for (let i = 0; i < total; i += 1) {
      const move = next(list, scores, i, total);
      if (scores[i] < 0) break;
      if (!becomes(move) && calm + WORTH[board[to(move)] & 7 || PAWN] + 180 < low) continue;
      make(move);
      const score = isIllegal() ? null : -settle(-beta, -low, ply + 1);
      unmake();
      if (score === null || score <= best) continue;
      best = score;
      if (score >= beta) return score;
      if (score > low) low = score;
    }
    return best;
  }

  function search(depth, alpha, beta, ply, mayPass) {
    if (quiet >= 100 || isRepeated()) return 0;
    const check = inCheck();
    if ((depth <= 0 && !check) || ply >= MAX_PLY) return settle(alpha, beta, ply);
    count();
    const slot = hashA & (SIZE - 1);
    const known = memory.a[slot] === hashA && memory.b[slot] === hashB && memory.kind[slot];
    const wide = beta - alpha > 1;
    if (known && !wide && memory.depth[slot] >= depth) {
      let score = memory.score[slot];
      if (score > MATE - 500) score -= ply;
      else if (score < 500 - MATE) score += ply;
      if (known === EXACT || (known === AT_LEAST ? score >= beta : score <= alpha)) return score;
    }
    const remembered = known ? memory.move[slot] : 0;
    const guess = check ? -MATE : judge();
    if (!wide && !check && depth < 4 && guess - 110 * depth >= beta && beta > 500 - MATE) return guess;
    if (!wide && !check && mayPass && depth > 2 && guess >= beta && phase > 2) {
      make(0);
      const score = -search(depth - 3 - (depth >> 2), -beta, 1 - beta, ply + 1, false);
      unmake();
      if (score >= beta) return score > MATE - 500 ? beta : score;
    }
    const list = lists[ply];
    const scores = ranks[ply];
    const total = generate(list, false);
    rate(list, scores, total, remembered, ply);
    let best = -MATE * 2;
    let bestMove = 0;
    let low = alpha;
    let tried = 0;
    for (let i = 0; i < total; i += 1) {
      const move = next(list, scores, i, total);
      const loud = board[to(move)] || becomes(move) || move & EN_PASSANT;
      const mover = board[from(move)];
      if (!loud && !check && tried && depth < 4 && !wide && guess + 90 + 110 * depth < low && best > 500 - MATE) continue;
      make(move);
      if (isIllegal()) {
        unmake();
        continue;
      }
      tried += 1;
      const further = depth - 1 + (inCheck() ? 1 : 0);
      let score;
      if (tried === 1) score = -search(further, -beta, -low, ply + 1, true);
      else {
        const shorter = !loud && !check && depth > 2 && tried > 3 && further < depth ? 1 + (tried > 10 ? 1 : 0) + (depth > 6 ? 1 : 0) : 0;
        score = -search(further - shorter, -low - 1, -low, ply + 1, true);
        if (score > low && shorter) score = -search(further, -low - 1, -low, ply + 1, true);
        if (score > low && score < beta) score = -search(further, -beta, -low, ply + 1, true);
      }
      unmake();
      if (score <= best) continue;
      best = score;
      bestMove = move;
      if (score > low) low = score;
      if (score >= beta) {
        if (!loud) {
          if (killers[ply * 2] !== move) {
            killers[ply * 2 + 1] = killers[ply * 2];
            killers[ply * 2] = move;
          }
          const at = mover * 128 + to(move);
          habit[at] = Math.min(habit[at] + depth * depth, 1 << 22);
        }
        break;
      }
    }
    if (!tried) return check ? ply - MATE : 0;
    memory.a[slot] = hashA;
    memory.b[slot] = hashB;
    memory.move[slot] = bestMove;
    memory.depth[slot] = Math.max(depth, 0);
    memory.score[slot] = best > MATE - 500 ? best + ply : best < 500 - MATE ? best - ply : best;
    memory.kind[slot] = best >= beta ? AT_LEAST : best > alpha ? EXACT : AT_MOST;
    return best;
  }

  /* --- Choosing a move --------------------------------------------------------------------------- */
  const wobble = () => random() + random() + random() - 1.5;

  function replay(moves, start) {
    setUp(start);
    for (const text of moves) {
      const move = legalMoves().find((one) => textOf(one) === text);
      if (!move) throw new Error(`Not a legal move: ${text}`);
      make(move);
    }
    logged = 0;
  }

  function think({ moves, start = START, level }) {
    replay(moves, start);
    const base = made;
    const roots = legalMoves().map((move) => ({ move, score: 0 }));
    if (!roots.length) return { move: null, score: 0, depth: 0 };
    style = level.style ?? {};
    self = side;
    memory.kind.fill(0);
    killers.fill(0);
    habit.fill(0);
    nodes = 0;
    limit = { nodes: level.nodes ?? 1e6, until: performance.now() + (level.ms ?? 1500) };
    if (random() < (level.blunder ?? 0)) return { move: textOf(roots[Math.floor(random() * roots.length)].move), score: 0, depth: 0 };

    /* A little doubt in the first moves, so that no two games are alike. */
    const noise = Math.max(level.noise ?? 0, moves.length < 8 && !level.exact ? 24 : 0);
    let reached = 0;
    let settled = roots;
    for (let depth = 1; depth <= level.depth; depth += 1) {
      const round = [];
      let best = -MATE * 2;
      try {
        for (const { move } of settled) {
          make(move);
          /* With doubts, near misses need a real score too, not just "worse". */
          const floor = Math.max(best - noise * 3, -MATE * 2);
          let score;
          if (noise || !round.length) score = -search(depth - 1, -MATE * 2, -floor, 1, true);
          else {
            score = -search(depth - 1, -best - 1, -best, 1, true);
            if (score > best) score = -search(depth - 1, -MATE * 2, -best, 1, true);
          }
          unmake();
          round.push({ move, score });
          if (score > best) best = score;
        }
      } catch (error) {
        if (error !== enough) throw error;
        while (made > base) unmake();
        /* A better move found so far in this round still counts. */
        if (round.length && round[0].move === settled[0].move) {
          const seen = new Set(round.map(({ move }) => move));
          if (!noise) settled = [...round.sort((a, b) => b.score - a.score), ...settled.filter(({ move }) => !seen.has(move))];
        }
        break;
      }
      settled = round.sort((a, b) => b.score - a.score);
      reached = depth;
      if (Math.abs(best) > MATE - 500 && depth > MATE - Math.abs(best)) break;
      if (settled.length === 1 && depth > 3) break;
    }
    let pick = settled[0];
    if (noise && pick.score < MATE - 500) {
      const felt = (root) => root.score + wobble() * noise * 1.4;
      pick = settled.map((root) => [felt(root), root]).sort((a, b) => b[0] - a[0])[0][1];
    }
    return { move: textOf(pick.move), score: pick.score, depth: reached, nodes };
  }

  function perft(depth) {
    const moves = legalMoves();
    if (depth === 1) return moves.length;
    let total = 0;
    for (const move of moves) {
      make(move);
      total += perft(depth - 1);
      unmake();
    }
    return total;
  }

  /* For scripts and tests: has this position come up three times, or did nothing happen for 50 moves? */
  function isDrawn(moves, start = START) {
    replay(moves, start);
    let same = 1;
    for (let back = 2; back <= quiet; back += 2) if (past[made - back].hashA === hashA && past[made - back].hashB === hashB) same += 1;
    return same > 2 || quiet >= 100;
  }

  return { think, setUp, perft, isDrawn, inCheck, legal: () => legalMoves().map(textOf) };
};

/* In the worker. The tests load this file without one. */
if (typeof importScripts === "function") {
  const brain = createBrain();
  addEventListener("message", ({ data }) => postMessage({ id: data.id, ...brain.think(data) }));
}
