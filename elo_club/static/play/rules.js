/* The rules of every mode, so that the page can show legal moves and play a move at once.
   The server has the last word. This file is the twin of services/chess_rules.py and
   services/chess_variants.py: same names, same order, and tests/test_variants.py compares them.

   Squares are numbers from 0 (a1) to 63 (h8), pieces are FEN letters, and "*" is the duck.
   A move is [source, target, kind, duck?]. */

const DUCK = "*";
const DROP = -1;
const HILL = [27, 28, 35, 36];
const FILES = "abcdefgh";
const KNIGHT_STEPS = [[1, 2], [2, 1], [2, -1], [1, -2], [-1, -2], [-2, -1], [-2, 1], [-1, 2]];
const STRAIGHT = [[1, 0], [-1, 0], [0, 1], [0, -1]];
const DIAGONAL = [[1, 1], [1, -1], [-1, 1], [-1, -1]];
const AROUND = [...STRAIGHT, ...DIAGONAL];
const SLIDES = { b: DIAGONAL, r: STRAIGHT, q: AROUND };

export const squareName = (square) => FILES[square % 8] + (Math.floor(square / 8) + 1);
export const parseSquare = (name) => FILES.indexOf(name[0]) + 8 * (Number(name[1]) - 1);
const rankOf = (square) => square >> 3;
const isUpper = (piece) => piece >= "A" && piece <= "Z";
const isPiece = (piece) => piece !== " " && piece !== DUCK;
const isLower = (piece) => isPiece(piece) && !isUpper(piece);
const side = (white) => (white ? "white" : "black");

/* STEPS[square] holds the squares one step away, for each list of directions. */
function step(square, fileStep, rankStep) {
  const file = (square % 8) + fileStep;
  const rank = rankOf(square) + rankStep;
  return file >= 0 && file < 8 && rank >= 0 && rank < 8 ? rank * 8 + file : null;
}
const table = (steps) => Array.from({ length: 64 }, (_, square) => steps.map((by) => step(square, ...by)).filter((near) => near !== null));
const KNIGHT_TARGETS = table(KNIGHT_STEPS);
const NEIGHBOURS = table(AROUND);
/* RAYS[square] holds, for each of the eight directions in AROUND, the squares passed on the way to the edge. */
const RAYS = Array.from({ length: 64 }, (_, square) => AROUND.map((by) => {
  const ray = [];
  for (let next = step(square, ...by); next !== null; next = step(next, ...by)) ray.push(next);
  return ray;
}));
const RAY_NUMBERS = { r: [0, 1, 2, 3], b: [4, 5, 6, 7], q: [0, 1, 2, 3, 4, 5, 6, 7] };

export class Position {
  static startFen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
  promotions = "qrbn";
  castlesOntoRook = false;

  constructor(fen) {
    const [rows, turn, castling, enPassant, quiet] = (fen || this.constructor.startFen).split(" ");
    this.board = [];
    for (const row of rows.split("/").reverse()) {
      for (const char of row) {
        if (/\d/.test(char)) for (let i = 0; i < Number(char); i += 1) this.board.push(" ");
        else this.board.push(char);
      }
    }
    this.whiteToMove = turn === "w";
    this.castling = castling.replace("-", "");
    this.enPassant = enPassant === "-" ? null : parseSquare(enPassant);
    this.quietHalfMoves = Number(quiet);
    this.rooks = {};
    this.castlingSquares = {};
    for (const right of this.castling) {
      const white = isUpper(right);
      const king = this.king(white);
      const row = [...Array(8).keys()].map((file) => (king & ~7) + file);
      const found = row.filter((square) => this.board[square] === (white ? "R" : "r"));
      this.rooks[right] = right === "K" || right === "k" ? found.at(-1) : found[0];
      for (const square of [king, this.rooks[right]]) this.castlingSquares[square] = (this.castlingSquares[square] ?? "") + right;
    }
  }

  /* Everything but the board is replaced when it changes, never edited, so it can be shared. */
  copy() {
    const other = Object.assign(Object.create(Object.getPrototypeOf(this)), this);
    other.board = this.board.slice();
    return other;
  }

  /* Equal for positions that count as repeated. */
  key() {
    let { enPassant } = this;
    if (enPassant !== null && !this.legalMoves().some(([source, target]) => target === enPassant && /p/i.test(this.board[source] ?? ""))) enPassant = null;
    return [this.board.join(""), this.whiteToMove, this.castling, enPassant].join("|");
  }

