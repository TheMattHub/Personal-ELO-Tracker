/* The computer opponent's brain. It runs in a Web Worker on the player's phone, so thinking costs
   the server nothing and never freezes the board. Written for this app, without a chess library.

   Ask: { id, variant, start, moves: ["e2e4", ...], level }. Answer: { id, move, score, depth }, with
   the score in hundredths of a pawn for the side that moves. It knows every mode in rules.js, and
   tests/brain.mjs compares the two. The levels are in services/bots.py:
     depth, nodes, ms  how far, how many positions and how long to look at most
     noise             how far off its judgement of each move may be, in hundredths of a pawn
     blunder           how often it plays the first thing that comes to mind, from 0 to 1
     style             what it likes: { attack, trades, pawns, greed }, each around 0 to 3

   The server checks every move, so a mistake in here can lose a game but never break one. */

const createBrain = (random = Math.random) => {
  /* --- The board ----------------------------------------------------------------
     128 squares, 16 to a rank, so that `square & 0x88` tells what lies outside.
     A piece is its type plus 8 for Black, plus 16 if it was a pawn once (crazyhouse only).
     Squares from 128 count the pieces in hand, by piece. */
  const [PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING, DUCK] = [1, 2, 3, 4, 5, 6, 7];
  const PROMOTED = 16;
  const HAND = 128;
  const LETTERS = " pnbrqk";
  const KNIGHT_STEPS = [33, 31, 18, 14, -33, -31, -18, -14];
  const STRAIGHT = [16, 1, -16, -1];
  const DIAGONAL = [17, 15, -17, -15];
  const ALL_WAYS = [...STRAIGHT, ...DIAGONAL];
  const SLIDES = { [BISHOP]: DIAGONAL, [ROOK]: STRAIGHT, [QUEEN]: ALL_WAYS };
  const NORMAL = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
  const STARTS = {
    antichess: "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w - - 0 1",
    horde: "rnbqkbnr/pppppppp/8/1PP2PP1/PPPPPPPP/PPPPPPPP/PPPPPPPP/PPPPPPPP w kq - 0 1",
    racingkings: "8/8/8/8/8/8/krbnNBRK/qrbnNBRQ w - - 0 1",
  };

  /* Which game this is. One switch for each rule that differs, set by setUp(). */
  let [hill, threeChecks, atomic, crazy, anti, duck, onto, horde, racing] = Array(9).fill(false);
  let loose = false; // Fortunes turn fast in this mode, so no guessing which moves are hopeless.

  /* What is left of the castling rights (1 K, 2 Q, 4 k, 8 q) after a move from or to a square,
     and where the rook of each right stands. */
  const RIGHTS = new Uint8Array(128);
  const rooks = [0, 0, 0, 0];

  const board = new Uint8Array(HAND + 16);
  const checks = [0, 0]; // Given by White and by Black.
  let duckAt = -1;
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
  const keysA = Int32Array.from({ length: 32 * 128 }, scramble);
  const keysB = Int32Array.from({ length: 32 * 128 }, scramble);
  const SIDE = [scramble(), scramble()];
  const HANDS = Int32Array.from({ length: 16 * 32 }, scramble);
  const CHECKS = Int32Array.from({ length: 2 * 16 }, scramble);

  /* --- What things are worth ------------------------------------------------------ */
  const WORTH = [0, 90, 320, 335, 490, 970, 0, 0];
  const PRIZE = [0, 90, 320, 335, 490, 970, 20000, 0]; // Taking a king only happens where it wins.
  const PHASE = [0, 0, 1, 1, 2, 4, 0, 0];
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
      hashA ^= keysA[old * 128 + square];
      hashB ^= keysB[old * 128 + square];
      const at = (old & 15) * 128 + square;
      early -= earlyValue[at];
      late -= lateValue[at];
      phase -= PHASE[old & 7];
      if ((old & 7) === KING) kings[(old >> 3) & 1] = -1;
    }
    board[square] = piece;
    if (piece) {
      hashA ^= keysA[piece * 128 + square];
      hashB ^= keysB[piece * 128 + square];
      const at = (piece & 15) * 128 + square;
      early += earlyValue[at];
      late += lateValue[at];
      phase += PHASE[piece & 7];
      if ((piece & 7) === KING) kings[(piece >> 3) & 1] = square;
    }
  }

  /* One piece more or less in somebody's hand. */
  function hold(piece, change) {
    const at = HAND + piece;
    log[logged++] = (at << 8) | board[at];
    const key = piece * 32;
    hashA ^= HANDS[key + board[at]];
    hashB ^= HANDS[key + 16 + board[at]];
    board[at] += change;
    hashA ^= HANDS[key + board[at]];
    hashB ^= HANDS[key + 16 + board[at]];
    const worth = (piece & 8 ? -change : change) * (WORTH[piece & 7] + 25);
    early += worth;
    late += worth;
    phase += change * PHASE[piece & 7];
  }

  /* Rights and the en passant square are part of the position too. Empty piece codes serve as keys. */
  function stir() {
    hashA ^= keysA[castling] ^ (passant < 0 ? 0 : keysA[1024 + passant]);
    hashB ^= keysB[castling] ^ (passant < 0 ? 0 : keysB[1024 + passant]);
  }

  /* A move is one number: from, to, what a pawn becomes, and whether it is special. */
  const [EN_PASSANT, CASTLE, JUMP, DROP, WITH_DUCK] = [1 << 17, 1 << 18, 1 << 19, 1 << 20, 1 << 28];
  const from = (move) => move & 127;
  const to = (move) => (move >> 7) & 127;
  const becomes = (move) => (move >> 14) & 7;
  const duckOf = (move) => (move >> 21) & 127;
  const takes = (move) => (board[to(move)] && !(move & CASTLE)) || Boolean(move & EN_PASSANT);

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
    frame.checksA = checks[0];
    frame.checksB = checks[1];
    frame.duckAt = duckAt;
    made += 1;
    stir();
    if (move & DROP) {
      const piece = becomes(move) | (side << 3);
      quiet = 0;
      hold(piece, -1);
      put(to(move), piece);
    } else if (move) {
      const source = from(move);
      const target = to(move);
      const piece = board[source];
      const prey = move & EN_PASSANT ? target + (side ? 16 : -16) : target;
      const taken = move & CASTLE ? 0 : board[prey];
      quiet = (piece & 7) === PAWN || taken ? 0 : quiet + 1;
      if (move & EN_PASSANT) put(prey, 0);
      put(source, 0);
      if (move & CASTLE) {
        const short = target > source;
        const home = side ? 112 : 0;
        put(rooks[side * 2 + (short ? 0 : 1)], 0);
        put(home + (short ? 6 : 2), piece);
        put(home + (short ? 5 : 3), ROOK | (side << 3));
      } else put(target, becomes(move) ? becomes(move) | (side << 3) | (crazy ? PROMOTED : 0) : piece);
      castling &= RIGHTS[source] & RIGHTS[target];
      if (taken && crazy) hold((taken & PROMOTED ? PAWN : taken & 7) | (side << 3), 1);
      if (taken && atomic) explode(target);
      if (move & WITH_DUCK) {
        if (duckAt >= 0) put(duckAt, 0);
        duckAt = duckOf(move);
        put(duckAt, DUCK);
      }
    }
    passant = move & JUMP ? (from(move) + to(move)) >> 1 : -1;
    stir();
    side ^= 1;
    hashA ^= SIDE[0];
    hashB ^= SIDE[1];
    if (threeChecks && move && inCheck()) countCheck(side ^ 1);
  }

  function explode(centre) {
    put(centre, 0);
    for (let i = 0; i < 8; i += 1) {
      const at = centre + ALL_WAYS[i];
      if (at & 0x88 || !board[at] || (board[at] & 7) === PAWN) continue;
      put(at, 0);
      castling &= RIGHTS[at];
    }
  }

  function countCheck(by) {
    hashA ^= CHECKS[by * 16 + checks[by]];
    hashB ^= CHECKS[by * 16 + 8 + checks[by]];
    checks[by] += 1;
    hashA ^= CHECKS[by * 16 + checks[by]];
    hashB ^= CHECKS[by * 16 + 8 + checks[by]];
  }

  function unmake() {
    made -= 1;
    const frame = past[made];
    while (logged > frame.logged) {
      logged -= 1;
      board[log[logged] >> 8] = log[logged] & 255;
    }
    ({ castling, passant, quiet, hashA, hashB, early, late, phase, duckAt } = frame);
    checks[0] = frame.checksA;
    checks[1] = frame.checksB;
    kings[0] = frame.white;
    kings[1] = frame.black;
    side ^= 1;
  }

  function setUp(fen, variant = "standard") {
    [hill, threeChecks, atomic, crazy, anti, duck, onto, horde, racing] = [
      "kingofthehill", "threecheck", "atomic", "crazyhouse", "antichess", "duck", "chess960", "horde", "racingkings",
    ].map((name) => name === variant);
    loose = variant !== "standard" && !onto;
    logged = 0;
    for (let square = 0; square < 128; square += 1) if (board[square]) put(square, 0);
    board.fill(0);
    checks.fill(0);
    duckAt = -1;
    const [rows, turn, rights, jumped, still] = fen.split(" ");
    hashA = hashB = early = late = phase = made = logged = 0;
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
    castling = 0;
    RIGHTS.fill(15);
    [..."KQkq"].forEach((right, index) => {
      if (!rights.includes(right)) return;
      const color = index >> 1;
      const row = Array.from({ length: 8 }, (_, file) => color * 112 + file).filter((square) => board[square] === (ROOK | (color << 3)));
      rooks[index] = index % 2 ? row[0] : row.at(-1);
      castling |= 1 << index;
      RIGHTS[rooks[index]] &= ~(1 << index);
      RIGHTS[kings[color]] &= ~(1 << index);
    });
    passant = jumped === "-" ? -1 : squareOf(jumped);
    quiet = Number(still ?? 0);
    stir();
    logged = 0;
  }

  /* --- The rules ---------------------------------------------------------------------- */
  const touches = (a, b) => a >= 0 && b >= 0 && Math.abs((a & 7) - (b & 7)) < 2 && Math.abs((a >> 4) - (b >> 4)) < 2;

  function attacked(square, by) {
    if (duck) return false;
    /* Nobody blows up their own king, so in atomic chess it protects what it touches. */
    if (atomic && touches(square, kings[by])) return false;
    const color = by << 3;
    const behind = by ? 16 : -16;
    for (let step = behind - 1; step <= behind + 1; step += 2) {
      const at = square + step;
      if (!(at & 0x88) && (board[at] & 15) === (PAWN | color)) return true;
    }
    for (let i = 0; i < 8; i += 1) {
      const at = square + KNIGHT_STEPS[i];
      if (!(at & 0x88) && (board[at] & 15) === (KNIGHT | color)) return true;
    }
    for (let i = 0; i < 8; i += 1) {
      const step = ALL_WAYS[i];
      let at = square + step;
      if (at & 0x88) continue;
      if (board[at] === (KING | color)) return true;
      while (!(at & 0x88) && !board[at]) at += step;
      if (at & 0x88) continue;
      const piece = board[at] & 15;
      if (piece === (QUEEN | color) || piece === ((i < 4 ? ROOK : BISHOP) | color)) return true;
    }
    return false;
  }
  const inCheck = (color = side) => !anti && kings[color] >= 0 && attacked(kings[color], color ^ 1);

  /* After make(): was the side that just moved allowed to? */
  function isIllegal() {
    if (atomic) {
      if (kings[side ^ 1] < 0) return true;
      if (kings[side] < 0) return false;
    }
    return inCheck(side ^ 1) || (racing && inCheck(side));
  }

  /* For the side to move: 1 if it has won, -1 if it has lost, 0 for a draw, or null while the game goes on.
     Having no moves left is not in here. */
  function verdict() {
    if (!loose) return null;
    if (hill) {
      for (let color = 0; color < 2; color += 1) {
        const king = kings[color];
        if (king === 0x33 || king === 0x34 || king === 0x43 || king === 0x44) return color === side ? 1 : -1;
      }
    } else if (threeChecks) {
      if (checks[side ^ 1] > 2) return -1;
    } else if (atomic || duck) {
      if (kings[side] < 0) return -1;
      if (kings[side ^ 1] < 0) return 1;
    } else if (anti || horde) {
      const color = anti ? side : 0;
      for (let square = 0; square < 120; square += 1) {
        if (square & 0x88) square += 7;
        else if (board[square] && (board[square] >> 3 & 1) === color) return null;
      }
      return anti || side ? 1 : -1;
    } else if (racing) {
      const white = kings[0] > 111;
      const black = kings[1] > 111;
      if (white && black) return 0;
      if (black) return side ? 1 : -1;
      if (white) return side && canFollow() ? null : side ? -1 : 1;
    }
    return null;
  }
  /* White moved first, so Black may still reach the last rank in reply. */
  function canFollow() {
    const king = kings[1];
    if (king >> 4 !== 6) return false;
    for (let target = king + 15; target <= king + 17; target += 1) {
      if (target & 0x88 || (board[target] && board[target] & 8)) continue;
      make(king | (target << 7));
      const fine = !isIllegal();
      unmake();
      if (fine) return true;
    }
    return false;
  }

  /* Fills `list` with moves that may still leave the king hanging. Returns how many. */
  function generate(list, onlyLoud) {
    let count = 0;
    const own = side << 3;
    const forward = side ? -16 : 16;
    const prey = (piece) => (piece & 8) !== own && piece !== DUCK;
    for (let source = 0; source < 120; source += 1) {
      if (source & 0x88) {
        source += 7;
        continue;
      }
      const piece = board[source];
      if (!piece || (piece & 8) !== own || piece === DUCK) continue;
      const type = piece & 7;
      if (type === PAWN) {
        const ahead = source + forward;
        const last = side ? ahead < 16 : ahead > 111;
        if (!board[ahead]) {
          if (last) for (let kind = anti ? KING : QUEEN; kind >= KNIGHT; kind -= 1) list[count++] = source | (ahead << 7) | (kind << 14);
          else if (!onlyLoud) {
            list[count++] = source | (ahead << 7);
            const jump = ahead + forward;
            const rank = source >> 4;
            if (rank === (side ? 6 : 1) && !board[jump]) list[count++] = source | (jump << 7) | JUMP;
            else if (horde && !side && !rank && !board[jump]) list[count++] = source | (jump << 7);
          }
        }
        for (let step = -1; step < 2; step += 2) {
          const target = ahead + step;
          if (target & 0x88) continue;
          if (target === passant && !board[target]) list[count++] = source | (target << 7) | EN_PASSANT;
          else if (board[target] && prey(board[target])) {
            if (last) for (let kind = anti ? KING : QUEEN; kind >= KNIGHT; kind -= 1) list[count++] = source | (target << 7) | (kind << 14);
            else list[count++] = source | (target << 7);
          }
        }
      } else if (type === KNIGHT || type === KING) {
        const steps = type === KNIGHT ? KNIGHT_STEPS : ALL_WAYS;
        for (let i = 0; i < 8; i += 1) {
          const target = source + steps[i];
          if (target & 0x88) continue;
          if (board[target] ? prey(board[target]) && !(atomic && type === KING) : !onlyLoud) list[count++] = source | (target << 7);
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
          if (!(target & 0x88) && prey(board[target])) list[count++] = source | (target << 7);
        }
      }
    }
    if (crazy && !onlyLoud) {
      for (let type = PAWN; type <= QUEEN; type += 1) {
        if (!board[HAND + own + type]) continue;
        const [first, last] = type === PAWN ? [16, 112] : [0, 120];
        for (let square = first; square < last; square += 1) {
          if (square & 0x88) square += 7;
          else if (!board[square]) list[count++] = square | (square << 7) | (type << 14) | DROP;
        }
      }
    }
    if (anti) {
      /* Whoever can take, must. */
      let captures = 0;
      for (let i = 0; i < count; i += 1) if (takes(list[i])) list[captures++] = list[i];
      if (captures || onlyLoud) return captures;
    }
    return count;
  }

  function castle(list, start, king) {
    let count = start;
    const enemy = side ^ 1;
    const home = side ? 112 : 0;
    for (let which = 0; which < 2; which += 1) {
      const right = side * 2 + which;
      if (!(castling & (1 << right))) continue;
      const rook = rooks[right];
      const kingTo = home + (which ? 2 : 6);
      const rookTo = home + (which ? 3 : 5);
      let free = true;
      for (let at = Math.min(king, rook, kingTo, rookTo); free && at <= Math.max(king, rook, kingTo, rookTo); at += 1) {
        free = at === king || at === rook || !board[at];
      }
      for (let at = Math.min(king, kingTo); free && at <= Math.max(king, kingTo); at += 1) free = !attacked(at, enemy);
      if (free) list[count++] = king | ((onto ? rook : kingTo) << 7) | CASTLE;
    }
    return count;
  }

  /* In duck chess, without the duck. */
  function legalMoves() {
    if (verdict() !== null) return [];
    const list = [];
    const count = generate(list, false);
    return list.slice(0, count).filter((move) => {
      make(move);
      const fine = !isIllegal();
      unmake();
      return fine;
    });
  }

  /* --- The duck --------------------------------------------------------------------------
     It could go to some 40 squares after every move. Only the most annoying ones are looked at:
     where it stands in the way of the opponent, and not in one's own. */
  const nuisance = new Float32Array(128);
  function annoy(color, weight) {
    const own = color << 3;
    for (let source = 0; source < 120; source += 1) {
      if (source & 0x88) {
        source += 7;
        continue;
      }
      const piece = board[source];
      if (!piece || piece === DUCK || (piece & 8) !== own) continue;
      const type = piece & 7;
      if (type === PAWN) {
        const ahead = source + (color ? -16 : 16);
        const rank = color ? 7 - (source >> 4) : source >> 4;
        if (!board[ahead]) nuisance[ahead] += weight * (4 + rank * rank * rank);
        continue;
      }
      if (type === KNIGHT || type === KING) continue;
      const steps = SLIDES[type];
      for (let i = 0; i < steps.length; i += 1) {
        let at = source + steps[i];
        while (!(at & 0x88) && !board[at]) at += steps[i];
        const target = at & 0x88 ? 0 : board[at];
        const worth = 3 + (target && target !== DUCK && (target & 8) !== own ? PRIZE[target & 7] / 8 : 0);
        for (at -= steps[i]; at !== source; at -= steps[i]) nuisance[at] += weight * worth;
      }
    }
  }
  function addDucks(list, count, most) {
    const plain = list.slice(0, count);
    let total = 0;
    for (const move of plain) {
      make(move);
      if (kings[side] < 0) list[total++] = move;
      else {
        nuisance.fill(0);
        annoy(side, 1);
        annoy(side ^ 1, -0.5);
        for (let turn = 0; turn < most; turn += 1) {
          let best = -1;
          for (let square = 0; square < 120; square += 1) {
            if (square & 0x88) square += 7;
            else if (!board[square] && nuisance[square] > -1e8 && (best < 0 || nuisance[square] > nuisance[best])) best = square;
          }
          if (best < 0) break;
          nuisance[best] = -1e9;
          list[total++] = move | (best << 21) | WITH_DUCK;
        }
      }
      unmake();
    }
    return total;
  }

  const squareOf = (name) => name.charCodeAt(0) - 97 + (Number(name[1]) - 1) * 16;
  const nameOf = (square) => String.fromCharCode(97 + (square & 7)) + ((square >> 4) + 1);
  function textOf(move) {
    if (move & DROP) return `${LETTERS[becomes(move)].toUpperCase()}@${nameOf(to(move))}`;
    const text = nameOf(from(move)) + nameOf(to(move)) + (becomes(move) ? LETTERS[becomes(move)] : "");
    return move & WITH_DUCK ? `${text}@${nameOf(duckOf(move))}` : text;
  }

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
  /* How close a king is to the four squares in the middle: 0 when it stands on one. */
  const toHill = (king) => Math.max(Math.abs((king & 7) - 3.5), Math.abs((king >> 4) - 3.5)) - 0.5;
  const HILL_WORTH = [900, 190, 70, 0];
  const CHECK_WORTH = [0, 110, 380, 2000];
  const distance = (a, b) => Math.max(Math.abs((a & 7) - (b & 7)), Math.abs((a >> 4) - (b >> 4)));

  /* From White's side, then turned around for whoever moves. */
  function judge() {
    if (anti) return judgeLosing();
    if (racing) return judgeRace();
    let opening = early;
    let ending = late;
    files[0].fill(0);
    files[1].fill(0);
    let pawns = 0;
    for (let square = 0; square < 120; square += 1) {
      if (square & 0x88) {
        square += 7;
        continue;
      }
      if ((board[square] & 7) === PAWN) {
        files[(board[square] >> 3) & 1][(square & 7) + 1] += 1;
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
      if (!piece || piece === DUCK) continue;
      const color = (piece >> 3) & 1;
      const type = piece & 7;
      const sign = color ? -1 : 1;
      const file = (square & 7) + 1;
      const mine = files[color];
      if (type === PAWN) {
        if (mine[file] > 1 && !horde) {
          opening -= sign * 5;
          ending -= sign * 12;
        }
        if (!mine[file - 1] && !mine[file + 1] && !horde) {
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
      /* Whatever stands next to a king can blow it up. */
      if (atomic && touches(square, kings[color])) opening -= sign * 14;
      const target = kings[color ^ 1];
      if (target >= 0) {
        const near = 7 - distance(square, target);
        opening += sign * near * (type === QUEEN ? 4 : 2) * (crazy || threeChecks ? 2 : 1);
        if (attack && color === self) opening += sign * near * near * attack;
      }
    }
    for (const color of [0, 1]) if (bishops[color] > 1) ending += color ? -40 : 40;
    const weight = Math.min(phase, 24);
    let score = (opening * weight + ending * (24 - weight)) / 24;
    if (hill && kings[0] >= 0 && kings[1] >= 0) score += HILL_WORTH[toHill(kings[0])] - HILL_WORTH[toHill(kings[1])];
    if (threeChecks) score += CHECK_WORTH[checks[0]] - CHECK_WORTH[checks[1]];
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

  /* Antichess: whoever has nothing left wins. Few pieces are good, and so is a choice of moves. */
  const BURDEN = [0, 95, 120, 130, 110, 100, 105, 0];
  function judgeLosing() {
    let score = 0;
    for (let square = 0; square < 120; square += 1) {
      if (square & 0x88) square += 7;
      else if (board[square]) score += (board[square] >> 3 & 1) === side ? -BURDEN[board[square] & 7] : BURDEN[board[square] & 7];
    }
    return score;
  }

  /* Racing kings: get to the far side first. Pieces matter for guarding the way. */
  function judgeRace() {
    let score = 0;
    for (let square = 0; square < 120; square += 1) {
      if (square & 0x88) {
        square += 7;
        continue;
      }
      const piece = board[square];
      if (!piece) continue;
      const type = piece & 7;
      const rank = square >> 4;
      const middle = 3.5 - Math.abs((square & 7) - 3.5) + rank;
      const worth = type === KING ? rank * 95 + rank * rank * 9 : WORTH[type] * 0.7 + middle * 6;
      score += (piece >> 3 & 1) === side ? worth : -worth;
    }
    return (score + 25) | 0;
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
  const lists = Array.from({ length: MAX_PLY + 40 }, () => new Int32Array(1400));
  const ranks = Array.from({ length: MAX_PLY + 40 }, () => new Int32Array(1400));
  const killers = new Int32Array(2 * (MAX_PLY + 40));
  const habit = new Int32Array(16 * 128); // Quiet moves that worked elsewhere, by piece and target.
  let nodes = 0;
  let limit = { nodes: Infinity, until: Infinity };
  class Enough extends Error {}
  const enough = new Enough();

  function rate(list, scores, count, best, ply) {
    for (let i = 0; i < count; i += 1) {
      const move = list[i];
      const target = move & CASTLE ? 0 : board[to(move)];
      if (move === best) scores[i] = 1 << 30;
      else if (target || (becomes(move) && !(move & DROP))) {
        scores[i] = (1 << 24) + PRIZE[target & 7] * 16 + (becomes(move) === QUEEN ? 9000 : 0) - (board[from(move)] & 7);
        if (becomes(move) && becomes(move) !== QUEEN) scores[i] = anti ? 1 : -1;
      } else if (move === killers[ply * 2]) scores[i] = 1 << 23;
      else if (move === killers[ply * 2 + 1]) scores[i] = (1 << 23) - 1;
      else scores[i] = habit[(move & DROP ? becomes(move) | (side << 3) : board[from(move)] & 15) * 128 + to(move)];
      /* The ducks come in order, the most annoying one first. */
      if (duck && scores[i] < 1 << 30) scores[i] -= i;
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
    const over = verdict();
    if (over !== null) return over * (MATE - ply);
    const calm = judge();
    if (ply >= MAX_PLY + 30) return calm;
    const list = lists[ply];
    const scores = ranks[ply];
    let total = generate(list, true);
    /* Nobody can decline a capture in antichess. Elsewhere, standing still is an option. */
    const forced = anti && total > 0;
    if (calm >= beta && !forced) return calm;
    let best = forced ? -MATE * 2 : calm;
    let low = Math.max(alpha, best);
    if (duck) total = addDucks(list, total, 1);
    rate(list, scores, total, 0, ply);
    for (let i = 0; i < total; i += 1) {
      const move = next(list, scores, i, total);
      if (scores[i] < 0) break;
      if (!loose && !becomes(move) && calm + WORTH[board[to(move)] & 7 || PAWN] + 180 < low) continue;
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
    const over = verdict();
    if (over !== null) return over * (MATE - ply);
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
    if (!loose && !wide && !check && depth < 4 && guess - 110 * depth >= beta && beta > 500 - MATE) return guess;
    if (!wide && !check && mayPass && !anti && !duck && !racing && depth > 2 && guess >= beta && phase > 2) {
      make(0);
      const score = -search(depth - 3 - (depth >> 2), -beta, 1 - beta, ply + 1, false);
      unmake();
      if (score >= beta) return score > MATE - 500 ? beta : score;
    }
    const list = lists[ply];
    const scores = ranks[ply];
    let total = generate(list, false);
    if (duck) total = addDucks(list, total, depth > 1 ? 3 : 1);
    rate(list, scores, total, remembered, ply);
    let best = -MATE * 2;
    let bestMove = 0;
    let low = alpha;
    let tried = 0;
    for (let i = 0; i < total; i += 1) {
      const move = next(list, scores, i, total);
      const loud = takes(move) || (becomes(move) && !(move & DROP));
      const mover = move & DROP ? becomes(move) | (side << 3) : board[from(move)] & 15;
      if (!loose && !loud && !check && tried && depth < 4 && !wide && guess + 90 + 110 * depth < low && best > 500 - MATE) continue;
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
    if (!tried) return anti || duck ? MATE - ply : check ? ply - MATE : 0;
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

  function replay(moves, start, variant) {
    setUp(start ?? STARTS[variant] ?? NORMAL, variant);
    for (const text of moves) {
      const [plain, square] = duck ? text.split("@") : [text];
      const move = legalMoves().find((one) => textOf(one) === plain);
      if (!move) throw new Error(`Not a legal move: ${text}`);
      make(square ? move | (squareOf(square) << 21) | WITH_DUCK : move);
      logged = 0;
    }
  }

  function think({ variant = "standard", moves, start, level }) {
    replay(moves, start, variant);
    const base = made;
    const options = legalMoves();
    if (duck) options.length = addDucks(options, options.length, 8);
    const roots = options.map((move) => ({ move, score: 0 }));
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
  function isDrawn(moves, start, variant) {
    replay(moves, start, variant);
    let same = 1;
    for (let back = 2; back <= quiet; back += 2) if (past[made - back].hashA === hashA && past[made - back].hashB === hashB) same += 1;
    return same > 2 || quiet >= 100;
  }

  /* The legal moves after `moves`, for the tests. In duck chess, without the duck. */
  function legal(moves, start, variant) {
    replay(moves, start, variant);
    return legalMoves().map(textOf);
  }

  return { think, setUp, perft, isDrawn, inCheck, legal };
};

/* In the worker. The tests load this file without one. */
if (typeof importScripts === "function") {
  const brain = createBrain();
  addEventListener("message", ({ data }) => postMessage({ id: data.id, ...brain.think(data) }));
}