  king(white) {
    const square = this.board.indexOf(white ? "K" : "k");
    return square < 0 ? null : square;
  }

  isAttacked(square, byWhite) {
    const { board } = this;
    const [pawn, knight, king, rook, bishop, queen] = byWhite ? "PNKRBQ" : "pnkrbq";
    const behind = byWhite ? -8 : 8;
    const file = square % 8;
    if (file > 0 && board[square + behind - 1] === pawn) return true;
    if (file < 7 && board[square + behind + 1] === pawn) return true;
    for (const near of KNIGHT_TARGETS[square]) if (board[near] === knight) return true;
    for (const near of NEIGHBOURS[square]) if (board[near] === king) return true;
    for (let number = 0; number < 8; number += 1) {
      const slider = number < 4 ? rook : bishop;
      for (const target of RAYS[square][number]) {
        const piece = board[target];
        if (piece === " ") continue;
        if (piece === slider || piece === queen) return true;
        break;
      }
    }
    return false;
  }

  inCheck(white = this.whiteToMove) {
    const king = this.king(white);
    return king !== null && this.isAttacked(king, !white);
  }

  isEnemy(square, white) {
    const piece = this.board[square];
    return isPiece(piece) && isUpper(piece) !== white;
  }

  candidateMoves() {
    const { board, whiteToMove: white } = this;
    const moves = [];
    for (let source = 0; source < 64; source += 1) {
      const piece = board[source];
      if (!isPiece(piece) || isUpper(piece) !== white) continue;
      const kind = piece.toLowerCase();
      if (kind === "p") this.pawnMoves(source, moves);
      else if (kind in SLIDES) {
        for (const number of RAY_NUMBERS[kind]) {
          for (const target of RAYS[source][number]) {
            if (board[target] === " ") moves.push([source, target, ""]);
            else {
              if (this.isEnemy(target, white)) moves.push([source, target, ""]);
              break;
            }
          }
        }
      } else {
        for (const target of (kind === "n" ? KNIGHT_TARGETS : NEIGHBOURS)[source]) {
          if (board[target] === " " || this.isEnemy(target, white)) moves.push([source, target, ""]);
        }
      }
    }
    this.castlingMoves(moves);
    return moves;
  }

  mayStepTwice(source) {
    return rankOf(source) === (this.whiteToMove ? 1 : 6);
  }

  pawnMoves(source, moves) {
    const { board, whiteToMove: white } = this;
    const forward = white ? 8 : -8;
    const targets = [];
    const ahead = source + forward;
    if (board[ahead] === " ") {
      targets.push(ahead);
      if (this.mayStepTwice(source) && board[ahead + forward] === " ") targets.push(ahead + forward);
    }
    for (const by of [-1, 1]) {
      const target = step(source, by, white ? 1 : -1);
      if (target !== null && (target === this.enPassant || this.isEnemy(target, white))) targets.push(target);
    }
    for (const target of targets) {
      const rank = rankOf(target);
      for (const promotion of rank === 0 || rank === 7 ? this.promotions : [""]) moves.push([source, target, promotion]);
    }
  }

  castlingMoves(moves) {
    const white = this.whiteToMove;
    for (const right of this.castling) {
      if (isUpper(right) !== white) continue;
      const king = this.king(white);
      const rook = this.rooks[right];
      const [kingTo, rookTo] = this.castled(rook > king);
      let free = true;
      for (let square = Math.min(king, rook, kingTo, rookTo); square <= Math.max(king, rook, kingTo, rookTo); square += 1) {
        if (square !== king && square !== rook && this.board[square] !== " ") free = false;
      }
      for (let square = Math.min(king, kingTo); free && square <= Math.max(king, kingTo); square += 1) {
        if (this.isAttacked(square, !white)) free = false;
      }
      if (free) moves.push([king, this.castlesOntoRook ? rook : kingTo, ""]);
    }
  }

  /* Where the king and the rook end up. */
  castled(short) {
    const first = this.whiteToMove ? 0 : 56;
    return short ? [first + 6, first + 5] : [first + 2, first + 3];
  }

  isCastling(source, target) {
    const piece = this.board[source];
    if (piece !== "K" && piece !== "k") return false;
    if (this.castlesOntoRook) return this.board[target] === (piece === "K" ? "R" : "r");
    return Math.abs(target - source) === 2;
  }

  legalMoves() {
    return this.goal() ? [] : this.safeMoves();
  }

  safeMoves() {
    return this.candidateMoves().filter((move) => {
      const after = this.copy();
      after.apply(move);
      return after.isSafeFor(this.whiteToMove);
    });
  }

  /* Whether the side that just moved was allowed to. */
  isSafeFor(white) {
    return !this.inCheck(white);
  }

  /* Play a move without checking it. Returns the piece it took, or a space. */
  apply([source, target, promotion]) {
    const { board, whiteToMove: white } = this;
    const piece = board[source];
    const isPawn = piece === "P" || piece === "p";
    let taken = " ";
    if (this.isCastling(source, target)) {
      const short = target > source;
      const [kingTo, rookTo] = this.castled(short);
      const right = short ? "k" : "q";
      board[source] = " ";
      board[this.rooks[white ? right.toUpperCase() : right]] = " ";
      board[kingTo] = piece;
      board[rookTo] = white ? "R" : "r";
    } else {
      taken = board[target];
      if (isPawn && target === this.enPassant) {
        const behind = target + (white ? -8 : 8);
        taken = board[behind];
        board[behind] = " ";
      }
      board[source] = " ";
      board[target] = promotion ? (white ? promotion.toUpperCase() : promotion) : piece;
    }
    this.quietHalfMoves = isPawn || taken !== " " ? 0 : this.quietHalfMoves + 1;
    this.endCastling([source, target]);
    const isDouble = isPawn && Math.abs(target - source) === 16 && (rankOf(source) === 1 || rankOf(source) === 6);
    this.enPassant = isDouble ? (source + target) / 2 : null;
    this.whiteToMove = !white;
    return taken;
  }

  endCastling(squares) {
    for (const square of squares) for (const right of this.castlingSquares[square] ?? "") this.castling = this.castling.replace(right, "");
  }

  text([source, target, promotion]) {
    return squareName(source) + squareName(target) + promotion;
  }

  parse(uci) {
    return [parseSquare(uci.slice(0, 2)), parseSquare(uci.slice(2, 4)), uci.slice(4)];
  }

  /* Play a legal move, given as text. Returns it in the usual notation, or null if it is not allowed. */
  play(uci) {
    const legal = this.legalMoves();
    const move = legal.find((candidate) => this.text(candidate) === uci);
    if (!move) return null;
    const notation = this.notation(move, legal);
    this.apply(move);
    return notation + this.mark();
  }

  mark() {
    const outcome = this.outcome();
    if (outcome && outcome[1] !== "draw") return "#";
    return this.inCheck() ? "+" : "";
  }

  notation([source, target, promotion], legal) {
    const { board } = this;
    const piece = board[source].toUpperCase();
    if (this.isCastling(source, target)) return target > source ? "O-O" : "O-O-O";
    const captures = board[target] !== " " || (piece === "P" && target === this.enPassant);
    let start = "";
    if (piece === "P") start = captures ? squareName(source)[0] : "";
    else {
      const rivals = legal.filter(([other, to]) => to === target && other !== source && board[other] === board[source]).map(([other]) => other);
      start = piece;
      if (rivals.length) {
        const name = squareName(source);
        if (rivals.every((other) => other % 8 !== source % 8)) start += name[0];
        else if (rivals.every((other) => rankOf(other) !== rankOf(source))) start += name[1];
        else start += name;
      }
    }
    return `${start}${captures ? "x" : ""}${squareName(target)}${promotion ? `=${promotion.toUpperCase()}` : ""}`;
  }

  /* Why the game is over although there may be moves left, and its result. Only other modes have this. */
  goal() {
    return null;
  }

  /* What it means when the side to move has no moves. */
  stuck() {
    return this.inCheck() ? ["checkmate", side(!this.whiteToMove)] : ["stalemate", "draw"];
  }

  /* Reason and result if this position ends the game by itself. */
  outcome() {
    const goal = this.goal();
    if (goal) return goal;
    if (!this.legalMoves().length) return this.stuck();
    return this.isDead() ? ["material", "draw"] : null;
  }

  /* No checkmate is possible: king against king, plus at most one minor piece or same-coloured bishops. */
  isDead() {
    const minors = [];
    for (let square = 0; square < 64; square += 1) {
      const kind = this.board[square].toLowerCase();
      if (kind === " " || kind === "k") continue;
      if (kind !== "b" && kind !== "n") return false;
      minors.push([kind, ((square % 8) + rankOf(square)) % 2]);
    }
    return minors.length <= 1 || (minors.every(([kind]) => kind === "b") && new Set(minors.map(([, tone]) => tone)).size === 1);
  }
}

class Endless extends Position {
  isDead() {
    return false;
  }
}

class KingOfTheHill extends Endless {
  goal() {
    for (const white of [true, false]) if (HILL.includes(this.king(white))) return ["hill", side(white)];
    return null;
  }
}

class ThreeCheck extends Position {
  checks = [0, 0]; // Given by White, given by Black.

  key() {
    return `${super.key()}|${this.checks}`;
  }

  apply(move) {
    const taken = super.apply(move);
    if (this.inCheck()) {
      const [byWhite, byBlack] = this.checks;
      this.checks = this.whiteToMove ? [byWhite, byBlack + 1] : [byWhite + 1, byBlack];
    }
    return taken;
  }

  goal() {
    return Math.max(...this.checks) >= 3 ? ["three_checks", side(this.checks[0] >= 3)] : null;
  }

  isDead() {
    return this.board.every((piece) => !isPiece(piece) || piece === "K" || piece === "k");
  }
}

class Atomic extends Position {
  isAttacked(square, byWhite) {
    /* Nobody dares to blow up their own king, so kings that touch are safe. */
    return !NEIGHBOURS[square].includes(this.king(byWhite)) && super.isAttacked(square, byWhite);
  }

  candidateMoves() {
    return super.candidateMoves().filter(([source, target]) => !/k/i.test(this.board[source]) || this.board[target] === " ");
  }

  isSafeFor(white) {
    if (this.king(white) === null) return false;
    return this.king(!white) === null || !this.inCheck(white);
  }

  apply(move) {
    const taken = super.apply(move);
    if (taken !== " ") {
      const blast = [move[1], ...NEIGHBOURS[move[1]].filter((near) => !/p/i.test(this.board[near]))];
      for (const square of blast) this.board[square] = " ";
      this.endCastling(blast);
    }
    return taken;
  }

  goal() {
    for (const white of [true, false]) if (this.king(white) === null) return ["explosion", side(!white)];
    return null;
  }

  canWin(white) {
    const men = (color) => this.board.filter((piece) => isPiece(piece) && !/k/i.test(piece) && isUpper(piece) === color);
    const mine = men(white);
    return mine.length > 0 && (men(!white).length > 0 || mine.length > 1 || /[pq]/i.test(mine[0]));
  }

  isDead() {
    return !this.canWin(true) && !this.canWin(false);
  }
}

class Crazyhouse extends Endless {
  pockets = ["", ""]; // White's and Black's, as letters such as "nppq".
  promoted = []; // Squares of pieces that turn back into pawns when taken.

  key() {
    return `${super.key()}|${this.pockets}|${[...this.promoted].sort()}`;
  }

  text(move) {
    return move[0] === DROP ? `${move[2].toUpperCase()}@${squareName(move[1])}` : super.text(move);
  }

  parse(uci) {
    return uci[1] === "@" ? [DROP, parseSquare(uci.slice(2)), uci[0].toLowerCase()] : super.parse(uci);
  }

  candidateMoves() {
    const moves = super.candidateMoves();
    for (const kind of new Set(this.pockets[this.whiteToMove ? 0 : 1])) {
      for (let square = 0; square < 64; square += 1) {
        if (this.board[square] === " " && (kind !== "p" || (square > 7 && square < 56))) moves.push([DROP, square, kind]);
      }
    }
    return moves;
  }

  apply(move) {
    const [source, target, kind] = move;
    const white = this.whiteToMove;
    const pocket = this.pockets[white ? 0 : 1];
    if (source === DROP) {
      this.board[target] = white ? kind.toUpperCase() : kind;
      this.setPocket(white, pocket.replace(kind, ""));
      this.enPassant = null;
      this.quietHalfMoves = 0;
      this.whiteToMove = !white;
      return " ";
    }
    const castles = this.isCastling(source, target);
    const taken = super.apply(move);
    if (taken !== " ") {
      const gained = this.promoted.includes(target) ? "p" : taken.toLowerCase();
      this.setPocket(white, [...pocket, gained].sort().join(""));
    }
    const wasPromoted = this.promoted.includes(source);
    this.promoted = this.promoted.filter((square) => square !== source && square !== target);
    if ((kind || wasPromoted) && !castles) this.promoted.push(target);
    return taken;
  }

  setPocket(white, pocket) {
    this.pockets = white ? [pocket, this.pockets[1]] : [this.pockets[0], pocket];
  }

  notation(move, legal) {
    return move[0] === DROP ? this.text(move) : super.notation(move, legal.filter(([source]) => source !== DROP));
  }
}

class Antichess extends Position {
  static startFen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w - - 0 1";
  promotions = "qrbnk";

  inCheck() {
    return false;
  }

  safeMoves() {
    const moves = this.candidateMoves();
    const captures = moves.filter(([source, target]) => this.board[target] !== " " || (target === this.enPassant && /p/i.test(this.board[source])));
    return captures.length ? captures : moves;
  }

  goal() {
    const some = this.board.some((piece) => (this.whiteToMove ? isUpper(piece) : isLower(piece)));
    return some ? null : ["all_gone", side(this.whiteToMove)];
  }

  stuck() {
    return ["stuck_wins", side(this.whiteToMove)];
  }

  /* Bishops that live on different colours can never be taken. */
  isDead() {
    const tones = { true: new Set(), false: new Set() };
    for (let square = 0; square < 64; square += 1) {
      const piece = this.board[square];
      if (piece === "B" || piece === "b") tones[piece === "B"].add(((square % 8) + rankOf(square)) % 2);
      else if (piece !== " ") return false;
    }
    return ![...tones.true].some((tone) => tones.false.has(tone));
  }
}

class DuckChess extends Endless {
  isAttacked() {
    return false;
  }

  parse(uci) {
    const [move, duck] = uci.split("@");
    return [...super.parse(move), duck ? parseSquare(duck) : null];
  }

  apply(move) {
    const taken = super.apply(move);
    if (move.length > 3 && move[3] !== null) {
      const old = this.board.indexOf(DUCK);
      if (old >= 0) this.board[old] = " ";
      this.board[move[3]] = DUCK;
      /* It also guards the square a pawn just jumped over. */
      if (move[3] === this.enPassant) this.enPassant = null;
    }
    return taken;
  }

  play(uci) {
    const [text, duck = ""] = uci.split("@");
    const legal = this.legalMoves();
    const move = legal.find((candidate) => this.text(candidate) === text);
    if (!move) return null;
    const after = this.copy();
    after.apply(move);
    /* The duck only stays away when the king is gone. It has to move, so its own square is taken. */
    if (after.goal() ? duck : after.board[parseSquare(duck || "a0")] !== " ") return null;
    const notation = this.notation(move, legal);
    this.apply(this.parse(uci));
    return `${notation}${duck && `@${duck}`}${this.mark()}`;
  }

  goal() {
    for (const white of [true, false]) if (this.king(white) === null) return ["king_taken", side(!white)];
    return null;
  }

  stuck() {
    return ["stuck_wins", side(this.whiteToMove)];
  }
}

class Chess960 extends Position {
  castlesOntoRook = true;
}

class Horde extends Endless {
  static startFen = "rnbqkbnr/pppppppp/8/1PP2PP1/PPPPPPPP/PPPPPPPP/PPPPPPPP/PPPPPPPP w kq - 0 1";

  mayStepTwice(source) {
    return super.mayStepTwice(source) || (this.whiteToMove && rankOf(source) === 0);
  }

  goal() {
    return this.board.some(isUpper) ? null : ["horde_eaten", "black"];
  }
}

class RacingKings extends Endless {
  static startFen = "8/8/8/8/8/8/krbnNBRK/qrbnNBRQ w - - 0 1";

  isSafeFor() {
    return !this.inCheck(true) && !this.inCheck(false);
  }

  goal() {
    const [white, black] = [true, false].map((color) => rankOf(this.king(color)) === 7);
    if (white && black) return ["race_tied", "draw"];
    if (black) return ["race", "black"];
    if (!white) return null;
    /* White moved first, so Black may still catch up. */
    const king = this.king(false);
    const canFollow = !this.whiteToMove && rankOf(king) === 6 && this.safeMoves().some(([source, target]) => source === king && rankOf(target) === 7);
    return canFollow ? null : ["race", "white"];
  }
}

export const VARIANTS = {
  standard: Position,
  kingofthehill: KingOfTheHill,
  atomic: Atomic,
  duck: DuckChess,
  crazyhouse: Crazyhouse,
  threecheck: ThreeCheck,
  antichess: Antichess,
  chess960: Chess960,
  horde: Horde,
  racingkings: RacingKings,
};

/* Reason and result if the game is over in the last of these positions, or null. */
export function ending(positions) {
  const last = positions.at(-1);
  const outcome = last.outcome();
  if (outcome) return outcome;
  if (last.quietHalfMoves >= 100) return ["fifty", "draw"];
  /* A position can only repeat since the last capture or pawn move. */
  const board = last.board.join("");
  let same = 0;
  let key = null;
  for (let i = positions.length - 1; i >= Math.max(0, positions.length - 1 - last.quietHalfMoves); i -= 2) {
    if (positions[i].board.join("") !== board) continue;
    key ??= last.key();
    if (positions[i].key() === key) same += 1;
  }
  return same >= 3 ? ["repetition", "draw"] : null;
}

/* A game on the board: its positions, and what each move did, for the page to show. */
export class Game {
  constructor(variant = "standard", startFen = null) {
    this.variant = variant;
    this.positions = [new VARIANTS[variant](startFen)];
    this.moves = [];
  }

  get position() {
    return this.positions.at(-1);
  }

  get turn() {
    return side(this.position.whiteToMove);
  }

  /* Legal moves as { from, to, promotion, drop }. In duck chess, without the duck. */
  legal() {
    this.position.legal ??= this.position.legalMoves().map((move) => {
      const [source, target, kind] = move;
      const isDrop = source === DROP;
      return { uci: this.position.text(move), from: isDrop ? null : squareName(source), to: squareName(target), promotion: isDrop ? "" : kind, drop: isDrop ? kind : null };
    });
    return this.position.legal;
  }

  ending() {
    return ending(this.positions);
  }

  /* Plays a move that the server has accepted, or that is in legal(). Returns what happened, or null. */
  play(uci) {
    const before = this.position;
    const position = before.copy();
    delete position.legal;
    const notation = position.play(uci);
    if (notation === null) return null;
    const move = this.position.parse(uci);
    this.positions.push(position);
    this.moves.push(this.describe(before, position, move, uci, notation));
    return this.moves.at(-1);
  }

  describe(before, after, [source, target, kind, duck = null], uci, notation) {
    const white = before.whiteToMove;
    const color = white ? "w" : "b";
    const isDrop = source === DROP;
    const type = isDrop ? kind : before.board[source].toLowerCase();
    const result = {
      uci, notation, color, type, from: isDrop ? null : squareName(source), to: squareName(target),
      promotion: isDrop ? "" : kind, drop: isDrop ? kind : null, captured: null, capturedAt: null, rook: null, blast: [], taken: [],
      duck: duck === null ? null : { from: before.board.includes(DUCK) ? squareName(before.board.indexOf(DUCK)) : null, to: squareName(duck) },
    };
    if (isDrop) return result;
    if (before.isCastling(source, target)) {
      const short = target > source;
      const [kingTo, rookTo] = before.castled(short);
      const right = short ? "k" : "q";
      result.to = squareName(kingTo);
      result.rook = { from: squareName(before.rooks[white ? right.toUpperCase() : right]), to: squareName(rookTo) };
      return result;
    }
    const passing = type === "p" && target === before.enPassant;
    const at = passing ? target + (white ? -8 : 8) : target;
    if (before.board[at] === " ") return result;
    result.captured = before.board[at].toLowerCase();
    result.capturedAt = squareName(at);
    result.taken.push({ color: white ? "b" : "w", type: result.captured });
    if (this.variant === "atomic") {
      for (const square of [target, ...NEIGHBOURS[target]]) {
        const piece = square === target ? null : before.board[square];
        if (square === target || (square !== source && square !== at && isPiece(piece) && !/p/i.test(piece))) result.blast.push(squareName(square));
        if (square !== target && result.blast.includes(squareName(square))) result.taken.push({ color: isUpper(piece) ? "w" : "b", type: piece.toLowerCase() });
      }
      result.taken.push({ color, type: before.board[source].toLowerCase() });
    }
    return result;
  }

  undo() {
    this.positions.pop();
    return this.moves.pop();
  }
}

/* The pieces of a position: Map of square -> { color, type }. The duck is { color: "d", type: "duck" }. */
export function piecesOf(position) {
  const pieces = new Map();
  position.board.forEach((piece, square) => {
    if (piece === DUCK) pieces.set(squareName(square), { color: "d", type: "duck" });
    else if (piece !== " ") pieces.set(squareName(square), { color: isUpper(piece) ? "w" : "b", type: piece.toLowerCase() });
  });
  return pieces;
}
